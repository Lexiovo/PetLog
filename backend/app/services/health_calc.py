"""健康档案服务端计算：组装 HealthProfile、模块 detail、体重同步语义。"""
from sqlalchemy.orm import Session

from .. import models
from ..schemas import (
    HealthInsightOut,
    HealthModuleOut,
    HealthProfileOut,
    HealthRecordOut,
    WeightEntryOut,
)


def record_out(r: models.HealthRecord) -> HealthRecordOut:
    return HealthRecordOut(
        id=r.id,
        moduleId=r.module_id,
        kind=r.kind,
        title=r.title,
        date=r.date,
        note=r.note,
        foodStatus=r.food_status,
        tempC=r.temp_c,
        stoolScore=r.stool_score,
        dewormScope=r.deworm_scope,
        nextDueDate=r.next_due_date,
    )


def module_detail(db: Session, pet_id: str, m: models.HealthModule) -> str:
    """体重模块走 weight_entries（与前端 withComputedDetails 特判一致）。"""
    if m.id == "weight":
        rows = (
            db.query(models.WeightEntry)
            .filter(models.WeightEntry.pet_id == pet_id)
            .order_by(models.WeightEntry.date)
            .all()
        )
        if not rows:
            return "点击添加记录"
        return f"{len(rows)} 条 · 最近 {rows[-1].date}"
    recs = (
        db.query(models.HealthRecord)
        .filter(models.HealthRecord.pet_id == pet_id, models.HealthRecord.module_id == m.id)
        .all()
    )
    if not recs:
        return m.detail or ""
    latest = max(r.date for r in recs)
    return f"{len(recs)} 条 · 最近 {latest}"


def build_profile(db: Session, pet_id: str) -> HealthProfileOut | None:
    profile = db.get(models.HealthProfile, pet_id)
    if profile is None:
        return None

    modules = (
        db.query(models.HealthModule)
        .filter(models.HealthModule.pet_id == pet_id)
        .order_by(models.HealthModule.sort_order)
        .all()
    )
    records = (
        db.query(models.HealthRecord)
        .filter(models.HealthRecord.pet_id == pet_id)
        .order_by(models.HealthRecord.date)
        .all()
    )
    weights = (
        db.query(models.WeightEntry)
        .filter(models.WeightEntry.pet_id == pet_id)
        .order_by(models.WeightEntry.date)
        .all()
    )

    insight = (
        HealthInsightOut(
            summary=profile.insight["summary"],
            score=profile.insight["score"],
            priority=profile.insight["priority"],
            signals=profile.insight.get("signals", []),
            generatedAt=profile.insight["generatedAt"],
            source=profile.insight["source"],
        )
        if profile.insight
        else None
    )

    return HealthProfileOut(
        petId=pet_id,
        insight=insight,
        weightLog=[WeightEntryOut(date=w.date, kg=w.kg) for w in weights],
        modules=[
            HealthModuleOut(
                id=m.id,
                emoji=m.emoji,
                title=m.title,
                detail=module_detail(db, pet_id, m),
                custom=m.custom if m.custom else None,
            )
            for m in modules
        ],
        records=[record_out(r) for r in records],
    )


def sync_pet_weight(db: Session, pet_id: str) -> None:
    """宠物档案当前体重 = 最新一条体重记录（新增/编辑/删除后调用）。"""
    pet = db.get(models.Pet, pet_id)
    if pet is None:
        return
    last = (
        db.query(models.WeightEntry)
        .filter(models.WeightEntry.pet_id == pet_id)
        .order_by(models.WeightEntry.date.desc())
        .first()
    )
    if last:
        pet.weight_kg = last.kg
