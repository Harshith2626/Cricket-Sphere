# Test Results — Cricket Academy MVP (main module)

Date: 2026-11-28. Python 3.12.3, FastAPI 0.115.6, SQLAlchemy 2.0.36.
All commands run from `code/`. No deployment was done.

## 1. Compile

```
python3 -m py_compile backend/*.py tests/test_api.py
PY_COMPILE OK
```

## 2. Install

```
python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
INSTALL EXIT:0
.venv/bin/python -c "import fastapi, sqlalchemy, jwt; print('imports ok', fastapi.__version__)"
imports ok 0.115.6
```

## 3. Seed

```
.venv/bin/python -m backend.seed
Seeded: 2 academies, 22 players, 5 completed matches, 1 scheduled match,
1 injured player, 1 pending match request.
Logins: coach@demo.local / coach123 | assistant@demo.local / assistant123 |
coach2@demo.local / coach123
```

## 4. API tests (pytest) — first run: 6 passed, 2 failed

```
.venv/bin/python -m pytest tests/test_api.py -v
2 failed, 6 passed
FAILED test_fitness_injured_excluded_from_best11 — 422 on fitness POST
FAILED test_public_search_strips_private_fields — 422 on /api/players/public
```

Root causes found and fixed (both were real bugs, not test bugs):

1. **Fitness 422:** `FitnessIn` had a field named `date`, which shadows the
   imported `datetime.date` type in Pydantic v2 annotation resolution, so
   `expected_return_date` was resolved as `None`-only. Fixed by renaming
   the field to `injury_date` in `backend/schemas.py` and `backend/main.py`.
2. **Public search 422:** `/api/players/public` was defined after
   `/api/players/{player_id}`, so FastAPI matched "public" as a player id
   (int parsing error). Fixed by renaming the endpoint to
   `/api/public/players` (frontend `app.js`, tests, README updated).

A third failure then appeared on re-run: the fitness test assumed the U16
Available pool was exactly 11, but `test_create_player` had added a 12th
U16 player, so injuring one batter still left 11. Fixed in the test only:
the created player is now U19, keeping the U16 pool at 11.

## 5. API tests — final run: 8 passed, 0 failed

```
.venv/bin/python -m pytest tests/test_api.py -v
test_login_and_me PASSED
test_create_player PASSED
test_fitness_injured_excluded_from_best11 PASSED
test_match_updates_derived_stats PASSED
test_injured_player_rejected_in_playing11 PASSED
test_public_search_strips_private_fields PASSED
test_match_request_accept_creates_scheduled_match PASSED
test_dashboard PASSED
8 passed, 69 warnings in 4.21s
```

Warnings are non-failing deprecations only (`Query.get()` legacy API,
`datetime.utcnow()`), noted as cleanup, not failures.

What each test proves:

- Login + `/api/auth/me` returns `academy_head`.
- Create player works; new player starts with 0 matches.
- Seeded injured bowler Kiran Das never appears in Best 11; injuring a
  Best-11 batter removes him, Best 11 drops 11 → 10 with a shortfall warning,
  and restoring him brings him back.
- Creating a match with a 50 off 30 balls for a player adds exactly +50 runs,
  +1 match, +1 fifty, and strike rate recomputes as runs/balls×100.
- An injured player in a Playing 11 is rejected with HTTP 400.
- `/api/public/players` returns no `phone` / `parent_phone` / `address` /
  `medical_notes` fields; `/api/academies/search?q=City` finds City Strikers.
- Accepting the seeded pending match request (as coach2) changes it to
  `accepted` and adds one scheduled match.
- Dashboard returns squad totals, 5 top batters, 5 recent matches, Best 11.

## 6. Live server smoke test (uvicorn + curl)

