#!/usr/bin/env python3
"""
往期回放种子（手动入口）— 旧测试视频（test2.mp4）→ 2026-10-09 集锦，落账号往期回放

逻辑在 app.seed.ensure_demo_vlog_history（应用启动时也会后台自动补，幂等）；
本脚本用于手动重跑 / 指定账号 / 容器内 exec 补数据：

    cd backend && python -m scripts.seed_vlog_history [--email demo@petlog.app] [--force]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.migrate import migrate_schema  # noqa: E402
from app.seed import ensure_demo_vlog_history  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", default="demo@petlog.app", help="归属账号（默认 demo@petlog.app）")
    parser.add_argument("--force", action="store_true", help="已存在记录时仍重新生成")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    migrate_schema(engine)  # 老库补列（同应用启动路径）
    db = SessionLocal()
    try:
        msg = ensure_demo_vlog_history(db, force=args.force, email=args.email)
        print(msg)
        return 0 if ("已生成" in msg or "跳过" in msg or "已存在" in msg) else 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
