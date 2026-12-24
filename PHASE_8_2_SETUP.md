# Twiggy Genie — Phase 8.2 bonus features

Install **after Phase 8.1** (manual ordering and editable preferences). This patch keeps the agreed **₹2,000 per-order cap including delivery** for the challenge/evaluation. A higher production budget is a separate future enhancement: it requires coordinated changes to the profile/cart/order constraints, database check constraint, MCP schemas, agent guard, UI and tests. Do not change the frontend limit alone.

## What is included

- Voice dictation with English (India) or Hindi/Hinglish recognition, and explicit playback of assistant responses. Recognition populates the input field; it never sends a message or confirms an order automatically. Text input remains available.
- Hinglish/Hindi prompt behavior and conservative deterministic rules for common explicit diet, budget, ETA, spice and allergen phrases, plus standalone approval and cancellation. Unsupported/ambiguous allergen statements should be clarified. Full speech and dialect understanding depends on the browser and Gemini.
- Group link: one revocable invite per host, expires in two hours. Friends on separate browsers/devices at the same reachable app URL can browse eligible dishes and add to the host's existing cart. The link is a capability secret (not a host JWT); its hash is stored. A guest cannot place an order, cancel, read the host's address/profile/history, or edit saved preferences. Host may edit the cart; guest adds invalidate pending approval. The group link closes after host placement, profile save, revocation or rotation. No participant-level billing or real payments; one restaurant and the same budget apply.
- Time-of-day recommendations, plus optional current modeled city weather from Open-Meteo. The backend sends only fixed city-centre coordinates; no street address or private GPS. Time/weather ranking runs over real eligible catalog dishes, excludes items over remaining budget, and never orders automatically. Weather lookup is optional, caches successful data for ten minutes, and falls back to time-only if unavailable. The noncommercial forecast API is suitable for this portfolio demo; review provider terms for commercial deployment.

## 1. Merge into existing project

Extract the ZIP and copy/merge the directories into `D:\Projects\twiggy-genie`. Keep your current Vite proxy, backend settings, dataset, database and earlier routes. These files are new or replaced:
 
```text
backend/app/api/group.py              new
backend/app/api/context.py            new
backend/app/api/ui_manual.py          updated from Phase 8.1 (revokes group on profile save)
backend/app/models/group.py           new
backend/app/services/context_suggestions.py  new
backend/app/genie/guard.py            updated
backend/app/genie/prompt.py           updated
backend/scripts/create_phase82_migration.py  new
backend/scripts/smoke_bonus.py        new
backend/tests/test_bonus_rules.py     new
frontend/src/App.jsx                 updated
frontend/src/api.js                  updated
frontend/src/domain.js               updated
frontend/src/manual.jsx              updated
frontend/src/bonus.jsx               new
frontend/src/bonus_domain.js         new
frontend/src/bonus.css               new
frontend/tests/bonus.test.js         new
```

No new Python or npm packages are required beyond Phase 8.1.

## 2. Register model and routers

In existing `backend/app/models/__init__.py`, add:

```python
from app.models.group import GroupInvite
```

If an explicit `__all__` exists, add `"GroupInvite"` to it; keep all other imports and names.

In existing `backend/app/main.py`, add:

```python
from app.api.group import router as group_router
from app.api.context import router as context_router
```

Register alongside prior routers (before the MCP mount, if applicable):

```python
app.include_router(group_router)
app.include_router(context_router)
```

Do not remove the `ui_manual_router`, Phase 8 `ui_router`, existing auth, evaluation, Genie, or MCP registrations.

## 3. Add the group-invite table — one additive migration

Stop the running backend. From an activated backend virtual environment:

```powershell
cd D:\Projects\twiggy-genie\backend
python -m scripts.create_phase82_migration
alembic upgrade head
alembic current
```

This follows the actual current Alembic head and creates only `group_invites` (no deletes or changes to existing tables). No reseeding required. If your migration history has multiple heads the generator stops, rather than guessing. Back up your local database before migrating.

Verify the table (without displaying invitation secrets):

```powershell
python -c "from sqlalchemy import inspect; from app.core.database import engine; print('Group table exists:', inspect(engine).has_table('group_invites'))"
```

## 4. Start backend and frontend

Backend (terminal 1):
```powershell
python -m pytest -q
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Frontend (terminal 2):
```powershell
cd D:\Projects\twiggy-genie\frontend
npm test
npm run build
npm run dev
```

Expect 38 frontend tests (30 previous plus 8 new). Hard-refresh at http://127.0.0.1:5173. No environment settings or API keys are added, and the working Vite proxy remains unchanged.

## 5. Live integration verification

Backend (terminal 3) with local demo-token endpoint enabled:
```powershell
cd D:\Projects\twiggy-genie\backend
python -m scripts.smoke_bonus
```

The script creates two temporary simulated accounts and ONE simulated order, with no Gemini calls or weather requests. It verifies scoped guest links, token rotation, guest redaction and authority, version conflicts, cart sharing, stale preview rejection, host-only placement, automatic group closure, preference invalidation and contextual suggestions. Expected: `ALL PHASE 8.2 LIVE BONUS CHECKS PASSED`.

### Manual browser tests

Voice/Hinglish:
1. In Genie chat, select Hindi / Hinglish and click the microphone. Grant permission. Say “500 ke andar sirf veg, bina moongfali, 30 minute mein.” Review and edit the transcript.
2. Send the request; ask explicitly for a preview if ordering. Verify diet, exclusions, budget and ETA. Click Listen on a reply to read it aloud.
3. Try “haan order kar do” with no preview: it must not place any order. Once a current preview exists, deliberately confirm. Dictation never sends text automatically.
4. If browser recognition is unsupported, use keyboard input. Chrome/Edge commonly support recognition on localhost/HTTPS; support depends on device, permissions, browser, recognition engine and installed voices. Audio may be processed by the browser vendor; do not dictate real addresses or secrets in the demo.

Group:
1. Sign in normally, choose Group order → Create group link → copy.
2. Open the link in an incognito window (same computer for localhost). The guest page opens directly without a host JWT or login.
3. Browse, add one eligible dish. Confirm it appears in the host cart after the poll (up to 5 seconds).
4. Host reviews the cart; guest adds another dish. The old preview becomes invalid. Check that guest cannot order. Close the group link, review a fresh preview, then confirm on the host side.
5. Test replacing/revoking a link; the previous link must reject access. Test cart's one-restaurant restriction and budget.
6. When deployed to a common reachable HTTPS URL, friends can open the same link on their devices. A localhost link cannot reach a friend's computer; do not expose the Vite development server to the public internet. No split payment or participant names/individual ownership in this MVP.

Context suggestions:
1. Explore food → For you/time-of-day picks. Check prices and data from catalog.
2. Click Use weather to explicitly fetch city weather. If unavailable, the UI must say so and show time-based suggestions.
3. Change saved preferences in the profile; confirm new recommendations and expired group link reflect them.

## Verification performed

- 38 frontend tests passed.
- Vite production build succeeded.
- Nine new pure backend tests passed; Python files compiled.
- Live PostgreSQL migration, group workflows, browser voice permission/recognition and real weather API calls are **not** verified in this workspace. Run locally before Phase 9.
- References: [MDN SpeechRecognition](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition), [MDN SpeechSynthesis](https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesis), [Open-Meteo forecast API documentation](https://open-meteo.com/en/docs).
