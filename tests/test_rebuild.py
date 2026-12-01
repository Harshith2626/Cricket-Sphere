"""Tests for the Sunset Energy restyle (2026-11-28): Create Academy signup,
Staff management, invite-only player/parent signup, player scoping,
academy settings permissions, PDF-with-token, scorecard data for
scheduled vs completed matches, and player history for local graphs.

Run from code/:  python -m pytest tests/ -v
Re-seeds a fresh DB at import (same pattern as the other test modules).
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
ASSISTANT = login("assistant@demo.local", "assistant123")
PLAYER = login("player@demo.local", "player123")


def _players(age="U16"):
    return client.get(f"/api/players?age_group={age}", headers=H).json()


def test_create_academy_signup():
    r = client.post("/api/auth/create-academy", json={
        "academy_name": "Test Royals Academy", "city": "Bengaluru",
        "location": "Test Area", "head_name": "Test Head",
        "email": "head@testroyals.local", "password": "head12345"})
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["role"] == "academy_head"
    assert d["academy"]["name"] == "Test Royals Academy"
    # New head can log in and sees their own academy.
    h = {"Authorization": "Bearer " + d["access_token"]}
    r = client.get("/api/auth/me", headers=h)
    assert r.json()["academy_name"] == "Test Royals Academy"
    # Duplicate email must fail.
    r = client.post("/api/auth/create-academy", json={
        "academy_name": "Another", "head_name": "X",
        "email": "head@testroyals.local", "password": "head12345"})
    assert r.status_code == 400


def test_staff_add_role_change_delete_and_permissions():
    # Head adds a manager.
    r = client.post("/api/staff", headers=H, json={
        "name": "Test Manager", "email": "manager@test.local",
        "password": "mgr12345", "role": "manager"})
    assert r.status_code == 201, r.text
    mid = r.json()["id"]
    assert r.json()["role"] == "manager"
    # Manager cannot delete a player (403) and cannot add staff (403).
    mgr = login("manager@test.local", "mgr12345")
    players = _players()
    r = client.delete(f"/api/players/{players[0]['id']}", headers=mgr)
    assert r.status_code == 403, r.text
    r = client.post("/api/staff", headers=mgr, json={
        "name": "Nope", "email": "nope@test.local",
        "password": "nope123", "role": "manager"})
    assert r.status_code == 403
    # Assistant also cannot add staff.
    r = client.post("/api/staff", headers=ASSISTANT, json={
        "name": "Nope2", "email": "nope2@test.local",
        "password": "nope123", "role": "manager"})
    assert r.status_code == 403
    # Head changes the manager to assistant_coach, then deletes them.
    r = client.put(f"/api/staff/{mid}/role", headers=H, json={"role": "assistant_coach"})
    assert r.status_code == 200 and r.json()["role"] == "assistant_coach"
    # Staff roles are staff-only: player/parent role must be rejected.
    r = client.post("/api/staff", headers=H, json={
        "name": "Bad", "email": "bad@test.local",
        "password": "bad12345", "role": "player"})
    assert r.status_code == 422  # Literal rejects non-staff roles (#1)
    r = client.delete(f"/api/staff/{mid}", headers=H)
    assert r.status_code == 200
    # Head cannot delete themself.
    me = client.get("/api/auth/me", headers=H).json()
    r = client.delete(f"/api/staff/{me['id']}", headers=H)
    assert r.status_code == 400


def test_invite_only_player_signup():
    anil = next(p for p in _players() if p["name"] == "Anil Gowda")
    # Invite for a coach role must be rejected.
    r = client.post("/api/invites", headers=H,
                    json={"player_id": anil["id"], "role": "head_coach"})
    assert r.status_code == 422  # Literal rejects non player/parent roles (#1)
    # Head creates a parent invite for Anil.
    r = client.post("/api/invites", headers=H,
                    json={"player_id": anil["id"], "role": "parent"})
    assert r.status_code == 201, r.text
    code = r.json()["code"]
    assert len(code) == 8 and r.json()["link"] == f"/?invite={code}"
    # Bad code fails; good code creates a parent tied to Anil + Rising Stars.
    r = client.post("/api/auth/signup-invite", json={
        "name": "Anil Parent", "email": "anilparent@test.local",
        "password": "parent123", "invite_code": "BADCODE1"})
    assert r.status_code == 400
    r = client.post("/api/auth/signup-invite", json={
        "name": "Anil Parent", "email": "anilparent@test.local",
        "password": "parent123", "invite_code": code})
    assert r.status_code == 201, r.text
    assert r.json()["role"] == "parent"
    assert r.json()["player_id"] == anil["id"]
    # Code is single-use.
    r = client.post("/api/auth/signup-invite", json={
        "name": "Someone Else", "email": "else@test.local",
        "password": "parent123", "invite_code": code})
    assert r.status_code == 400


def test_player_scoping():
    # Demo player login is Anil Gowda.
    me = client.get("/api/auth/me", headers=PLAYER).json()
    assert me["role"] == "player"
    anil_id = me["player_id"]
    assert anil_id
    # Player sees only themself in the player list.
    r = client.get("/api/players", headers=PLAYER)
    assert r.status_code == 200
    assert [p["id"] for p in r.json()] == [anil_id]
    # Player cannot open another player's profile.
    other = next(p for p in _players() if p["id"] != anil_id)
    r = client.get(f"/api/players/{other['id']}", headers=PLAYER)
    assert r.status_code == 403
    # Player dashboard has no Best 11 and only their own matches.
    r = client.get("/api/dashboard?age_group=U16", headers=PLAYER)
    assert r.status_code == 200
    assert r.json()["best11"] is None
    assert r.json()["squad"]["total"] == 1


def test_academy_settings_head_only():
    # Assistant/coach cannot change academy settings.
    r = client.put("/api/academy", headers=ASSISTANT,
                   json={"name": "Hacked Name"})
    assert r.status_code == 403
    # Head can — then restore the real name.
    r = client.put("/api/academy", headers=H, json={"name": "Rising Stars Cricket Academy"})
    assert r.status_code == 200
    assert r.json()["name"] == "Rising Stars Cricket Academy"


def test_pdf_requires_token_and_is_real_pdf():
    anil = next(p for p in _players() if p["name"] == "Anil Gowda")
    r = client.get(f"/api/players/{anil['id']}/report.pdf")
    assert r.status_code in (401, 403), r.text
    r = client.get(f"/api/players/{anil['id']}/report.pdf", headers=H)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.content[:4] == b"%PDF" and len(r.content) > 500


def test_scorecard_data_scheduled_vs_completed_and_graph_history():
    matches = client.get("/api/matches", headers=H).json()
    scheduled = [m for m in matches if m["status"] == "scheduled"]
    assert scheduled, "seeded scheduled match missing"
    # Scheduled matches have 0 player stats — frontend must not show a
    # Scorecard button for them (it shows "No scorecard yet" instead).
    for m in scheduled:
        detail = client.get(f"/api/matches/{m['id']}", headers=H).json()
        assert detail["player_stats"] == [], detail
    completed = [m for m in matches if m["status"] == "completed"]
    assert completed
    detail = client.get(f"/api/matches/{completed[0]['id']}", headers=H).json()
    assert len(detail["player_stats"]) >= 11, detail
    # Graph data: Anil Gowda has match history for the local canvas graphs.
    anil = next(p for p in _players() if p["name"] == "Anil Gowda")
    hist = anil["stats"]["history"]
    assert len(hist) >= 5, hist
    assert all("runs" in h and "wickets" in h for h in hist)
