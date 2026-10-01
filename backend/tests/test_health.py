"""健康档案接口测试：CRUD / 体重同步 / 模块 detail / 级联删除 / insight。"""


def test_profile_shape_and_module_details(client, demo_headers):
    res = client.get("/api/pets/cola/health-profile", headers=demo_headers)
    assert res.status_code == 200
    p = res.json()
    assert p["petId"] == "cola"
    assert p["insight"]["summary"]
    assert len(p["weightLog"]) == 12
    ids = [m["id"] for m in p["modules"]]
    assert ids[0] == "weight" and ids[-1] == "export"
    weight_mod = next(m for m in p["modules"] if m["id"] == "weight")
    assert "12 条" in weight_mod["detail"]  # 体重 detail 走 weightLog 特判
    assert any(r["kind"] == "vaccine" and r["nextDueDate"] for r in p["records"])  # 种子日期动态生成


def test_record_crud(client, demo_headers):
    body = {
        "moduleId": "temp", "kind": "temp", "title": "新体温",
        "date": "2025-09-10", "tempC": 38.6,
    }
    res = client.post("/api/pets/cola/health-records", json=body, headers=demo_headers)
    assert res.status_code == 200
    rec = res.json()
    assert rec["tempC"] == 38.6 and rec["kind"] == "temp"

    res = client.patch(f"/api/health-records/{rec['id']}", json={"tempC": 38.9, "note": "复测"}, headers=demo_headers)
    assert res.json()["tempC"] == 38.9 and res.json()["note"] == "复测"
    # kind 不可被 patch 改掉
    assert res.json()["kind"] == "temp"

    res = client.delete(f"/api/health-records/{rec['id']}", headers=demo_headers)
    assert res.status_code == 200
    profile = client.get("/api/pets/cola/health-profile", headers=demo_headers).json()
    assert not any(r["id"] == rec["id"] for r in profile["records"])


def test_weight_add_sync_and_trim(client, demo_headers):
    from datetime import date as date_cls, timedelta

    future = (date_cls.today() + timedelta(days=5)).isoformat()
    res = client.post("/api/pets/cola/weights", json={"date": future, "kg": 4.5}, headers=demo_headers)
    assert res.status_code == 200
    pet = client.get("/api/pets/cola", headers=demo_headers).json()
    assert pet["weightKg"] == 4.5  # 新增最新条 → 同步当前体重

    weights = client.get("/api/pets/cola/weights", headers=demo_headers).json()
    assert len(weights) == 13
    oldest = weights[0]["date"]  # 种子第一条（动态日期）
    # 编辑旧条不同步当前体重
    res = client.patch(f"/api/pets/cola/weights/{oldest}", json={"date": oldest, "kg": 3.0}, headers=demo_headers)
    assert res.json()["kg"] == 3.0
    assert client.get("/api/pets/cola", headers=demo_headers).json()["weightKg"] == 4.5
    # 删除最新条 → 回退次新（不等于 4.5）
    client.delete(f"/api/pets/cola/weights/{future}", headers=demo_headers)
    after = client.get("/api/pets/cola", headers=demo_headers).json()["weightKg"]
    assert after != 4.5


def test_custom_module_and_cascade_delete(client, demo_headers):
    res = client.post("/api/pets/cola/health-modules", json={"emoji": "💊", "title": "用药记录"}, headers=demo_headers)
    assert res.status_code == 200
    mod = res.json()
    assert mod["custom"] is True
    profile = client.get("/api/pets/cola/health-profile", headers=demo_headers).json()
    ids = [m["id"] for m in profile["modules"]]
    assert ids[-2] == mod["id"] and ids[-1] == "export"  # 插在导出前

    rec = client.post(
        "/api/pets/cola/health-records",
        json={"moduleId": mod["id"], "kind": "note", "title": "阿莫西林", "date": "2025-09-01"},
        headers=demo_headers,
    ).json()
    client.delete(f"/api/pets/cola/health-modules/{mod['id']}", headers=demo_headers)
    profile = client.get("/api/pets/cola/health-profile", headers=demo_headers).json()
    assert mod["id"] not in [m["id"] for m in profile["modules"]]
    assert rec["id"] not in [r["id"] for r in profile["records"]]  # 级联删除


def test_preset_module_not_deletable(client, demo_headers):
    res = client.delete("/api/pets/cola/health-modules/vaccine", headers=demo_headers)
    assert res.status_code == 400


def test_insight_refresh_overdue_vaccine(client, demo_headers):
    # 把 cola 的疫苗 nextDueDate 改成过去的日期 → refresh 应出 danger/P0
    profile = client.get("/api/pets/cola/health-profile", headers=demo_headers).json()
    rec = next(r for r in profile["records"] if r["kind"] == "vaccine")
    client.patch(f"/api/health-records/{rec['id']}", json={"nextDueDate": "2020-01-01"}, headers=demo_headers)

    res = client.post("/api/pets/cola/insight/refresh", headers=demo_headers)
    assert res.status_code == 200
    ins = res.json()
    assert ins["priority"] == "P0"
    assert ins["score"] < 8
    assert any(s["level"] == "danger" for s in ins["signals"])
    assert ins["source"] == "mock"


def test_export_pdf(client, demo_headers):
    """一键导出：返回真 PDF 文件；越权 404。"""
    res = client.get("/api/pets/cola/export", headers=demo_headers)
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert res.content[:5] == b"%PDF-"  # 真 PDF 文件头
    assert len(res.content) > 1000  # 有实际内容
    # 越权：test1 猜 cola 的导出 → 404
    from tests.conftest import login_headers

    h = login_headers(client, "test1@petlog.com")
    assert client.get("/api/pets/cola/export", headers=h).status_code == 404
    # 未登录 401
    assert client.get("/api/pets/cola/export").status_code == 401
