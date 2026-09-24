"""邮箱密码登录 / 注册 / 登出 / 当前用户。错误 detail 是中文 UI 文案，前端原样展示。"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .. import auth, models
from ..db import get_db
from ..schemas import AuthSessionOut, LoginIn, RegisterIn, UserOut
from ..services import ratelimit

router = APIRouter()


def _client_ip(req: Request) -> str:
    # 未过网关时用直连 IP；过了网关可按需取 X-Forwarded-For 第一段
    forwarded = req.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return req.client.host if req.client else "unknown"


def user_out(u: models.User) -> UserOut:
    return UserOut(id=u.id, email=u.email, name=u.name, avatar=u.avatar)


def normalize_email(raw: str) -> str:
    """注册用：归一化后做轻量格式校验（登录不校验格式，避免变成「邮箱是否存在」的探测口）。"""
    email = raw.strip().lower()
    if email.count("@") != 1 or email.startswith("@") or email.endswith("@"):
        raise HTTPException(400, "邮箱格式不正确")
    local, domain = email.split("@")
    if not local or not domain or "." not in domain:
        raise HTTPException(400, "邮箱格式不正确")
    return email


@router.post("/auth/register", response_model=AuthSessionOut)
def register(body: RegisterIn, req: Request, db: Session = Depends(get_db)):
    ip = _client_ip(req)
    ratelimit.check_register_attempt(ip)
    email = normalize_email(body.email)
    if db.query(models.User).filter(models.User.email == email).first():
        raise HTTPException(409, "该邮箱已注册")
    name = (body.name or "").strip() or email.split("@")[0]
    u = models.User(
        email=email,
        password_hash=auth.hash_password(body.password),
        name=name,
        avatar="🐾",
        created_at=datetime.now().isoformat(),
    )
    ratelimit.record_register(ip)
    db.add(u)
    db.commit()
    return AuthSessionOut(token=auth.create_token(u.id), user=user_out(u))


@router.post("/auth/login", response_model=AuthSessionOut)
def login(body: LoginIn, req: Request, db: Session = Depends(get_db)):
    ip = _client_ip(req)
    email = body.email.strip().lower()
    ratelimit.check_login_attempt(email, ip)
    u = db.query(models.User).filter(models.User.email == email).first()
    # 账号不存在与密码错误统一文案，不泄露是哪一个
    if u is None or not auth.verify_password(body.password, u.password_hash):
        ratelimit.record_login_failure(email, ip)
        raise HTTPException(401, "邮箱或密码错误")
    ratelimit.clear_login_failures(email)
    return AuthSessionOut(token=auth.create_token(u.id), user=user_out(u))


@router.post("/auth/logout")
def logout():
    """JWT 无状态，登出本质是客户端丢 token；保留此路由只为与 mock 模式契约对称。"""
    return {"ok": True}


@router.get("/auth/me", response_model=UserOut)
def me(user: models.User = Depends(auth.get_current_user)):
    return user_out(user)
