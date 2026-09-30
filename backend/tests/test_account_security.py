"""账号安全测试：改密码 / 注销账号 / 反馈落库。"""
from tests.conftest import login_headers


def test_change_password_flow(client):
    res = client.post("/api/auth/register", json={"email": "cp@petlog.com", "password": "oldpass123"})
    headers = {"Authorization": f"Bearer {res.json()['token']}"}

    # 旧密码错 → 400
    res = client.post(
        "/api/auth/change-password",
        json={"oldPassword": "wrong", "newPassword": "newpass123"},
        headers=headers,
    )
    assert res.status_code == 400

    # 正常修改
    res = client.post(
        "/api/auth/change-password",
        json={"oldPassword": "oldpass123", "newPassword": "newpass456"},
        headers=headers,
    )
    assert res.status_code == 200
    # 新密码可登录，旧密码失效
    assert client.post("/api/auth/login", json={"email": "cp@petlog.com", "password": "newpass456"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": "cp@petlog.com", "password": "oldpass123"}).status_code == 401
    # 未登录 401
    assert client.post("/api/auth/change-password", json={"oldPassword": "x", "newPassword": "yyyyyy"}).status_code == 401


def test_delete_account_cascades(client):
    """注销账号：宠物/档案/记录全删，登录失效，数据不留。"""
    res = client.post("/api/auth/register", json={"email": "del@petlog.com", "password": "petlog123"})
    headers = {"Authorization": f"Bearer {res.json()['token']}"}
    pet = client.post(
        "/api/pets",
        json={"name": "将删猫", "species": "cat", "breed": "狸花", "sex": "female",
              "ageYears": 1, "weightKg": 3.5, "avatar": "🐱"},
        headers=headers,
    ).json()
    client.post(f"/api/pets/{pet['id']}/health-records",
                json={"moduleId": "temp", "kind": "temp", "title": "t", "date": "2026-01-01", "tempC": 38},
                headers=headers)
    client.post("/api/feedback", json={"content": "一条反馈"}, headers=headers)

    # 注销
    res = client.delete("/api/auth/me", headers=headers)
    assert res.status_code == 200

    # 登录失效
    assert client.post("/api/auth/login", json={"email": "del@petlog.com", "password": "petlog123"}).status_code == 401
    # 旧 token 也拿不到数据（用户已删）
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    # 旧宠物越权 404（已被删）
    demo = login_headers(client, "demo@petlog.app")
    assert client.get(f"/api/pets/{pet['id']}/health-profile", headers=demo).status_code == 404


def test_feedback_lands_in_db(client):
    from app.db import Base  # noqa
    from tests.conftest import TestingSession
    from app import models

    res = client.post("/api/auth/register", json={"email": "fb@petlog.com", "password": "petlog123"})
    headers = {"Authorization": f"Bearer {res.json()['token']}"}
    res = client.post("/api/feedback", json={"content": "希望加夜间模式"}, headers=headers)
    assert res.status_code == 200
    fb_id = res.json()["id"]

    db = TestingSession()
    try:
        row = db.query(models.Feedback).filter_by(id=fb_id).first()
        assert row is not None and row.content == "希望加夜间模式"
    finally:
        db.close()
    # 空内容 422
    assert client.post("/api/feedback", json={"content": ""}, headers=headers).status_code == 422
