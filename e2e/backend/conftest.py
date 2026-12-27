"""Shared pytest fixtures for OpsNexa Era Backend E2E test suite.

Runs against a completely isolated temporary SQLite database so local dev data
(`backend/opsnexa.db`) is never polluted.
"""

import json
import os
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
PAYLOADS_PATH = REPO_ROOT / "e2e" / "payloads" / "business_payloads.json"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_TMP_DB = Path(tempfile.gettempdir()) / f"opsnexa_e2e_backend_{os.getpid()}.db"
if _TMP_DB.exists():
    _TMP_DB.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DB.as_posix()}"
os.environ["ENABLE_LIVE_GEMINI"] = "false"
os.environ["IRYS_ENABLE_EXTERNAL_UPLOAD"] = "false"
os.environ["ENVIRONMENT"] = "development"

from app.db.seed import seed_database  # noqa: E402
from app.db.session import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402


def pytest_sessionfinish(session, exitstatus):
    """Clean up temporary SQLite database artifacts after the E2E run."""
    for suffix in ("", "-shm", "-wal"):
        p = Path(f"{_TMP_DB}{suffix}")
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass


@pytest.fixture(scope="session")
def payloads() -> dict:
    return json.loads(PAYLOADS_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def client() -> TestClient:
    init_db()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def db_session(client: TestClient):
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="session")
def role_tokens(client: TestClient, payloads: dict) -> dict[str, str]:
    tokens: dict[str, str] = {}
    for role_key, creds in payloads["auth_users"].items():
        r = client.post(
            "/api/v1/auth/login",
            json={"email": creds["email"], "password": creds["password"]},
        )
        assert r.status_code == 200, f"Login failed for {role_key}: {r.text}"
        tokens[role_key] = r.json()["access_token"]
    return tokens


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}

