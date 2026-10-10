"""
miservice 的 token_store DB 实现：按用户隔离，替代 MiAccount 默认的文件存储。

miservice 只要求两个异步方法：
- ``load_token() -> dict | None``
- ``save_token(token: dict | None) -> None``（token=None 表示清除，登录失败/401 时调用）

token dict 形如 ``{deviceId, userId, passToken, "<sid>": (ssecurity, serviceToken)}``，
其中 tuple 需序列化成 list 再落库。**不含米家密码** —— 只靠 passToken/serviceToken 续期，
过期后由前端重新走登录流程（见 routers/mi.py）。
"""
import asyncio
import json
import logging

logger = logging.getLogger(__name__)


def _normalize(token: dict | None) -> dict | None:
    """miservice 的 sid 值是 tuple，json 不支持 → 转 list；读回时再转 tuple。"""
    if token is None:
        return None
    out: dict = {}
    for k, v in token.items():
        if isinstance(v, tuple):
            out[k] = list(v)
        else:
            out[k] = v
    return out


def _denormalize(token: dict | None) -> dict | None:
    if token is None:
        return None
    out: dict = {}
    for k, v in token.items():
        if isinstance(v, list):
            out[k] = tuple(v)
        else:
            out[k] = v
    return out


class DbTokenStore:
    """把 miservice token 存到 mi_account_bindings.token_json（按 user_id 定位行）。"""

    def __init__(self, session_factory, user_id: str):
        self._session_factory = session_factory
        self.user_id = user_id

    def _row(self, db):
        from ..models import MiAccountBinding

        return db.query(MiAccountBinding).filter_by(user_id=self.user_id).first()

    async def load_token(self) -> dict | None:
        def _read():
            db = self._session_factory()
            try:
                row = self._row(db)
                if row is None or not row.token_json:
                    return None
                return json.loads(row.token_json)
            finally:
                db.close()

        try:
            raw = await asyncio.to_thread(_read)
            return _denormalize(raw)
        except Exception as e:  # noqa: BLE001 — token 损坏不应阻断，走重新登录
            logger.warning("load_token 失败 user=%s: %s", self.user_id, e)
            return None

    async def save_token(self, token: dict | None = None) -> None:
        """token=None 是 miservice 的清除语义（登录失败/401），同步把状态置 expired。"""
        payload = json.dumps(_normalize(token)) if token is not None else None

        def _write():
            db = self._session_factory()
            try:
                row = self._row(db)
                if row is None:
                    return
                row.token_json = payload
                if token is None:
                    row.status = "expired"
                else:
                    row.status = "active"
                db.commit()
            finally:
                db.close()

        try:
            await asyncio.to_thread(_write)
        except Exception as e:  # noqa: BLE001
            logger.warning("save_token 失败 user=%s: %s", self.user_id, e)
