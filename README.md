# Cricket Sphere — Complete Project (Main Module + All Add-ons)

Plain HTML + CSS + JavaScript frontend, Python + FastAPI backend,
SQL as main database (SQLite locally, Postgres later via `DATABASE_URL`),
local file storage for player photos (`uploads/`, path only in SQL).

Locked plan: `../files/Cricket-Academy-Final-Plan.md`

## Quick start — step by step (local)

### Step 1 — Go into the project folder
```bash
cd cricket-academy-website/code
# (if you downloaded the zip, unzip it first, then cd into the `code` folder inside it)
```

### Step 2 — Check Python
You need Python 3.11 or newer.
```bash
python3 --version
```

### Step 3 — Create a virtual environment (first time only)
```bash
python3 -m venv .venv
```

### Step 4 — Activate it
```bash
# macOS / Linux:
source .venv/bin/activate
# Windows (PowerShell):
# .venv\Scripts\Activate.ps1
```

### Step 5 — Install the libraries
```bash
pip install -r requirements.txt
```
This installs FastAPI, Uvicorn, SQLAlchemy, Pydantic, PyJWT, python-multipart and fpdf2 (for PDF reports).

### Step 6 — Create the demo database
```bash
python -m backend.seed
```
This deletes `academy.db` if it exists and recreates it with 2 academies, 22 players, 5 completed matches, 1 scheduled match, 1 injured player, notes, fitness tests, a rehab case, attendance, an announcement, 2 trials and a calendar event. Run it again any time to reset the demo data.

### Step 7 — Start the server
```bash
uvicorn backend.main:app --reload --port 8000
```
Or in one step (does steps 3–7 for you, reusing the venv if it exists):
```bash
bash run.sh
```

### Step 8 — Open it in your browser
- App: http://127.0.0.1:8000
- API docs (try every endpoint here): http://127.0.0.1:8000/docs

### Step 9 — Log in with a demo account
The first screen is the landing page: login, **Create Academy**, or
Player/Parent signup with an invite code. Use `coach@demo.local / coach123`
(Academy Head), `player@demo.local / player123` (player, own profile only),
or create a brand-new academy with the Create Academy form.

### Step 10 — Try the main flows
1. Home: check squad strength, top players, Best 11. Recent matches now have a Scorecard link; scheduled matches say "No scorecard yet".
2. Players: click a player, see local-canvas graphs (no internet needed), click **Download PDF Report** — it downloads a real PDF now.
3. Matches: Add Match, pick the Playing 11, enter stats, save — player totals update automatically.
4. Staff & Academy tab (Head only): add a manager, generate an invite code for a player, edit academy settings.
5. Compare tab: pick 2 batters, compare side by side.
6. Leaderboards tab: November 2026 top runs / wickets / fielders.
7. Trials tab: Select the trial player, then **Convert to Player**.

### Step 11 — Stop the server
Press `Ctrl + C` in the terminal. To run the tests instead:
```bash
python -m pytest tests/ -v
```

## Design — Sunset Energy (Option 8, locked)

Current design is **Option 8 — Sunset Energy**: warm black, orange
`#ff6b1a` + amber `#ffa62b`, bold sportswear look. (Harshith first picked
Option 7 — Royal Elite from the 8 visual previews, then switched to
Sunset Energy; an Option 1 — Modern Sports Dark — rebuild was started
and then stopped by him, so Sunset Energy stays the design.) The product
name is just "Cricket Sphere" — no style tagline anywhere on the site.
The whole frontend (landing, login, all dashboards, player/match pages)
is the same shell for every role — permissions differ, the look does not.
No CDN anywhere: graphs are local canvas bars, so they work offline and
on second open.

**Bug fixes in this rebuild**
1. **Scorecard:** Scorecard button only for completed matches with stats.
   Scheduled matches (e.g. 5 Dec, 12 Dec) show "No scorecard yet — match
   not played yet". Home recent matches also have a Scorecard link.
2. **Graphs:** no Chart.js / no CDN. `drawBarChart()` in `frontend/app.js`
   draws orange/amber bars on a plain canvas, fully cleared/redrawn each
   time a profile opens; "No matches yet" when history is empty.
3. **PDF:** `downloadPDF()` fetches `/api/players/{id}/report.pdf` with the
   login token and downloads the blob — the old plain `<a href>` got 403
   and an empty page. Without a token the API returns 401.

**New in this rebuild**
- **Landing page** (`/` when logged out): hero, role cards, login,
  Create Academy, and invite-only Player/Parent signup.
