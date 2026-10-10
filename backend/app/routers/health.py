"""健康档案接口：档案读取、记录/模块/体重 CRUD、AI 分析刷新。
全部要求登录 + 归属校验（云端同学表结构文档第 2/3 条：按记录 ID 操作也要反查宠物归属，
无权与不存在统一 404）。
"""
from datetime import date as date_cls

from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..db import get_db
from .. import auth, models
from ..services import quota
from ..models import AiHistoryItem, HealthModule, HealthProfile, HealthRecord, Pet, WeightEntry, uid
from ..schemas import (
    HealthInsightOut,
    HealthModuleIn,
    HealthModuleOut,
    HealthProfileOut,
    HealthRecordIn,
    HealthRecordOut,
    HealthRecordPatch,
    WeightEntryIn,
    WeightEntryOut,
)
from ..services.export_pdf import build_health_pdf
from ..services.health_calc import build_profile, record_out, sync_pet_weight, trim_history
from ..services.insight import InsightInput, generate_insight
from ..services.ownership import get_owned_pet

router = APIRouter()

MAX_WEIGHT_ENTRIES = 24
CUSTOM_MODULE_LIMIT_BEFORE_EXPORT = True  # 自定义模块插在「一键导出」之前


def _today() -> str:
    return date_cls.today().isoformat()


