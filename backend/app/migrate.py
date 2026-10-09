"""
轻量 schema 迁移：create_all() 不会给已有表加列，这里补。
- **通用列补齐**：对照 models.py 声明，对已有表自动 ALTER TABLE ADD COLUMN
  （SQLite / MySQL 通用 DDL），以后任何模型加列都不需要手写迁移
- 语义迁移：pets.user_id 回填演示宠物（cola/doudou → usr_demo），
  其他未知宠物不分派（留 NULL，归属校验拒绝访问，待人工核实）
- 迁移前请备份数据库（见 docs/deploy.md）
"""
import logging
from datetime import date

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from .db import Base

logger = logging.getLogger("petlog")

DEMO_PET_IDS = ("cola", "doudou")
DEMO_OWNER = "usr_demo"


def _sql_literal(value) -> str:
    """Python 默认值 → SQL 字面量（SQLite/MySQL 兼容）。"""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def _add_column_ddl(dialect, table_name: str, col) -> str:
    """生成 ADD COLUMN 语句：类型 + 可空 + 默认值（旧行回填）。"""
    type_sql = col.type.compile(dialect)
    default = None
    if col.default is not None and not callable(getattr(col.default, "arg", None)):
        default = col.default.arg
    if default is None:
        if col.nullable:
            return f"ALTER TABLE {table_name} ADD COLUMN {col.name} {type_sql} NULL"
        # NOT NULL 且无默认：给类型零值，保证旧行可写
        default = "" if any(k in type_sql.upper() for k in ("CHAR", "TEXT", "VARCHAR")) else 0
    null_sql = "" if col.nullable else " NOT NULL"
    return (
        f"ALTER TABLE {table_name} ADD COLUMN {col.name} {type_sql}{null_sql} "
        f"DEFAULT {_sql_literal(default)}"
    )


def _ensure_columns(engine: Engine) -> None:
    """通用列补齐：models 声明了但库里缺的列，逐列 ALTER 补上。

    覆盖本次合并进来的 `timeline_events.source` 与 `users.push_enabled` / `dnd_start` /
    `dnd_end` —— 不需要手写 ALTER，models.py 声明了就会补。
    """
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    dialect = engine.dialect
    for table in Base.metadata.sorted_tables:
        if table.name not in tables:
            continue  # 新表由 create_all 创建，无需迁移
        existing = {c["name"] for c in insp.get_columns(table.name)}
        for col in table.columns:
            if col.name in existing:
                continue
            ddl = _add_column_ddl(dialect, table.name, col)
            logger.info("migrating: %s", ddl)
            with engine.begin() as conn:
                conn.execute(text(ddl))


def _backfill_pet_owner(engine: Engine) -> None:
    """语义迁移：演示宠物回填归属（幂等）。"""
    insp = inspect(engine)
    cols = {c["name"] for c in insp.get_columns("pets")}
    if "user_id" not in cols:
        return
    with engine.connect() as conn:
        placeholders = ",".join(f"'{p}'" for p in DEMO_PET_IDS)
        conn.execute(
            text(
                f"UPDATE pets SET user_id = :owner WHERE id IN ({placeholders}) AND user_id IS NULL"
            ),
            {"owner": DEMO_OWNER},
        )
        conn.commit()
        orphans = conn.execute(
            text("SELECT id, name FROM pets WHERE user_id IS NULL")
        ).fetchall()
    if orphans:
        logger.warning(
            "未分派归属的宠物 %d 只（请人工核实后 UPDATE pets SET user_id）：%s",
            len(orphans),
            [(r[0], r[1]) for r in orphans],
        )


def _backfill_timeline_source(engine: Engine) -> None:
    """语义迁移：timeline_events.source 旧数据回填 'ai'（幂等）。

    旧版只有 AI 识别会写时间线，所以历史行一律按自动记录归类。
    `_ensure_columns` 加列时已给 DEFAULT 'ai'，这里兜住「列早就在但值为 NULL」的情况。
    """
    insp = inspect(engine)
    if "timeline_events" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("timeline_events")}
    if "source" not in cols:
        return
    with engine.begin() as conn:
        conn.execute(text("UPDATE timeline_events SET source = 'ai' WHERE source IS NULL"))


def _backfill_analysis_dates(engine: Engine) -> None:
    """语义迁移：timeline_events.date / alerts.date 旧数据回填今天（幂等）。

    `_add_column_ddl` 对无静态默认值的列回填空串（可调用默认值被当「无默认」），
    旧行 date='' 时按「今天」归档——种子与旧数据都是演示当日语义。
    """
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    today = date.today().isoformat()
    with engine.begin() as conn:
        for table in ("timeline_events", "alerts"):
            if table not in tables:
                continue
            cols = {c["name"] for c in insp.get_columns(table)}
            if "date" not in cols:
                continue
            conn.execute(
                text(f"UPDATE {table} SET date = :today WHERE date IS NULL OR date = ''"),
                {"today": today},
            )


def migrate_schema(engine: Engine) -> None:
    insp = inspect(engine)
    if "pets" not in insp.get_table_names():
        return  # 全新库：create_all 已建新结构，无需迁移
    _ensure_columns(engine)  # 通用列补齐（pets.user_id、users.push_*、timeline_events.source 等一切缺列）
    _backfill_pet_owner(engine)  # 语义回填
    _backfill_timeline_source(engine)  # 语义回填
    _backfill_analysis_dates(engine)  # 语义回填（date 空串 → 今天）
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_pets_user_id ON pets (user_id)"))
    except Exception:
        pass  # 索引已存在或引擎命名差异，不致命
