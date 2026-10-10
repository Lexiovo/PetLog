"""看护模块接口：状态 / 告警 / 时间线 / 环境 / 空调开关 / AI 联动。
摄像头流不在本模块（归 go2rtc 链路）；行为状态数据源后续接识别模型，先落库读库。
空调控制：配置米家云凭证后走真实 MIoT 云接口（米家 App 可同步看到状态变化）；
未配置时回退本地状态存储（mock 演示）。
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from .. import auth, models
from ..services import quota
from ..services.quota import is_test_email
from ..models import (
    Alert,
    CareStatus,
    Device,
    Environment,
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
def _env(db: Session) -> Environment:
    env = db.get(Environment, "default")
    if env is None:
        env = Environment(id="default")
        db.add(env)
        db.commit()
    return env


@router.get("/environment", response_model=EnvironmentOut)
async def get_environment(db: Session = Depends(get_db), user: models.User = Depends(auth.get_current_user)):
    """家庭环境读数（真实设备优先）。
    - 温湿度：米家传感器/净化器 → 真实读数；未配置则 null
    - 空气质量：米家空气净化器 → 真实读数；未配置则 null
    - 开关状态：本地记录（控制走 /environment/ac|purifier 真实下发）
    不再写死演示数据。
    """
    env = _env(db)
    temp: float | None = None
    humidity: float | None = None
    air_quality = None

    # 1. 温湿度：用户绑定的 sensor 设备优先，其次全局配置
    sensor_did = settings.XIAOMI_SENSOR_DID
    bound_sensor = (
        db.query(Device)
        .filter_by(owner_user_id=user.id, device_type="sensor")
        .first()
    )
    if bound_sensor:
        sensor_did = bound_sensor.provider_device_id
    if xiaomi_cloud.is_configured() and sensor_did:
        try:
            sensor = await xiaomi_cloud.read_sensor(sensor_did)
            if sensor:
                temp, humidity = sensor[0], sensor[1]
        except Exception:
            pass  # 读取失败不阻断，字段保持 null

    # 2. 空气质量：用户绑定的 purifier 设备优先，其次全局配置
    purifier_did = settings.XIAOMI_PURIFIER_DID
    bound_purifier = (
        db.query(Device)
        .filter_by(owner_user_id=user.id, device_type="purifier")
        .first()
    )
    if bound_purifier:
        purifier_did = bound_purifier.provider_device_id
    if xiaomi_cloud.is_configured() and purifier_did:
        try:
            air = await xiaomi_cloud.read_air(purifier_did)
            if air:
                air_quality = AirQualityOut(**air)
        except Exception:
            pass

    return EnvironmentOut(
        tempC=temp, humidity=humidity, note=env.note,
        acOn=env.ac_on, purifierOn=env.purifier_on,
        airQuality=air_quality,
    )


@router.post("/environment/ac", response_model=AcToggleOut)
async def toggle_ac(body: AcToggleIn, db: Session = Depends(get_db), user: models.User = Depends(auth.get_current_user)):
    """空调开关。配置米家云后控制真实设备（米家 App 同步可见）；否则本地 mock。"""
    _require_ac_control(db, user)
    env = _env(db)
    if xiaomi_cloud.is_configured():
        try:
            await xiaomi_cloud.set_ac_power(
                body.on,
                body.temp_c if (body.on and body.temp_c is not None) else (settings.CLIMATE_TARGET_TEMP if body.on else None),
                body.mode,
            )
        except Exception as e:
            raise HTTPException(502, f"米家云控制失败: {e}")
    env.ac_on = body.on
    db.commit()
    return AcToggleOut(acOn=env.ac_on)


@router.post("/environment/purifier", response_model=PurifierToggleOut)
async def toggle_purifier(
    body: PurifierToggleIn,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """空气净化器开关。配置米家云后控制真实设备；否则本地 mock。"""
    env = _env(db)
    if xiaomi_cloud.is_configured() and settings.XIAOMI_PURIFIER_DID:
        try:
            await xiaomi_cloud.set_purifier_power(body.on)
        except Exception as e:
            raise HTTPException(502, f"米家云控制失败: {e}")
    env.purifier_on = body.on
    db.commit()
    return PurifierToggleOut(purifierOn=env.purifier_on)


@router.post("/environment/climate/auto", response_model=ClimateAutoOut)
async def climate_auto(
    body: ClimateAutoIn | None = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """
    AI 联动巡检：读室温（真传感器 → 小米云；否则用前端传入值）
    → AI/规则判断 → 需要时通过米家云真实开关空调。
    受每日配额保护；前端可在打开看护页时调用，也可由定时任务触发。
    """
    _require_ac_control(db, user)
    # 配额：按登录账号计；超限 429。先查后记，执行失败不扣次
    user_key, is_test = quota.quota_of(user)
    quota.ensure_available(db, user_key, "climate", is_test)

    env = _env(db)
    temp: float | None = None
    humidity: float | None = None

    # 1. 温湿度来源：用户绑定的 sensor 设备优先，其次全局配置，再次请求体
    sensor_did = settings.XIAOMI_SENSOR_DID
    bound_sensor = (
        db.query(Device)
        .filter_by(owner_user_id=user.id, device_type="sensor")
        .first()
    )
    if bound_sensor:
        sensor_did = bound_sensor.provider_device_id
    if xiaomi_cloud.is_configured() and sensor_did:
        try:
            sensor = await xiaomi_cloud.read_sensor(sensor_did)
            if sensor and sensor[0] is not None:
                temp, humidity = sensor[0], sensor[1]
        except Exception:
            pass  # 传感器读取失败不阻断，回退下一级数据源
    if body and body.temp_c is not None:
        temp = body.temp_c
        if body.humidity is not None:
            humidity = body.humidity

    # 无温湿度读数时无法判断，直接返回现状（不写死假温度）
    if temp is None:
        return ClimateAutoOut(
            tempC=None, humidity=humidity,
            decision=env.ac_on, acOn=env.ac_on,
            control="none",
            detail="未获取到温湿度读数（未绑定传感器且未传入室温），无法判断",
        )

    # 2. AI / 规则判断（默认规则；CLIMATE_AI=deepseek 时走 LLM，失败自动回退规则）
    pet_name = "宠物"
    pet = db.query(Pet).filter_by(user_id=user.id).order_by(Pet.id).first()
    if pet:
        pet_name = pet.name
    decision, target_temp, detail = await should_ac_be_on(temp, humidity, pet_name)

    # 3. 执行：与手动开关同一条通道——米家云（或本地 mock）
    control = "local-mock"
    if decision != env.ac_on:
        if xiaomi_cloud.is_configured():
            try:
                await xiaomi_cloud.set_ac_power(decision, target_temp if decision else None)
                control = "xiaomi-cloud"
            except Exception as e:
                raise HTTPException(502, f"米家云控制失败: {e}")
        env.ac_on = decision
    elif xiaomi_cloud.is_configured():
        control = "xiaomi-cloud"  # 状态已符合判断，虽未下发指令但链路是真实的
    env.temp_c = temp
    env.humidity = humidity if humidity is not None else env.humidity
    quota.record_usage(db, user_key, "climate")
    db.commit()

    return ClimateAutoOut(
        tempC=temp,
        humidity=humidity,
        decision=decision,
        acOn=env.ac_on,
        control=control,
        detail=detail,
    )
