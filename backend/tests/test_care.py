"""看护模块接口测试。"""


def test_status(client, demo_headers):
    res = client.get("/api/pets/cola/status", headers=demo_headers)
    assert res.status_code == 200
    st = res.json()
    assert st["behavior"] == "rest" and st["source"] == "AI 行为识别"
    assert "updatedAt" in st


def test_alerts_and_dismiss(client, demo_headers):
    alerts = client.get("/api/pets/cola/alerts", headers=demo_headers).json()
    assert len(alerts) == 2
    res = client.delete(f"/api/alerts/{alerts[0]['id']}", headers=demo_headers)
    assert res.status_code == 200
    after = client.get("/api/pets/cola/alerts", headers=demo_headers).json()
    assert len(after) == 1
    assert all(a["id"] != alerts[0]["id"] for a in after)


def test_timeline_sorted_desc(client, demo_headers):
    tl = client.get("/api/pets/cola/timeline", headers=demo_headers).json()
    assert len(tl) == 3
    times = [t["time"] for t in tl]
    assert times == sorted(times, reverse=True)
    res = client.post(
        "/api/pets/cola/timeline",
        json={"time": "12:00", "type": "drink", "icon": "💧", "act": "饮水"},
        headers=demo_headers,
    )
    assert res.status_code == 200
    tl2 = client.get("/api/pets/cola/timeline", headers=demo_headers).json()
    assert tl2[0]["act"] == "饮水"


def test_environment_unbound_is_empty(client, demo_headers):
    """未绑定米家账号 → 环境读数全为 null，不写死演示值。"""
    env = client.get("/api/environment", headers=demo_headers).json()
    assert env["tempC"] is None and env["humidity"] is None
    assert env["acOn"] is None and env["purifierOn"] is None
    assert env["airQuality"] is None
    # 未绑定时控空调被权限闸门拦下
    res = client.post("/api/environment/ac", json={"on": False}, headers=demo_headers)
    assert res.status_code == 403
    assert "米家账号" in res.json()["detail"]


def test_environment_reads_real_devices(client, demo_headers, bound_mi_account):
    """已绑定米家账号 + 设备 → 读真实设备状态（假 client，非真机）。"""
    fake = bound_mi_account
    # 预置读数：净化器温湿度 (3,7)/(3,1)、空气质量 (3,4)…
    fake.props[("did-pur", 3, 7)] = 25.6
    fake.props[("did-pur", 3, 1)] = 48.0
    fake.props[("did-pur", 3, 4)] = 6      # pm2.5
    fake.props[("did-pur", 3, 8)] = 484    # co2
    fake.props[("did-pur", 3, 9)] = 12     # tvoc
    fake.props[("did-pur", 3, 10)] = 2     # hcho (int)
    fake.props[("did-pur", 4, 1)] = 64     # filterLife
    fake.props[("did-ac", 2, 1)] = True    # 空调开
    fake.props[("did-pur", 2, 1)] = True   # 净化器开

    env = client.get("/api/environment", headers=demo_headers).json()
    assert env["tempC"] == 25.6 and env["humidity"] == 48.0
    assert env["acOn"] is True and env["purifierOn"] is True
    assert env["airQuality"]["pm25"] == 6.0
    assert env["airQuality"]["co2"] == 484.0


def test_ac_toggle_calls_cloud(client, demo_headers, bound_mi_account):
    """开关空调走真实下发通道（假 client 记录调用）。"""
    fake = bound_mi_account
    fake.calls.clear()
    res = client.post("/api/environment/ac", json={"on": True, "tempC": 24}, headers=demo_headers)
    assert res.status_code == 200 and res.json()["acOn"] is True
    sets = [c for c in fake.calls if c[0] == "set_prop"]
    assert sets, "未调用 miot_set_prop"
    assert sets[0][1] == "did-ac" and sets[0][2] == (2, 1) and sets[0][3] is True


def test_climate_auto_real_control(client, demo_headers, bound_mi_account):
    """AI 巡检：≥28℃ 判开 → 真实下发空调开启。"""
    fake = bound_mi_account
    fake.props[("did-ac", 2, 1)] = False
    fake.calls.clear()
    res = client.post("/api/environment/climate/auto", json={"tempC": 30}, headers=demo_headers)
    assert res.status_code == 200
    data = res.json()
    assert data["tempC"] == 30
    assert data["decision"] is True and data["acOn"] is True
    assert data["control"] == "xiaomi-cloud"
    assert "28" in data["detail"]
    sets = [c for c in fake.calls if c[0] == "set_prop"]
    assert any(c[1] == "did-ac" and c[3] is True for c in sets)

    # 低温 → 判断关空调
    fake.calls.clear()
    res = client.post("/api/environment/climate/auto", json={"tempC": 24}, headers=demo_headers)
    data = res.json()
    assert data["decision"] is False and data["acOn"] is False

"""看护模块接口测试。"""
