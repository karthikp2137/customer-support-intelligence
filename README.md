# Customer Support Intelligence Platform

A support-ticket system where machine-learning models **recommend** a category, priority and sentiment for each
new ticket, and human agents make the final decision. Customers submit and track tickets. Agents triage them
with the model's recommendation, confidence and an "uncertain" flag beside each field. A dashboard compares
what agents decided with what the models suggested.

> **Status:** MVP for portfolio/demo use. The application code is MIT-licensed; the training datasets are not,
> and **trained model binaries are not included** in this public release (see [Public release: what is included](#public-release-what-is-included)).
> The models were trained on public datasets that do **not** match e-commerce support. Read
> [Limitations](#limitations-and-domain-mismatch) before drawing conclusions from any prediction.

![Analytics dashboard](docs/screenshots/dashboard.png)

## Contents
- [Public release: what is included](#public-release-what-is-included)
- [Problem statement](#problem-statement)
- [Features](#features)
- [Architecture](#architecture)
- [Ticket lifecycle](#ticket-lifecycle)
- [Tech stack](#tech-stack)
- [Database design](#database-design)
- [ML pipeline and evaluation](#ml-pipeline-and-evaluation)
- [Datasets and licences](#datasets-and-licences)
- [Limitations and domain mismatch](#limitations-and-domain-mismatch)
- [Running with Docker](#running-with-docker)
- [Local development setup](#local-development-setup-windows-powershell)
- [Demo data and credentials](#demo-data-and-credentials)
- [Testing](#testing)
- [Security](#security)
- [Deployment checklist](#deployment-checklist)
- [Screenshots](#screenshots)
- [Licence](#licence)
- [API reference](docs/API.md)

## Public release: what is included

This repository contains three kinds of material, under different terms:

| Material | Included? | Terms |
|---|---|---|
| **Original source code**: backend, frontend, training scripts, tests, Docker files, docs | Yes | MIT ([LICENSE](LICENSE)) |
| **Third-party datasets** used for training | No, downloaded by `ml_training.download_data` | Their own licences: CC BY-NC 4.0 and CC BY-NC-SA 4.0 ([NOTICE](NOTICE)) |
| **Trained model binaries** (`category.joblib`, `priority.joblib`, `sentiment.joblib`) | **No** | Excluded pending clarification of redistribution rights for models trained on those datasets |
| Metadata, metrics and thresholds from the author's training run (`backend/artifacts/*.json`, `SHA256SUMS`) and aggregate reports (`backend/ml_training/reports/`) | Yes | Describe results on the datasets; not covered by MIT (see [NOTICE](NOTICE)) |

**Without the model binaries the application is fully usable for ticket management.** Customers register,
submit and track tickets; agents filter the queue, set category, priority and sentiment by hand, assign,
comment and resolve; the dashboard reports final decisions and resolution times. What changes:

- The backend starts normally and logs `ML predictions unavailable: No trained model files are installed ...`.
- `GET /api/v1/ml/info` returns `"models_loaded": false`, `"status": "not_supplied"` and an explanation in
  `detail`. It still lists the category labels, which the triage form offers as choices.
- New tickets are stored with `prediction_status: "unavailable"` and no predicted values. Nothing is guessed or
  filled in as a placeholder. The agent queue shows a notice, and `/ml/predict` and `/repredict` return `503`.
- Dashboard sections that compare agent decisions with model recommendations stay empty.

To enable recommendations, train the models yourself ([ML pipeline](#ml-pipeline-and-evaluation)), subject to
the datasets' licences. Model files you supply are loaded **only** if all of them match `backend/artifacts/SHA256SUMS`;
an incomplete or modified set is refused with a logged error, and the app keeps running without ML.

The screenshots and the results table below come from the author's own build with locally trained models.

## Problem statement

Support teams spend triage time reading each ticket to decide what it is about, how urgent it is, and how upset
the customer is. Automating that decision outright is risky: a misrouted or under-prioritised ticket hurts a real
customer. This project explores a middle path. Lightweight, explainable text models **suggest** values and say
how unsure they are, an agent accepts or overrides each suggestion, and the system records both. That makes the
models' usefulness measurable from agent behaviour rather than assumed.

## Features

**Customer portal**
- Register, sign in, submit tickets, and follow status, replies and the final resolution.
- Customers never see model output. Their view shows only values an agent has decided; anything undecided reads
  "Awaiting review".

**Agent portal**
- Queue with search and filters (status, final category/priority/sentiment, needs review, assigned to me), kept in
  the URL. Unreviewed tickets show the recommendation in italics with a "suggested" tag.
- Triage panel: for each field, the model's recommendation, a confidence bar with the calibrated threshold marked,
  an **Uncertain** flag, the next most likely labels, and the words that pushed the model toward its answer.
  Agents can use one recommendation, accept all, or choose their own value; only changed fields are saved.
- Workflow: status, assignee, a resolution visible to the customer, replies, and internal notes customers never see.
- A template reply chosen from the agent's category, with an apology opener for negative tone. Agents edit it
  before sending. No paid LLM is used.

**Analytics dashboard** (staff only)
- Volume, status, backlog age, and time to resolve, overall and by final priority.
- Final decisions and model recommendations shown side by side for each field, never mixed together.
- How often agents kept the recommendation, split by whether the model flagged it uncertain, plus the most common
  category corrections.
- A switch to exclude synthetic demo data, and a banner whenever demo data is included.
- Every chart has a table view; light and dark mode.

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        SPA["React SPA<br/>customer portal · agent portal · dashboard<br/>JWT in localStorage"]
    end
    subgraph frontend["frontend container (nginx)"]
        NGX["static build<br/>+ reverse proxy<br/>+ security headers<br/>+ login rate limit"]
    end
    subgraph backend["backend container (FastAPI)"]
        API["REST API /api/v1<br/>auth · tickets · ml · analytics"]
        PRED["Predictor (optional)<br/>3 TF-IDF + LogisticRegression<br/>pipelines + thresholds"]
        TPL["Reply templates"]
        ART[("model artifacts<br/>*.joblib (trained locally) + SHA256SUMS")]
    end
    DB[("PostgreSQL 16<br/>users · tickets · comments")]

    SPA -- "HTTPS, same origin" --> NGX
    NGX -- "/api/*" --> API
    API --> PRED
    PRED -. "loaded once at startup" .-> ART
    API --> TPL
    API -- "SQLAlchemy" --> DB
```

It is a **modular monolith**: a single FastAPI process holds the API, the in-memory models and the reply
templates. There are no queues, caches or microservices; predicting one ticket takes milliseconds, so it happens
inside the request that creates the ticket. In Docker, nginx serves the built SPA and proxies `/api` to the
backend, so the browser talks to a single origin and needs no CORS. The backend container's entrypoint
(`app/prestart.py`) waits for PostgreSQL, applies Alembic migrations under an advisory lock, verifies the model
checksums, and then starts uvicorn.

```
backend/
  app/            FastAPI app: routers/, ml/ (predictor, preprocessing), models, schemas, security,
                  responses (templates), demo_data + seed_demo, create_user, prestart
  alembic/        migrations
  artifacts/      metadata, metrics, thresholds, SHA256SUMS (model binaries: train locally)
  ml_training/    reproducible training pipeline + reports/
  tests/          pytest suite (runs against a real PostgreSQL test database)
frontend/
  src/            api/ (typed client), auth/, components/, pages/{customer,agent}/, lib/
  nginx/          production nginx config
docs/             API reference, screenshots
scripts/          frontend/backend integration check
docker-compose.yml
```

## Ticket lifecycle

```mermaid
stateDiagram-v2
    direction LR
    [*] --> Submitted: customer POST /tickets
    Submitted --> Recommended: models run<br/>(recommendations stored,<br/>final values stay NULL)
    Submitted --> Unreviewed: models unavailable<br/>(ticket still created)
    Recommended --> Reviewed: agent accepts or overrides<br/>(final values + reviewed_by/at)
    Unreviewed --> Reviewed: agent sets values
    Reviewed --> InProgress: status in_progress
    Reviewed --> Resolved: status resolved<br/>(resolved_at set)
    InProgress --> Resolved
    Resolved --> Closed
    Resolved --> InProgress: reopened<br/>(resolved_at cleared)
    Closed --> [*]
```

1. **Submit.** A customer creates a ticket. Status is `open`, and the final `category`, `priority` and
   `sentiment` are `NULL`.
2. **Recommend.** In the same request the three models run on subject + description. The ticket stores
   `predicted_*`, the confidences, per-field details (threshold, uncertain flag, alternatives, top terms),
   `model_version`, `predicted_at`, and a suggested reply. If the models are missing or fail, the ticket is still
   created without them. Final fields are never written by the model.
3. **Review.** An agent opens the ticket, compares each recommendation with the text, then accepts or changes
   it. Saving writes the final values and records `reviewed_by` and `reviewed_at`. The recommendation stays
   stored unchanged, so agreement can be measured later. Changing the category regenerates the template reply.
4. **Work and resolve.** The agent assigns, replies (customers see replies, not internal notes), and moves the
   status through `in_progress` → `resolved` → `closed`. Resolving sets `resolved_at`, and reopening clears it.
5. **Measure.** The dashboard reports final decisions and recommendations separately, counts undecided fields as
   "not set", and shows how often agents kept or overrode each kind of recommendation.

## Tech stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12, FastAPI 0.168, SQLAlchemy 2.0, Alembic 1.20, Pydantic 2, PyJWT, bcrypt |
| Database | PostgreSQL 16 (psycopg 3) |
| ML | scikit-learn 1.10 (TF-IDF + LogisticRegression), numpy 2.5, scipy, joblib; pandas for training only |
| Frontend | React 19, React Router 7, TypeScript 7, Vite 8; hand-rolled accessible charts (no chart library) |
| Serving | uvicorn behind nginx (unprivileged image) |
| Tests | pytest + FastAPI TestClient against PostgreSQL; vitest; Python integration check through the proxy |
| Packaging | Docker multi-stage builds + Docker Compose |

All Python dependencies are pinned exactly (`backend/requirements*.txt` and the full `backend/constraints.txt`).
This matters for the models: pickled scikit-learn pipelines are only guaranteed to load and predict identically
under the versions they were trained with, and a test checks that the pins match `artifacts/metadata.json`.
npm dependencies are locked by `frontend/package-lock.json`.

## Database design

```mermaid
erDiagram
    users ||--o{ tickets : "customer_id"
    users ||--o{ tickets : "assigned_agent_id"
    users ||--o{ tickets : "reviewed_by_id"
    users ||--o{ ticket_comments : "author_id"
    tickets ||--o{ ticket_comments : "ticket_id (cascade)"

    users {
        int id PK
        varchar email UK
        varchar hashed_password "bcrypt"
        varchar full_name
        varchar role "customer | agent | admin"
        bool is_active
        timestamptz created_at
    }
    tickets {
        int id PK
        varchar subject
        text description
        varchar status "open | in_progress | resolved | closed"
        varchar source "web | dataset_import | demo"
        varchar category "FINAL, agent-set, nullable"
        varchar priority "FINAL, agent-set, nullable"
        varchar sentiment "FINAL, agent-set, nullable"
        int reviewed_by_id FK
        timestamptz reviewed_at
        varchar predicted_category "MODEL"
        float category_confidence "MODEL"
        varchar predicted_priority "MODEL"
        float priority_confidence "MODEL"
        varchar predicted_sentiment "MODEL"
        float sentiment_confidence "MODEL"
        jsonb prediction_details "MODEL: thresholds, uncertain flags, alternatives, top terms"
        text suggested_response "template"
        varchar model_version
        timestamptz predicted_at
        text resolution
        timestamptz created_at
        timestamptz updated_at
        timestamptz resolved_at
    }
    ticket_comments {
        int id PK
        int ticket_id FK
        int author_id FK
        text body
        bool is_internal "hidden from customers"
        timestamptz created_at
    }
```

The key design rule is that **final values and model recommendations live in separate columns**. Model output
is written only to `predicted_*`, `*_confidence`, `prediction_details` and `suggested_response`. Final columns
change only through an agent's `PATCH`. Enumerations are stored as `VARCHAR` (not native PostgreSQL enums), so
adding a value needs no type migration. Indexes cover the queue filters (`status`, the final fields,
`created_at`, `customer_id`, `assigned_agent_id`, `reviewed_at`). The schema is managed with Alembic, and a test
runs `alembic check` to prove the migrations match the SQLAlchemy models.

## ML pipeline and evaluation

```mermaid
flowchart LR
    D["download_data<br/>pinned HF revisions<br/>SHA-256 verified"] --> I["inspect_data<br/>licences, columns,<br/>missing values, duplicates"]
    I --> P["prepare_data<br/>English only · priority map ·<br/>annotator conf ≥ 0.6 ·<br/>near-duplicate grouping"]
    P --> T["train<br/>grouped split · grid search ·<br/>StratifiedGroupKFold(3)"]
    T --> E["evaluate<br/>held-out metrics ·<br/>reproducibility check"]
    E --> C["calibrate<br/>uncertainty thresholds<br/>(Youden's J)"]
    C --> A[("artifacts/")]
```

- **Models.** One scikit-learn `Pipeline` per field: `TfidfVectorizer` (word 1-2 grams) + `LogisticRegression`
  with `class_weight="balanced"`. Regularisation and n-gram range were grid-searched with grouped 3-fold
  cross-validation on the training split only. Seed 42 throughout.
- **Leakage control.** Near-duplicate texts (TF-IDF cosine ≥ 0.80, grouped with union-find) always land on the same
  side of the train/test split. Exact duplicates with conflicting labels were dropped.
- **Explanations.** For a linear model, each word's contribution is its TF-IDF value × class coefficient. The UI
  shows the top words that pushed toward the chosen label.
- **Uncertainty.** "Confidence" is the top class probability, an **uncalibrated** model score, not a probability
  of being right. For each field, a threshold was chosen with Youden's J on the ROC curve of
  "confidence vs. prediction was correct", using one half of the held-out split and confirming on the other.
  Below the threshold, the recommendation is flagged **Uncertain**.

**Held-out results** (model version `20261213-162833`; full per-class tables and confusion matrices in
[evaluation_report.md](backend/ml_training/reports/evaluation_report.md) and
[calibration_report.md](backend/ml_training/reports/calibration_report.md)):

| Field | Classes | Test rows | Accuracy | Macro-F1 | Majority-class macro-F1 | Uncertainty threshold | AUROC (confidence vs correct) |
|---|---|---|---|---|---|---|---|
| Category | 10 | 3,268 | 0.456 | **0.442** | 0.045 | 0.394 | 0.715 |
| Priority | 3 | 3,268 | 0.516 | **0.500** | 0.192 | 0.582 | 0.590 |
| Sentiment *(airline tweets)* | 3 | 2,785 | 0.809 | **0.756** | 0.262 | 0.759 | 0.792 |

How to read these numbers:
- Category is far better than chance (10 classes) but wrong more often than right. Accuracy also depends heavily
  on how similar a test ticket is to the training data: 0.36 for the least similar group versus 0.69 for tickets
  with a close training neighbour (cosine 0.7-0.8).
- Priority is only modestly better than chance, and its confidence barely predicts correctness (AUROC 0.59).
  Treat it as a rough hint.
- The sentiment figures are measured **on airline tweets**. They say nothing validated about support tickets.

### Training the models yourself

The public release does not include trained models. To train them, first read the dataset licences
([Datasets and licences](#datasets-and-licences)) and make sure your intended use is permitted; both are
non-commercial. Then, from `backend/` (needs `requirements-ml.txt`; the raw data is downloaded to
`ml_training/data/`, which is git-ignored and must not be committed):

```powershell
..\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt -c constraints.txt
..\.venv\Scripts\python.exe -m ml_training.download_data    # pinned revisions, SHA-256 verified
..\.venv\Scripts\python.exe -m ml_training.inspect_data > ml_training\reports\data_inspection.txt
..\.venv\Scripts\python.exe -m ml_training.train
..\.venv\Scripts\python.exe -m ml_training.evaluate
..\.venv\Scripts\python.exe -m ml_training.calibrate
..\.venv\Scripts\python.exe -m ml_training.write_checksums  # record SHA256SUMS so the API will load them
```

Training writes new `*.joblib` files and a new `model_version` into `backend/artifacts/`, overwriting the
author's `metadata.json`, `metrics.json` and `thresholds.json`. Your numbers may differ slightly from the
table above. `write_checksums` must run last: the API refuses model files that don't match `SHA256SUMS`.
Restart the backend (or rebuild the Docker image) to load them. `*.joblib` is git-ignored; whether you may
redistribute models you train is your responsibility under the datasets' licences.

## Datasets and licences

| Used for | Dataset | Revision | Licence |
|---|---|---|---|
| Category, priority | [Tobi-Bueck/customer-support-tickets](https://huggingface.co/datasets/Tobi-Bueck/customer-support-tickets), file `aa_dataset-tickets-multi-lang-5-2-50-version.csv` (16,338 English rows used) | `ddf1c81a5475992c4fa6752bf1e8b4e31f07bbeb` | **CC BY-NC 4.0** |
| Sentiment | [osanseviero/twitter-airline-sentiment](https://huggingface.co/datasets/osanseviero/twitter-airline-sentiment), `Tweets.csv` (14,402 rows with annotator confidence ≥ 0.6) | `dec17e9391b767791e3808a655654467605a9d49` | **CC BY-NC-SA 4.0** |

Both licences are **non-commercial**, with attribution required; CC BY-NC-SA adds a ShareAlike term for
adaptations. The datasets are not included here, and nothing in this repository grants commercial rights to
them or to anything derived from them. Whether trained model weights count as adaptations of the data is not
settled here; that is why the binaries are excluded (see [NOTICE](NOTICE)). File hashes are pinned in
`ml_training/download_data.py`, and the pipeline refuses files that don't match.

## Limitations and domain mismatch

- **The ticket data is synthetic IT/software support text, not e-commerce complaints.** Its labels were assigned
  by the dataset's generator and are noisy. The 10 categories (e.g. "Human Resources", "IT Support") reflect that
  taxonomy. Nothing here shows how the models perform on real e-commerce tickets.
- **Sentiment comes from airline-customer tweets** and has **not been validated on support tickets**. It tends to
  label problem reports as negative. The UI marks it as experimental everywhere it appears.
- **Predictions are recommendations, never decisions.** No final value is set automatically, and customers never
  see model output.
- **Confidence scores are uncalibrated.** The uncertainty flag is the evidence-based signal. Even so, priority
  confidence is only weakly informative (AUROC 0.59).
- **Demo data is synthetic** (see below). Agreement rates on demo tickets compare the model with labels that were
  written by hand for the demo, not with real agent behaviour. On the seeded demo data the simulated
  decisions matched the category recommendation on only about a quarter of tickets (34 of 133 when this was
  written), which illustrates the domain gap rather than measuring it.
- **Small-sample analytics.** Rates on a handful of real reviews are unreliable; the dashboard says so.
- **Not production-hardened:** no password reset, email verification, refresh tokens or token revocation; login
  rate limiting exists only in the Docker nginx config; no audit log beyond `reviewed_by`/`reviewed_at`; no
  pagination beyond `limit`/`offset`; no observability stack.
- **Frontend types are hand-written** to mirror the API schemas. The integration check compares them with live
  responses, but they are not generated.
- **English only** (non-English rows were excluded from training).

## Running with Docker

Requires Docker Desktop (or Docker Engine) with Compose v2. From the repository root:

```powershell
Copy-Item .env.example .env
# Edit .env: set POSTGRES_PASSWORD and SECRET_KEY to random values, e.g.
python -c "import secrets; print(secrets.token_hex(32))"

docker compose up --build -d
docker compose ps                     # wait until db and backend are "healthy"; frontend shows "running"
```

Only `db` and `backend` define health checks, so `docker compose ps` reports them as `healthy`. The frontend
container has no health check and is shown as `running`. It starts only after the backend is healthy.
Open <http://localhost:8080> (or the `APP_PORT` you set). The backend runs migrations itself on start.

**Special characters in `.env` values.** The password may contain any characters, including `@ : / % # ?`: the
backend receives the database settings as separate variables and escapes them itself. The exception is `$`.
Docker Compose treats `$name` in an unquoted or double-quoted value as a variable reference and silently replaces
it (an unset variable becomes empty), so the database and backend would get a different password from the one
you typed. To keep a literal `$`, wrap the whole value in single quotes (`POSTGRES_PASSWORD='ab$cd'`) or write
it as `$$` (`POSTGRES_PASSWORD=ab$$cd`). Values from the `token_hex` command above contain no special characters.
`POSTGRES_PASSWORD` is applied only when the database volume is first created; changing it later in `.env`
does not change the password stored in an existing volume.

Create the demo accounts and, optionally, demo data:

```powershell
docker compose exec backend python -m app.create_user --email agent@example.com --password "AgentPass123!" --name "Demo Agent" --role agent
docker compose exec backend python -m app.seed_demo
```

Register customers through the UI (public registration always creates customers). For example, register
`customer@example.com` / `CustPass123!`.

Useful commands:

```powershell
docker compose logs -f backend        # entrypoint: DB wait, migrations, ML model status
docker compose exec backend python -m app.seed_demo --status
docker compose down                   # stop (data kept in the pgdata volume)
docker compose down -v                # stop and DELETE the database volume
```

The image builds and runs without model binaries: the backend log then shows `ML predictions unavailable`,
which is expected for the public release. Models you have trained locally (with `SHA256SUMS` regenerated) are
baked into the image at build time. To use different artifacts without rebuilding, uncomment the `volumes`
entry under `backend` in `docker-compose.yml`, which mounts `./backend/artifacts` read-only.

**Integration test against the running stack.** This needs the Python dev environment
([below](#local-development-setup-windows-powershell)) and an active agent account.

> **Warning: the check writes to the stack's database and does not clean up.** Each run creates **one
> customer** (`it-<random>@example.com`, "Integration Tester"), **one ticket** ("Order arrived damaged",
> which the agent then reviews, assigns and resolves) and **three comments** on it (an agent reply, an internal
> note and a customer reply). Existing rows are only read. **Never run it against a production deployment.**

The agent credentials come from `CSI_AGENT_EMAIL` and `CSI_AGENT_PASSWORD`. If these are unset, it uses the
demo agent `agent@example.com` / `AgentPass123!`, which works only if you created that account as shown above:

```powershell
$env:CSI_WEB = "http://localhost:8080"
.\.venv\Scripts\python.exe scripts\frontend_integration_check.py
```

To avoid creating the publicly documented demo agent, create a dedicated test agent with a random password
that is kept only in the PowerShell session:

```powershell
$env:CSI_AGENT_EMAIL = "it-agent-$(Get-Random)@example.com"
$env:CSI_AGENT_PASSWORD = [guid]::NewGuid().ToString("N") + [guid]::NewGuid().ToString("N")
docker compose exec -T backend python -m app.create_user --email $env:CSI_AGENT_EMAIL --password $env:CSI_AGENT_PASSWORD --name "Integration Test Agent" --role agent
$env:CSI_WEB = "http://localhost:8080"
.\.venv\Scripts\python.exe scripts\frontend_integration_check.py

# afterwards: disable the test agent (it is not deleted) and forget the password
docker compose exec -T db psql -U csi -d csi -c "UPDATE users SET is_active = false WHERE email = '$env:CSI_AGENT_EMAIL';"
Remove-Item Env:CSI_AGENT_PASSWORD
```

A passing run ends with `ALL PASSED`. The script reads `/ml/info` first: with models loaded it checks the
recommendations and accepting them; without models it checks that tickets carry no predictions, that accepting
recommendations returns `409`, that `/ml/predict` returns `503`, and that manual triage works. Checks on how demo
tickets appear in the queue run only when demo data is present.

## Local development setup (Windows PowerShell)

Prerequisites: Python 3.12, Node.js ≥ 20.19 (developed on 26), PostgreSQL 16.

**1. Database** (once, as the postgres superuser):

```powershell
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -c "CREATE USER csi WITH PASSWORD 'csi_dev_pw' CREATEDB;"
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -c "CREATE DATABASE csi OWNER csi;"
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -c "CREATE DATABASE csi_test OWNER csi;"
```

**2. Backend** (repository root):

```powershell
py -3.12 -m venv .venv
cd backend
..\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt -c constraints.txt
..\.venv\Scripts\alembic.exe upgrade head
..\.venv\Scripts\python.exe -m app.create_user --email agent@example.com --password "AgentPass123!" --name "Demo Agent" --role agent
..\.venv\Scripts\python.exe -m app.seed_demo        # optional synthetic demo data
..\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

The defaults in `app/config.py` match the database above; override them with environment variables or
`backend/.env` (see `backend/.env.example`). API docs: <http://127.0.0.1:8000/docs>.

**3. Frontend** (second terminal):

```powershell
cd frontend
npm ci
npm run dev
```

Open <http://localhost:5173>. The Vite dev server proxies `/api` to `http://127.0.0.1:8000`; set
`VITE_API_TARGET` to change that.

## Demo data and credentials

| Account | Email | Password | How it is created |
|---|---|---|---|
| Agent | `agent@example.com` | `AgentPass123!` | `python -m app.create_user ...` (above) |
| Customer | `customer@example.com` | `CustPass123!` | Register in the UI |

These are **local demo credentials only**. Never create them on a reachable deployment.

`python -m app.seed_demo` adds 150 **synthetic** tickets spread over 60 days, with 24 demo customers, 3 demo
agents and their conversations:
- They are generated from hand-written scenarios covering all 10 categories, 3 priorities, 3 tones and 4 statuses.
- They are clearly marked: `source = "demo"`, `demo-seed-…@example.com` emails, names ending "(demo)", a "Demo
  data" badge in the agent UI, and a dashboard banner. Customers never see them.
- Model recommendations on them are **real model output** (none are created when models are not installed). The "agent decisions" are the labels each scenario was
  written with, applied the way a real review would apply them, and never copied from the model.
- Demo accounts are inactive and have no usable password.
- The seeder refuses to run twice. `--reset` replaces the demo data, `--remove` deletes it, and `--status` reports
  counts. None of them touch non-demo rows.

## Testing

```powershell
# Backend: 106 tests against PostgreSQL (uses the csi_test database; override with TEST_DATABASE_URL).
# Without trained models, the 21 tests that need them are skipped.
cd backend
..\.venv\Scripts\python.exe -m pytest

# Frontend
cd ..\frontend
npm run typecheck
npm test
npm run build

# End-to-end through the proxy (both dev servers running). Writes 1 customer, 1 ticket and 3 comments to the
# dev database with no cleanup; see the warning under "Running with Docker".
cd ..
.\.venv\Scripts\python.exe scripts\frontend_integration_check.py
```

The backend suite covers:
- Auth, ticket CRUD and comments.
- ML inference: uncertain flags, overrides, and running without models (missing, incomplete, modified or
  unloadable model files).
- Analytics: hand-calculated expected values, with and without demo data.
- Demo-data generation and seeding.
- The permission matrix and token handling.
- Pinned versions vs. model metadata, strict artifact checksums, and a migration downgrade/upgrade round trip with
  `alembic check`.

The integration check compares live API responses with the frontend's TypeScript types.

## Security

| Area | What is in place | Residual risk / note |
|---|---|---|
| Passwords | bcrypt (cost 12), 8-72 bytes; login errors don't reveal whether an email exists | No reset flow; no lockout (nginx rate-limits login/register to 10/min per IP with a burst of 10) |
| JWT | HS256 with a required `exp` (default 8 h). The algorithm is fixed when decoding, so unsigned `none` tokens are rejected. The user is reloaded from the DB on each request, so the role and active status come from the database, not the token | No revocation before expiry; deactivating a user takes effect immediately |
| Token storage | `localStorage`, attached as a bearer header (no cookies, so no CSRF surface) | Readable by any script that runs on the page, so an XSS bug would expose it. Mitigations: React escapes all output (no raw HTML anywhere), and nginx sends a strict CSP (`script-src 'self'`, no inline scripts, `frame-ancestors 'none'`) plus `nosniff`, `no-referrer` and `X-Frame-Options`. An httpOnly cookie + CSRF token would be the stronger design |
| Secrets | `SECRET_KEY` and DB password come from the environment. With `ENVIRONMENT` ≠ `development`, the app **refuses to start** with the dev key, a placeholder, or a key under 32 characters. `.env` is git-ignored; Compose requires both secrets | The dev defaults in `config.py` are for local use only |
| CORS | Explicit origin list, no credentials, only the methods and headers in use. Docker serves the SPA and API from one origin with `CORS_ORIGINS=[]` | |
| Authorization | Customers: only their own tickets (`404` for others), no model fields, no internal notes, cannot post internal notes. Staff-only: updates, re-prediction, ML endpoints, analytics, agent list. Registration always creates customers | Tested route by route in `tests/test_security.py` |
| Containers | Backend runs as an unprivileged user and nginx uses the unprivileged image; PostgreSQL is not published to the host | Put TLS in front (load balancer or reverse proxy) for any non-local use |

## Deployment checklist

- [ ] `.env` created from `.env.example` with **random** `POSTGRES_PASSWORD` and `SECRET_KEY` (≥ 32 chars).
- [ ] `ENVIRONMENT=production` (set by Compose); the backend starts, which proves the secrets passed validation.
- [ ] TLS terminates in front of the frontend container; only port 443 is exposed publicly.
- [ ] `docker compose ps` shows `db` and `backend` healthy and `frontend` running; `docker compose logs backend` shows
      "migrations are at head" and either "model artifacts match SHA256SUMS" (models supplied) or
      "ML predictions unavailable: No trained model files are installed" (no models; expected for this release).
      Any other "ML predictions unavailable" error means supplied model files were refused.
- [ ] `GET /api/v1/health` returns `{"status":"ok","database":true}`.
- [ ] Agent accounts created with strong, unique passwords; no demo credentials on a reachable host.
- [ ] Demo data **not** seeded (or removed with `python -m app.seed_demo --remove`) unless the deployment is a demo.
- [ ] Database backups configured for the `pgdata` volume (e.g. scheduled `pg_dump`).
- [ ] If you trained and deployed models: the non-commercial dataset licences permit the intended use.
- [ ] Integration check passes against the deployed URL (`CSI_WEB=https://…`), run against a non-production
      database, because it creates test records.
- [ ] Decide whether `/docs` should be reachable publicly; remove that location from `frontend/nginx/default.conf` if not.

## Screenshots

| | |
|---|---|
| ![Agent triage](docs/screenshots/agent-triage.png) **Agent triage:** recommendations with confidence, threshold and uncertain flags beside the agent's final decision | ![Customer view](docs/screenshots/customer-ticket.png) **Customer view:** final values only, no model output |
| ![Agent queue](docs/screenshots/agent-queue.png) **Queue:** filters and suggested vs final values | ![Demo ticket](docs/screenshots/agent-ticket-demo.png) **Synthetic demo ticket**, clearly labelled |
| ![Dashboard dark mode](docs/screenshots/dashboard-dark.png) **Dashboard, dark mode** | ![Mobile queue](docs/screenshots/queue-mobile.png) **Queue on mobile** |

## Licence

The original source code is released under the [MIT License](LICENSE), copyright 2026 Karthik Putta.
The MIT License does not cover the third-party datasets or model artifacts derived from them; see
[NOTICE](NOTICE) for dataset attribution, licence links and the status of the trained models.
