"""
Vlog API 集成测试 — TestClient + demo 账号；拦截 LLM/视觉/ffmpeg，不触网。
覆盖：任务化分析→落库可见、generate 只读快照、**生成不限次数（配额已摘除）**、camelCase 契约。
"""
from types import SimpleNamespace

import pytest

from app.services import behavior_pipeline, cat_monitor, video_editor, vision
from tests.conftest import login_headers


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
        import os

        os.makedirs(output_dir, exist_ok=True)
        with open(f"{output_dir}/{output_name}", "wb") as f:
            f.write(b"fake-mp4")  # 产出真文件：删除/读取断言可验证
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


# ─── 往期回放 + 账号隔离 ───
def test_generate_persists_vlog_record_with_user_dir(client, demo_headers, fake_pipeline):
    """生成即落往期回放（持久化），视频 URL 按账号分目录。"""
    client.post("/api/vlog/analyze?wait=true", json={"petId": "cola"}, headers=demo_headers)
    res = client.post("/api/vlog/generate", json={"petId": "cola"}, headers=demo_headers)
    video_url = res.json()["videoUrl"]
    assert video_url.startswith("/api/vlog/video/usr_demo/")  # <user_id>/<file>

    rows = client.get("/api/vlogs", headers=demo_headers).json()
    assert len(rows) == 1
    r = rows[0]
    assert r["date"] and r["dateLabel"]  # 日期 + 展示文案（10月9日等）
    assert r["videoUrl"] == video_url
    assert r["clipCount"] == 1


def test_vlog_history_skips_missing_video_without_deleting_record(client, demo_headers, fake_pipeline):
    """旧 Pod 丢失的 MP4 不应继续出现在可播放列表里。"""
    from app.routers.vlog import _vlog_dir

    client.post("/api/vlog/analyze?wait=true", json={"petId": "cola"}, headers=demo_headers)
    res = client.post("/api/vlog/generate", json={"petId": "cola"}, headers=demo_headers)
    video_url = res.json()["videoUrl"]
    filename = video_url.rsplit("/", 1)[-1]
    rows = client.get("/api/vlogs", headers=demo_headers).json()
    assert len(rows) == 1

    (_vlog_dir("usr_demo") / filename).unlink()
    assert client.get("/api/vlogs", headers=demo_headers).json() == []

    # 只过滤列表，不删数据库记录；文件恢复后历史集锦可以重新显示。
    (_vlog_dir("usr_demo") / filename).write_bytes(b"fake-mp4")
    assert client.get("/api/vlogs", headers=demo_headers).json()[0]["id"] == rows[0]["id"]


def test_vlog_video_requires_owner(client, demo_headers, fake_pipeline):
    """账号隔离：他人目录的视频一律 404（不泄露存在性）。"""
    from app.routers.vlog import _vlog_dir

    d = _vlog_dir("usr_demo")
    (d / "secret.mp4").write_bytes(b"fake")

    # 本人可取（文件存在时 200；假字节流也返回 FileResponse）
    ok = client.get("/api/vlog/video/usr_demo/secret.mp4", headers=demo_headers)
    assert ok.status_code == 200

    # 他人 → 404
    other = login_headers(client, "test1@petlog.com")
    denied = client.get("/api/vlog/video/usr_demo/secret.mp4", headers=other)
    assert denied.status_code == 404


def test_vlog_video_rejects_path_traversal(client, demo_headers):
    res = client.get("/api/vlog/video/usr_demo/..%2F..%2Fpetlog.db", headers=demo_headers)
    assert res.status_code == 404


def test_vlog_history_crud(client, demo_headers, fake_pipeline):
    """改名 / 推送开关 / 删除（连带视频文件）全走后端。"""
    from pathlib import Path

    from app.routers.vlog import _vlog_dir

    client.post("/api/vlog/analyze?wait=true", json={"petId": "cola"}, headers=demo_headers)
    client.post("/api/vlog/generate", json={"petId": "cola"}, headers=demo_headers)
    vid = client.get("/api/vlogs", headers=demo_headers).json()[0]["id"]

    r = client.patch(f"/api/vlogs/{vid}", json={"title": "我的集锦"}, headers=demo_headers)
    assert r.json()["title"] == "我的集锦"
    r = client.patch(f"/api/vlogs/{vid}", json={"pushed": True}, headers=demo_headers)
    assert r.json()["pushed"] is True

    name = r.json()["videoUrl"].rsplit("/", 1)[-1]
    assert (_vlog_dir("usr_demo") / name).exists()  # 生成的是假剪辑，文件由 fake 产出（可能不存在）
    client.delete(f"/api/vlogs/{vid}", headers=demo_headers)
    assert client.get("/api/vlogs", headers=demo_headers).json() == []


def test_vlog_history_isolated_between_accounts(client, demo_headers, fake_pipeline):
    """A 的往期回放 B 看不到。"""
    client.post("/api/vlog/analyze?wait=true", json={"petId": "cola"}, headers=demo_headers)
    client.post("/api/vlog/generate", json={"petId": "cola"}, headers=demo_headers)
    other = login_headers(client, "test1@petlog.com")
    assert client.get("/api/vlogs", headers=other).json() == []


def test_vlog_video_requires_auth_header(client, demo_headers, fake_pipeline):
    """契约：/vlog/video 需登录态（原生播放器必须经 VideoSource.headers 带 Bearer——
    不带头会被 401，表现为播放 00:00/黑屏）。"""
    from app.routers.vlog import _vlog_dir

    d = _vlog_dir("usr_demo")
    (d / "auth_probe.mp4").write_bytes(b"fake")
    assert client.get("/api/vlog/video/usr_demo/auth_probe.mp4").status_code in (401, 403)
    assert client.get("/api/vlog/video/usr_demo/auth_probe.mp4", headers=demo_headers).status_code == 200


def test_vlog_video_accepts_query_token_for_web(client, demo_headers, fake_pipeline):
    """web 端 <video> 带不了请求头 → ?token= 查询串通道（expo-video web 只用 uri）。
    两个通道等效、校验同一条 JWT；他人 token 仍然取不到。"""
    from app.routers.vlog import _vlog_dir

    d = _vlog_dir("usr_demo")
    (d / "web_probe.mp4").write_bytes(b"fake")
    # 从 demo 的 header 里取出 token 用作查询串
    tok = demo_headers["Authorization"].split(" ", 1)[1]
    assert client.get(f"/api/vlog/video/usr_demo/web_probe.mp4?token={tok}").status_code == 200
    # 无效 token 仍然拒
    assert client.get("/api/vlog/video/usr_demo/web_probe.mp4?token=bad").status_code in (401, 403)
    # 他人 token 取别人的目录仍 404
    other = login_headers(client, "test1@petlog.com")
    other_tok = other["Authorization"].split(" ", 1)[1]
    assert client.get(f"/api/vlog/video/usr_demo/web_probe.mp4?token={other_tok}").status_code == 404
