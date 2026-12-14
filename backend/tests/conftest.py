import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


TEST_ROOT = Path(tempfile.mkdtemp(prefix="mgu-rag-tests-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(TEST_ROOT / 'test.db').as_posix()}"
os.environ["UPLOAD_DIR"] = str(TEST_ROOT / "uploads")
os.environ["JWT_SECRET"] = "isolated-test-secret-" + ("x" * 40)
os.environ["BOOTSTRAP_ADMIN"] = "true"
os.environ["ADMIN_EMAIL"] = "admin@example.test"
os.environ["ADMIN_PASSWORD"] = "Isolated-Admin-Password-2026"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import SessionLocal, app, engine
from app.models import AuditLog, Conversation, Document, Evidence, Message, Project, User
from sqlalchemy import delete, select


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client
    engine.dispose()
    shutil.rmtree(TEST_ROOT)


@pytest.fixture(autouse=True)
def reset_database(client):
    with SessionLocal() as db:
        db.execute(delete(Evidence))
        db.execute(delete(Document))
        db.execute(delete(Message))
        db.execute(delete(Conversation))
        db.execute(delete(Project))
        db.execute(delete(AuditLog))
        db.execute(delete(User).where(User.email != "admin@example.test"))
        admin = db.scalar(select(User).where(User.email == "admin@example.test"))
        admin.role = "ADMIN"
        admin.is_active = True
        db.commit()
    yield


@pytest.fixture
def admin_headers(client):
    response = client.post("/api/auth/login", json={
        "email": "admin@example.test",
        "password": "Isolated-Admin-Password-2026",
    })
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def normal_account(client):
    response = client.post("/api/auth/register", json={
        "email": "student@example.test",
        "name": "Student",
        "password": "Student-Password-2026",
    })
    assert response.status_code == 201
    return response.json()
