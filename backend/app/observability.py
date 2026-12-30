"""
PetLog 可观测性（Observability）：Logs / Metrics / Traces 三大支柱。

设计原则（对应项目文档「应用代码尽可能保持一致，通过环境变量切换数据库、对象存储和监控服务」）：
同一份埋点代码跑在三个云平台，只靠环境变量切换后端，业务代码零改动。

┌────────────┬─────────────────────────────────┬──────────────────────────┐
│ 平台       │ OTEL_EXPORTER_OTLP_ENDPOINT     │ 日志去向                 │
├────────────┼─────────────────────────────────┼──────────────────────────┤
│ Vercel     │ 不设置（留空）                   │ stdout → Vercel Logs     │
│ 阿里云     │ http://grafana:4318 或 APM 端点 │ stdout → Loki / SLS      │
│ 火山引擎   │ http://grafana:4318 或 APM 端点 │ stdout → Loki / TLS      │
└────────────┴─────────────────────────────────┴──────────────────────────┘

三大支柱：
- Logs   : 结构化 JSON 单行输出到 stdout，采集端（Vercel Logs / Loki / SLS）可直接解析
- Metrics: OpenTelemetry Metrics —— 请求量、错误率、延迟直方图、业务指标
- Traces : OpenTelemetry Traces —— FastAPI/SQLAlchemy/httpx/requests 自动埋点 + 业务自定义 span

容错要求：本模块任何一步失败都不得影响业务启动。可观测是「旁路」，不能成为故障点。
"""
from __future__ import annotations

import json
import logging
import os
import sys
import time
from contextlib import contextmanager
from typing import Any, Iterator

# ---------------------------------------------------------------------------
# 环境变量（标准 OTEL_* 命名，便于换平台时直接沿用）
# ---------------------------------------------------------------------------
SERVICE_NAME = os.getenv("OTEL_SERVICE_NAME", "petlog-api")
ENVIRONMENT = os.getenv("OTEL_ENVIRONMENT", os.getenv("VERCEL_ENV", "development"))
# 留空 = 不导出 Trace/Metrics 到远端，只打结构化日志（Vercel 默认就是这个模式）
OTLP_ENDPOINT = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
# json（默认，给采集端）/ text（本地开发看得舒服）
LOG_FORMAT = os.getenv("LOG_FORMAT", "json").strip().lower()
# 调试开关：无 OTLP 端点时把 span/metric 打到 stdout（生产别开，退出时会刷屏）
OTEL_DEBUG = os.getenv("OTEL_DEBUG", "").strip().lower() in ("1", "true", "yes", "on")

logger = logging.getLogger("petlog.observability")

# ---------------------------------------------------------------------------
# 模块级状态：是否真的初始化成功
# ---------------------------------------------------------------------------
_tracing_ready = False
_metrics_ready = False

# Metrics 句柄（初始化后填充）
_request_counter = None
_error_counter = None
_duration_histogram = None
_inflight_counter = None


# ===========================================================================
# Logs：结构化 JSON
# ===========================================================================
class JsonLogFormatter(logging.Formatter):
    """单行 JSON 日志：时间 / 级别 / logger / message / 自定义字段 / trace 关联。

    带上 trace_id 与 span_id 是关键 —— 这样在 Loki / Vercel 里搜一条日志，
    就能反查到 Tempo 里对应的那条完整调用链。
    """

    _STANDARD = set(
        """name msg args levelname levelno pathname filename module exc_info exc_text
        stack_info lineno funcName created msecs relativeCreated thread threadName
        processName process taskName message asctime""".split()
    )

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created))
            + f".{int(record.msecs):03d}Z",
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "service": SERVICE_NAME,
            "env": ENVIRONMENT,
        }

        # logger.info("...", extra={"user_id": 1}) 的额外字段
        for key, value in record.__dict__.items():
            if key not in self._STANDARD and not key.startswith("_"):
                payload[key] = value

        # 把日志和链路追踪串起来（如果当前在某个 span 里）
        try:
            from opentelemetry import trace

            span = trace.get_current_span()
            ctx = span.get_span_context()
            if ctx and ctx.trace_id:
                payload["trace_id"] = format(ctx.trace_id, "032x")
                payload["span_id"] = format(ctx.span_id, "016x")
        except Exception:
            pass

        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)

        return json.dumps(payload, ensure_ascii=False, default=str)


