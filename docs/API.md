# API reference

Base path: `/api/v1`. All request and response bodies are JSON, except login, which takes an OAuth2 form.
FastAPI serves the full interactive schema at `/docs` (Swagger UI), `/redoc`, and `/openapi.json`.

**Authentication.** `POST /auth/login` returns a JWT. Send it as `Authorization: Bearer <token>`.
Tokens are HS256-signed, carry the user id (`sub`), and expire after `ACCESS_TOKEN_EXPIRE_MINUTES` (default 480).
Every request reloads the user from the database, so the account's stored role and active flag decide what it
may do, not the `role` claim in the token.

**Access levels.** *Public*: no token. *User*: any signed-in user. *Staff*: agent or admin only (customers get `403`).
Customers can see only their own tickets; another customer's ticket returns `404`, so ticket ids can't be probed.
`backend/tests/test_security.py` checks this matrix against every route in the OpenAPI schema.

**Errors.** `401` missing or invalid token · `403` role not allowed · `404` not found or not visible ·
`409` conflict (duplicate email; accepting recommendations that don't exist) · `422` validation (`detail` is a list
of `{loc, msg, type}`) · `503` ML models not loaded.

## Auth and users

| Method | Path | Access | Description |
|---|---|---|---|
| POST | `/auth/register` | Public | Create a **customer** account. Body `{email, password (8-72 bytes), full_name}`. `201` → user, `409` if the email exists. Agents are created with `python -m app.create_user`. |
| POST | `/auth/login` | Public | Form fields `username` (email) and `password`. `200` → `{access_token, token_type: "bearer", user}`; `401` on bad credentials or an inactive account. |
| GET | `/auth/me` | User | The signed-in user. |
| GET | `/users/agents` | Staff | Active agents and admins (for the assignee list). |

## Tickets

| Method | Path | Access | Description |
|---|---|---|---|
| POST | `/tickets` | User | Body `{subject (3-200), description (10-5000)}`. The models run immediately and store **recommendations only**; final category, priority and sentiment stay `null` until an agent decides them. If the models are missing or fail, the ticket is still created. |
| GET | `/tickets` | User | Paginated `{items, total, limit, offset}`, newest first. Customers see their own tickets. Query: `status`, `priority`, `sentiment`, `category` (all match **final** values), `needs_review` (`true` = not yet reviewed), `assigned_to_me`, `q` (subject/description search), `limit` (≤100), `offset`. |
| GET | `/tickets/{id}` | User | One ticket. |
| PATCH | `/tickets/{id}` | Staff | Agent decision and workflow. Any of: `category`, `priority`, `sentiment`, `status`, `assigned_agent_id`, `resolution`, `accept_predictions: true` (copies the recommendation into each final field not given explicitly; `409` if there are no recommendations). Setting a review field records `reviewed_by` and `reviewed_at`. Moving to `resolved`/`closed` sets `resolved_at`; reopening clears it. |
| POST | `/tickets/{id}/repredict` | Staff | Re-run the current models. Final values are untouched. `503` without models. |
| GET | `/tickets/{id}/comments` | User | Conversation. Internal notes are omitted for customers. |
| POST | `/tickets/{id}/comments` | User | Body `{body, is_internal}`. Only staff may post internal notes (`403` otherwise). |

**Ticket fields.** Every viewer gets `id, subject, description, status, source, category, priority, sentiment,
reviewed_at, resolution, customer, assigned_agent, created_at, updated_at, resolved_at`.
Staff also get the model fields: `prediction_status, predicted_category|priority|sentiment, *_confidence,
prediction_details` (per task: label, confidence, threshold, uncertain, alternatives, top_terms, note),
`suggested_response, model_version, predicted_at, reviewed_by`. **For customers these are always `null`.**
`source` is `web`, `dataset_import` or `demo` (synthetic seeded data).

## ML

| Method | Path | Access | Description |
|---|---|---|---|
| GET | `/ml/info` | Staff | `models_loaded`, `status` and a human-readable `detail`, plus `labels`. `status` is `loaded`, or why recommendations are unavailable: `not_supplied` (no model files; the public release default), `invalid` (incomplete or not matching `SHA256SUMS`) or `load_failed`. With models loaded it also returns the model version and per task: uncertainty threshold, held-out macro-F1 and accuracy, what it was evaluated on, and a domain note. |
| POST | `/ml/predict` | Staff | Body `{subject, description}` → recommendations without creating a ticket. `503` without models. |

## Analytics

| Method | Path | Access | Description |
|---|---|---|---|
| GET | `/analytics/summary` | Staff | Query `days` (1-365, default 30) for the daily series; `include_demo` (default `true`). Returns status counts; final vs recommended distributions (unreviewed tickets count as `not_set`, never as the prediction); agreement between agents and the model, overall and split by the uncertainty flag; top category overrides; resolution time overall and by final priority; age of unresolved tickets; tickets per day; `by_source` (always over all tickets). |

## Health

| Method | Path | Access | Description |
|---|---|---|---|
| GET | `/health` | Public | `{status: "ok" | "degraded", database: bool}`. Used by the Docker health check. |
