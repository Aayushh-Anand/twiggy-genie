# Twiggy Genie — Phase 6 MCP Server

This additive patch is for the verified Phase 5 backend. It does not replace existing source files, migrations, .env, or database records. It includes 8 mandatory tools and 4 optional cart/constraint helpers.

## Install

1. Stop the running FastAPI server.
2. Extract the ZIP contents into the root of your existing `D:\Projects\twiggy-genie` repository (the archive contains a `backend` folder). Keep your existing files.
3. From the backend folder in the existing activated .venv:

```powershell
python -m pip install -r requirements-phase6.txt
python -m pip check
```

Add `mcp==1.29.0` once to your existing requirements.txt (keep all previous dependencies). Do not overwrite it with requirements-phase6.txt. The tested SDK version is 1.29.0; the SDK transport, typed schemas, and Python client use its v1 API.

## Register the server

In existing backend/app/main.py, add:

```python
from app.api.eval import router as eval_router
from app.mcp.server import install_mcp
```

After the last existing `app.include_router(...)` add:

```python
app.include_router(eval_router)
install_mcp(app)
```

Do not remove auth/users/commerce router registration, CORS, or existing health routes. The MCP installation wraps the existing app lifespan and mounts an exact `/mcp` route. Each startup gets a new stateless MCP session manager.

Optional: set APP_VERSION to "0.6.0" in your existing config.py. No database migration or reseeding is needed.

## Evaluation tokens

For local/development testing, set in backend/.env:

```dotenv
ENABLE_TEST_TOKEN_ENDPOINT=true
```

Do not expose the actual .env / signing secret on GitHub. Keep the public .env.example's flag false by default and JWT key as a clearly non-secret placeholder. The endpoint generates fresh simulated user accounts and is deliberately disabled unless the flag is enabled. Enable only on a disposable local/evaluation environment with fake data, simulated payments only. Use managed secret and HTTPS for remote deployments. Do not expose this token-minting endpoint in production; a deployed evaluation demo also needs rate limits and periodic cleanup of test users/orders.

Example:

```powershell
$profile = @{
    diet = "veg"
    allergens = @("peanut", "egg")
    city = "Delhi"
    budget = 500
}
$result = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/eval/token" -Method Post -ContentType "application/json" -Body ($profile | ConvertTo-Json)
$env:TWIGGY_TOKEN = $result.token
```

Token authorizes only its own account. The endpoint accepts the required diet values veg/jain/eggetarian/nonveg and also egg/any for compatibility. It maps eggetarian to the existing Phase 5 egg profile. City-only profiles get synthetic city-center coordinates and a clearly simulated delivery address; real profiles retain their own location. Seven supported allergen labels are based on the dataset: gluten, tree_nut, soy, egg, peanut, dairy, shellfish (known aliases are normalized). Unknown labels are rejected rather than silently claiming protection. This is a dataset-based simulation, not real-world certification of safe food or cross-contamination.

## Tests

First run existing and new automated tests:

```powershell
python -m pytest -q
```

If the previous 105 tests remain unchanged and collected, 11 new standalone MCP transport tests yield 116 tests. All must pass. The new tests use the official SDK transport and a fake service; they do not exercise your PostgreSQL data.

Start server:

```powershell
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

In a second activated PowerShell terminal from backend:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health/db
python scripts/smoke_mcp.py
```

Expected final line: `ALL MCP LIVE CHECKS PASSED`. This creates two fresh evaluation users, then one simulated order which is cancelled. Do not run against production or existing real customer accounts. It checks all 8 mandatory tools through the Python MCP client plus persistence of constraints, rejection of invalid/stale/foreign/reused confirmation IDs, quantity and budget limits, and cart/order ownership.

The prior Phase 5 tests cover actual service-level checks, including expired confirmation IDs and dietary/allergen/ETA restrictions. Do not reset the database if a test fails: share the precise traceback or failed smoke step and investigate.

## Optional: MCP Inspector

With Node.js available, run on your own computer:

```powershell
npx @modelcontextprotocol/inspector
```

Select Streamable HTTP, MCP URL `http://127.0.0.1:8000/mcp`, and set Authorization: Bearer YOUR_EVAL_TOKEN in the Inspector's header/auth configuration. Use its Tools tab. Never put the token in a public README or commit it.

## MCP contract

| Name | Key arguments | Result |
| --- | --- | --- |
| search_restaurants | city, cuisine, query, dish_query, diet, max_price, max_spice, max_eta_minutes, exclude_allergens, limit, offset | restaurants + matching_dishes |
| get_menu | restaurant_id, same dish filters, limit, offset | restaurant + dishes |
| add_to_cart | dish_id, quantity (1–20) | cart |
| view_cart | none | cart |
| preview_order | optional budget, max_eta_minutes | preview + confirmation_id + expires_at |
| place_order | confirmation_id (UUID) | simulated order |
| track_order | order_id (UUID) | order status |
| cancel_order | order_id (UUID) | cancelled order |
| set_order_constraints | diet, exclude_allergens, budget, max_spice, max_eta_minutes | persisted requested and effective constraints |
| update_cart_item | item_id (UUID), quantity | updated cart |
| remove_cart_item | item_id (UUID) | updated cart |
| clear_cart | none | empty cart |

The four extra tools support agent editing and persist request-level restrictions before cart mutation. Use search filters only for discovery; use set_order_constraints to persist request limits. It merges monotonically; conflicting diet changes are rejected, tighter restrictions persist until checkout or an explicit existing REST workflow resets them. The existing Phase 5 user profile cannot be weakened by MCP. Closed restaurants are excluded by default. Each tool returns a structured JSON object and text compatibility representation; errors are MCP tool errors. Inputs do not accept user_id, arbitrary totals, or SQL. The SDK validates schemas and Pydantic validates types/UUIDs; the services enforce ownership and business invariants.

The confirmation ID is mandatory but is not proof of a real human's approval. The external assistant must ask and wait for an explicit yes; Phase 7+ Genie agent/UI should implement that separate approval gate. Phase 5 checkout enforces expiration, reuse, cart versions and revalidation. Payment is simulated.

## Remote configuration

This runs on Streamable HTTP at /mcp, not the legacy /sse transport. The SDK's stateless JSON HTTP mode requires a Bearer token on every request. TLS and an explicit Host allowlist are necessary for remote deployment. Configure actual process environment variables (not just a .env entry):

```powershell
$env:MCP_ALLOWED_HOSTS="api.example.com"
$env:MCP_ALLOWED_ORIGINS="https://your-trusted-client.example.com"
```

Use the actual domains; these are illustrative. Default only localhost/127.0.0.1/[::1]. Clients such as the Python MCP SDK do not need browser CORS or OAuth discovery for pre-issued tokens. This is bearer JWT authentication per the assignment, not a full OAuth authorization server. Some OAuth-only clients will require further integration. Never allow wildcard hosts/origins just to bypass security errors.

## Git

Inspect diff, ensure .env and generated caches are not staged, then add relevant explicit paths. At repo root:

```powershell
git status --short
git add backend/app/mcp backend/app/api/eval.py backend/app/main.py backend/requirements-phase6.txt backend/requirements.txt backend/scripts/smoke_mcp.py backend/tests/test_mcp_transport.py PHASE_6_SETUP.md
git diff --cached
git commit -m "feat: expose authenticated MCP commerce tools"
git push
```

If you changed the config version, also stage backend/app/core/config.py. Do not push until all local tests and live smoke test pass.

## Verification of this delivered patch

The isolated transport suite passed 11/11 tests in the preparation environment under Python 3.12 and MCP SDK 1.29.0. A real HTTP Python MCP client also initialized, discovered all 12 tools, and called search_restaurants with structured output against an isolated mock adapter. The complete Phase 5 repository and PostgreSQL server were not accessible in that environment, so the actual database-backed bridge and evaluator endpoint must be verified on your machine using the regression suite and live smoke script.
