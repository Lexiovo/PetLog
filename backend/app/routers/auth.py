"""邮箱密码登录 / 注册 / 登出 / 当前用户。错误 detail 是中文 UI 文案，前端原样展示。"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .. import auth, models
from ..config import settings
from ..db import get_db
from ..schemas import AuthSessionOut, LoginIn, RegisterIn, ResetPasswordIn, SendCodeIn, SendCodeOut, UserOut, UserSettings
from ..services import mailer, ratelimit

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


@router.post("/auth/send-code", response_model=SendCodeOut)
def send_code(body: SendCodeIn, db: Session = Depends(get_db)):
    """发送邮箱验证码（注册 / 找回密码）。SMTP 未配置 → 503 提示；发信失败 → 502。"""
    if not mailer.smtp_enabled():
        raise HTTPException(503, "邮箱验证未开启（服务端未配置 SMTP）")
    email = normalize_email(body.email)
    if body.scene == "register" and db.query(models.User).filter(models.User.email == email).first():
        # 与注册同口径：不暴露太多，但阻止给已注册邮箱狂发
        raise HTTPException(409, "该邮箱已注册")
    ratelimit.check_code_send(email)
    try:
        mailer.send_verification_code(email, body.scene)
    except Exception as e:
        raise HTTPException(502, f"邮件发送失败，请稍后重试（{type(e).__name__}）")
    ratelimit.record_code_send(email)
    return SendCodeOut(ok=True, ttlSeconds=settings.CODE_TTL_SECONDS)


@router.post("/auth/register", response_model=AuthSessionOut)
def register(body: RegisterIn, req: Request, db: Session = Depends(get_db)):
    ip = _client_ip(req)
    ratelimit.check_register_attempt(ip)
    email = normalize_email(body.email)
    if db.query(models.User).filter(models.User.email == email).first():
        raise HTTPException(409, "该邮箱已注册")
    # SMTP 开启时强制邮箱验证码；未开启（本地/CI）跳过
    if mailer.smtp_enabled() and not mailer.verify_code(email, body.code or "", "register"):
        raise HTTPException(400, "验证码错误或已过期")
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


@router.post("/auth/reset-password", response_model=AuthSessionOut)
def reset_password(body: ResetPasswordIn, req: Request, db: Session = Depends(get_db)):
    """邮箱验证码重置密码，成功后直接返回新会话（免重新登录）。"""
    if not mailer.smtp_enabled():
        raise HTTPException(503, "邮箱验证未开启（服务端未配置 SMTP）")
    ip = _client_ip(req)
    ratelimit.check_login_attempt(body.email.strip().lower(), ip)  # 防对验证码爆破
    email = normalize_email(body.email)
    u = db.query(models.User).filter(models.User.email == email).first()
    if u is None or not mailer.verify_code(email, body.code, "reset"):
        ratelimit.record_login_failure(email, ip)
        raise HTTPException(400, "验证码错误或已过期")
    u.password_hash = auth.hash_password(body.new_password)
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


@router.get("/auth/me/settings", response_model=UserSettings)
def get_my_settings(user: models.User = Depends(auth.get_current_user)):
    return UserSettings(**(user.settings or {}))


@router.patch("/auth/me/settings", response_model=UserSettings)
def update_my_settings(
    body: UserSettings,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    user.settings = body.model_dump(by_alias=True)
    db.commit()
    return UserSettings(**user.settings)
