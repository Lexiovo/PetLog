"""宠物 CRUD + 档案初始化。全部要求登录；宠物按 user_id 归属隔离（新增自动归当前账号）。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import auth, models
from ..db import get_db
from ..models import (
    Alert,
    CareStatus,
    HealthModule,
    HealthProfile,
    HealthRecord,
    Pet,
    TimelineEvent,
    WeightEntry,
)
from ..schemas import PetIn, PetOut
from ..seed import PRESET_MODULES
from ..services import blob
from ..services.ownership import get_owned_pet

router = APIRouter()


def pet_out(p: Pet) -> PetOut:
    return PetOut(
        id=p.id, name=p.name, species=p.species, breed=p.breed, sex=p.sex,
        ageYears=p.age_years, weightKg=p.weight_kg, avatar=blob.avatar_out(p.avatar),
        neutered=p.neutered,
    )


@router.get("/pets", response_model=list[PetOut])
def list_pets(
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """只返回当前账号的宠物。"""
    pets = db.query(Pet).filter(Pet.user_id == user.id).order_by(Pet.id).all()
    return [pet_out(p) for p in pets]


@router.get("/pets/{pet_id}", response_model=PetOut)
def get_pet(
    pet_id: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    return pet_out(get_owned_pet(db, user, pet_id))


@router.post("/pets", response_model=PetOut)
def create_pet(
    body: PetIn,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """新增宠物自动归属当前登录账号（不信任客户端传的 user_id）。"""
    p = Pet(
        user_id=user.id,
        name=body.name, species=body.species, breed=body.breed, sex=body.sex,
        age_years=body.age_years, weight_kg=body.weight_kg,
        # 写入归一化：客户端可能把「读出来的取流地址」原样回传，存库只留干净的存储路径
        avatar=blob.pathname_from_avatar_url(body.avatar),
        neutered=body.neutered,
    )
    db.add(p)
    db.flush()
    # 新宠物：空档案（insight=null，前端展示生成 CTA）+ 全套预设模块
    db.add(HealthProfile(pet_id=p.id, insight=None))
    for i, m in enumerate(PRESET_MODULES):
        db.add(HealthModule(
            pet_id=p.id,
            id=m["id"],  # 前端按预设 id（weight/diet/export…）做特判，必须保留
            emoji=m["emoji"],
            title=m["title"],
            detail="点击添加记录",
            custom=False,
            sort_order=i,
        ))
    db.commit()
    return pet_out(p)


@router.patch("/pets/{pet_id}", response_model=PetOut)
def update_pet(
    pet_id: str,
    body: PetIn,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    p = get_owned_pet(db, user, pet_id)
    p.name = body.name
    p.species = body.species
    p.breed = body.breed
    p.sex = body.sex
    p.age_years = body.age_years
    p.weight_kg = body.weight_kg
    p.avatar = blob.pathname_from_avatar_url(body.avatar)
    p.neutered = body.neutered
    db.commit()
    return pet_out(p)


@router.delete("/pets/{pet_id}")
def delete_pet(
    pet_id: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    p = get_owned_pet(db, user, pet_id)
    avatar_path = p.avatar  # commit 前取，删除后不再碰 ORM 对象
    # 关联数据一并清理（先子后父）
    for model in (HealthRecord, WeightEntry, HealthModule, HealthProfile,
                  Alert, TimelineEvent, CareStatus):
        db.query(model).filter_by(pet_id=pet_id).delete()
    db.delete(p)
    db.commit()
    # 头像本体也删掉：Blob 里的孤儿文件没人会再引用（失败不影响主流程）
    if blob.is_avatar_pathname(avatar_path):
        blob.delete(avatar_path)
    return {"ok": True}
