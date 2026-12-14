"""Phase 6 security review: permission matrix, token handling, production config guard, CORS."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from pydantic import ValidationError

from app.config import DEV_SECRET_KEY, Settings, get_settings
from app.main import app

from .test_inference import BILLING, create

# Every authenticated route, with a request body where one is required.
STAFF_ONLY = [
    ("GET", "/api/v1/users/agents", None),
    ("PATCH", "/api/v1/tickets/{id}", {"status": "closed"}),
    ("POST", "/api/v1/tickets/{id}/repredict", None),
    ("GET", "/api/v1/ml/info", None),
    ("POST", "/api/v1/ml/predict", BILLING),
    ("GET", "/api/v1/analytics/summary", None),
]
ANY_USER = [
    ("GET", "/api/v1/auth/me", None),
    ("POST", "/api/v1/tickets", BILLING),
    ("GET", "/api/v1/tickets", None),
    ("GET", "/api/v1/tickets/{id}", None),
    ("GET", "/api/v1/tickets/{id}/comments", None),
    ("POST", "/api/v1/tickets/{id}/comments", {"body": "hello"}),
]
PUBLIC = {("POST", "/api/v1/auth/register"), ("POST", "/api/v1/auth/login"), ("GET", "/api/v1/health")}


def _call(client, method, path, body, headers=None, ticket_id=1):
    return client.request(method, path.format(id=ticket_id), json=body, headers=headers or {})


def test_matrix_covers_every_route():
    routes = {(m.upper(), p) for p, ops in app.openapi()["paths"].items() for m in ops}
    covered = {(m, p.replace("{id}", "{ticket_id}")) for m, p, _ in STAFF_ONLY + ANY_USER} | PUBLIC
    assert routes == covered


@pytest.mark.parametrize(("method", "path", "body"), STAFF_ONLY + ANY_USER)
def test_anonymous_requests_are_rejected(client, method, path, body):
    assert _call(client, method, path, body).status_code == 401


@pytest.mark.parametrize(("method", "path", "body"), STAFF_ONLY)
def test_customers_cannot_use_staff_routes(client, customer, method, path, body):
    _, h = customer
    t = create(client, h)
    assert _call(client, method, path, body, h, t["id"]).status_code == 403


def test_customer_cannot_reach_other_customers_ticket(client, customer, other_customer):
    _, h1 = customer
    _, h2 = other_customer
    t = create(client, h1)
    for method, path, body in ANY_USER:
        if "{id}" in path:
            assert _call(client, method, path, body, h2, t["id"]).status_code == 404


def _token(user_id: int, **overrides) -> str:
    s = get_settings()
    payload = {"sub": str(user_id), "role": "agent", "exp": datetime.now(UTC) + timedelta(hours=1)} | overrides
    return jwt.encode(payload, s.secret_key, algorithm="HS256")


def test_tampered_expired_and_unsigned_tokens_are_rejected(client, customer):
    user, _ = customer
    me = "/api/v1/auth/me"
    assert client.get(me, headers={"Authorization": f"Bearer {_token(user.id)}"}).status_code == 200
    expired = _token(user.id, exp=datetime.now(UTC) - timedelta(seconds=5))
    wrong_key = jwt.encode({"sub": str(user.id), "exp": datetime.now(UTC) + timedelta(hours=1)}, "x" * 40, "HS256")
    unsigned = jwt.encode({"sub": str(user.id)}, None, algorithm="none")
    for bad in (expired, wrong_key, unsigned, _token(999_999), "not-a-jwt"):
        assert client.get(me, headers={"Authorization": f"Bearer {bad}"}).status_code == 401


def test_role_claim_in_token_is_not_trusted(client, customer):
    """Permissions come from the user's role in the database, not from the token's `role` claim."""
    user, _ = customer
    forged_role = {"Authorization": f"Bearer {_token(user.id, role='admin')}"}
    assert client.get("/api/v1/analytics/summary", headers=forged_role).status_code == 403


def test_production_requires_a_real_secret_key():
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(environment="production", secret_key=DEV_SECRET_KEY)
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(environment="production", secret_key="too-short")
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(environment="production", secret_key="change-me-to-64-random-hex-characters")  # .env.example
    assert Settings(environment="production", secret_key="k" * 40).environment == "production"
    assert Settings().secret_key == DEV_SECRET_KEY  # development keeps working out of the box


def test_cors_allows_configured_origin_without_credentials(client):
    pre = {"Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"}
    ok = client.options("/api/v1/tickets", headers={"Origin": "http://localhost:5173", **pre})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-credentials" not in ok.headers
    evil = client.options("/api/v1/tickets", headers={"Origin": "https://evil.example", **pre})
    assert "access-control-allow-origin" not in evil.headers
