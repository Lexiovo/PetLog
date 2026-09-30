"""
AI 工具箱接口：问诊 / 视觉识别 / 健康周报 / 告警解读（MiMo 多模态）。
全部要求登录 + 归属校验 + 每日配额；生成失败不扣次。
"""
from datetime import date as date_cls, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import auth, models
from ..db import get_db
from ..models import AiHistoryItem, Alert, HealthRecord, Pet, WeightEntry
from ..schemas import (
    AlertExplainOut,
    ConsultIn,
    ConsultOut,
    VisionIn,
    VisionOut,
    WeeklyReportOut,
)
from ..services import ai_tools, quota
from ..services.health_calc import trim_history
from ..services.ownership import get_owned_pet

router = APIRouter()


def _quota(db: Session, user: models.User, kind: str) -> tuple[str, bool]:
    user_key, is_test = quota.quota_of(user)
    quota.ensure_available(db, user_key, kind, is_test)
    return user_key, is_test


@router.post("/pets/{pet_id}/ai/consult", response_model=ConsultOut)
async def ai_consult(
    pet_id: str,
    body: ConsultIn,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """AI 问诊：症状描述 → 初步判断 / 是否就医 / 居家护理建议。"""
    if not body.symptoms.strip():
        raise HTTPException(422, "请描述症状")
    pet = get_owned_pet(db, user, pet_id)
    user_key, _ = _quota(db, user, "consult")
    try:
        data = await ai_tools.consult(pet, body.symptoms.strip(), body.duration.strip())
    except Exception as e:
        raise HTTPException(502, f"AI 问诊失败：{e}")
    quota.record_usage(db, user_key, "consult")
    db.commit()
    return ConsultOut(summary=data["summary"], urgency=data["urgency"], seeVet=data["seeVet"],
                      homeCare=data["homeCare"], warning=data["warning"])


@router.post("/pets/{pet_id}/ai/vision", response_model=VisionOut)
async def ai_vision(
    pet_id: str,
    body: VisionIn,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """AI 视觉识别：便便评分 / 食物热量 / 体况评估（imageUrl 支持 URL 或 base64 data URI）。

    不传 mode 时由模型先判别类别再评估；传了则按该类单任务评估。
    """
    pet = get_owned_pet(db, user, pet_id)
    if not body.image_url.strip():
        raise HTTPException(422, "请提供图片")
    user_key, _ = _quota(db, user, "vision")
    try:
        data = await ai_tools.vision(pet, body.mode, body.image_url.strip())
    except Exception as e:
        raise HTTPException(502, f"图像识别失败：{e}")
    quota.record_usage(db, user_key, "vision")
    db.commit()
    return VisionOut(mode=data["mode"], verdict=data["verdict"], score=data["score"],
                     advice=data["advice"], detail=data["detail"])


@router.post("/pets/{pet_id}/ai/weekly-report", response_model=WeeklyReportOut)
async def ai_weekly_report(
    pet_id: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """AI 健康周报：本周数据 → 可分享的周报文案。"""
    pet = get_owned_pet(db, user, pet_id)
    user_key, _ = _quota(db, user, "report")

    weights = db.query(WeightEntry).filter_by(pet_id=pet_id).order_by(WeightEntry.date).all()
    records = db.query(HealthRecord).filter_by(pet_id=pet_id).order_by(HealthRecord.date).all()
    alert_count = db.query(Alert).filter_by(pet_id=pet_id, dismissed=False).count()

    # 最近 14 天的记录给 LLM 当素材
    cutoff = (date_cls.today() - timedelta(days=14)).isoformat()
    recent = [
        {"kind": r.kind, "title": r.title, "date": r.date,
         **({"tempC": r.temp_c} if r.temp_c is not None else {}),
         **({"stoolScore": r.stool_score} if r.stool_score is not None else {})}
        for r in records if r.date >= cutoff
    ]
    stats_summary = ai_tools.weekly_stats_summary(pet, list(weights), list(records), alert_count)

    try:
        data = await ai_tools.weekly_report(pet, stats_summary, recent)
    except Exception as e:
        raise HTTPException(502, f"周报生成失败：{e}")
    # 周报落入分析历史（与前端 mock 对齐），供「历史分析」翻阅
    now = datetime.now().isoformat()
    db.add(AiHistoryItem(pet_id=pet_id, kind="weeklyReport", payload=data, generated_at=now))
    trim_history(db, pet_id)
    quota.record_usage(db, user_key, "report")
    db.commit()
    return WeeklyReportOut(title=data["title"], body=data["body"],
                           highlights=data["highlights"], stars=data["stars"])


@router.post("/alerts/{alert_id}/ai/explain", response_model=AlertExplainOut)
async def ai_explain_alert(
    alert_id: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """AI 告警解读：告警 → 可能原因 / 严重程度 / 处理建议。"""
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(404, "alert not found")
    get_owned_pet(db, user, alert.pet_id)  # 反查归属
    pet = db.get(Pet, alert.pet_id)
    user_key, _ = _quota(db, user, "explain")
    try:
        data = await ai_tools.explain_alert(pet, alert)
    except Exception as e:
        raise HTTPException(502, f"告警解读失败：{e}")
    quota.record_usage(db, user_key, "explain")
    db.commit()
    return AlertExplainOut(cause=data["cause"], severity=data["severity"],
                           action=data["action"], isUrgent=data["isUrgent"])
