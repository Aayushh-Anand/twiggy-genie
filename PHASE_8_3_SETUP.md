# Twiggy Genie — Phase 8.3: Optional per-order budget

Apply after Phase 8.2. Removes the permanent user-facing budget field from demo onboarding and Preferences, the default cart budget card, and the default budget labels on browsing/group pages. The cart still displays subtotal, delivery fee and total. It shows an order-budget summary only when the backend reports a requested order-specific spending target.

The earlier evaluation decision is unchanged: the commerce cap is ₹2,000 including delivery. The existing API requires numeric budgets, so demo creation and profile saves supply the evaluation maximum internally. This is not an unrestricted-order mode. The database, evaluation endpoint, agent guard, MCP contracts, order validation and existing evaluation tests stay unchanged.

## Install

1. Stop the frontend and extract the ZIP. Merge its `frontend` content into `D:\Projects\twiggy-genie\frontend`. Replace these six source files (merge carefully if you already customized them):
   - Auth.jsx
   - App.jsx
   - components.jsx
   - manual.jsx
   - bonus.jsx
   - budget_policy.js (new)
2. Add `frontend/tests/budget_policy.test.js` (new). Keep the other tests.
3. Keep your existing backend, Vite config, .env, database and dependencies. No migration or reseed is required.

Run:

```powershell
cd D:\Projects\twiggy-genie\frontend
npm test
npm run build
npm run dev
```

Hard-refresh the local website (Ctrl+Shift+R).

## Existing profiles

If an account was created earlier with a saved personal budget below the evaluation cap, this patch does not silently change it. Open Preferences and click Save preferences (enabled even when no other changes are needed). The page will explain that the old saved personal limit is removed. The existing confirmation dialog applies: profile save resets the current order's constraints, chat and any group invite; if a cart has items, it asks you to approve clearing it. Existing orders and account remain intact. New demo profiles automatically use the evaluation ceiling internally.

## Manual verification

- Demo login: verify no budget input.
- Preferences: verify city, address, diet and allergen fields, no default budget field.
- Cart: verify subtotal, delivery fee and total only when no per-order target exists.
- Explore food and Group order: no fixed spending-limit display.
- Tell Genie “Mujhe ₹500 ke andar veg food chahiye”; the actual requested order budget should be shown and enforced by the backend. Existing dietary, allergen, cart version and confirmation guardrails remain in effect.
- Try a fresh order without specifying a budget; the UI must not ask for a mandatory personal budget. The evaluation cap is still enforced.

Verified in the assistant workspace: all 42 frontend tests passed (38 prior plus 4 new), and the Vite build succeeded. Live browser and PostgreSQL testing remain local.
