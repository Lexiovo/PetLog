"""
behavior_pipeline 管线单测 — 注入合成样本 + 拦截 LLM（monkeypatch call_mimo），不触网。
"""
from types import SimpleNamespace

import pytest

from app.services import behavior_pipeline, cat_monitor, llm_budget, vision
from tests.conftest import TestingSession

# 合成源：一天素材形态（文件名墙钟 08:00 起）
SOURCES = [{"path": "/tmp/fake_08_00.mp4", "start_sec": 8 * 3600.0}]


def samples_for(duration=600, step=5):
    """合成视觉样本：0-100 静止、100-300 活动、300-500 在场长静止、500-600 活动"""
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
def fake_vision(monkeypatch):
    calls = {"llm": 0}

    def fake_scan(video_path, sample_fps=None):
        return samples_for()

    def fake_extract(video_path, timestamps, out_dir=None, max_width=1280):
        return [(t, f"/tmp/fake_{i}.jpg") for i, t in enumerate(timestamps)]

    def fake_encode(frame_path, max_width=1280):
        return "ZmFrZS1mcmFtZQ=="

    def fake_call_mimo(frames_b64, prompt=None, retries=2):
        calls["llm"] += 1
        return {
            "behavior": "playing", "category": "normal", "confidence": 0.9,
            "description": "跑跳玩耍", "alert": False, "alert_level": "info",
            "highlight_score": 2,
        }

    monkeypatch.setattr(vision, "scan_video", fake_scan)
    monkeypatch.setattr(behavior_pipeline.vision, "scan_video", fake_scan)
    monkeypatch.setattr(behavior_pipeline.vision, "extract_frames_at", fake_extract)
    monkeypatch.setattr(behavior_pipeline.cat_monitor, "encode_frame", fake_encode)
    monkeypatch.setattr(cat_monitor, "call_mimo", fake_call_mimo)
    monkeypatch.setattr(behavior_pipeline.cat_monitor, "call_mimo", fake_call_mimo)
    # 合成样本只有 200s 静止窗口，调低阈值让 inactive 候选可触发
    monkeypatch.setattr(behavior_pipeline.segmenter.settings, "LONG_STATIC_MIN_SEC", 100)
    return calls


@pytest.fixture()
def db():
    """独立库：drop/create + 种子，避免 ai_usage 预算计数跨用例泄漏。"""
    from app.db import Base
    from app.seed import seed_if_empty
    from tests.conftest import engine

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session = TestingSession()
    seed_if_empty(session)
    yield session
    session.close()


def test_run_analysis_persists_timeline_and_alerts(db, fake_vision):
    result = behavior_pipeline.run_analysis(db, "cola", SOURCES)

    # 响应契约：BehaviorAnalysis（snake_case 字段，schemas 层转 camel）
    assert "timeline" in result and "alerts" in result and "stats" in result
    assert result["stats"]["llm_calls"] >= 1
    assert result["stats"]["segment_count"] >= 1

    from app.models import AnalysisRun, TimelineEvent
    run = db.query(AnalysisRun).filter_by(pet_id="cola").first()
    assert run is not None and run.status == "done"
    assert run.segments and run.key_points is not None

    rows = db.query(TimelineEvent).filter_by(pet_id="cola", source="ai").all()
    assert len(rows) == len(run.segments)
    assert all(r.date for r in rows)  # date 已写入


def test_llm_budget_exhaustion_falls_back_to_rules(db, fake_vision, monkeypatch):
    monkeypatch.setattr(llm_budget.settings, "LLM_DAILY_BUDGET", 1)
    result = behavior_pipeline.run_analysis(db, "cola", SOURCES)

    assert result["stats"]["llm_calls"] == 1  # 只花得起 1 次
    run = behavior_pipeline.get_run(db, "cola")
    sources = {s.get("label_source") for s in run.segments}
    assert "rule" in sources  # 其余段规则标注兜底
    assert run.llm_calls_used == 1


