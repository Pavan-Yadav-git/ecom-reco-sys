from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test_ecom_reco_sys.db"
os.environ["REDIS_ENABLED"] = "false"
os.environ["EMBEDDING_INFERENCE_ENABLED"] = "false"
os.environ["EMBEDDING_DOWNLOAD_ENABLED"] = "false"
os.environ["EMBEDDING_ALLOW_FALLBACK"] = "true"
os.environ["AUTO_CREATE_TABLES"] = "true"

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

import pytest
from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.main import app
from scripts.seed_data import run_seed


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    db_file = BACKEND_ROOT / "test_ecom_reco_sys.db"
    if db_file.exists():
        try:
            db_file.unlink()
        except OSError:
            pass
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    run_seed()
    yield
    engine.dispose()
    if db_file.exists():
        try:
            db_file.unlink()
        except OSError:
            pass


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def admin_headers(client):
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@ecomrecosys.com", "password": "AdminDemo!2026"},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def demo_user_headers(client):
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "demo@ecomrecosys.com", "password": "DemoShopper!2026"},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