class TextLogFormatter(logging.Formatter):
    """本地开发用：人类可读，但仍带上 trace_id 便于对照。"""

    def format(self, record: logging.LogRecord) -> str:
        base = super().format(record)
        try:
            from opentelemetry import trace

            ctx = trace.get_current_span().get_span_context()
            if ctx and ctx.trace_id:
                base += f" [trace={format(ctx.trace_id, '032x')[:16]}]"
        except Exception:
            pass
        return base


def setup_logging() -> None:
    """把应用日志统一成结构化输出到 stdout（serverless 的 stdout 会被云平台采集）。"""
    handler = logging.StreamHandler(sys.stdout)
    if LOG_FORMAT == "text":
        handler.setFormatter(
            TextLogFormatter("%(asctime)s %(levelname)-7s %(name)s | %(message)s")
        )
    else:
        handler.setFormatter(JsonLogFormatter())

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    # 避免重复挂 handler（serverless 反复 import 时会重复）
    for existing in list(root.handlers):
        if isinstance(existing, logging.StreamHandler) and existing.stream is sys.stdout:
            root.removeHandler(existing)
    root.addHandler(handler)

    # uvicorn 的 access 日志也走同一套格式，否则会混进纯文本行
    for noisy in ("uvicorn.access",):
        logging.getLogger(noisy).handlers = []


# ===========================================================================
# Traces + Metrics：OpenTelemetry
# ===========================================================================
def setup_telemetry() -> bool:
    """初始化 OpenTelemetry。返回是否成功；失败也绝不抛出。"""
    global _tracing_ready, _metrics_ready
    global _request_counter, _error_counter, _duration_histogram, _inflight_counter

    try:
        from opentelemetry import trace
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.metrics.export import (
            ConsoleMetricExporter,
            PeriodicExportingMetricReader,
        )
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import SpanProcessor, TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        resource = Resource.create(
            {
                "service.name": SERVICE_NAME,
                "deployment.environment": ENVIRONMENT,
                "telemetry.sdk.language": "python",
            }
        )

        # ---- Traces ----
        tracer_provider = TracerProvider(resource=resource)
        if OTLP_ENDPOINT:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
                OTLPSpanExporter,
            )

            exporter = OTLPSpanExporter(endpoint=f"{OTLP_ENDPOINT.rstrip('/')}/v1/traces")
            # serverless 进程随时可能被冻结/杀掉，缩短批处理窗口降低丢数据概率
            tracer_provider.add_span_processor(
                BatchSpanProcessor(exporter, schedule_delay_millis=1000, max_queue_size=2048)
            )
            logger.info(f"Trace 导出到 OTLP: {OTLP_ENDPOINT}")
        elif OTEL_DEBUG:
            # 仅调试：把 span 打到 stdout。生产不要开，会在解释器退出时刷屏
            from opentelemetry.sdk.trace.export import (
                ConsoleSpanExporter,
                SimpleSpanProcessor,
            )

            tracer_provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
            logger.info("OTEL_DEBUG=1：Span 打印到 stdout（仅调试）")
        else:
            # 没有后端也不外发，但必须挂一个「只记录不导出」的 processor：
            # 否则 SDK 返回 NonRecordingSpan（trace_id 恒为 0），日志就关联不上链路。
            class _DropSpanProcessor(SpanProcessor):
                def on_start(self, span, parent_context=None):
                    pass

                def on_end(self, span):
                    pass

                def shutdown(self):
                    pass

                def force_flush(self, timeout_millis=30000):
                    return True

            tracer_provider.add_span_processor(_DropSpanProcessor())
            logger.info(
                "未配置 OTEL_EXPORTER_OTLP_ENDPOINT：Trace 仅在本地记录（供日志关联 trace_id），不外发"
            )
        trace.set_tracer_provider(tracer_provider)
        _tracing_ready = True

        # ---- Metrics ----
        readers = []
        if OTLP_ENDPOINT:
            from opentelemetry.exporter.otlp.proto.http.metric_exporter import (
                OTLPMetricExporter,
            )

            readers.append(
                PeriodicExportingMetricReader(
                    OTLPMetricExporter(
                        endpoint=f"{OTLP_ENDPOINT.rstrip('/')}/v1/metrics"
                    ),
                    export_interval_millis=5000,
                )
            )
        # 无后端时不留 reader：不起后台导出线程，也就没有退出时的 I/O 噪音
        if not readers and OTEL_DEBUG:
            readers.append(
                PeriodicExportingMetricReader(ConsoleMetricExporter(), export_interval_millis=60000)
            )

        meter = MeterProvider(resource=resource, metric_readers=readers).get_meter(
            SERVICE_NAME, version="1.0.0"
        )

        # 语义约定指标：http.server.*
        _request_counter = meter.create_counter(
            "http.server.request.count",
            unit="{request}",
            description="HTTP 请求总数（按路由/方法/状态码分维度）",
        )
        _error_counter = meter.create_counter(
            "http.server.error.count",
            unit="{error}",
            description="HTTP 5xx/未捕获异常总数",
        )
        _duration_histogram = meter.create_histogram(
            "http.server.request.duration",
            unit="ms",
            description="HTTP 请求处理耗时（毫秒）",
        )
        _inflight_counter = meter.create_up_down_counter(
            "http.server.active_requests",
            unit="{request}",
            description="当前正在处理的请求数",
        )
        _metrics_ready = True

        logger.info("OpenTelemetry 初始化完成")
        return True

    except Exception as exc:  # 可观测挂了也不能拖垮业务
        logger.warning(f"OpenTelemetry 初始化失败（业务继续运行，仅保留日志）: {exc}")
        return False


