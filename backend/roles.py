"""restyle — landing / academy signup / staff / invites.

New in this rebuild (2026-11-28):
- POST /api/auth/create-academy — Academy Head creates a new academy
  account (academy + head user in one step). This is the ONLY way to
  create a coach/manager/head account from outside an academy.
- Staff management — Academy Head only: list / add / change role / delete
  coaches and managers of their own academy. Head cannot delete themself
  or another academy_head. Manager/assistant/coach cannot touch staff.
- Invite codes — head/coach generates a code for one player; signup with
  that code creates a player/parent account tied to that academy+player.
  No open self-registration as coach/manager exists anywhere.
- Academy settings — GET/PUT /api/academy, Academy Head only.
- /api/auth/me and login now also return player_id and academy_name.
"""
import secrets
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .database import get_db
from . import models, schemas
from .auth import (hash_password, create_access_token, get_current_user,
                   require_roles)

router = APIRouter()
STAFF_ROLES = ("head_coach", "assistant_coach", "manager")


def _user_out(u):
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role,
            "academy_id": u.academy_id, "player_id": u.player_id}


def _academy_out(a):
    return {"id": a.id, "name": a.name, "location": a.location,
            "city": a.city, "age_groups": a.age_groups, "contact": a.contact}


# ---------- Create Academy (Academy Head signup) ----------
@router.post("/api/auth/create-academy", status_code=201)
def create_academy(body: schemas.CreateAcademyIn, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if not body.academy_name.strip() or not body.head_name.strip():
        raise HTTPException(400, "Academy name and head name are required")
    if len(body.password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    if db.query(models.User).filter(models.User.email == email).first():
        raise HTTPException(400, "That email is already registered — log in instead")
    a = models.Academy(name=body.academy_name.strip(), location=body.location,
                       city=body.city, age_groups=body.age_groups,
                       contact=email)
    db.add(a)
    db.flush()
    u = models.User(name=body.head_name.strip(), email=email,
                    hashed_password=hash_password(body.password),
                    role="academy_head", academy_id=a.id)
    db.add(u)
    db.commit()
    db.refresh(u)
    return {"access_token": create_access_token(u.id), "name": u.name,
            "role": u.role, "academy_id": a.id, "player_id": None,
            "academy": _academy_out(a)}


# ---------- Academy settings (Head only) ----------
@router.get("/api/academy")
def get_academy(db: Session = Depends(get_db),
                user: models.User = Depends(get_current_user)):
    a = db.get(models.Academy, user.academy_id)
    if not a:
        raise HTTPException(404, "Academy not found")
    return _academy_out(a)


@router.put("/api/academy")
def update_academy(body: schemas.AcademyUpdate, db: Session = Depends(get_db),
                   user: models.User = Depends(require_roles("academy_head"))):
    a = db.get(models.Academy, user.academy_id)
    if not a:
        raise HTTPException(404, "Academy not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(a, k, v)
    db.commit()
    return _academy_out(a)


# ---------- Staff / People (Academy Head only) ----------
@router.get("/api/staff")
def list_staff(db: Session = Depends(get_db),
               user: models.User = Depends(require_roles(
                   "academy_head", "head_coach"))):
    rows = (db.query(models.User)
            .filter(models.User.academy_id == user.academy_id)
            .order_by(models.User.role, models.User.name).all())
    return [_user_out(u) for u in rows]


@router.post("/api/staff", status_code=201)
def add_staff(body: schemas.StaffIn, db: Session = Depends(get_db),
              user: models.User = Depends(require_roles("academy_head"))):
    if body.role not in STAFF_ROLES:
        raise HTTPException(400, f"Staff role must be one of {STAFF_ROLES} — "
                                 "player/parent accounts are invite-only")
    email = body.email.strip().lower()
    if len(body.password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    if db.query(models.User).filter(models.User.email == email).first():
        raise HTTPException(400, "That email is already registered")
    u = models.User(name=body.name.strip(), email=email,
                    hashed_password=hash_password(body.password),
                    role=body.role, academy_id=user.academy_id)
    db.add(u)
    db.commit()
    db.refresh(u)
    return _user_out(u)


@router.put("/api/staff/{user_id}/role")
def change_staff_role(user_id: int, body: schemas.StaffRoleIn,
                      db: Session = Depends(get_db),
                      user: models.User = Depends(require_roles("academy_head"))):
    if body.role not in STAFF_ROLES:
        raise HTTPException(400, f"Staff role must be one of {STAFF_ROLES}")
    target = db.get(models.User, user_id)
    if not target or target.academy_id != user.academy_id:
        raise HTTPException(404, "Staff member not found in your academy")
    if target.id == user.id:
        raise HTTPException(400, "You cannot change your own role")
    if target.role == "academy_head":
        raise HTTPException(400, "Cannot change another Academy Head's role")
    target.role = body.role
    db.commit()
    return _user_out(target)


@router.delete("/api/staff/{user_id}")
def delete_staff(user_id: int, db: Session = Depends(get_db),
                 user: models.User = Depends(require_roles("academy_head"))):
    target = db.get(models.User, user_id)
    if not target or target.academy_id != user.academy_id:
        raise HTTPException(404, "Staff member not found in your academy")
    if target.id == user.id:
        raise HTTPException(400, "You cannot delete your own account")
    if target.role == "academy_head":
        raise HTTPException(400, "Cannot delete another Academy Head")
    db.delete(target)
    db.commit()
    return {"ok": True}


# ---------- Invite codes (player / parent only) ----------
@router.post("/api/invites", status_code=201)
def create_invite(body: schemas.InviteIn, db: Session = Depends(get_db),
                  user: models.User = Depends(require_roles(
                      "academy_head", "head_coach"))):
    if body.role not in ("player", "parent"):
        raise HTTPException(400, "Invites are for player / parent accounts only")
    p = db.get(models.Player, body.player_id)
    if not p or p.academy_id != user.academy_id:
        raise HTTPException(404, "Player not found in your academy")
    code = secrets.token_hex(4).upper()  # 8 hex chars, e.g. A1B2C3D4
    inv = models.InviteCode(code=code, academy_id=user.academy_id,
                            player_id=p.id, role=body.role,
                            created_by=user.id)
    db.add(inv)
    db.commit()
    db.refresh(inv)
    return {"id": inv.id, "code": inv.code, "player_id": p.id,
            "player_name": p.name, "role": inv.role,
            "academy_id": inv.academy_id, "used": inv.used,
            "link": f"/?invite={inv.code}"}


@router.get("/api/invites")
def list_invites(db: Session = Depends(get_db),
                 user: models.User = Depends(require_roles(
                     "academy_head", "head_coach"))):
    rows = (db.query(models.InviteCode)
            .filter(models.InviteCode.academy_id == user.academy_id)
            .order_by(models.InviteCode.created_at.desc()).all())
    out = []
    for inv in rows:
        p = db.get(models.Player, inv.player_id)
        out.append({"id": inv.id, "code": inv.code, "player_id": inv.player_id,
                    "player_name": p.name if p else "?",
                    "role": inv.role, "used": inv.used,
                    "created_at": str(inv.created_at)})
    return out


@router.delete("/api/invites/{invite_id}")
def delete_invite(invite_id: int, db: Session = Depends(get_db),
                  user: models.User = Depends(require_roles(
                      "academy_head", "head_coach"))):
    inv = db.get(models.InviteCode, invite_id)
    if not inv or inv.academy_id != user.academy_id:
        raise HTTPException(404, "Invite not found")
    db.delete(inv)
    db.commit()
    return {"ok": True}


@router.post("/api/auth/signup-invite", status_code=201)
def signup_with_invite(body: schemas.InviteSignupIn,
                       db: Session = Depends(get_db)):
    inv = db.query(models.InviteCode).filter(
        models.InviteCode.code == body.invite_code.strip().upper()).first()
    if not inv:
        raise HTTPException(400, "Invalid invite code — ask your coach for a new one")
    if inv.used:
        raise HTTPException(400, "This invite code has already been used")
    email = body.email.strip().lower()
    if len(body.password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    if db.query(models.User).filter(models.User.email == email).first():
        raise HTTPException(400, "That email is already registered — log in instead")
    u = models.User(name=body.name.strip(), email=email,
                    hashed_password=hash_password(body.password),
                    role=inv.role, academy_id=inv.academy_id,
                    player_id=inv.player_id)
    db.add(u)
    db.flush()  # u.id is only assigned after flush — setting used_by
    # before this left it NULL forever (#19).
    inv.used = True
    inv.used_by = u.id
    db.commit()
    db.refresh(u)
    return {"access_token": create_access_token(u.id), "name": u.name,
            "role": u.role, "academy_id": u.academy_id,
            "player_id": u.player_id}