```
.venv/bin/python -m backend.seed
.venv/bin/uvicorn backend.main:app --port 8000
TOKEN_LEN:119
squad: {'total': 12, 'by_status': {'Available': 11, 'Injured': 1,
  'Recovering': 0, 'On Leave': 0}, 'by_role': {'Batter': 5, 'Bowler': 4,
  'All-rounder': 2, 'Wicket-keeper': 1, 'Wicket-keeper Batter': 0}}
top_batters: [{'name': 'Anil Gowda', 'runs': 247, 'batting_avg': 49.4},
  {'name': 'Arjun Shetty', 'runs': 230, 'batting_avg': 57.5}]
recent: 5
next: {'opponent': 'City Strikers Cricket Academy', 'date': '2026-12-05',
  'venue': 'Yelahanka Ground', 'format': 'T20'}
best11: 11  warnings: ['Only 3 bowlers available — 1 player(s) unavailable
  in this age group']
frontend index HTTP:200 size:7923
docs HTTP:200
```

Notes on the live output: Best 11 is 11 players with a correct warning —
only 3 bowlers are Available because Kiran Das is injured, so the 11th
slot is filled from the best remaining Available player and the shortfall
is reported, exactly as the plan requires. `pending: 0` for coach@demo.local
is correct — the seeded request was sent *by* Rising Stars *to* City
Strikers, so it is pending for coach2, not for coach.

After the smoke test the database was re-seeded to the clean demo state.

## 7. Not tested / known limitations

- Frontend was verified only as served (HTTP 200) and by code inspection;
  no browser click-through was run in this VM (no live-browser step in
  this task). The JS calls the same endpoints the pytest suite covers.
- Photo upload endpoint (`POST /api/players/{id}/photo`) is implemented
  but not covered by an automated test.
- `Query.get()` / `utcnow()` deprecation warnings remain; harmless on
  Python 3.12, clean up when moving to SQLAlchemy 2.0 style.
- The 12 add-ons accepted 2026-11-28 (Final Plan §§17–19) were
  deliberately NOT built in this module, per the follow-up instruction:
  the 5 MVP add-ons and all Phase 2 add-ons are a separate follow-up
  after this main module is tested.

---

# Test Results — Complete Build (all add-ons, one build)

Date: 2026-11-28. Python 3.12.3, FastAPI 0.115.6, SQLAlchemy 2.0.36, fpdf2 2.8.3.
All commands run from `code/`. No deployment was done. Old test log above is unchanged.

## 1. Compile

```
python3 -m py_compile backend/*.py tests/*.py
COMPILE OK
```

## 2. Install (new dependency)

```
.venv/bin/pip install -q fpdf2==2.8.3   (added to requirements.txt)
.venv/bin/python -m backend.seed
Seeded: 2 academies, 22 players, 5 completed matches, 1 scheduled match,
1 injured player, 1 pending match request. (+ add-on seeds: 2 coach notes,
3 fitness tests, 1 rehab case, 12 attendance rows, 1 announcement,
2 trials, 1 notification, 1 calendar event)
SEED OK
```

## 3. Full pytest — first run after complete build

```
.venv/bin/python -m pytest tests/ -v
19 passed, 309 warnings in 14.39s
```

Breakdown: 8 original tests in `tests/test_api.py` still pass (unchanged),
11 new tests in `tests/test_complete.py` pass on the first run:
- test_coach_note_is_private — note saved, listed for own academy, absent from public search (no `note`/`phone` fields leaked)
- test_comparison_returns_both_players — both batters returned with stats; different-role pair rejected with 400
- test_watchlist_add_and_list — City Strikers player added, listed, removed
- test_audit_log_records_match_creation — creating a match writes a `match_created` audit row
- test_attendance_and_missed_3_flag — Karthik Rao flagged with exactly 3 missed practices; attendance POST + read-back works; `/api/best11-flags` surfaces the same flag
- test_fitness_test_trend — Anil Gowda Yo-Yo 17.2 -> 18.1, plus a new Catching test POST 201
- test_rehab_stage_update — Kiran Das seeded at Physio; updating to Light Nets sets player status to Recovering
- test_trial_convert_creates_player — Selected trial Aarav Patel converts to a new Player; second convert rejected with 400
- test_announcement_visible_on_dashboard — announcement POST 201, listed afterwards
- test_pdf_report_is_real_pdf — `Content-Type: application/pdf`, bytes start `%PDF`, >500 bytes
- test_leaderboards_and_calendar_and_notifications — Nov 2026 leaderboard non-empty (Anil Gowda top runs 247), calendar has Match/Practice/Trial events, notifications >= 1

