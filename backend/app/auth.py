"""
邮箱密码登录：PBKDF2 密码哈希 + JWT 会话。

- 哈希用 stdlib hashlib.pbkdf2_hmac（零新增依赖；bcrypt 要原生 wheel，Windows / slim 容器都麻烦）
- JWT 用 PyJWT HS256（无传递依赖；不用 python-jose，它拖一堆 cryptography/ruby 传递依赖）
- 口令只存后端，前端只拿 token
"""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from . import models
from .config import settings
from .db import get_db

PREFIX = "pbkdf2_sha256"


def hash_password(password: str) -> str:
    """存成 `pbkdf2_sha256$<iters>$<salt_hex>$<hash_hex>`，校验时按串里的 iters 走，便于日后调参。"""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), settings.PBKDF2_ITERATIONS
    ).hex()
    return f"{PREFIX}${settings.PBKDF2_ITERATIONS}${salt}${digest}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        prefix, iters_s, salt, digest = encoded.split("$")
        if prefix != PREFIX:
            return False
        candidate = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iters_s)
        ).hex()
        return secrets.compare_digest(candidate, digest)
    except (ValueError, TypeError):
        return False


def create_token(user_id: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=settings.JWT_TTL_SECONDS)).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")


def parse_token(token: str) -> str | None:
    """token → user_id；过期 / 签名不对 / 格式错统一返回 None。"""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    sub = payload.get("sub")
    return sub if isinstance(sub, str) else None


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> models.User:
    """Bearer token → 用户；缺失 / 非法 → 401。

    ⚠️ 当前仅 /api/auth/me 使用。后续给 pets/health/care 加鉴权时，
    在各路由加 Depends(get_current_user) 即可（本期不改那些路由）。
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "请先登录")
    user_id = parse_token(authorization[len("Bearer ") :].strip())
    if not user_id:
        raise HTTPException(401, "请先登录")
    user = db.get(models.User, user_id)
    if user is None:
        raise HTTPException(401, "请先登录")
    return user


def get_optional_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> models.User | None:
    """Bearer token → 用户；缺失 / 非法 → None（不抛错）。

    用于 AI 配额等「登录了按人计费，没登录走匿名桶」的场景。
    """
    if not authorization or not authorization.startswith("Bearer "):
        return None
    user_id = parse_token(authorization[len("Bearer ") :].strip())
    if not user_id:
        return None
    return db.get(models.User, user_id)


def get_current_user_media(
    authorization: str | None = Header(default=None),
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> models.User:
    """媒体取流鉴权：Bearer 头 **或** ?token= 查询串（等效，都是用户 JWT）。

    web 端 <video src> 发不出自定义请求头（expo-video web 只 setAttribute('src')），
    只能把 token 放 URL 查询串；原生端两个通道都走。校验强度与 get_current_user 一致，
    只用于媒体文件端点，其余 API 不接受查询串 token。
    """
    raw = None
    if authorization and authorization.startswith("Bearer "):
        raw = authorization[len("Bearer ") :].strip()
    elif token:
        raw = token.strip()
    if not raw:
        raise HTTPException(401, "请先登录")
    user_id = parse_token(raw)
    if not user_id:
        raise HTTPException(401, "请先登录")
    user = db.get(models.User, user_id)
    if user is None:
        raise HTTPException(401, "请先登录")
    return user
