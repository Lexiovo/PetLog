"""可观测演练脚本：演示 Logs / Metrics / Traces 联动定位故障。

运行：
    cd backend && python scripts/demo_observability.py

产出（stdout 的 JSON 单行日志）：
    - 正常请求的结构化日志（带 trace_id）
    - 故障注入后的错误日志 + 未捕获异常事件（同一 trace_id 可反查链路）
    - 业务 span（上传链路）的结构化日志
"""
import os
import sys
import time

# 必须先设环境变量再 import app（模块 import 时读 env）
os.environ["LOG_FORMAT"] = "json"
os.environ["DEBUG_FAULT"] = "1"

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(_HERE))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app import observability as obs  # noqa: E402

SEP = "=" * 72


def section(title: str) -> None:
    print(f"\n{SEP}\n{title}\n{SEP}")


section("① 正常请求 GET /api/health")
with TestClient(app) as c:
    r = c.get("/api/health")
    print(f"   → HTTP {r.status_code}  body={r.json()}")

    section("② 业务 span：模拟「上传头像」链路")
    with obs.span("avatar.upload", {"user.id": "usr_demo"}):
        with obs.span("avatar.validate", content_type="image/png"):
            time.sleep(0.01)
        with obs.span("storage.put_object", {"storage.system": "vercel-blob", "storage.key": "usr_demo/a.png"}):
            time.sleep(0.02)

    section("③ 故障注入 GET /api/debug/fault")
    try:
        c.get("/api/debug/fault")
    except RuntimeError as exc:
        print(f"   → 未捕获异常被 re-raise（可观测已先于异常记录完毕）: {exc!r}")

section("④ 结束：以上每条 JSON 日志都带 trace_id，可在 Vercel Logs / Tempo 里反查链路")
