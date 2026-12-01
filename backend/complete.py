"""Complete-build endpoints (Plan §17) — all add-ons in one module.

Kept as a separate router so the original main.py endpoints are
untouched. Helpers log_audit / notify_academy are imported by main.py
for match-creation and fitness-update audit entries.
"""
import io, os, re, secrets, shutil
from datetime import date, timedelta
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import Response
from sqlalchemy.orm import Session
from sqlalchemy import or_

from .database import get_db
from . import models, schemas
from .auth import (get_current_user, require_roles, require_same_academy,
                   require_private_access, COACH_ROLES)
from .storage import VIDEO_EXTS, MAX_VIDEO_BYTES, save_upload
from .stats import compute_player_stats, player_public, player_full

router = APIRouter()
UPLOADS = Path(__file__).resolve().parent.parent / "uploads"
REHAB_STAGES = ["Rest", "Physio", "Light Nets", "Full Fitness"]
FITNESS_TEST_TYPES = {"Yo-Yo": "level", "30m Sprint": "seconds", "Catching": "catches/10"}


def log_audit(db: Session, user, action, entity_type="", entity_id=None, detail=""):
    try:
        db.add(models.AuditLog(academy_id=user.academy_id, user_id=user.id,
                               user_name=user.name, action=action,
                               entity_type=entity_type, entity_id=entity_id,
                               detail=detail))
        db.commit()
    except Exception:
        db.rollback()


def notify_academy(db: Session, academy_id: int, title: str, body: str = "",
                   kind: str = "info", user_id=None):
    try:
        db.add(models.Notification(academy_id=academy_id, user_id=user_id,
                                   title=title, body=body, kind=kind))
        db.commit()
    except Exception:
        db.rollback()


def _own_player(db, player_id, user):
    p = db.get(models.Player, player_id)
    if not p:
        raise HTTPException(404, "Player not found")
    require_same_academy(user, p.academy_id)
    return p


def _missed_practices(db, academy_id):
    """player_id -> count of absent Practice sessions (all time)."""
    rows = db.query(models.Attendance).filter(
        models.Attendance.academy_id == academy_id,
        models.Attendance.session_type == "Practice",
        models.Attendance.present == False).all()  # noqa: E712
    out = {}
    for r in rows:
        out[r.player_id] = out.get(r.player_id, 0) + 1
    return out


# ---------- 1. Coach private notes ----------
@router.post("/api/players/{player_id}/notes", status_code=201)
def add_note(player_id: int, body: schemas.NoteIn, db: Session = Depends(get_db),
             user: models.User = Depends(require_roles("academy_head", "head_coach", "assistant_coach"))):
    p = _own_player(db, player_id, user)
    n = models.CoachNote(player_id=p.id, academy_id=user.academy_id,
                         author_id=user.id, note=body.note)
    db.add(n); db.commit(); db.refresh(n)
    return {"id": n.id, "player_id": p.id, "author": user.name,
            "note": n.note, "created_at": str(n.created_at)}


@router.get("/api/players/{player_id}/notes")
def list_notes(player_id: int, db: Session = Depends(get_db),
               user: models.User = Depends(require_roles(*COACH_ROLES))):
    p = _own_player(db, player_id, user)  # own academy only — never public
    rows = db.query(models.CoachNote).filter(
        models.CoachNote.player_id == player_id).order_by(
        models.CoachNote.created_at.desc()).all()
    return [{"id": r.id, "author_id": r.author_id, "note": r.note,
             "created_at": str(r.created_at)} for r in rows]


@router.delete("/api/notes/{note_id}")
def delete_note(note_id: int, db: Session = Depends(get_db),
                user: models.User = Depends(require_roles("academy_head", "head_coach"))):
    n = db.get(models.CoachNote, note_id)
    if not n:
        raise HTTPException(404, "Note not found")
    require_same_academy(user, n.academy_id)
    db.delete(n); db.commit()
    return {"ok": True}


# ---------- 2. Player comparison ----------
@router.get("/api/compare")
def compare(player1: int, player2: int, db: Session = Depends(get_db),
            user: models.User = Depends(require_roles(*COACH_ROLES))):
    ps = []
    for pid in (player1, player2):
        p = db.get(models.Player, pid)
        if not p:
            raise HTTPException(404, f"Player {pid} not found")
        ps.append(p)
    if ps[0].age_group != ps[1].age_group or ps[0].role != ps[1].role:
        raise HTTPException(400, "Compare players from the same age group and role")
    out = []
    for p in ps:
        d = player_public(db, p) if p.academy_id != user.academy_id else player_full(db, p)
        out.append(d)
    return {"players": out}