# ---------------------------------------------------------------- 档案读取
@router.get("/pets/{pet_id}/health-profile", response_model=HealthProfileOut)
def get_health_profile(
    pet_id: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    get_owned_pet(db, user, pet_id)
    profile = build_profile(db, pet_id)
    if profile is None:
        raise HTTPException(404, "health profile not found")
    return profile


# ---------------------------------------------------------------- 记录 CRUD
@router.post("/pets/{pet_id}/health-records", response_model=HealthRecordOut)
def create_record(
    pet_id: str,
    body: HealthRecordIn,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    get_owned_pet(db, user, pet_id)
    if not body.module_id:
        raise HTTPException(422, "moduleId is required")
    rec = HealthRecord(
        pet_id=pet_id,
        module_id=body.module_id,
        kind=body.kind,
        title=body.title,
        date=body.date,
        note=body.note,
        food_status=body.food_status,
        temp_c=body.temp_c,
        stool_score=body.stool_score,
        deworm_scope=body.deworm_scope,
        next_due_date=body.next_due_date,
    )
    db.add(rec)
    db.commit()
    return record_out(rec)


@router.patch("/health-records/{record_id}", response_model=HealthRecordOut)
def update_record(
    record_id: str,
    body: HealthRecordPatch,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    rec = db.get(HealthRecord, record_id)
    if rec is None:
        raise HTTPException(404, "record not found")
    get_owned_pet(db, user, rec.pet_id)  # 反查归属，防横向越权
    # moduleId / kind 不可改（与前端 store 契约一致）
    data = body.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(rec, key, value)
    db.commit()
    return record_out(rec)


@router.delete("/health-records/{record_id}")
def delete_record(
    record_id: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    rec = db.get(HealthRecord, record_id)
    if rec is None:
        raise HTTPException(404, "record not found")
    get_owned_pet(db, user, rec.pet_id)
    db.delete(rec)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- 自定义模块
@router.post("/pets/{pet_id}/health-modules", response_model=HealthModuleOut)
def create_module(
    pet_id: str,
    body: HealthModuleIn,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    get_owned_pet(db, user, pet_id)
    max_order = (
        db.query(HealthModule.sort_order).filter_by(pet_id=pet_id).order_by(HealthModule.sort_order.desc()).first()
    )
    sort_order = (max_order[0] + 1) if max_order else 0
    # 插在「一键导出」之前（导出永远最后）
    export_mod = db.query(HealthModule).filter_by(pet_id=pet_id, id="export").first()
    if export_mod and CUSTOM_MODULE_LIMIT_BEFORE_EXPORT:
        sort_order = export_mod.sort_order
        export_mod.sort_order += 1

    mod = HealthModule(
        pet_id=pet_id,
        id=uid("mod"),  # 自定义模块 uuid
        emoji=body.emoji,
        title=body.title,
        detail="点击添加记录",
        custom=True,
        sort_order=sort_order,
    )
    db.add(mod)
    db.commit()
    return HealthModuleOut(id=mod.id, emoji=mod.emoji, title=mod.title, detail=mod.detail, custom=True)


@router.delete("/pets/{pet_id}/health-modules/{module_id}")
def delete_module(
    pet_id: str,
    module_id: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    get_owned_pet(db, user, pet_id)
    mod = db.query(HealthModule).filter_by(pet_id=pet_id, id=module_id).first()
    if mod is None:
        raise HTTPException(404, "module not found")
    if not mod.custom:
        raise HTTPException(400, "内置模块不可删除")  # 与前端行为一致
    # 级联删除该模块下记录
    db.query(HealthRecord).filter_by(pet_id=pet_id, module_id=module_id).delete()
    db.delete(mod)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- 体重
def _weight_out_list(db: Session, pet_id: str) -> list[WeightEntryOut]:
    rows = (
        db.query(WeightEntry).filter_by(pet_id=pet_id).order_by(WeightEntry.date).all()
    )
    return [WeightEntryOut(date=w.date, kg=w.kg) for w in rows]


@router.get("/pets/{pet_id}/weights", response_model=list[WeightEntryOut])
def list_weights(
    pet_id: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    get_owned_pet(db, user, pet_id)
    return _weight_out_list(db, pet_id)


@router.post("/pets/{pet_id}/weights", response_model=WeightEntryOut)
def add_weight(
    pet_id: str,
    body: WeightEntryIn,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    get_owned_pet(db, user, pet_id)
    existing = db.query(WeightEntry).filter_by(pet_id=pet_id, date=body.date).first()
    if existing:
        existing.kg = body.kg
    else:
        db.add(WeightEntry(pet_id=pet_id, date=body.date, kg=body.kg))
    db.flush()
    _trim_weights(db, pet_id)
    sync_pet_weight(db, pet_id)
    db.commit()
    return WeightEntryOut(date=body.date, kg=body.kg)


@router.patch("/pets/{pet_id}/weights/{weight_date}", response_model=WeightEntryOut)
def update_weight(
    pet_id: str,
    weight_date: str,
    body: WeightEntryIn,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    get_owned_pet(db, user, pet_id)
    row = db.query(WeightEntry).filter_by(pet_id=pet_id, date=weight_date).first()
    if row is None:
        raise HTTPException(404, "weight entry not found")
    if body.date != weight_date:
        dup = db.query(WeightEntry).filter_by(pet_id=pet_id, date=body.date).first()
        if dup:
            raise HTTPException(409, "目标日期已有体重记录")
        row.date = body.date
    row.kg = body.kg
    db.flush()
    _trim_weights(db, pet_id)
    sync_pet_weight(db, pet_id)
    db.commit()
    return WeightEntryOut(date=row.date, kg=row.kg)


@router.delete("/pets/{pet_id}/weights/{weight_date}")
def delete_weight(
    pet_id: str,
    weight_date: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    get_owned_pet(db, user, pet_id)
    row = db.query(WeightEntry).filter_by(pet_id=pet_id, date=weight_date).first()
    if row is None:
        raise HTTPException(404, "weight entry not found")
    db.delete(row)
    db.flush()
    sync_pet_weight(db, pet_id)  # 删掉最新条时回退到次新
    db.commit()
    return {"ok": True}


def _trim_weights(db: Session, pet_id: str) -> None:
    """最多保留最近 24 条（与前端 store 契约一致）。"""
    rows = (
        db.query(WeightEntry).filter_by(pet_id=pet_id).order_by(WeightEntry.date.desc()).all()
    )
    for stale in rows[MAX_WEIGHT_ENTRIES:]:
        db.delete(stale)


# ---------------------------------------------------------------- 导出
@router.get("/pets/{pet_id}/export")
def export_health_pdf(
    pet_id: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """一键导出健康档案 PDF（浏览器直接下载）。"""
    pet = get_owned_pet(db, user, pet_id)
    profile = db.get(HealthProfile, pet_id)
    weights = db.query(WeightEntry).filter_by(pet_id=pet_id).order_by(WeightEntry.date).all()
    records = db.query(HealthRecord).filter_by(pet_id=pet_id).all()
    if profile is None:
        raise HTTPException(404, "health profile not found")
    pdf_bytes = build_health_pdf(pet, profile, weights, list(records))
    filename = f"PetLog-健康档案-{pet.name}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


# ---------------------------------------------------------------- AI 分析
def _insight_out(profile: HealthProfile) -> HealthInsightOut | None:
    if not profile.insight:
        return None
    i = profile.insight
    return HealthInsightOut(
        summary=i["summary"], score=i["score"], priority=i["priority"],
        signals=i.get("signals", []), generatedAt=i["generatedAt"], source=i["source"],
    )


@router.get("/pets/{pet_id}/insight", response_model=HealthInsightOut)
def get_insight(
    pet_id: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    get_owned_pet(db, user, pet_id)
    profile = db.get(HealthProfile, pet_id)
    out = _insight_out(profile) if profile else None
    if out is None:
        raise HTTPException(404, "insight not generated yet")
    return out


@router.post("/pets/{pet_id}/insight/refresh", response_model=HealthInsightOut)
def refresh_insight(
    pet_id: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """显式重新生成 AI 分析（不随数据变更自动重算，与前端契约一致）。
    受每日配额保护（服务端代理模式的成本闸门）。"""
    pet = get_owned_pet(db, user, pet_id)
    profile = db.get(HealthProfile, pet_id)
    if profile is None:
        raise HTTPException(404, "health profile not found")

    # 配额：按登录账号计；超限 429。先查后记，生成失败不扣次
    user_key, is_test = quota.quota_of(user)
    quota.ensure_available(db, user_key, "insight", is_test)

    weights = db.query(WeightEntry).filter_by(pet_id=pet_id).order_by(WeightEntry.date).all()
    records = db.query(HealthRecord).filter_by(pet_id=pet_id).all()
    inp = InsightInput(
        pet_name=pet.name, species=pet.species, breed=pet.breed, age_years=pet.age_years,
        weight_kg=pet.weight_kg, neutered=pet.neutered, today=_today(),
        weight_log=[{"date": w.date, "kg": w.kg} for w in weights],
        records=[record_out(r).model_dump(by_alias=True) for r in records],
    )
    insight = generate_insight(inp)
    profile.insight = insight
    # 分析历史留痕（最新在前，裁到 20 条），供「历史分析 / 两条对比」使用
    db.add(
        AiHistoryItem(
            pet_id=pet_id,
            kind="insight",
            payload=insight,
            generated_at=insight["generatedAt"],
        )
    )
    trim_history(db, pet_id)
    quota.record_usage(db, user_key, "insight")
    db.commit()
    return _insight_out(profile)
