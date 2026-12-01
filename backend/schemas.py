"""Pydantic schemas. Note: there is deliberately NO schema for
editing career totals — totals are derived, never typed (Plan §6).

Fixed lists (#1): age groups, roles, statuses and other pick-list
fields are Literal types, so the server rejects injected / arbitrary
text instead of storing it and letting it reach innerHTML.
Emails are EmailStr (validated) and are strip().lower()ed in the routes.
Password minimum length (8) is enforced in the route handlers, not here,
so a role check (403) still wins over a short-password error (400).
"""
from pydantic import BaseModel, Field, field_validator, BeforeValidator
from typing import Optional, List, Literal, Annotated
from datetime import date
import re
from email_validator import validate_email, EmailNotValidError


def _validate_email(v):
    """Validated email (#14): email-validator for real domains, plus a
    documented exception for the demo *.local accounts (coach@demo.local
    etc.) — email-validator rejects .local as a special-use TLD, but
    those accounts must keep working. Anything else invalid is rejected."""
    v = str(v).strip()
    try:
        return validate_email(v, check_deliverability=False).email
    except EmailNotValidError:
        if re.fullmatch(r"[^@\s]+@[^@\s]+\.local", v, re.IGNORECASE):
            return v.lower()
        raise ValueError("value is not a valid email address")


EmailStr = Annotated[str, BeforeValidator(_validate_email)]

AgeGroup = Literal["U14", "U16", "U19", "Seniors"]
Role = Literal["Batter", "Bowler", "All-rounder", "Wicket-keeper", "Wicket-keeper Batter"]
PlayerStatus = Literal["Available", "Injured", "Recovering", "On Leave"]
MatchType = Literal["Practice", "Inter-Academy", "Tournament"]
MatchFormat = Literal["T20", "30 overs", "40 overs", "50 overs"]
MatchResult = Literal["", "Won", "Lost", "Draw", "Tie", "No result"]
MatchStatus = Literal["completed", "scheduled", "cancelled"]
StaffRole = Literal["head_coach", "assistant_coach", "manager"]
InviteRole = Literal["player", "parent"]


def _validate_age_groups(v: str) -> str:
    items = [x.strip() for x in (v or "").split(",") if x.strip()]
    bad = [x for x in items if x not in ("U14", "U16", "U19", "Seniors")]
    if bad:
        raise ValueError(f"age_groups must be AgeGroups, got: {bad}")
    return ",".join(items) if items else "U14,U16,U19"


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    name: str
    role: str
    academy_id: Optional[int] = None
    player_id: Optional[int] = None


class PlayerIn(BaseModel):
    name: str
    dob: Optional[date] = None
    age_group: AgeGroup = "U16"
    role: Role = "Batter"
    batting_style: str = "Right-hand"
    bowling_style: str = "No bowling"
    batting_position: str = "Middle order"
    joining_date: Optional[date] = None
    phone: str = ""
    parent_phone: str = ""
    address: str = ""
    medical_notes: str = ""


class PlayerUpdate(BaseModel):
    name: Optional[str] = None
    age_group: Optional[AgeGroup] = None
    role: Optional[Role] = None
    batting_style: Optional[str] = None
    bowling_style: Optional[str] = None
    batting_position: Optional[str] = None
    phone: Optional[str] = None
    parent_phone: Optional[str] = None
    address: Optional[str] = None
    medical_notes: Optional[str] = None


class FitnessIn(BaseModel):
    status: PlayerStatus  # Available / Injured / Recovering / On Leave
    reason: str = ""
    injury_date: Optional[date] = None
    expected_return_date: Optional[date] = None
    note: str = ""


class PlayerStatIn(BaseModel):
    player_id: int
    runs: int = Field(0, ge=0)
    balls: int = Field(0, ge=0)
    fours: int = Field(0, ge=0)
    sixes: int = Field(0, ge=0)
    is_out: bool = True
    overs: float = Field(0, ge=0)
    maidens: int = Field(0, ge=0)
    runs_conceded: int = Field(0, ge=0)
    wickets: int = Field(0, ge=0, le=10)
    catches: int = Field(0, ge=0)
    run_outs: int = Field(0, ge=0)
    stumpings: int = Field(0, ge=0)
    did_not_bat: bool = False
    did_not_bowl: bool = True

    @field_validator("overs")
    @classmethod
    def legal_overs(cls, v: float) -> float:
        # Cricket overs: the fractional part is balls, 0-5 only.
        # 4.9 overs is impossible (and 4.7 was counted as 31 balls).
        if round((v - int(v)) * 10) > 5:
            raise ValueError("Balls part of overs must be 0-5")
        return v


