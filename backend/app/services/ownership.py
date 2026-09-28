"""
归属校验：数据隔离的统一入口（云端同学《数据库表结构与开发说明》第 2/3 条）。
- 所有宠物域接口（健康档案/看护/体重/告警…）先经 get_owned_pet 核对归属
- 无权与不存在统一 404，不泄露他人资源是否存在
"""
from fastapi import HTTPException
from sqlalchemy.orm import Session

from .. import models


def get_owned_pet(db: Session, user: models.User, pet_id: str) -> models.Pet:
    """宠物必须属于当前登录账号；否则统一 404（不区分「不存在」与「无权」）。"""
    pet = db.get(models.Pet, pet_id)
    if pet is None or pet.user_id != user.id:
        raise HTTPException(404, "宠物不存在")
    return pet
