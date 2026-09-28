"""设备绑定测试（表结构文档第二批：devices / pet_device_bindings）。"""
from tests.conftest import login_headers

DEVICE = {
    "provider": "xiaomi",
    "providerDeviceId": "did-123456",
    "deviceType": "ac_partner",
    "displayName": "客厅空调伴侣",
}

NEW_PET = {
    "name": "设备测试猫", "species": "cat", "breed": "狸花", "sex": "female",
    "ageYears": 1, "weightKg": 3.5, "avatar": "🐱",
}


def _user_with_pet(client, email: str) -> tuple[dict, str]:
    res = client.post("/api/auth/register", json={"email": email, "password": "petlog123"})
    assert res.status_code == 200, res.text
    h = {"Authorization": f"Bearer {res.json()['token']}"}
    pet_id = client.post("/api/pets", json=NEW_PET, headers=h).json()["id"]
    return h, pet_id


def test_device_crud_and_isolation(client):
    a, pet_a = _user_with_pet(client, "dev-a@petlog.com")
    b, _ = _user_with_pet(client, "dev-b@petlog.com")
    dev = client.post("/api/devices", json=DEVICE, headers=a).json()
    assert dev["deviceType"] == "ac_partner" and dev["boundPetCount"] == 0
    # A 只见自己的设备；B 看不到
    assert len(client.get("/api/devices", headers=a).json()) == 1
    assert client.get("/api/devices", headers=b).json() == []
    # 同一台设备不能重复登记
    assert client.post("/api/devices", json=DEVICE, headers=b).status_code == 409
    # B 猜设备 id：读不到也删不掉
    assert client.delete(f"/api/devices/{dev['id']}", headers=b).status_code == 404
    # 删除级联解除绑定
    client.post(f"/api/pets/{pet_a}/devices/{dev['id']}/bind", headers=a)
    assert client.delete(f"/api/devices/{dev['id']}", headers=a).status_code == 200
    assert client.get(f"/api/pets/{pet_a}/devices", headers=a).json() == []


def test_bind_same_account_and_multi_pet(client):
    """绑定要求同账号；一台设备可关联多只宠物。"""
    a, pet1 = _user_with_pet(client, "bind-a@petlog.com")
    b, pet_b = _user_with_pet(client, "bind-b@petlog.com")
    dev = client.post("/api/devices", json={**DEVICE, "providerDeviceId": "did-multi"}, headers=a).json()
    # 跨账号绑定：B 拿 A 的设备绑自己的宠物 → 404
    assert client.post(f"/api/pets/{pet_b}/devices/{dev['id']}/bind", headers=b).status_code == 404
    # 同账号绑第二只宠物
    pet2 = client.post("/api/pets", json={**NEW_PET, "name": "第二只"}, headers=a).json()["id"]
    assert client.post(f"/api/pets/{pet1}/devices/{dev['id']}/bind", headers=a).status_code == 200
    assert client.post(f"/api/pets/{pet2}/devices/{dev['id']}/bind", headers=a).status_code == 200
    d = client.get("/api/devices", headers=a).json()[0]
    assert d["boundPetCount"] == 2
    # 解绑一只，另一只不受影响
    client.delete(f"/api/pets/{pet1}/devices/{dev['id']}/bind", headers=a)
    assert client.get(f"/api/pets/{pet2}/devices", headers=a).json()[0]["id"] == dev["id"]


def test_ac_control_requires_bound_device_or_test_account(client):
    """空调控制权限：普通账号需绑定 ac_partner；测试账号直接放行（授权演示）。"""
    import json as _json

    # 普通账号无空调设备 → 403
    u, _ = _user_with_pet(client, "ac-u@petlog.com")
    res = client.post("/api/environment/ac", json={"on": True}, headers=u)
    assert res.status_code == 403
    res = client.post("/api/environment/climate/auto", json={"tempC": 30}, headers=u)
    assert res.status_code == 403
    # 绑定空调伴侣后放行
    dev = client.post(
        "/api/devices",
        json={**DEVICE, "providerDeviceId": "did-ac-u", "deviceType": "ac_partner"},
        headers=u,
    ).json()
    assert client.post("/api/environment/ac", json={"on": True}, headers=u).status_code == 200
    _ = dev
    # 测试账号（demo）直接放行
    demo = login_headers(client, "demo@petlog.app")
    assert client.post("/api/environment/ac", json={"on": False}, headers=demo).status_code == 200


def test_sensor_device_read_fallback(client):
    """温湿度计绑定后 climate_auto 正常运行（米家未配置时回退库存温度，不报错）。"""
    u, _ = _user_with_pet(client, "sensor-u@petlog.com")
    client.post(
        "/api/devices",
        json={"provider": "xiaomi", "providerDeviceId": "did-ht-1",
              "deviceType": "sensor", "displayName": "客厅温湿度计"},
        headers=u,
    )
    # 控制空调还需绑定空调伴侣（权限门口径）
    client.post(
        "/api/devices",
        json={"provider": "xiaomi", "providerDeviceId": "did-ac-s",
              "deviceType": "ac_partner", "displayName": "空调伴侣"},
        headers=u,
    )
    res = client.post("/api/environment/climate/auto", json={"tempC": 29}, headers=u)
    assert res.status_code == 200
    assert res.json()["decision"] is True  # 29℃ ≥ 28 应开空调（本地 mock 控制）


def test_sensor_model_prop_mapping():
    """传感器 siid/piid 按设备 model 自动映射（净化器 3/7、3/1；未收录机型回退 env 配置）。"""
    from app.config import settings
    from app.services.xiaomi_cloud import SENSOR_PROPS_BY_MODEL

    t_sid, t_pid, h_sid, h_pid = SENSOR_PROPS_BY_MODEL["xiaomi.airp.ua3"]
    assert (t_sid, t_pid) == (3, 7) and (h_sid, h_pid) == (3, 1)
    # 未收录机型用 env 默认（温湿度计口径 2/1、2/2）
    assert (settings.XIAOMI_SENSOR_TEMP_SIID, settings.XIAOMI_SENSOR_TEMP_PIID) == (2, 1)
    assert (settings.XIAOMI_SENSOR_HUM_SIID, settings.XIAOMI_SENSOR_HUM_PIID) == (2, 2)
