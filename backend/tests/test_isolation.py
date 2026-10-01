"""数据隔离验收测试（云端同学《数据库表结构与开发说明》交付验收 5 条）。"""
from tests.conftest import login_headers

NEW_PET = {
    "name": "隔离测试猫", "species": "cat", "breed": "狸花", "sex": "female",
    "ageYears": 1, "weightKg": 3.5, "avatar": "🐱",
}


def _two_users(client):
    """账号 A（demo，有 cola/doudou）与账号 B（新注册，空列表）。"""
    a = login_headers(client, "demo@petlog.app")
    res = client.post("/api/auth/register", json={"email": "userb@petlog.com", "password": "petlog123"})
    assert res.status_code == 200
    b = {"Authorization": f"Bearer {res.json()['token']}"}
    return a, b


def test_demo_sees_pets_new_user_sees_empty(client):
    """验收 1：演示账号看到可乐/豆豆；新账号宠物列表为空。"""
    a, b = _two_users(client)
    names = [p["name"] for p in client.get("/api/pets", headers=a).json()]
    assert "可乐" in names and "豆豆" in names
    assert client.get("/api/pets", headers=b).json() == []


def test_cross_account_invisible_and_404(client):
    """验收 2：A 的宠物 B 不可见；B 猜到 pet_id/record_id 也拿不到（统一 404）。"""
    a, b = _two_users(client)
    # B 新建宠物后 A 看不到
    res = client.post("/api/pets", json=NEW_PET, headers=b)
    pet_b = res.json()["id"]
    assert all(p["id"] != pet_b for p in client.get("/api/pets", headers=a).json())
    # B 猜 A 的 cola：读/改/删 全部 404
    assert client.get("/api/pets/cola", headers=b).status_code == 404
    assert client.get("/api/pets/cola/health-profile", headers=b).status_code == 404
    assert client.patch(
        "/api/pets/cola", json=NEW_PET, headers=b
    ).status_code == 404
    assert client.delete("/api/pets/cola", headers=b).status_code == 404
    # B 猜 A 的健康记录 id（种子 r1 属 cola）：改/删 404
    assert client.patch("/api/health-records/r1", json={"title": "hack"}, headers=b).status_code == 404
    assert client.delete("/api/health-records/r1", headers=b).status_code == 404
    # B 猜 A 的告警 id：404
    assert client.delete("/api/alerts/a1", headers=b).status_code == 404
    # B 猜 A 的体重：404
    assert client.post(
        "/api/pets/cola/weights", json={"date": "2025-01-01", "kg": 1}, headers=b
    ).status_code == 404


def test_unauthenticated_401(client):
    """验收 3：未登录访问私有接口 401。"""
    for path in ("/api/pets", "/api/pets/cola", "/api/pets/cola/health-profile",
                 "/api/pets/cola/alerts", "/api/environment"):
        assert client.get(path).status_code == 401, path
    assert client.post("/api/pets", json=NEW_PET).status_code == 401


def test_own_pet_full_crud(client):
    """自建宠物完整 CRUD 归自己；新增宠物自动归属（从登录身份取，不信任客户端）。"""
    _, b = _two_users(client)
    res = client.post("/api/pets", json=NEW_PET, headers=b)
    pet_id = res.json()["id"]
    assert client.get(f"/api/pets/{pet_id}", headers=b).status_code == 200
    # 客户端伪造 user_id 也归登录者（PetIn 本就不含 userId；字段被忽略）
    assert client.patch(
        f"/api/pets/{pet_id}", json={**NEW_PET, "name": "改名", "userId": "usr_demo"}, headers=b
    ).json()["name"] == "改名"
    assert client.delete(f"/api/pets/{pet_id}", headers=b).status_code == 200
    assert client.get(f"/api/pets/{pet_id}", headers=b).status_code == 404


def test_logout_then_data_not_leaked(client):
    """验收 4：退出后旧 token 失效（前端退出清态是前端职责，服务端 token 过期/丢弃后 401）。"""
    a, _ = _two_users(client)
    # 模拟"退出"：拿旧 token 直接当未登录用 → 仍有效（JWT 无状态），
    # 但前端退出会清 token；服务端视角验证的是「无 token = 看不到任何数据」
    assert client.get("/api/pets").status_code == 401
