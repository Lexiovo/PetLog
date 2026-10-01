"""测试账号 + AI 每日配额测试（数据隔离后：配额按登录账号计，且需拥有宠物）。"""
from tests.conftest import login_headers

from app.config import settings


def _register_and_pet(client, email: str) -> tuple[dict, str]:
    """注册一个普通账号并建一只宠物 → (headers, pet_id)。"""
    res = client.post("/api/auth/register", json={"email": email, "password": "petlog123"})
    assert res.status_code == 200, res.text
    headers = {"Authorization": f"Bearer {res.json()['token']}"}
    res = client.post(
        "/api/pets",
        json={"name": "测试猫", "species": "cat", "breed": "狸花", "sex": "female",
              "ageYears": 1, "weightKg": 3.5, "avatar": "🐱"},
        headers=headers,
    )
    assert res.status_code == 200, res.text
    return headers, res.json()["id"]


def test_test_accounts_can_login(client):
    for i in range(1, 6):
        res = client.post(
            "/api/auth/login", json={"email": f"test{i}@petlog.com", "password": "petlog123"}
        )
        assert res.status_code == 200, f"test{i} 登录失败: {res.text}"
        assert res.json()["user"]["email"] == f"test{i}@petlog.com"
    # 错密码统一 401
    res = client.post("/api/auth/login", json={"email": "test1@petlog.com", "password": "wrong"})
    assert res.status_code == 401


def test_insight_quota_limit_per_user(client, monkeypatch):
    monkeypatch.setattr(settings, "QUOTA_INSIGHT_PER_DAY", 2)
    headers, pet_id = _register_and_pet(client, "quota1@petlog.com")
    assert client.post(f"/api/pets/{pet_id}/insight/refresh", headers=headers).status_code == 200
    assert client.post(f"/api/pets/{pet_id}/insight/refresh", headers=headers).status_code == 200
    res = client.post(f"/api/pets/{pet_id}/insight/refresh", headers=headers)
    assert res.status_code == 429
    assert "AI 健康分析" in res.json()["detail"]


def test_test_account_gets_multiplied_quota(client, monkeypatch):
    monkeypatch.setattr(settings, "QUOTA_INSIGHT_PER_DAY", 2)
    monkeypatch.setattr(settings, "QUOTA_TEST_MULTIPLIER", 5)
    headers = login_headers(client, "test2@petlog.com")
    # test2 是测试账号（自带 cola 数据权限? 否——cola 属 demo；用 demo 的宠物不可）→ 自建宠物
    res = client.post(
        "/api/pets",
        json={"name": "猫", "species": "cat", "breed": "英短", "sex": "male",
              "ageYears": 1, "weightKg": 4, "avatar": "🐱"},
        headers=headers,
    )
    pet_id = res.json()["id"]
    # 测试账号额度 = 2 × 5 = 10
    for i in range(10):
        res = client.post(f"/api/pets/{pet_id}/insight/refresh", headers=headers)
        assert res.status_code == 200, f"第{i + 1}次应成功: {res.text}"
    res = client.post(f"/api/pets/{pet_id}/insight/refresh", headers=headers)
    assert res.status_code == 429


def test_climate_quota_separate_bucket(client, monkeypatch):
    monkeypatch.setattr(settings, "QUOTA_CLIMATE_PER_DAY", 1)
    monkeypatch.setattr(settings, "QUOTA_INSIGHT_PER_DAY", 0)  # insight 已 0
    headers, _ = _register_and_pet(client, "quota2@petlog.com")
    # 空调控制权限：绑定空调伴侣后放行
    client.post(
        "/api/devices",
        json={"provider": "xiaomi", "providerDeviceId": "did-quota2",
              "deviceType": "ac_partner", "displayName": "空调"},
        headers=headers,
    )
    # climate 与 insight 是独立桶
    res = client.post("/api/environment/climate/auto", json={"tempC": 30}, headers=headers)
    assert res.status_code == 200
    res = client.post("/api/environment/climate/auto", json={"tempC": 30}, headers=headers)
    assert res.status_code == 429
    assert "AI 联动巡检" in res.json()["detail"]


def test_seed_idempotent(client):
    """重复启动不产生重复测试账号。"""
    from app import models
    from app.seed import seed_users_if_empty
    from tests.conftest import TestingSession

    db = TestingSession()
    try:
        count = db.query(models.User).filter(models.User.email.like("test%@petlog.com")).count()
        seed_users_if_empty(db)
        seed_users_if_empty(db)
        after = db.query(models.User).filter(models.User.email.like("test%@petlog.com")).count()
        assert count == after == 5
    finally:
        db.close()
