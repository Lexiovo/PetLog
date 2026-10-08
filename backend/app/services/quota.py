"""
AI 功能每日配额：服务端代理模式的成本闸门。
- key 只存后端，用户按配额使用 AI（健康分析 / AI 联动巡检）
- 按 (用户, 日期, 功能) 计数；未登录共用 'anon' 桶
- 测试账号（test1-5@petlog.com / demo@petlog.app）额度 ×QUOTA_TEST_MULTIPLIER
- 超限返回 429 + 中文文案，前端原样展示
"""
from datetime import date as date_cls

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .. import models
from ..config import settings

# 演示/测试账号（与前端 src/api/authToken.ts 的 DEMO_ACCOUNT 口径一致）
TEST_EMAILS = {"demo@petlog.app"} | {f"test{i}@petlog.com" for i in range(1, 6)}

KIND_LABEL = {
    "insight": "AI 健康分析",
    "climate": "AI 联动巡检",
    "consult": "AI 问诊",
    "vision": "AI 图像识别",
    "report": "AI 健康周报",
    "explain": "AI 告警解读",
    "vlog": "Vlog 集锦生成",
}


def is_test_email(email: str | None) -> bool:
    return bool(email) and email.strip().lower() in TEST_EMAILS


def daily_limit(kind: str, is_test: bool) -> int:
    if kind == "insight":
        base = settings.QUOTA_INSIGHT_PER_DAY
    elif kind == "climate":
        base = settings.QUOTA_CLIMATE_PER_DAY
    elif kind == "vlog":
        base = settings.QUOTA_VLOG_PER_DAY
    else:  # AI 工具箱（问诊/识别/周报/解读）共用一档
        base = settings.QUOTA_AI_EXTRA_PER_DAY
    return base * settings.QUOTA_TEST_MULTIPLIER if is_test else base


def ensure_available(db: Session, user_key: str, kind: str, is_test: bool = False) -> tuple[int, int]:
    """扣配额前检查（不计数）；超限抛 429。返回 (当前已用, 上限)。"""
    limit = daily_limit(kind, is_test)
    today = date_cls.today().isoformat()
    row = db.query(models.AiUsage).filter_by(user_key=user_key, date=today, kind=kind).first()
    used = row.count if row else 0
    if used >= limit:
        label = KIND_LABEL.get(kind, "AI 功能")
        raise HTTPException(429, f"今日{label}次数已用完（{limit} 次/天），明天再来~")
    return used, limit


def record_usage(db: Session, user_key: str, kind: str) -> None:
    """业务成功后记一次账（失败不扣次）。调用方随后 commit。"""
    today = date_cls.today().isoformat()
    row = db.query(models.AiUsage).filter_by(user_key=user_key, date=today, kind=kind).first()
    if row:
        row.count += 1
    else:
        db.add(models.AiUsage(user_key=user_key, date=today, kind=kind, count=1))
    db.flush()


def quota_of(user: models.User | None) -> tuple[str, bool]:
    """(计费桶 key, 是否测试账号)。"""
    if user is None:
        return "anon", False
    return user.id, is_test_email(user.email)
