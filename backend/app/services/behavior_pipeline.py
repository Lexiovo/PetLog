"""
行为分析管线 — 快慢分离编排（一天多片段 / 长视频批处理）

  sources 解析（文件名 HH_MM.mp4 = 墙钟）→ 逐源 vision.scan_video → segmenter.segmentize
  → 时间归一到「当天秒」→ llm_budget.select → cat_monitor.label_segments（≤100 次/天）
  → behavior_store 落库

产出（camelCase 契约，与 src/mock/types.ts 的 BehaviorAnalysis 同构）：
  timeline: BehaviorEntry[]、alerts: Alert[]、interventions、stats

后台任务入口 run_job() 必须自开 DB session（请求 session 在响应后已关）。
"""
import logging
import re
import shutil
import tempfile
import time
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import settings
from . import behavior_store, cat_monitor, llm_budget, notify, segmenter, vision

logger = logging.getLogger("petlog.pipeline")

# 文件名墙钟：18_34.mp4 / 18-34.mp4 → 18:34（也允许 18_34_15 忽略秒段）
_CLIP_TIME_RE = re.compile(r"(?<!\d)(\d{1,2})[_\-.](\d{2})(?:[_\-.](\d{2}))?(?!\d)")


def parse_clip_start_sec(path: str) -> float | None:
    """从文件名解析墙钟（秒，当天）。18_34.mp4 → 66840。解析不到返回 None。"""
    m = _CLIP_TIME_RE.search(Path(path).stem)
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    if not (0 <= h <= 23 and 0 <= mi <= 59):
        return None
    return float(h * 3600 + mi * 60)


def discover_sources(paths: list[str], clip_mode: bool = True) -> list[dict]:
    """视频列表 → [{path, start_sec, clip_mode}]（按墙钟排序；无文件名时间的用 ANALYSIS_DAY_START）。

    clip_mode=True：离散短视频片段（一天素材）；False：连续录像（legacy 单文件）。
    """
    base = behavior_store.hhmm_to_sec(settings.ANALYSIS_DAY_START)
    sources = []
    for p in sorted(paths):
        start = parse_clip_start_sec(p)
        sources.append({
            "path": str(p),
            "start_sec": start if start is not None else base,
            "clip_mode": clip_mode,
        })
    sources.sort(key=lambda s: (s["start_sec"], s["path"]))
    return sources


def _enrich_segment(seg: dict, source: dict, duration: float) -> None:
    """段落时间归一到「当天秒」，带源视频信息（集锦切片回源用）。"""
    base = source["start_sec"]
    seg["start_sec"] = round(seg["start_sec"] + base, 1)
    seg["end_sec"] = round(seg["end_sec"] + base, 1)
    seg["start_hhmm"] = behavior_store.sec_to_hhmm(seg["start_sec"])
    seg["end_hhmm"] = behavior_store.sec_to_hhmm(seg["end_sec"])
    seg["video_path"] = source["path"]
    seg["video_base_sec"] = base
    seg["video_duration_sec"] = round(duration, 1)


def _enrich_key_point(kp: dict, source: dict) -> None:
    kp["t"] = round(kp["t"] + source["start_sec"], 1)
    kp["video_path"] = source["path"]


def _entry(seg: dict) -> dict:
    """segment → 前端 BehaviorEntry（snake_case，schemas 层转 camel）。"""
    return {
        "timestamp": seg.get("start_sec", 0),
        "time_str": seg.get("start_hhmm") or behavior_store.sec_to_hhmm(seg.get("start_sec", 0)),
        "behavior": seg.get("behavior", "resting"),
        "category": seg.get("category", "normal"),
        "confidence": seg.get("confidence", 0.5),
        "description": seg.get("description", "")
        or behavior_store.build_act(seg, seg.get("start_hhmm", ""), seg.get("end_hhmm", "")),
        "alert": bool(seg.get("alert", False)),
        "alert_level": seg.get("alert_level", "info"),
        "highlight_score": seg.get("highlight_score", 0),
    }


def _alert_rows(segments: list[dict]) -> list[dict]:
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
            "time": seg.get("start_hhmm") or behavior_store.sec_to_hhmm(seg.get("start_sec", 0)),
        })
    return rows


def build_analysis_result(run) -> dict:
    """analysis_runs 快照 → BehaviorAnalysis 响应（generate/查询共用）。"""
    segs = run.segments or []
    return {
        "timeline": [_entry(s) for s in segs],
        "alerts": _alert_rows(segs),
        "interventions": run.interventions or [],
        "stats": run.stats or {},
    }


