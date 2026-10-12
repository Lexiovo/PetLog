"""
分析结果落库 — 段落快照（analysis_runs）+ 展示行写穿（timeline_events / alerts）

映射契约以 src/mock/types.ts 为唯一来源：
  TimelineEvent {time: HH:mm, type: rest|play|eat|drink|toilet|active, icon, act, source}
  Alert {level: warn|danger, icon, title, desc, time: HH:mm}

behavior → BehaviorType 映射是有损的（drink/toilet 只能手动补记，LLM 不产出）。
重分析按 (pet_id, day, source='ai') 替换式更新，手动行（manual）不动。
"""
import logging
import re
from datetime import date as date_cls, datetime

from sqlalchemy.orm import Session

from ..config import settings
from ..models import Alert, AnalysisRun, TimelineEvent

logger = logging.getLogger("petlog.store")

# behavior → (BehaviorType, 图标名)；图标走 src/components/Icon.tsx 的 PATHS 名
BEHAVIOR_MAP: dict[str, tuple[str, str]] = {
    "resting": ("rest", "moonSleep"),
    "inactive": ("rest", "alert"),
    "playing": ("play", "activity"),
    "eating": ("eat", "utensils"),
    "walking": ("active", "paw"),
    "exploring": ("active", "paw"),
    "grooming": ("active", "paw"),
    "vomiting": ("active", "alert"),
    "limping": ("active", "alert"),
    "hunched": ("active", "alert"),
    "anxious": ("active", "alert"),
    "other_abnormal": ("active", "alert"),
}

BEHAVIOR_ZH: dict[str, str] = {
    "resting": "休息",
    "inactive": "异常静止",
    "playing": "玩耍",
    "eating": "进食",
    "walking": "走动",
    "exploring": "探索",
    "grooming": "梳理",
    "vomiting": "呕吐",
    "limping": "跛行",
    "hunched": "母鸡蹲",
    "anxious": "焦躁不安",
    "other_abnormal": "异常行为",
}

# 异常行为 → 告警标题
ALERT_TITLE: dict[str, str] = {
    "vomiting": "检测到呕吐",
    "limping": "检测到跛行",
    "hunched": "检测到母鸡蹲",
    "inactive": "长时间静止",
    "anxious": "疑似焦躁不安",
    "other_abnormal": "检测到异常行为",
}


def today() -> str:
    return date_cls.today().isoformat()


def now_iso() -> str:
    """完整 ISO 时间（判僵尸任务用 updated_at）."""
    return datetime.now().isoformat(timespec="seconds")


def sec_to_hhmm(sec: float) -> str:
    """当天秒 → HH:mm（跨日取模）。"""
    total = int(sec) // 60
    return f"{(total // 60) % 24:02d}:{total % 60:02d}"


def hhmm_to_sec(hhmm: str) -> float:
    """HH:mm → 当天秒（解析失败返回 0）。"""
    try:
        h, m = hhmm.split(":")
        return float(int(h) * 3600 + int(m) * 60)
    except (ValueError, AttributeError):
        return 0.0


def video_hhmm(start_hhmm: str, sec: float) -> str:
    """视频起点墙钟 + 视频内秒 → 墙钟 HH:mm。"""
    return sec_to_hhmm(hhmm_to_sec(start_hhmm) + sec)


def _seg_hhmm(seg: dict, which: str, video_start_hhmm: str = "00:00") -> str:
    """段墙钟：优先快照预计算值，退回 start_hhmm 基准 + 相对秒。"""
    precomputed = seg.get(f"{which}_hhmm")
    if precomputed:
        return precomputed
    return video_hhmm(video_start_hhmm, seg.get(f"{which}_sec", 0))


def map_behavior(behavior: str, description: str = "") -> tuple[str, str, str]:
    """LLM 行为 → (BehaviorType, icon, act 中文前缀)。

    eating 的描述含饮水时降为 drink（LLM 词表里进食/饮水同码）。
    """
    b = behavior if behavior in BEHAVIOR_MAP else "resting"
    type_, icon = BEHAVIOR_MAP[b]
    if b == "eating" and ("水" in description or "饮" in description):
        type_, icon = "drink", "droplet"
    return type_, icon, BEHAVIOR_ZH[b]


_TIME_IN_TEXT_RE = re.compile(r"\d{1,2}[:：]\d{2}")


DEFAULT_PHRASE = {
    "resting": "安静趴卧",
    "walking": "来回走动",
    "playing": "跑跳玩耍",
    "grooming": "舔毛梳理",
    "exploring": "好奇张望",
    "eating": "进食进水",
    "inactive": "长时间静止",
    "vomiting": "呕吐不适",
    "limping": "行走异常",
    "hunched": "母鸡蹲姿",
    "anxious": "焦躁不安",
    "other_abnormal": "异常行为",
}


