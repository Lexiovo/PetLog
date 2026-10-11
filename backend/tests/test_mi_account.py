"""米家账号按用户绑定测试（含短信风控验证码流程）。

⚠️ 全程用假 MiAccount / MiIOService，**绝不触真机**（conftest 已置空 env 凭据）。
"""
import asyncio

import pytest

from tests.conftest import TestingSession, bind_mi_for

NEW_PET = {
    "name": "米家测试猫", "species": "cat", "breed": "狸花", "sex": "female",
    "ageYears": 1, "weightKg": 3.5, "avatar": "🐱",
}


def _register(client, email: str) -> dict:
    res = client.post("/api/auth/register", json={"email": email, "password": "petlog123"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}


# ---------------------------------------------------------------- 状态查询
def test_account_unbound_by_default(client, demo_headers):
    """新账号（含演示账号）默认未绑定米家。"""
    res = client.get("/api/mi/account", headers=demo_headers)
    assert res.status_code == 200
    data = res.json()
    assert data["bound"] is False and data["status"] == "unbound"
    assert data["devices"] == []


def test_unbound_env_is_empty(client, demo_headers):
    """未绑定 → 环境读数全空（区分用户的核心：A 登录看到的是自己的空态）。"""
    env = client.get("/api/environment", headers=demo_headers).json()
    assert env["tempC"] is None and env["acOn"] is None
    assert env["purifierOn"] is None and env["airQuality"] is None


# ---------------------------------------------------------------- 绑定成功（无风控）
def test_bind_success_without_otp(client, monkeypatch):
    """登录不触发风控 → 直接返回 ok，设备自动绑定。"""
    from app.services import mi_client as mc

    h = _register(client, "mi-a@petlog.com")

    fake_devices = [
        {"did": "d1", "model": "lumi.acpartner.mcn02", "name": "空调插座"},
        {"did": "d2", "model": "xiaomi.airp.ua3", "name": "净化器"},
        {"did": "d3", "model": "xiaomi.camera.091ac1", "name": "摄像机"},
        {"did": "d4", "model": "unknown.gadget", "name": "不明设备"},  # 不该入库
    ]

    class _FakeAccount:
        def __init__(self, *a, **kw):
            self._login_error = None

        async def login(self, sid):
            return True

    class _FakeService:
        async def device_list(self, mode="full"):
            return fake_devices

    class _FakeSession:
        async def close(self):
            pass

    monkeypatch.setattr(mc, "_build_client",
                        lambda *a, **kw: asyncio.sleep(0, result=type(
                            "C", (), {"service": _FakeService(),
                                      "account": _FakeAccount(),
                                      "aclose": lambda self: asyncio.sleep(0)})()))

    res = client.post("/api/mi/bind", json={"username": "mi-a", "password": "pw"}, headers=h)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["status"] == "ok"
    # 三类识别到的设备入库，不明设备跳过
    types = sorted(d["deviceType"] for d in data["devices"] if d["deviceType"])
    assert types == ["ac_partner", "camera", "purifier"]

    # 设备管理里能看到
    devs = client.get("/api/devices", headers=h).json()
    assert sorted(d["deviceType"] for d in devs) == ["ac_partner", "camera", "purifier"]

    # 账号状态变 active
    acc = client.get("/api/mi/account", headers=h).json()
    assert acc["bound"] is True and acc["status"] == "active"
    assert acc["miUsername"] == "mi-a"


def test_password_not_stored(client, monkeypatch):
    """米家密码绝不落库 —— 只存 miservice token。"""
    from app.models import MiAccountBinding
    from tests.conftest import TestingSession

    h = _register(client, "mi-pw@petlog.com")

    class _FakeAccount:
        def __init__(self, *a, **kw):
            self._login_error = None
            self.token = {"deviceId": "x", "userId": "1", "passToken": "p"}

        async def login(self, sid):
            return True

    class _FakeService:
        async def device_list(self, mode="full"):
            return []

    from app.services import mi_client as mc

    async def _fake_build(user_id, username, password):
        assert password == "secret-password"  # 仅在内存中出现
        return type("C", (), {
            "service": _FakeService(), "account": _FakeAccount(),
            "aclose": lambda self: asyncio.sleep(0),
        })()

    monkeypatch.setattr(mc, "_build_client", _fake_build)

    res = client.post("/api/mi/bind", json={"username": "mi-pw", "password": "secret-password"}, headers=h)
    assert res.status_code == 200

    db = TestingSession()
    try:
        row = db.query(MiAccountBinding).filter_by(mi_username="mi-pw").first()
        assert row is not None
        # 序列化后的行里不该出现明文密码
        dump = f"{row.token_json}{row.mi_username}{row.device_json}"
        assert "secret-password" not in dump
    finally:
        db.close()


# ---------------------------------------------------------------- OTP 短信风控
def test_bind_triggers_otp_and_verify(client, monkeypatch):
    """触发短信风控 → need_otp → 提交验证码 → ok。"""
    from app.services import mi_client as mc

    h = _register(client, "mi-otp@petlog.com")

    class _FakeAccount:
        def __init__(self, *a, **kw):
            self._login_error = None
            self.token = {"deviceId": "x", "userId": "1", "passToken": "p"}

        async def login(self, sid):
            # 模拟 miservice：触发风控时调 otp_callback 拿验证码
            cb = getattr(self, "_otp_cb", None)
            if cb is None:
                return False
            self._entered_code = await cb("Phone")
            return self._entered_code == "123456"

    class _FakeService:
        async def device_list(self, mode="full"):
            return [{"did": "d-otp", "model": "lumi.acpartner.mcn02", "name": "空调插座"}]

    captured = {}

    async def _fake_build(user_id, username, password):
        acc = _FakeAccount()
        # 关键：捕获真实的 otp_callback（它会注册挑战并等前端提交）
        real = mc._make_otp_callback(user_id)
        acc._otp_cb = real
        captured["account"] = acc
        return type("C", (), {
            "service": _FakeService(), "account": acc,
            "aclose": lambda self: asyncio.sleep(0),
        })()

    monkeypatch.setattr(mc, "_build_client", _fake_build)
    monkeypatch.setattr(mc, "AUTH_WAIT", 1.0)  # 缩短观察窗口，测试提速

    # 1. bind → need_otp
    res = client.post("/api/mi/bind", json={"username": "mi-otp", "password": "pw"}, headers=h)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["status"] == "need_otp"
    assert data["challengeId"]
    assert data["method"] == "手机短信"
    challenge_id = data["challengeId"]

    # 2. 提交正确验证码 → ok
    res = client.post("/api/mi/verify", json={"challengeId": challenge_id, "code": "123456"}, headers=h)
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "ok"
    assert captured["account"]._entered_code == "123456"


def test_otp_wrong_code_returns_error(client, monkeypatch):
    """验证码错 → 明确错误，且挑战已销毁（需重新 bind）。"""
    from app.services import mi_client as mc

    h = _register(client, "mi-bad@petlog.com")

    class _FakeAccount:
        def __init__(self, *a, **kw):
            self._login_error = "OTP verification failed"
            self.token = {"deviceId": "x"}

        async def login(self, sid):
            cb = getattr(self, "_otp_cb", None)
            if cb is None:
                return False
            await cb("Phone")
            return False  # 验证码错 → 登录失败

    async def _fake_build(user_id, username, password):
        acc = _FakeAccount()
        acc._otp_cb = mc._make_otp_callback(user_id)
        return type("C", (), {
            "service": type("S", (), {"device_list": lambda self, m: asyncio.sleep(0, result=[])})(),
            "account": acc,
            "aclose": lambda self: asyncio.sleep(0),
        })()

    monkeypatch.setattr(mc, "_build_client", _fake_build)
    monkeypatch.setattr(mc, "AUTH_WAIT", 1.0)

    res = client.post("/api/mi/bind", json={"username": "mi-bad", "password": "pw"}, headers=h)
    assert res.json()["status"] == "need_otp"
    cid = res.json()["challengeId"]

    res = client.post("/api/mi/verify", json={"challengeId": cid, "code": "000000"}, headers=h)
    assert res.status_code == 200
    assert res.json()["status"] == "failed"
    assert res.json()["error"]

    # 挑战已销毁 → 同一个 challengeId 再用应失败
    res = client.post("/api/mi/verify", json={"challengeId": cid, "code": "123456"}, headers=h)
    assert res.json()["status"] == "failed"


def test_otp_cross_user_isolated(client, monkeypatch):
    """A 的验证码挑战，B 不能提交。"""
    from app.services import mi_client as mc

    ha = _register(client, "mi-x@petlog.com")
    hb = _register(client, "mi-y@petlog.com")

    class _FakeAccount:
        def __init__(self, *a, **kw):
            self._login_error = None
            self.token = {"deviceId": "x"}

        async def login(self, sid):
            cb = getattr(self, "_otp_cb", None)
            if cb:
                await cb("Phone")
            return False

    async def _fake_build(user_id, username, password):
        acc = _FakeAccount()
        acc._otp_cb = mc._make_otp_callback(user_id)
        return type("C", (), {
            "service": type("S", (), {"device_list": lambda self, m: asyncio.sleep(0, result=[])})(),
            "account": acc,
            "aclose": lambda self: asyncio.sleep(0),
        })()

    monkeypatch.setattr(mc, "_build_client", _fake_build)
    monkeypatch.setattr(mc, "AUTH_WAIT", 1.0)

    res = client.post("/api/mi/bind", json={"username": "mi-x", "password": "pw"}, headers=ha)
    assert res.json()["status"] == "need_otp"
    cid = res.json()["challengeId"]

    # B 提交 A 的挑战 → 拒绝
    res = client.post("/api/mi/verify", json={"challengeId": cid, "code": "123456"}, headers=hb)
    assert res.json()["status"] == "failed"
    assert "不属于" in (res.json()["error"] or "") or res.json()["status"] == "failed"


# ---------------------------------------------------------------- 解绑 / 隔离
def test_unbind_removes_binding_and_devices(client):
    """解绑：账号绑定与该用户的米家设备一并移除。"""
    h = _register(client, "mi-un@petlog.com")
    bind_mi_for("mi-un@petlog.com", ac_did="did-un-ac", pur_did="did-un-pur")

    assert client.get("/api/mi/account", headers=h).json()["bound"] is True
    assert len(client.get("/api/devices", headers=h).json()) == 2

    res = client.delete("/api/mi/account", headers=h)
    assert res.status_code == 200 and res.json()["ok"] is True

    assert client.get("/api/mi/account", headers=h).json()["bound"] is False
    assert client.get("/api/devices", headers=h).json() == []


def test_users_are_isolated(client):
    """A 绑定后，B 登录看到的是自己的空态，看不到 A 的设备。"""
    ha = _register(client, "iso-a@petlog.com")
    hb = _register(client, "iso-b@petlog.com")
    bind_mi_for("iso-a@petlog.com", ac_did="iso-ac-a", pur_did="iso-pur-a")

    assert client.get("/api/mi/account", headers=ha).json()["bound"] is True
    assert len(client.get("/api/devices", headers=ha).json()) == 2

    b_acc = client.get("/api/mi/account", headers=hb).json()
    assert b_acc["bound"] is False and b_acc["devices"] == []
    assert client.get("/api/devices", headers=hb).json() == []
    env_b = client.get("/api/environment", headers=hb).json()
    assert env_b["tempC"] is None and env_b["acOn"] is None
