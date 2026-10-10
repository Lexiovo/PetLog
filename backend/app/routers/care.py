"""看护模块接口：状态 / 告警 / 时间线 / 环境 / 空调开关 / AI 联动。
摄像头流不在本模块（归 go2rtc 链路）；行为状态数据源后续接识别模型，先落库读库。
空调/净化器控制走「当前用户绑定的米家账号」真实 MIoT 云接口（米家 App 可同步看到状态）；
未绑定米家账号时返回空态，不写死演示数据、不走全局兜底。
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from .. import auth, models
from ..services import mi_client, quota
from ..models import (
    Alert,
    CareStatus,
    Device,
    Pet,
    TimelineEvent,
)
from ..schemas import (
    AcToggleIn,
    AirQualityOut,
    AcToggleOut,
    AlertOut,
    ClimateAutoIn,
    ClimateAutoOut,
    EnvironmentOut,
    PetStatusOut,
    PurifierToggleIn,
    PurifierToggleOut,
    TimelineEventIn,
    TimelineEventOut,
)
from ..services import xiaomi_cloud
from ..services.climate_ai import should_ac_be_on
from ..services.ownership import get_owned_pet

router = APIRouter()




def _require_ac_control(db: Session, user: models.User) -> None:
    """空调控制权限：绑定 ac_partner 设备的账号，或授权演示/测试账号。
    演示米家设备在用户自己的设备绑定落地前，只对明确授权账号开放（表结构文档口径）。"""
    if is_test_email(user.email):
        return
    owns = (
        db.query(Device)
        .filter_by(owner_user_id=user.id, device_type="ac_partner")
        .first()
    )
    if owns is None:
        raise HTTPException(
            403,
            "你还没有绑定空调设备，无法操作空调。"
            "请到「我的 → 设备管理 → 空调」添加空调伴侣（did 可用探针查询），"
            "或改用团队测试账号 demo@petlog.app 体验演示设备。",
        )

# ---------------------------------------------------------------- 行为状态
@router.get("/pets/{pet_id}/status", response_model=PetStatusOut)
def get_status(pet_id: str, db: Session = Depends(get_db), user: models.User = Depends(auth.get_current_user)):
    get_owned_pet(db, user, pet_id)
    st = db.get(CareStatus, pet_id)
    if st is None:
        # 无状态行时给中性默认（行为识别模型接入后由模型侧写入）
        return PetStatusOut(
            emoji="🐾", label="未知", behavior="rest",
            source="AI 行为识别", updatedAt=datetime.now().isoformat(),
        )
    return PetStatusOut(
        emoji=st.emoji, label=st.label, behavior=st.behavior,
        source=st.source, updatedAt=st.updated_at,
    )


# ---------------------------------------------------------------- 告警
@router.get("/pets/{pet_id}/alerts", response_model=list[AlertOut])
def list_alerts(pet_id: str, db: Session = Depends(get_db), user: models.User = Depends(auth.get_current_user)):
    get_owned_pet(db, user, pet_id)
    rows = (
        db.query(Alert).filter_by(pet_id=pet_id, dismissed=False).order_by(Alert.time.desc()).all()
    )
    return [AlertOut(id=a.id, level=a.level, icon=a.icon, title=a.title, desc=a.desc, time=a.time) for a in rows]


@router.delete("/alerts/{alert_id}")
def dismiss_alert(alert_id: str, db: Session = Depends(get_db), user: models.User = Depends(auth.get_current_user)):
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(404, "alert not found")
    get_owned_pet(db, user, alert.pet_id)  # 反查归属，防横向越权
    alert.dismissed = True
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- 时间线
@router.get("/pets/{pet_id}/timeline", response_model=list[TimelineEventOut])
def list_timeline(
    pet_id: str,
    date: str = "",  # YYYY-MM-DD 过滤；默认今日；"all" 不过滤
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    get_owned_pet(db, user, pet_id)
    q = db.query(TimelineEvent).filter_by(pet_id=pet_id)
    if date == "all":
        pass
    else:
        day = date or datetime.now().date().isoformat()
        q = q.filter(TimelineEvent.date == day)
    rows = q.order_by(TimelineEvent.date.desc(), TimelineEvent.time.desc()).all()
    return [
        TimelineEventOut(id=t.id, time=t.time, type=t.type, icon=t.icon, act=t.act, source=t.source)
        for t in rows
    ]


@router.post("/pets/{pet_id}/timeline", response_model=TimelineEventOut)
def add_timeline(pet_id: str, body: TimelineEventIn, db: Session = Depends(get_db), user: models.User = Depends(auth.get_current_user)):
    get_owned_pet(db, user, pet_id)
    evt = TimelineEvent(
        pet_id=pet_id,
        date=datetime.now().date().isoformat(),
        time=body.time,
        type=body.type,
        icon=body.icon,
        act=body.act,
        source=body.source,
    )
    db.add(evt)
    db.commit()
    return TimelineEventOut(
        id=evt.id, time=evt.time, type=evt.type, icon=evt.icon, act=evt.act, source=evt.source
    )


# ---------------------------------------------------------------- 环境 / 空调
# 全部走「当前用户绑定的米家账号」，无绑定 → 空态（不写死演示数据、不走全局兜底）。
# 开关状态实时读设备（miot_get_prop），不用本地记录 —— 展示的就是真实状态。
_ENV_CACHE_TTL = 30.0  # 秒：环境读数进程内缓存，避免看护页频繁打云接口/触发风控
_env_cache: dict[str, tuple[float, dict]] = {}


def _user_device(db: Session, user_id: str, device_type: str) -> Device | None:
    return (
        db.query(Device)
        .filter_by(owner_user_id=user_id, device_type=device_type)
        .first()
    )


def _require_ac_control(db: Session, user: models.User) -> None:
    """空调控制权限：必须已绑定米家账号且有 ac_partner 设备（无测试账号特判）。"""
    from ..models import MiAccountBinding

    row = db.query(MiAccountBinding).filter_by(user_id=user.id).first()
    if row is None or row.status != "active":
        raise HTTPException(
            403, "还没有绑定米家账号：请到「我的 → 米家账号」登录你的小米账号。"
        )
    if _user_device(db, user.id, "ac_partner") is None:
        raise HTTPException(
            403, "米家账号下没有空调伴侣：请在米家 App 确认设备在线，或到「我的 → 米家账号」重新同步设备。"
        )


async def _read_environment_live(db: Session, user: models.User) -> dict:
    """读当前用户的真实环境（传感器 / 空气质量 / 开关状态）。失败字段为 None，不抛错。"""
    out = {"tempC": None, "humidity": None, "airQuality": None,
           "acOn": None, "purifierOn": None, "note": ""}
    try:
        cli = await mi_client.get_client(user.id)
    except (mi_client.MiNotBound, mi_client.MiAuthExpired):
        out["note"] = "未绑定米家账号，环境与设备控制需先登录"
        return out

    # 传感器：优先用户绑的 sensor，其次净化器（自带温湿度）
    sensor = _user_device(db, user.id, "sensor")
    sensor_did = sensor.provider_device_id if sensor else ""
    sensor_model = sensor.model if sensor else ""
    if not sensor_did:
        pur = _user_device(db, user.id, "purifier")
        if pur is not None:
            sensor_did, sensor_model = pur.provider_device_id, pur.model
    if sensor_did:
        try:
            reading = await xiaomi_cloud.read_sensor(cli.service, sensor_did, sensor_model)
            if reading:
                out["tempC"], out["humidity"] = reading[0], reading[1]
        except Exception:  # noqa: BLE001
            pass

    purifier = _user_device(db, user.id, "purifier")
    if purifier is not None:
        try:
            air = await xiaomi_cloud.read_air(cli.service, purifier.provider_device_id, purifier.model)
            if air:
                out["airQuality"] = air
        except Exception:  # noqa: BLE001
            pass

    # 开关状态：实时读设备
    ac = _user_device(db, user.id, "ac_partner")
    if ac is not None:
        out["acOn"] = await xiaomi_cloud.get_power(cli.service, ac.provider_device_id)
    if purifier is not None:
        out["purifierOn"] = await xiaomi_cloud.get_power(cli.service, purifier.provider_device_id)
    return out


@router.get("/environment", response_model=EnvironmentOut)
async def get_environment(db: Session = Depends(get_db), user: models.User = Depends(auth.get_current_user)):
    """当前用户家庭环境读数（真实设备）。
    未绑定米家账号 / 无对应设备时字段为 null —— 不写死演示数据。"""
    import time as _time

    cached = _env_cache.get(user.id)
    if cached and _time.time() - cached[0] < _ENV_CACHE_TTL:
        return EnvironmentOut(**cached[1])

    data = await _read_environment_live(db, user)
    _env_cache[user.id] = (_time.time(), data)
    return EnvironmentOut(**data)


@router.post("/environment/ac", response_model=AcToggleOut)
async def toggle_ac(body: AcToggleIn, db: Session = Depends(get_db), user: models.User = Depends(auth.get_current_user)):
    """空调开关：走当前用户绑定的米家账号真实下发（米家 App 同步可见）。"""
    _require_ac_control(db, user)
    ac = _user_device(db, user.id, "ac_partner")
    try:
        cli = await mi_client.get_client(user.id)
        await xiaomi_cloud.set_ac_power(
            cli.service,
            ac.provider_device_id,
            body.on,
            body.temp_c if (body.on and body.temp_c is not None) else (settings.CLIMATE_TARGET_TEMP if body.on else None),
            body.mode,
        )
    except mi_client.MiNotBound as e:
        raise HTTPException(403, str(e))
    except mi_client.MiAuthExpired as e:
        raise HTTPException(401, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"米家云控制失败: {e}")
    _env_cache.pop(user.id, None)
    return AcToggleOut(acOn=body.on)


@router.post("/environment/purifier", response_model=PurifierToggleOut)
async def toggle_purifier(
    body: PurifierToggleIn,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """空气净化器开关：走当前用户绑定的米家账号真实下发。"""
    from ..models import MiAccountBinding

    row = db.query(MiAccountBinding).filter_by(user_id=user.id).first()
    if row is None or row.status != "active":
        raise HTTPException(403, "还没有绑定米家账号：请到「我的 → 米家账号」登录你的小米账号。")
    purifier = _user_device(db, user.id, "purifier")
    if purifier is None:
        raise HTTPException(403, "米家账号下没有空气净化器：请到「我的 → 米家账号」重新同步设备。")
    try:
        cli = await mi_client.get_client(user.id)
        await xiaomi_cloud.set_purifier_power(cli.service, purifier.provider_device_id, body.on)
    except mi_client.MiNotBound as e:
        raise HTTPException(403, str(e))
    except mi_client.MiAuthExpired as e:
        raise HTTPException(401, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"米家云控制失败: {e}")
    _env_cache.pop(user.id, None)
    return PurifierToggleOut(purifierOn=body.on)


@router.post("/environment/climate/auto", response_model=ClimateAutoOut)
async def climate_auto(
    body: ClimateAutoIn | None = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """
    AI 联动巡检：读室温（用户绑定的传感器；否则用前端传入值）
    → AI/规则判断 → 需要时通过米家云真实开关空调。
    受每日配额保护；前端可在打开看护页时调用，也可由定时任务触发。
    """
    _require_ac_control(db, user)
    user_key, is_test = quota.quota_of(user)
    quota.ensure_available(db, user_key, "climate", is_test)

    data = await _read_environment_live(db, user)
    temp: float | None = data["tempC"]
    humidity: float | None = data["humidity"]

    if body and body.temp_c is not None:
        temp = body.temp_c
        if body.humidity is not None:
            humidity = body.humidity

    if temp is None:
        return ClimateAutoOut(
            tempC=None, humidity=humidity,
            decision=bool(data["acOn"]), acOn=bool(data["acOn"]),
            control="none",
            detail="未获取到温湿度读数（未绑定传感器且未传入室温），无法判断",
        )

    pet_name = "宠物"
    pet = db.query(Pet).filter_by(user_id=user.id).order_by(Pet.id).first()
    if pet:
        pet_name = pet.name
    decision, target_temp, detail = await should_ac_be_on(temp, humidity, pet_name)

    ac = _user_device(db, user.id, "ac_partner")
    current = bool(data["acOn"])
    if decision != current:
        try:
            cli = await mi_client.get_client(user.id)
            await xiaomi_cloud.set_ac_power(cli.service, ac.provider_device_id,
                                            decision, target_temp if decision else None)
        except mi_client.MiNotBound as e:
            raise HTTPException(403, str(e))
        except mi_client.MiAuthExpired as e:
            raise HTTPException(401, str(e))
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, f"米家云控制失败: {e}")
    _env_cache.pop(user.id, None)
    quota.record_usage(db, user_key, "climate")
    db.commit()

    return ClimateAutoOut(
        tempC=temp,
        humidity=humidity,
        decision=decision,
        acOn=decision,
        control="xiaomi-cloud",
        detail=detail,
    )
