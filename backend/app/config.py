"""路径与运行配置。所有数据默认落在 backend/data/journal.db（SQLite）。"""
import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]          # /workspace/157/backend
PROJECT_DIR = BACKEND_DIR.parent                            # /workspace/157

DATA_DIR = Path(os.environ.get("JOURNAL_DATA_DIR", str(BACKEND_DIR / "data")))
DB_PATH = os.environ.get("JOURNAL_DB_PATH", str(DATA_DIR / "journal.db"))

# 前端构建产物：本地开发为 ../frontend/dist；Docker 中由 FRONTEND_DIST 指向 /app/frontend-dist
FRONTEND_DIST = Path(
    os.environ.get("FRONTEND_DIST", str(PROJECT_DIR / "frontend" / "dist"))
)

# 本地虚构账号口令（仅用于隔离演示环境）
DEFAULT_PASSWORD = os.environ.get("DEMO_PASSWORD", "Demo@2026")

CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://localhost:8080",
    "http://127.0.0.1:8080",
]
