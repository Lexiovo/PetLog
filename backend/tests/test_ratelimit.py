"""登录/注册防爆破限流测试。"""
import pytest
from fastapi import HTTPException

from app.services import ratelimit


def test_login_fail_locked_after_max(client, monkeypatch):
    monkeypatch.setattr(ratelimit, "LOGIN_FAIL_MAX_PER_EMAIL", 3)
    body = {"email": "test1@petlog.com", "password": "wrong"}
    for _ in range(3):
        assert client.post("/api/auth/login", json=body).status_code == 401
    # 第 4 次：即便密码对了也先被限流拦住
    res = client.post("/api/auth/login", json={"email": "test1@petlog.com", "password": "petlog123"})
    assert res.status_code == 429
    assert "频繁" in res.json()["detail"]


def test_login_success_clears_failures(client, monkeypatch):
    monkeypatch.setattr(ratelimit, "LOGIN_FAIL_MAX_PER_EMAIL", 3)
    body = {"email": "test2@petlog.com", "password": "wrong"}
    for _ in range(2):
        client.post("/api/auth/login", json=body)
    # 正确登录清零失败计数
    assert client.post(
        "/api/auth/login", json={"email": "test2@petlog.com", "password": "petlog123"}
    ).status_code == 200
    # 再错 2 次也不会 429（计数已清）
    for _ in range(2):
        assert client.post("/api/auth/login", json=body).status_code == 401


def test_register_ip_limit(client, monkeypatch):
    monkeypatch.setattr(ratelimit, "REGISTER_MAX_PER_IP", 2)
    for i in range(2):
        res = client.post(
            "/api/auth/register",
            json={"email": f"newuser{i}@petlog.com", "password": "petlog123"},
        )
        assert res.status_code == 200, res.text
    res = client.post(
        "/api/auth/register", json={"email": "newuser9@petlog.com", "password": "petlog123"}
    )
    assert res.status_code == 429


def test_unit_prune_window():
    """窗口过期后计数自动放行（单元级）。"""
    import time

    email, ip = "u@petlog.com", "1.2.3.4"
    ratelimit.clear_login_failures(email)
    for _ in range(ratelimit.LOGIN_FAIL_MAX_PER_EMAIL):
        ratelimit.record_login_failure(email, ip)
    with pytest.raises(HTTPException) as e:
        ratelimit.check_login_attempt(email, ip)
    assert e.value.status_code == 429
    # 人为过期窗口
    cutoff = time.monotonic() - ratelimit.LOGIN_FAIL_WINDOW_S - 1
    ratelimit._email_fails[email].clear()
    ratelimit._email_fails[email].append(cutoff)
    ratelimit.check_login_attempt(email, ip)  # 不抛 = 放行
    ratelimit.clear_login_failures(email)
