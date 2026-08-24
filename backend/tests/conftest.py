from __future__ import annotations

import base64
import os
import tempfile

# ВАЖНО: выставить окружение ДО импорта app.* (engine создаётся при импорте).
_db_fd, _db_path = tempfile.mkstemp(suffix=".db")
os.close(_db_fd)
os.environ["DATABASE_URL"] = f"sqlite+pysqlite:///{_db_path}"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["VAULT_MASTER_KEY"] = base64.urlsafe_b64encode(b"0" * 32).decode()
os.environ.setdefault("CORS_ORIGINS", '["http://localhost:5173"]')

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import models  # noqa: E402,F401
from app.core.db import Base, SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.user import User, UserRole  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _create_schema():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db():
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture(autouse=True)
def _clean(db):
    yield
    # чистим все таблицы между тестами
    for table in reversed(Base.metadata.sorted_tables):
        db.execute(table.delete())
    db.commit()


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def make_user(db):
    def _make(email: str, name: str, role: UserRole = UserRole.member, password: str = "pw12345") -> dict:
        u = User(email=email, name=name, password_hash=hash_password(password), role=role)
        db.add(u)
        db.commit()
        db.refresh(u)
        return {"id": u.id, "email": u.email, "name": u.name}

    return _make


@pytest.fixture
def login(client):
    def _login(email: str, password: str = "pw12345") -> dict:
        r = client.post("/api/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    return _login
