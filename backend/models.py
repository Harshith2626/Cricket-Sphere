"""SQLAlchemy models — the single source of truth for structured data.

Career totals are NEVER stored here. They are derived in stats.py
from PlayerMatchStat rows only (see Final Plan §6 / §11).
Player photos are files in uploads/ — only the path is stored in SQL.
"""
from sqlalchemy import (Column, Date, DateTime, Float, ForeignKey, Integer,
                        String, Boolean, Text)
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from .database import Base

AGE_GROUPS = ["U14", "U16", "U19", "Seniors"]
ROLES = ["Batter", "Bowler", "All-rounder", "Wicket-keeper", "Wicket-keeper Batter"]
STATUSES = ["Available", "Injured", "Recovering", "On Leave"]


class Academy(Base):
    __tablename__ = "academies"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    location = Column(String, default="")
    city = Column(String, default="Bengaluru")
    age_groups = Column(String, default="U14,U16,U19")  # comma-separated
    contact = Column(String, default="")  # private, never in public API
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    players = relationship("Player", back_populates="academy")
    users = relationship("User", back_populates="academy")


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    # academy_head | head_coach | assistant_coach | manager | player | parent
    role = Column(String, nullable=False, default="head_coach")
    academy_id = Column(Integer, ForeignKey("academies.id"), nullable=True)
    # For player / parent accounts: the player they are linked to.
    player_id = Column(Integer, ForeignKey("players.id"), nullable=True)
    academy = relationship("Academy", back_populates="users")


