"""pytest 夹具：每个测试独立内存库（SQLite :memory: 不跨连接，用临时文件）。"""
import os
import tempfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# 先定 DB 再 import app（config 在 import 时读 env）
_fd, _db_path = tempfile.mkstemp(suffix=".db")
os.close(_fd)
os.environ["DATABASE_URL"] = f"sqlite:///{_db_path}"
os.environ["AI_PROVIDER"] = "mock"
# 测试不读本地 .env 的真实 SMTP（.env 不覆盖已存在的环境变量；发信测试用 monkeypatch）
os.environ["SMTP_USER"] = ""
os.environ["SMTP_AUTH_CODE"] = ""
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

from app.db import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_if_empty  # noqa: E402

engine = create_engine(os.environ["DATABASE_URL"], connect_args={"check_same_thread": False})
TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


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

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
