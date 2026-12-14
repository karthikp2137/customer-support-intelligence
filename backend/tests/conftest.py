import os
from pathlib import Path

# Point the app at the test database BEFORE any app module is imported.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://csi:csi_dev_pw@localhost:5432/csi_test"
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Role, User  # noqa: E402
from app.security import hash_password  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]
PASSWORD = "Password123!"


@pytest.fixture(scope="session", autouse=True)
def migrated_db():
    """Build the test schema with the real Alembic migrations (so they're tested too)."""
    with engine.begin() as conn:
        Base.metadata.drop_all(conn)
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def clean_tables():
    yield
    tables = ", ".join(t.name for t in reversed(Base.metadata.sorted_tables))
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as c:
        yield c


def make_user(email: str, role: Role = Role.customer, name: str = "Test User") -> User:
    with SessionLocal() as db:
        user = User(email=email, hashed_password=hash_password(PASSWORD), full_name=name, role=role)
        db.add(user)
        db.commit()
        db.refresh(user)
        return user


def auth_headers(client: TestClient, email: str, password: str = PASSWORD) -> dict:
    r = client.post("/api/v1/auth/login", data={"username": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def customer(client):
    user = make_user("alice@example.com", name="Alice")
    return user, auth_headers(client, user.email)


@pytest.fixture
def other_customer(client):
    user = make_user("bob@example.com", name="Bob")
    return user, auth_headers(client, user.email)


@pytest.fixture
def agent(client):
    user = make_user("agent@example.com", role=Role.agent, name="Agent Smith")
    return user, auth_headers(client, user.email)
