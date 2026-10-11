"""
米家账号绑定接口（按用户隔离）。

流程：
1. `POST /mi/bind` 填账号密码 → 可能直接成功，也可能触发小米短信风控
2. 若返回 `need_otp`，前端展示验证码输入框 → `POST /mi/verify` 提交
3. 成功后自动把账号下识别到的设备（空调/净化器/传感器/摄像头）绑到当前用户名下

密码只在登录请求里用，**不落库**（token 失效后需重新登录，可能再收短信）。
错误文案为中文，前端直接透出显示。
"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import auth, models
from ..db import get_db
from ..models import Device, MiAccountBinding
from ..schemas import (
    MiAccountOut,
    MiBindIn,
    MiBindResultOut,
    MiDeviceOut,
    MiOtpIn,
    MiReloginIn,
)
from ..services import mi_client, xiaomi_cloud
from ..services.mi_client import MiAuthExpired, MiNotBound

logger = logging.getLogger("petlog")
router = APIRouter()


# ---------------------------------------------------------------- 内部工具
def _binding(db: Session, user_id: str) -> MiAccountBinding | None:
    return db.query(MiAccountBinding).filter_by(user_id=user_id).first()


def _classify_devices(raw: list[dict]) -> list[MiDeviceOut]:
    """给 device_list 结果标注 device_type / bound（是否已绑到 PetLog）。"""
    out = []
    for d in raw:
        out.append(MiDeviceOut(
            did=d.get("did", ""),
            model=d.get("model", ""),
            name=d.get("name", ""),
            deviceType=xiaomi_cloud.classify_model(d.get("model", "")),
        ))
    return out


def _auto_bind_devices(db: Session, user_id: str, raw: list[dict]) -> list[Device]:
    """按 model 分类自动绑定设备到当前用户。

    Device 表 (provider, provider_device_id) 全局唯一 —— 同一台真实设备只能绑给一个账号。
    已被别人绑走的跳过（不报错，设备列表里标 bound=False），由用户自己决定怎么办。
    """
    bound: list[Device] = []
    for d in raw:
        dtype = xiaomi_cloud.classify_model(d.get("model", ""))
        if dtype is None:
            continue
        did = str(d.get("did", ""))
        if not did:
            continue
        exists = db.query(Device).filter_by(provider="xiaomi", provider_device_id=did).first()
        if exists is not None:
            if exists.owner_user_id == user_id:
                bound.append(exists)
            continue  # 已被他人绑定 → 跳过
        row = Device(
            owner_user_id=user_id,
            provider="xiaomi",
            provider_device_id=did,
            device_type=dtype,
            display_name=str(d.get("name", "") or dtype),
            created_at=_now_iso(),
            model=str(d.get("model", "")),
        )
        db.add(row)
        bound.append(row)
    db.commit()
    return bound


def _now_iso() -> str:
    from datetime import datetime
    return datetime.now().isoformat()


def _account_out(db: Session, user: models.User, devices: list[dict] | None = None) -> MiAccountOut:
    row = _binding(db, user.id)
    if row is None:
        return MiAccountOut(bound=False, status="unbound", devices=[])
    if devices is None:
        try:
            devices = __import__("json").loads(row.device_json) if row.device_json else []
        except Exception:  # noqa: BLE001
            devices = []
    devs = _classify_devices(devices)
    # 标记哪些已绑到 PetLog
    bound_dids = {
        d.provider_device_id
        for d in db.query(Device).filter_by(owner_user_id=user.id, provider="xiaomi").all()
    }
    for d in devs:
        d.bound = d.did in bound_dids
    return MiAccountOut(
        bound=row.status == "active",
        status=row.status,
        miUsername=row.mi_username,
        boundAt=row.bound_at,
        devices=devs,
    )


# ---------------------------------------------------------------- 查询
@router.get("/mi/account", response_model=MiAccountOut)
async def get_account(
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """当前用户的米家账号绑定状态 + 设备列表（用上次快照，不打云接口）。"""
    return _account_out(db, user)


@router.get("/mi/devices", response_model=list[MiDeviceOut])
async def list_devices(
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """实时拉取米家账号下的设备（会打云接口）。"""
    try:
        raw = await mi_client.list_user_devices(user.id, live=True)
    except MiNotBound as e:
        raise HTTPException(403, str(e))
    except MiAuthExpired as e:
        raise HTTPException(401, str(e))
    devs = _classify_devices(raw)
    bound_dids = {
        d.provider_device_id
        for d in db.query(Device).filter_by(owner_user_id=user.id, provider="xiaomi").all()
    }
    for d in devs:
        d.bound = d.did in bound_dids
    return devs


# ---------------------------------------------------------------- 绑定 / 验证 / 解绑
@router.post("/mi/bind", response_model=MiBindResultOut)
async def bind(
    body: MiBindIn,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """绑定米家账号（也用于重新登录）。

    - `status=ok`：登录成功，设备已自动绑定
    - `status=need_otp`：触发小米短信风控，前端展示验证码输入框 → 调 `/mi/verify`
    - `status=failed`：账号/密码错或网络异常，`error` 为中文原因
    """
    result = await mi_client.start_bind(user.id, body.username.strip(), body.password)
    if result.status == "ok":
        _auto_bind_devices(db, user.id, result.devices or [])
        out = MiBindResultOut(status="ok", devices=_classify_devices(result.devices or []))
        # 回填 bound 标记
        bound_dids = {
            d.provider_device_id
            for d in db.query(Device).filter_by(owner_user_id=user.id, provider="xiaomi").all()
        }
        for d in out.devices:
            d.bound = d.did in bound_dids
        return out
    return MiBindResultOut(
        status=result.status,
        challengeId=result.challenge_id,
        method=result.method,
        error=result.error,
    )


@router.post("/mi/verify", response_model=MiBindResultOut)
async def verify(
    body: MiOtpIn,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """提交短信验证码，完成登录。"""
    result = await mi_client.submit_otp(user.id, body.challenge_id, body.code.strip())
    if result.status == "ok":
        _auto_bind_devices(db, user.id, result.devices or [])
        out = MiBindResultOut(status="ok", devices=_classify_devices(result.devices or []))
        bound_dids = {
            d.provider_device_id
            for d in db.query(Device).filter_by(owner_user_id=user.id, provider="xiaomi").all()
        }
        for d in out.devices:
            d.bound = d.did in bound_dids
        return out
    if result.status == "need_otp":
        # 验证码错 → miservice 会失败；若还有新挑战则给新 challengeId
        return MiBindResultOut(
            status="need_otp",
            challengeId=result.challenge_id,
            method=result.method,
            error=result.error or "验证码错误，请重新输入",
        )
    return MiBindResultOut(status="failed", error=result.error or "验证码错误，请重新登录")


@router.post("/mi/relogin", response_model=MiBindResultOut)
async def relogin(
    body: MiReloginIn,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """token 过期后重新登录（用户名已存，只补密码）。"""
    row = _binding(db, user.id)
    if row is None:
        raise HTTPException(404, "还未绑定米家账号")
    return await bind(MiBindIn(username=row.mi_username, password=body.password), db, user)


@router.delete("/mi/account")
async def unbind(
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """解绑米家账号，并移除该用户自动绑定的米家设备。"""
    await mi_client.unbind(user.id)
    removed = (
        db.query(Device)
        .filter_by(owner_user_id=user.id, provider="xiaomi")
        .delete()
    )
    db.commit()
    return {"ok": True, "removedDevices": removed}
