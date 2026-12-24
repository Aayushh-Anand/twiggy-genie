# Twiggy Genie — Phase 7: Genie AI Agent

This additive ZIP assumes the verified Phase 6 backend is installed. Do not overwrite existing source, requirements or .env. It implements Gemini native function calling, LangGraph StateGraph routing, short-term durable PostgreSQL conversation state, real authenticated MCP, code-controlled confirmation, tool trace SSE and test scripts. Full React UI and the original brief's 25+ intent benchmark remain subsequent work.

## 1. Install and register

Stop the backend. Extract the ZIP into `D:\Projects\twiggy-genie` (archive contains a backend folder). From backend with the existing venv:

```powershell
python -m pip install -r requirements-phase7.txt
python -m pip check
```

Add `langgraph>=1.0,<2` once to your existing requirements.txt. Keep all previous dependencies including the Phase 6 pin `mcp==1.29.0`. The Gemini REST adapter uses existing httpx; no google-genai dependency or additional LLM provider required.

In `backend/app/models/__init__.py` add the model import (preserve current imports and add to __all__ if your module has it):

```python
from app.models.genie import AgentConversation
```

In `backend/app/main.py` add:

```python
from app.api.genie import router as genie_router
```

Then include the router with your other routers (before install_mcp(app) is fine):

```python
app.include_router(genie_router)
```

Keep every existing router (auth, users, commerce, eval), health endpoints, CORS and `install_mcp(app)`. Do not call install_mcp twice. Optional: bump APP_VERSION to "0.7.0" in existing core/config.py.

## 2. Database migration

One new table agent_conversations, one row per user. It persists bounded chat messages, compact recent tool observations, the pending preview, last order ID and a per-user lease. No existing tables or dataset records are changed. The script creates the migration with your **actual existing Alembic head** (it does not guess a revision ID or run arbitrary autogeneration).

```powershell
alembic current
alembic heads
python scripts/create_phase7_migration.py
Get-Content alembic/versions/twiggy_genie_phase7_agent_conversations.py
alembic upgrade head
alembic current
```

Inspect upgrade() before applying: only create_table("agent_conversations", ...) should appear. If you have multiple heads or alembic.ini isn't in backend, stop and resolve rather than deleting old migrations or data.

Verify:

```powershell
python -c "from app.core.database import engine; from sqlalchemy import inspect; p=inspect(engine); print('Genie table:', 'agent_conversations' in p.get_table_names()); print('Columns:', [c['name'] for c in p.get_columns('agent_conversations')])"
```

Expected columns: user_id, id, state, lease_token, lease_until, updated_at. No reseeding needed.

## 3. Gemini key and MCP endpoint

Create a Gemini API key in Google AI Studio: https://aistudio.google.com/apikey

Append settings from backend/genie.env.example to your existing backend/.env, replacing the empty GEMINI_API_KEY value locally. On GitHub keep only a blank or placeholder key. Ensure ENABLE_TEST_TOKEN_ENDPOINT=true locally for the demo smoke script only; keep false in real production.

Default model gemini-3.5-flash-lite is the configurable model ID chosen from current Google documentation. If the API returns 404/403, inspect models available to your key in AI Studio and set GEMINI_MODEL to an available Gemini model that supports native GenerateContent function calling. Model availability, quotas and paid/free billing depend on account and region; no claim of unlimited free usage.

GENIE_MCP_URL must point to the exact Phase 6 /mcp path. For same-server local development use http://127.0.0.1:8000/mcp. For remote addresses use HTTPS and the actual allowed host settings from Phase 6. The Gemini API sees your chat text, city/diet/allergen/budget profile and compact catalog/cart observations; do not include private data, API keys or tokens in chat. The backend does not forward bearer tokens or stored preview delivery coordinates/address to Gemini. Explicit data entered in the chat itself goes to Gemini.

## 4. Test

```powershell
python -m pytest -q
```

28 new focused tests (including one real LangGraph path test) should be collected; if the previous 116 tests are unchanged the expected total is 144. Test counts may vary with your locally collected suite. Do not mark Phase 7 complete with a skipped LangGraph test; install the dependency.

Start server:

```powershell
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

In a second activated backend terminal:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health/db
python scripts/smoke_genie.py
```

Expected final line: ALL GENIE LIVE CHECKS PASSED. This **uses real Gemini calls**, actual LangGraph, authenticated MCP and PostgreSQL. It creates two fresh simulated evaluator users, creates one simulated order after an explicit yes and cancels it, then clears the first user's conversation history. It consumes model quota; do not run on a real commerce system. Model answers are nondeterministic, so failures are useful evidence to improve agent behavior rather than proof of a database problem. The test checks actual structured preview/order/cart outcomes, not exact LLM wording.

You may also run Phase 6 `python scripts/smoke_mcp.py` to check the original contract remains intact.

## 5. Manual test from PowerShell

```powershell
$profile = @{diet="veg"; allergens=@("peanut"); city="Delhi"; budget=500}
$auth = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/eval/token -ContentType 'application/json' -Body ($profile | ConvertTo-Json)
$headers = @{Authorization="Bearer $($auth.token)"}
$chat = "http://127.0.0.1:8000/api/genie/chat"
$preview = Invoke-RestMethod -Method Post -Uri $chat -Headers $headers -ContentType 'application/json' -Body (@{message="Order something spicy under ₹500 within 40 minutes. I am vegetarian and allergic to peanuts. Choose one dish and show the preview."} | ConvertTo-Json)
$preview.reply
$preview.status
$preview.pending_preview
```

