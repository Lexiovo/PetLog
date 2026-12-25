"""SQLAlchemy engine / session。SQLite 单文件，MySQL 只换 DATABASE_URL。"""
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings

# SQLite 需要关掉同线程检查（FastAPI 可能跨线程用同一连接）
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}
else:
    # PG/MySQL：连接必须快速失败——serverless 冷启动的初始化超时很紧，
    # 一个卡住的连接会把整个启动拖到超时被杀（Vercel 上实测过 init timeout）
    connect_args = {"connect_timeout": 10}
engine = create_engine(settings.DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()