- **Create Academy:** `POST /api/auth/create-academy` — academy name +
  head details creates the academy and makes you its Academy Head. This
  is the only way a coach/head account is created from outside.
- **Staff & Academy tab (Academy Head only):** list staff, add coaches/
  managers, change their role, delete them (never yourself, never another
  Head), edit academy name/city/location/contact. Coach cannot change
  academy settings (403, tested). Manager cannot delete players (403,
  tested) and cannot add staff (403, tested).
- **Invite codes:** Head/Coach generates a one-use code for one player
  (`POST /api/invites`, `/?invite=CODE` link). Signup with the code
  (`POST /api/auth/signup-invite`) creates a player/parent account tied
  to that academy + player. No open self-registration as coach/manager.
- **Role dashboards:** same Sunset Energy shell, different tabs/permissions
  enforced server-side too — player/parent see only their own profile,
  stats, matches and no Best 11; manager can enter matches/fitness/
  attendance but not delete players or send match requests.
- Demo player login added: `player@demo.local / player123` (Anil Gowda,
  view-only own profile).

New tests: `tests/test_rebuild.py` (7 tests) — total 26 passed at that point.

## Demo logins

| Login | Password | Role / Academy |
|---|---|---|
| coach@demo.local | coach123 | Academy Head — Rising Stars |
| assistant@demo.local | assistant123 | Assistant Coach — Rising Stars |
| coach2@demo.local | coach123 | Academy Head — City Strikers |
| player@demo.local | player123 | Player — Anil Gowda, Rising Stars (view-only own profile) |

## What is implemented (MVP main module)

- Home dashboard: squad strength by status/role/age group, top 5 batters/bowlers/fielders, recent matches, next match, Best 11 preview, alerts, pending requests
- Players: search + filters, Add Player, profile with stat cards, batting/bowling graphs (local canvas, no Chart.js), match-by-match table, fitness history
- Fitness: update Available/Injured/Recovering/On Leave with reason + expected return; history recorded; injured players blocked from Playing 11 and Best 11 server-side
- Matches: create match, pick Playing 11 from Available only, enter per-player stats; server recalculates all derived stats from `player_match_stats` only — there is no endpoint to edit career totals
- Best 11: `GET /api/best11?age_group=U16` — Available only, form (last 5) weighted highest, role balance 1 keeper / 4 batters / 1 all-rounder / 4 bowlers, then the best remaining player to exactly 11, reason per player, warnings when a role is short
- Search: `GET /api/academies/search`, `GET /api/public/players` — public fields only (phone/address/medical notes stripped)
- Match requests: send, list sent/received, accept/reject/propose date; accept creates a scheduled Match for both academies
- Auth: JWT login, role checks, same-academy edit enforcement; other-academy players are view-only
- Photos: `POST /api/players/{id}/photo` (multipart) saves to `uploads/`, stores only the path in SQL

## Configuration

Copy `.env.example` to `.env` and edit. `DATABASE_URL` defaults to
`sqlite:///./academy.db`. For Postgres:
`DATABASE_URL=postgresql://user:pass@host:5432/academy` — same models, no code change.
`SECRET_KEY` is REQUIRED in production (non-SQLite `DATABASE_URL`, or
the `RENDER` env var set) — the app refuses to start without it. Locally
(SQLite) any long random string in `.env` works.

Uploads: photos/videos go to `uploads/` on local disk by default. On
Render's free tier that disk is **ephemeral — wiped on every redeploy /
spin-down**. To make uploads permanent, set `CLOUDINARY_CLOUD_NAME`,
`CLOUDINARY_API_KEY` and `CLOUDINARY_API_SECRET` (see `.env.example`);
uploads then go to Cloudinary and only the URL is stored in the DB.
See `backend/storage.py`.

## What is implemented — complete build (main module + all add-ons)

**Main module (as before):** Home dashboard, players + profiles + graphs, fitness/injury, match entry with Playing 11, auto-derived stats, Best 11, public search of other academies (private fields stripped), match requests, JWT auth, photo upload.

**MVP add-ons:** coach private notes (own academy only), player comparison, watchlist (other academies, star/remove), PDF report per player (`GET /api/players/{id}/report.pdf`, fpdf2), audit log (`GET /api/audit-log` — match created, fitness updated, attendance, trial converted, request accepted).

