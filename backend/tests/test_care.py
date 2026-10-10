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


def test_environment_and_ac_toggle(client, demo_headers):
    env = client.get("/api/environment", headers=demo_headers).json()
    # 未配米家云/无传感器 → 温湿度为 null（不写死演示值）
    assert env["tempC"] is None and env["humidity"] is None
    assert env["acOn"] is False  # 默认关闭
    res = client.post("/api/environment/ac", json={"on": False}, headers=demo_headers)
    assert res.json()["acOn"] is False
    assert client.get("/api/environment", headers=demo_headers).json()["acOn"] is False


def test_climate_auto_local_fallback(client, demo_headers):
    """未配置米家云时：AI 巡检走本地规则（≥28℃ 开），控制回退本地 mock。"""
    res = client.post("/api/environment/climate/auto", json={"tempC": 30}, headers=demo_headers)
    assert res.status_code == 200
    data = res.json()
    assert data["tempC"] == 30
    assert data["decision"] is True
    assert data["acOn"] is True
    assert data["control"] == "local-mock"
    assert "28" in data["detail"]

    # 低温 → 判断关空调
    res = client.post("/api/environment/climate/auto", json={"tempC": 24}, headers=demo_headers)
    data = res.json()
    assert data["decision"] is False and data["acOn"] is False
