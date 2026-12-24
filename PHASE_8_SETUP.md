# Twiggy Genie — Phase 8: React frontend and backend integration

This is an additive Phase 8 patch for the **completed Phase 7** repository. It contains a complete React/Vite dashboard, one new FastAPI router, and a standalone live smoke test. Existing authentication, commerce, database, MCP and Genie implementations remain unchanged.

## 1. Merge into your project

Extract the ZIP and copy the contents of its `backend` and `frontend` directories into your `D:\Projects\twiggy-genie` repository. Do not replace the entire backend. If you already have a frontend scaffold, compare and merge the files in this package into it.

```text
twiggy-genie/
├── backend/
│   ├── app/
│   │   └── api/
│   │       └── ui.py                 # New dashboard router
│   └── scripts/
│       └── smoke_ui.py               # New live test
└── frontend/
    ├── .env.example
    ├── .gitignore
    ├── index.html
    ├── package.json
    ├── package-lock.json
    ├── vite.config.js
    ├── public/assets/paneer-hero.png
    ├── src/
    │   ├── main.jsx
    │   ├── App.jsx
    │   ├── Auth.jsx
    │   ├── auth.js
    │   ├── api.js
    │   ├── domain.js
    │   ├── components.jsx
    │   └── style.css
    └── tests/
        ├── domain.test.js
        └── sse.test.js
```

In your **existing** `backend/app/main.py`, add this alongside other router imports:

```python
from app.api.ui import router as ui_router
```

Then register it after creating `app`, alongside your other routes and before the existing MCP installation (if applicable):

```python
app.include_router(ui_router)
```

Keep all existing router registrations, lifespans, health checks, MCP mount, settings, and Genie route. No new Python dependencies, migration, or seeding are required.

## 2. Backend setup (PowerShell, terminal 1)

In the existing backend `.env`, set `ENABLE_TEST_TOKEN_ENDPOINT=true` for the **local simulated demo** only. Keep your Phase 7 Gemini, JWT and database settings as they are. Do not commit `.env` or real credentials. The app version may optionally be updated to `0.8.0`.

```powershell
cd D:\Projects\twiggy-genie\backend
.\.venv\Scripts\Activate.ps1
python -m pytest -q
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

If your virtual environment is at a different location, use your existing activation command. Confirm `http://127.0.0.1:8000/health/db` returns connected and check `http://127.0.0.1:8000/docs` for the Dashboard tag.

## 3. Frontend setup (PowerShell, terminal 2)

Node.js 20.19+ or 22+ recommended.

```powershell
cd D:\Projects\twiggy-genie\frontend
# If you do not already have a .env file:
Copy-Item .env.example .env
npm ci
npm test
npm run build
npm run dev
```

Open **http://localhost:5173**. Vite proxies the relative API routes to your local backend, so you do not need to put your Gemini key, database URL or JWT signing secret in the frontend. The included `.env.example` only contains non-secret configuration. Never expose secrets using `VITE_*` variables.

## 4. Functionality

- Demo profile (city, dietary preference, budget, and allergen exclusions) uses the existing `/api/eval/token` endpoint. Each demo profile creates a fresh simulated account.
- Existing account: paste a backend-issued bearer token. If the OpenAPI document advertises a compatible standard login endpoint, the UI also offers credential sign-in using its schema (no new auth implementation). The exact Phase 3 login route was not available for live verification. Existing user profiles are displayed, not edited by this patch.
- Authenticated Genie chat with persisted history and new-chat/reset.
- SSE tool progress; final assistant text appears when the server emits its final event (not fabricated token-by-token streaming).
- Restaurant/menu results from MCP, selectable dish cards, cart panel, version-safe quantity edits, removal and clear.
- Backend-calculated prices, delivery fee, ETA, diet/allergen preferences, cart budget.
- An explicit server-issued order-preview confirmation card. The browser checks expiry, matching cart ID, version and total, and sends the exact confirmation ID with the approval. The existing Phase 7 backend remains the final authority.
- Simulated order history, progress, track and cancel, with status polling for active orders. No real payments, restaurant dispatch or delivery.
- Responsive sidebar, chat, mobile cart drawer and preferences.
- The hero food image is illustrative, not a photo of a particular dataset restaurant.

