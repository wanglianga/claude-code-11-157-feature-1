"""pytest 公共夹具：每个测试一个全新临时 SQLite + 种子世界 + TestClient。"""
import os

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path):
    db_path = tmp_path / "journal_test.db"
    os.environ["JOURNAL_DB_PATH"] = str(db_path)

    from app.database import SessionLocal, configure_engine, init_db
    configure_engine(str(db_path))
    init_db()

    from app.seed import seed_all
    db = SessionLocal()
    seed_all(db)
    db.close()

    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def T(client):
    """全部虚构账号的令牌与用户信息。"""
    from tests.helpers import login_all
    return login_all(client)
