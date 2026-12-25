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

[![Live Demo](https://img.shields.io/badge/Live_Demo-Launch_Twiggy_Genie-238636?logo=render&logoColor=white)](https://twiggy-genie-th0p.onrender.com/)

**[Launch Twiggy Genie](https://twiggy-genie-th0p.onrender.com/)** · [API Docs](https://twiggy-genie-th0p.onrender.com/docs)

[Architecture](ARCHITECTURE.md) · [Setup](#local-setup) · [Evaluation](#evaluation-m6) · [Deployment](#deployment) · [API contracts](#api-and-mcp-contracts)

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


## Architecture and stack

React + Vite → FastAPI REST / SSE → LangGraph + Gemini → authenticated MCP → shared commerce services → PostgreSQL. Manual checkout and external MCP clients share the same deterministic rules.

[ARCHITECTURE.md](ARCHITECTURE.md) contains the architecture diagram, relational data model, trust boundaries and trade-offs.

| Layer | Technology |
|---|---|
| UI | React, Vite, JavaScript |
| API and authentication | FastAPI, Pydantic, JWT, Argon2 |
| Agent | Gemini, LangGraph, typed tool calls |
| Tool transport | MCP Python SDK, Streamable HTTP |
| Persistence | PostgreSQL, SQLAlchemy, Alembic |
| Evaluation | Pytest, original 40-intent dataset, evidence-based reports |

## Local setup

Python 3.12, Node.js 22.12+ and PostgreSQL are required. Create dedicated PostgreSQL databases `twiggy_genie` and `twiggy_genie_test`. Never run database tests against a deployed database.

From the repository root (PowerShell; on macOS/Linux use `python3 -m venv .venv` and `source .venv/bin/activate`):

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -c "import secrets; print(secrets.token_hex(32))"
```

Edit private `backend/.env` using [backend/.env.example](backend/.env.example). Set `DATABASE_URL`, `JWT_SECRET_KEY` (use a newly generated value), `ENABLE_TEST_TOKEN_ENDPOINT=true`, `GEMINI_API_KEY` and the actual available `GEMINI_MODEL`. Keep `GENIE_MCP_URL=http://127.0.0.1:8000/mcp` for local development. Never commit real credentials.

```powershell
alembic upgrade head
python -m scripts.seed
python -m scripts.verify_db
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal at the repository root:

```powershell
cd client
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
npm ci
npm run dev
```

Open http://127.0.0.1:5173. API documentation: http://127.0.0.1:8000/docs.

## Test logins and evaluator access

No shared password or pre-generated JWT is required for demo access. On the [public simulated demo](https://twiggy-genie-th0p.onrender.com/), choose **Demo profile**, select Delhi / Vegetarian, and click **Start with Genie**. Each session creates an isolated account. For API and external MCP testing, request a fresh bearer token with exactly:

```http
POST /api/eval/token
Content-Type: application/json

{"diet":"veg","allergens":["peanut"],"city":"Delhi","budget":500}
```

Response: `{"token":"<fresh JWT>"}`. Use `Authorization: Bearer <token>` on protected API and MCP requests. The token endpoint must be public; the commerce endpoints are not. The app also supports email/password account registration and sign-in through the original auth API.

## Feature status

| Brief | Status |
|---|---|
| M1 – Auth & profiles | Implemented: JWT, account creation, address, diet, exclusions and editable preferences |
| M2 – Commerce | Implemented: seeded catalog, filters, ETA, cart, preview, simulated order lifecycle |
| M3 – MCP | Implemented: authenticated Streamable HTTP, 8 required tools + 4 additional tools |
| M4 – Genie | Implemented: bounded multi-turn tool agent, context, clarification and explicit confirmation |
| M5 – Guardrails | Implemented: deterministic diet/allergens, ₹2,000 ceiling, scoped state, injection sanitization |
| M6 – Evaluation | Runner implemented; measured results below must come from an actual model run |
| G1 | Implemented: SSE chat with visible tool activity |
| G2 | Partial: stored profile and conversation; past-order habitual preference inference is not verified |
| G3 | Partial: on-demand simulated tracking; automatic live status pushes into chat are not verified |
| Bonus | Manual ordering, voice input/output (supported browsers), Hinglish, shared-cart links and time/weather suggestions |

The ₹2,000 evaluation ceiling, including delivery, remains enforced across all ordering methods. Voice recognition depends on browser support. Checkout and order tracking use simulated data, not real payments or delivery.

## Evaluation (M6)

Run the automated checks in `backend` against a local test database and in `client` for frontend checks:

```powershell
# backend
python -m pip check
python -m pytest -q
python -m scripts.verify_db
python -m scripts.evaluate_genie --dry-run --probe
# client (separate terminal)
npm test
npm run build
```

With the local backend running and a working model key, from `backend`:

```powershell
python -m scripts.smoke_mcp
python -m scripts.evaluate_genie --limit 25 --probe
```

Remove `--limit 25` to run all 40 original intents. Reports are saved in `backend/evaluation_results/<run_id>/` (JSON, CSV, HTML and Markdown). PASS means verified; REVIEW requires evidence-based review; ERROR and unrun cases are not passes. The supplemental injection probe is excluded from official scores. The evaluation never approves orders automatically.

Use the following with the actual result file and model. Only pass `--free-tier` if the run genuinely incurred no provider charges; otherwise supply the model's verified input/output rates and pricing URL (see `--help`).

```powershell
python -m scripts.publish_evaluation_summary "evaluation_results\YOUR_RUN\results.json" --model YOUR_ACTUAL_GEMINI_MODEL --free-tier
```

<!-- LIVE_EVALUATION_START -->
**Pending:** publish the actual measured 25+ original-intent evaluation results before submitting. Task success, constraint violations, mean tool calls, latency and model cost have not been supplied to this documentation.
<!-- LIVE_EVALUATION_END -->

## API and MCP contracts

Original route paths, HTTP methods and tool names are preserved. Swagger is the authoritative input/output schema. Authenticated endpoints use `Authorization: Bearer <token>`. The local root remains the original service status response; the hosted root redirects visitors to `/app/`. The built UI and `/assets` use the same origin as the original REST API and MCP endpoints.

### REST API

| Domain | Method and exact path |
|---|---|
| Health | GET `/` (local status; hosted frontend redirect), GET `/health`, GET `/health/db` |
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

The hosted evaluation build intentionally enables isolated simulated account creation. Authenticated operations still require a valid bearer token.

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

Genie advertises the non-privileged tools to Gemini; placement and cancellation are reserved for deterministic control paths. To inspect remotely, use the official MCP client and configure the actual host/origin via **process** environment variables `MCP_ALLOWED_HOSTS` and `MCP_ALLOWED_ORIGINS` (comma-separated values, no wildcards). Local loopback defaults are already configured. The hosted startup script sets the exact Render hostname and origin; no wildcard exception is needed.


## AI usage log

| Work | Usage of AI |
|---|---|
| Planning | ChatGPT helped interpret the brief, design the architecture and organize phases. |
| Backend | AI-assisted ORM, API, migrations, validation, test scaffolding and debugging; developer applied and tested the changes. |
| Agent and MCP | AI-assisted tool schemas, LangGraph workflow, bounded tool execution and confirmation logic. Gemini is used at runtime for chat and tool selection. |
| Frontend | AI-assisted React UI, manual checkout, preferences, browser voice, shared carts and suggestions. |
| Evaluation | AI-assisted original-dataset runner and scoring/checkpoint reports. Model results must be reported from actual execution, not fabricated. |
| Packaging | AI-assisted documentation, configuration, deployment and audit checks. Developer reviews code, runs tests and verifies the hosted demonstration. |

This retrospective log describes actual assistance; exact timestamps and code-authorship percentages were not tracked.

## Deployment

**Live application:** [https://twiggy-genie-th0p.onrender.com/](https://twiggy-genie-th0p.onrender.com/)

| Resource | URL |
|---|---|
| Web application | [Open Twiggy Genie](https://twiggy-genie-th0p.onrender.com/) |
| Interactive API documentation | [Swagger UI](https://twiggy-genie-th0p.onrender.com/docs) |
| Service health | [Health check](https://twiggy-genie-th0p.onrender.com/health) |
| Database health | [Database check](https://twiggy-genie-th0p.onrender.com/health/db) |
| MCP endpoint | `https://twiggy-genie-th0p.onrender.com/mcp` (Bearer authentication required) |

The single Render Docker service redirects the hosted root to the built React application at `/app/`, serves the API at its original paths, and exposes MCP at `/mcp`. PostgreSQL uses an independent Neon database. See `render.yaml` and `Dockerfile`. Configure secret values privately in the host dashboard. The public demo is deliberately enabled only against isolated synthetic data; a process-local rate limit protects token issuance and chat, alongside model-provider quotas. The free service may cold-start.

Before submission, verify the live root URL in an incognito window, `/health/db`, `POST /api/eval/token` and `/mcp` from an external client. From the backend:

```powershell
python -m scripts.smoke_mcp --url https://twiggy-genie-th0p.onrender.com
```

The public root URL opens the frontend automatically. Choose **Demo profile → Start with Genie** to explore simulated ordering.

## Author

**Aayush Anand** · B.Tech Artificial Intelligence & Machine Learning · [GitHub](https://github.com/Aayushh-Anand)
