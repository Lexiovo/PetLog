"""
behavior_store 映射 + 写穿单测（写穿部分用临时 SQLite，不触网络/LLM）
"""
import os
import tempfile

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.models import Alert, TimelineEvent
from app.services import behavior_store


@pytest.fixture()
def db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()
    os.unlink(path)


def seg(**over):
    base = {
        "id": "seg_0001",
        "start_sec": 3600.0,
        "end_sec": 4200.0,
        "duration_sec": 600.0,
        "behavior": "playing",
        "description": "跑跳玩耍",
        "alert": False,
        "alert_level": "info",
        "highlight_score": 2,
        "label_source": "llm",
    }
    base.update(over)
    return base


# ─── 映射 ───
def test_map_behavior_basic():
    assert behavior_store.map_behavior("resting")[0] == "rest"
    assert behavior_store.map_behavior("playing")[0] == "play"
    assert behavior_store.map_behavior("eating")[0] == "eat"
    assert behavior_store.map_behavior("walking")[0] == "active"


def test_map_behavior_eating_with_water_becomes_drink():
    type_, icon, _ = behavior_store.map_behavior("eating", "猫咪正在喝水")
    assert type_ == "drink"
    assert icon == "droplet"


def test_map_behavior_abnormal_to_active_alert_icon():
    for b in ("vomiting", "limping", "hunched", "anxious", "other_abnormal"):
        type_, icon, _ = behavior_store.map_behavior(b)
        assert type_ == "active"
        assert icon == "alert"


def test_map_behavior_unknown_falls_back_resting():
    assert behavior_store.map_behavior("garbage")[0] == "rest"


def test_build_act_long_segment_no_time():
    text = behavior_store.build_act(seg(duration_sec=600, description=""), "14:02", "14:12")
    assert text == "玩耍 · 跑跳玩耍"  # 无描述用默认短语，不带时间/时长
    assert "14:02" not in text and "14:12" not in text


def test_build_act_short_segment_uses_description():
    text = behavior_store.build_act(seg(duration_sec=20, description="跳上猫爬架"), "08:15", "08:16")
    assert text == "玩耍 · 跳上猫爬架"
    assert "08:15" not in text


def test_build_act_strips_time_from_llm_description():
    """用户反馈：描述里混入时间（如「休息 · 11:11」）——模型夹带的时间字样也要剔除。"""
    text = behavior_store.build_act(
        seg(duration_sec=7, description="安静趴卧 10:08 观察"), "10:08", "10:09"
    )
    assert "10:08" not in text
    assert "安静趴卧" in text
    assert " · " in text  # 统一「行为 · 内容」格式


def test_build_act_no_desc_uses_default_phrase():
    """用户反馈：只有「休息」两字过于精简——每条控制在 10 字左右。"""
    assert behavior_store.build_act(seg(duration_sec=7, description=""), "11:11", "11:12") == "玩耍 · 跑跳玩耍"
    resting = behavior_store.build_act(
        seg(duration_sec=7, description="", behavior="resting"), "11:11", "11:12"
    )
    assert resting == "休息 · 安静趴卧"


def test_build_act_about_ten_chars():
    """每条时间线文案 ≈10 字（8~13 均可接受）。"""
    cases = [
        seg(duration_sec=7, description=""),
        seg(duration_sec=7, description="凑近镜头好奇张望个不停"),
        seg(duration_sec=600, description="", behavior="resting"),
        seg(duration_sec=7, description="双猫互相理毛", behavior="grooming"),
    ]
    for s in cases:
        text = behavior_store.build_act(s)
        assert 6 <= len(text) <= 13, f"act 过长/过短({len(text)}): {text}"


def test_build_act_trims_long_description():
    text = behavior_store.build_act(seg(duration_sec=7, description="猫咪安静趴在床上观察周围环境"))
    assert len(text) <= 13
    assert text.startswith("玩耍 · ") or " · " in text


def test_video_hhmm_offset():
    assert behavior_store.video_hhmm("00:00", 3661) == "01:01"
    assert behavior_store.video_hhmm("08:00", 59) == "08:00"
    assert behavior_store.video_hhmm("23:50", 700) == "00:01"  # 跨日


# ─── 写穿 ───
def test_write_timeline_events_replaces_ai_rows_keeps_manual(db):
    db.add(TimelineEvent(pet_id="pet1", date="2026-10-09", time="09:00",
                         type="eat", icon="utensils", act="手动补记", source="manual"))
    db.add(TimelineEvent(pet_id="pet1", date="2026-10-09", time="08:00",
                         type="rest", icon="moonSleep", act="旧行", source="ai"))
    db.commit()

    behavior_store.write_timeline_events(db, "pet1", "2026-10-09", [seg()], "00:00")
    db.commit()

    rows = db.query(TimelineEvent).filter_by(pet_id="pet1").all()
    sources = sorted(r.source for r in rows)
    assert sources == ["ai", "manual"]
    ai_row = next(r for r in rows if r.source == "ai")
    assert ai_row.act.startswith("玩耍")
    assert ai_row.time == "01:00"  # start_sec 3600 @ 00:00 偏移


def test_write_alerts_level_and_replace(db):
    alerts = [
        seg(id="s1", behavior="vomiting", alert=True, alert_level="critical", description="呕吐"),
        seg(id="s2", behavior="inactive", alert=True, alert_level="warning", description=""),
    ]
    behavior_store.write_alerts(db, "pet1", "2026-10-09", alerts, "00:00")
    db.commit()
    rows = db.query(Alert).filter_by(pet_id="pet1").all()
    assert len(rows) == 2
    levels = {r.title: r.level for r in rows}
    assert levels["检测到呕吐"] == "danger"
    assert levels["长时间静止"] == "warn"

    # 重分析：替换式更新，不再翻倍
    behavior_store.write_alerts(db, "pet1", "2026-10-09", alerts[:1], "00:00")
    db.commit()
    rows = db.query(Alert).filter_by(pet_id="pet1").all()
    assert len(rows) == 1
    assert rows[0].title == "检测到呕吐"


def test_write_alerts_ignores_normal_segments(db):
    n = behavior_store.write_alerts(db, "pet1", "2026-10-09", [seg(alert=False)], "00:00")
    assert n == 0
