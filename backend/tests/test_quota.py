"""测试账号 + AI 每日配额测试。"""
from app.config import settings


def _login(client, email):
    res = client.post("/api/auth/login", json={"email": email, "password": "petlog123"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}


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


def test_insight_quota_anon_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "QUOTA_INSIGHT_PER_DAY", 2)
    # 未登录：匿名桶 2 次
    assert client.post("/api/pets/cola/insight/refresh").status_code == 200
    assert client.post("/api/pets/cola/insight/refresh").status_code == 200
    res = client.post("/api/pets/cola/insight/refresh")
    assert res.status_code == 429
    assert "AI 健康分析" in res.json()["detail"]


def test_test_account_gets_multiplied_quota(client, monkeypatch):
    monkeypatch.setattr(settings, "QUOTA_INSIGHT_PER_DAY", 2)
    monkeypatch.setattr(settings, "QUOTA_TEST_MULTIPLIER", 5)
    headers = _login(client, "test2@petlog.com")
    # 测试账号额度 = 2 × 5 = 10，与匿名桶独立
    for i in range(10):
        res = client.post("/api/pets/cola/insight/refresh", headers=headers)
        assert res.status_code == 200, f"第{i + 1}次应成功: {res.text}"
    res = client.post("/api/pets/cola/insight/refresh", headers=headers)
    assert res.status_code == 429


def test_climate_quota_separate_bucket(client, monkeypatch):
    monkeypatch.setattr(settings, "QUOTA_CLIMATE_PER_DAY", 1)
    monkeypatch.setattr(settings, "QUOTA_INSIGHT_PER_DAY", 0)  # insight 已 0
    # climate 与 insight 是独立桶
    res = client.post("/api/environment/climate/auto", json={"tempC": 30})
    assert res.status_code == 200
    res = client.post("/api/environment/climate/auto", json={"tempC": 30})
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