class MatchIn(BaseModel):
    opponent_name: str
    opponent_academy_id: Optional[int] = None
    type: MatchType = "Practice"
    format: MatchFormat = "T20"
    overs: int = Field(20, ge=1, le=100)
    date: date
    venue: str = ""
    age_group: AgeGroup = "U16"
    result: MatchResult = ""
    own_score: str = ""
    opponent_score: str = ""
    player_of_match_id: Optional[int] = None
    status: MatchStatus = "completed"
    player_stats: List[PlayerStatIn] = Field(default_factory=list)


class MatchRequestIn(BaseModel):
    to_academy_id: int
    proposed_date: date
    format: MatchFormat = "T20"
    age_group: AgeGroup = "U16"
    venue: str = ""
    message: str = ""


class MatchRequestRespond(BaseModel):
    action: Literal["accept", "reject", "propose"]
    proposed_date: Optional[date] = None


# ---- Complete-build schemas (Plan §17) ----
class NoteIn(BaseModel):
    note: str


class WatchlistIn(BaseModel):
    player_id: int


class FitnessTestIn(BaseModel):
    test_date: date
    test_type: Literal["Yo-Yo", "30m Sprint", "Catching"]
    score: float = Field(ge=0)
    unit: str = ""
    note: str = ""


class RehabIn(BaseModel):
    stage: Literal["Rest", "Physio", "Light Nets", "Full Fitness"]
    injury_type: str = ""
    start_date: date
    expected_return_date: Optional[date] = None
    note: str = ""


class AttendanceRecord(BaseModel):
    player_id: int
    present: bool = True


class AttendanceIn(BaseModel):
    date: date
    session_type: Literal["Practice", "Match"] = "Practice"
    session_name: str = ""
    records: List[AttendanceRecord] = Field(default_factory=list)


class CalendarEventIn(BaseModel):
    title: str
    event_type: Literal["Practice", "Match", "Trial", "Other"] = "Practice"
    event_date: date
    venue: str = ""
    age_group: AgeGroup = "U16"
    note: str = ""


class TrialIn(BaseModel):
    name: str
    dob: Optional[date] = None
    age_group: AgeGroup = "U16"
    role: Role = "Batter"
    batting_style: str = "Right-hand"
    bowling_style: str = "No bowling"
    trial_date: date
    note: str = ""


class TrialDecision(BaseModel):
    status: Literal["Applied", "Selected", "Rejected"]


class AnnouncementIn(BaseModel):
    title: str
    body: str = ""


# ---- restyle schemas (landing / staff / invites) ----
class CreateAcademyIn(BaseModel):
    academy_name: str
    location: str = ""
    city: str = "Bengaluru"
    age_groups: str = "U14,U16,U19"
    head_name: str
    email: EmailStr
    password: str

    @field_validator("age_groups")
    @classmethod
    def check_age_groups(cls, v: str) -> str:
        return _validate_age_groups(v)


class StaffIn(BaseModel):
    name: str
    email: EmailStr
    password: str
    role: StaffRole = "assistant_coach"  # head_coach | assistant_coach | manager


class StaffRoleIn(BaseModel):
    role: StaffRole


class InviteIn(BaseModel):
    player_id: int
    role: InviteRole = "player"  # player | parent only


class InviteSignupIn(BaseModel):
    name: str
    email: EmailStr
    password: str
    invite_code: str


class AcademyUpdate(BaseModel):
    name: Optional[str] = None
    location: Optional[str] = None
    city: Optional[str] = None
    age_groups: Optional[str] = None
    contact: Optional[str] = None

    @field_validator("age_groups")
    @classmethod
    def check_age_groups(cls, v):
        return None if v is None else _validate_age_groups(v)
