"""Tests for the 2026-12-01 fix round — one test per issue in
Cricket-Sphere-Issues-and-Fixes (27 issues: 4 Critical, 7 High,
10 Medium, 6 Low). Each test reproduces the issue it names, so a
regression fails loudly instead of silently returning.

Run from code/:  python -m pytest tests/ -v
Re-seeds a fresh DB at import (same pattern as the other test modules).
"""
import io
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient

from backend.seed import seed
from backend.main import app
from backend.database import SessionLocal
from backend import models

seed()
client = TestClient(app)
CODE = os.path.join(os.path.dirname(__file__), "..")


def login(email="coach@demo.local", password="coach123"):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


H = login()
H2 = login("coach2@demo.local", "coach123")
PLAYER = login("player@demo.local", "player123")


def _players(headers=H, age="U16"):
    return client.get(f"/api/players?age_group={age}", headers=headers).json()


def _mk_player(name, age="U16", role="Batter", headers=None):
    r = client.post("/api/players", headers=headers or H, json={
        "name": name, "age_group": age, "role": role})
    assert r.status_code == 201, r.text
    return r.json()


# ---------- #1 Critical XSS ----------
def test_01_xss_literal_lists_and_esc():
    # Server rejects arbitrary role / age-group text (Literal lists).
    r = client.post("/api/players", headers=H, json={
        "name": "XSS Test", "age_group": "U16", "role": "<img src=x onerror=alert(1)>"})
    assert r.status_code == 422, r.text
    r = client.post("/api/auth/create-academy", json={
        "academy_name": "XSS Academy", "head_name": "X",
        "email": "xss@test.local", "password": "head12345",
        "age_groups": "U16,<img src=x onerror=alert(1)>"})
    assert r.status_code == 422, r.text
    # esc() in app.js now covers single quotes too.
    appjs = open(os.path.join(CODE, "frontend/app.js")).read()
    assert "&#39;" in appjs
    # The fields the PDF named are escaped at render time.
    assert "esc(a.age_groups)" in appjs
    assert "esc(x.role)" in appjs and "esc(x.age_group)" in appjs
    assert "esc(e.event_type)" in appjs and "esc(x.status)" in appjs


# ---------- #2 Critical cross-academy private data ----------
def test_02_private_endpoints_reject_other_academy():
    other = _players(H2)[0]  # a City Strikers player, not Rising Stars
    for path in (f"/api/players/{other['id']}/fitness",
                 f"/api/players/{other['id']}/fitness-tests",
                 f"/api/players/{other['id']}/rehab"):
        r = client.get(path, headers=H)
        assert r.status_code == 403, (path, r.text)
    # Player/parent: own records only — a teammate's fitness is 403.
    me = client.get("/api/auth/me", headers=PLAYER).json()
    own = me["player_id"]
    teammate = next(p for p in _players() if p["id"] != own)
    r = client.get(f"/api/players/{teammate['id']}/fitness", headers=PLAYER)
    assert r.status_code == 403, r.text
    r = client.get(f"/api/players/{own}/fitness", headers=PLAYER)
    assert r.status_code == 200, r.text


# ---------- #3 Critical player/parent coach-only data ----------
def test_03_player_blocked_from_coach_only_endpoints():
    me = client.get("/api/auth/me", headers=PLAYER).json()
    teammate = next(p for p in _players() if p["id"] != me["player_id"])
    for path in ("/api/best11",
                 f"/api/players/{teammate['id']}/notes",
                 "/api/attendance", "/api/trials", "/api/public/players",
                 "/api/match-requests", "/api/audit-log",
                 f"/api/players/{teammate['id']}/report.pdf"):
        r = client.get(path, headers=PLAYER)
        assert r.status_code == 403, (path, r.status_code, r.text)
    # Other-academy head may still get the PDF — public view only, 200.
    r = client.get(f"/api/players/{teammate['id']}/report.pdf", headers=H2)
    assert r.status_code == 200 and r.content[:4] == b"%PDF"


