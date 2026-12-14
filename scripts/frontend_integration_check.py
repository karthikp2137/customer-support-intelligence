"""Frontend <-> backend integration check, run through the same proxy the browser uses.

Targets CSI_WEB (default http://127.0.0.1:5173, the Vite dev server; use http://localhost:8080 for Docker, where
nginx proxies /api). Agent credentials come from CSI_AGENT_EMAIL / CSI_AGENT_PASSWORD.

Writes to whatever database that deployment uses, with no cleanup: 1 new customer (it-<hex>@example.com),
1 ticket ("Order arrived damaged", reviewed and resolved by the agent) and 3 comments on it. Existing rows are only
read. Run it against a development or test deployment, not production.

Works with and without trained models: when /ml/info reports models_loaded=false (the public release ships no model
binaries), it checks that tickets carry no predictions, that accepting recommendations is refused, and that manual
triage still works.

Usage (repo root):  .venv\\Scripts\\python.exe scripts\\frontend_integration_check.py
"""

import os
import re
import sys
import time
import uuid
from pathlib import Path

import httpx

WEB = os.environ.get("CSI_WEB", "http://127.0.0.1:5173")
API = f"{WEB}/api/v1"
TYPES = Path(__file__).resolve().parents[1] / "frontend" / "src" / "api" / "types.ts"
failures: list[str] = []


def check(cond: bool, msg: str) -> None:
    print(("  PASS " if cond else "  FAIL ") + msg)
    if not cond:
        failures.append(msg)


def ts_fields(interface: str) -> set[str]:
    """Field names of a TS interface in types.ts, following `extends`."""
    src = TYPES.read_text(encoding="utf-8")
    m = re.search(rf"export interface {interface}(?: extends (\w+))? \{{(.*?)\n\}}", src, re.S)
    assert m, f"interface {interface} not found"
    fields = set(re.findall(r"^\s+(\w+)\??:", m.group(2), re.M))
    return fields | (ts_fields(m.group(1)) if m.group(1) else set())


