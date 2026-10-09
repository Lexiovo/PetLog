"""
LLM 全局日预算 — 管线级成本闸门（区别于按用户的 quota.py）

长视频不能盲扫 LLM（实测 4 分钟视频 21 次调用 ≈ 一天 7500 次）。
预算 ~100 次/天，硬顶全局；选段按「告警候选 > 集锦候选 > 时间线语义」优先级配额
（20/30/50，未用满名额经 top-up 流向后续类别），用尽后其余段走规则标注。

计数复用 ai_usage 表（user_key='pipeline'），跨重启存活，与 quota.record_usage 同款 upsert。
"""
import logging
from datetime import date

from sqlalchemy.orm import Session

from ..config import settings
from ..models import AiUsage

logger = logging.getLogger("petlog.budget")

# 优先级从高到低（选段顺序）
BUCKETS = ("llm_alert", "llm_highlight", "llm_timeline")
ALLOCATION = {
    "llm_alert": settings.LLM_BUDGET_ALERT,
    "llm_highlight": settings.LLM_BUDGET_HIGHLIGHT,
    "llm_timeline": settings.LLM_BUDGET_TIMELINE,
}
PIPELINE_USER_KEY = "pipeline"
TOTAL_KIND = "llm_call"


def _today() -> str:
    return date.today().isoformat()


def _row(db: Session, kind: str) -> AiUsage | None:
    return (
        db.query(AiUsage)
        .filter(
            AiUsage.user_key == PIPELINE_USER_KEY,
            AiUsage.date == _today(),
            AiUsage.kind == kind,
        )
        .first()
    )


def _used_total(db: Session) -> int:
    row = _row(db, TOTAL_KIND)
    return row.count if row else 0


def remaining(db: Session) -> dict:
    """今日用量：全局硬顶 + 分桶（分桶仅观测/选段参考，不限制记账）。"""
    used_total = _used_total(db)
    hard_left = max(0, settings.LLM_DAILY_BUDGET - used_total)
    out: dict = {}
    for bucket in BUCKETS:
        row = _row(db, bucket)
        out[bucket] = {
            "used": row.count if row else 0,
            "limit": ALLOCATION[bucket],
        }
    out["total"] = {"used": used_total, "limit": settings.LLM_DAILY_BUDGET, "available": hard_left}
    return out


def try_acquire(db: Session, bucket: str) -> bool:
    """尝试占用 1 次调用额度：全局日预算未满则记账并 True；否则 False 不记账。"""
    if bucket not in BUCKETS:
        raise ValueError(f"未知预算桶: {bucket}")
    if _used_total(db) >= settings.LLM_DAILY_BUDGET:
        return False
    record(db, bucket)
    return True


def record(db: Session, bucket: str) -> None:
    """记 1 次调用（调用已实际发出；try_acquire 内部已调用）。分桶计数 + 全局计数。"""
    for kind in (bucket, TOTAL_KIND):
        row = _row(db, kind)
        if row:
            row.count += 1
        else:
            db.add(AiUsage(user_key=PIPELINE_USER_KEY, date=_today(), kind=kind, count=1))
    db.flush()


def release(db: Session, bucket: str) -> None:
    """调用未发出（网络异常前）时退回额度；扣到 0 为止。"""
    for kind in (bucket, TOTAL_KIND):
        row = _row(db, kind)
        if row and row.count > 0:
            row.count -= 1
    db.flush()


def select_segments_for_llm(segments: list[dict], key_points: list[dict]) -> list[tuple[dict, str]]:
    """按优先级挑出值得花 LLM 的段，返回 [(segment, bucket), ...]（段去重，按最高角色计）。

    1. 告警候选 ≤20：规则已标 alert 的段（长静止/突发）
    2. 集锦候选 ≤30：含运动峰值/突发关键点的段，其余按运动能排序
    3. 时间线语义 ≤50：时长×运动能最高的主活动段
    4. top-up：以上未用满 LLM_DAILY_BUDGET 时继续补主活动段（桶记 llm_timeline）
    """
    selected_ids: set[str] = set()
    result: list[tuple[dict, str]] = []

    def _count(bucket: str) -> int:
        return sum(1 for _, b in result if b == bucket)

    def _take(candidates: list[dict], bucket: str, limit: int) -> None:
        for seg in candidates:
            if _count(bucket) >= limit:
                return
            if seg["id"] in selected_ids:
                continue
            selected_ids.add(seg["id"])
            result.append((seg, bucket))

    # ① 告警候选
    alert_cands = [s for s in segments if s.get("alert") or s.get("behavior") == "inactive"]
    alert_cands.sort(key=lambda s: (s.get("alert_level") != "critical", s["start_sec"]))
    _take(alert_cands, "llm_alert", ALLOCATION["llm_alert"])

    # ② 集锦候选：关键点覆盖的段优先，其次高运动能
    kp_seg_ids = {
        kp.get("segment_id")
        for kp in key_points
        if kp.get("kind") in ("motion_peak", "motion_spike") and kp.get("segment_id")
    }
    hl_cands = sorted(
        segments,
        key=lambda s: (s["id"] not in kp_seg_ids, -(s.get("peak_energy", 0)), -s.get("duration_sec", 0)),
    )
    _take(hl_cands, "llm_highlight", ALLOCATION["llm_highlight"])

    # ③ 时间线语义：主活动段（时长×运动能）
    tl_cands = sorted(
        segments,
        key=lambda s: -(s.get("duration_sec", 0) * max(s.get("motion_energy", 0), 0.05)),
    )
    _take(tl_cands, "llm_timeline", ALLOCATION["llm_timeline"])

    # ④ top-up：名额未用满则继续补段，直到触及全局预算
    budget_left = settings.LLM_DAILY_BUDGET - len(result)
    for seg in tl_cands:
        if budget_left <= 0:
            break
        if seg["id"] in selected_ids:
            continue
        selected_ids.add(seg["id"])
        result.append((seg, "llm_timeline"))
        budget_left -= 1

    return result
