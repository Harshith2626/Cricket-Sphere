"""Tests for the complete build (Plan §17) — all add-ons.

Run from code/:  python -m pytest tests/ -v
Re-seeds a fresh DB at import (same seed as test_api.py).
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient

from backend.seed import seed
from backend.main import app

seed()
client = TestClient(app)


def login(email="coach@demo.local", password="coach123"):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


H = login()
H2 = login("coach2@demo.local", "coach123")


def _players(age="U16"):
    return client.get(f"/api/players?age_group={age}", headers=H).json()


def test_coach_note_is_private():
    players = _players()
    p = players[0]
    r = client.post(f"/api/players/{p['id']}/notes", headers=H,
                    json={"note": "Test private note — do not show publicly"})
    assert r.status_code == 201, r.text
    r = client.get(f"/api/players/{p['id']}/notes", headers=H)
    assert r.status_code == 200
    assert any("Test private note" in n["note"] for n in r.json())
    # Public search must not contain the note text or private fields.
    pub = client.get("/api/public/players?q=" + p["name"].split()[0], headers=H).json()
    assert pub, "public search empty"
    assert "Test private note" not in str(pub)
    for item in pub:
        assert "note" not in item
        assert "phone" not in item


def test_comparison_returns_both_players():
    players = [p for p in _players() if p["role"] == "Batter"]
    assert len(players) >= 2
    a, b = players[0]["id"], players[1]["id"]
    r = client.get(f"/api/compare?player1={a}&player2={b}", headers=H)
    assert r.status_code == 200, r.text
    assert len(r.json()["players"]) == 2
    assert r.json()["players"][0]["stats"]["runs"] >= 0
    # Different role must be rejected.
    bowler = next(p for p in _players() if p["role"] == "Bowler")
    r = client.get(f"/api/compare?player1={a}&player2={bowler['id']}", headers=H)
    assert r.status_code == 400


def test_watchlist_add_and_list():
    pub = client.get("/api/public/players?academy_id=2", headers=H).json()
    assert pub, "no City Strikers players in public search"
    pid = pub[0]["id"]
    r = client.post("/api/watchlist", headers=H, json={"player_id": pid})
    assert r.status_code in (200, 201), r.text
    r = client.get("/api/watchlist", headers=H)
    assert r.status_code == 200
    assert any(w["player"]["id"] == pid for w in r.json())
    r = client.delete(f"/api/watchlist/{pid}", headers=H)
    assert r.status_code == 200
    r = client.get("/api/watchlist", headers=H)
    assert not any(w["player"]["id"] == pid for w in r.json())


def test_audit_log_records_match_creation():
    players = [p for p in _players() if p["status"] == "Available"][:11]
    r = client.post("/api/matches", headers=H, json={
        "opponent_name": "Audit Test CC", "type": "Practice", "format": "T20",
        "overs": 20, "date": "2026-11-28", "venue": "Test Ground",
        "age_group": "U16", "result": "Won", "own_score": "120/3",
        "opponent_score": "100/8",
        "player_stats": [{"player_id": p["id"], "runs": 10, "balls": 8,
                          "did_not_bat": False, "did_not_bowl": True} for p in players]})
    assert r.status_code == 201, r.text
    r = client.get("/api/audit-log?limit=5", headers=H)
    assert r.status_code == 200
    assert any(x["action"] == "match_created" for x in r.json()), r.json()


def test_attendance_and_missed_3_flag():
    # Seeded: Karthik Rao missed 3 practices.
    r = client.get("/api/attendance/missed", headers=H)
    assert r.status_code == 200
    flagged = [x for x in r.json() if x["flagged"]]
    assert any(x["name"] == "Karthik Rao" and x["missed_practices"] == 3 for x in flagged), r.json()
    # Mark today's attendance for one player and read it back.
    players = _players()
    r = client.post("/api/attendance", headers=H, json={
        "date": "2026-11-28", "session_type": "Practice", "session_name": "Test nets",
        "records": [{"player_id": players[0]["id"], "present": True}]})
    assert r.status_code == 201, r.text
    r = client.get("/api/attendance?attendance_date=2026-11-28", headers=H)
    assert any(x["player_id"] == players[0]["id"] for x in r.json())
    # Best-11 flags endpoint surfaces the same flag.
    r = client.get("/api/best11-flags?age_group=U16", headers=H)
    assert any(x["name"] == "Karthik Rao" for x in r.json())


def test_fitness_test_trend():
    players = _players()
    anil = next(p for p in players if p["name"] == "Anil Gowda")
    r = client.get(f"/api/players/{anil['id']}/fitness-tests", headers=H)
    assert r.status_code == 200
    yoyo = [t for t in r.json() if t["test_type"] == "Yo-Yo"]
    assert len(yoyo) >= 2, r.json()
    assert yoyo[-1]["score"] > yoyo[0]["score"], "trend should improve 17.2 -> 18.1"
    r = client.post(f"/api/players/{anil['id']}/fitness-tests", headers=H, json={
        "test_date": "2026-11-28", "test_type": "Catching", "score": 8, "note": "8/10"})
    assert r.status_code == 201, r.text


def test_rehab_stage_update():
    players = _players()
    kiran = next(p for p in players if p["name"] == "Kiran Das")
    r = client.get(f"/api/players/{kiran['id']}/rehab", headers=H)
    assert r.status_code == 200
    assert any(x["stage"] == "Physio" for x in r.json()), r.json()
    r = client.post(f"/api/players/{kiran['id']}/rehab", headers=H, json={
        "stage": "Light Nets", "injury_type": "Shoulder strain",
        "start_date": "2026-11-28", "expected_return_date": "2026-12-20",
        "note": "Started light throwing"})
    assert r.status_code == 201, r.text
    assert r.json()["player_status"] == "Recovering"


def test_trial_convert_creates_player():
    r = client.get("/api/trials?status=Selected", headers=H)
    assert r.status_code == 200
    trial = next((t for t in r.json() if t["converted_player_id"] is None), None)
    assert trial, "no unconverted Selected trial"
    before = len(client.get("/api/players?age_group=" + trial["age_group"], headers=H).json())
    r = client.post(f"/api/trials/{trial['id']}/convert", headers=H)
    assert r.status_code == 201, r.text
    pid = r.json()["player_id"]
    after = client.get(f"/api/players/{pid}", headers=H)
    assert after.status_code == 200
    assert after.json()["name"] == trial["name"]
    # Second convert must fail.
    r = client.post(f"/api/trials/{trial['id']}/convert", headers=H)
    assert r.status_code == 400


def test_announcement_visible_on_dashboard():
    r = client.post("/api/announcements", headers=H, json={
        "title": "Test announcement", "body": "Nets at 7 AM tomorrow."})
    assert r.status_code == 201, r.text
    r = client.get("/api/announcements", headers=H)
    assert r.status_code == 200
    assert any(a["title"] == "Test announcement" for a in r.json())


def test_pdf_report_is_real_pdf():
    players = _players()
    p = players[0]
    r = client.get(f"/api/players/{p['id']}/report.pdf", headers=H)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf"
    assert r.content[:4] == b"%PDF"
    assert len(r.content) > 500


def test_leaderboards_and_calendar_and_notifications():
    r = client.get("/api/leaderboards?month=2026-11&age_group=U16", headers=H)
    assert r.status_code == 200, r.text
    assert r.json()["most_runs"], "leaderboard empty for Nov 2026"
    assert r.json()["most_runs"][0]["runs"] > 0
    r = client.get("/api/calendar", headers=H)
    assert r.status_code == 200
    assert any(e["event_type"] in ("Match", "Practice", "Trial") for e in r.json()), r.json()
    r = client.get("/api/notifications", headers=H)
    assert r.status_code == 200
    assert len(r.json()) >= 1