def test_anomaly_segment_becomes_alert_row(db, fake_vision, monkeypatch):
    """长静止段（规则 alert）→ alerts 表 warn 行"""
    from app.models import Alert

    def fake_call_mimo(frames_b64, prompt=None, retries=2):
        return {
            "behavior": "inactive", "category": "abnormal", "confidence": 0.7,
            "description": "僵硬不动", "alert": True, "alert_level": "warning",
            "highlight_score": 3,
        }

    monkeypatch.setattr(behavior_pipeline.cat_monitor, "call_mimo", fake_call_mimo)
    behavior_pipeline.run_analysis(db, "cola", SOURCES)

    rows = db.query(Alert).filter_by(pet_id="cola", source="ai").all()
    assert rows, "异常段应写入告警行"
    assert any(r.level == "warn" for r in rows)
    assert any(r.title == "长时间静止" for r in rows)


def test_reanalyze_replaces_rows_not_duplicates(db, fake_vision):
    from app.models import TimelineEvent

    behavior_pipeline.run_analysis(db, "cola", SOURCES)
    n1 = db.query(TimelineEvent).filter_by(pet_id="cola", source="ai").count()
    behavior_pipeline.run_analysis(db, "cola", SOURCES)
    n2 = db.query(TimelineEvent).filter_by(pet_id="cola", source="ai").count()
    assert n1 == n2  # 替换式更新


def test_build_analysis_result_from_snapshot(db, fake_vision):
    behavior_pipeline.run_analysis(db, "cola", SOURCES)
    run = behavior_pipeline.get_run(db, "cola")
    result = behavior_pipeline.build_analysis_result(run)
    assert isinstance(result["timeline"], list)
    entry = result["timeline"][0]
    assert set(entry) >= {"timestamp", "time_str", "behavior", "highlight_score"}
    for a in result["alerts"]:
        assert set(a) >= {"id", "level", "icon", "title", "desc", "time"}


# ─── 多源（一天素材）───
def test_parse_clip_start_sec():
    from app.services.behavior_pipeline import parse_clip_start_sec

    assert parse_clip_start_sec("/x/18_34.mp4") == 18 * 3600 + 34 * 60
    assert parse_clip_start_sec("/x/08_23.mp4") == 8 * 3600 + 23 * 60
    assert parse_clip_start_sec("/x/8_5.mp4") is None  # 分钟必须两位
    assert parse_clip_start_sec("/x/clip.mp4") is None
    assert parse_clip_start_sec("/x/25_99.mp4") is None  # 越界


def test_multi_source_timeline_wall_clock(db, fake_vision, monkeypatch):
    """一天两段素材（08:23 / 18:34）：时间线按墙钟落在正确时刻并排序。"""
    from app.services import behavior_pipeline as bp

    sources = [
        {"path": "/tmp/fake_18_34.mp4", "start_sec": 18 * 3600 + 34 * 60},
        {"path": "/tmp/fake_08_23.mp4", "start_sec": 8 * 3600 + 23 * 60},
    ]
    result = bp.run_analysis(db, "cola", sources)
    times = [e["time_str"] for e in result["timeline"]]
    assert times == sorted(times)  # 按墙钟排序
    for e in result["timeline"]:
        h = int(e["time_str"].split(":")[0])
        assert 8 <= h <= 19  # 落在两段素材覆盖范围内
    run = bp.get_run(db, "cola")
    for seg in run.segments:
        assert seg["video_path"] in ("/tmp/fake_08_23.mp4", "/tmp/fake_18_34.mp4")
        assert seg["start_hhmm"] and seg["video_base_sec"] >= 0


def test_multi_source_llm_budget_shared(db, fake_vision, monkeypatch):
    """多源共享同一份日预算。"""
    from app.services import llm_budget

    monkeypatch.setattr(llm_budget.settings, "LLM_DAILY_BUDGET", 2)
    sources = [
        {"path": "/tmp/fake_08_23.mp4", "start_sec": 8 * 3600.0},
        {"path": "/tmp/fake_18_34.mp4", "start_sec": 18 * 3600.0},
    ]
    result = behavior_pipeline.run_analysis(db, "cola", sources)
    assert result["stats"]["llm_calls"] <= 2