def main() -> int:
    c = httpx.Client(timeout=30)
    agent_email = os.environ.get("CSI_AGENT_EMAIL", "agent@example.com")
    agent_pw = os.environ.get("CSI_AGENT_PASSWORD", "AgentPass123!")

    print(f"SPA + proxy ({WEB})")
    for path in ("/", "/login", "/agent/tickets", "/portal/tickets/123"):
        r = c.get(f"{WEB}{path}")
        check(r.status_code == 200 and '<div id="root">' in r.text, f"GET {path} serves the SPA shell")
    check(c.get(f"{API}/health").json().get("database") is True, "API reachable through the proxy")

    print("Customer flow")
    email = f"it-{uuid.uuid4().hex[:8]}@example.com"
    r = c.post(f"{API}/auth/register", json={"email": email, "password": "short", "full_name": "IT"})
    check(r.status_code == 422 and isinstance(r.json()["detail"], list), "422 validation detail is a list (client formats it)")
    r = c.post(f"{API}/auth/register", json={"email": email, "password": "Integration1!", "full_name": "Integration Tester"})
    check(r.status_code == 201 and r.json()["role"] == "customer", "register creates a customer")
    tok = c.post(f"{API}/auth/login", data={"username": email, "password": "Integration1!"}).json()
    check(set(tok) == {"access_token", "token_type", "user"}, "login returns Token shape used by AuthContext")
    cust = {"Authorization": f"Bearer {tok['access_token']}"}
    check(c.get(f"{API}/auth/me", headers=cust).json()["email"] == email, "/auth/me with bearer token")
    check(c.get(f"{API}/auth/me", headers={"Authorization": "Bearer nope"}).status_code == 401, "bad token -> 401 (client logs out)")

    t = c.post(f"{API}/tickets", headers=cust, json={
        "subject": "Order arrived damaged",
        "description": "The package arrived with a cracked screen. I would like a replacement or refund, please.",
    }).json()
    check(t["category"] is None and t["priority"] is None and t["sentiment"] is None, "new ticket: final values are null")
    model_fields = ("predicted_category", "predicted_priority", "predicted_sentiment", "category_confidence",
                    "prediction_details", "suggested_response", "model_version", "reviewed_by", "prediction_status")
    cv = c.get(f"{API}/tickets/{t['id']}", headers=cust).json()
    check(all(cv.get(f) is None for f in model_fields), "customer detail: every model field is null")
    lst = c.get(f"{API}/tickets", headers=cust, params={"limit": 10}).json()
    check(all(all(i.get(f) is None for f in model_fields) for i in lst["items"]), "customer list: no model fields")
    check(set(cv) >= ts_fields("TicketBase"), "response contains every TicketBase field in types.ts")
    check(c.get(f"{API}/analytics/summary", headers=cust).status_code == 403, "customer blocked from analytics")
    check(c.get(f"{API}/ml/info", headers=cust).status_code == 403, "customer blocked from /ml/info")

    print("Agent flow")
    at = c.post(f"{API}/auth/login", data={"username": agent_email, "password": agent_pw})
    if at.status_code != 200:
        print("  cannot log in as agent; set CSI_AGENT_EMAIL / CSI_AGENT_PASSWORD")
        return 2
    ag = {"Authorization": f"Bearer {at.json()['access_token']}"}
    info = c.get(f"{API}/ml/info", headers=ag).json()
    models = info.get("models_loaded") is True
    print(f"  (ML models loaded: {models}; status: {info.get('status')})")
    check({"models_loaded", "status", "detail"} <= set(info) <= ts_fields("MlInfo"), "/ml/info keys match MlInfo")
    check(bool(info.get("detail")), "/ml/info explains the ML status")
    check(bool(info.get("labels", {}).get("category")), "/ml/info lists category labels for manual triage")
    av = c.get(f"{API}/tickets/{t['id']}", headers=ag).json()
    check(set(av) == ts_fields("AgentTicket"), "agent ticket keys == AgentTicket interface in types.ts")
    d = av["prediction_details"]
    if models:
        check(d is not None and set(d) == ts_fields("PredictionDetails"), "prediction_details matches PredictionDetails")
        if d:
            check(set(d["category"]) == ts_fields("TaskPrediction"), "TaskPrediction fields match")
            check("airline" in d["sentiment"]["note"].lower(), "sentiment carries airline-domain note")
    else:
        check(info["status"] != "loaded", "/ml/info status reports models unavailable")
        check(av["prediction_status"] == "unavailable", "ticket prediction_status is 'unavailable'")
        check(all(av.get(f) is None for f in model_fields if f != "prediction_status"),
              "no fabricated predictions on the ticket")
        check(c.post(f"{API}/ml/predict", headers=ag, json={"subject": "x", "description": "y"}).status_code == 503,
              "/ml/predict -> 503 without models")
    q = c.get(f"{API}/tickets", headers=ag, params={"needs_review": "true", "q": "cracked screen"}).json()
    check(any(i["id"] == t["id"] for i in q["items"]), "queue: needs_review + search finds the new ticket")
    q2 = c.get(f"{API}/tickets", headers=ag, params={"needs_review": "false", "q": "cracked screen"}).json()
    check(all(i["id"] != t["id"] for i in q2["items"]), "queue: needs_review=false excludes it")
    agents = c.get(f"{API}/users/agents", headers=ag).json()
    check(len(agents) >= 1, "agents list for assignment")

    if models:
        u = c.patch(f"{API}/tickets/{t['id']}", headers=ag, json={"accept_predictions": True, "priority": "high"}).json()
        check(u["category"] == av["predicted_category"] and u["priority"] == "high", "accept + override in one PATCH")
        check(u["predicted_priority"] == av["predicted_priority"], "prediction unchanged by override")
    else:
        r = c.patch(f"{API}/tickets/{t['id']}", headers=ag, json={"accept_predictions": True})
        check(r.status_code == 409, "accepting non-existent recommendations -> 409")
        category = info["labels"]["category"][0]
        u = c.patch(f"{API}/tickets/{t['id']}", headers=ag, json={
            "category": category, "priority": "high", "sentiment": "negative"}).json()
        check(u["category"] == category and u["priority"] == "high" and u["sentiment"] == "negative",
              "manual triage sets final values")
        check(u["reviewed_at"] is not None and u["predicted_category"] is None, "manual review recorded, no prediction")
    u = c.patch(f"{API}/tickets/{t['id']}", headers=ag, json={
        "status": "resolved", "assigned_agent_id": agents[0]["id"], "resolution": "Replacement shipped."}).json()
    check(u["status"] == "resolved" and u["resolved_at"] and u["assigned_agent"]["id"] == agents[0]["id"], "workflow save")
    c.post(f"{API}/tickets/{t['id']}/comments", headers=ag, json={"body": "We're sending a replacement.", "is_internal": False})
    c.post(f"{API}/tickets/{t['id']}/comments", headers=ag, json={"body": "Courier claim filed.", "is_internal": True})
    c.post(f"{API}/tickets/{t['id']}/comments", headers=cust, json={"body": "Thank you!"})
    cc = c.get(f"{API}/tickets/{t['id']}/comments", headers=cust).json()
    check([x["body"] for x in cc] == ["We're sending a replacement.", "Thank you!"], "customer sees replies, not internal notes")
    check(len(c.get(f"{API}/tickets/{t['id']}/comments", headers=ag).json()) == 3, "agent sees internal note too")
    cv = c.get(f"{API}/tickets/{t['id']}", headers=cust).json()
    check(cv["resolution"] == "Replacement shipped." and cv["priority"] == "high", "customer sees final values + resolution")
    check(all(cv.get(f) is None for f in model_fields), "customer still sees no model fields after review")

    print("Analytics")
    s = c.get(f"{API}/analytics/summary", headers=ag, params={"days": 7}).json()
    check(set(s) == ts_fields("AnalyticsSummary"), "summary keys match AnalyticsSummary")
    check(len(s["created_per_day"]) == 7 and s["total_tickets"] >= 1, "range param respected")
    check(s["resolution"]["resolved_count"] >= 1, "resolution stats include the resolved ticket")
    check(set(s["backlog"]) == ts_fields("BacklogStats"), "backlog keys match BacklogStats")
    check(set(s["resolution_by_priority"]) == {"low", "medium", "high", "not_set"}, "resolution_by_priority keys")
    check(set(s["agreement_by_confidence"]["category"]) == set(ts_fields("AgreementByConfidence")),
          "agreement_by_confidence keys match AgreementByConfidence")
    check(set(s["by_source"]) == {"web", "dataset_import", "demo"}, "by_source covers every TicketSource")

    print("Demo data")
    demo = s["by_source"]["demo"]
    real = c.get(f"{API}/analytics/summary", headers=ag, params={"include_demo": "false"}).json()
    check(real["include_demo"] is False and real["total_tickets"] == s["total_tickets"] - demo,
          f"include_demo=false drops exactly the {demo} demo tickets")
    mine = c.get(f"{API}/tickets", headers=cust, params={"limit": 100}).json()["items"]
    check(all(x["source"] != "demo" for x in mine), "customer list contains no demo tickets")
    if demo:
        d = c.get(f"{API}/tickets", headers=ag, params={"q": "", "limit": 100}).json()["items"]
        check(any(x["source"] == "demo" and "(demo)" in x["customer"]["full_name"] for x in d),
              "agent queue shows demo tickets with labelled customers")

    print(f"\n{'ALL PASSED' if not failures else f'{len(failures)} FAILED'}")
    return 1 if failures else 0


if __name__ == "__main__":
    t0 = time.time()
    code = main()
    print(f"({time.time() - t0:.1f}s)")
    sys.exit(code)
