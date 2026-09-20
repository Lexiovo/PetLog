"""看护模块接口：状态 / 告警 / 时间线 / 安抚 / 环境 / 空调开关。
摄像头流不在本模块（归 go2rtc 链路）；行为状态数据源后续接识别模型，先落库读库。
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import (
    Alert,
    CareStatus,
    Environment,
    Pet,
    PetSootheActive,
    SootheOption,
    TimelineEvent,
)
from ..schemas import (
    AcToggleIn,
    AcToggleOut,
    AlertOut,
    EnvironmentOut,
    PetStatusOut,
    SootheIn,
    SootheOptionOut,
    SootheResultOut,
    TimelineEventIn,
    TimelineEventOut,
)

router = APIRouter()


def _get_pet_or_404(db: Session, pet_id: str) -> Pet:
    pet = db.get(Pet, pet_id)
    if pet is None:
        raise HTTPException(404, "pet not found")
    return pet


# ---------------------------------------------------------------- 行为状态
@router.get("/pets/{pet_id}/status", response_model=PetStatusOut)
def get_status(pet_id: str, db: Session = Depends(get_db)):
    _get_pet_or_404(db, pet_id)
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
def list_alerts(pet_id: str, db: Session = Depends(get_db)):
    _get_pet_or_404(db, pet_id)
    rows = (
        db.query(Alert).filter_by(pet_id=pet_id, dismissed=False).order_by(Alert.time.desc()).all()
    )
    return [AlertOut(id=a.id, level=a.level, icon=a.icon, title=a.title, desc=a.desc, time=a.time) for a in rows]


@router.delete("/alerts/{alert_id}")
def dismiss_alert(alert_id: str, db: Session = Depends(get_db)):
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(404, "alert not found")
    alert.dismissed = True
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- 时间线
@router.get("/pets/{pet_id}/timeline", response_model=list[TimelineEventOut])
def list_timeline(pet_id: str, db: Session = Depends(get_db)):
    _get_pet_or_404(db, pet_id)
    rows = (
        db.query(TimelineEvent).filter_by(pet_id=pet_id).order_by(TimelineEvent.time.desc()).all()
    )
    return [TimelineEventOut(id=t.id, time=t.time, type=t.type, icon=t.icon, act=t.act) for t in rows]


@router.post("/pets/{pet_id}/timeline", response_model=TimelineEventOut)
def add_timeline(pet_id: str, body: TimelineEventIn, db: Session = Depends(get_db)):
    _get_pet_or_404(db, pet_id)
    evt = TimelineEvent(pet_id=pet_id, time=body.time, type=body.type, icon=body.icon, act=body.act)
    db.add(evt)
    db.commit()
    return TimelineEventOut(id=evt.id, time=evt.time, type=evt.type, icon=evt.icon, act=evt.act)


# ---------------------------------------------------------------- 安抚
@router.get("/soothe-options", response_model=list[SootheOptionOut])
def soothe_options(petId: str, db: Session = Depends(get_db)):
    """query 参数 petId：active 取该宠物的持久化选择。"""
    active_row = db.get(PetSootheActive, petId)
    active_id = active_row.option_id if active_row else None
    opts = db.query(SootheOption).order_by(SootheOption.id).all()
    return [
        SootheOptionOut(id=o.id, emoji=o.emoji, label=o.label, active=(o.id == active_id))
        for o in opts
    ]


@router.post("/pets/{pet_id}/soothe", response_model=SootheResultOut)
def trigger_soothe(pet_id: str, body: SootheIn, db: Session = Depends(get_db)):
    option_id = body.option_id
    if not option_id or db.get(SootheOption, option_id) is None:
        raise HTTPException(404, "soothe option not found")
    _get_pet_or_404(db, pet_id)
    row = db.get(PetSootheActive, pet_id)
    if row is None:
        row = PetSootheActive(pet_id=pet_id, option_id=option_id)
        db.add(row)
    else:
        row.option_id = option_id
    db.commit()
    return SootheResultOut(ok=True, optionId=option_id)


# ---------------------------------------------------------------- 环境 / 空调
def _env(db: Session) -> Environment:
    env = db.get(Environment, "default")
    if env is None:
        env = Environment(id="default")
        db.add(env)
        db.commit()
    return env


@router.get("/environment", response_model=EnvironmentOut)
def get_environment(db: Session = Depends(get_db)):
    env = _env(db)
    return EnvironmentOut(tempC=env.temp_c, humidity=env.humidity, note=env.note, acOn=env.ac_on)


@router.post("/environment/ac", response_model=AcToggleOut)
def toggle_ac(body: AcToggleIn, db: Session = Depends(get_db)):
    """空调联动开关。真实设备控制后续对接 Home Assistant（见 docs/architecture/ha-ac-control.md）。"""
    env = _env(db)
    env.ac_on = body.on
    db.commit()
    return AcToggleOut(acOn=env.ac_on)
