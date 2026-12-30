"""可观测演练：故障注入端点。

只用于「阶段五：模拟故障并排查问题」的验收演示。

设置 DEBUG_FAULT=1 后，访问 /api/debug/fault 会故意抛一个未捕获异常，
用来验证三大支柱能联动定位问题：
- Logs   : 结构化日志带 trace_id（能反查链路）
- Metrics: 错误计数（http.server.error.count）上涨
- Traces : 当前 span 记录 error 事件 + ERROR 状态

生产默认关闭：DEBUG_FAULT 未设置时本路由一律 404，不留下可被利用的后门。
"""
import logging
import os

from fastapi import APIRouter, HTTPException

from .. import observability

logger = logging.getLogger("petlog.debug")

router = APIRouter()

_FAULT_ENABLED = os.getenv("DEBUG_FAULT", "").strip().lower() in ("1", "true", "yes", "on")


@router.get("/debug/fault")
def trigger_fault():
    """故意抛异常，模拟线上故障。"""
    if not _FAULT_ENABLED:
        raise HTTPException(404, "fault injection disabled")
    logger.warning("注入模拟故障：即将抛出未捕获异常", extra={"fault": "simulated"})
    observability.record_business_event("fault.injected", kind="simulated")
    # 故意不捕获：冒泡到全局 handler，走 500 路径，验证错误指标 / 异常 span
    raise RuntimeError("simulated fault for observability drill")
