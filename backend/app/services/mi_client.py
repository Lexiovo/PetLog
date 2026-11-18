"""
按用户的米家云客户端 + 短信风控（OTP）挑战注册表。

三件事：
1. **每用户独立 ClientSession / MiAccount** —— miservice 的 `_verify_otp` 会把认证
   cookie 写进 session cookie jar（源码「Follow location to set auth cookies in session」），
   共享 session 会让并发登录的 cookie 互相污染，所以必须隔离。
2. **OTP 挑战** —— miservice 的 `otp_callback` 默认是终端 `input()`，服务端抛 EOFError，
   于是小米短信发了却无处可填。这里换成注册一个 Future，等前端提交验证码。
   miservice 在调 callback **之前**已发短信（POST /identity/auth/sendPhoneTicket）。
3. **token 落库** —— 见 `mi_token_store.DbTokenStore`，不存米家密码。

无绑定 → `MiNotBound`；token 失效 → `MiAuthExpired`；调用方转成对应的 403/401 中文文案。
"""
import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from ..db import SessionLocal
from ..models import MiAccountBinding
from .mi_token_store import DbTokenStore

logger = logging.getLogger(__name__)

MI_SID = "xiaomiio"  # miio 服务，设备控制/读取走它
OTP_TTL = 300        # 验证码挑战有效期（秒）
AUTH_WAIT = 4.0      # bind 时等待「直接成功 or 触发风控」的观察窗口（秒）


# ---------------------------------------------------------------- 异常
class MiNotBound(Exception):
    """该用户还没绑定米家账号。"""


class MiAuthExpired(Exception):
    """token 失效，需重新登录（可能再次触发短信风控）。"""


class MiLoginFailed(Exception):
    """登录失败（密码错 / 网络 / 验证码错）。"""


# ---------------------------------------------------------------- OTP 挑战
@dataclass
class OtpChallenge:
    id: str
    user_id: str
    method: str                       # "Phone" | "Email"
    future: asyncio.Future
    created_at: float = field(default_factory=time.time)


_challenges: dict[str, OtpChallenge] = {}
_login_tasks: dict[str, asyncio.Task] = {}      # user_id -> 登录任务
_login_results: dict[str, "BindResult"] = {}    # user_id -> 任务结论
_clients: dict[str, "_Client"] = {}             # user_id -> 客户端缓存


@dataclass
class BindResult:
    """绑定/登录的结论，供路由直接转 JSON。"""

    status: str                     # 'ok' | 'need_otp' | 'failed'
    challenge_id: str | None = None
    method: str | None = None       # Phone | Email
    error: str | None = None
    devices: list[dict] | None = None

    def to_json(self) -> dict:
        return {
            "status": self.status,
            "challengeId": self.challenge_id,
            "method": self.method,
            "error": self.error,
            "devices": self.devices or [],
        }


def find_challenge(user_id: str) -> OtpChallenge | None:
    """取该用户当前待验证的挑战（bind 轮询用）。"""
    for ch in _challenges.values():
        if ch.user_id == user_id:
            return ch
    return None


def clear_user_state(user_id: str) -> None:
    """解绑/重登前清理进程内缓存（挑战、任务、客户端）。"""
    for cid in [c for c, ch in _challenges.items() if ch.user_id == user_id]:
        ch = _challenges.pop(cid)
        if not ch.future.done():
            ch.future.cancel()
    task = _login_tasks.pop(user_id, None)
    if task and not task.done():
        task.cancel()
    _login_results.pop(user_id, None)
    cli = _clients.pop(user_id, None)
    if cli:
        asyncio.ensure_future(cli.aclose())


# ---------------------------------------------------------------- 客户端
@dataclass
class _Client:
    session: object      # aiohttp.ClientSession（每用户独立 cookie jar）
    account: object      # miservice.MiAccount
    service: object      # miservice.MiIOService

    async def aclose(self) -> None:
        try:
            await self.session.close()
        except Exception:  # noqa: BLE001
            pass


async def _build_client(user_id: str, mi_username: str, password: str | None) -> _Client:
    """构造 MiAccount + MiIOService。password=None 表示只用已存 token 续期。"""
    from aiohttp import ClientSession, TCPConnector
    from miservice import MiIOService

    from .mi_account_compat import MiAccountWithCurrentDeviceUA

    from ..config import settings

    # ssl=False：小米云证书链在部分环境校验失败（与原 xiaomi_cloud 保持一致）
    session = ClientSession(connector=TCPConnector(ssl=False))
    account = MiAccountWithCurrentDeviceUA(
        session,
        mi_username,
        password or "",
        token_store=DbTokenStore(SessionLocal, user_id),
        otp_callback=_make_otp_callback(user_id),
    )
    service = MiIOService(account, settings.XIAOMI_SERVER or "cn")
    return _Client(session=session, account=account, service=service)


