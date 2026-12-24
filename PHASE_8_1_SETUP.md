# Twiggy Genie — Phase 8.1: Editable profile and manual ordering

Install this additive patch after the working Phase 8 frontend. It gives you two workflows in the same account:
- Genie chat with MCP tool calls.
- Explore food → choose restaurant/menu → add manually → review → confirm simulated order.

## Merge files

Extract and copy the package's `backend` and `frontend` contents into your existing `D:\Projects\twiggy-genie` repository. Do not replace the full folders.

New files:
- backend/app/api/ui_manual.py
- backend/scripts/smoke_manual.py
- frontend/src/manual.jsx
- frontend/src/manual.css
- frontend/tests/manual.test.js

Replace the following Phase 8 frontend files with the included versions:
- frontend/src/App.jsx
- frontend/src/Auth.jsx
- frontend/src/api.js
- frontend/src/components.jsx

Your working `vite.config.js`, `.env`, `package.json`, lockfile, `domain.js`, `style.css`, existing tests, database, and other routes stay unchanged. The patch also fixes the previously misleading token 404 error message. No new Python or Node dependencies or database migration/reseeding are required.

## Register the router

Add to the existing backend/app/main.py imports:

```python
from app.api.ui_manual import router as ui_manual_router
```

Register alongside the existing routers (before the existing MCP mount if applicable):

```python
app.include_router(ui_manual_router)
```

Keep the Phase 8 `ui_router`, Phase 7 Genie router, Evaluation router, and MCP server installed. Do not duplicate the existing imports or registrations.

## Restart and verify

Backend, terminal 1:

```powershell
cd D:\Projects\twiggy-genie\backend
.\.venv\Scripts\Activate.ps1
python -m pytest -q
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Frontend, terminal 2:

```powershell
cd D:\Projects\twiggy-genie\frontend
npm test
npm run build
npm run dev
```

The original 22 frontend tests plus 8 new tests should pass. Open http://127.0.0.1:5173 and hard-refresh with Ctrl+Shift+R.

## How it works

Preferences lets you change city (one of the six seeded cities), delivery address, diet, all seven supported allergen exclusions, and default budget (1–2000 INR including delivery). Saves occur on the authenticated user, not a newly created account. Saving resets the conversation and per-order constraints to remove old conflicting preferences. If the existing cart has items, the UI explicitly asks you to approve clearing it before saving. Existing orders remain intact. An edited location is simulated using city-center coordinates, not geocoded street-level delivery. Allergen data is synthetic and not a real-world food safety guarantee.

Explore food shows eligible open restaurants from your saved city and searchable, paginated menus. Dish results reflect the current effective dietary, allergen, budget, spice, and delivery constraints. Select Add to cart without invoking the LLM. Only one restaurant may be in a cart; clear the old cart before switching. Review order opens a checkout dialog with backend prices, address, expiry and simulated ETA. Confirm performs the existing commerce service's full validation and order placement directly. The same order history and cart are visible in Genie. Manual Track and Cancel do not call Gemini.

All writes use the existing conversation lease and/or commerce transaction locks. Changes disarm the pending approval and version checks reject stale carts. Confirm requires a current server-persisted approval ID plus exact cart version, then Phase 5 independently verifies ownership, expiry, one-time use, recalculated price, and all other constraints. No real payments, no outside restaurant integration, no actual dispatch.

### Added endpoints (Dashboard / Manual ordering)

| Method | Path | Purpose |
| --- | --- | --- |
| PUT | /api/ui/profile | Edit authenticated saved preferences |
| GET | /api/ui/restaurants | Filtered catalog |
| GET | /api/ui/restaurants/{restaurant_id}/menu | Menu |
| POST | /api/ui/cart/items | Manual add |
| POST | /api/ui/checkout/preview | Explicit review |
| POST | /api/ui/checkout/confirm | Explicit simulated order |
| POST | /api/ui/checkout/decline | Disarm confirmation |
| GET | /api/ui/orders/{order_id} | Track owned order |
| POST | /api/ui/orders/{order_id}/cancel | Cancel eligible owned order |

Existing UI snapshot, cart edit, removal, clear and order list routes remain unchanged.

## Live integration test (terminal 3)

Keep the local backend running, with seeded data and the demo-token endpoint enabled. This test creates two fresh demo accounts and one **simulated** order, tracks and cancels it; it does not call Gemini or incur LLM charges.

```powershell
cd D:\Projects\twiggy-genie\backend
.\.venv\Scripts\Activate.ps1
python -m scripts.smoke_manual
```

Expected final line: `ALL PHASE 8.1 LIVE MANUAL ORDERING CHECKS PASSED`.

Manual browser checks:
1. Preferences → change Jain to Vegetarian (or Any), edit allergens, budget and city/address → Save preferences. Confirm the change; refresh page to verify persistence. Verify previous orders are still present.
2. Explore food → search or filter → View menu → Add to cart. Try quantity changes and removal.
3. Review order → confirm only after reviewing the displayed total and address. Try Not now: no order should be placed.
4. Review again, close the checkout dialog, edit the cart, and verify the old approval was invalidated. Review a fresh preview, then Confirm simulated order.
5. My orders → Track → Cancel when eligible, verify status. Check that Genie sees the same cart and history.
6. With a nonempty cart, change preferences: the explicit clearing dialog must appear. Decline first to retain the cart. Then approve to update preferences and clear the cart. Ensure old orders still exist.
7. Verify mobile navigation, checkout and the cart drawer.

Verification performed in assistant workspace: all 30 frontend tests passed; Vite production build passed; new Python files compile. The Windows PostgreSQL service and browser were unavailable in this workspace; run the two final live checks locally before Phase 9.