**Phase 2 add-ons:** match calendar (`GET /api/calendar` — scheduled matches + practice/trial events + custom events), fitness tests (Yo-Yo / 30m Sprint / Catching, trend in profile), injury rehab tracker (Rest / Physio / Light Nets / Full Fitness, linked to player status), leaderboards / Player of the Month (`GET /api/leaderboards?month=2026-11`), attendance (Practice/Match, missed-3-practices flag in Best 11), video clip upload (`POST /api/players/{id}/video`, mp4/webm/mov, max 20MB, file only), in-app notifications (match accepted, injury, match tomorrow — computed, no WhatsApp/SMS), trials (Applied / Selected / Rejected, one-click convert to Player), announcements (posted by head/assistant, shown on Home flow via the Announcements tab).

**Not built (Phase 3, out of scope):** fees/payments, tournament bracket/points table, full parent login portal.

## Tests

```bash
source .venv/bin/activate
python -m pytest tests/ -v
```

19 tests: 8 original (login, create player, fitness Injured excludes from Best 11, match updates derived stats, injured Playing 11 rejected, public search strips private fields, match-request accept, dashboard) + 11 new in `tests/test_complete.py` (private note, comparison, watchlist, audit log on match creation, attendance + missed-3 flag, fitness-test trend, rehab stage, trial convert, announcement, real PDF, leaderboards/calendar/notifications) + 7 in `tests/test_rebuild.py` (Create Academy signup, staff add/role-change/delete + manager/assistant blocked, invite-only player signup + single-use code, player scoping, academy-settings head-only, PDF requires token, scheduled-match scorecard data + graph history). Total after the 2026-12-01 fix round: **53 passed, 0 failed** — the 26 above + 27 new in `tests/test_fixes.py`, one per issue in the 2026-12-01 test report (XSS Literals, private-data access, SECRET_KEY/DATABASE_URL guards, uploads served, delete cascade, Unicode PDF, Best 11 cap, duplicate Playing 11, delete-button data attributes, counter-proposal, stat validation, email handling, upload validation, leaderboard month, match age group, per-user notification reads, invite used_by, 401 logout, rate limiting, mobile layout, default dates, fitness pre-select, name selects, branding, deprecations). Results: see `TEST_RESULTS.md`.

## Project layout

```
code/
  backend/main.py       FastAPI app, serves frontend + /api (original endpoints untouched)
  backend/complete.py   All add-on endpoints (notes, compare, watchlist, PDF,
                        audit log, calendar, fitness tests, rehab, leaderboards,
                        attendance, video, notifications, trials, announcements)
  backend/models.py     SQLAlchemy models (original + CoachNote, WatchlistItem,
                        AuditLog, Attendance, FitnessTest, RehabRecord,
                        Announcement, TrialPlayer, Notification, CalendarEvent)
  backend/schemas.py    Pydantic schemas (no career-total edit schema, by design)
  backend/database.py   Engine/session, DATABASE_URL
  backend/auth.py       PBKDF2 passwords + JWT, role helpers, failed-login rate limit
  backend/storage.py    Upload storage: local fallback + optional Cloudinary
  backend/fonts/        DejaVu Sans + Noto Sans Kannada (Unicode PDF fonts)
  backend/stats.py      Derived stats + Best 11 logic
  backend/seed.py       Demo data (2 academies, 22 players, 5 matches + add-on seeds)
  frontend/             index.html, styles.css, app.js (tabs: Home, Players,
                        Matches, Best 11, Search, Requests, Fitness, Compare,
                        Watchlist, Calendar, Attendance, Trials, Announcements,
                        Leaderboards, Notifications, Audit Log)
  uploads/              Player photos + video clips (gitignored, path only in SQL)
  tests/test_api.py     Original 8 API tests
  tests/test_complete.py  11 new API tests for the add-ons
  tests/test_fixes.py   Fix-round tests, one per issue in the 2026-12-01 test report
  run.sh, requirements.txt, .env.example, README.md, TEST_RESULTS.md
```

## Deployment — DONE (2026-11-29)

Live: **https://cricket-sphere.onrender.com** — Render free web service
(Python 3.12, `PYTHON_VERSION=3.12.0`) + Neon free Postgres (Singapore).
The live DB has real data (academy "BangloreBoys" was created on the live
site) — **never run `python -m backend.seed` against it**; seed drops all
tables. A redeploy does not wipe Neon data; only Render's local disk
(and therefore local `uploads/`) is ephemeral.

Free-tier notes: the Render web service sleeps after 15 min idle and
takes ~30–60 s to wake on the next visit (automatic). Render free
Postgres expires after 30 days — that is why the live DB is Neon, which
has no time limit. `SECRET_KEY` is set in Render → Environment; the
current value is a weak keyboard-pattern string and should be replaced
with a proper random secret (rotating it logs everyone out once).

## Not done yet (deferred, per Harshith)

Phase 3 (fees/payments, tournament bracket, full parent login portal) is
out of scope for this build.