def _make_otp_callback(user_id: str) -> Callable[[str], Awaitable[str]]:
    """miservice 的 otp_callback：注册挑战 → 等前端提交验证码 → 回填。"""

    async def cb(method: str) -> str:
        loop = asyncio.get_running_loop()
        ch = OtpChallenge(
            id=f"otp_{int(time.time() * 1000)}_{user_id[-6:]}",
            user_id=user_id,
            method=method,
            future=loop.create_future(),
        )
        _challenges[ch.id] = ch
        logger.info("OTP 挑战已注册 user=%s method=%s id=%s", user_id, method, ch.id)
        try:
            return await asyncio.wait_for(ch.future, timeout=OTP_TTL)
        except asyncio.TimeoutError:
            raise MiLoginFailed("验证码已超时，请重新登录") from None
        finally:
            _challenges.pop(ch.id, None)

    return cb


# ---------------------------------------------------------------- 对外：绑定/登录
async def start_bind(user_id: str, mi_username: str, password: str) -> BindResult:
    """开始米家登录。可能立即成功，也可能触发短信风控（返回 need_otp）。

    密码只在本函数内使用，**不落库**。
    """
    clear_user_state(user_id)

    # 落/更绑定行（此时还没有 token，status=pending）
    def _upsert():
        db = SessionLocal()
        try:
            row = db.query(MiAccountBinding).filter_by(user_id=user_id).first()
            if row is None:
                row = MiAccountBinding(
                    user_id=user_id, mi_username=mi_username, status="pending",
                    bound_at=_now_iso(),
                )
                db.add(row)
            else:
                row.mi_username = mi_username
                row.status = "pending"
                row.token_json = None
                row.bound_at = _now_iso()
            db.commit()
            return row.id
        finally:
            db.close()

    await asyncio.to_thread(_upsert)

    client = await _build_client(user_id, mi_username, password)
    _clients[user_id] = client

    task = asyncio.create_task(_run_login(user_id, client))
    _login_tasks[user_id] = task

    # 观察窗口：等「直接成功」或「触发风控」
    deadline = time.time() + AUTH_WAIT
    while time.time() < deadline:
        await asyncio.sleep(0.15)
        if task.done():
            return _login_results.get(user_id) or BindResult(status="failed", error="登录失败，请重试")
        ch = find_challenge(user_id)
        if ch is not None:
            _set_status(user_id, "otp_pending")
            return BindResult(
                status="need_otp", challenge_id=ch.id,
                method="手机短信" if ch.method == "Phone" else "邮箱",
            )
    # 观察窗口结束仍未决：当作仍在处理，让前端继续等 verify 或重试
    return BindResult(status="need_otp", challenge_id=None, method=None,
                      error="登录仍在进行，若已收到验证码请稍后重试")


async def submit_otp(user_id: str, challenge_id: str, code: str) -> BindResult:
    """提交短信验证码，完成登录。"""
    ch = _challenges.get(challenge_id)
    if ch is None:
        return BindResult(status="failed", error="验证码已失效，请重新登录")
    if ch.user_id != user_id:
        return BindResult(status="failed", error="验证码不属于当前账号")
    if ch.future.done():
        return BindResult(status="failed", error="验证码已使用，请重新登录")

    ch.future.set_result(code.strip())
    task = _login_tasks.get(user_id)
    if task is not None:
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=60)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            return BindResult(status="failed", error="登录超时，请重试")
    result = _login_results.get(user_id)
    return result or BindResult(status="failed", error="登录失败，请重试")


async def _run_login(user_id: str, client: _Client) -> None:
    """实际跑 miservice.login()，把结论写进 _login_results。"""
    try:
        ok = await client.account.login(MI_SID)
        if ok:
            devices = await _safe_device_list(client)
            _save_snapshot(user_id, devices)
            _set_status(user_id, "active", last_login=True)
            _login_results[user_id] = BindResult(status="ok", devices=devices)
        else:
            err = getattr(client.account, "_login_error", None) or "登录失败"
            _set_status(user_id, "expired")
            _login_results[user_id] = BindResult(status="failed", error=_humanize_error(str(err)))
    except Exception as e:  # noqa: BLE001
        logger.warning("米家登录失败 user=%s: %s", user_id, e)
        _set_status(user_id, "expired")
        _login_results[user_id] = BindResult(status="failed", error=_humanize_error(str(e)))
    finally:
        _login_tasks.pop(user_id, None)