Warnings are the same non-failing `Query.get()` / `utcnow()` deprecations as before.

## 4. Live server smoke test (uvicorn + curl)

```
.venv/bin/python -m backend.seed
.venv/bin/uvicorn backend.main:app --port 8000
TOKEN_LEN:119
dashboard squad: 12 (U16), top batter Anil Gowda 247 runs avg 49.4
leaderboards most_runs: Anil Gowda 247 runs, 5 wkts, 5 fielding, 5 matches
calendar: U16 Practice — Nets 2026-12-02, Match vs City Strikers 2026-12-05, Trial: Kabir Singh
compare player1=1 player2=2: Arjun Shetty 230 runs, both players returned
PDF: HTTP 200, 1655 bytes, starts %PDF
frontend / : HTTP 200
Server stopped afterwards; DB re-seeded to the clean demo state.
```

## 5. Not tested / known limitations (complete build)

- Frontend new tabs were verified as served (HTTP 200) and by code inspection + `node --check` on app.js; no browser click-through was run in this VM. The JS calls the same endpoints the pytest suite covers.
- Video-clip upload endpoint is implemented (mp4/webm/mov, 20MB cap, path only in SQL) but has no automated test — only the photo endpoint pattern it follows was tested before.
- `Query.get()` / `utcnow()` deprecation warnings remain; harmless on Python 3.12.
- Phase 3 out of scope and NOT built: fees/payments, tournament bracket/points table, full parent login portal, deployment/hosting.

---

# Royal Elite Rebuild — 2026-11-28 (Option 7 picked by Harshith)

## Tests
`.venv/bin/python -m pytest tests/ -q` → **26 passed, 0 failed** (19 existing + 7 new in tests/test_rebuild.py: create-academy signup, staff add/role-change/delete + permissions, invite-only player signup, player scoping, academy-settings head-only, PDF requires token, scheduled vs completed scorecard data + graph history).

## Bug fixes verified
- Scorecard: scheduled matches return `player_stats: []`; frontend shows "No scorecard yet" and no Scorecard button; completed matches return 11+ stats.
- Graphs: no Chart.js/CDN reference left in frontend/; local canvas `drawBarChart()`; Anil Gowda history >= 5 matches in API.
- PDF: `GET /api/players/{id}/report.pdf` without token → 401; with token → 200, `%PDF`, >500 bytes; frontend downloads via fetch + blob.

## Fix round — 2026-12-01 (27 issues from the test report)

All 27 issues verified against the code and fixed in this build.
New tests: `tests/test_fixes.py` (27 tests, one per issue).

```bash
.venv/bin/python -m pytest tests/ -q
53 passed, 2 warnings in 36.25s
```

The 2 remaining warnings are pre-existing test-framework noise (a
Starlette TestClient deprecation and a pytest return-value warning in
test_api.py) — the 440 `Query.get()` / `datetime.utcnow()` deprecation
warnings from the report are gone (0 in source).

Live smoke test (uvicorn + curl, local SQLite demo DB): landing 200
("Cricket Sphere", no demo logins on the front page, Sunset Energy
#ff6b1a / #ffa62b), login 200, Best 11 returns exactly 11 players,
bad leaderboard month 400, PDF 200 (30,324 bytes, real %PDF), /docs
200 locally (disabled in production). Server stopped after the test.
