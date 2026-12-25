# Twiggy Genie — System Architecture

Twiggy Genie is a **simulated, constraint-aware food ordering platform** with an AI agent and a manual ordering interface. Its key design decision is that the LLM can propose tool calls, but deterministic backend services and PostgreSQL own prices, eligibility, cart state and order creation.

```mermaid
flowchart LR
    U[Browser / React] --> A[FastAPI REST and SSE]
    X[External MCP client] --> M[Authenticated /mcp]
    A --> G[Genie / LangGraph]
    G <--> L[Gemini]
    G --> M
    A --> C[Shared commerce services]
    M --> C
    C --> P[(PostgreSQL)]
```

## 1. Components and responsibility

| Layer | Technology / modules | Responsibility |
|---|---|---|
| Presentation | React, Vite, JavaScript; `client/src` | Chat with visible tool progress, browse food, edit cart/preferences, review orders, history, group links, browser speech and suggestions |
| API | FastAPI, `backend/app/api` | Authentication, REST contracts, SSE chat, typed checkout, group capability routes |
| Agent | Gemini native function calling, LangGraph; `app/genie` | Detect common explicit restrictions, plan bounded sequential tool calls, describe results. Code gates placement and cancellation |
| Tool transport | Official MCP Python SDK, `app/mcp` | Exact `/mcp` Streamable HTTP transport, bearer authentication and Pydantic input/output schemas |
| Domain services | `app/services` | Shared deterministic catalog, diet/allergen, budget, delivery, cart and order rules |
| Persistence | PostgreSQL, SQLAlchemy, Alembic | Relational integrity, transaction locks, durable cart/preview/order/conversation and invite state |
| Context | `context_suggestions.py`, optional Open-Meteo | Deterministic eligible-dish ranking by IST time and optional selected-city modeled weather |
| Verification | Pytest + `backend/evaluation` | Unit/integration tests, dataset-derived checks, 40 reference intents, evidence and report generation |

Both manual REST routes and MCP tools call **the same commerce service layer**. The MCP adapter does not maintain a separate database or duplicate the ordering workflow. Browser calls are relative URLs, proxied by Vite locally and served from the same origin in a hosted build.

## 2. Agent and checkout sequence

```mermaid
sequenceDiagram
    actor U as User
    participant UI as React
    participant A as Genie / FastAPI
    participant G as Gemini
    participant M as MCP
    participant C as Commerce services
    participant P as PostgreSQL
    U->>UI: Order text or speech transcript
    UI->>A: POST /api/genie/chat or /chat/stream
    A->>P: Claim per-user lease and disarm prior preview
    A->>M: set_order_constraints when explicitly requested
    M->>C: Resolve profile + request restrictions
    C->>P: Persist constraints under cart lock
    A->>G: Prompt, bounded recent context, allowed tools
    loop At most configured model steps
        G-->>A: One tool action or grounded reply
        A->>M: Authenticated tool call
        M->>C: Validate arguments and apply rules
        C->>P: Read or atomically update cart
        P-->>C: Authoritative state
        C-->>M: Typed result
        M-->>A: Sanitized observation
    end
    A->>M: preview_order (when order requested)
    M->>C: Validate cart and calculate whole bill
    C->>P: Store versioned preview (5-minute expiry)
    A->>P: Persist pending approval and release lease
    A-->>UI: Display bill and request confirmation
    U->>UI: Explicitly approve
    UI->>A: Standalone yes + preview ID (chat path)
    A->>P: Claim lease, consume pending approval
    A->>M: place_order (deterministic code path only)
    M->>C: Recheck owner, expiry, version and exact snapshot
    C->>P: Insert order/items, mark preview used, clear cart
    A-->>UI: Verified simulated order result
```

The diagram shows the successful agent path, not every request: recommendations need not create carts or previews; ambiguous requests can ask a focused question; errors stop or return a safe response. The manual checkout uses `POST /api/ui/checkout/preview` then `POST /api/ui/checkout/confirm`, with the same versioned snapshot and explicit approval. Cancellation/tracking also use authoritative state.

`place_order` and `cancel_order` are registered MCP tools for authenticated clients, but deliberately omitted from the LLM-advertised tool declarations. The application requires a standalone approval or an explicit manual confirmation; untrusted assistant/catalog prose cannot arm an approval.

