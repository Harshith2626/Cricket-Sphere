"""FastAPI app — Cricket Sphere.

Serves the plain HTML/JS frontend (frontend/) at / and the REST API
under /api. Run:  uvicorn backend.main:app --reload --port 8000
(from code/; see README.md / run.sh)

Serves the plain HTML/JS frontend (frontend/) at / and the REST API
under /api. Run:  uvicorn backend.main:app --reload --port 8000
(from code/; see README.md / run.sh)

Enforcement (Plan §15):
- edit endpoints require same-academy + head/assistant role
- Playing 11 / Best 11 exclude non-Available players server-side
- public endpoints strip phone/address/medical/fitness notes
- no endpoint edits career totals (they are derived in stats.py)
"""
import os, secrets
from datetime import date, datetime, timezone
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Request
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from sqlalchemy import or_

from .database import Base, engine, get_db
from . import models, schemas
from .auth import (hash_password, verify_password, create_access_token,
                   get_current_user, require_roles, require_same_academy,
                   require_private_access, COACH_ROLES,
                   check_auth_rate_limit, record_auth_failure,
                   clear_auth_failures)
from .storage import (PHOTO_EXTS, MAX_PHOTO_BYTES, save_upload)
from .stats import compute_player_stats, compute_best11, player_public, player_full
from .complete import router as complete_router, log_audit, notify_academy
from .roles import router as roles_router

Base.metadata.create_all(bind=engine)
# /docs is disabled in production (#27 optional); local dev keeps it.
_IS_PROD = bool(os.environ.get("RENDER")) or bool(
    os.environ.get("DATABASE_URL") and not os.environ.get("DATABASE_URL", "").startswith("sqlite"))
app = FastAPI(title="Cricket Sphere", version="1.0.0",
              docs_url=None if _IS_PROD else "/docs",
              redoc_url=None if _IS_PROD else "/redoc")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                   allow_headers=["*"])
app.include_router(complete_router)
app.include_router(roles_router)
UPLOADS = Path(__file__).resolve().parent.parent / "uploads"
UPLOADS.mkdir(exist_ok=True)

