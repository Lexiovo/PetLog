"""
Vlog API 集成测试 — TestClient + demo 账号；拦截 LLM/视觉/ffmpeg，不触网。
覆盖：任务化分析→落库可见、generate 只读快照、**生成不限次数（配额已摘除）**、camelCase 契约。
"""
from types import SimpleNamespace

import pytest

from app.services import behavior_pipeline, cat_monitor, video_editor, vision


def samples_for(duration=600, step=5):
    out = []
    t = 0
    while t < duration:
        active = (100 <= t < 300) or (500 <= t < 600)
        out.append(SimpleNamespace(
            t=float(t),
            motion_ratio=0.3 if active else 0.0,
            cat_ratio=0.2,
            has_motion=active,
            has_cat=True,
        ))
        t += step
    return out


@pytest.fixture()
def fake_pipeline(monkeypatch):
    """拦截视觉/LLM/剪辑/素材发现：管线跑真逻辑，外部依赖全假。"""
    calls = {"llm": 0, "generate": 0}

    # 一天素材发现：两段假视频（08:00 / 12:00 墙钟）
    monkeypatch.setattr(
        "app.routers.vlog._get_source_videos",
        lambda: [{"path": "/tmp/fake_08_00.mp4", "start_sec": 8 * 3600.0},
                 {"path": "/tmp/fake_12_00.mp4", "start_sec": 12 * 3600.0}],
    )
    monkeypatch.setattr(behavior_pipeline.vision, "scan_video",
                        lambda p, sample_fps=None: samples_for())
    monkeypatch.setattr(behavior_pipeline.vision, "extract_frames_at",
                        lambda p, ts, out_dir=None, max_width=1280: [(t, f"/tmp/f{i}.jpg") for i, t in enumerate(ts)])
    monkeypatch.setattr(behavior_pipeline.cat_monitor, "encode_frame",
                        lambda p, max_width=1280: "ZmFrZQ==")

    def fake_mimo(frames_b64, prompt=None, retries=2):
        calls["llm"] += 1
        return {
            "behavior": "playing", "category": "normal", "confidence": 0.9,
            "description": "跑跳玩耍", "alert": False, "alert_level": "info",
            "highlight_score": 2,
        }

    monkeypatch.setattr(behavior_pipeline.cat_monitor, "call_mimo", fake_mimo)

    def fake_generate(segments, key_points, output_dir="output", fallback_video=None, add_bgm=True, output_name=None):
        calls["generate"] += 1
        return {
            "clips": [{"start": 8 * 3600.0 + 10, "end": 8 * 3600.0 + 20, "score": 2,
                       "behavior": "playing", "description": "",
                       "video_path": "/tmp/fake_08_00.mp4", "video_base_sec": 8 * 3600.0}],
            "output_path": f"{output_dir}/{output_name}",
            "total_sec": 10.0,
            "clip_count": 1,
        }

    monkeypatch.setattr(video_editor, "generate_daily_vlog", fake_generate)
    monkeypatch.setattr(behavior_pipeline.segmenter.settings, "LONG_STATIC_MIN_SEC", 100)
    return calls


def test_analyze_wait_persists_and_timeline_visible(client, demo_headers, fake_pipeline):
    res = client.post(
        "/api/vlog/analyze?wait=true", json={"petId": "cola"}, headers=demo_headers
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "done"
    assert body["petId"] == "cola"

    # 落库后 care 接口可见（今日默认过滤）
    tl = client.get("/api/pets/cola/timeline", headers=demo_headers)
    assert tl.status_code == 200
    rows = tl.json()
    ai_rows = [r for r in rows if r.get("source") == "ai"]
    assert ai_rows, f"AI 时间线行应可见: {rows}"
    # camelCase 契约字段
    assert {"id", "time", "type", "icon", "act", "source"} <= set(ai_rows[0])
    assert ai_rows[0]["type"] in ("rest", "play", "eat", "drink", "toilet", "active")

    al = client.get("/api/pets/cola/alerts", headers=demo_headers)
    assert al.status_code == 200


def test_analysis_response_camel_case_contract(client, demo_headers, fake_pipeline):
    res = client.post(
        "/api/vlog/analyze?wait=true", json={"petId": "cola"}, headers=demo_headers
    )
    analysis = res.json()["analysis"]
    stats = analysis["stats"]
    assert {"videoDurationSec", "llmCalls", "motionPct", "totalSec"} <= set(stats)
    for entry in analysis["timeline"]:
        assert {"timestamp", "timeStr", "behavior", "confidence", "alert", "alertLevel", "highlightScore"} <= set(entry)
    for a in analysis["alerts"]:
        assert {"id", "level", "icon", "title", "desc", "time"} <= set(a)
        assert a["level"] in ("warn", "danger")


def test_get_analysis_endpoint(client, demo_headers, fake_pipeline):
    client.post("/api/vlog/analyze?wait=true", json={"petId": "cola"}, headers=demo_headers)
    res = client.get("/api/vlog/analysis?petId=cola", headers=demo_headers)
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "done"
    assert body["analysis"] is not None
    assert body["analysis"]["stats"]["llmCalls"] >= 0


def test_generate_requires_analysis(client, demo_headers, fake_pipeline):
    res = client.post("/api/vlog/generate", json={"petId": "cola"}, headers=demo_headers)
    assert res.status_code == 409
    assert "分析" in res.json()["detail"]


def test_generate_reads_snapshot_without_llm(client, demo_headers, fake_pipeline):
    client.post("/api/vlog/analyze?wait=true", json={"petId": "cola"}, headers=demo_headers)
    llm_before = fake_pipeline["llm"]

    res = client.post("/api/vlog/generate", json={"petId": "cola"}, headers=demo_headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["videoUrl"].startswith("/api/vlog/video/")
    assert body["clipCount"] == 1
    assert fake_pipeline["llm"] == llm_before  # generate 不再调 LLM


def test_generate_has_no_daily_limit(client, demo_headers, fake_pipeline):
    """回归：每账号每天 5 次的配额已摘除——连续生成全部 200。"""
    client.post("/api/vlog/analyze?wait=true", json={"petId": "cola"}, headers=demo_headers)
    for i in range(6):  # 旧限制测试账号 5 次/天，第 6 次必 429
        res = client.post("/api/vlog/generate", json={"petId": "cola"}, headers=demo_headers)
        assert res.status_code == 200, f"第 {i+1} 次生成被限: {res.text}"
    assert fake_pipeline["generate"] == 6


def test_analyze_respects_global_llm_budget(client, demo_headers, fake_pipeline, monkeypatch):
    from app.services import llm_budget

    monkeypatch.setattr(llm_budget.settings, "LLM_DAILY_BUDGET", 1)
    res = client.post(
        "/api/vlog/analyze?wait=true", json={"petId": "cola"}, headers=demo_headers
    )
    assert res.json()["analysis"]["stats"]["llmCalls"] == 1


def test_pet_ownership_isolated(client, demo_headers, fake_pipeline):
    """他人宠物 → 404"""
    res = client.post(
        "/api/vlog/analyze?wait=true", json={"petId": "not-exist"}, headers=demo_headers
    )
    assert res.status_code == 404


def test_timeline_date_filter(client, demo_headers, fake_pipeline):
    client.post("/api/vlog/analyze?wait=true", json={"petId": "cola"}, headers=demo_headers)
    today = client.get("/api/pets/cola/timeline", headers=demo_headers).json()
    all_rows = client.get("/api/pets/cola/timeline?date=all", headers=demo_headers).json()
    assert len(all_rows) >= len(today)
