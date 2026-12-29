"""邮箱密码登录 / 注册 / 登出 / 当前用户。错误 detail 是中文 UI 文案，前端原样展示。"""
import re
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .. import auth, models
from ..config import settings
from ..db import get_db
from ..schemas import (
    ChangePasswordIn,
    FeedbackIn,
    FeedbackOut,
    AuthSessionOut,
    LoginIn,
    PushSettingsIn,
    PushSettingsOut,
    RegisterIn,
    ResetPasswordIn,
    SendCodeIn,
    SendCodeOut,
    UserOut,
    UserUpdateIn,
)
from ..services import mailer, ratelimit
from ..services.blob import avatar_out, pathname_from_avatar_url

router = APIRouter()


def _client_ip(req: Request) -> str:
    # 未过网关时用直连 IP；过了网关可按需取 X-Forwarded-For 第一段
    forwarded = req.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return req.client.host if req.client else "unknown"


def user_out(u: models.User) -> UserOut:
    return UserOut(id=u.id, email=u.email, name=u.name, avatar=avatar_out(u.avatar))


_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def push_out(u: models.User) -> PushSettingsOut:
    return PushSettingsOut(
        enabled=u.push_enabled, dndStart=u.dnd_start, dndEnd=u.dnd_end,
        feishuWebhook=u.feishu_webhook,
    )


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


@router.patch("/auth/me", response_model=UserOut)
def update_me(
    body: UserUpdateIn,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """更新当前账号资料（头像 / 昵称）。头像可为图片 URI（含 data URI）或图标名。"""
    if body.name is not None:
        name = body.name.strip()
        if not name:
            raise HTTPException(400, "昵称不能为空")
        if len(name) > 80:
            raise HTTPException(400, "昵称过长")
        user.name = name
    if body.avatar is not None:
        if len(body.avatar) > 200_000:
            raise HTTPException(400, "头像图片过大")
        user.avatar = pathname_from_avatar_url(body.avatar)
    db.commit()
    return user_out(user)


@router.get("/settings/push", response_model=PushSettingsOut)
def get_push(user: models.User = Depends(auth.get_current_user)):
    return push_out(user)


@router.patch("/settings/push", response_model=PushSettingsOut)
def update_push(
    body: PushSettingsIn,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """更新 App 消息推送偏好。免打扰时段为 24 小时制 HH:mm，允许跨零点。

    字段级 PATCH：只改传了的字段，不整体替换（避免只发 {enabled} 把时段重置）。
    """
    if body.enabled is not None:
        user.push_enabled = body.enabled
    for field, value in (("dnd_start", body.dnd_start), ("dnd_end", body.dnd_end)):
        if value is None:
            continue
        v = value.strip()
        if not _HHMM.match(v):
            raise HTTPException(400, "时段格式应为 24 小时制 HH:mm，如 23:00")
        setattr(user, field, v)
    if body.feishu_webhook is not None:
        v = body.feishu_webhook.strip()
        if v and not v.startswith("https://open.feishu.cn/open-apis/bot/"):
            raise HTTPException(422, "飞书 Webhook 地址格式不正确（应以 https://open.feishu.cn/open-apis/bot/ 开头）")
        user.feishu_webhook = v
    db.commit()
    return push_out(user)


@router.post("/auth/change-password")
def change_password(
    body: ChangePasswordIn,
    req: Request,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """登录后修改密码（校验旧密码）；成功后建议客户端重新登录。"""
    ratelimit.check_login_attempt(user.email, _client_ip(req))
    if not auth.verify_password(body.old_password, user.password_hash):
        ratelimit.record_login_failure(user.email, _client_ip(req))
        raise HTTPException(400, "旧密码不正确")
    user.password_hash = auth.hash_password(body.new_password)
    db.commit()
    return {"ok": True}


@router.delete("/auth/me")
def delete_me(
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """注销账号：删除用户及其全部关联数据（宠物/档案/记录/设备/反馈/用量/分析历史）。"""
    from ..models import (
        AiHistoryItem, AiUsage, Alert, CareStatus, Device, Feedback,
        HealthModule, HealthProfile, HealthRecord, Pet, PetDeviceBinding,
        TimelineEvent, WeightEntry,
    )
    pet_ids = [p.id for p in db.query(Pet).filter_by(user_id=user.id).all()]
    for pid in pet_ids:
        for model in (HealthRecord, WeightEntry, HealthModule, HealthProfile,
                      AiHistoryItem, Alert, TimelineEvent, CareStatus):
            db.query(model).filter_by(pet_id=pid).delete()
        db.query(PetDeviceBinding).filter_by(pet_id=pid).delete()
        db.query(Pet).filter_by(id=pid).delete()
    db.query(Device).filter_by(owner_user_id=user.id).delete()
    db.query(Feedback).filter_by(user_id=user.id).delete()
    db.query(AiUsage).filter_by(user_key=user.id).delete()
    db.delete(user)
    db.commit()
    return {"ok": True}


@router.post("/feedback", response_model=FeedbackOut)
def submit_feedback(
    body: FeedbackIn,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """帮助与反馈：提交反馈内容落库。"""
    fb = models.Feedback(
        user_id=user.id,
        content=body.content.strip(),
        created_at=datetime.now().isoformat(),
    )
    db.add(fb)
    db.commit()
    return FeedbackOut(ok=True, id=fb.id)
