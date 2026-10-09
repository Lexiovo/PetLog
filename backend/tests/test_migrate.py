"""schema 迁移测试：复现 staging 旧库缺列场景（通用列补齐 + 幂等）。"""
import os
import tempfile

from sqlalchemy import create_engine, inspect, text

from app.db import Base
from app.migrate import migrate_schema


def _make_old_db():
    """造 staging 同款旧库：pets 已有 user_id（跑过一次迁移）、environment 缺 purifier_on。"""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite:///{path}")
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE pets (id VARCHAR(40) PRIMARY KEY, name VARCHAR(80), "
            "species VARCHAR(10), breed VARCHAR(80), sex VARCHAR(10), "
            "age_years FLOAT, weight_kg FLOAT, avatar VARCHAR(20), neutered BOOLEAN, "
            "user_id VARCHAR(40))"
        ))
        conn.execute(text(
            "INSERT INTO pets VALUES ('cola','可乐','cat','英短','male',3,4.2,'🐱',1,'usr_demo')"
        ))
        # environment：旧 5 列，没有 purifier_on（staging 实况）
        conn.execute(text(
            "CREATE TABLE environment (id VARCHAR(20) PRIMARY KEY, temp_c FLOAT, "
            "humidity FLOAT, note VARCHAR(200), ac_on BOOLEAN)"
        ))
        conn.execute(text(
            "INSERT INTO environment VALUES ('default', 27.5, 55, 'AI 联动', 1)"
        ))
        # 顺带造一个「未来新列」场景表：ai_usage 缺 kind（验证通用补齐）
        conn.execute(text(
            "CREATE TABLE ai_usage (id INTEGER PRIMARY KEY, user_key VARCHAR(40), "
            "date VARCHAR(10), count INTEGER DEFAULT 0)"
        ))
    return engine, path


def test_general_column_backfill_and_idempotent():
    engine, path = _make_old_db()
    try:
        migrate_schema(engine)
        insp = inspect(engine)
        env_cols = {c["name"] for c in insp.get_columns("environment")}
        assert "purifier_on" in env_cols, "environment.purifier_on 未补齐（staging 500 根因）"

        usage_cols = {c["name"] for c in insp.get_columns("ai_usage")}
        assert "kind" in usage_cols, "通用列补齐应覆盖一切 models 声明的缺列"

        # 旧行默认值回填正确
        with engine.connect() as conn:
            row = conn.execute(text("SELECT purifier_on FROM environment WHERE id='default'")).fetchone()
            assert row[0] in (0, False)  # 默认关
            # 数据没丢
            cnt = conn.execute(text("SELECT COUNT(*) FROM pets")).fetchone()[0]
            assert cnt == 1

        # 幂等：再跑不报错、不重复
        migrate_schema(engine)
        migrate_schema(engine)
        with engine.connect() as conn:
            row = conn.execute(text("SELECT name, user_id FROM pets WHERE id='cola'")).fetchone()
            assert row == ("可乐", "usr_demo")  # 语义回填不被重复迁移破坏
    finally:
        engine.dispose()
        os.unlink(path)


def test_pets_user_id_added_when_missing():
    """更老的库（连 user_id 都没有）也能一并补齐并回填。"""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite:///{path}")
    try:
        with engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE pets (id VARCHAR(40) PRIMARY KEY, name VARCHAR(80), "
                "species VARCHAR(10), breed VARCHAR(80), sex VARCHAR(10), "
                "age_years FLOAT, weight_kg FLOAT, avatar VARCHAR(20), neutered BOOLEAN)"
            ))
            conn.execute(text("INSERT INTO pets VALUES ('cola','可乐','cat','英短','male',3,4.2,'🐱',1)"))
        migrate_schema(engine)
        insp = inspect(engine)
        assert "user_id" in {c["name"] for c in insp.get_columns("pets")}
        with engine.connect() as conn:
            row = conn.execute(text("SELECT user_id FROM pets WHERE id='cola'")).fetchone()
            assert row[0] == "usr_demo"
    finally:
        engine.dispose()
        os.unlink(path)


def test_analysis_date_columns_backfilled():
    """旧行 date 缺列补齐后空串回填今天（可调用默认值会被当「无默认」→ 回填 ''）。"""
    from datetime import date

    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite:///{path}")
    today = date.today().isoformat()
    try:
        with engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE pets (id VARCHAR(40) PRIMARY KEY, name VARCHAR(80), "
                "species VARCHAR(10), breed VARCHAR(80), sex VARCHAR(10), "
                "age_years FLOAT, weight_kg FLOAT, avatar VARCHAR(20), neutered BOOLEAN, "
                "user_id VARCHAR(40))"
            ))
            # 旧结构：timeline_events/alerts 没有 date / source 列
            conn.execute(text(
                "CREATE TABLE timeline_events (id VARCHAR(40) PRIMARY KEY, pet_id VARCHAR(40), "
                "time VARCHAR(10), type VARCHAR(20), icon VARCHAR(10), act VARCHAR(120))"
            ))
            conn.execute(text(
                "INSERT INTO timeline_events VALUES ('t1','cola','09:00','eat','utensils','进食')"
            ))
            conn.execute(text(
                "CREATE TABLE alerts (id VARCHAR(40) PRIMARY KEY, pet_id VARCHAR(40), "
                "level VARCHAR(10), icon VARCHAR(10), title VARCHAR(120), desc VARCHAR(300), "
                "time VARCHAR(10), dismissed BOOLEAN)"
            ))
            conn.execute(text(
                "INSERT INTO alerts VALUES ('a1','cola','warn','alert','测试','desc','10:00',0)"
            ))
        migrate_schema(engine)
        insp = inspect(engine)
        tl_cols = {c["name"] for c in insp.get_columns("timeline_events")}
        al_cols = {c["name"] for c in insp.get_columns("alerts")}
        assert "date" in tl_cols and "source" in tl_cols
        assert "date" in al_cols and "source" in al_cols
        with engine.connect() as conn:
            tl = conn.execute(text("SELECT date, source FROM timeline_events WHERE id='t1'")).fetchone()
            assert tl[0] == today  # 空串已回填
            assert tl[1] == "ai"
            al = conn.execute(text("SELECT date FROM alerts WHERE id='a1'")).fetchone()
            assert al[0] == today
        # 幂等
        migrate_schema(engine)
    finally:
        engine.dispose()
        os.unlink(path)
