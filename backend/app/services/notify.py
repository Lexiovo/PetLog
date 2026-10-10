"""
消息推送服务：App 内消息中心（落库） + 飞书机器人 webhook（外部通知）。
- App 内消息始终落库（用户打开通知中心能看到）
- 飞书 webhook 受用户推送偏好约束：push_enabled=False 或免打扰时段内不外发
- webhook 失败只记日志，不阻断主流程（推送是旁路，不能拖垮业务）
"""
import logging
from datetime import datetime

import httpx

from ..config import settings
from ..models import Notification, User

logger = logging.getLogger(__name__)


def _in_dnd(user: User, now: datetime | None = None) -> bool:
    """当前是否处于免打扰时段（HH:mm，允许跨零点，如 23:00–07:00）。"""
    now = now or datetime.now()
    cur = now.hour * 60 + now.minute
    try:
        sh, sm = map(int, user.dnd_start.split(":"))
        eh, em = map(int, user.dnd_end.split(":"))
    except (ValueError, AttributeError):
        return False
    start, end = sh * 60 + sm, eh * 60 + em
    if start == end:
        return False
    if start < end:
        return start <= cur < end
    return cur >= start or cur < end  # 跨零点


def _feishu_payload(title: str, desc: str) -> dict:
    """飞书机器人消息（交互卡片）。"""
    return {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": f"🐾 {title}"},
                "template": "blue",
            },
            "elements": [
                {"tag": "div", "text": {"tag": "lark_md", "content": desc or title}},
                {"tag": "note", "elements": [{"tag": "plain_text", "content": "PetLog · 智能宠物看护"}]},
            ],
        },
    }


async def _send_feishu(title: str, desc: str) -> None:
    url = settings.FEISHU_WEBHOOK_URL
    if not url:
        return
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.post(url, json=_feishu_payload(title, desc))
            resp.raise_for_status()
    except Exception as e:  # noqa: BLE001 — 推送失败不影响业务
        logger.warning("飞书 webhook 推送失败: %s", e)


def _save(db, user: User, title: str, desc: str, tone: str, icon: str) -> Notification:
    item = Notification(
        user_id=user.id,
        title=title,
        desc=desc,
        tone=tone,
        icon=icon,
        created_at=datetime.now().isoformat(),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


async def send_push(
    db,
    user: User,
    title: str,
    desc: str = "",
    tone: str = "brand",
    icon: str = "bell",
) -> Notification:
    """写一条 App 内消息，并在满足条件时外发飞书。"""
    item = _save(db, user, title, desc, tone, icon)
    if user.push_enabled and not _in_dnd(user):
        await _send_feishu(title, desc)
    return item


def save_only(db, user: User, title: str, desc: str = "", tone: str = "brand", icon: str = "bell") -> Notification:
    """只落库不外发（同步场景 / 取消推送回收用）。"""
    return _save(db, user, title, desc, tone, icon)


def remove_by_title(db, user_id: str, title: str) -> int:
    """按标题回收 App 内消息（用于「取消推送」）。返回删除条数。"""
    rows = db.query(Notification).filter_by(user_id=user_id, title=title).delete()
    db.commit()
    return rows
