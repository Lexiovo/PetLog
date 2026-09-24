"""PetLog 后端入口：FastAPI + CORS + 路由 + 种子。"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .db import Base, SessionLocal, engine
from .routers import auth, care, health, pets
from .seed import seed_if_empty


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_if_empty(db)
    finally:
        db.close()
    yield


app = FastAPI(title="PetLog API", version="0.1.0", lifespan=lifespan)

# 开发期放开 CORS（Expo web dev server / 手机 Expo Go 都要能访问）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api", tags=["auth"])
app.include_router(pets.router, prefix="/api", tags=["pets"])
app.include_router(health.router, prefix="/api", tags=["health"])
app.include_router(care.router, prefix="/api", tags=["care"])


@app.get("/api/health")
def health_check():
    """部署健康检查（docs/deploy.md 的 checklist 用）。"""
    return {"ok": True, "service": "petlog-api"}
