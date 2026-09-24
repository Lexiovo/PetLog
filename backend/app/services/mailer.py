"""
SMTP 发信 + 验证码（QQ/163 等常见邮箱 SMTP_SSL + 授权码）。
- smtp_enabled() 为 False 时注册/重置跳过验证码（本地开发与 CI 不发信）；
  配好 SMTP_USER/SMTP_AUTH_CODE 后自动强制验证
- 验证码存进程内存（TTL 10 分钟、错 5 次作废、一次性使用）；多实例部署换 DB/Redis 即可
"""
import logging
import random
import secrets
import smtplib
import time
from email.header import Header
from email.mime.text import MIMEText

from ..config import settings

logger = logging.getLogger("petlog")

# email -> (code, expire_monotonic, scene)
_codes: dict[str, tuple[str, float, str]] = {}
_attempts: dict[str, int] = {}
MAX_VERIFY_ATTEMPTS = 5


def smtp_enabled() -> bool:
    u = settings.SMTP_USER
    return bool(u and settings.SMTP_AUTH_CODE and "TODO" not in u)


def issue_code(email: str, scene: str) -> str:
    """生成并暂存验证码（覆盖旧码）。scene: 'register' | 'reset'。"""
    code = f"{random.randint(0, 999999):06d}"
    _codes[email] = (code, time.monotonic() + settings.CODE_TTL_SECONDS, scene)
    _attempts[email] = 0
    return code


def verify_code(email: str, code: str, scene: str) -> bool:
    """校验并一次性作废；错 MAX_VERIFY_ATTEMPTS 次作废整个码。"""
    entry = _codes.get(email)
    if entry is None:
        return False
    stored, expire_at, stored_scene = entry
    if stored_scene != scene or time.monotonic() > expire_at:
        _codes.pop(email, None)
        return False
    _attempts[email] = _attempts.get(email, 0) + 1
    if _attempts[email] > MAX_VERIFY_ATTEMPTS:
        _codes.pop(email, None)
        _attempts.pop(email, None)
        return False
    if not secrets.compare_digest(stored, (code or "").strip()):
        return False
    _codes.pop(email, None)
    _attempts.pop(email, None)
    return True


def send_mail(to: str, subject: str, body: str) -> None:
    """SMTP_SSL 发一封纯文本邮件；失败抛错（调用方转 502）。"""
    msg = MIMEText(body, "plain", "utf-8")
    msg["From"] = settings.SMTP_FROM or settings.SMTP_USER
    msg["To"] = to
    msg["Subject"] = Header(subject, "utf-8")
    with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as smtp:
        smtp.login(settings.SMTP_USER, settings.SMTP_AUTH_CODE)
        smtp.sendmail(settings.SMTP_FROM or settings.SMTP_USER, [to], msg.as_string())
    logger.info("mail sent to %s: %s", to, subject)


def send_verification_code(to: str, scene: str) -> str:
    """生成 + 发信（测试可 monkeypatch 本函数免真实发信）。返回验证码。"""
    code = issue_code(to, scene)
    if scene == "reset":
        subject = "PetLog 密码重置验证码"
    else:
        subject = "PetLog 注册验证码"
    body = (
        f"你的验证码是：{code}\n"
        f"{settings.CODE_TTL_SECONDS // 10} 分钟内有效，一次性使用。\n"
        "若非本人操作，请忽略本邮件。"
    )
    send_mail(to, subject, body)
    return code
