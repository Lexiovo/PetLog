"""宠物 CRUD + 档案初始化（新增宠物自动建空健康档案与预设模块）。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import (
    Alert,
    CareStatus,
    HealthModule,
    HealthProfile,
    HealthRecord,
    Pet,
    PetSootheActive,
    TimelineEvent,
    WeightEntry,
)
from ..schemas import PetIn, PetOut
from ..seed import PRESET_MODULES

router = APIRouter()


def pet_out(p: Pet) -> PetOut:
    return PetOut(
        id=p.id, name=p.name, species=p.species, breed=p.breed, sex=p.sex,
        ageYears=p.age_years, weightKg=p.weight_kg, avatar=p.avatar, neutered=p.neutered,
    )


@router.get("/pets", response_model=list[PetOut])
def list_pets(db: Session = Depends(get_db)):
    return [pet_out(p) for p in db.query(Pet).order_by(Pet.id).all()]


@router.get("/pets/{pet_id}", response_model=PetOut)
def get_pet(pet_id: str, db: Session = Depends(get_db)):
    p = db.get(Pet, pet_id)
    if p is None:
        raise HTTPException(404, "pet not found")
    return pet_out(p)


@router.post("/pets", response_model=PetOut)
def create_pet(body: PetIn, db: Session = Depends(get_db)):
    p = Pet(
        name=body.name, species=body.species, breed=body.breed, sex=body.sex,
        age_years=body.age_years, weight_kg=body.weight_kg, avatar=body.avatar,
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
    db.add(PetSootheActive(pet_id=p.id, option_id=None))
    db.commit()
    return pet_out(p)


@router.patch("/pets/{pet_id}", response_model=PetOut)
def update_pet(pet_id: str, body: PetIn, db: Session = Depends(get_db)):
    p = db.get(Pet, pet_id)
    if p is None:
        raise HTTPException(404, "pet not found")
    p.name = body.name
    p.species = body.species
    p.breed = body.breed
    p.sex = body.sex
    p.age_years = body.age_years
    p.weight_kg = body.weight_kg
    p.avatar = body.avatar
    p.neutered = body.neutered
    db.commit()
    return pet_out(p)


@router.delete("/pets/{pet_id}")
def delete_pet(pet_id: str, db: Session = Depends(get_db)):
    p = db.get(Pet, pet_id)
    if p is None:
        raise HTTPException(404, "pet not found")
    # 关联数据一并清理（先子后父）
    for model in (HealthRecord, WeightEntry, HealthModule, HealthProfile,
                  Alert, TimelineEvent, CareStatus, PetSootheActive):
        db.query(model).filter_by(pet_id=pet_id).delete()
    db.delete(p)
    db.commit()
    return {"ok": True}
