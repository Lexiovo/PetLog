"""
llm_budget 单测 — 自建临时 SQLite，不触网络/LLM/OpenCV。
"""
import os
import tempfile

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.services import llm_budget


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


def seg(i, alert=False, behavior="playing", peak=0.5, duration=120, alert_level="info"):
    return {
        "id": f"seg_{i:04d}",
        "start_sec": float(i * 100),
        "end_sec": float(i * 100 + duration),
        "duration_sec": float(duration),
        "motion_energy": peak / 2,
        "peak_energy": peak,
        "behavior": behavior,
        "alert": alert,
        "alert_level": alert_level,
        "label_source": "rule",
        "highlight_score": 0,
    }


def test_acquire_until_budget_exhausted(db, monkeypatch):
    monkeypatch.setattr(llm_budget.settings, "LLM_DAILY_BUDGET", 3)
    assert llm_budget.try_acquire(db, "llm_timeline") is True
    assert llm_budget.try_acquire(db, "llm_timeline") is True
    assert llm_budget.try_acquire(db, "llm_alert") is True
    assert llm_budget.try_acquire(db, "llm_timeline") is False  # 第 4 次超预算
    assert llm_budget.remaining(db)["total"] == {"used": 3, "limit": 3, "available": 0}


def test_release_refunds(db, monkeypatch):
    monkeypatch.setattr(llm_budget.settings, "LLM_DAILY_BUDGET", 1)
    assert llm_budget.try_acquire(db, "llm_alert") is True
    assert llm_budget.try_acquire(db, "llm_alert") is False
    llm_budget.release(db, "llm_alert")
    assert llm_budget.try_acquire(db, "llm_alert") is True  # 退回后可再用


def test_budget_survives_new_session(db, monkeypatch):
    monkeypatch.setattr(llm_budget.settings, "LLM_DAILY_BUDGET", 2)
    llm_budget.try_acquire(db, "llm_highlight")
    db.commit()
    # 新会话同一引擎（模拟进程重启后从 DB 读回）
    session2 = sessionmaker(bind=db.get_bind())()
    assert llm_budget.remaining(session2)["total"]["used"] == 1
    assert llm_budget.try_acquire(session2, "llm_highlight") is True
    assert llm_budget.try_acquire(session2, "llm_highlight") is False
    session2.close()


def test_unknown_bucket_rejected(db):
    with pytest.raises(ValueError):
        llm_budget.try_acquire(db, "nope")


def test_select_priority_alert_first():
    segs = [
        seg(1, alert=True, alert_level="critical"),
        seg(2, alert=True, alert_level="warning"),
        seg(3, peak=0.9),
        seg(4, peak=0.1, duration=600),
    ]
    picked = llm_budget.select_segments_for_llm(segs, [])
    assert picked[0][0]["id"] == "seg_0001" and picked[0][1] == "llm_alert"
    assert picked[1][0]["id"] == "seg_0002" and picked[1][1] == "llm_alert"
    # 高运动能进集锦桶
    assert picked[2][0]["id"] == "seg_0003" and picked[2][1] == "llm_highlight"


def test_select_dedupes_segment_across_buckets():
    s = seg(1, alert=True, peak=0.9)
    picked = llm_budget.select_segments_for_llm([s], [{"t": 1, "kind": "motion_peak", "segment_id": s["id"]}])
    ids = [seg["id"] for seg, _ in picked]
    assert ids.count("seg_0001") == 1
    assert picked[0][1] == "llm_alert"  # 按最高角色计


def test_select_caps_per_class(monkeypatch):
    monkeypatch.setattr(llm_budget.settings, "LLM_BUDGET_ALERT", 2)
    monkeypatch.setattr(llm_budget.settings, "LLM_BUDGET_HIGHLIGHT", 1)
    monkeypatch.setattr(llm_budget.settings, "LLM_BUDGET_TIMELINE", 1)
    monkeypatch.setattr(llm_budget.settings, "LLM_DAILY_BUDGET", 4)
    # llm_budget 的 ALLOCATION 在 import 时固化，测试直接改模块常量
    monkeypatch.setattr(llm_budget, "ALLOCATION", {
        "llm_alert": 2, "llm_highlight": 1, "llm_timeline": 1,
    })
    segs = [seg(i, alert=True) for i in range(5)] + [seg(10 + i, peak=0.8) for i in range(5)]
    picked = llm_budget.select_segments_for_llm(segs, [])
    buckets = [b for _, b in picked]
    assert buckets.count("llm_alert") == 2
    assert buckets.count("llm_highlight") == 1
    # top-up 补到全局预算 4
    assert len(picked) == 4


def test_select_topup_uses_leftover_quota(monkeypatch):
    monkeypatch.setattr(llm_budget, "ALLOCATION", {
        "llm_alert": 1, "llm_highlight": 2, "llm_timeline": 2,
    })
    monkeypatch.setattr(llm_budget.settings, "LLM_DAILY_BUDGET", 10)
    segs = [seg(1, alert=True)] + [seg(10 + i, peak=0.3) for i in range(12)]
    picked = llm_budget.select_segments_for_llm(segs, [])
    # 三类配额 1+2+2=5 未用满 → top-up 补到全局预算 10
    assert len(picked) == 10
    assert picked[0][1] == "llm_alert"
