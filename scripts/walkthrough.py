#!/usr/bin/env python3
"""端到端黄金样例走查：使用独立 SQLite 文件 + FastAPI TestClient 跑完整剧本并打印逐日日志。

用法：
    cd /workspace/157/backend && .venv/bin/python ../scripts/walkthrough.py
"""
import os
import shutil
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

DB_FILE = BACKEND / "data" / "walkthrough.db"
for suffix in ("", "-wal", "-shm"):
    p = Path(str(DB_FILE) + suffix)
    if p.exists():
        p.unlink()

os.environ["JOURNAL_DB_PATH"] = str(DB_FILE)

from fastapi.testclient import TestClient  # noqa: E402

from app.database import SessionLocal, configure_engine, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.scenario import run_golden_flow  # noqa: E402
from app.seed import seed_all  # noqa: E402


def main() -> int:
    configure_engine(str(DB_FILE))
    init_db()
    db = SessionLocal()
    seed_all(db)
    db.close()

    with TestClient(app) as client:
        flow = run_golden_flow(client, log=print)

    failed = [c for c in flow.checks if not c["ok"]]
    print(f"\n总计 {len(flow.checks)} 项检查，失败 {len(failed)} 项。")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