def build_act(seg: dict, start_hhmm: str = "", end_hhmm: str = "") -> str:
    """时间线 act 文案 —— 每条控制在 10 字左右（用户反馈：只有「休息」两字过于精简）。

    格式「{行为} · {内容}」：内容优先模型描述（限 8 字），无描述用行为默认短语，
    保证每行都像「休息 · 安静趴卧观察」而不是光秃秃的「休息」。
    ⚠️ 绝不带 HH:mm —— 时间列已展示；模型夹带的时间字样顺手剔除。
    """
    zh = BEHAVIOR_ZH.get(seg.get("behavior", ""), "活动")
    desc = _TIME_IN_TEXT_RE.sub("", (seg.get("description") or ""))
    desc = re.sub(r"\s+", " ", desc).strip(" ·•，,、:：")
    content = desc or DEFAULT_PHRASE.get(seg.get("behavior", ""), "日常活动")
    if len(content) > 8:
        content = content[:8]
    return f"{zh} · {content}"[:120]


# ─── analysis_runs 快照 ─────────────────────────────────────────────────────
def upsert_run(db: Session, pet_id: str, day: str, video_path: str, **fields) -> AnalysisRun:
    """取或建当日分析行并置 running；重分析覆盖旧快照。"""
    run = (
        db.query(AnalysisRun)
        .filter(AnalysisRun.pet_id == pet_id, AnalysisRun.day == day)
        .first()
    )
    now = now_iso()
    if run is None:
        run = AnalysisRun(pet_id=pet_id, day=day, created_at=now)
        db.add(run)
    run.status = fields.pop("status", "running")
    run.video_path = video_path
    run.updated_at = now
    run.error = ""
    for k, v in fields.items():
        setattr(run, k, v)
    db.flush()
    return run


def finish_run(
    db: Session,
    run: AnalysisRun,
    segments: list[dict],
    key_points: list[dict],
    interventions: list[dict],
    stats: dict,
    llm_calls_used: int,
) -> None:
    run.segments = segments
    run.key_points = key_points
    run.interventions = interventions
    run.stats = stats
    run.llm_calls_used = llm_calls_used
    run.status = "done"
    run.finished_at = now_iso()
    run.updated_at = now_iso()
    db.flush()


def fail_run(db: Session, run: AnalysisRun, error: str) -> None:
    run.status = "failed"
    run.error = error[:500]
    run.updated_at = now_iso()
    db.flush()


# ─── 展示行写穿 ─────────────────────────────────────────────────────────────
def write_timeline_events(db: Session, pet_id: str, day: str, segments: list[dict], video_start_hhmm: str = "00:00") -> int:
    """段落 → timeline_events 展示行（替换当日 source='ai' 行）。返回写入条数。"""
    db.query(TimelineEvent).filter(
        TimelineEvent.pet_id == pet_id,
        TimelineEvent.source == "ai",
        TimelineEvent.date == day,
    ).delete()

    count = 0
    for seg in segments:
        start_hhmm = _seg_hhmm(seg, "start", video_start_hhmm)
        end_hhmm = _seg_hhmm(seg, "end", video_start_hhmm)
        type_, icon, _ = map_behavior(seg.get("behavior", "resting"), seg.get("description", ""))
        db.add(
            TimelineEvent(
                pet_id=pet_id,
                date=day,
                time=start_hhmm,
                type=type_,
                icon=icon,
                act=build_act(seg, start_hhmm, end_hhmm),
                source="ai",
            )
        )
        count += 1
    db.flush()
    logger.info(f"时间线写穿: pet={pet_id} day={day} {count} 行")
    return count


def write_alerts(db: Session, pet_id: str, day: str, segments: list[dict], video_start_hhmm: str = "00:00") -> int:
    """alert 段 → alerts 表（替换当日 source='ai' 行）。返回写入条数。"""
    db.query(Alert).filter(
        Alert.pet_id == pet_id,
        Alert.source == "ai",
        Alert.date == day,
    ).delete()

    count = 0
    for seg in segments:
        if not seg.get("alert"):
            continue
        behavior = seg.get("behavior", "other_abnormal")
        level = "danger" if seg.get("alert_level") == "critical" else "warn"
        title = ALERT_TITLE.get(behavior, "检测到异常行为")
        desc = (seg.get("description") or "").strip()
        if not desc:
            desc = f"规则检测：{BEHAVIOR_ZH.get(behavior, '异常')}（{int(seg.get('duration_sec', 0) // 60)} 分钟）"
        start_hhmm = _seg_hhmm(seg, "start", video_start_hhmm)
        _, icon, _ = map_behavior(behavior)
        db.add(
            Alert(
                pet_id=pet_id,
                date=day,
                level=level,
                icon=icon if behavior != "inactive" else "alert",
                title=title,
                desc=desc[:300],
                time=start_hhmm,
                dismissed=False,
                source="ai",
            )
        )
        count += 1
    db.flush()
    logger.info(f"告警写穿: pet={pet_id} day={day} {count} 行")
    return count