## 5. API architecture

```text
Browser / React
    │
    ├── /api/genie/chat/stream ── Phase 7 orchestration ── Gemini
    │                                │
    │                                └── authenticated MCP → commerce
    ├── /api/genie/conversation ── PostgreSQL conversation state
    ├── /api/eval/token ── existing authentication (local demo)
    └── /api/ui/* ── existing service layer ── PostgreSQL
```

New authenticated routes:

| Method | Path | Purpose |
|---|---|---|
| GET | /api/ui/snapshot | Saved profile, cart, last 30 orders |
| GET | /api/ui/orders | Last 30 orders and current simulated status |
| PATCH | /api/ui/cart/items/{item_id} | Quantity 1–20 + expected cart version |
| DELETE | /api/ui/cart/items/{item_id}?expected_version=N | Remove owned cart item |
| DELETE | /api/ui/cart?expected_version=N | Clear own cart |

Manual changes acquire the same per-user Genie conversation lease, invalidate pending preview and stale tool observations, and enforce cart version under the existing database lock. The new router cannot place an order.

## 6. Live tests (PowerShell, terminal 3)

Leave the backend running; ensure the demo-token endpoint is enabled, the database is seeded, and Phase 6 MCP is mounted.

```powershell
cd D:\Projects\twiggy-genie\backend
.\.venv\Scripts\Activate.ps1
python -m scripts.smoke_ui
```

This verifies authentication, health, isolated users, MCP-to-dashboard cart synchronization, quantity, validation, stale version conflict, ownership, removal, clear and order history. It creates two fresh evaluation users and does not place any orders or invoke Gemini. It is designed to run on your seeded environment; it was not run against your local database by the assistant.

### Browser acceptance test

1. Start a Delhi demo profile with Vegetarian, ₹500 budget, peanut exclusion.
2. Select “Match my preferences”. Confirm tool activity and real matching dishes. Expand Tool activity.
3. Choose a dish or ask “Find a suitable dish under ₹400 including delivery, add one, and preview. Do not place.”
4. Check cart line, total, preview, expiry timer and delivery estimate. Nothing should be placed yet.
5. Increase or decrease quantity within the budget using the cart. Confirm the old preview disappears. Typing “yes” must not place anything without a current preview.
6. Request a fresh preview, click Confirm simulated order, and confirm cart clears and the order appears on My orders.
7. Use Track; cancel an eligible order before it moves beyond the permitted cancellation states. Later states may reject cancellation.
8. Refresh the page. Session and persisted chat should restore if the JWT is valid.
9. Start a new chat; existing cart/orders should be retained.
10. Open the viewport at mobile width and verify all navigation and the cart drawer. Sign out and verify another profile cannot see the first user's cart/history.

## 7. What to do before deployment

This phase provides the local UI integration; deployment is separate. For a public/non-demo deployment, set `ENABLE_TEST_TOKEN_ENDPOINT=false` on the backend and build with `VITE_ENABLE_DEMO=false`. Use your normal production auth, HTTPS and a same-origin reverse proxy for the API routes. SSE requires proxy streaming without response buffering. Do not expose the Vite dev/preview server publicly. The demo does not implement refresh tokens, signup, editable saved profile, real payments or a restaurant admin experience.

## Phase 8 completion checklist

- Existing backend tests all pass.
- Database health is connected.
- New live smoke script prints ALL PHASE 8 LIVE UI CHECKS PASSED.
- All frontend tests pass and production build succeeds.
- Manual browser checklist passes, including stale approval and order ownership.

Only after these pass, mark Phase 8 completed and move to Phase 9: end-to-end evaluation and quality measurement using the dataset's evaluation scenarios.