# ---------- Auth ----------
@app.post("/api/auth/login", response_model=schemas.TokenOut)
def login(body: schemas.LoginIn, request: Request, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    ip = request.client.host if request.client else "unknown"
    check_auth_rate_limit(ip, email)
    u = db.query(models.User).filter(models.User.email == email).first()
    if not u or not verify_password(body.password, u.hashed_password):
        record_auth_failure(ip, email)
        raise HTTPException(401, "Invalid email or password")
    clear_auth_failures(ip, email)
    return {"access_token": create_access_token(u.id), "name": u.name,
            "role": u.role, "academy_id": u.academy_id,
            "player_id": u.player_id}


@app.get("/api/auth/me")
def me(user: models.User = Depends(get_current_user),
       db: Session = Depends(get_db)):
    acad = db.get(models.Academy, user.academy_id) if user.academy_id else None
    return {"id": user.id, "name": user.name, "email": user.email,
            "role": user.role, "academy_id": user.academy_id,
            "player_id": user.player_id,
            "academy_name": acad.name if acad else ""}


# ---------- Dashboard ----------
@app.get("/api/dashboard")
def dashboard(age_group: str = "U16", db: Session = Depends(get_db),
              user: models.User = Depends(get_current_user)):
    players = db.query(models.Player).filter(
        models.Player.academy_id == user.academy_id).all()
    # Player / Parent (view-only): dashboard is only about their own player.
    if user.role in ("player", "parent"):
        players = [p for p in players if p.id == user.player_id]
        if not players:
            return {"squad": {"total": 0, "by_status": {}, "by_role": {}},
                    "top_batters": [], "top_bowlers": [], "top_fielders": [],
                    "recent_matches": [], "next_match": None, "best11": None,
                    "pending_requests": 0, "alerts": [],
                    "my_player_id": user.player_id}
    if age_group and age_group != "All":
        players = [p for p in players if p.age_group == age_group]
    by_status = {s: sum(1 for p in players if p.status == s) for s in models.STATUSES}
    by_role = {r: sum(1 for p in players if p.role == r) for r in models.ROLES}
    scored = [(p, compute_player_stats(db, p.id)) for p in players]
    top_batters = sorted([x for x in scored if x[0].role in
                          ("Batter", "Wicket-keeper Batter", "All-rounder")],
                         key=lambda x: (x[1]["runs"], x[1]["batting_avg"]),
                         reverse=True)[:5]
    top_bowlers = sorted([x for x in scored if x[1]["wickets"] > 0],
                         key=lambda x: (x[1]["wickets"], -x[1]["economy"]),
                         reverse=True)[:5]
    top_fielders = sorted(scored, key=lambda x: x[1]["fielding_points"],
                          reverse=True)[:5]
    matches = (db.query(models.Match).filter(
        models.Match.academy_id == user.academy_id,
        models.Match.status == "completed")
        .order_by(models.Match.date.desc()).limit(5).all())
    if user.role in ("player", "parent") and user.player_id:
        played = {s.match_id for s in db.query(models.PlayerMatchStat).filter(
            models.PlayerMatchStat.player_id == user.player_id).all()}
        matches = [m for m in matches if m.id in played]
    if age_group and age_group != "All":
        matches = [m for m in matches if m.age_group == age_group]
    nxt = (db.query(models.Match).filter(
        models.Match.academy_id == user.academy_id,
        models.Match.status == "scheduled", models.Match.date >= date.today())
        .order_by(models.Match.date).first())
    pending = db.query(models.MatchRequest).filter(
        models.MatchRequest.to_academy_id == user.academy_id,
        models.MatchRequest.status == "pending").count()
    best11 = (None if user.role in ("player", "parent") else
              compute_best11(db, user.academy_id, age_group) if age_group != "All" else None)
    return {
        "my_player_id": user.player_id,
        "squad": {"total": len(players), "by_status": by_status, "by_role": by_role},
        "top_batters": [{"id": p.id, "name": p.name, "runs": s["runs"],
                         "batting_avg": s["batting_avg"],
                         "form_runs_last5": s["form_runs_last5"]} for p, s in top_batters],
        "top_bowlers": [{"id": p.id, "name": p.name, "wickets": s["wickets"],
                         "economy": s["economy"]} for p, s in top_bowlers],
        "top_fielders": [{"id": p.id, "name": p.name,
                          "fielding_points": s["fielding_points"],
                          "catches": s["catches"]} for p, s in top_fielders],
        "recent_matches": [{"id": m.id, "opponent": m.opponent_name, "date": str(m.date),
                            "result": m.result, "own_score": m.own_score,
                            "opponent_score": m.opponent_score, "status": m.status,
                            "format": m.format} for m in matches],
        "next_match": ({"id": nxt.id, "opponent": nxt.opponent_name,
                        "date": str(nxt.date), "venue": nxt.venue,
                        "format": nxt.format} if nxt else None),
        "best11": best11,
        "pending_requests": pending,
        "alerts": [f"{p.name} is {p.status}" + (
            f" — expected back {p.expected_return_date}" if p.expected_return_date else "")
                   for p in players if p.status != "Available"],
    }


# ---------- Players ----------
@app.get("/api/players")
def list_players(q: str = "", age_group: str = "", role: str = "",
                 status: str = "", db: Session = Depends(get_db),
                 user: models.User = Depends(get_current_user)):
    # Player / Parent: only their own linked player, never the squad list.
    if user.role in ("player", "parent"):
        if not user.player_id:
            return []
        p = db.get(models.Player, user.player_id)
        return [player_full(db, p)] if p else []
    query = db.query(models.Player).filter(models.Player.academy_id == user.academy_id)
    if q:
        query = query.filter(models.Player.name.ilike(f"%{q}%"))
    if age_group:
        query = query.filter(models.Player.age_group == age_group)
    if role:
        query = query.filter(models.Player.role == role)
    if status:
        query = query.filter(models.Player.status == status)
    return [player_full(db, p) for p in query.order_by(models.Player.name).all()]


@app.post("/api/players", status_code=201)
def create_player(body: schemas.PlayerIn, db: Session = Depends(get_db),
                  user: models.User = Depends(require_roles(
                      "academy_head", "head_coach", "assistant_coach"))):
    p = models.Player(academy_id=user.academy_id, **body.model_dump())
    db.add(p); db.commit(); db.refresh(p)
    return player_full(db, p)


@app.get("/api/players/{player_id}")
def get_player(player_id: int, db: Session = Depends(get_db),
               user: models.User = Depends(get_current_user)):
    p = db.get(models.Player, player_id)
    if not p:
        raise HTTPException(404, "Player not found")
    if user.role in ("player", "parent") and user.player_id != player_id:
        raise HTTPException(403, "Players can only view their own profile")
    if p.academy_id == user.academy_id:
        return player_full(db, p)
    return player_public(db, p)  # other academy: view-only, public fields


@app.put("/api/players/{player_id}")
def update_player(player_id: int, body: schemas.PlayerUpdate,
                  db: Session = Depends(get_db),
                  user: models.User = Depends(require_roles(
                      "academy_head", "head_coach", "assistant_coach"))):
    p = db.get(models.Player, player_id)
    if not p:
        raise HTTPException(404, "Player not found")
    require_same_academy(user, p.academy_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    db.commit()
    return player_full(db, p)


@app.delete("/api/players/{player_id}")
def delete_player(player_id: int, db: Session = Depends(get_db),
                  user: models.User = Depends(require_roles(
                      "academy_head", "head_coach"))):
    p = db.get(models.Player, player_id)
    if not p:
        raise HTTPException(404, "Player not found")
    require_same_academy(user, p.academy_id)
    # Explicit cascade (#7): deleting a player with history used to 500
    # with an IntegrityError (fitness_records.player_id NOT NULL). Stats
    # and fitness go via the ORM cascade on Player; the rest are removed
    # here first (coach notes, fitness tests, rehab, attendance,
    # watchlist, invite codes, linked player/parent logins).
    db.query(models.PlayerMatchStat).filter(models.PlayerMatchStat.player_id == player_id).delete()
    db.query(models.FitnessRecord).filter(models.FitnessRecord.player_id == player_id).delete()
    db.query(models.CoachNote).filter(models.CoachNote.player_id == player_id).delete()
    db.query(models.FitnessTest).filter(models.FitnessTest.player_id == player_id).delete()
    db.query(models.RehabRecord).filter(models.RehabRecord.player_id == player_id).delete()
    db.query(models.Attendance).filter(models.Attendance.player_id == player_id).delete()
    db.query(models.WatchlistItem).filter(models.WatchlistItem.player_id == player_id).delete()
    db.query(models.InviteCode).filter(models.InviteCode.player_id == player_id).delete()
    db.query(models.User).filter(models.User.player_id == player_id).delete()
    db.query(models.Match).filter(models.Match.player_of_match_id == player_id).update(
        {models.Match.player_of_match_id: None})
    db.delete(p); db.commit()
    return {"ok": True}


@app.post("/api/players/{player_id}/fitness")
def update_fitness(player_id: int, body: schemas.FitnessIn,
                   db: Session = Depends(get_db),
                   user: models.User = Depends(require_roles(
                       "academy_head", "head_coach", "assistant_coach", "manager"))):
    p = db.get(models.Player, player_id)
    if not p:
        raise HTTPException(404, "Player not found")
    require_same_academy(user, p.academy_id)
    if body.status not in models.STATUSES:
        raise HTTPException(400, f"Status must be one of {models.STATUSES}")
    p.status = body.status
    p.injury_type = body.reason
    p.injury_date = body.injury_date or date.today()
    p.expected_return_date = body.expected_return_date
    db.add(models.FitnessRecord(
        player_id=p.id, status=body.status, reason=body.reason,
        date=body.injury_date or date.today(),
        expected_return_date=body.expected_return_date,
        note=body.note, updated_by=user.id))
    db.commit()
    log_audit(db, user, "fitness_updated", "player", p.id,
              f"{p.name}: {body.status} ({body.reason})")
    if body.status == "Injured":
        notify_academy(db, user.academy_id, f"{p.name} injured",
                       f"{body.reason or 'Injury reported'} — expected back {body.expected_return_date or 'TBC'}",
                       kind="injury")
    return player_full(db, p)


@app.get("/api/players/{player_id}/fitness")
def fitness_history(player_id: int, db: Session = Depends(get_db),
                    user: models.User = Depends(get_current_user)):
    p = db.get(models.Player, player_id)
    if not p:
        raise HTTPException(404, "Player not found")
    require_private_access(user, p)
    rows = (db.query(models.FitnessRecord)
            .filter(models.FitnessRecord.player_id == player_id)
            .order_by(models.FitnessRecord.date.desc()).all())
    return [{"id": r.id, "status": r.status, "reason": r.reason,
             "date": str(r.date),
             "expected_return_date": str(r.expected_return_date) if r.expected_return_date else None,
             "note": r.note} for r in rows]


@app.post("/api/players/{player_id}/photo")
def upload_photo(player_id: int, file: UploadFile = File(...),
                 db: Session = Depends(get_db),
                 user: models.User = Depends(require_roles(
                     "academy_head", "head_coach", "assistant_coach"))):
    p = db.get(models.Player, player_id)
    if not p:
        raise HTTPException(404, "Player not found")
    require_same_academy(user, p.academy_id)
    # Never trust the client filename (#15): extension from a fixed
    # allowlist, server-generated name — "../x" and ".exe" are rejected.
    ext = Path(file.filename or "").suffix.lower()
    if ext not in PHOTO_EXTS:
        raise HTTPException(400, f"Photo must be one of {sorted(PHOTO_EXTS)}")
    # Read in chunks and enforce the size limit before holding the whole
    # file — a huge upload is rejected early, not after buffering it all.
    data = bytearray()
    while True:
        chunk = file.file.read(1024 * 1024)
        if not chunk:
            break
        data.extend(chunk)
        if len(data) > MAX_PHOTO_BYTES:
            raise HTTPException(400, "Photo must be under 5MB")
    name = f"player_{player_id}_{secrets.token_hex(6)}{ext}"
    p.photo_path = save_upload(bytes(data), name, resource_type="image")
    db.commit()
    return {"photo_path": p.photo_path}


# ---------- Matches ----------
@app.get("/api/matches")
def list_matches(age_group: str = "", db: Session = Depends(get_db),
                 user: models.User = Depends(get_current_user)):
    q = db.query(models.Match).filter(models.Match.academy_id == user.academy_id)
    if age_group:
        q = q.filter(models.Match.age_group == age_group)
    out = []
    played = None
    if user.role in ("player", "parent") and user.player_id:
        played = {s.match_id for s in db.query(models.PlayerMatchStat).filter(
            models.PlayerMatchStat.player_id == user.player_id).all()}
    for m in q.order_by(models.Match.date.desc()).all():
        if played is not None and m.id not in played:
            continue
        stats = db.query(models.PlayerMatchStat).filter(
            models.PlayerMatchStat.match_id == m.id).all()
        out.append({"id": m.id, "opponent": m.opponent_name, "type": m.type,
                    "format": m.format, "date": str(m.date), "venue": m.venue,
                    "age_group": m.age_group, "result": m.result,
                    "own_score": m.own_score, "opponent_score": m.opponent_score,
                    "status": m.status, "players": len(stats)})
    return out


@app.get("/api/matches/{match_id}")
def get_match(match_id: int, db: Session = Depends(get_db),
              user: models.User = Depends(get_current_user)):
    m = db.get(models.Match, match_id)
    if not m or m.academy_id != user.academy_id:
        raise HTTPException(404, "Match not found")
    if user.role in ("player", "parent") and user.player_id:
        played = db.query(models.PlayerMatchStat).filter(
            models.PlayerMatchStat.match_id == match_id,
            models.PlayerMatchStat.player_id == user.player_id).first()
        if not played:
            raise HTTPException(403, "Players can only view matches they played in")
    rows = db.query(models.PlayerMatchStat).filter(
        models.PlayerMatchStat.match_id == match_id).all()
    return {"id": m.id, "opponent": m.opponent_name, "type": m.type,
            "format": m.format, "date": str(m.date), "venue": m.venue,
            "age_group": m.age_group, "result": m.result,
            "own_score": m.own_score, "opponent_score": m.opponent_score,
            "status": m.status,
            "player_stats": [{"player_id": r.player_id,
                              "player_name": (db.get(models.Player, r.player_id).name
                                              if db.get(models.Player, r.player_id) else "?"),
                              "runs": r.runs, "balls": r.balls, "fours": r.fours,
                              "sixes": r.sixes, "is_out": r.is_out,
                              "overs": r.overs, "wickets": r.wickets,
                              "runs_conceded": r.runs_conceded,
                              "catches": r.catches, "run_outs": r.run_outs,
                              "stumpings": r.stumpings} for r in rows]}


@app.post("/api/matches", status_code=201)
def create_match(body: schemas.MatchIn, db: Session = Depends(get_db),
                 user: models.User = Depends(require_roles(
                     "academy_head", "head_coach", "assistant_coach", "manager"))):
    # Server-side guard: Playing 11 must be Available, own academy, right age group.
    if body.player_stats:
        ids = [s.player_id for s in body.player_stats]
        if len(ids) != len(set(ids)):
            raise HTTPException(400, "The same player appears twice in the Playing 11")
        if len(ids) > 11:
            raise HTTPException(400, "A Playing 11 can have at most 11 players")
        players = db.query(models.Player).filter(models.Player.id.in_(ids)).all()
        by_id = {p.id: p for p in players}
        if len(players) != len(set(ids)):
            raise HTTPException(400, "Unknown player in Playing 11")
        for s in body.player_stats:
            p = by_id[s.player_id]
            if p.academy_id != user.academy_id:
                raise HTTPException(403, f"{p.name} is not in your academy")
            if p.status != "Available":
                raise HTTPException(400, f"{p.name} is {p.status} — cannot be in Playing 11")
            if p.age_group != body.age_group:
                raise HTTPException(400, f"{p.name} is {p.age_group}, not {body.age_group}")
    if body.player_of_match_id is not None and body.player_of_match_id not in [s.player_id for s in body.player_stats]:
        raise HTTPException(400, "player_of_match must be one of the Playing 11")
    if body.opponent_academy_id is not None and not db.get(models.Academy, body.opponent_academy_id):
        raise HTTPException(404, "Opponent academy not found")
    m = models.Match(academy_id=user.academy_id, created_by=user.id,
                     opponent_name=body.opponent_name,
                     opponent_academy_id=body.opponent_academy_id,
                     type=body.type, format=body.format, overs=body.overs,
                     date=body.date, venue=body.venue, age_group=body.age_group,
                     result=body.result, own_score=body.own_score,
                     opponent_score=body.opponent_score,
                     player_of_match_id=body.player_of_match_id,
                     status=body.status)
    db.add(m); db.flush()
    for s in body.player_stats:
        db.add(models.PlayerMatchStat(match_id=m.id, academy_id=user.academy_id,
                                      **s.model_dump()))
    db.commit()
    log_audit(db, user, "match_created", "match", m.id,
              f"vs {body.opponent_name} ({body.format}, {body.age_group}) — {len(body.player_stats)} players")
    return {"id": m.id, "status": m.status}


# ---------- Best 11 ----------
@app.get("/api/best11")
def best11(age_group: str = "U16", db: Session = Depends(get_db),
           user: models.User = Depends(require_roles(*COACH_ROLES))):
    return compute_best11(db, user.academy_id, age_group)


# ---------- Search other academies (public only) ----------
@app.get("/api/academies/search")
def search_academies(q: str = "", db: Session = Depends(get_db),
                     user: models.User = Depends(get_current_user)):
    query = db.query(models.Academy)
    if q:
        query = query.filter(or_(models.Academy.name.ilike(f"%{q}%"),
                                 models.Academy.location.ilike(f"%{q}%"),
                                 models.Academy.city.ilike(f"%{q}%")))
    return [{"id": a.id, "name": a.name, "location": a.location, "city": a.city,
             "age_groups": a.age_groups,
             "players": db.query(models.Player).filter(
                 models.Player.academy_id == a.id).count()}
            for a in query.all()]


@app.get("/api/public/players")
def public_players(q: str = "", age_group: str = "", role: str = "",
                   academy_id: int = 0, db: Session = Depends(get_db),
                   user: models.User = Depends(get_current_user)):
    if user.role in ("player", "parent"):
        raise HTTPException(403, "Players cannot browse the full squad of other academies")
    query = db.query(models.Player)
    if academy_id:
        query = query.filter(models.Player.academy_id == academy_id)
    if q:
        query = query.filter(models.Player.name.ilike(f"%{q}%"))
    if age_group:
        query = query.filter(models.Player.age_group == age_group)
    if role:
        query = query.filter(models.Player.role == role)
    return [player_public(db, p) for p in query.order_by(models.Player.name).all()]


# ---------- Match requests ----------
@app.post("/api/match-requests", status_code=201)
def send_request(body: schemas.MatchRequestIn, db: Session = Depends(get_db),
                 user: models.User = Depends(require_roles(
                     "academy_head", "head_coach"))):
    if body.to_academy_id == user.academy_id:
        raise HTTPException(400, "Cannot send a match request to your own academy")
    if not db.get(models.Academy, body.to_academy_id):
        raise HTTPException(404, "Academy not found")
    r = models.MatchRequest(from_academy_id=user.academy_id,
                            to_academy_id=body.to_academy_id,
                            awaiting_academy_id=body.to_academy_id,
                            proposed_date=body.proposed_date, format=body.format,
                            age_group=body.age_group, venue=body.venue,
                            message=body.message, created_by=user.id)
    db.add(r); db.commit(); db.refresh(r)
    return {"id": r.id, "status": r.status}


@app.get("/api/match-requests")
def list_requests(direction: str = "received", db: Session = Depends(get_db),
                  user: models.User = Depends(require_roles(*COACH_ROLES))):
    col = (models.MatchRequest.to_academy_id if direction == "received"
           else models.MatchRequest.from_academy_id)
    rows = db.query(models.MatchRequest).filter(col == user.academy_id).order_by(
        models.MatchRequest.created_at.desc()).all()
    out = []
    for r in rows:
        other_id = r.from_academy_id if direction == "received" else r.to_academy_id
        other = db.get(models.Academy, other_id)
        out.append({"id": r.id, "from_academy_id": r.from_academy_id,
                    "to_academy_id": r.to_academy_id,
                    "awaiting_academy_id": r.awaiting_academy_id or r.to_academy_id,
                    "other_academy": other.name if other else "?",
                    "proposed_date": str(r.proposed_date), "format": r.format,
                    "age_group": r.age_group, "venue": r.venue,
                    "message": r.message, "status": r.status})
    return out


@app.post("/api/match-requests/{req_id}/respond")
def respond_request(req_id: int, body: schemas.MatchRequestRespond,
                   db: Session = Depends(get_db),
                   user: models.User = Depends(require_roles(
                       "academy_head", "head_coach"))):
    r = db.get(models.MatchRequest, req_id)
    # Only the academy whose turn it is (awaiting_academy_id) can respond.
    # Legacy rows have awaiting_academy_id NULL — they fall back to the
    # receiver (to_academy_id), the old behaviour.
    awaiting = r.awaiting_academy_id or r.to_academy_id if r else None
    if not r or awaiting != user.academy_id:
        raise HTTPException(404, "Match request not found")
    if r.status != "pending":
        raise HTTPException(400, f"Request already {r.status}")
    if body.action == "reject":
        r.status = "rejected"
    elif body.action == "propose":
        if not body.proposed_date:
            raise HTTPException(400, "proposed_date is required to propose")
        r.proposed_date = body.proposed_date
        # Turn passes to the other side, so the proposer can be answered.
        r.awaiting_academy_id = (r.from_academy_id if awaiting == r.to_academy_id
                                 else r.to_academy_id)
        # stays pending, with the new date — the other side sees the update
    elif body.action == "accept":
        r.status = "accepted"
        other = db.get(models.Academy, r.from_academy_id)
        # One scheduled Match for THIS academy; the other academy sees
        # the same fixture via its own scheduled match created by its coach
        # (or via this shared record — we create the mirror here too).
        for acad_id, opp_id, opp_name in (
                (user.academy_id, r.from_academy_id, other.name if other else ""),
                (r.from_academy_id, user.academy_id,
                 db.get(models.Academy, user.academy_id).name)):
            db.add(models.Match(academy_id=acad_id, opponent_academy_id=opp_id,
                                opponent_name=opp_name, type="Inter-Academy",
                                format=r.format, overs=20, date=r.proposed_date,
                                venue=r.venue, age_group=r.age_group,
                                status="scheduled", created_by=user.id))
    else:
        raise HTTPException(400, "action must be accept / reject / propose")
    r.decided_by = user.id; r.decided_at = datetime.now(timezone.utc)
    db.commit()
    if body.action == "accept":
        notify_academy(db, r.from_academy_id,
                       "Match request accepted",
                       f"Your request vs {db.get(models.Academy, user.academy_id).name} on {r.proposed_date} was accepted.",
                       kind="match_request")
        log_audit(db, user, "match_request_accepted", "match_request", r.id,
                  f"Accepted request from academy {r.from_academy_id} for {r.proposed_date}")
    return {"id": r.id, "status": r.status, "proposed_date": str(r.proposed_date)}


# ---------- Uploads + Frontend (static, served last so /api wins) ----------
# /uploads MUST be mounted before the frontend mount (#6): the frontend
# mount at "/" otherwise swallows /uploads/... and every photo/video 404s.
FRONTEND = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/uploads", StaticFiles(directory=str(UPLOADS)), name="uploads")
if FRONTEND.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND), html=True), name="frontend")