def run_analysis(db: Session, pet_id: str, sources: list[dict], day: str | None = None) -> dict:
    """完整管线（同步）：视觉扫描 → 切段 → 预算选段 → LLM 打标 → 落库。

    sources: [{"path": 视频路径, "start_sec": 墙钟秒}] —— 一天多片段或单个长视频。
    """
    t_start = time.perf_counter()
    day = day or behavior_store.today()

    primary = sources[0]["path"] if sources else ""
    run = behavior_store.upsert_run(
        db, pet_id, day, primary,
        video_start_hhmm=behavior_store.sec_to_hhmm(sources[0]["start_sec"]) if sources else "00:00",
    )
    db.commit()
    try:
        segments: list[dict] = []
        key_points: list[dict] = []
        motion_frames = 0
        total_samples = 0
        total_duration = 0.0

        # ── 快层：逐源视觉扫描（纯 CPU，零 API 成本）──
        t_vision = time.perf_counter() - t_start
        for source in sources:
            samples = vision.scan_video(source["path"])
            if not samples:
                logger.warning(f"视频无采样帧，跳过: {source['path']}")
                continue
            total_samples += len(samples)
            motion_frames += sum(1 for s in samples if s.has_motion)
            total_duration += samples[-1].t

            segs, kps = segmenter.segmentize(
                samples, clip_mode=source.get("clip_mode")
            )
            # 段 ID 由 segmentize 全局唯一生成（跨源不重号）
            for seg in segs:
                _enrich_segment(seg, source, samples[-1].t)
            for kp in kps:
                _enrich_key_point(kp, source)
            segments.extend(segs)
            key_points.extend(kps)

        t_vision = time.perf_counter() - t_start
        if not segments:
            raise RuntimeError("所有视频均未识别到活动段落")

        segments.sort(key=lambda s: s["start_sec"])
        key_points.sort(key=lambda k: k["t"])
        motion_pct = round(motion_frames / max(total_samples, 1) * 100, 1)

        # ── 预算选段 + LLM 打标 ──
        selected = llm_budget.select_segments_for_llm(segments, key_points)
        frames_by_seg: dict[str, list[str]] = {}
        tmp_dir = tempfile.mkdtemp(prefix="petlog_llm_frames_")
        try:
            for seg, _bucket in selected:
                # ffmpeg -ss 用视频内相对时间 = 当天秒 - 视频起点
                v_base = seg.get("video_base_sec", 0)
                start = seg.get("start_sec", 0) - v_base
                end = seg.get("end_sec", 0) - v_base
                n = settings.LLM_FRAMES_PER_CALL
                if end <= start:
                    stamps = [start]
                else:
                    stamps = [start + (end - start) * (i + 1) / (n + 1) for i in range(n)]
                paths = vision.extract_frames_at(seg["video_path"], stamps, out_dir=tmp_dir)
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
            "video_duration_sec": round(total_duration, 1),
            "llm_calls": llm_calls,
            "motion_pct": motion_pct,
            "total_sec": round(time.perf_counter() - t_start, 1),
            "segment_count": len(segments),
            "key_point_count": len(key_points),
            "video_count": len(sources),
            "vision_sec": round(t_vision, 1),
        }
        behavior_store.write_timeline_events(db, pet_id, day, segments)
        alert_count = behavior_store.write_alerts(db, pet_id, day, segments)
        behavior_store.finish_run(db, run, segments, key_points, interventions, stats, llm_calls)
        db.commit()

        # 新告警汇总推送（一条，不逐条刷屏；受开关/webhook/免打扰统一门禁）
        if alert_count:
            _push_alert_digest(db, pet_id, segments, alert_count)

        logger.info(
            f"分析完成: pet={pet_id} day={day} 视频={len(sources)} 段={len(segments)} "
            f"LLM={llm_calls}次 耗时{stats['total_sec']}s 告警={alert_count}"
        )
        return build_analysis_result(run)
    except Exception as e:
        logger.exception(f"分析失败: pet={pet_id} day={day}: {e}")
        behavior_store.fail_run(db, run, str(e))
        db.commit()
        raise


def _push_alert_digest(db: Session, pet_id: str, segments: list[dict], count: int) -> None:
    """把当日新增告警汇总成一条推送（避免一次分析推 N 条刷屏）。"""
    from ..models import Pet, User

    pet = db.get(Pet, pet_id)
    if pet is None:
        return
    user = db.get(User, pet.user_id) if getattr(pet, "user_id", None) else None
    if user is None:
        return

    titles = []
    for seg in segments:
        if not seg.get("alert"):
            continue
        title = behavior_store.ALERT_TITLE.get(seg.get("behavior", ""), "检测到异常行为")
        if title not in titles:
            titles.append(title)
    summary = "、".join(titles[:3]) + ("等" if len(titles) > 3 else "")
    notify.send_push_sync(
        db, user,
        title=f"🐾 检测到 {count} 条异常告警",
        desc=f"{pet.name} · {summary}" + chr(10) + "打开 App 查看详情与 AI 解读",
        tone="warn", icon="alert",
    )


def run_job(pet_id: str, sources: list[dict], day: str | None = None) -> None:
    """后台任务入口：自开 session（请求 session 响应后已关），跑完自动提交。"""
    from ..db import SessionLocal

    db = SessionLocal()
    try:
        run_analysis(db, pet_id, sources, day)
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
