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


def test_ac_control_requires_mi_binding(client):
    """空调控制权限：必须绑定米家账号 + 有 ac_partner 设备（无测试账号特判）。"""
    # 普通账号：没绑米家 → 403
    u, _ = _user_with_pet(client, "ac-u@petlog.com")
    res = client.post("/api/environment/ac", json={"on": True}, headers=u)
    assert res.status_code == 403
    assert "米家账号" in res.json()["detail"]
    res = client.post("/api/environment/climate/auto", json={"tempC": 30}, headers=u)
    assert res.status_code == 403
    # 演示账号：不再有特判，同样 403
    demo = login_headers(client, "demo@petlog.app")
    assert client.post("/api/environment/ac", json={"on": False}, headers=demo).status_code == 403


def test_ac_control_ok_with_binding(client, bound_mi_account):
    """已绑定米家账号 + ac_partner 设备 → 控制走真实下发通道。"""
    demo = login_headers(client, "demo@petlog.app")
    fake = bound_mi_account
    fake.calls.clear()
    res = client.post("/api/environment/ac", json={"on": True}, headers=demo)
    assert res.status_code == 200
    assert any(c[0] == "set_prop" and c[1] == "did-ac" for c in fake.calls)


def test_sensor_device_read_fallback(client, bound_mi_account):
    """温湿度读数走绑定的传感器/净化器真实属性映射。"""
    demo = login_headers(client, "demo@petlog.app")
    fake = bound_mi_account
    # 净化器 xiaomi.airp.ua3 → siid=3，温度 piid=7、湿度 piid=1
    fake.props[("did-pur", 3, 7)] = 29.0
    fake.props[("did-pur", 3, 1)] = 55.0
    fake.calls.clear()
    res = client.post("/api/environment/climate/auto", json={"tempC": 29}, headers=demo)
    assert res.status_code == 200
    assert res.json()["decision"] is True  # 29℃ ≥ 28 应开空调
    reads = [c for c in fake.calls if c[0] == "get_prop" and c[1] == "did-pur"]
    assert reads, "未读净化器温湿度"
    assert reads[0][2] == (3, 7)  # 按 model 映射的温度属性


def test_sensor_model_prop_mapping():
    """传感器 siid/piid 按设备 model 自动映射（净化器 3/7、3/1；未收录机型回退默认）。"""
    from app.services.xiaomi_cloud import DEFAULT_SENSOR_PROPS, SENSOR_PROPS_BY_MODEL

    t_sid, t_pid, h_sid, h_pid = SENSOR_PROPS_BY_MODEL["xiaomi.airp.ua3"]
    assert (t_sid, t_pid) == (3, 7) and (h_sid, h_pid) == (3, 1)
    # 未收录机型用默认（温湿度计口径 2/1、2/2）
    assert DEFAULT_SENSOR_PROPS == (2, 1, 2, 2)
