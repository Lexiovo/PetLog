"""邮箱验证码 / 找回密码测试（monkeypatch 发信，不真实发邮件）。"""
import pytest

from app.services import mailer


@pytest.fixture()
def smtp_on(monkeypatch):
    """开启 SMTP（不真实发信，验证码走 issue_code 内存态）。"""
    monkeypatch.setattr(mailer, "smtp_enabled", lambda: True)
    sent = []
    monkeypatch.setattr(
        mailer, "send_verification_code",
        lambda to, scene: sent.append((to, scene)) or mailer.issue_code(to, scene),
    )
    return sent


def test_register_requires_code_when_smtp_on(client, smtp_on):
    res = client.post("/api/auth/register", json={"email": "new@petlog.com", "password": "petlog123"})
    assert res.status_code == 400
    assert "验证码" in res.json()["detail"]

    # 发码 → 拿内存里的码 → 注册成功
    res = client.post("/api/auth/send-code", json={"email": "new@petlog.com", "scene": "register"})
    assert res.status_code == 200
    code = mailer._codes["new@petlog.com"][0]
    res = client.post(
        "/api/auth/register",
        json={"email": "new@petlog.com", "password": "petlog123", "code": code},
    )
    assert res.status_code == 200, res.text
    assert smtp_on == [("new@petlog.com", "register")]


def test_code_one_time_and_wrong_locked(client, smtp_on):
    client.post("/api/auth/send-code", json={"email": "x@petlog.com", "scene": "register"})
    code = mailer._codes["x@petlog.com"][0]
    # 错 5 次作废
    for i in range(5):
        body = {"email": "x@petlog.com", "password": "petlog123", "code": "000000"}
        if i == 4:
            # 第 5 次后码被作废，即便对的也不行
            pass
        assert client.post("/api/auth/register", json=body).status_code == 400
    res = client.post(
        "/api/auth/register", json={"email": "x@petlog.com", "password": "petlog123", "code": code}
    )
    assert res.status_code == 400  # 已作废


def test_reset_password_flow(client, smtp_on):
    # test1@petlog.com 由种子创建；走完整找回流程
    client.post("/api/auth/send-code", json={"email": "test1@petlog.com", "scene": "reset"})
    code = mailer._codes["test1@petlog.com"][0]
    res = client.post(
        "/api/auth/reset-password",
        json={"email": "test1@petlog.com", "code": code, "newPassword": "newpass123"},
    )
    assert res.status_code == 200, res.text
    token = res.json()["token"]
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    # 新密码可登录，旧密码失效
    assert client.post(
        "/api/auth/login", json={"email": "test1@petlog.com", "password": "newpass123"}
    ).status_code == 200
    assert client.post(
        "/api/auth/login", json={"email": "test1@petlog.com", "password": "petlog123"}
    ).status_code == 401


def test_send_code_cooldown(client, smtp_on):
    assert client.post("/api/auth/send-code", json={"email": "c@petlog.com", "scene": "register"}).status_code == 200
    res = client.post("/api/auth/send-code", json={"email": "c@petlog.com", "scene": "register"})
    assert res.status_code == 429  # 60s 冷却


def test_smtp_off_skips_code(client):
    """未配置 SMTP（本地/CI）：注册不需要验证码，send-code 返回 503。"""
    res = client.post("/api/auth/send-code", json={"email": "n@petlog.com", "scene": "register"})
    assert res.status_code == 503
    res = client.post("/api/auth/register", json={"email": "n@petlog.com", "password": "petlog123"})
    assert res.status_code == 200