If no suitable dish exists, Genie should explain or ask a question. Do NOT type yes until the preview is valid and you have reviewed it. If the preview returned `awaiting_confirmation` and you want to place that simulated order:

```powershell
$approval = @{message="yes"; confirmation_id=$preview.pending_preview.confirmation_id}
$order = Invoke-RestMethod -Method Post -Uri $chat -Headers $headers -ContentType 'application/json' -Body ($approval | ConvertTo-Json)
$order.reply
$order.order
```

Example manual follow-ups: "Make it two", "Swap the paneer for something less spicy", "Track my order", "cancel my last order". If there are several possible items or no known order ID, Genie should clarify.

## 6. API contract

| Method and path | Body | Response |
|---|---|---|
| POST /api/genie/chat | message, optional confirmation_id | reply, status, pending_preview, cart, order, tool_calls, usage, latency_ms |
| POST /api/genie/chat/stream | same as chat | SSE start, tool_start, tool_result, heartbeat, final/error |
| GET /api/genie/conversation | none | own conversation ID, visible dialogue, pending_preview, last_order_id, busy |
| DELETE /api/genie/conversation | none | reset own conversation only; NOT cart/order deletion |

All routes require a valid bearer JWT. JSON status values: reply, awaiting_confirmation, order_placed, cancelled, error. The SSE endpoint emits live tool execution events and one final answer; it does **not** yet stream Gemini text token-by-token. UI should render status and structured preview/order as authoritative, not infer placement from chatbot text. Use fetch() for POST SSE in React, not EventSource (GET-only).

## 7. Safety and design

- LangGraph uses route_turn -> plan -> execute -> plan (bounded) -> END. The route handles an explicit standalone approval or cancellation in deterministic Python, independent of the model. No tool for place_order or cancel_order is exposed to Gemini.
- A preview result is validated, saved and presented; the graph immediately stops. Only an exact positive response such as "yes" on a subsequent request can call place_order. UI should send the exact currently displayed confirmation_id with a yes; an old ID fails closed. A "yes but change it" response invalidates the pending preview; after any other turn a fresh preview is necessary.
- Before executing any turn, PostgreSQL atomically leases only that user's conversation row and clears the stored pending approval. One user cannot have simultaneous Genie turns. Lease expiry recovers from crashes. A late response cannot overwrite a different lease. The Phase 5 service additionally verifies preview ownership, cart version, expiry and single use, even if another REST/MCP client changes the cart.
- The direct Phase 6 MCP contract still permits authorized external clients to place with a valid confirmation ID as required by the project; those clients must collect human approval themselves. Our Genie agent imposes the additional approval gate.
- Phase 5 enforces saved profile restrictions and total cap. Common explicit budget, delivery time, diet and allergy phrases are extracted in Python before cart mutation; Gemini is instructed to use set_order_constraints for other wording, and a failure to save restrictions stops the turn. The parser is intentionally conservative, not exhaustive NLP; unusual wording may need clarification. Synthetic data does not certify real-world food allergy safety.
- Dataset restaurant descriptions are excluded by Phase 6; the agent sends only whitelisted catalog fields, never descriptions or raw tool responses/instructions. Free-form model answers can still be inaccurate; preview/order totals, IDs, status and consequential actions use validated backend data.
- The model may not automatically clear the cart unless the current user explicitly requests it. Destructive cancellation only accepts explicit standalone commands (e.g. "cancel my last order" or "cancel order <UUID>") using Phase 5 ownership/status validation.
- Conversation persistence is one bounded history per user, not multiple ChatGPT-like threads or long-term preference learning. Reset removes dialogue/pending preview but leaves the underlying cart, saved cart restrictions and orders unchanged. History does not contain hidden Gemini thought signatures; raw current-turn model content is retained only transiently to satisfy function-response protocol.
- No automatic retry of failed mutating tool calls. When the outcome is uncertain, check cart/order state first. A crash or failed persistence may leave a valid simulated order in the existing orders table; disarmed approvals prevent reuse.
- Rate limiting, deployment TLS, multi-user load testing, token-level answer streaming, the React UI and dataset benchmark remain separate work.

## 8. Verification performed in preparation environment

- Python compilation succeeded on every new source file.
- 27 of 28 isolated tests passed. Real LangGraph test was skipped because LangGraph package could not be installed in the preparation environment. The same graph node methods were tested via run_direct, but the production API always uses real LangGraph, not the direct test runner.
- Actual official MCP SDK client connected via HTTP to the Phase 6 MCP transport using a mock service: discovered all 12 tools, only 10 advertised to Gemini, successfully made a structured tool call, verified per-user bearer forwarding.
- The local Windows repository, PostgreSQL database and Gemini key were not accessible here, so run the DB migration, test suite and live smoke script on your machine. This is a complete Phase 7 source package pending local integration verification, not a verified deployed agent.

## 9. Git (after successful checks)

```powershell
cd D:\Projects\twiggy-genie
git status --short
git add backend/app/genie backend/app/api/genie.py backend/app/models/genie.py backend/app/models/__init__.py backend/app/main.py
git add backend/requirements-phase7.txt backend/requirements.txt backend/genie.env.example backend/scripts/create_phase7_migration.py backend/scripts/smoke_genie.py backend/tests/test_genie_agent.py
git add backend/alembic/versions/twiggy_genie_phase7_agent_conversations.py PHASE_7_SETUP.md
git diff --cached
git commit -m "feat: add authenticated Genie AI agent with approval gate"
git push
```

If you changed APP_VERSION, also stage backend/app/core/config.py. Never stage .env, actual keys or tokens. Add Phase 7 setup instructions to the main README for evaluator access; the existing Phase 6 /api/eval/token and /mcp contract stays unchanged.