# ---------- #4 Critical SECRET_KEY ----------
def test_04_secret_key_required_in_production():
    env = dict(os.environ)
    env.pop("SECRET_KEY", None)
    env.pop("RENDER", None)
    # Production signal (RENDER, or non-SQLite DATABASE_URL) + no secret
    # -> the app must refuse to start.
    env2 = dict(env, RENDER="1", DATABASE_URL="sqlite:///./academy.db")
    r = subprocess.run([sys.executable, "-c", "import backend.auth"],
                       cwd=CODE, env=env2, capture_output=True, text=True)
    assert r.returncode != 0 and "SECRET_KEY" in r.stderr, r.stderr
    # With a secret set, the same import works.
    env3 = dict(env2, SECRET_KEY="a-proper-random-secret-for-tests")
    r = subprocess.run([sys.executable, "-c", "import backend.auth"],
                       cwd=CODE, env=env3, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


# ---------- #5 High DATABASE_URL on Render ----------
def test_05_database_url_required_on_render():
    env = dict(os.environ)
    env.pop("DATABASE_URL", None)
    env.pop("SECRET_KEY", None)
    env1 = dict(env, RENDER="1")
    r = subprocess.run([sys.executable, "-c", "import backend.database"],
                       cwd=CODE, env=env1, capture_output=True, text=True)
    assert r.returncode != 0 and "DATABASE_URL" in r.stderr, r.stderr
    # Locally (no RENDER) SQLite is still the default — import works.
    r = subprocess.run([sys.executable, "-c", "import backend.database"],
                       cwd=CODE, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


# ---------- #6 High uploads served ----------
def test_06_uploaded_photo_is_served():
    p = _mk_player("Photo Test Six")
    files = {"file": ("test.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 100, "image/png")}
    r = client.post(f"/api/players/{p['id']}/photo", headers=H, files=files)
    assert r.status_code == 200, r.text
    path = r.json()["photo_path"]
    assert path.startswith("uploads/")
    r = client.get("/" + path)
    assert r.status_code == 200, r.text


# ---------- #7 High delete cascade ----------
def test_07_delete_player_with_history_works():
    p = _mk_player("Cascade Test Seven")
    pid = p["id"]
    r = client.post(f"/api/players/{pid}/fitness", headers=H, json={
        "status": "Injured", "reason": "sprain", "note": "test"})
    assert r.status_code == 200, r.text
    r = client.post(f"/api/players/{pid}/notes", headers=H, json={"note": "private"})
    assert r.status_code == 201, r.text
    r = client.post(f"/api/players/{pid}/fitness-tests", headers=H, json={
        "test_date": "2026-12-01", "test_type": "Yo-Yo", "score": 15.0})
    assert r.status_code == 201, r.text
    r = client.delete(f"/api/players/{pid}", headers=H)
    assert r.status_code == 200, r.text  # was 500 IntegrityError
    r = client.get(f"/api/players/{pid}", headers=H)
    assert r.status_code == 404
    db = SessionLocal()
    try:
        assert db.query(models.FitnessRecord).filter_by(player_id=pid).count() == 0
        assert db.query(models.CoachNote).filter_by(player_id=pid).count() == 0
        assert db.query(models.FitnessTest).filter_by(player_id=pid).count() == 0
    finally:
        db.close()


# ---------- #8 High Unicode PDF ----------
def test_08_pdf_handles_em_dash_and_kannada():
    p = _mk_player("Arjun — Test Eight")  # em dash in the name
    r = client.post(f"/api/players/{p['id']}/fitness", headers=H, json={
        "status": "Injured", "reason": "knee — sprain", "note": "rest — 2 weeks"})
    assert r.status_code == 200, r.text
    r = client.get(f"/api/players/{p['id']}/report.pdf", headers=H)
    assert r.status_code == 200 and r.content[:4] == b"%PDF", r.text
    k = _mk_player("ಅರ್ಜುನ್")  # Kannada name
    r = client.get(f"/api/players/{k['id']}/report.pdf", headers=H)
    assert r.status_code == 200 and r.content[:4] == b"%PDF", r.text


# ---------- #9 High Best 11 cap ----------
def test_09_best11_returns_exactly_11():
    r = client.post("/api/auth/create-academy", json={
        "academy_name": "Best11 Test Academy", "head_name": "Head",
        "email": "best11@test.local", "password": "head12345"})
    assert r.status_code == 201, r.text
    head = {"Authorization": "Bearer " + r.json()["access_token"]}
    # 13 Available U16 players: 2 keepers, 6 batters, 2 all-rounders, 3 bowlers.
    roles = (["Wicket-keeper"] * 2 + ["Batter"] * 6
             + ["All-rounder"] * 2 + ["Bowler"] * 3)
    for i, role in enumerate(roles):
        r = client.post("/api/players", headers=head, json={
            "name": f"B11 Player {i}", "age_group": "U16", "role": role})
        assert r.status_code == 201, r.text
    r = client.get("/api/best11?age_group=U16", headers=head)
    assert r.status_code == 200, r.text
    players = r.json()["players"]
    assert len(players) == 11, players  # was 12 (1+5+2+4)
    assert len({p["player"]["id"] for p in players}) == 11


# ---------- #10 High duplicate Playing 11 ----------
def test_10_duplicate_and_oversize_playing11_rejected():
    players = _players()
    # One more U16 player so 12 distinct Available players exist.
    extra = _mk_player("Twelfth Player Ten")
    ids = [p["id"] for p in players if p["status"] == "Available"] + [extra["id"]]
    assert len(ids) >= 12, ids

    def match_body(player_ids):
        return {"opponent_name": "Dup Test", "type": "Practice", "format": "T20",
                "date": "2026-12-01", "age_group": "U16",
                "player_stats": [{"player_id": pid, "runs": 10, "balls": 8}
                                 for pid in player_ids]}

    r = client.post("/api/matches", headers=H,
                    json=match_body([ids[0], ids[0]]))
    assert r.status_code == 400, r.text  # same player twice
    r = client.post("/api/matches", headers=H, json=match_body(ids[:12]))
    assert r.status_code == 400, r.text  # more than 11


# ---------- #11 High delete button apostrophe ----------
def test_11_delete_buttons_use_data_attributes():
    appjs = open(os.path.join(CODE, "frontend/app.js")).read()
    assert "deletePlayerBtn(this)" in appjs
    assert "data-player-id" in appjs and "data-player-name" in appjs
    assert "deleteStaffBtn(this)" in appjs
    assert "data-staff-id" in appjs and "data-staff-name" in appjs
    # No name is ever interpolated into an inline onclick string.
    assert "deletePlayer(${p.id}, '" not in appjs
    assert "deleteStaff(${u.id}, '" not in appjs


# ---------- #12 Medium match-request counter-proposal ----------
def test_12_counter_proposal_passes_turn_back():
    acads = client.get("/api/academies/search", headers=H).json()
    city = next(a for a in acads if a["name"].startswith("City Strikers"))
    r = client.post("/api/match-requests", headers=H, json={
        "to_academy_id": city["id"], "proposed_date": "2026-12-20",
        "format": "T20", "age_group": "U16"})
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    # Receiver counter-proposes a new date.
    r = client.post(f"/api/match-requests/{rid}/respond", headers=H2, json={
        "action": "propose", "proposed_date": "2026-12-27"})
    assert r.status_code == 200, r.text
    assert r.json()["proposed_date"] == "2026-12-27"
    # The proposer can now accept — previously a 404 dead end.
    r = client.post(f"/api/match-requests/{rid}/respond", headers=H, json={
        "action": "accept"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "accepted"
    # And the UI has a Propose button.
    appjs = open(os.path.join(CODE, "frontend/app.js")).read()
    assert "Propose date" in appjs and "awaiting_academy_id" in appjs


# ---------- #13 Medium impossible match stats ----------
def test_13_impossible_match_stats_rejected():
    p = _players()[0]

    def body(**over):
        s = {"player_id": p["id"], "runs": 10, "balls": 8, "wickets": 1, "overs": 2.0}
        s.update(over)
        return {"opponent_name": "Stats Test", "type": "Practice", "format": "T20",
                "date": "2026-12-01", "age_group": "U16", "player_stats": [s]}

    assert client.post("/api/matches", headers=H, json=body(runs=-50)).status_code == 422
    assert client.post("/api/matches", headers=H, json=body(wickets=15)).status_code == 422
    assert client.post("/api/matches", headers=H, json=body(overs=4.9)).status_code == 422
    # player_of_match must be in the Playing 11.
    b = body(); b["player_of_match_id"] = 999999
    assert client.post("/api/matches", headers=H, json=b).status_code == 400
    # Opponent academy must exist.
    b = body(); b["opponent_academy_id"] = 999999
    assert client.post("/api/matches", headers=H, json=b).status_code == 404


# ---------- #14 Medium email handling ----------
def test_14_email_normalised_and_validated():
    r = client.post("/api/auth/create-academy", json={
        "academy_name": "Email Test Academy", "head_name": "Head",
        "email": "MixedCase@EmailTest.local", "password": "head12345"})
    assert r.status_code == 201, r.text
    # Login works with the lower-cased form.
    r = client.post("/api/auth/login", json={
        "email": "mixedcase@emailtest.local", "password": "head12345"})
    assert r.status_code == 200, r.text
    # Same email in a different case is the same account — no duplicate.
    r = client.post("/api/auth/create-academy", json={
        "academy_name": "Dup", "head_name": "X",
        "email": "COACH@demo.local", "password": "head12345"})
    assert r.status_code == 400, r.text
    # Not an email at all.
    r = client.post("/api/auth/login", json={"email": "notanemail", "password": "x"})
    assert r.status_code == 422, r.text


# ---------- #15 Medium upload validation ----------
def test_15_upload_trusts_no_client_filename_or_type():
    p = _mk_player("Upload Test Fifteen")
    # .exe as a "photo" is rejected.
    r = client.post(f"/api/players/{p['id']}/photo", headers=H,
                    files={"file": ("evil.exe", b"MZ" + b"\x00" * 10, "application/octet-stream")})
    assert r.status_code == 400, r.text
    # Path traversal in the filename is ignored — server names the file.
    r = client.post(f"/api/players/{p['id']}/photo", headers=H,
                    files={"file": ("../../evil.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 10, "image/png")})
    assert r.status_code == 200, r.text
    path = r.json()["photo_path"]
    assert ".." not in path and path.startswith("uploads/player_")
    # Video: bad extension rejected.
    r = client.post(f"/api/players/{p['id']}/video", headers=H,
                    files={"file": ("clip.exe", b"MZ" + b"\x00" * 10, "application/octet-stream")})
    assert r.status_code == 400, r.text
    # Video over 20MB is rejected (read in chunks, not buffered whole).
    big = io.BytesIO(b"\x00" * (21 * 1024 * 1024))
    r = client.post(f"/api/players/{p['id']}/video", headers=H,
                    files={"file": ("big.mp4", big, "video/mp4")})
    assert r.status_code == 400, r.text


# ---------- #16 Medium leaderboard month ----------
def test_16_bad_leaderboard_month_is_400_not_500():
    assert client.get("/api/leaderboards?month=nov", headers=H).status_code == 400
    assert client.get("/api/leaderboards?month=2026-13", headers=H).status_code == 400
    r = client.get("/api/leaderboards?month=2026-11", headers=H)
    assert r.status_code == 200, r.text


# ---------- #17 Medium match entry age group ----------
def test_17_match_entry_with_own_age_group():
    u14 = _mk_player("U14 Test Seventeen", age="U14")
    r = client.post("/api/matches", headers=H, json={
        "opponent_name": "Age Test", "type": "Practice", "format": "T20",
        "date": "2026-11-01", "age_group": "U14",
        "player_stats": [{"player_id": u14["id"], "runs": 5, "balls": 4}]})
    assert r.status_code == 201, r.text
    # The Add Match form now has its own age-group select.
    html = open(os.path.join(CODE, "frontend/index.html")).read()
    assert 'id="m-age"' in html
    appjs = open(os.path.join(CODE, "frontend/app.js")).read()
    assert '$("m-age")' in appjs


# ---------- #18 Medium per-user notification reads ----------
def test_18_mark_all_read_is_per_user():
    db = SessionLocal()
    try:
        db.add(models.Notification(academy_id=1, title="Per-user read test",
                                   body="x", kind="info"))
        db.commit()
        notif = db.query(models.Notification).filter_by(title="Per-user read test").first()
        nid = notif.id
    finally:
        db.close()
    # The player marks all read — the coach must still see it unread.
    r = client.post("/api/notifications/read-all", headers=PLAYER)
    assert r.status_code == 200, r.text
    coach_notifs = {n["id"]: n for n in client.get("/api/notifications", headers=H).json()}
    assert coach_notifs[nid]["is_read"] is False
    player_notifs = {n["id"]: n for n in client.get("/api/notifications", headers=PLAYER).json()}
    assert player_notifs[nid]["is_read"] is True


# ---------- #19 Medium invite used_by ----------
def test_19_invite_used_by_is_recorded():
    p = _players()[0]
    r = client.post("/api/invites", headers=H,
                    json={"player_id": p["id"], "role": "player"})
    assert r.status_code == 201, r.text
    code = r.json()["code"]
    r = client.post("/api/auth/signup-invite", json={
        "name": "Invite UsedBy", "email": "usedby@test.local",
        "password": "parent123", "invite_code": code})
    assert r.status_code == 201, r.text
    uid = r.json()["player_id"] and client.get("/api/auth/me", headers={
        "Authorization": "Bearer " + r.json()["access_token"]}).json()["id"]
    db = SessionLocal()
    try:
        inv = db.query(models.InviteCode).filter_by(code=code).first()
        assert inv.used is True
        assert inv.used_by == uid, inv.used_by  # was always NULL
    finally:
        db.close()


# ---------- #20 Medium silent failures / expired session ----------
def test_20_api_401_logs_out_and_actions_surface_errors():
    appjs = open(os.path.join(CODE, "frontend/app.js")).read()
    assert "401" in appjs and "logout()" in appjs
    # Every action shows its error instead of failing silently.
    assert appjs.count("alert(e.message)") >= 10


# ---------- #21 Medium password guessing ----------
def test_21_failed_logins_rate_limited_and_password_min_8():
    email = "ratelimit-unique@test.local"
    codes = [client.post("/api/auth/login", json={
        "email": email, "password": "wrongpass123"}).status_code for _ in range(6)]
    assert codes[:5] == [401] * 5, codes
    assert codes[5] == 429, codes  # 6th failed attempt in a minute
    # Passwords shorter than 8 are rejected at signup.
    r = client.post("/api/auth/create-academy", json={
        "academy_name": "Short Pass", "head_name": "X",
        "email": "shortpass@test.local", "password": "short12"})
    assert r.status_code == 400, r.text


# ---------- #22 Low mobile layout ----------
def test_22_mobile_layout_fixes():
    css = open(os.path.join(CODE, "frontend/styles.css")).read()
    assert ".badge:empty{display:none}" in css
    assert ".tablewrap{overflow-x:auto" in css
    assert "overflow-x:auto" in css  # scrolling tab bar on small screens
    appjs = open(os.path.join(CODE, "frontend/app.js")).read()
    assert 'academy_head: "Academy Head"' in appjs  # raw role no longer shown


# ---------- #23 Low hardcoded default dates ----------
def test_23_no_hardcoded_default_dates():
    html = open(os.path.join(CODE, "frontend/index.html")).read()
    assert "2026-11-28" not in html and "2026-12-12" not in html
    appjs = open(os.path.join(CODE, "frontend/app.js")).read()
    assert "setDefaultDates" in appjs and "todayStr" in appjs


# ---------- #24 Low fitness dropdown pre-select ----------
def test_24_fitness_dropdown_preselects_current_status():
    appjs = open(os.path.join(CODE, "frontend/app.js")).read()
    assert 's === x.status ? " selected"' in appjs


# ---------- #25 Low numeric-id forms ----------
def test_25_name_selects_not_numeric_ids():
    html = open(os.path.join(CODE, "frontend/index.html")).read()
    assert '<select id="inv-player"' in html
    assert '<select id="r-to"' in html
    appjs = open(os.path.join(CODE, "frontend/app.js")).read()
    assert "nameOf" in appjs and "<th>Player</th>" in appjs
    assert "<th>Player id</th>" not in appjs


# ---------- #26 Low branding / README ----------
def test_26_cricket_sphere_branding_and_readme():
    html = open(os.path.join(CODE, "frontend/index.html")).read()
    assert "<title>Cricket Sphere</title>" in html
    assert "Cricket Academy" not in html
    readme = open(os.path.join(CODE, "README.md")).read()
    assert "Cricket Sphere" in readme
    assert "Sunset Energy" in readme
    assert "https://cricket-sphere.onrender.com" in readme
    assert "Deployment — DONE" in readme
    assert "Chart.js" not in readme.replace("no Chart.js", "")
    render = open(os.path.join(CODE, "render.yaml")).read()
    assert "name: cricket-sphere" in render


# ---------- #27 Low deprecation warnings ----------
def test_27_no_deprecation_patterns_and_docs_off_in_prod():
    for name in ("main.py", "complete.py", "roles.py", "models.py",
                 "schemas.py", "stats.py", "auth.py", "database.py", "seed.py"):
        src = open(os.path.join(CODE, "backend", name)).read()
        assert "utcnow" not in src, name
        assert not re.search(r"\.query\(models\.\w+\)\.get\(", src), name
    # /docs is disabled in production.
    env = dict(os.environ, RENDER="1",
               DATABASE_URL="sqlite:///./academy.db",
               SECRET_KEY="a-proper-random-secret-for-tests")
    r = subprocess.run(
        [sys.executable, "-c",
         "from fastapi.testclient import TestClient; from backend.main import app; "
         "print(TestClient(app, raise_server_exceptions=False).get('/docs').status_code)"],
        cwd=CODE, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "404", r.stdout