class Player(Base):
    __tablename__ = "players"
    id = Column(Integer, primary_key=True, index=True)
    academy_id = Column(Integer, ForeignKey("academies.id"), nullable=False)
    academy = relationship("Academy", back_populates="players")
    name = Column(String, nullable=False)
    dob = Column(Date, nullable=True)
    age_group = Column(String, nullable=False, default="U16")
    role = Column(String, nullable=False, default="Batter")
    batting_style = Column(String, default="Right-hand")
    bowling_style = Column(String, default="No bowling")
    batting_position = Column(String, default="Middle order")
    joining_date = Column(Date, nullable=True)
    photo_path = Column(String, default="")  # uploads/<file> — path only, never binary
    video_path = Column(String, default="")  # uploads/<clip> — path only, never binary
    status = Column(String, default="Available")  # Available/Injured/Recovering/On Leave
    injury_type = Column(String, default="")
    injury_date = Column(Date, nullable=True)
    expected_return_date = Column(Date, nullable=True)
    # Private — own academy only, stripped from every public endpoint.
    phone = Column(String, default="")
    parent_phone = Column(String, default="")
    address = Column(String, default="")
    medical_notes = Column(String, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    stats = relationship("PlayerMatchStat", back_populates="player", cascade="all, delete-orphan")
    fitness = relationship("FitnessRecord", back_populates="player", cascade="all, delete-orphan")


class Match(Base):
    __tablename__ = "matches"
    id = Column(Integer, primary_key=True, index=True)
    academy_id = Column(Integer, ForeignKey("academies.id"), nullable=False)
    opponent_academy_id = Column(Integer, ForeignKey("academies.id"), nullable=True)
    opponent_name = Column(String, nullable=False)
    type = Column(String, default="Practice")  # Practice / Inter-Academy / Tournament
    format = Column(String, default="T20")  # T20 / 30 overs / 40 overs / 50 overs
    overs = Column(Integer, default=20)
    date = Column(Date, nullable=False)
    venue = Column(String, default="")
    age_group = Column(String, default="U16")
    result = Column(String, default="")  # Won / Lost / Draw / Tie / No result
    own_score = Column(String, default="")
    opponent_score = Column(String, default="")
    player_of_match_id = Column(Integer, ForeignKey("players.id"), nullable=True)
    status = Column(String, default="completed")  # scheduled / completed / cancelled
    created_by = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    stats = relationship("PlayerMatchStat", back_populates="match")


class PlayerMatchStat(Base):
    __tablename__ = "player_match_stats"
    id = Column(Integer, primary_key=True, index=True)
    match_id = Column(Integer, ForeignKey("matches.id"), nullable=False)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    academy_id = Column(Integer, ForeignKey("academies.id"), nullable=False)
    runs = Column(Integer, default=0)
    balls = Column(Integer, default=0)
    fours = Column(Integer, default=0)
    sixes = Column(Integer, default=0)
    is_out = Column(Boolean, default=True)
    overs = Column(Float, default=0.0)  # cricket overs: 4.2 = 4 overs, 2 balls
    maidens = Column(Integer, default=0)
    runs_conceded = Column(Integer, default=0)
    wickets = Column(Integer, default=0)
    catches = Column(Integer, default=0)
    run_outs = Column(Integer, default=0)
    stumpings = Column(Integer, default=0)
    did_not_bat = Column(Boolean, default=False)
    did_not_bowl = Column(Boolean, default=True)
    match = relationship("Match", back_populates="stats")
    player = relationship("Player", back_populates="stats")


class FitnessRecord(Base):
    __tablename__ = "fitness_records"
    id = Column(Integer, primary_key=True, index=True)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    player = relationship("Player", back_populates="fitness")
    status = Column(String, nullable=False)
    reason = Column(String, default="")  # injury type / reason
    date = Column(Date, nullable=False)
    expected_return_date = Column(Date, nullable=True)
    note = Column(String, default="")
    updated_by = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class MatchRequest(Base):
    __tablename__ = "match_requests"
    id = Column(Integer, primary_key=True, index=True)
    from_academy_id = Column(Integer, ForeignKey("academies.id"), nullable=False)
    to_academy_id = Column(Integer, ForeignKey("academies.id"), nullable=False)
    proposed_date = Column(Date, nullable=False)
    format = Column(String, default="T20")
    age_group = Column(String, default="U16")
    venue = Column(String, default="")
    message = Column(String, default="")
    status = Column(String, default="pending")  # pending/accepted/rejected/completed
    created_by = Column(Integer, nullable=True)
    awaiting_academy_id = Column(Integer, nullable=True)  # whose turn to respond; None = to_academy_id (legacy rows)
    decided_by = Column(Integer, nullable=True)
    decided_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


# ---- Complete-build models (Plan §17) ----
class CoachNote(Base):
    __tablename__ = "coach_notes"
    id = Column(Integer, primary_key=True, index=True)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    academy_id = Column(Integer, ForeignKey("academies.id"), nullable=False)
    author_id = Column(Integer, nullable=True)
    note = Column(Text, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class WatchlistItem(Base):
    __tablename__ = "watchlist"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    academy_id = Column(Integer, ForeignKey("academies.id"), nullable=False)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class AuditLog(Base):
    __tablename__ = "audit_log"
    id = Column(Integer, primary_key=True, index=True)
    academy_id = Column(Integer, ForeignKey("academies.id"), nullable=False)
    user_id = Column(Integer, nullable=True)
    user_name = Column(String, default="")
    action = Column(String, nullable=False)  # e.g. match_created, fitness_updated
    entity_type = Column(String, default="")
    entity_id = Column(Integer, nullable=True)
    detail = Column(Text, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class Attendance(Base):
    __tablename__ = "attendance"
    id = Column(Integer, primary_key=True, index=True)
    academy_id = Column(Integer, ForeignKey("academies.id"), nullable=False)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    date = Column(Date, nullable=False)
    session_type = Column(String, default="Practice")  # Practice / Match
    session_name = Column(String, default="")
    present = Column(Boolean, default=True)
    recorded_by = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class FitnessTest(Base):
    __tablename__ = "fitness_tests"
    id = Column(Integer, primary_key=True, index=True)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    academy_id = Column(Integer, ForeignKey("academies.id"), nullable=False)
    test_date = Column(Date, nullable=False)
    test_type = Column(String, nullable=False)  # Yo-Yo / 30m Sprint / Catching
    score = Column(Float, nullable=False)
    unit = Column(String, default="")
    note = Column(String, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class RehabRecord(Base):
    __tablename__ = "rehab_records"
    id = Column(Integer, primary_key=True, index=True)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    academy_id = Column(Integer, ForeignKey("academies.id"), nullable=False)
    stage = Column(String, nullable=False)  # Rest / Physio / Light Nets / Full Fitness
    injury_type = Column(String, default="")
    start_date = Column(Date, nullable=False)
    expected_return_date = Column(Date, nullable=True)
    note = Column(String, default="")
    updated_by = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class Announcement(Base):
    __tablename__ = "announcements"
    id = Column(Integer, primary_key=True, index=True)
    academy_id = Column(Integer, ForeignKey("academies.id"), nullable=False)
    author_id = Column(Integer, nullable=True)
    author_name = Column(String, default="")
    title = Column(String, nullable=False)
    body = Column(Text, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class TrialPlayer(Base):
    __tablename__ = "trial_players"
    id = Column(Integer, primary_key=True, index=True)
    academy_id = Column(Integer, ForeignKey("academies.id"), nullable=False)
    name = Column(String, nullable=False)
    dob = Column(Date, nullable=True)
    age_group = Column(String, default="U16")
    role = Column(String, default="Batter")
    batting_style = Column(String, default="Right-hand")
    bowling_style = Column(String, default="No bowling")
    trial_date = Column(Date, nullable=False)
    status = Column(String, default="Applied")  # Applied / Selected / Rejected
    note = Column(String, default="")
    converted_player_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class Notification(Base):
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True, index=True)
    academy_id = Column(Integer, ForeignKey("academies.id"), nullable=False)
    user_id = Column(Integer, nullable=True)  # None = whole academy
    title = Column(String, nullable=False)
    body = Column(Text, default="")
    kind = Column(String, default="info")
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class NotificationRead(Base):
    """Per-user read state for notifications (#18).

    is_read on Notification itself is academy-wide, so "mark all read"
    by one user used to clear it for everyone. Reads are now tracked
    here, one row per (user, notification).
    """
    __tablename__ = "notification_reads"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    notification_id = Column(Integer, ForeignKey("notifications.id"), nullable=False)
    read_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class CalendarEvent(Base):
    __tablename__ = "calendar_events"
    id = Column(Integer, primary_key=True, index=True)
    academy_id = Column(Integer, ForeignKey("academies.id"), nullable=False)
    title = Column(String, nullable=False)
    event_type = Column(String, default="Practice")  # Match / Practice / Trial / Other
    event_date = Column(Date, nullable=False)
    venue = Column(String, default="")
    age_group = Column(String, default="U16")
    related_match_id = Column(Integer, nullable=True)
    note = Column(String, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class InviteCode(Base):
    """Invite-only signup for player / parent accounts (restyle).

    A head/coach generates a code for one player. Signup with that code
    creates a player/parent user tied to that academy + player. There is
    NO open self-registration as coach/manager — those accounts are only
    created by the Academy Head via Staff management.
    """
    __tablename__ = "invite_codes"
    id = Column(Integer, primary_key=True, index=True)
    code = Column(String, unique=True, index=True, nullable=False)
    academy_id = Column(Integer, ForeignKey("academies.id"), nullable=False)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    role = Column(String, nullable=False, default="player")  # player | parent
    created_by = Column(Integer, nullable=True)
    used = Column(Boolean, default=False)
    used_by = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