# ---------- 3. Watchlist ----------
@router.post("/api/watchlist", status_code=201)
def add_watchlist(body: schemas.WatchlistIn, db: Session = Depends(get_db),
                  user: models.User = Depends(get_current_user)):
    p = db.get(models.Player, body.player_id)
    if not p:
        raise HTTPException(404, "Player not found")
    if p.academy_id == user.academy_id:
        raise HTTPException(400, "Watchlist is for players from other academies")
    ex = db.query(models.WatchlistItem).filter(
        models.WatchlistItem.user_id == user.id,
        models.WatchlistItem.player_id == p.id).first()
    if ex:
        return {"id": ex.id, "player_id": p.id, "already": True}
    w = models.WatchlistItem(user_id=user.id, academy_id=user.academy_id, player_id=p.id)
    db.add(w); db.commit(); db.refresh(w)
    return {"id": w.id, "player_id": p.id}


@router.get("/api/watchlist")
def list_watchlist(db: Session = Depends(get_db),
                   user: models.User = Depends(get_current_user)):
    rows = db.query(models.WatchlistItem).filter(
        models.WatchlistItem.user_id == user.id).all()
    out = []
    for w in rows:
        p = db.get(models.Player, w.player_id)
        if p:
            out.append({"id": w.id, "player": player_public(db, p),
                        "added": str(w.created_at)})
    return out


@router.delete("/api/watchlist/{player_id}")
def remove_watchlist(player_id: int, db: Session = Depends(get_db),
                     user: models.User = Depends(get_current_user)):
    w = db.query(models.WatchlistItem).filter(
        models.WatchlistItem.user_id == user.id,
        models.WatchlistItem.player_id == player_id).first()
    if not w:
        raise HTTPException(404, "Not in watchlist")
    db.delete(w); db.commit()
    return {"ok": True}


# ---------- 4. PDF report for parents ----------
_FONTS = Path(__file__).resolve().parent / "fonts"


def _pdf_safe(s: str) -> str:
    """Strip characters neither bundled font can render (emoji, other
    scripts) so the PDF never crashes with FPDFUnicodeEncodingException.
    DejaVu covers Latin/Greek/Cyrillic/punctuation (incl. em dash);
    Noto Sans Kannada covers Kannada. Anything else becomes "?"."""
    out = []
    for ch in str(s or ""):
        o = ord(ch)
        if o < 0x20:
            continue
        if 0x0C80 <= o <= 0x0CFF or o <= 0x2FFF:
            out.append(ch)
        else:
            out.append("?")
    return "".join(out)


def _pdf_font(pdf, style: str, size: int, text: str = ""):
    """Pick the font for this cell: Kannada font when the text has any
    Kannada characters (Noto Sans Kannada also carries basic Latin),
    DejaVu otherwise."""
    family = "Kannada" if any(0x0C80 <= ord(c) <= 0x0CFF for c in text) else "DejaVu"
    pdf.set_font(family, style, size)


