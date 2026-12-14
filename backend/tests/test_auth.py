from app.models import Role

from .conftest import auth_headers, make_user

REG = {"email": "New.User@Example.com", "password": "Secret123!", "full_name": "New User"}


def test_health(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": True}


def test_register_creates_customer_with_normalized_email(client):
    r = client.post("/api/v1/auth/register", json=REG)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["email"] == "new.user@example.com"
    assert body["role"] == "customer"
    assert "password" not in body and "hashed_password" not in body


def test_register_cannot_escalate_role(client):
    r = client.post("/api/v1/auth/register", json={**REG, "role": "admin"})
    assert r.status_code == 201
    assert r.json()["role"] == "customer"


def test_register_duplicate_email_conflicts(client):
    assert client.post("/api/v1/auth/register", json=REG).status_code == 201
    r = client.post("/api/v1/auth/register", json={**REG, "email": "new.user@example.com"})
    assert r.status_code == 409


def test_register_validation(client):
    assert client.post("/api/v1/auth/register", json={**REG, "password": "short"}).status_code == 422
    assert client.post("/api/v1/auth/register", json={**REG, "email": "not-an-email"}).status_code == 422
    assert client.post("/api/v1/auth/register", json={**REG, "full_name": "   "}).status_code == 422


def test_login_and_me(client):
    client.post("/api/v1/auth/register", json=REG)
    r = client.post("/api/v1/auth/login", data={"username": "NEW.USER@example.com", "password": REG["password"]})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == "new.user@example.com"

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {data['access_token']}"})
    assert me.status_code == 200
    assert me.json()["full_name"] == "New User"


def test_login_wrong_password(client):
    client.post("/api/v1/auth/register", json=REG)
    r = client.post("/api/v1/auth/login", data={"username": REG["email"], "password": "WrongPass1!"})
    assert r.status_code == 401


def test_login_unknown_user(client):
    r = client.post("/api/v1/auth/login", data={"username": "ghost@example.com", "password": "whatever123"})
    assert r.status_code == 401


def test_me_requires_valid_token(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_list_agents_is_staff_only(client, customer, agent):
    _, cust_h = customer
    _, agent_h = agent
    assert client.get("/api/v1/users/agents", headers=cust_h).status_code == 403
    r = client.get("/api/v1/users/agents", headers=agent_h)
    assert r.status_code == 200
    assert [u["email"] for u in r.json()] == ["agent@example.com"]


def test_inactive_user_rejected(client):
    from app.database import SessionLocal
    from app.models import User

    user = make_user("inactive@example.com", role=Role.customer)
    headers = auth_headers(client, user.email)
    with SessionLocal() as db:
        db.get(User, user.id).is_active = False
        db.commit()
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
