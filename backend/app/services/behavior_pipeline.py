"""
行为分析管线 — 快慢分离编排（长视频批处理）

  vision.scan_video → segmenter.segmentize → llm_budget.select
  → cat_monitor.label_segments（≤100 次/天）→ behavior_store 落库

产出（camelCase 契约，与 src/mock/types.ts 的 BehaviorAnalysis 同构）：
  timeline: BehaviorEntry[]、alerts: Alert[]、interventions、stats

后台任务入口 run_job() 必须自开 DB session（请求 session 在响应后已关）。
"""
import logging
import shutil
import tempfile
import time
from datetime import datetime

from sqlalchemy.orm import Session

from ..config import settings
from . import behavior_store, cat_monitor, llm_budget, segmenter, vision

logger = logging.getLogger("petlog.pipeline")


def _entry(seg: dict, video_start_hhmm: str) -> dict:
    """segment → 前端 BehaviorEntry（snake_case，schemas 层转 camel）。"""
    start_sec = seg.get("start_sec", 0)
    return {
        "timestamp": start_sec,
        "time_str": behavior_store.video_hhmm(video_start_hhmm, start_sec),
        "behavior": seg.get("behavior", "resting"),
        "category": seg.get("category", "normal"),
        "confidence": seg.get("confidence", 0.5),
        "description": seg.get("description", "")
        or behavior_store.build_act(
            seg,
            behavior_store.video_hhmm(video_start_hhmm, start_sec),
            behavior_store.video_hhmm(video_start_hhmm, seg.get("end_sec", 0)),
        ),
        "alert": bool(seg.get("alert", False)),
        "alert_level": seg.get("alert_level", "info"),
        "highlight_score": seg.get("highlight_score", 0),
    }


def _alert_rows(segments: list[dict], video_start_hhmm: str) -> list[dict]:
    """alert 段 → 前端 Alert 形状（六字段）。"""
    rows = []
    for seg in segments:
        if not seg.get("alert"):
            continue
        behavior = seg.get("behavior", "other_abnormal")
        desc = (seg.get("description") or "").strip() or behavior_store.ALERT_TITLE.get(
            behavior, "检测到异常行为"
        )
        rows.append({
            "id": f"tmp_{seg.get('id', 'seg')}",
            "level": "danger" if seg.get("alert_level") == "critical" else "warn",
            "icon": "alert",
            "title": behavior_store.ALERT_TITLE.get(behavior, "检测到异常行为"),
            "desc": desc[:300],
            "time": behavior_store.video_hhmm(video_start_hhmm, seg.get("start_sec", 0)),
        })
    return rows


def build_analysis_result(run) -> dict:
    """analysis_runs 快照 → BehaviorAnalysis 响应（generate/查询共用）。"""
    segs = run.segments or []
    start_hhmm = run.video_start_hhmm or settings.ANALYSIS_DAY_START
    return {
        "timeline": [_entry(s, start_hhmm) for s in segs],
        "alerts": _alert_rows(segs, start_hhmm),
        "interventions": run.interventions or [],
        "stats": run.stats or {},
    }


def run_analysis(db: Session, pet_id: str, video_path: str, day: str | None = None) -> dict:
    """完整管线（同步）：视觉扫描 → 切段 → 预算选段 → LLM 打标 → 落库。返回 BehaviorAnalysis。"""
    t_start = time.perf_counter()
    day = day or behavior_store.today()
    start_hhmm = settings.ANALYSIS_DAY_START

    run = behavior_store.upsert_run(db, pet_id, day, video_path, video_start_hhmm=start_hhmm)
    db.commit()
    try:
        # ── 快层：视觉扫描（纯 CPU，零 API 成本）──
        samples = vision.scan_video(video_path)
        t_vision = time.perf_counter() - t_start
        if not samples:
            raise RuntimeError("视频无采样帧（文件损坏或时长为 0）")

        # ── 规则切段 + 关键点 ──
        segments, key_points = segmenter.segmentize(samples)
        motion_frames = sum(1 for s in samples if s.has_motion)
        motion_pct = round(motion_frames / len(samples) * 100, 1)

        # ── 预算选段 + LLM 打标 ──
        selected = llm_budget.select_segments_for_llm(segments, key_points)
        frames_by_seg: dict[str, list[str]] = {}
        tmp_dir = tempfile.mkdtemp(prefix="petlog_llm_frames_")
        try:
            for seg, _bucket in selected:
                start, end = seg.get("start_sec", 0), seg.get("end_sec", 0)
                n = settings.LLM_FRAMES_PER_CALL
                if end <= start:
                    stamps = [start]
                else:
                    stamps = [start + (end - start) * (i + 1) / (n + 1) for i in range(n)]
                paths = vision.extract_frames_at(video_path, stamps, out_dir=tmp_dir)
                frames_by_seg[seg["id"]] = [cat_monitor.encode_frame(p) for _, p in paths]

            llm_calls, interventions = cat_monitor.label_segments(
                segments,
                selected,
                frames_by_seg,
                acquire=lambda seg, bucket: llm_budget.try_acquire(db, bucket),
                release=lambda bucket: llm_budget.release(db, bucket),
            )
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

        # ── 落库：快照 + 展示行写穿 ──
        stats = {
            "video_duration_sec": round(samples[-1].t, 1),
            "llm_calls": llm_calls,
            "motion_pct": motion_pct,
            "total_sec": round(time.perf_counter() - t_start, 1),
            "segment_count": len(segments),
            "key_point_count": len(key_points),
            "vision_sec": round(t_vision, 1),
        }
        behavior_store.write_timeline_events(db, pet_id, day, segments, start_hhmm)
        behavior_store.write_alerts(db, pet_id, day, segments, start_hhmm)
        behavior_store.finish_run(db, run, segments, key_points, interventions, stats, llm_calls)
        db.commit()

        logger.info(
            f"分析完成: pet={pet_id} day={day} 段={len(segments)} LLM={llm_calls}次 "
            f"耗时{stats['total_sec']}s"
        )
        return build_analysis_result(run)
    except Exception as e:
        logger.exception(f"分析失败: pet={pet_id} day={day}: {e}")
        behavior_store.fail_run(db, run, str(e))
        db.commit()
        raise


def run_job(pet_id: str, video_path: str, day: str | None = None) -> None:
    """后台任务入口：自开 session（请求 session 响应后已关），跑完自动提交。"""
    from ..db import SessionLocal

    db = SessionLocal()
    try:
        run_analysis(db, pet_id, video_path, day)
    finally:
        db.close()


def get_run(db: Session, pet_id: str, day: str | None = None):
    from ..models import AnalysisRun

    day = day or behavior_store.today()
    return (
        db.query(AnalysisRun)
        .filter(AnalysisRun.pet_id == pet_id, AnalysisRun.day == day)
        .first()
    )


def is_stale(run) -> bool:
    """running 但超时未更新 → 视为进程死掉的僵尸任务。"""
    if run.status != "running":
        return False
    try:
        updated = datetime.fromisoformat(run.updated_at)
    except (TypeError, ValueError):
        return True
    return (datetime.now() - updated).total_seconds() > settings.ANALYSIS_JOB_TIMEOUT_SEC