def setup_instrumentors(engine: Any = None) -> None:
    """自动埋点：FastAPI / sqlalchemy / httpx / requests。"""
    if not _tracing_ready:
        return
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        _INSTRUMENTORS["fastapi"] = FastAPIInstrumentor
    except Exception as exc:
        logger.warning(f"FastAPI 自动埋点不可用: {exc}")
    try:
        from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

        if engine is not None:
            SQLAlchemyInstrumentor().instrument(engine=engine)
            logger.info("SQLAlchemy 自动埋点已开启")
    except Exception as exc:
        logger.warning(f"SQLAlchemy 自动埋点不可用: {exc}")
    try:
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

        HTTPXClientInstrumentor().instrument()
        logger.info("httpx 自动埋点已开启")
    except Exception as exc:
        logger.warning(f"httpx 自动埋点不可用: {exc}")
    try:
        from opentelemetry.instrumentation.requests import RequestsInstrumentor

        RequestsInstrumentor().instrument()
        logger.info("requests 自动埋点已开启")
    except Exception as exc:
        logger.warning(f"requests 自动埋点不可用: {exc}")


# FastAPIInstrumentor 需要 app 实例，单独保存引用
_INSTRUMENTORS: dict[str, Any] = {}


def instrument_app(app: Any) -> None:
    """对 FastAPI app 挂上请求级自动埋点（生成 server span）。

    必须在模块加载时调用，而不是 lifespan 里：instrument_app 只猴子补丁了
    ``build_middleware_stack``，不会自动重建已固化的 middleware 栈，需要手动触发一次重建，
    OpenTelemetryMiddleware 才会真正进入调用链。
    """
    if not _tracing_ready:
        return
    try:
        FastAPIInstrumentor = _INSTRUMENTORS.get("fastapi")
        if FastAPIInstrumentor is None:
            from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor  # type: ignore
        FastAPIInstrumentor.instrument_app(app)
        # 手动重建 middleware 栈（否则已固化的栈里没有 OTel 中间件，请求不会生成 server span）
        app.middleware_stack = app.build_middleware_stack()
        logger.info("FastAPI 自动埋点已开启")
    except Exception as exc:
        logger.warning(f"FastAPI 自动埋点失败: {exc}")


# ===========================================================================
# 业务埋点辅助：让业务代码只写一行就能出 span / 指标
# ===========================================================================
def get_tracer(name: str = SERVICE_NAME):
    from opentelemetry import trace

    return trace.get_tracer(name)


