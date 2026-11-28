"""Pydantic schemas. Note: there is deliberately NO schema for
editing career totals — totals are derived, never typed (Plan §6)."""
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import date


class LoginIn(BaseModel):
    email: str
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
    age_group: str = "U16"
    role: str = "Batter"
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
    age_group: Optional[str] = None
    role: Optional[str] = None
    batting_style: Optional[str] = None
    bowling_style: Optional[str] = None
    batting_position: Optional[str] = None
    phone: Optional[str] = None
    parent_phone: Optional[str] = None
    address: Optional[str] = None
    medical_notes: Optional[str] = None


class FitnessIn(BaseModel):
    status: str  # Available / Injured / Recovering / On Leave
    reason: str = ""
    # Named injury_date (not `date`) — a field called `date` would shadow
    # the imported datetime.date type in Pydantic's annotation resolution.
    injury_date: Optional[date] = None
    expected_return_date: Optional[date] = None
    note: str = ""


class PlayerStatIn(BaseModel):
    player_id: int
    runs: int = 0
    balls: int = 0
    fours: int = 0
    sixes: int = 0
    is_out: bool = True
    overs: float = 0.0
    maidens: int = 0
    runs_conceded: int = 0
    wickets: int = 0
    catches: int = 0
    run_outs: int = 0
    stumpings: int = 0
    did_not_bat: bool = False
    did_not_bowl: bool = True


class MatchIn(BaseModel):
    opponent_name: str
    opponent_academy_id: Optional[int] = None
    type: str = "Practice"
    format: str = "T20"
    overs: int = 20
    date: date
    venue: str = ""
    age_group: str = "U16"
    result: str = ""
    own_score: str = ""
    opponent_score: str = ""
    player_of_match_id: Optional[int] = None
    status: str = "completed"
    player_stats: List[PlayerStatIn] = Field(default_factory=list)


class MatchRequestIn(BaseModel):
    to_academy_id: int
    proposed_date: date
    format: str = "T20"
    age_group: str = "U16"
    venue: str = ""
    message: str = ""


class MatchRequestRespond(BaseModel):
    action: str  # accept | reject | propose
    proposed_date: Optional[date] = None


# ---- Complete-build schemas (Plan §17) ----
class NoteIn(BaseModel):
    note: str


class WatchlistIn(BaseModel):
    player_id: int


class FitnessTestIn(BaseModel):
    test_date: date
    test_type: str  # Yo-Yo / 30m Sprint / Catching
    score: float
    unit: str = ""
    note: str = ""


class RehabIn(BaseModel):
    stage: str  # Rest / Physio / Light Nets / Full Fitness
    injury_type: str = ""
    start_date: date
    expected_return_date: Optional[date] = None
    note: str = ""


class AttendanceRecord(BaseModel):
    player_id: int
    present: bool = True


class AttendanceIn(BaseModel):
    date: date
    session_type: str = "Practice"
    session_name: str = ""
    records: List[AttendanceRecord] = Field(default_factory=list)


class CalendarEventIn(BaseModel):
    title: str
    event_type: str = "Practice"
    event_date: date
    venue: str = ""
    age_group: str = "U16"
    note: str = ""


class TrialIn(BaseModel):
    name: str
    dob: Optional[date] = None
    age_group: str = "U16"
    role: str = "Batter"
    batting_style: str = "Right-hand"
    bowling_style: str = "No bowling"
    trial_date: date
    note: str = ""


class TrialDecision(BaseModel):
    status: str  # Applied / Selected / Rejected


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
    email: str
    password: str


class StaffIn(BaseModel):
    name: str
    email: str
    password: str
    role: str = "assistant_coach"  # head_coach | assistant_coach | manager


class StaffRoleIn(BaseModel):
    role: str


class InviteIn(BaseModel):
    player_id: int
    role: str = "player"  # player | parent only


class InviteSignupIn(BaseModel):
    name: str
    email: str
    password: str
    invite_code: str


class AcademyUpdate(BaseModel):
    name: Optional[str] = None
    location: Optional[str] = None
    city: Optional[str] = None
    age_groups: Optional[str] = None
    contact: Optional[str] = None
