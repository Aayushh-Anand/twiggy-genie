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

[Features](#feature-status) · [Architecture](#architecture) · [Technology stack](#technology-stack) · [API contracts](#api-and-mcp-contracts)

</div>

## Overview

Twiggy Genie turns a food request into a verifiable ordering workflow. A user can ask for a meal in natural language, browse restaurants manually, update preferences, create a shared cart link or review a simulated order.

Unlike a chatbot that invents menu items or claims it ordered food, Genie calls authenticated MCP tools backed by a deterministic commerce engine. That engine checks catalog prices, diet, allergens, budgets, delivery estimates, ownership and checkout state before creating an order. The user explicitly approves the displayed preview.

| Dataset | Coverage |
|---|---|
| Restaurants | 120 across Delhi, Mumbai, Bengaluru, Hyderabad, Pune and Chennai |
| Dishes | 3,000 (25 per restaurant) |
| Ordering scope | Synthetic menu and simulated delivery; ₹2,000 maximum total including delivery |

### Screens and capabilities

- AI chat in English, Hindi and Hinglish, with structured tool-call progress.
- Manual restaurant exploration, cart editing, saved diet/allergen/location preferences.
- Explicit order preview and confirmation, tracked order status and eligible cancellation.
- Voice input/output using browser speech APIs where available.
- Group cart links: friends can add dishes, while only the host can confirm an order.
- Time-of-day and optional city-weather suggestions grounded in eligible catalog items.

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

## Repository structure

```text
twiggy-genie/
├── backend/
│   ├── alembic/           # Database migration history
│   ├── app/
│   │   ├── api/           # Auth, catalog, commerce, Genie, UI and groups
│   │   ├── core/          # Settings, database and security
│   │   ├── genie/         # LangGraph orchestration and Gemini integration
│   │   ├── mcp/           # MCP server and tool contracts
│   │   ├── models/        # SQLAlchemy ORM models
│   │   ├── schemas/       # Pydantic models
│   │   ├── services/      # Deterministic commerce logic
│   │   └── main.py        # FastAPI entry point
│   ├── scripts/           # Data management utilities
│   ├── alembic.ini
│   └── requirements.txt   # Consolidated Python dependencies
├── frontend/
│   ├── public/
│   ├── src/
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   └── vite.config.js
├── data/
│   └── twiggy_genie_v1/   # Original seed JSONs
├── docs/
│   ├── architecture.dot  # Editable architecture diagram source
│   └── architecture.png
├── .gitignore
├── ARCHITECTURE.md
└── README.md
```

The structure highlights the main application components and documentation.

## Feature status

| Feature | Status / boundaries |
|---|---|
| Auth and profile | Implemented: JWT authentication, sign-in and editable preferences |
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
| Real payments / live delivery | Out of scope; simulation only |

## API and MCP contracts

The REST API and MCP interfaces share the same authenticated commerce services. Original route paths, HTTP methods and tool names are preserved.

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

Genie advertises non-privileged tools to Gemini; order placement and cancellation are reserved for deterministic control paths.

## AI usage log

ChatGPT assisted development across the following areas.

| Work stage | AI assistance |
|---|---|
| Requirements and architecture | Phase planning, component design and architectural decisions |
| Data and backend | ORM models, schemas, migrations and commerce service scaffolding |
| Authentication and commerce | JWT authentication, cart management, order previews and deterministic business rules |
| MCP and agent | Typed MCP tools, Gemini function calling, LangGraph orchestration and confirmation logic |
| Frontend and bonus features | React interface, manual ordering, preferences, voice, Hinglish, group links and contextual suggestions |
| Documentation | Technical documentation and system architecture diagram |

**Runtime AI usage:** Google Gemini interprets food requests and selects appropriate tool calls. Catalog retrieval, pricing, constraint enforcement, checkout confirmation and order persistence are handled by deterministic backend services.

## Author

**Aayush Anand** — B.Tech Artificial Intelligence & Machine Learning

Full-stack development · Agentic AI · MCP integration · Backend engineering
