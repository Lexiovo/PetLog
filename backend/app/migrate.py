"""
轻量 schema 迁移：create_all() 不会给已有表加列，这里补。
- 通用写法（SQLite / MySQL 均支持 ALTER TABLE ADD COLUMN）
- 旧库回填：演示宠物 cola/doudou 归演示账号 usr_demo；
  其他未知宠物不分派（留 NULL，归属校验会拒绝一切访问，待人工核实归属）
- 迁移前请备份数据库（见 docs/deploy.md）
"""
import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

logger = logging.getLogger("petlog")

DEMO_PET_IDS = ("cola", "doudou")
DEMO_OWNER = "usr_demo"


def migrate_schema(engine: Engine) -> None:
    insp = inspect(engine)
    if "pets" not in insp.get_table_names():
        return  # 全新库：create_all 已建新结构，无需迁移
    cols = {c["name"] for c in insp.get_columns("pets")}
    if "user_id" in cols:
        return  # 已迁移过

    logger.info("migrating pets: add user_id column")
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE pets ADD COLUMN user_id VARCHAR(40)"))
        placeholders = ",".join(f"'{p}'" for p in DEMO_PET_IDS)
        conn.execute(
            text(f"UPDATE pets SET user_id = :owner WHERE id IN ({placeholders})"),
            {"owner": DEMO_OWNER},
        )
        try:
            conn.execute(text("CREATE INDEX ix_pets_user_id ON pets (user_id)"))
        except Exception:
            pass  # 索引已存在或引擎命名差异，不致命

    # 迁移后核对：有无未分派宠物（文档要求：不自动分给演示账号，人工核实）
    with engine.connect() as conn:
        orphans = conn.execute(
            text("SELECT id, name FROM pets WHERE user_id IS NULL")
        ).fetchall()
    if orphans:
        logger.warning(
            "未分派归属的宠物 %d 只（请人工核实后 UPDATE pets SET user_id）：%s",
            len(orphans),
            [(r[0], r[1]) for r in orphans],
        )

    # environment 表加 purifier_on 列（空气净化器）
    if "environment" in insp.get_table_names():
        env_cols = {c["name"] for c in insp.get_columns("environment")}
        if "purifier_on" not in env_cols:
            logger.info("migrating environment: add purifier_on column")
            with engine.begin() as conn:
                conn.execute(
                    text("ALTER TABLE environment ADD COLUMN purifier_on BOOLEAN DEFAULT 0")
                )

    # timeline_events 表加 source 列（ai=行为识别自动记录 / manual=手动补记）
    if "timeline_events" in insp.get_table_names():
        tl_cols = {c["name"] for c in insp.get_columns("timeline_events")}
        if "source" not in tl_cols:
            logger.info("migrating timeline_events: add source column")
            with engine.begin() as conn:
                conn.execute(
                    text("ALTER TABLE timeline_events ADD COLUMN source VARCHAR(10) DEFAULT 'ai'")
                )
                # 旧数据一律按自动记录回填（当时只有 AI 识别写入）
                conn.execute(text("UPDATE timeline_events SET source = 'ai' WHERE source IS NULL"))

    # users 表加推送偏好列（总开关 + 免打扰时段 24 小时制 HH:mm）
    if "users" in insp.get_table_names():
        user_cols = {c["name"] for c in insp.get_columns("users")}
        push_cols = {
            "push_enabled": "BOOLEAN DEFAULT 1",
            "dnd_start": "VARCHAR(5) DEFAULT '23:00'",
            "dnd_end": "VARCHAR(5) DEFAULT '07:00'",
        }
        missing = {k: v for k, v in push_cols.items() if k not in user_cols}
        if missing:
            logger.info("migrating users: add push columns %s", list(missing))
            with engine.begin() as conn:
                for col, ddl in missing.items():
                    conn.execute(text(f"ALTER TABLE users ADD COLUMN {col} {ddl}"))