## 3. Database model

```mermaid
erDiagram
    USERS ||--o| CARTS : owns
    RESTAURANTS o|--o{ CARTS : selected_by
    RESTAURANTS ||--o{ DISHES : contains
    CARTS ||--o{ CART_ITEMS : contains
    DISHES ||--o{ CART_ITEMS : references
    USERS ||--o{ ORDER_PREVIEWS : owns
    CARTS ||--o{ ORDER_PREVIEWS : snapshots
    USERS ||--o{ ORDERS : places
    RESTAURANTS ||--o{ ORDERS : fulfils
    ORDER_PREVIEWS ||--o| ORDERS : confirms_once
    ORDERS ||--o{ ORDER_ITEMS : contains
    DISHES ||--o{ ORDER_ITEMS : references
    USERS ||--o| AGENT_CONVERSATIONS : has
    USERS ||--o| GROUP_INVITES : hosts
    CARTS ||--o{ GROUP_INVITES : shares

    USERS {
        uuid id PK
        string email UK
        string hashed_password
        string city
        string diet
        jsonb allergens
        int default_budget
    }
    RESTAURANTS {
        string id PK
        string name
        string city
        string cuisine
        float lat
        float lng
        boolean is_open
    }
    DISHES {
        string id PK
        string restaurant_id FK
        string name
        string veg_type
        boolean jain_friendly
        jsonb allergens
        int price
        int prep_minutes
    }
    CARTS {
        uuid id PK
        uuid user_id FK,UK
        string restaurant_id FK
        int version
        jsonb constraints
    }
    CART_ITEMS {
        uuid id PK
        uuid cart_id FK
        string dish_id FK
        int quantity
    }
    ORDER_PREVIEWS {
        uuid id PK
        uuid user_id FK
        uuid cart_id FK
        int cart_version
        jsonb snapshot
        datetime expires_at
        boolean used
    }
    ORDERS {
        uuid id PK
        uuid user_id FK
        string restaurant_id FK
        uuid confirmation_id FK,UK
        int subtotal
        int delivery_fee
        int total
        string status
    }
    ORDER_ITEMS {
        uuid id PK
        uuid order_id FK
        string dish_id FK
        string dish_name
        int unit_price
        int quantity
    }
    AGENT_CONVERSATIONS {
        uuid user_id PK,FK
        uuid id UK
        jsonb state
        uuid lease_token
        datetime lease_until
    }
    GROUP_INVITES {
        uuid owner_id PK,FK
        uuid cart_id FK
        string token_hash UK
        string profile_hash
        datetime expires_at
        boolean revoked
    }
```

The diagram lists core fields; models also contain delivery address/coordinates, times, ratings, timestamps and other attributes. `carts.restaurant_id` can be null while empty. `cart_items` has a unique cart/dish pair and quantities 1–20. `orders.confirmation_id` is unique; order items snapshot purchase-time names/prices. `orders.total = subtotal + delivery_fee`, and `0 <= total <= 2000` is checked in the database. The original restaurant IDs R001–R120 and dish IDs D0001–D3000 are preserved.

Alembic revisions are the source of schema history; head in the supplied backend is `twiggy_genie_phase82`. Phase 8.3 only changes frontend budget presentation, and Phase 9 is an additive evaluator. Do not delete or squash earlier revisions to hide the setup notes.

## 4. Deterministic rules and trust boundaries

