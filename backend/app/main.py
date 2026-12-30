"""PetLog 后端入口：FastAPI + 可观测 + CORS + 路由 + 种子。"""
import logging
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from . import observability
from .config import settings
from .db import Base, SessionLocal, engine
from .migrate import migrate_schema
from .routers import ai_tools, auth, care, debug, devices, files, health, live, mi, notifications, pets, vlog
from .seed import ensure_demo_vlog_history, seed_if_empty

logger = logging.getLogger("petlog")


def _seed_vlog_history_background() -> None:
    """往期回放种子（10月9日 test2 集锦）——后台线程补，不阻塞启动/健康检查。

    幂等：记录已存在即跳过；视频落 <VLOG_OUTPUT_DIR>/<user_id>/（数据盘持久化）。
    """
    db = SessionLocal()
    try:
        msg = ensure_demo_vlog_history(db)
        logger.info(f"往期回放种子: {msg}")
    except Exception as e:  # 种子失败不拖垮启动
        logger.warning(f"往期回放种子失败（可忽略，或手动跑 scripts/seed_vlog_history）: {e}")
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        Base.metadata.create_all(bind=engine)
        migrate_schema(engine)  # 旧库补列/回填归属（create_all 不给已有表加列）
        db = SessionLocal()
        try:
            seed_if_empty(db)
        finally:
            db.close()
        logger.info("数据库初始化完成")
    except Exception as e:
        # 建表失败不拖死整个启动：健康检查照常响应，数据接口会报错并留日志
        #（serverless 冷启动有硬超时，DB 卡住 = 整个函数被杀）
        logger.error(f"数据库初始化失败（服务继续运行，数据接口暂不可用）: {e}")
    if settings.DEMO_VLOG_HISTORY_SEED != "0":
        threading.Thread(target=_seed_vlog_history_background, daemon=True).start()
    yield
    # serverless 进程可能随时被回收，退出前冲刷 trace/metric 缓冲
    observability.shutdown()


app = FastAPI(title="PetLog API", version="0.1.0", lifespan=lifespan)

# CORS：开发默认 *（Expo web dev server / 手机 Expo Go）；生产用 CORS_ALLOW_ORIGINS 白名单收紧
_cors_origins = [o.strip() for o in settings.CORS_ALLOW_ORIGINS.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    # Bearer token 不依赖 cookie；仅白名单模式开启 credentials（通配 + credentials 是非法组合）
    allow_credentials="*" not in _cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def observe_request(request: Request, call_next):
    """请求级指标：请求量 / 错误率 / 延迟直方图 / 并发数。

    只做旁路记录，任何异常都不改变业务响应。
    """
    observability.record_inflight(+1)
    started = time.perf_counter()
    status = 500
    try:
        response: Response = await call_next(request)
        status = response.status_code
        return response
    except Exception as exc:
        observability.record_business_event(
            "http.unhandled_exception",
            method=request.method,
            path=request.url.path,
        )
        observability.record_exception(exc)
        raise
    finally:
        duration_ms = (time.perf_counter() - started) * 1000
        observability.record_request(
            route=request.url.path,
            method=request.method,
            status=status,
            duration_ms=duration_ms,
        )
        observability.record_inflight(-1)

app.include_router(auth.router, prefix="/api", tags=["auth"])
app.include_router(pets.router, prefix="/api", tags=["pets"])
app.include_router(files.router, prefix="/api", tags=["files"])
app.include_router(health.router, prefix="/api", tags=["health"])
app.include_router(care.router, prefix="/api", tags=["care"])
app.include_router(devices.router, prefix="/api", tags=["devices"])
app.include_router(ai_tools.router, prefix="/api", tags=["ai-tools"])
app.include_router(vlog.router, prefix="/api", tags=["vlog"])
app.include_router(notifications.router, prefix="/api", tags=["notifications"])
app.include_router(live.router, tags=["live"])
app.include_router(mi.router, prefix="/api", tags=["mi-account"])
app.include_router(debug.router, prefix="/api", tags=["debug"])


@app.get("/api/health")
def health_check():
    """部署健康检查（docs/deploy.md 的 checklist 用）。"""
    return {"ok": True, "service": "petlog-api"}


# 可观测：必须在模块加载时完成 instrument（不能放 lifespan——那时 middleware 栈已固化，
# FastAPIInstrumentor 只补丁 build_middleware_stack，不会自动重建）。
# 放在文件末尾，确保所有 router / middleware 都注册完再埋点。
observability.init(app, engine=engine)
