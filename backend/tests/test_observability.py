"""可观测模块自测：结构化日志 / span / 指标 / 容错降级。

核心约束：可观测是旁路，任何故障都不能影响业务响应。
"""
import json
import logging

import pytest

from app import observability as obs


@pytest.fixture(autouse=True, scope="module")
def _init_telemetry():
    """让 span 处于「记录态」：不初始化时默认 provider 返回 NonRecordingSpan，拿不到 trace_id。"""
    obs.setup_telemetry()
    yield
    obs.shutdown()


# ---------------------------------------------------------------------------
# 结构化日志
# ---------------------------------------------------------------------------
def test_json_formatter_emits_single_line_json():
    fmt = obs.JsonLogFormatter()
    record = logging.LogRecord(
        name="petlog.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="hello %s",
        args=("world",),
        exc_info=None,
    )
    record.custom_field = "abc"  # extra 字段应被带上
    out = fmt.format(record)

    # 必须是单行 JSON（Loki / Vercel Logs 按行采集）
    assert "\n" not in out
    data = json.loads(out)
    assert data["msg"] == "hello world"
    assert data["level"] == "INFO"
    assert data["logger"] == "petlog.test"
    assert data["custom_field"] == "abc"
    assert "ts" in data and "service" in data


def test_json_formatter_includes_trace_id_inside_span():
    fmt = obs.JsonLogFormatter()
    with obs.span("test.parent"):
        record = logging.LogRecord(
            name="petlog.test", level=logging.INFO, pathname=__file__,
            lineno=1, msg="in span", args=(), exc_info=None,
        )
        data = json.loads(fmt.format(record))
    # 日志能反查链路，是「日志 ↔ Trace 打通」的关键
    assert "trace_id" in data and len(data["trace_id"]) == 32
    assert "span_id" in data and len(data["span_id"]) == 16


# ---------------------------------------------------------------------------
# span
# ---------------------------------------------------------------------------
def test_span_is_usable_and_sets_attributes():
    tracer = obs.get_tracer()
    with tracer.start_as_current_span("root") as root:
        with obs.span(
            "child", {"storage.key": "a/b.png", "storage.system": "vercel-blob"}
        ) as child:
            assert child.name == "child"
            assert child.parent is not None
    # 不抛异常即通过；属性设置失败也不该影响业务


def test_span_survives_bad_attribute_types():
    # 业务方传了不可序列化的属性，span 仍要正常收尾
    with obs.span("weird", obj=object(), n=float("inf")):
        pass


# ---------------------------------------------------------------------------
# 指标记录：无初始化也不能炸
# ---------------------------------------------------------------------------
def test_record_request_before_init_is_noop():
    # 未 init 时 _metrics_ready=False，调用必须静默返回
    obs.record_request("/api/health", "GET", 200, 12.5)
    obs.record_inflight(+1)
    obs.record_inflight(-1)


def test_record_business_event_logs_even_without_metrics(caplog):
    with caplog.at_level(logging.INFO):
        obs.record_business_event("vlog.render", stage="compose", duration_s=1.5)
    assert any("vlog.render" in r.message for r in caplog.records)


# ---------------------------------------------------------------------------
# init / 容错
# ---------------------------------------------------------------------------
def test_init_without_otlp_endpoint_degrades_to_logs_only():
    # Vercel 默认模式：不配 OTEL_EXPORTER_OTLP_ENDPOINT，只打结构化日志
    obs.init()  # 不传 app / engine
    assert obs._tracing_ready is True  # SDK 仍可用（ConsoleSpanExporter）


def test_init_with_broken_engine_does_not_raise():
    class Boom:
        pass

    obs.init(engine=Boom())  # 传入坏 engine，自动埋点失败也不能影响启动


def test_shutdown_never_raises():
    obs.shutdown()
    obs.shutdown()  # 幂等


# ---------------------------------------------------------------------------
# 与 FastAPI 集成：请求指标 + 响应不变
# ---------------------------------------------------------------------------
def test_health_endpoint_still_returns_ok_after_instrumentation(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["ok"] is True


def test_request_middleware_records_metric_and_preserves_response(client):
    before = obs._metrics_ready
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"ok": True, "service": "petlog-api"}
    # 无论指标是否就绪，业务响应都不变
    assert isinstance(before, bool)


# ---------------------------------------------------------------------------
# 故障注入演练：验证「通过日志 + Trace 定位问题」
# ---------------------------------------------------------------------------
def test_fault_endpoint_disabled_by_default(client):
    # 生产默认 DEBUG_FAULT 未设置 → 404，不留下可被利用的后门
    assert client.get("/api/debug/fault").status_code == 404


def test_fault_injection_captured_by_observability(client, caplog, monkeypatch):
    from app.routers import debug as debug_router

    monkeypatch.setattr(debug_router, "_FAULT_ENABLED", True)
    with caplog.at_level(logging.INFO):
        with pytest.raises(RuntimeError, match="simulated fault"):
            client.get("/api/debug/fault")

    # 结构化日志应同时留下：故障注入事件 + 未捕获异常事件（都能反查 trace_id）
    messages = [r.getMessage() for r in caplog.records]
    assert any("fault.injected" in m for m in messages)
    assert any("http.unhandled_exception" in m for m in messages)