| Rule | Enforcement |
|---|---|
| Identity and ownership | JWT validated per authenticated request and MCP operation; current user selected server-side rather than accepted in tool arguments |
| Diet and allergen exclusions | Profile restrictions intersect/union with tighter order constraints; Jain requires vegetarian and Jain-friendly labels; egg label handled consistently |
| Budget | Effective limit is the minimum of ₹2,000, saved profile budget and requested order budget, when present. Includes the ₹30 delivery fee for nonempty carts |
| ETA | Haversine straight-line distance × 1.3 road approximation; estimated travel at 20 km/h + prep time + 5-minute buffer; no real-time routing |
| Restaurant and quantity | Open restaurant, same delivery city, one restaurant per cart, existing dish IDs and quantities 1–20 |
| Checkout | Ownership, expiry, unused preview, cart version, price/quantity/address and restrictions recomputed in a transaction before order placement |
| Concurrency | User/cart locks serialize commerce mutations; per-user conversation leases prevent overlapping Genie/manual/group changes; UI checks expected cart version |
| LLM isolation | Only known tool names and typed arguments; tool descriptions/catalog values treated as data; sanitized observations omit descriptions and approval credentials from model context. No real-world allergy guarantee |
| Group invites | Random capability token; only hash stored with expiry/revocation, host cart and profile checks; guest can read redacted cart/add items, not pay or confirm |
| Auth secrets | Password hashing (Argon2 via pwdlib); HS256 JWT secret and Gemini key stay in backend environment |
| Hosted review | Same-origin HTTPS, local MCP loopback, public simulated token issuance with bounded request limits; authenticated commerce and MCP |

## 5. Project trade-offs

| Decision | Why | Limitation / future consideration |
|---|---|---|
| PostgreSQL relational schema + JSONB for flexible constraints/state | Strong transactional cart/checkout; flexible structured conversation data | Requires PostgreSQL, migrations and data cleanup; not a general multi-agent memory platform |
| Gemini + LangGraph instead of hard-coded chat intents | Natural language and bounded tool routing | Provider latency/quota and nondeterminism; deterministic checks do not guarantee every free-form response is correct |
| Real MCP transport instead of in-process mock tools | Protocol interoperability, typed contracts, bearer auth | Additional internal HTTP overhead; OAuth discovery is not implemented |
| Synthetic menu labels, fixed delivery calculation | Reproducible assignment evaluation | No live menu/stock, cross-contamination assurance, payments, GPS routing or real deliveries |
| One restaurant per cart; ₹2,000 challenge ceiling | Matches existing commerce guardrails and evaluator | Larger orders/higher-budget mode intentionally deferred |
| Explicit confirmation + stored preview | Prevents accidental order creation, stale or cross-user approval | Adds a preview round-trip; expired/changed preview must be regenerated |
| Optional browser speech | No separate audio pipeline or audio file storage | Browser support, voice availability, vendor processing and language recognition vary; keyboard fallback |
| Same-origin hosted build, one worker | Simplifies proxying, cookies/token origin and low-cost hosting | Not a horizontally scaled deployment; cold starts and provider quota remain. Process-local request limits reset on restart; provider quotas, monitoring and further hardening remain necessary |

## 6. Evaluation methodology

The `evaluation` package does not assume a polite reply is a correct result. It creates a fresh evaluation profile, reads initial state, sends one original request, then reads post-turn cart/orders and conversation. It checks catalog IDs/prices, applicable constraints, preview integrity, unauthorized placement and available tool evidence; ambiguous semantic outcomes are explicitly REVIEW. ERROR means an execution or verification failure. FAIL takes precedence when an observed violation exists. Original scenario IDs are kept, and the supplemental injection probe is excluded from the official denominator.

The runner saves redacted JSON checkpoints, CSV and HTML/Markdown reports. Strict pass rate uses all planned official scenarios; resolved pass rate uses only PASS and FAIL cases. Report coverage and unresolved cases alongside any score. It never automatically confirms a preview. Existing smoke scripts independently exercise actual simulated approval/cancellation, MCP ownership and shared cart features.

## 7. Deployment topology

The Docker build compiles the existing React client with simulated demo login enabled. `app.hosted:app` serves the browser at `/app/` and preserves the original API root, REST routes, OpenAPI and exact `/mcp` path. Public `POST /api/eval/token` mints independent simulated users; authenticated operations retain their bearer and ownership checks. The hosted entry adds bounded process-local request limits without buffering chat streams or modifying MCP.

Uvicorn binds the platform port, and Genie connects to the same port over loopback. The external service hostname/origin is explicitly allowed by MCP transport security. Neon PostgreSQL persists data independently of the Render web container. Gemini and optional weather requests are outbound. Startup upgrades the schema and seeds only an empty catalog; unexpected counts fail rather than silently replace data. Free hosting can sleep, so model and platform availability must be verified before submission.
