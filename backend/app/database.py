"""SQLite 引擎 / 会话。引擎可在测试中通过 configure_engine 切换到临时库。"""
import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app import config


class Base(DeclarativeBase):
    pass


SessionLocal = sessionmaker(autoflush=False, autocommit=False, future=True)
_engine = None


def _build_engine(db_path: str):
    if "://" not in db_path:
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        url = f"sqlite:///{db_path}"
        engine = create_engine(url, connect_args={"check_same_thread": False}, future=True)
    else:
        engine = create_engine(db_path, future=True)

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _):  # 驱动回调
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=8000")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()
    return engine


def configure_engine(db_path: str | None = None):
    """（重新）配置全局引擎，测试与演示脚本使用。"""
    global _engine
    if _engine is not None:
        try:
            _engine.dispose()
        except Exception:
            pass
    path = db_path or os.environ.get("JOURNAL_DB_PATH", config.DB_PATH)
    _engine = _build_engine(path)
    SessionLocal.configure(bind=_engine)
    return _engine


def get_engine():
    if _engine is None:
        configure_engine()
    return _engine


def init_db():
    get_engine()
    from app import models  # noqa: F401  确保模型已注册
    Base.metadata.create_all(_engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