@router.get("/api/players/{player_id}/report.pdf")
def player_report_pdf(player_id: int, db: Session = Depends(get_db),
                      user: models.User = Depends(get_current_user)):
    from fpdf import FPDF
    p = db.get(models.Player, player_id)
    if not p:
        raise HTTPException(404, "Player not found")
    # Player/parent accounts may only get their OWN report (#3); other
    # academies get the public view only, with no fitness history.
    if user.role in ("player", "parent") and user.player_id != p.id:
        raise HTTPException(403, "You can only download your own report")
    own = p.academy_id == user.academy_id
    if own:
        require_private_access(user, p)
    st = compute_player_stats(db, p.id)
    academy = db.get(models.Academy, p.academy_id)
    fit = db.query(models.FitnessRecord).filter(
        models.FitnessRecord.player_id == p.id).order_by(
        models.FitnessRecord.date.desc()).limit(5).all()
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    # Unicode fonts (#8): DejaVu for Latin (em dash etc.), Noto Sans
    # Kannada for Kannada names. Limit: without uharfbuzz installed,
    # fpdf2 does not do Indic text shaping, so Kannada conjuncts may
    # render as separate glyphs rather than ligatures — readable, but
    # not typographically perfect.
    pdf.add_font("DejaVu", "", str(_FONTS / "DejaVuSans.ttf"))
    pdf.add_font("DejaVu", "B", str(_FONTS / "DejaVuSans-Bold.ttf"))
    if (_FONTS / "NotoSansKannada-Regular.ttf").exists():
        pdf.add_font("Kannada", "", str(_FONTS / "NotoSansKannada-Regular.ttf"))

    def cell(text, size=11, style="", h=7):
        text = _pdf_safe(text)
        _pdf_font(pdf, style, size, text)
        pdf.cell(0, h, text, new_x="LMARGIN", new_y="NEXT")

    pdf.add_page()
    cell("Player Report", size=18, style="B", h=12)
    cell(f"{p.name}  |  {p.role}  |  {p.age_group}", size=12)
    cell(f"Academy: {academy.name if academy else ''}  |  {p.batting_style}  |  {p.bowling_style}", size=12, h=8)
    pdf.ln(4)
    cell("Career summary (from match entries only)", size=13, style="B", h=10)
    for line in [
        f"Matches: {st['matches']}   Innings: {st['innings']}   Runs: {st['runs']}   Highest: {st['highest']}",
        f"Batting average: {st['batting_avg']}   Strike rate: {st['strike_rate']}   50s: {st['fifties']}   100s: {st['hundreds']}",
        f"Wickets: {st['wickets']}   Best bowling: {st['best_bowling']}   Economy: {st['economy']}   Bowling avg: {st['bowling_avg']}",
        f"Catches: {st['catches']}   Run-outs: {st['run_outs']}   Stumpings: {st['stumpings']}",
        f"Form (last 5): {st['form_runs_last5']} runs, {st['form_wickets_last5']} wickets",
    ]:
        cell(line)
    pdf.ln(4)
    cell("Match by match (latest first)", size=13, style="B", h=10)
    for h in st["history"][:10]:
        cell(f"{h['date']} vs {h['opponent']}: {h['runs']} runs, {h['wickets']} wickets, {h['result']}", size=10, h=6)
    if own:
        pdf.ln(4)
        cell("Fitness history", size=13, style="B", h=10)
        cell(f"Current status: {p.status}" + (f" ({p.injury_type})" if p.injury_type else ""), size=10)
        for r in fit:
            cell(f"{r.date}: {r.status} - {r.reason} {r.note or ''}", size=10, h=6)
    data = bytes(pdf.output())
    return Response(content=data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="player_{p.id}_report.pdf"'})


# ---------- 5. Audit log ----------
@router.get("/api/audit-log")
def audit_log(limit: int = 50, db: Session = Depends(get_db),
              user: models.User = Depends(require_roles(*COACH_ROLES))):
    rows = db.query(models.AuditLog).filter(
        models.AuditLog.academy_id == user.academy_id).order_by(
        models.AuditLog.created_at.desc()).limit(limit).all()
    return [{"id": r.id, "user": r.user_name, "action": r.action,
             "entity_type": r.entity_type, "entity_id": r.entity_id,
             "detail": r.detail, "created_at": str(r.created_at)} for r in rows]


# ---------- 6. Calendar ----------
@router.get("/api/calendar")
def calendar(db: Session = Depends(get_db),
             user: models.User = Depends(get_current_user)):
    events = []
    for m in db.query(models.Match).filter(
            models.Match.academy_id == user.academy_id,
            models.Match.status == "scheduled",
            models.Match.date >= date.today()).order_by(models.Match.date).all():
        events.append({"id": f"match-{m.id}", "title": f"Match vs {m.opponent_name}",
                       "event_type": "Match", "event_date": str(m.date),
                       "venue": m.venue, "age_group": m.age_group, "note": m.format})
    for e in db.query(models.CalendarEvent).filter(
            models.CalendarEvent.academy_id == user.academy_id,
            models.CalendarEvent.event_date >= date.today()).order_by(
            models.CalendarEvent.event_date).all():
        events.append({"id": f"event-{e.id}", "title": e.title, "event_type": e.event_type,
                       "event_date": str(e.event_date), "venue": e.venue,
                       "age_group": e.age_group, "note": e.note})
    for t in db.query(models.TrialPlayer).filter(
            models.TrialPlayer.academy_id == user.academy_id,
            models.TrialPlayer.trial_date >= date.today()).order_by(
            models.TrialPlayer.trial_date).all():
        events.append({"id": f"trial-{t.id}", "title": f"Trial: {t.name}",
                       "event_type": "Trial", "event_date": str(t.trial_date),
                       "venue": "", "age_group": t.age_group, "note": t.role})
    events.sort(key=lambda x: x["event_date"])
    return events


@router.post("/api/calendar-events", status_code=201)
def add_event(body: schemas.CalendarEventIn, db: Session = Depends(get_db),
              user: models.User = Depends(require_roles("academy_head", "head_coach", "assistant_coach"))):
    e = models.CalendarEvent(academy_id=user.academy_id, **body.model_dump())
    db.add(e); db.commit(); db.refresh(e)
    return {"id": e.id, "title": e.title, "event_type": e.event_type,
            "event_date": str(e.event_date)}


# ---------- 7. Fitness tests ----------
@router.post("/api/players/{player_id}/fitness-tests", status_code=201)
def add_fitness_test(player_id: int, body: schemas.FitnessTestIn,
                     db: Session = Depends(get_db),
                     user: models.User = Depends(require_roles("academy_head", "head_coach", "assistant_coach"))):
    p = _own_player(db, player_id, user)
    unit = FITNESS_TEST_TYPES.get(body.test_type, body.unit or "")
    t = models.FitnessTest(player_id=p.id, academy_id=user.academy_id,
                           test_date=body.test_date, test_type=body.test_type,
                           score=body.score, unit=unit, note=body.note)
    db.add(t); db.commit(); db.refresh(t)
    return {"id": t.id, "test_type": t.test_type, "score": t.score, "unit": t.unit,
            "test_date": str(t.test_date)}


@router.get("/api/players/{player_id}/fitness-tests")
def list_fitness_tests(player_id: int, db: Session = Depends(get_db),
                       user: models.User = Depends(get_current_user)):
    p = db.get(models.Player, player_id)
    if not p:
        raise HTTPException(404, "Player not found")
    require_private_access(user, p)
    rows = db.query(models.FitnessTest).filter(
        models.FitnessTest.player_id == player_id).order_by(
        models.FitnessTest.test_date).all()
    return [{"id": r.id, "test_type": r.test_type, "score": r.score,
             "unit": r.unit, "test_date": str(r.test_date), "note": r.note} for r in rows]


# ---------- 8. Injury rehab tracker ----------
@router.post("/api/players/{player_id}/rehab", status_code=201)
def add_rehab(player_id: int, body: schemas.RehabIn, db: Session = Depends(get_db),
              user: models.User = Depends(require_roles("academy_head", "head_coach", "assistant_coach"))):
    p = _own_player(db, player_id, user)
    if body.stage not in REHAB_STAGES:
        raise HTTPException(400, f"Stage must be one of {REHAB_STAGES}")
    r = models.RehabRecord(player_id=p.id, academy_id=user.academy_id,
                           stage=body.stage, injury_type=body.injury_type or p.injury_type,
                           start_date=body.start_date,
                           expected_return_date=body.expected_return_date,
                           note=body.note, updated_by=user.id)
    db.add(r)
    # Keep the player status in step: Full Fitness -> Available, else Recovering/Injured.
    if body.stage == "Full Fitness":
        p.status = "Available"
        p.expected_return_date = body.expected_return_date
    elif body.stage in ("Rest", "Physio"):
        p.status = "Injured"
        p.expected_return_date = body.expected_return_date
    else:
        p.status = "Recovering"
        p.expected_return_date = body.expected_return_date
    db.commit(); db.refresh(r)
    log_audit(db, user, "rehab_updated", "player", p.id,
              f"{p.name}: rehab stage {body.stage}")
    return {"id": r.id, "stage": r.stage, "player_status": p.status,
            "expected_return_date": str(r.expected_return_date) if r.expected_return_date else None}


@router.get("/api/players/{player_id}/rehab")
def list_rehab(player_id: int, db: Session = Depends(get_db),
               user: models.User = Depends(get_current_user)):
    p = db.get(models.Player, player_id)
    if not p:
        raise HTTPException(404, "Player not found")
    require_private_access(user, p)
    rows = db.query(models.RehabRecord).filter(
        models.RehabRecord.player_id == player_id).order_by(
        models.RehabRecord.start_date.desc()).all()
    return [{"id": r.id, "stage": r.stage, "injury_type": r.injury_type,
             "start_date": str(r.start_date),
             "expected_return_date": str(r.expected_return_date) if r.expected_return_date else None,
             "note": r.note} for r in rows]


# ---------- 9. Leaderboards / Player of the Month ----------
@router.get("/api/leaderboards")
def leaderboards(month: str = "", age_group: str = "U16", db: Session = Depends(get_db),
                 user: models.User = Depends(get_current_user)):
    from .models import PlayerMatchStat, Match
    if not month:
        month = date.today().strftime("%Y-%m")
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise HTTPException(400, "month must be YYYY-MM, e.g. 2026-11")
    y, m = int(month[:4]), int(month[5:7])
    start = date(y, m, 1)
    end = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
    rows = (db.query(PlayerMatchStat, Match)
            .join(Match, PlayerMatchStat.match_id == Match.id)
            .filter(PlayerMatchStat.academy_id == user.academy_id,
                    Match.date >= start, Match.date < end).all())
    agg = {}
    for s, mtch in rows:
        p = db.get(models.Player, s.player_id)
        if not p or (age_group and age_group != "All" and p.age_group != age_group):
            continue
        a = agg.setdefault(p.id, {"id": p.id, "name": p.name, "runs": 0, "wickets": 0,
                                  "fielding": 0, "matches": 0})
        a["runs"] += s.runs; a["wickets"] += s.wickets
        a["fielding"] += s.catches + s.run_outs + s.stumpings; a["matches"] += 1
    vals = list(agg.values())
    return {"month": month, "age_group": age_group,
            "most_runs": sorted(vals, key=lambda x: x["runs"], reverse=True)[:5],
            "most_wickets": sorted(vals, key=lambda x: x["wickets"], reverse=True)[:5],
            "best_fielders": sorted(vals, key=lambda x: x["fielding"], reverse=True)[:5]}


# ---------- 10. Attendance ----------
@router.post("/api/attendance", status_code=201)
def mark_attendance(body: schemas.AttendanceIn, db: Session = Depends(get_db),
                    user: models.User = Depends(require_roles("academy_head", "head_coach", "assistant_coach", "manager"))):
    made = []
    for item in body.records:
        p = db.get(models.Player, item.player_id)
        if not p or p.academy_id != user.academy_id:
            continue
        ex = db.query(models.Attendance).filter(
            models.Attendance.player_id == p.id, models.Attendance.date == body.date,
            models.Attendance.session_type == body.session_type).first()
        if ex:
            ex.present = item.present; ex.session_name = body.session_name
        else:
            ex = models.Attendance(academy_id=user.academy_id, player_id=p.id,
                                   date=body.date, session_type=body.session_type,
                                   session_name=body.session_name, present=item.present,
                                   recorded_by=user.id)
            db.add(ex)
        made.append(p.id)
    db.commit()
    log_audit(db, user, "attendance_marked", "attendance", None,
              f"{len(made)} players, {body.session_type} on {body.date}")
    return {"marked": len(made), "date": str(body.date)}


@router.get("/api/attendance")
def list_attendance(attendance_date: str = "", session_type: str = "",
                    db: Session = Depends(get_db),
                    user: models.User = Depends(require_roles(*COACH_ROLES))):
    q = db.query(models.Attendance).filter(models.Attendance.academy_id == user.academy_id)
    if attendance_date:
        q = q.filter(models.Attendance.date == attendance_date)
    if session_type:
        q = q.filter(models.Attendance.session_type == session_type)
    out = []
    for r in q.order_by(models.Attendance.date.desc()).all():
        p = db.get(models.Player, r.player_id)
        out.append({"id": r.id, "player_id": r.player_id,
                    "player_name": p.name if p else "?", "date": str(r.date),
                    "session_type": r.session_type, "session_name": r.session_name,
                    "present": r.present})
    return out


@router.get("/api/attendance/missed")
def missed_attendance(db: Session = Depends(get_db),
                      user: models.User = Depends(require_roles(*COACH_ROLES))):
    missed = _missed_practices(db, user.academy_id)
    out = []
    for pid, count in missed.items():
        p = db.get(models.Player, pid)
        if p:
            out.append({"player_id": pid, "name": p.name, "age_group": p.age_group,
                        "missed_practices": count, "flagged": count >= 3})
    return sorted(out, key=lambda x: x["missed_practices"], reverse=True)


# ---------- 11. Video clip upload ----------
@router.post("/api/players/{player_id}/video")
def upload_video(player_id: int, file: UploadFile = File(...),
                 db: Session = Depends(get_db),
                 user: models.User = Depends(require_roles("academy_head", "head_coach", "assistant_coach"))):
    p = _own_player(db, player_id, user)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in VIDEO_EXTS:
        raise HTTPException(400, f"Video must be one of {sorted(VIDEO_EXTS)}")
    # Read in 1MB chunks and stop as soon as the 20MB limit is passed,
    # instead of buffering the whole file into memory first.
    data = bytearray()
    while True:
        chunk = file.file.read(1024 * 1024)
        if not chunk:
            break
        data.extend(chunk)
        if len(data) > MAX_VIDEO_BYTES:
            raise HTTPException(400, "Video must be under 20MB")
    name = f"player_{player_id}_clip_{secrets.token_hex(6)}{ext}"
    p.video_path = save_upload(bytes(data), name, resource_type="video")
    db.commit()
    return {"video_path": p.video_path, "size_bytes": len(data)}


# ---------- 12. Notifications ----------
@router.get("/api/notifications")
def list_notifications(db: Session = Depends(get_db),
                        user: models.User = Depends(get_current_user)):
    rows = db.query(models.Notification).filter(
        models.Notification.academy_id == user.academy_id,
        or_(models.Notification.user_id == None,  # noqa: E711
            models.Notification.user_id == user.id)).order_by(
        models.Notification.created_at.desc()).limit(30).all()
    read_ids = {x.notification_id for x in db.query(models.NotificationRead).filter(
        models.NotificationRead.user_id == user.id).all()}
    out = [{"id": r.id, "title": r.title, "body": r.body, "kind": r.kind,
            "is_read": r.id in read_ids, "created_at": str(r.created_at)} for r in rows]
    # Dynamic alert: a match tomorrow (computed, not stored — avoids duplicates).
    tomorrow = date.today() + timedelta(days=1)
    for m in db.query(models.Match).filter(
            models.Match.academy_id == user.academy_id,
            models.Match.status == "scheduled", models.Match.date == tomorrow).all():
        out.append({"id": 0, "title": f"Match tomorrow vs {m.opponent_name}",
                    "body": f"{m.format} at {m.venue or 'venue TBD'} ({m.age_group})",
                    "kind": "match_tomorrow", "is_read": False,
                    "created_at": str(date.today())})
    return out


@router.post("/api/notifications/{notif_id}/read")
def read_notification(notif_id: int, db: Session = Depends(get_db),
                      user: models.User = Depends(get_current_user)):
    n = db.get(models.Notification, notif_id)
    if not n or n.academy_id != user.academy_id:
        raise HTTPException(404, "Notification not found")
    if not db.query(models.NotificationRead).filter(
            models.NotificationRead.user_id == user.id,
            models.NotificationRead.notification_id == n.id).first():
        db.add(models.NotificationRead(user_id=user.id, notification_id=n.id))
        db.commit()
    return {"ok": True}


@router.post("/api/notifications/read-all")
def read_all_notifications(db: Session = Depends(get_db),
                           user: models.User = Depends(get_current_user)):
    # Per-user only (#18): mark the notifications visible to THIS user
    # as read for this user — never the whole academy's rows.
    rows = db.query(models.Notification).filter(
        models.Notification.academy_id == user.academy_id,
        or_(models.Notification.user_id == None,  # noqa: E711
            models.Notification.user_id == user.id)).all()
    have = {x.notification_id for x in db.query(models.NotificationRead).filter(
        models.NotificationRead.user_id == user.id).all()}
    for r in rows:
        if r.id not in have:
            db.add(models.NotificationRead(user_id=user.id, notification_id=r.id))
    db.commit()
    return {"ok": True}


# ---------- 13. Trials ----------
@router.post("/api/trials", status_code=201)
def create_trial(body: schemas.TrialIn, db: Session = Depends(get_db),
                 user: models.User = Depends(require_roles("academy_head", "head_coach", "assistant_coach"))):
    t = models.TrialPlayer(academy_id=user.academy_id, **body.model_dump())
    db.add(t); db.commit(); db.refresh(t)
    return {"id": t.id, "name": t.name, "status": t.status}


@router.get("/api/trials")
def list_trials(status: str = "", db: Session = Depends(get_db),
                user: models.User = Depends(require_roles(*COACH_ROLES))):
    q = db.query(models.TrialPlayer).filter(models.TrialPlayer.academy_id == user.academy_id)
    if status:
        q = q.filter(models.TrialPlayer.status == status)
    return [{"id": t.id, "name": t.name, "age_group": t.age_group, "role": t.role,
             "batting_style": t.batting_style, "bowling_style": t.bowling_style,
             "trial_date": str(t.trial_date), "status": t.status, "note": t.note,
             "converted_player_id": t.converted_player_id}
            for t in q.order_by(models.TrialPlayer.trial_date.desc()).all()]


@router.post("/api/trials/{trial_id}/decision")
def decide_trial(trial_id: int, body: schemas.TrialDecision, db: Session = Depends(get_db),
                 user: models.User = Depends(require_roles("academy_head", "head_coach"))):
    t = db.get(models.TrialPlayer, trial_id)
    if not t or t.academy_id != user.academy_id:
        raise HTTPException(404, "Trial not found")
    if body.status not in ("Applied", "Selected", "Rejected"):
        raise HTTPException(400, "status must be Applied / Selected / Rejected")
    t.status = body.status; db.commit()
    return {"id": t.id, "status": t.status}


@router.post("/api/trials/{trial_id}/convert", status_code=201)
def convert_trial(trial_id: int, db: Session = Depends(get_db),
                  user: models.User = Depends(require_roles("academy_head", "head_coach"))):
    t = db.get(models.TrialPlayer, trial_id)
    if not t or t.academy_id != user.academy_id:
        raise HTTPException(404, "Trial not found")
    if t.status != "Selected":
        raise HTTPException(400, "Only a Selected trial can be converted to a player")
    if t.converted_player_id:
        raise HTTPException(400, "Trial already converted")
    p = models.Player(academy_id=user.academy_id, name=t.name, dob=t.dob,
                      age_group=t.age_group, role=t.role,
                      batting_style=t.batting_style, bowling_style=t.bowling_style,
                      batting_position="Middle order",
                      joining_date=date.today(), status="Available")
    db.add(p); db.flush()
    t.converted_player_id = p.id; db.commit()
    log_audit(db, user, "trial_converted", "player", p.id, f"Trial {t.name} -> player {p.id}")
    return {"player_id": p.id, "name": p.name, "trial_id": t.id}


# ---------- 14. Announcements ----------
@router.post("/api/announcements", status_code=201)
def create_announcement(body: schemas.AnnouncementIn, db: Session = Depends(get_db),
                        user: models.User = Depends(require_roles("academy_head", "head_coach", "assistant_coach"))):
    a = models.Announcement(academy_id=user.academy_id, author_id=user.id,
                            author_name=user.name, title=body.title, body=body.body)
    db.add(a); db.commit(); db.refresh(a)
    return {"id": a.id, "title": a.title, "body": a.body}


@router.get("/api/announcements")
def list_announcements(db: Session = Depends(get_db),
                       user: models.User = Depends(get_current_user)):
    rows = db.query(models.Announcement).filter(
        models.Announcement.academy_id == user.academy_id).order_by(
        models.Announcement.created_at.desc()).limit(20).all()
    return [{"id": r.id, "title": r.title, "body": r.body,
             "author": r.author_name, "created_at": str(r.created_at)} for r in rows]


@router.delete("/api/announcements/{ann_id}")
def delete_announcement(ann_id: int, db: Session = Depends(get_db),
                        user: models.User = Depends(require_roles("academy_head", "head_coach"))):
    a = db.get(models.Announcement, ann_id)
    if not a or a.academy_id != user.academy_id:
        raise HTTPException(404, "Announcement not found")
    db.delete(a); db.commit()
    return {"ok": True}


# ---------- Best 11 attendance flags (helper endpoint) ----------
@router.get("/api/best11-flags")
def best11_flags(age_group: str = "U16", db: Session = Depends(get_db),
                 user: models.User = Depends(require_roles(*COACH_ROLES))):
    missed = _missed_practices(db, user.academy_id)
    out = []
    for p in db.query(models.Player).filter(
            models.Player.academy_id == user.academy_id,
            models.Player.age_group == age_group).all():
        c = missed.get(p.id, 0)
        if c >= 3:
            out.append({"player_id": p.id, "name": p.name,
                        "missed_practices": c,
                        "flag": f"Missed {c} practices — check before picking in Best 11"})
    return out
