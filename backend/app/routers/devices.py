"""
设备接口（表结构文档第二批）：账号绑定自己的设备（摄像头/空调伴侣/温湿度计）。
- 一台设备可关联多只宠物；(provider, providerDeviceId) 全局唯一防重复绑定
- 所有操作按 owner_user_id 归属校验；绑定要求宠物与设备同属一个账号
- 摄像头流本身归 go2rtc 链路，这里管的是「账号 ↔ 设备」的绑定关系
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import auth, models
from ..db import get_db
from ..models import Device, Pet, PetDeviceBinding
from ..schemas import DeviceIn, DeviceOut
from ..services.ownership import get_owned_pet

router = APIRouter()


def device_out(db: Session, d: Device) -> DeviceOut:
    count = db.query(PetDeviceBinding).filter_by(device_id=d.id).count()
    return DeviceOut(
        id=d.id, provider=d.provider, providerDeviceId=d.provider_device_id,
        deviceType=d.device_type, displayName=d.display_name,
        createdAt=d.created_at, boundPetCount=count,
    )


def _get_owned_device(db: Session, user: models.User, device_id: str) -> Device:
    d = db.get(Device, device_id)
    if d is None or d.owner_user_id != user.id:
        raise HTTPException(404, "设备不存在")
    return d


@router.get("/devices", response_model=list[DeviceOut])
def list_devices(db: Session = Depends(get_db), user: models.User = Depends(auth.get_current_user)):
    """只返回当前账号绑定的设备。"""
    rows = db.query(Device).filter_by(owner_user_id=user.id).order_by(Device.created_at).all()
    return [device_out(db, d) for d in rows]


@router.post("/devices", response_model=DeviceOut)
def create_device(
    body: DeviceIn,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """登记一台设备（providerDeviceId 用稳定标识：米家 did / RTSP 地址）。"""
    dup = db.query(Device).filter_by(provider=body.provider, provider_device_id=body.provider_device_id).first()
    if dup:
        raise HTTPException(409, "该设备已被绑定（同一台设备不能重复登记）")
    d = Device(
        owner_user_id=user.id,
        provider=body.provider,
        provider_device_id=body.provider_device_id,
        device_type=body.device_type,
        display_name=body.display_name or body.device_type,
        created_at=datetime.now().isoformat(),
    )
    db.add(d)
    db.commit()
    return device_out(db, d)


@router.delete("/devices/{device_id}")
def delete_device(
    device_id: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """删除设备并级联解除其全部宠物绑定。"""
    d = _get_owned_device(db, user, device_id)
    db.query(PetDeviceBinding).filter_by(device_id=device_id).delete()
    db.delete(d)
    db.commit()
    return {"ok": True}


@router.get("/pets/{pet_id}/devices", response_model=list[DeviceOut])
def list_pet_devices(
    pet_id: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    get_owned_pet(db, user, pet_id)
    binds = db.query(PetDeviceBinding).filter_by(pet_id=pet_id).all()
    return [device_out(db, db.get(Device, b.device_id)) for b in binds]


@router.post("/pets/{pet_id}/devices/{device_id}/bind", response_model=DeviceOut)
def bind_device(
    pet_id: str,
    device_id: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """绑定宠物 ↔ 设备（同账号校验；一台设备可关联多只宠物）。"""
    get_owned_pet(db, user, pet_id)
    d = _get_owned_device(db, user, device_id)
    if db.query(PetDeviceBinding).filter_by(pet_id=pet_id, device_id=device_id).first():
        return device_out(db, d)  # 幂等：已绑定直接返回
    db.add(PetDeviceBinding(pet_id=pet_id, device_id=device_id))
    db.commit()
    return device_out(db, d)


@router.delete("/pets/{pet_id}/devices/{device_id}/bind")
def unbind_device(
    pet_id: str,
    device_id: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    get_owned_pet(db, user, pet_id)
    _get_owned_device(db, user, device_id)
    db.query(PetDeviceBinding).filter_by(pet_id=pet_id, device_id=device_id).delete()
    db.commit()
    return {"ok": True}
