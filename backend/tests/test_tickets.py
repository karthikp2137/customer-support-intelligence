TICKET = {"subject": "Charged twice", "description": "I was charged twice for my subscription this month."}


def create(client, headers, **overrides):
    r = client.post("/api/v1/tickets", json={**TICKET, **overrides}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_create_ticket_defaults(client, customer):
    user, h = customer
    t = create(client, h)
    assert t["status"] == "open"
    # Phase 3 change: final priority is set only by an agent (was "medium" by default in Phase 1).
    assert t["priority"] is None
    assert t["reviewed_at"] is None
    assert t["source"] == "web"
    assert t["customer"]["id"] == user.id
    assert t["resolved_at"] is None


def test_create_ticket_requires_auth(client):
    assert client.post("/api/v1/tickets", json=TICKET).status_code == 401


def test_create_ticket_validation(client, customer):
    _, h = customer
    assert client.post("/api/v1/tickets", json={**TICKET, "subject": "a"}, headers=h).status_code == 422
    assert client.post("/api/v1/tickets", json={**TICKET, "description": "short"}, headers=h).status_code == 422


def test_customer_sees_only_own_tickets(client, customer, other_customer):
    _, alice_h = customer
    _, bob_h = other_customer
    create(client, alice_h)
    create(client, alice_h, subject="Second issue")
    bob_ticket = create(client, bob_h, subject="Bob issue")

    r = client.get("/api/v1/tickets", headers=alice_h)
    assert r.status_code == 200
    assert r.json()["total"] == 2
    assert {t["subject"] for t in r.json()["items"]} == {"Charged twice", "Second issue"}

    # Other customer's ticket is invisible (404, not 403)
    assert client.get(f"/api/v1/tickets/{bob_ticket['id']}", headers=alice_h).status_code == 404


def test_agent_sees_all_and_filters(client, customer, other_customer, agent):
    _, alice_h = customer
    _, bob_h = other_customer
    _, agent_h = agent
    t1 = create(client, alice_h)
    create(client, bob_h, subject="Login broken", description="I cannot log in to my account at all.")

    r = client.get("/api/v1/tickets", headers=agent_h)
    assert r.json()["total"] == 2

    client.patch(f"/api/v1/tickets/{t1['id']}", json={"status": "in_progress"}, headers=agent_h)
    r = client.get("/api/v1/tickets", params={"status": "in_progress"}, headers=agent_h)
    assert [t["id"] for t in r.json()["items"]] == [t1["id"]]

    r = client.get("/api/v1/tickets", params={"q": "log in"}, headers=agent_h)
    assert [t["subject"] for t in r.json()["items"]] == ["Login broken"]


def test_pagination(client, customer):
    _, h = customer
    for i in range(5):
        create(client, h, subject=f"Ticket {i}")
    r = client.get("/api/v1/tickets", params={"limit": 2, "offset": 2}, headers=h).json()
    assert r["total"] == 5
    assert len(r["items"]) == 2
    # newest first
    assert [t["subject"] for t in r["items"]] == ["Ticket 2", "Ticket 1"]


def test_customer_cannot_update(client, customer):
    _, h = customer
    t = create(client, h)
    r = client.patch(f"/api/v1/tickets/{t['id']}", json={"status": "closed"}, headers=h)
    assert r.status_code == 403


def test_agent_update_status_priority_assign(client, customer, agent):
    _, cust_h = customer
    agent_user, agent_h = agent
    t = create(client, cust_h)

    r = client.patch(
        f"/api/v1/tickets/{t['id']}",
        json={"priority": "high", "category": "Billing", "assigned_agent_id": agent_user.id},
        headers=agent_h,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["priority"] == "high"
    assert body["category"] == "Billing"
    assert body["assigned_agent"]["id"] == agent_user.id

    r = client.get("/api/v1/tickets", params={"assigned_to_me": True}, headers=agent_h)
    assert r.json()["total"] == 1


def test_resolve_sets_and_reopen_clears_resolved_at(client, customer, agent):
    _, cust_h = customer
    _, agent_h = agent
    t = create(client, cust_h)

    r = client.patch(f"/api/v1/tickets/{t['id']}", json={"status": "resolved", "resolution": "Refunded"}, headers=agent_h)
    assert r.json()["resolved_at"] is not None
    assert r.json()["resolution"] == "Refunded"

    r = client.patch(f"/api/v1/tickets/{t['id']}", json={"status": "open"}, headers=agent_h)
    assert r.json()["resolved_at"] is None


def test_assign_to_non_agent_rejected(client, customer, agent):
    cust_user, cust_h = customer
    _, agent_h = agent
    t = create(client, cust_h)
    r = client.patch(f"/api/v1/tickets/{t['id']}", json={"assigned_agent_id": cust_user.id}, headers=agent_h)
    assert r.status_code == 422


def test_null_status_rejected(client, customer, agent):
    _, cust_h = customer
    _, agent_h = agent
    t = create(client, cust_h)
    r = client.patch(f"/api/v1/tickets/{t['id']}", json={"status": None}, headers=agent_h)
    assert r.status_code == 422


def test_update_missing_ticket(client, agent):
    _, agent_h = agent
    assert client.patch("/api/v1/tickets/9999", json={"status": "closed"}, headers=agent_h).status_code == 404


def test_prediction_fields_hidden_from_customer(client, customer, agent):
    from app.database import SessionLocal
    from app.models import Ticket

    _, cust_h = customer
    _, agent_h = agent
    t = create(client, cust_h)
    with SessionLocal() as db:
        db.get(Ticket, t["id"]).predicted_category = "Billing"
        db.commit()

    assert client.get(f"/api/v1/tickets/{t['id']}", headers=cust_h).json()["predicted_category"] is None
    assert client.get(f"/api/v1/tickets/{t['id']}", headers=agent_h).json()["predicted_category"] == "Billing"


def test_comments_and_internal_notes(client, customer, other_customer, agent):
    _, cust_h = customer
    _, bob_h = other_customer
    _, agent_h = agent
    t = create(client, cust_h)
    url = f"/api/v1/tickets/{t['id']}/comments"

    assert client.post(url, json={"body": "Any update?"}, headers=cust_h).status_code == 201
    assert client.post(url, json={"body": "Sneaky", "is_internal": True}, headers=cust_h).status_code == 403
    assert client.post(url, json={"body": "Looks like a duplicate charge"}, headers=agent_h).status_code == 201
    assert client.post(url, json={"body": "Check Stripe", "is_internal": True}, headers=agent_h).status_code == 201

    cust_view = client.get(url, headers=cust_h).json()
    agent_view = client.get(url, headers=agent_h).json()
    assert [c["body"] for c in cust_view] == ["Any update?", "Looks like a duplicate charge"]
    assert len(agent_view) == 3
    assert agent_view[0]["author"]["full_name"] == "Alice"

    # Another customer can't read or post
    assert client.get(url, headers=bob_h).status_code == 404
    assert client.post(url, json={"body": "hi"}, headers=bob_h).status_code == 404
