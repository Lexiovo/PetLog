"""
消息推送服务：App 内消息中心（落库） + 飞书机器人 webhook（外部通知）。

- App 内消息**始终落库**（用户打开通知中心能看到），不受任何开关影响
- 飞书 webhook **按用户配置**（users.feishu_webhook）；未配置则跳过外发
- 外发还受用户偏好约束：push_enabled=False 或免打扰时段内不外发
- webhook 失败只记日志，不阻断主流程（推送是旁路，不能拖垮业务）

飞书自定义机器人只支持文本/富文本/交互卡片，**不支持发视频/文件** —— 所以
Vlog 等内容的推送口径是「卡片 + 打开 App 查看」，不是把视频发进群。
"""
import logging
from datetime import datetime

import httpx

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


def _feishu_payload(title: str, desc: str, icon: str = "bell") -> dict:
    """飞书机器人消息（交互卡片）。

    自定义机器人不支持发视频/文件，所以内容类推送（如 Vlog）统一是
    「卡片 + 打开 App 查看」的口径。
    """
    return {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": f"{title}"},
                "template": "blue",
            },
            "elements": [
                {"tag": "div", "text": {"tag": "lark_md", "content": desc or title}},
                {"tag": "hr"},
                {
                    "tag": "action",
                    "actions": [{
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": "📱 打开 App 查看"},
                        "type": "primary",
                    }],
                },
                {"tag": "note", "elements": [{
                    "tag": "plain_text", "content": "PetLog · 智能宠物看护 · 由 App 消息推送",
                }]},
            ],
        },
    }


async def _send_feishu(webhook_url: str, title: str, desc: str, icon: str = "bell") -> None:
    if not webhook_url:
        return
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.post(webhook_url, json=_feishu_payload(title, desc, icon))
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
) -> tuple[Notification, bool]:
    """写一条 App 内消息，并在满足条件时外发飞书。

    返回 (通知行, 是否真的尝试外发飞书) —— 第二个值供调用方如实回传给前端，
    不要用 user.push_enabled 之类的中间态冒充「已发送」。
    """
    item = _save(db, user, title, desc, tone, icon)
    # 外发三重门禁：配了 webhook + 总开关开 + 不在免打扰
    if not (user.feishu_webhook and user.push_enabled and not _in_dnd(user)):
        return item, False
    await _send_feishu(user.feishu_webhook, title, desc, icon)
    return item, True


def save_only(db, user: User, title: str, desc: str = "", tone: str = "brand", icon: str = "bell") -> Notification:
    """只落库不外发（同步场景 / 取消推送回收用）。"""
    return _save(db, user, title, desc, tone, icon)


def remove_by_title(db, user_id: str, title: str) -> int:
    """按标题回收 App 内消息（用于「取消推送」）。返回删除条数。"""
    rows = db.query(Notification).filter_by(user_id=user_id, title=title).delete()
    db.commit()
    return rows


def send_push_sync(
    db,
    user: User,
    title: str,
    desc: str = "",
    tone: str = "brand",
    icon: str = "bell",
) -> tuple[Notification, bool]:
    """同步版：供 sync 路由/服务用（ffmpeg 等重活不能写成 async）。

    落库在当前线程完成；飞书外发不阻塞调用方。
    返回 (通知行, 是否真的尝试外发飞书)。
    """
    item = _save(db, user, title, desc, tone, icon)
    if not (user.feishu_webhook and user.push_enabled and not _in_dnd(user)):
        return item, False
    _fire_and_forget(_send_feishu(user.feishu_webhook, title, desc, icon))
    return item, True


def _fire_and_forget(coro) -> None:
    """把协程发出去，不阻塞调用方太久。

    优先丢到运行中的事件循环（真正的后台执行）；拿不到运行中循环时
    （如同步线程里、或测试环境）就地跑完 —— 宁可短暂阻塞，也不能静默丢推送。
    """
    import asyncio

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop is not None:
        try:
            asyncio.run_coroutine_threadsafe(coro, loop)
            return
        except Exception as e:  # noqa: BLE001
            logger.warning("飞书外发调度失败，改为同步执行: %s", e)

    # 没有运行中的循环：就地执行（确保推送不丢）
    try:
        asyncio.run(coro)
    except Exception as e:  # noqa: BLE001
        logger.warning("飞书外发失败: %s", e)
