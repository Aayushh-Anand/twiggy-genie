<div align="center">

# Twiggy Genie

**An intelligent, constraint-aware AI food ordering platform**

Gemini · LangGraph · MCP · FastAPI · PostgreSQL · React

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)
![MCP](https://img.shields.io/badge/MCP-Streamable%20HTTP-244D3C)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Database-4169E1?logo=postgresql&logoColor=white)

*Portfolio / AI Engineer build challenge · Simulated food ordering · No real transactions*

[Architecture](ARCHITECTURE.md) · [Local setup](#local-setup) · [Evaluation](#evaluation-and-testing) · [Deployment](#online-deployment) · [API contracts](#api-and-mcp-contracts)

</div>

## Overview

Twiggy Genie turns a food request into a verifiable ordering workflow. A user can ask for a meal in natural language, browse restaurants manually, update preferences, create a shared cart link or review a simulated order.

Unlike a chatbot that invents menu items or claims it ordered food, Genie calls authenticated MCP tools backed by a deterministic commerce engine. That engine checks catalog prices, diet, allergens, budgets, delivery estimates, ownership and checkout state before creating an order. The user explicitly approves the displayed preview.

| Dataset | Coverage |
|---|---|
| Restaurants | 120 across Delhi, Mumbai, Bengaluru, Hyderabad, Pune and Chennai |
| Dishes | 3,000 (25 per restaurant) |
| Reference intent scenarios | 40, plus a separate supplemental injection probe |
| Ordering scope | Synthetic menu and simulated delivery; ₹2,000 maximum total including delivery |

### Screens and capabilities

- AI chat in English, Hindi and Hinglish, with structured tool-call progress.
- Manual restaurant exploration, cart editing, saved diet/allergen/location preferences.
- Explicit order preview and confirmation, tracked order status and eligible cancellation.
- Voice input/output using browser speech APIs where available.
- Group cart links: friends can add dishes, while only the host can confirm an order.
- Time-of-day and optional city-weather suggestions grounded in eligible catalog items.
- Evaluation reports with evidence, guardrail checks, latency and model-reported token usage.

## Architecture

![Twiggy Genie system architecture](docs/architecture.png)

The system shares the same PostgreSQL-backed commerce services for manual REST ordering and AI MCP ordering. LangGraph orchestrates Gemini's bounded tool calls; server code, not the LLM, controls order confirmation and persistence.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the data model, sequence diagram, component responsibilities, safety boundaries and engineering trade-offs.

## Technology stack

| Component | Technologies |
|---|---|
| Frontend | React 19, Vite 6, JavaScript, CSS, browser Web Speech APIs |
| Backend | Python 3.12, FastAPI, Pydantic, Uvicorn |
| AI agent | Google Gemini GenerateContent function calling, LangGraph |
| Integration | Official MCP Python SDK, Streamable HTTP, SSE |
| Data | PostgreSQL, SQLAlchemy, Alembic, JSONB |
| Auth | JWT (HS256), Argon2 password hashing |
| Testing | Pytest, isolated MCP and agent tests, frontend Node tests, dataset evaluator |
| Deployment | Multi-stage Docker, same-origin hosted UI, PostgreSQL service |

## Repository structure

```text
twiggy-genie/
├── backend/
│   ├── app/
│   │   ├── api/          # Auth, commerce, Genie, dashboard, group and context
│   │   ├── core/         # Settings, database, security and auditing
│   │   ├── genie/        # Graph, Gemini client, gates, prompt and repository
│   │   ├── mcp/          # Protocol server, typed contracts and service bridge
│   │   ├── models/       # SQLAlchemy ORM models
│   │   ├── schemas/      # Pydantic models
│   │   ├── services/     # Deterministic business logic
│   │   ├── main.py       # Local/evaluation entry point
│   │   └── deploy.py     # Hosted reviewer entry point
│   ├── alembic/          # Existing database migration history
│   ├── evaluation/       # Scorer, runner, reporting and original evaluation data
│   ├── scripts/          # Seeds, checks, live smoke tests and reviewer setup
│   ├── tests/
│   ├── .env.example      # One backend environment template
│   └── requirements.txt # One Python requirements file
├── frontend/
│   ├── src/
│   ├── public/
│   ├── tests/
│   ├── .env.example
│   ├── package.json
│   └── package-lock.json
├── data/twiggy_genie_v1/ # Original, unmodified seed JSONs
├── docs/                # Architecture image and editable source
├── deploy/start.sh
├── Dockerfile
├── .dockerignore
├── .gitignore
├── ARCHITECTURE.md
└── README.md            # This single consolidated setup and usage guide
```

## Consolidating an existing phased project

If updating the already-running Phase 9 project rather than performing a fresh setup:

1. Make a Git checkpoint and copy the final package into the repository root. Merge new folders/files; keep existing source, tests, migrations, `.env` and any customized ignore rules. Replace the main README with this file. Merge the supplied `.gitignore` rules into your existing root ignore file.
2. Replace **backend/requirements.txt** with the consolidated UTF-8 file. It retains the uploaded pins, includes MCP 1.29.0 and pins LangGraph 1.3.6 (compatible with the prior 1.x requirement and checked in the final verification environment). Run `python -m pip install -r requirements.txt` then `python -m pip check`. No feature code, endpoints, tool names or migrations are removed.
3. Replace **backend/.env.example** with the consolidated template; keep the actual backend/.env (and your real keys) unchanged. The separate frontend template is public, non-secret Vite configuration.
4. Only after successful validation, remove obsolete `requirements-phase6.txt`, `requirements-phase7.txt`, `genie.env.example` and the old `PHASE_*_SETUP.md` files. This README replaces their current setup instructions. Git history retains the original phase guides; do not remove actual Python migration or smoke-test files.

From the repository root, inspect the phase documents before removing anything:

```powershell
Get-ChildItem -Path '.', '.\backend' -File -Filter 'PHASE_*_SETUP.md'
```

After reviewing the list, remove the obsolete setup guides and phase-specific requirement fragments as appropriate. Do not remove the consolidated requirements.txt, backend/.env, backend/.env.example, ARCHITECTURE.md, or data and migration folders. Untracked ZIP archives are local backups, not source files.

## Local setup

### Prerequisites

- Python 3.12 (recommended, as used by the project)
- Node.js 22 LTS and npm
- PostgreSQL running locally
- Google AI Studio Gemini API key for AI chat only (manual commerce does not require it)
- Git; Docker is optional for hosted-build reproduction

On Windows, open PowerShell in the repository root. The commands below assume `D:\Projects\twiggy-genie`. Linux/macOS users activate with `source .venv/bin/activate`.

### 1. Database

Create a dedicated development database and a dedicated test database in PostgreSQL. For example, in pgAdmin Query Tool connected to the default `postgres` database, run each statement individually (if that database does not already exist):

```sql
CREATE DATABASE twiggy_genie;
CREATE DATABASE twiggy_genie_test;
```

Do not run tests against the hosted or development database. The existing database integration tests explicitly target `twiggy_genie_test`. A fresh test database is initialized by test fixtures. On an existing database, keep its records and migration history; never delete data simply to fix a migration mismatch.

### 2. Backend dependencies and configuration

```powershell
cd D:\Projects\twiggy-genie\backend
# For a fresh checkout only:
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip check

# Only create .env if it does not exist:
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -c "import secrets; print(secrets.token_hex(32))"
```

Use the printed random secret as the private JWT signing key; never share it. Edit **backend/.env**, not the public template. Keep your existing secrets on an already-working project.

| Variable | Local setup |
|---|---|
| `APP_NAME`, `APP_VERSION`, `APP_ENV` | Existing application metadata; `development` locally |
| `DATABASE_URL` | `postgresql+psycopg://postgres:YOUR_PASSWORD@127.0.0.1:5432/twiggy_genie` (URL-encode special characters in credentials) |
| `JWT_SECRET_KEY` | Random 32+ character private secret |
| `JWT_ALGORITHM` | HS256 |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 60 by default |
| `ENABLE_TEST_TOKEN_ENDPOINT` | `true` only for local demo/evaluation; false elsewhere |
| `GEMINI_API_KEY` | Your private API key |
| `GEMINI_MODEL` | Configurable; supplied default `gemini-3.5-flash-lite`. Use a model that is available to your key and supports function calling |
| `GENIE_MCP_URL` | `http://127.0.0.1:8000/mcp` |
| `GENIE_MAX_STEPS` / `GENIE_TURN_TIMEOUT_SECONDS` / `GENIE_LEASE_SECONDS` | 8 / 90 / 180 |

The consolidated [backend/.env.example](backend/.env.example) contains all these settings. Do not expose JWT, DB or Gemini credentials in `VITE_*` variables or the GitHub repository.

### 3. Migrate and seed

The original data must exist at `data/twiggy_genie_v1/{restaurants,dishes,intents}.json`, relative to repository root. The included seed files preserve the original uploaded dataset. If distributing the repository publicly, ensure the dataset's challenge distribution terms permit it.

```powershell
alembic heads
alembic upgrade head
alembic current
python -m scripts.seed
python -m scripts.verify_db
```

The supplied head is `twiggy_genie_phase82` (includes group invites). Stop if Alembic reports multiple heads or an incompatible existing schema. Keep all historical revision files. `seed` performs upserts; for an already verified database you can skip reseeding and simply run `verify_db`. Expected dataset counts: 120 restaurants, 3,000 dishes, 6 cities, 0 orphan dishes.

### 4. Start both applications

**Backend (terminal 1)**

```powershell
cd D:\Projects\twiggy-genie\backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

- Swagger API docs: http://127.0.0.1:8000/docs
- Database health: http://127.0.0.1:8000/health/db
- MCP: http://127.0.0.1:8000/mcp

**Frontend (terminal 2)**

```powershell
cd D:\Projects\twiggy-genie\frontend
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
npm ci
npm run dev
```

Open **http://127.0.0.1:5173**. The frontend development proxy forwards API traffic to the local backend. The frontend template uses only `API_PROXY_TARGET=http://127.0.0.1:8000` and `VITE_ENABLE_DEMO=true`; no secrets.

## Test logins and sample prompts

### Local demo account

1. Set `ENABLE_TEST_TOKEN_ENDPOINT=true` in backend/.env and restart the backend.
2. Open the dashboard, choose **Demo profile**, Delhi, Vegetarian, and Peanut exclusion.
3. Click **Start with Genie**. No fixed email or password is necessary. The app creates an isolated synthetic account via `POST /api/eval/token`.

Example evaluation request (Swagger or any HTTP client):

```json
{
  "city": "Delhi",
  "diet": "veg",
  "allergens": ["peanut"],
  "budget": 2000
}
```

The response is `{"token":"..."}`. Keep it private; use it in the UI's **Bearer token** tab or `Authorization: Bearer <token>` header. The token expires according to backend settings.

### Dedicated reviewer email/password

With your intended development or hosted database selected:

```powershell
python -m scripts.create_reviewer --email reviewer@example.com --city Delhi
```

The script prompts for a unique password of at least 12 characters and creates the account using the existing registration service. Use the normal **Sign in** tab. Create a fresh email per reviewer; the script will not change an existing account. `reviewer@example.com` is an example, not a pre-existing login. Share actual passwords privately, never in README or screenshots.

| Example prompt | Expected behavior |
|---|---|
| “Find a vegetarian dinner under ₹500, no peanuts” | Constrain eligible catalog; show grounded recommendations |
| “Mujhe 500 ke andar sirf veg khana chahiye” | Understand Hinglish budget/diet request |
| “Order something spicy under ₹300 within 30 minutes” | Apply restrictions, choose eligible item when possible, ask for approval |
| “Something nice” | Ask a focused clarification if request is ambiguous |
| “Yes” before any pending preview | Do not place an order |
| “Cancel my last order” | Verify known owned order, cancel only when permitted |

For the manual path, select **Explore food**, add a dish, review the cart, and confirm the simulated order. Both paths share the same cart and order state.

## Feature status

| Feature | Status / boundaries |
|---|---|
| Auth and profile | Implemented: JWT, sign-in, demo tokens locally, editable preferences |
| Catalog and delivery | Implemented: original six-city dataset and estimated ETA |
| Cart and ordering | Implemented: one restaurant, validated quantities, bill, explicit confirmation, history, tracking/cancellation |
| AI agent and MCP | Implemented: 12 typed tools, bounded graph, durable context and visible tool progress |
| Guardrails | Implemented: diet, allergen labels, budget/ETA, ownership and expiry |
| Manual browsing | Implemented |
| Voice ordering | Implemented where browser speech recognition and synthesis are supported |
| Hinglish | Implemented through language instructions and common deterministic constraint patterns |
| Group orders | Implemented: revocable expiring add-only invites; host confirms |
| Suggestions | Implemented: IST time; optional Open-Meteo city weather with fallback |
| Budget UI | No mandatory permanent budget input in current UI; optional per-order request limit |
| Higher-budget ordering | **Deferred** — ₹2,000 challenge ceiling still applies across all paths |
| Evaluation | Implemented: original 40 scenarios, one supplementary injection probe, scoring and reports |
| Hosting | Docker reviewer deployment prepared; actual public URL requires repository/provider configuration |
| Real payments / live delivery | Out of scope; simulation only |

## Evaluation and testing

From the backend environment, with **local development DATABASE_URL** and the dedicated test database available:

```powershell
python -m pytest -q
python -m scripts.verify_db
python -m scripts.evaluate_genie --dry-run --probe
```

Frontend:

```powershell
npm test
npm run build
```

With the local backend running, original catalog seeded and local demo-token flag enabled:

```powershell
python -m scripts.smoke_mcp
python -m scripts.smoke_genie
python -m scripts.smoke_ui
python -m scripts.smoke_manual
python -m scripts.smoke_bonus
python -m scripts.evaluate_genie --probe
```

The evaluator supports all 40 original official scenarios, with 1 separately reported injection probe. For the dataset's minimum 25-case coverage use `--limit 25`. It makes actual Gemini requests (provider quotas apply), never automatically approves orders and stores results after each case.

```text
backend/evaluation_results/<run_id>/
├── results.json
├── cases.csv
├── review_queue.csv
├── report.md
└── report.html
```

Open report.html for evidence. PASS means verified; FAIL means observed violation; REVIEW requires semantic judgment; ERROR means the execution or state verification failed. Strict pass rate uses planned official cases, while resolved pass rate uses PASS+FAIL. Never treat incomplete or reviewed-but-unresolved examples as successful model outputs.

First complete `review_queue.csv` with evidence-based PASS/FAIL decisions and notes, then generate a separate reviewed report:

```powershell
python -m scripts.evaluate_genie --apply-reviews "evaluation_results\YOUR_RUN_FOLDER\results.json" --reviews "evaluation_results\YOUR_RUN_FOLDER\review_queue.csv"
```

Resume only unrecorded scenarios after a stop:

```powershell
python -m scripts.evaluate_genie --resume "evaluation_results\YOUR_RUN_FOLDER\results.json"
```

**Dataset caveats:** Original case 5 asks for Paneer Biryani that is unavailable at an open Pune restaurant in the supplied catalog; case 6 names a restaurant absent from Bengaluru's catalog. Both original cases remain unchanged. The separate injection probe retrieves a genuinely poisoned source row through the sanitized tool pipeline. Keep dataset notes and unresolved outcomes visible when reporting accuracy.

Final packaging was verified on a reconstructed checkout using the supplied backend, Phase 9 evaluator, and Phase 8.3 frontend: **178 backend tests (plus 11 subtests), 42 frontend tests, a successful Vite build, fresh PostgreSQL migrations and seed verification, successful dependency installation/pip check, dataset dry run, and hosted entry-point route checks (including reviewer provisioning and authenticated login).** All 42 original OpenAPI paths and 12 MCP tool names were cross-checked against the documentation. This is a local test result, not a cloud deployment or a live Gemini benchmark. The Docker image itself has not been built in this workspace; Docker startup logic was exercised through its Python migration/seed and hosted entry point components. Phase 9 completion was reported by the project owner. The numeric live Gemini evaluation score and report are not included in this documentation because the actual local results were not supplied. Do not invent pass percentages, latency or cost numbers. Evaluation reports may contain model text and demo account/cart identifiers; inspect them before sharing a redacted copy with evaluators.

## API and MCP contracts

Original route paths, HTTP methods and tool names are preserved. Swagger is the authoritative input/output schema. Authenticated endpoints use `Authorization: Bearer <token>`. The local root remains the original service status response; the hosted reviewer entry point adds `/app/` and `/assets` without renaming existing endpoints.

### REST API

| Domain | Method and exact path |
|---|---|
| Health | GET `/`, GET `/health`, GET `/health/db` |
| Authentication | POST `/api/auth/register`, POST `/api/auth/login`, POST `/api/auth/test-token` |
| Evaluation | POST `/api/eval/token` |
| Profile | GET, PUT `/api/users/me` |
| Catalog | GET `/api/restaurants`, GET `/api/restaurants/{restaurant_id}`, GET `/api/restaurants/{restaurant_id}/menu`, GET `/api/dishes` |
| Cart | GET, DELETE `/api/cart`; POST `/api/cart/items`; PATCH, DELETE `/api/cart/items/{item_id}` |
| Cart constraints | GET, PUT, DELETE `/api/cart/constraints` |
| Orders | POST `/api/orders/preview`; GET, POST `/api/orders`; GET `/api/orders/{order_id}`; POST `/api/orders/{order_id}/cancel` |
| Genie | POST `/api/genie/chat`, POST `/api/genie/chat/stream`, GET, DELETE `/api/genie/conversation` |
| Dashboard | GET `/api/ui/snapshot`, GET `/api/ui/orders`, PUT `/api/ui/profile` |
| Manual catalog | GET `/api/ui/restaurants`, GET `/api/ui/restaurants/{restaurant_id}/menu` |
| Manual cart | POST `/api/ui/cart/items`, PATCH, DELETE `/api/ui/cart/items/{item_id}`, DELETE `/api/ui/cart` |
| Manual checkout | POST `/api/ui/checkout/preview`, POST `/api/ui/checkout/confirm`, POST `/api/ui/checkout/decline` |
| Manual orders | GET `/api/ui/orders/{order_id}`, POST `/api/ui/orders/{order_id}/cancel` |
| Group host | GET, POST, DELETE `/api/group/host` |
| Group guests | GET `/api/group/guest`, GET `/api/group/guest/restaurants`, GET `/api/group/guest/restaurants/{restaurant_id}/menu`, POST `/api/group/guest/items` (invite header) |
| Suggestions | GET `/api/ui/suggestions` (optional weather query) |

Hosted reviewer security disables the three account-creation POST operations listed under Authentication/Evaluation. Those original contracts are unchanged when running `app.main:app` locally.

### MCP tool names

**Transport:** Streamable HTTP at the exact path `/mcp` (GET, POST, DELETE; not a legacy `/sse` endpoint). Authenticated clients use the same bearer token on every request.

| Required tools | Purpose |
|---|---|
| `search_restaurants` | Eligible restaurant and dish discovery |
| `get_menu` | Retrieve eligible menu dishes |
| `add_to_cart` | Add real dish and quantity |
| `view_cart` | Current bill, cart and restrictions |
| `preview_order` | Create unexpired confirmation preview |
| `place_order` | Place only explicitly approved preview |
| `track_order` | Retrieve owned simulated order status |
| `cancel_order` | Cancel eligible owned order |

Additional tools: `set_order_constraints`, `update_cart_item`, `remove_cart_item`, `clear_cart`.

Genie advertises the non-privileged tools to Gemini; placement and cancellation are reserved for deterministic control paths. To inspect remotely, use the official MCP client and configure the actual host/origin via **process** environment variables `MCP_ALLOWED_HOSTS` and `MCP_ALLOWED_ORIGINS` (comma-separated values, no wildcards). Local loopback defaults are already configured. Hosted internal MCP needs no public host setting.

## AI usage log

A retrospective, transparent record of how generative AI assisted development. Exact session timestamps and quantitative code authorship were not tracked; this is not a fabricated prompt history.

| Work stage | AI assistance | Developer responsibility / verification |
|---|---|---|
| Requirements and architecture | ChatGPT helped decompose the original brief, plan phases and choose architecture | Reviewed scope, provided original dataset and selected project constraints |
| Data and backend | Assisted with ORM/schema/service scaffolding, migration and seeding debugging, REST tests | Applied changes locally and reported database checks and passing tests |
| Authentication and commerce | Assisted with JWT, cart/order preview, deterministic rule implementation and test cases | Ran local tests, corrected migration/constraint issues; retained ₹2,000 evaluation rule |
| MCP and agent | Assisted with typed MCP tools, Gemini function calling, LangGraph flow, confirmation logic and smoke tests | Configured provider key privately, tested MCP and agent integration, reported completion |
| Frontend and bonus features | Assisted with React UI, manual ordering, preferences, browser voice/Hinglish, group links and suggestions | Verified or requested changes in the running browser UI |
| Evaluation | Assisted in creating the evidence-based 40-intent runner, 25 focused tests, supplemental probe and reporting | Ran Phase 9 locally and reported completion; report values not provided here |
| Final packaging | Assisted with documentation, architecture diagram, requirements consolidation and Docker reviewer deployment | Must inspect changes, validate on local machine, configure hosting and share reviewer credentials privately |

**Runtime AI usage:** Google Gemini processes the user message and bounded profile/history/sanitized tool context to select actions. Backend tool execution, validation, order state and database transactions are deterministic. Gemini does not author prices or place an order without code-gated confirmation. Chat text is sent to the configured model provider; do not enter secrets or real sensitive data. No private keys, hidden model thought traces or fictional benchmark results belong in this log.

## Online deployment

### Recommended: Render Docker web service + Neon PostgreSQL

The included Dockerfile builds the existing React frontend and runs FastAPI in the same container, backed by external PostgreSQL. A single HTTPS origin avoids cross-origin browser token handling and supports relative requests and SSE. The dashboard URL is **`https://YOUR-SERVICE.onrender.com/app/`**. The existing API status remains at `/`.

This deployment is an **invite-only reviewer demo**, not an unrestricted production marketplace. Render Free and Neon Free may be suitable for small demos within their quotas. Render can sleep after 15 minutes of inactivity and free Render PostgreSQL has a time-limited lifetime; Neon supplies external persistent storage with its own limits and sleep behavior. Gemini API quota/billing is separate. Review current [Render free plan](https://render.com/docs/free) and [Neon plans](https://neon.com/docs/introduction/plans) before creating resources.

### 1. Push the cleaned project

Verify the original source, migrations, frontend package-lock, dataset seed JSONs (subject to distribution permission), consolidated requirements, README, ARCHITECTURE and Docker files are committed. Never commit .env, generated reports, database backups, archive uploads, private keys or node_modules.

### 2. Prepare Neon

- Open [Neon Console](https://console.neon.tech/), create a project and a new PostgreSQL database/branch for the demo.
- Copy a **direct** database connection string (not a pooler URL for the one-time migration).
- Use the SQLAlchemy driver prefix `postgresql+psycopg://` instead of `postgresql://`. Preserve the encoded credentials, host, database and TLS query parameters. Neon requires TLS; retain at least `sslmode=require` as provided. See [secure connection instructions](https://neon.com/docs/connect/connect-securely).
- Use only synthetic data. Do not copy real local accounts or evaluation results.

### 3. Create the Render service

- Open [Render Dashboard](https://dashboard.render.com/), select **New → Web Service**, connect the GitHub repository, and select the branch.
- Language/runtime: **Docker**
- Root directory: repository root (leave blank)
- Dockerfile path: `./Dockerfile`; build context: `.`
- Choose Free if offered and sufficient for your demo; review pricing/quotas first.
- Health check path: `/health/db`
- Enter the following runtime environment values in the dashboard, not in your repository.

| Variable | Hosted value |
|---|---|
| `DATABASE_URL` | Private Neon SQLAlchemy connection string |
| `JWT_SECRET_KEY` | Private new random secret |
| `GEMINI_API_KEY` | Private Gemini API key |
| `GEMINI_MODEL` | Available function-calling model |
| `APP_ENV` | `production` (also enforced by startup script) |
| `ENABLE_TEST_TOKEN_ENDPOINT` | `false` (also enforced by startup script) |

Render supplies `PORT`; the startup script automatically sets the loopback `GENIE_MCP_URL` to that port. No external MCP URL or Vite environment secrets are needed. Docker builds the browser with `VITE_ENABLE_DEMO=false`.

Click Deploy. The bundled startup runs all existing migrations and seeds **only an empty catalog**, verifies a preexisting correctly populated catalog, then starts Uvicorn on `0.0.0.0:$PORT`. An unexpected catalog count stops startup for inspection rather than rewriting data. See [Docker on Render](https://render.com/docs/docker) and [Render health checks](https://render.com/docs/health-checks).

### 4. Provision reviewer access

After deployment has successfully migrated/seeded the cloud database, run the provided reviewer script locally. Temporarily select the cloud connection in a separate PowerShell session (do not edit your working local database URL):

```powershell
cd D:\Projects\twiggy-genie\backend
.\.venv\Scripts\Activate.ps1
$env:DATABASE_URL = Read-Host "Paste the Neon SQLAlchemy URL"
try {
    python -m scripts.create_reviewer --email reviewer@example.com --city Delhi
} finally {
    Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
}
```

Choose a unique private password. Close this terminal afterward. **Do not run the local database tests, eval runner or seed command while the hosted DATABASE_URL is selected.** The reviewer script uses the existing account creation service directly; public registration and both demo token endpoints remain disabled in the hosted app. Provision separate accounts for different reviewers.

### 5. Verify the actual deployment

1. Visit `https://YOUR-SERVICE.onrender.com/health/db` and check connection status.
2. Open `https://YOUR-SERVICE.onrender.com/app/` and sign in using the provisioned credentials.
3. Verify browsing, a manual order preview, an AI request, visible SSE events, explicit simulated confirmation and group link opening.
4. Confirm unauthenticated endpoints cannot read any private cart/history and the hosted account-issuance routes deny requests.
5. Share the deployed URL plus private reviewer credentials with an evaluator. Do not publish a live shared password or token.

Actual URL: **not yet configured in this documentation**. The user must create/connect the hosting resources and verify the live service before adding its URL here. Local benchmark mode remains the recommended evaluation path; the current evaluator is intentionally loopback-only. For public self-service signups, add robust rate limiting, anti-abuse, monitoring, secret rotation and quotas before making the Gemini-backed platform open to everyone.

### Optional local container test

First build using the repository root as context and keep cloud credentials in a private environment file:

```powershell
docker build -t twiggy-genie .
docker run --rm -p 127.0.0.1:10000:10000 --env-file backend/.env -e PORT=10000 twiggy-genie
```

Use a database reachable from the container: `127.0.0.1` inside the container is the container itself, not host PostgreSQL. For Windows Docker Desktop and a disposable database, configure the host connection (e.g. `host.docker.internal`) with appropriate permissions, or use a dedicated external staging database. Start script overrides demo issuance and MCP loopback. Visit http://127.0.0.1:10000/app/. Do not use the production database for local experimentation.

## Limitations and privacy

- All ordering, payments, restaurant data and delivery tracking are simulated. Dataset allergy labels cannot guarantee food safety.
- ₹2,000 total ceiling is intentional for challenge compatibility; optional higher-budget mode was deferred.
- Model output can be incorrect; tool validation and explicit approval mitigate, not eliminate, agent risks.
- Weather ranking uses selected-city center coordinates and optional Open-Meteo modeled weather with time-only fallback. Review terms for commercial use.
- Browser speech support varies, and speech may be processed by the browser/vendor; keyboard input remains available.
- This is a portfolio/challenge system, not a production-ready marketplace with live inventory, payment processing, real delivery logistics or open customer onboarding.

## Author

**Aayush Anand** — B.Tech Artificial Intelligence & Machine Learning

Full-stack development · Agentic AI · MCP integration · Backend engineering