@contextmanager
def span(
    name: str,
    attributes: dict[str, Any] | None = None,
    **plain: Any,
) -> Iterator[Any]:
    """业务自定义 span。

    属性名含点号（OTel 语义约定，如 ``storage.key``）时必须走 dict 形式，
    因为 ``storage.key=...`` 不是合法的 Python 关键字参数：

        with span("storage.put_object",
                  {"storage.system": "vercel-blob", "storage.key": path}):
            blob.put(...)

        # 纯标识符属性可以走关键字形式
        with span("avatar.validate", content_type="image/png"):
            ...
    """
    tracer = get_tracer()
    with tracer.start_as_current_span(name) as s:
        merged: dict[str, Any] = dict(attributes or {})
        merged.update(plain)
        for key, value in merged.items():
            try:
                s.set_attribute(key, value)
            except Exception:
                pass
        try:
            yield s
        except Exception as exc:
            # span 内部抛异常 → 记到 span 上并标记 ERROR，再向上抛（业务语义不变）
            _mark_error(s, exc)
            raise


def _mark_error(s: Any, exc: Exception) -> None:
    """把异常与 ERROR 状态写到 span 上。"""
    try:
        s.record_exception(exc)
        from opentelemetry.trace import Status, StatusCode

        s.set_status(Status(StatusCode.ERROR))
    except Exception:
        pass


def record_exception(exc: Exception) -> None:
    """把异常记到「当前」span 上（Trace 里能看到 error 事件 + ERROR 状态）。

    用于请求级兜底：某个异常没被业务 span 包住时，也能在链路上留痕。
    """
    try:
        from opentelemetry import trace

        s = trace.get_current_span()
        if s is not None and getattr(s, "is_recording", lambda: False)():
            _mark_error(s, exc)
    except Exception:
        pass

def record_request(
    route: str,
    method: str,
    status: int,
    duration_ms: float,
) -> None:
    """记录一次 HTTP 请求的指标。"""
    attrs = {
        "http.route": route,
        "http.request.method": method,
        "http.response.status_code": status,
        "deployment.environment": ENVIRONMENT,
    }
    if not _metrics_ready:
        return
    try:
        if _request_counter is not None:
            _request_counter.add(1, attrs)
        if _duration_histogram is not None:
            _duration_histogram.record(duration_ms, attrs)
        if status >= 500 and _error_counter is not None:
            _error_counter.add(1, attrs)
    except Exception:
        pass


def record_inflight(delta: int) -> None:
    if _metrics_ready and _inflight_counter is not None:
        try:
            _inflight_counter.add(delta)
        except Exception:
            pass


_business_counter = None


def record_business_event(name: str, **attributes: Any) -> None:
    """业务事件指标 + 结构化日志。

    例：record_business_event("vlog.render", stage="compose", duration_s=12.3)
    会在 Metrics 里产生 counter「petlog.business.event」，并在日志里留一条可检索记录。
    """
    global _business_counter
    attrs = {"event.name": name, "deployment.environment": ENVIRONMENT, **attributes}
    logger.info(f"business.event {name}", extra=attrs)
    if not _metrics_ready:
        return
    try:
        if _business_counter is None:
            meter = _get_meter()
            if meter is None:
                return
            _business_counter = meter.create_counter(
                "petlog.business.event.count",
                unit="{event}",
                description="业务事件计数（按 event.name 分维度）",
            )
        _business_counter.add(1, attrs)
    except Exception:
        pass


def _get_meter():
    """拿一个 Meter；初始化失败时返回 None。"""
    try:
        from opentelemetry.metrics import get_meter_provider

        return get_meter_provider().get_meter(SERVICE_NAME)
    except Exception:
        return None


# ===========================================================================
# 便捷入口：一次调用完成全部初始化
# ===========================================================================
def init(app: Any = None, engine: Any = None) -> None:
    """应用启动时调用一次。失败静默降级，不影响业务。"""
    setup_logging()
    setup_telemetry()
    setup_instrumentors(engine=engine)
    if app is not None:
        instrument_app(app)
    logger.info(
        "可观测已初始化",
        extra={
            "service": SERVICE_NAME,
            "env": ENVIRONMENT,
            "otlp_endpoint": OTLP_ENDPOINT or "(未配置，仅日志模式)",
            "log_format": LOG_FORMAT,
        },
    )


def shutdown() -> None:
    """进程退出前冲刷缓冲区，避免 serverless 丢数据。"""
    try:
        from opentelemetry import trace
        from opentelemetry.sdk.trace import TracerProvider

        provider = trace.get_tracer_provider()
        if isinstance(provider, TracerProvider):
            provider.force_flush(timeout_millis=3000)
            provider.shutdown()
    except Exception:
        pass
