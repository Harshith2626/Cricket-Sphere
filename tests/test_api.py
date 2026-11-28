"""API tests for the Cricket Academy MVP (FastAPI TestClient).

Run from code/:  python -m pytest tests/test_api.py -v
Each test run re-seeds a fresh academy.db via backend.seed.
Covers the locked rules: derived stats only, injured excluded from
Best 11 / Playing 11, public search strips private fields,
match-request accept creates a scheduled match.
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


def test_login_and_me():
    r = client.get("/api/auth/me", headers=H)
    assert r.status_code == 200
    assert r.json()["role"] == "academy_head"


def test_create_player():
    r = client.post("/api/players", headers=H, json={
        # U19 on purpose: keeps the seeded U16 Available pool at exactly
        # 11, which test_fitness_injured_excluded_from_best11 relies on.
        "name": "Test Player", "age_group": "U19", "role": "Batter",
        "batting_style": "Right-hand", "phone": "9999999999"})
    assert r.status_code == 201, r.text
    assert r.json()["name"] == "Test Player"
    assert r.json()["stats"]["matches"] == 0
    return r.json()["id"]


def test_fitness_injured_excluded_from_best11():
    # Kiran Das (seeded injured bowler) must never appear in Best 11.
    r = client.get("/api/best11?age_group=U16", headers=H)
    assert r.status_code == 200
    names = [p["player"]["name"] for p in r.json()["players"]]
    assert "Kiran Das" not in names
    # Best 11 for U16: 11 Available players seeded.
    assert r.json()["count"] == 11, r.json()
    # Now injure a Best-11 batter and check he drops out.
    players = client.get("/api/players?age_group=U16", headers=H).json()
    victim = next(p for p in players if p["status"] == "Available"
                  and p["role"] == "Batter")
    r = client.post(f"/api/players/{victim['id']}/fitness", headers=H, json={
        "status": "Injured", "reason": "Ankle sprain",
        "expected_return_date": "2026-12-25"})
    assert r.status_code == 200
    assert r.json()["status"] == "Injured"
    r = client.get("/api/best11?age_group=U16", headers=H)
    names = [p["player"]["name"] for p in r.json()["players"]]
    assert victim["name"] not in names
    assert r.json()["count"] == 10
    assert r.json()["warnings"], "expected a shortfall warning"
    # Restore him so later tests see 11 Available again.
    client.post(f"/api/players/{victim['id']}/fitness", headers=H,
                json={"status": "Available", "reason": ""})


def test_match_updates_derived_stats():
    players = client.get("/api/players?age_group=U16", headers=H).json()
    avail = [p for p in players if p["status"] == "Available"][:11]
    target = avail[0]
    before = target["stats"]
    r = client.post("/api/matches", headers=H, json={
        "opponent_name": "Test CC", "type": "Practice", "format": "T20",
        "overs": 20, "date": "2026-11-28", "venue": "Test Ground",
        "age_group": "U16", "result": "Won", "own_score": "180/4",
        "opponent_score": "150/9",
        "player_stats": [
            {"player_id": target["id"], "runs": 50, "balls": 30, "fours": 5,
             "sixes": 2, "is_out": True, "overs": 0, "wickets": 0,
             "did_not_bat": False, "did_not_bowl": True},
        ] + [{"player_id": p["id"], "runs": 0, "balls": 0, "is_out": True,
              "overs": 0, "wickets": 0, "did_not_bat": True, "did_not_bowl": True}
             for p in avail[1:]]})
    assert r.status_code == 201, r.text
    after = client.get(f"/api/players/{target['id']}", headers=H).json()["stats"]
    assert after["runs"] == before["runs"] + 50
    assert after["matches"] == before["matches"] + 1
    assert after["strike_rate"] == round(after["runs"] / after["balls"] * 100, 2)
    assert after["fifties"] == before["fifties"] + 1


def test_injured_player_rejected_in_playing11():
    players = client.get("/api/players?age_group=U16", headers=H).json()
    injured = next(p for p in players if p["status"] == "Injured")
    r = client.post("/api/matches", headers=H, json={
        "opponent_name": "Test CC", "type": "Practice", "format": "T20",
        "overs": 20, "date": "2026-11-28", "age_group": "U16",
        "player_stats": [{"player_id": injured["id"], "runs": 10, "balls": 5}]})
    assert r.status_code == 400, r.text
    assert "Injured" in r.text or "cannot be in Playing 11" in r.text


def test_public_search_strips_private_fields():
    r = client.get("/api/public/players?q=Arjun", headers=H)
    assert r.status_code == 200
    assert len(r.json()) >= 1
    for p in r.json():
        for field in ("phone", "parent_phone", "address", "medical_notes"):
            assert field not in p, f"private field leaked: {field}"
        assert "stats" in p and "runs" in p["stats"]
    r = client.get("/api/academies/search?q=City", headers=H)
    assert r.status_code == 200
    assert any(a["name"] == "City Strikers Cricket Academy" for a in r.json())


def test_match_request_accept_creates_scheduled_match():
    h2 = login("coach2@demo.local", "coach123")
    rec = client.get("/api/match-requests?direction=received", headers=h2).json()
    pending = [x for x in rec if x["status"] == "pending"]
    assert pending, "seeded pending request missing"
    req = pending[0]
    before = len(client.get("/api/matches", headers=h2).json())
    r = client.post(f"/api/match-requests/{req['id']}/respond", headers=h2,
                    json={"action": "accept"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "accepted"
    after = client.get("/api/matches", headers=h2).json()
    assert len(after) == before + 1
    assert any(m["status"] == "scheduled" for m in after)


def test_dashboard():
    r = client.get("/api/dashboard?age_group=U16", headers=H)
    assert r.status_code == 200
    d = r.json()
    assert d["squad"]["total"] >= 11
    assert len(d["top_batters"]) == 5
    assert len(d["recent_matches"]) >= 5
    assert d["best11"]["count"] >= 10
