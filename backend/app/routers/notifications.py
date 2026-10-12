"""
App 内消息中心接口：列表 / 标记已读 / 删除 / 发起推送。
推送写入走 services.notify.send_push（业务侧触发），本模块也开放
一个通用 push 入口（如「Vlog 推送到 App 消息」按钮）。
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import auth, models
from ..db import get_db
from ..models import Notification
from ..services import notify

router = APIRouter()


class PushIn(BaseModel):
    """发起一次推送（App 内消息 + 条件外发飞书）。"""

    title: str = Field(min_length=1, max_length=120)
    desc: str = Field(default="", max_length=300)
    tone: str = Field(default="brand")  # brand | warn | accent
    icon: str = Field(default="bell")


def _owned(db: Session, user: models.User, notif_id: str) -> Notification:
    n = db.get(Notification, notif_id)
    if n is None or n.user_id != user.id:
        raise HTTPException(404, "notification not found")
    return n


@router.post("/notifications/test")
async def test_push(
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """发送一条测试推送（演示兜底：配好 webhook 后点一下，飞书群立刻收卡片）。"""
    if not user.feishu_webhook:
        raise HTTPException(422, "还没有配置飞书机器人 Webhook：请到「我的 → App 消息推送」填写")
    item, sent = await notify.send_push(
        db, user,
        title="🐾 测试推送",
        desc="这是一条来自 PetLog 的测试消息，说明推送链路已打通。",
        tone="brand", icon="bell",
    )
    # sentToFeishu 是「真的尝试外发了」，不是开关状态 —— 免打扰/开关关时应为 False
    return {
        "ok": True,
        "id": item.id,
        "sentToFeishu": sent,
        "skippedReason": None if sent else _skip_reason(user),
    }


def _skip_reason(user) -> str | None:
    from ..services.notify import _in_dnd

    if not user.feishu_webhook:
        return "未配置飞书 Webhook"
    if not user.push_enabled:
        return "推送总开关已关闭"
    if _in_dnd(user):
        return "当前处于免打扰时段"
    return None


@router.post("/notifications")
async def push_notification(
    body: PushIn,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """发起推送：落库 App 内消息 + 满足条件时外发飞书。"""
    item, _sent = await notify.send_push(db, user, body.title, body.desc, body.tone, body.icon)
    return {
        "id": item.id,
        "title": item.title,
        "desc": item.desc,
        "tone": item.tone,
        "icon": item.icon,
        "read": item.read,
        "time": item.created_at,
    }


@router.delete("/notifications/by-title")
def remove_by_title(
    title: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """按标题回收消息（「取消推送」用）。"""
    rows = notify.remove_by_title(db, user.id, title)
    return {"ok": True, "removed": rows}


@router.get("/notifications")
def list_notifications(
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """当前用户的消息收件箱（新消息在前）。"""
    rows = (
        db.query(Notification)
        .filter_by(user_id=user.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": n.id,
            "title": n.title,
            "desc": n.desc,
            "tone": n.tone,
            "icon": n.icon,
            "read": n.read,
            "time": n.created_at,
        }
        for n in rows
    ]


@router.patch("/notifications/read-all")
def mark_all_read(
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """把当前用户全部未读消息标记为已读（打开通知中心时调用）。"""
    count = (
        db.query(Notification)
        .filter_by(user_id=user.id, read=False)
        .update({"read": True})
    )
    db.commit()
    return {"ok": True, "marked": count}


@router.patch("/notifications/{notif_id}/read")
def mark_read(
    notif_id: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    n = _owned(db, user, notif_id)
    n.read = True
    db.commit()
    return {"ok": True}


@router.delete("/notifications/{notif_id}")
def delete_notification(
    notif_id: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    n = _owned(db, user, notif_id)
    db.delete(n)
    db.commit()
    return {"ok": True}
