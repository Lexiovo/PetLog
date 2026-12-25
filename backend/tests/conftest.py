"""pytest 夹具：每个测试独立内存库（SQLite :memory: 不跨连接，用临时文件）。"""
import os
import tempfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

# 先定 DB 再 import app（config 在 import 时读 env）
_fd, _db_path = tempfile.mkstemp(suffix=".db")
os.close(_fd)
os.environ["DATABASE_URL"] = f"sqlite:///{_db_path}"
os.environ["AI_PROVIDER"] = "mock"
# 测试不读本地 .env 的真实 SMTP（.env 不覆盖已存在的环境变量；发信测试用 monkeypatch）
os.environ["SMTP_USER"] = ""
os.environ["SMTP_AUTH_CODE"] = ""
# MIMO 只给假 key：代码里绝不内置真凭据（见 config.py）；测试不真调 LLM
# （cat_monitor / bgm 的 HTTP 调用在各测试里 monkeypatch），只是让门禁放行。
os.environ["MIMO_API_KEY"] = "test-mimo-key-not-real"
os.environ["MIMO_BASE_URL"] = "http://mimo.invalid"  # 兜底：万一漏 patch 也打不出去
# 同理不读真实米家云凭据：测试永远走本地 mock 控制，绝不碰真机
os.environ["XIAOMI_USER"] = ""
os.environ["XIAOMI_PASS"] = ""
os.environ["XIAOMI_AC_DID"] = ""
os.environ["XIAOMI_SENSOR_DID"] = ""
# AI 也绝不触外网：测试只走规则/mock（LLM 测试用 monkeypatch 拦截 _chat）
os.environ["DEEPSEEK_API_KEY"] = ""
os.environ["CLIMATE_AI"] = "rule"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["PBKDF2_ITERATIONS"] = "1000"  # 测试提速；生产默认 260000
# 测试不跑往期回放自补（启动线程会真扫视频/调 LLM/抢 sqlite 锁）
os.environ["DEMO_VLOG_HISTORY_SEED"] = "0"
# 测试的集锦产物写临时目录，不污染 backend/output/ 真实产物
_fd2, _vlog_dir = tempfile.mkstemp(suffix="_vlogs")
os.close(_fd2)
os.unlink(_vlog_dir)
os.environ["VLOG_OUTPUT_DIR"] = _vlog_dir

from app.db import Base, engine as app_engine, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_if_empty  # noqa: E402

engine = create_engine(os.environ["DATABASE_URL"], connect_args={"check_same_thread": False})
TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _enable_sqlite_fk(dbapi_conn, _record):
    """SQLite 默认不校验外键，Postgres 校验——测试必须打开它，
    让外键/顺序类问题在本地就炸出来（踩过：seed 插入顺序 bug 到 PG 才爆）。"""
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


event.listen(engine, "connect", _enable_sqlite_fk)
event.listen(app_engine, "connect", _enable_sqlite_fk)


@pytest.fixture(autouse=True)
def _reset_ratelimit_state():
    """限流/验证码是模块级内存态，测试间必须隔离。"""
    from app.services import mailer, ratelimit

    ratelimit._email_fails.clear()
    ratelimit._ip_fails.clear()
    ratelimit._ip_registers.clear()
    ratelimit._email_codes.clear()
    mailer._codes.clear()
    mailer._attempts.clear()
    yield
    ratelimit._email_fails.clear()
    ratelimit._ip_fails.clear()
    ratelimit._ip_registers.clear()
    ratelimit._email_codes.clear()
    mailer._codes.clear()
    mailer._attempts.clear()


@pytest.fixture()
def demo_headers(client):
    """演示账号（cola/doudou 归属它）登录后的请求头。"""
    res = client.post(
        "/api/auth/login", json={"email": "demo@petlog.app", "password": "petlog123"}
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}


def login_headers(client, email: str, password: str = "petlog123") -> dict:
    """任意账号登录取请求头。"""
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSession()
    try:
        seed_if_empty(db)
    finally:
        db.close()

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    # 环境读数有进程内缓存，测试间必须清（否则 user.id 相同会串）
    from app.routers import care as care_mod
    care_mod._env_cache.clear()
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    care_mod._env_cache.clear()