def _humanize_error(msg: str) -> str:
    low = msg.lower()
    if "otp" in low or "verification" in low or "验证码" in msg:
        return "需要短信验证，请在页面填写验证码"
    if "password" in low or "auth" in low or "密码" in msg:
        return "小米账号或密码错误，请检查后重试"
    if "network" in low or "timeout" in low or "connect" in low:
        return "网络异常，登录小米云失败，请稍后重试"
    return f"登录失败：{msg[:120]}"


# ---------------------------------------------------------------- 对外：客户端/设备
async def get_client(user_id: str) -> _Client:
    """取该用户的米家客户端。token 缺失/失效分别抛 MiNotBound / MiAuthExpired。"""

    def _read():
        db = SessionLocal()
        try:
            row = db.query(MiAccountBinding).filter_by(user_id=user_id).first()
            if row is None:
                return None
            return {"username": row.mi_username, "token": row.token_json, "status": row.status}
        finally:
            db.close()

    info = await asyncio.to_thread(_read)
    if info is None:
        raise MiNotBound("还未绑定米家账号，请到「我的 → 米家账号」登录")
    if not info["token"]:
        raise MiAuthExpired("小米账号登录已过期，请到「我的 → 米家账号」重新登录")

    cli = _clients.get(user_id)
    if cli is None:
        cli = await _build_client(user_id, info["username"], password=None)
        _clients[user_id] = cli
    return cli


async def list_user_devices(user_id: str, live: bool = True) -> list[dict]:
    """该用户米家账号下的设备。live=False 时用上次快照（不打云接口）。"""
    if live:
        try:
            cli = await get_client(user_id)
            devices = await _safe_device_list(cli)
            _save_snapshot(user_id, devices)
            return devices
        except (MiNotBound, MiAuthExpired):
            raise
        except Exception as e:  # noqa: BLE001
            logger.warning("拉取设备失败 user=%s: %s", user_id, e)
            raise MiAuthExpired("拉取米家设备失败，请重新登录小米账号") from e

    def _read():
        db = SessionLocal()
        try:
            row = db.query(MiAccountBinding).filter_by(user_id=user_id).first()
            return json.loads(row.device_json) if row and row.device_json else []
        finally:
            db.close()

    return await asyncio.to_thread(_read)


async def _safe_device_list(client: _Client) -> list[dict]:
    raw = await client.service.device_list("full")
    out = []
    for d in raw or []:
        out.append({
            "did": str(d.get("did", "")),
            "model": str(d.get("model", "")),
            "name": str(d.get("name", "")),
        })
    return out


async def unbind(user_id: str) -> None:
    """解绑：清 token、清缓存。设备解绑由调用方处理（devices 表）。"""

    def _clear():
        db = SessionLocal()
        try:
            db.query(MiAccountBinding).filter_by(user_id=user_id).delete()
            db.commit()
        finally:
            db.close()

    await asyncio.to_thread(_clear)
    clear_user_state(user_id)


# ---------------------------------------------------------------- 内部工具
def _now_iso() -> str:
    from datetime import datetime
    return datetime.now().isoformat()


def _set_status(user_id: str, status: str, last_login: bool = False) -> None:
    def _w():
        db = SessionLocal()
        try:
            row = db.query(MiAccountBinding).filter_by(user_id=user_id).first()
            if row is None:
                return
            row.status = status
            if last_login:
                row.last_login_at = _now_iso()
            db.commit()
        finally:
            db.close()

    try:
        import asyncio as _a
        loop = _a.get_running_loop()
        loop.create_task(_a.to_thread(_w))
    except RuntimeError:
        _w()


def _save_snapshot(user_id: str, devices: list[dict]) -> None:
    payload = json.dumps(devices, ensure_ascii=False)

    def _w():
        db = SessionLocal()
        try:
            row = db.query(MiAccountBinding).filter_by(user_id=user_id).first()
            if row is None:
                return
            row.device_json = payload
            db.commit()
        finally:
            db.close()

    try:
        import asyncio as _a
        loop = _a.get_running_loop()
        loop.create_task(_a.to_thread(_w))
    except RuntimeError:
        _w()
