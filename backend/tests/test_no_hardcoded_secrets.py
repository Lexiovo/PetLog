"""
凭据泄漏防护：代码里绝不允许内置真实 API key / 密码。

背景：config.py 曾把 MIMO_API_KEY 的真实值写成默认值（为了「云端零配置」），
结果凭据进了 git 历史，删代码行也清不掉。此后一律走环境变量。
"""
import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND.parent  # 仓库根目录脚本（如 push_watchdog.py）也在扫描范围
# 只扫源码与配置，不扫 .env（.env 本来就是放密钥的地方，且已 gitignore）
SCAN_DIRS = ["app", "scripts", "tests"]
SCAN_EXTS = {".py", ".yml", ".yaml", ".toml", ".cfg", ".ini"}

# 形似密钥的模式：sk-xxx / AKIA / ghp_ / xoxb- / 长 hex 串等
SECRET_PATTERNS = [
    (re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"), "API key (sk-...)"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS access key"),
    (re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"), "GitHub token"),
    (re.compile(r"\bxoxb-[A-Za-z0-9-]{10,}\b"), "Slack token"),
]


def test_no_hardcoded_secrets_in_source():
    """源码里不得出现形似真实凭据的字符串。"""
    offenders = []
    scan_roots = [BACKEND / d for d in SCAN_DIRS] + [REPO_ROOT]
    for root in scan_roots:
        if not root.exists():
            continue
        candidates = root.rglob("*") if root != REPO_ROOT else root.glob("*.py")
        for f in candidates:
            if f.suffix not in SCAN_EXTS or not f.is_file():
                continue
            if "__pycache__" in f.parts:
                continue
            text = f.read_text(encoding="utf-8", errors="ignore")
            for i, line in enumerate(text.splitlines(), 1):
                if "test-mimo-key" in line or "not-real" in line or "example" in line.lower():
                    continue  # 测试/示例里的假值放行
                for pat, label in SECRET_PATTERNS:
                    if pat.search(line):
                        offenders.append(f"{f.relative_to(REPO_ROOT)}:{i}  {label}")
    assert not offenders, (
        "发现硬编码凭据（应改为环境变量）：\n  " + "\n  ".join(offenders)
    )


def test_mimo_key_has_no_builtin_default():
    """MIMO_API_KEY 不得有内置默认值 —— 缺了就该是空串，由路由明确报错。"""
    from app.config import settings

    # 只断言「默认值不含真实 key」：测试环境 conftest 会注入假 key，
    # 所以这里检查的是源码，而不是运行时取值
    src = (BACKEND / "app" / "config.py").read_text(encoding="utf-8")
    line = next((l for l in src.splitlines() if "MIMO_API_KEY" in l and "os.getenv" in l), "")
    assert line, "config.py 应有 MIMO_API_KEY 的 os.getenv 定义"
    # 允许 os.getenv("MIMO_API_KEY", "")，不允许 or "sk-..."
    assert "sk-" not in line, f"MIMO_API_KEY 不得内置真实 key: {line.strip()}"
    assert not re.search(r'or\s+["\']sk-', line), f"MIMO_API_KEY 不得用 or 兜底真实 key: {line.strip()}"