# ---------------------------------------------------------------- 米家云假客户端
class FakeMiService:
    """假 MiIOService：记录调用、可预设读数，绝不触真机。"""

    def __init__(self):
        self.calls: list[tuple] = []
        self.props: dict[tuple, object] = {}   # (did, siid, piid) -> value
        self.devices: list[dict] = []

    async def device_list(self, mode="full"):
        return list(self.devices)

    async def miot_get_prop(self, did, sp):
        self.calls.append(("get_prop", did, sp))
        return self.props.get((str(did), sp[0], sp[1]))

    async def miot_get_props(self, did, sps):
        self.calls.append(("get_props", did, tuple(sps)))
        return [self.props.get((str(did), s, p)) for s, p in sps]

    async def miot_set_prop(self, did, sp, value):
        self.calls.append(("set_prop", did, sp, value))
        self.props[(str(did), sp[0], sp[1])] = value
        return {"code": 0}


class FakeMiClient:
    def __init__(self, service):
        self.service = service

    async def aclose(self):
        pass


@pytest.fixture()
def fake_mi(monkeypatch):
    """把 mi_client.get_client 换成假客户端，并预置一台空调 + 一台净化器。
    用法：`fake_mi.props[(did, 2, 1)] = True` 设开关状态；`fake_mi.calls` 看下发记录。"""
    from app.services import mi_client as mc

    svc = FakeMiService()
    svc.devices = [
        {"did": "did-ac", "model": "lumi.acpartner.mcn02", "name": "空调插座"},
        {"did": "did-pur", "model": "xiaomi.airp.ua3", "name": "空气净化器"},
    ]

    async def _get_client(user_id):
        return FakeMiClient(svc)

    async def _list_devices(user_id, live=True):
        return list(svc.devices)

    monkeypatch.setattr(mc, "get_client", _get_client)
    monkeypatch.setattr(mc, "list_user_devices", _list_devices)
    return svc


@pytest.fixture()
def bound_mi_account(client, fake_mi):
    """给当前 demo 用户补上「已绑定米家账号 + 设备」，用于控制链路测试。"""
    from app.models import Device, MiAccountBinding

    db = TestingSession()
    try:
        from app.services.quota import quota_of
        # demo 账号 id
        from app.models import User
        user = db.query(User).filter_by(email="demo@petlog.app").first()
        db.add(MiAccountBinding(
            user_id=user.id, mi_username="mi-demo",
            token_json='{"deviceId":"x","userId":"1","passToken":"p","xiaomiio":["s","t"]}',
            status="active", bound_at="2026-01-01T00:00:00",
        ))
        db.add(Device(owner_user_id=user.id, provider="xiaomi",
                      provider_device_id="did-ac", device_type="ac_partner",
                      display_name="空调插座", created_at="2026-01-01T00:00:00",
                      model="lumi.acpartner.mcn02"))
        db.add(Device(owner_user_id=user.id, provider="xiaomi",
                      provider_device_id="did-pur", device_type="purifier",
                      display_name="空气净化器", created_at="2026-01-01T00:00:00",
                      model="xiaomi.airp.ua3"))
        db.commit()
    finally:
        db.close()
    return fake_mi


def bind_mi_for(email: str, ac_did: str = "did-ac", pur_did: str = "did-pur") -> None:
    """给任意账号补上「已绑定米家账号 + 设备」（测试用，非真机）。"""
    from app.models import Device, MiAccountBinding, User

    db = TestingSession()
    try:
        user = db.query(User).filter_by(email=email).first()
        assert user is not None, f"用户不存在: {email}"
        if db.query(MiAccountBinding).filter_by(user_id=user.id).first() is None:
            db.add(MiAccountBinding(
                user_id=user.id, mi_username="mi-test",
                token_json='{"deviceId":"x","userId":"1","passToken":"p","xiaomiio":["s","t"]}',
                status="active", bound_at="2026-01-01T00:00:00",
            ))
        for did, dtype, model, name in (
            (ac_did, "ac_partner", "lumi.acpartner.mcn02", "空调插座"),
            (pur_did, "purifier", "xiaomi.airp.ua3", "空气净化器"),
        ):
            if db.query(Device).filter_by(provider="xiaomi", provider_device_id=did).first() is None:
                db.add(Device(owner_user_id=user.id, provider="xiaomi",
                              provider_device_id=did, device_type=dtype,
                              display_name=name, created_at="2026-01-01T00:00:00",
                              model=model))
        db.commit()
    finally:
        db.close()
