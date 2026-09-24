"""
登录/注册接口防爆破限流（进程内滑动窗口，单实例够用）。
- 按邮箱 + 按来源 IP 双桶：防撞库与防批量注册
- 登录成功清零该邮箱桶
- 多实例部署时换共享存储（DB/Redis）即可，接口不变
"""
import time
from collections import defaultdict, deque
from typing import Deque

from fastapi import HTTPException

# 窗口配置（秒, 次数）
LOGIN_FAIL_WINDOW_S = 15 * 60
LOGIN_FAIL_MAX_PER_EMAIL = 10  # 同一邮箱 15 分钟内最多错 10 次
LOGIN_FAIL_MAX_PER_IP = 30  # 同一 IP 15 分钟内最多错 30 次（所有邮箱合计）
REGISTER_WINDOW_S = 60 * 60
REGISTER_MAX_PER_IP = 10  # 同一 IP 1 小时最多注册 10 个

_email_fails: dict[str, Deque[float]] = defaultdict(deque)
_ip_fails: dict[str, Deque[float]] = defaultdict(deque)
_ip_registers: dict[str, Deque[float]] = defaultdict(deque)
_email_codes: dict[str, Deque[float]] = defaultdict(deque)

CODE_SEND_WINDOW_S = 24 * 60 * 60
CODE_SEND_COOLDOWN_S = 60  # 同一邮箱 60 秒内只能发一封
CODE_SEND_MAX_PER_DAY = 10  # 同一邮箱一天最多收 10 封


def check_code_send(email: str) -> None:
    """验证码发信限频：60s 冷却 + 每日上限。"""
    bucket = _email_codes[email]
    _prune(bucket, CODE_SEND_WINDOW_S)
    now = time.monotonic()
    if bucket and now - bucket[-1] < CODE_SEND_COOLDOWN_S:
        raise HTTPException(429, "发送过于频繁，请 60 秒后再试")
    if len(bucket) >= CODE_SEND_MAX_PER_DAY:
        raise HTTPException(429, "今日该邮箱验证码次数已用完，明天再来~")


def record_code_send(email: str) -> None:
    _email_codes[email].append(time.monotonic())


def _prune(bucket: Deque[float], window: float) -> None:
    cutoff = time.monotonic() - window
    while bucket and bucket[0] < cutoff:
        bucket.popleft()


def check_login_attempt(email: str, ip: str) -> None:
    """超限抛 429（中文文案给前端展示）。"""
    _prune(_email_fails[email], LOGIN_FAIL_WINDOW_S)
    _prune(_ip_fails[ip], LOGIN_FAIL_WINDOW_S)
    if len(_email_fails[email]) >= LOGIN_FAIL_MAX_PER_EMAIL:
        raise HTTPException(429, "该账号尝试过于频繁，请 15 分钟后再试")
    if len(_ip_fails[ip]) >= LOGIN_FAIL_MAX_PER_IP:
        raise HTTPException(429, "尝试过于频繁，请 15 分钟后再试")


def record_login_failure(email: str, ip: str) -> None:
    now = time.monotonic()
    _email_fails[email].append(now)
    _ip_fails[ip].append(now)


def clear_login_failures(email: str) -> None:
    _email_fails.pop(email, None)


def check_register_attempt(ip: str) -> None:
    _prune(_ip_registers[ip], REGISTER_WINDOW_S)
    if len(_ip_registers[ip]) >= REGISTER_MAX_PER_IP:
        raise HTTPException(429, "注册过于频繁，请稍后再试")


def record_register(ip: str) -> None:
    _ip_registers[ip].append(time.monotonic())
