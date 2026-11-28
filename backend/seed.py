"""Seed demo data. Run:  python -m backend.seed   (from code/)
or: python backend/seed.py — recreates academy.db from scratch.

Seeds: 2 academies, 3 demo logins, 22 players (U14/U16/U19),
5 completed U16 matches with per-player stats, 1 scheduled match,
1 injured U16 bowler, 1 pending match request A1 -> A2.
"""
import random
from datetime import date, timedelta
from .database import Base, engine, SessionLocal
from .models import (Academy, User, Player, Match, PlayerMatchStat, FitnessRecord,
                   MatchRequest, CoachNote, FitnessTest, RehabRecord, Attendance,
                   Announcement, TrialPlayer, Notification, CalendarEvent)
from .auth import hash_password

rng = random.Random(42)

U16 = [
    ("Arjun Shetty", "Batter", "Right-hand", "Right-arm Medium", "Opener"),
    ("Rahul Verma", "Batter", "Right-hand", "No bowling", "Top order"),
    ("Karthik Rao", "Batter", "Left-hand", "Off-spin", "Middle order"),
    ("Vikram Nair", "Batter", "Right-hand", "No bowling", "Middle order"),
    ("Sanjay Kumar", "Batter", "Right-hand", "Leg-spin", "Lower order"),
    ("Dev Patel", "Wicket-keeper", "Right-hand", "No bowling", "Middle order"),
    ("Anil Gowda", "All-rounder", "Right-hand", "Right-arm Medium", "Middle order"),
    ("Manish Joshi", "All-rounder", "Left-hand", "Left-arm Orthodox", "Lower order"),
    ("Rohan Iyer", "Bowler", "Right-hand", "Right-arm Fast", "Lower order"),
    ("Aditya Singh", "Bowler", "Right-hand", "Off-spin", "Lower order"),
    ("Nikhil Reddy", "Bowler", "Left-hand", "Left-arm Fast", "Lower order"),
    ("Kiran Das", "Bowler", "Right-hand", "Leg-spin", "Lower order"),  # injured
]
U14 = [("Aarav Menon", "Batter", "Right-hand", "No bowling", "Opener"),
       ("Vihaan Shah", "All-rounder", "Right-hand", "Off-spin", "Middle order"),
       ("Ishaan Bhat", "Bowler", "Right-hand", "Right-arm Medium", "Lower order")]
U19 = [("Tejas Kulkarni", "Batter", "Right-hand", "No bowling", "Opener"),
       ("Harish Pillai", "Bowler", "Right-hand", "Right-arm Fast", "Lower order"),
       ("Varun Chandra", "Wicket-keeper Batter", "Right-hand", "No bowling", "Middle order")]
A2_PLAYERS = [("Yash Thakur", "Batter", "Right-hand", "No bowling", "Opener"),
              ("Kabir Anand", "Bowler", "Right-hand", "Right-arm Fast", "Lower order"),
              ("Reyansh Bose", "All-rounder", "Left-hand", "Left-arm Orthodox", "Middle order"),
              ("Ayaan Khan", "Wicket-keeper", "Right-hand", "No bowling", "Middle order")]


def _mk_players(db, academy_id, spec, age_group, start_dob_year):
    out = []
    for i, (name, role, bat, bowl, pos) in enumerate(spec):
        p = Player(academy_id=academy_id, name=name,
                   dob=date(start_dob_year - (i % 3), 3 + (i % 9), 5 + (i % 20)),
                   age_group=age_group, role=role, batting_style=bat,
                   bowling_style=bowl, batting_position=pos,
                   joining_date=date(2025, 6, 1),
                   phone=f"98765000{i:02d}", parent_phone=f"98765100{i:02d}",
                   address="Bengaluru", medical_notes="")
        db.add(p); out.append(p)
    db.flush()
    return out


def seed():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    a1 = Academy(name="Rising Stars Cricket Academy", location="Yelahanka New Town",
                 city="Bengaluru", age_groups="U14,U16,U19", contact="coach@risingstars.example")
    a2 = Academy(name="City Strikers Cricket Academy", location="HSR Layout",
                 city="Bengaluru", age_groups="U14,U16,U19", contact="coach@citystrikers.example")
    db.add_all([a1, a2]); db.flush()
    db.add_all([
        User(name="Head Coach", email="coach@demo.local",
             hashed_password=hash_password("coach123"),
             role="academy_head", academy_id=a1.id),
        User(name="Assistant Coach", email="assistant@demo.local",
             hashed_password=hash_password("assistant123"),
             role="assistant_coach", academy_id=a1.id),
        User(name="City Strikers Head", email="coach2@demo.local",
             hashed_password=hash_password("coach123"),
             role="academy_head", academy_id=a2.id),
    ])
    u16 = _mk_players(db, a1.id, U16, "U16", 2011)
    # Demo player login — Anil Gowda (u16[6]), view-only own profile.
    db.add(User(name="Anil Gowda", email="player@demo.local",
                hashed_password=hash_password("player123"),
                role="player", academy_id=a1.id, player_id=u16[6].id))
    _mk_players(db, a1.id, U14, "U14", 2013)
    _mk_players(db, a1.id, U19, "U19", 2008)
    _mk_players(db, a2.id, A2_PLAYERS, "U16", 2011)
    # Injured U16 bowler — must be excluded from Best 11 / Playing 11.
    kiran = u16[-1]
    kiran.status = "Injured"; kiran.injury_type = "Shoulder strain"
    kiran.injury_date = date(2026, 11, 20); kiran.expected_return_date = date(2026, 12, 20)
    db.add(FitnessRecord(player_id=kiran.id, status="Injured", reason="Shoulder strain",
                         date=date(2026, 11, 20),
                         expected_return_date=date(2026, 12, 20),
                         note="Rest 4 weeks, no bowling", updated_by=1))
    # 5 completed U16 matches, 11 players each (all except the injured bowler).
    opponents = [("Green Valley CC", "Won"), ("Sunrise Cricket Club", "Won"),
                 ("North Bangalore XI", "Lost"), ("Lakeside Cricket Academy", "Won"),
                 ("Whitefield Warriors", "Won")]
    for mi, (opp, result) in enumerate(opponents):
        m = Match(academy_id=a1.id, opponent_name=opp, type="Inter-Academy",
                  format="T20", overs=20, date=date(2026, 11, 2 + mi * 4),
                  venue="Yelahanka Ground", age_group="U16", result=result,
                  own_score=f"{140 + mi * 7}/6", opponent_score=f"{132 + mi * 5}/8",
                  status="completed", created_by=1)
        db.add(m); db.flush()
        for pi, p in enumerate(u16[:-1]):  # 11 available players
            is_bat = p.role in ("Batter", "Wicket-keeper", "Wicket-keeper Batter", "All-rounder")
            runs = rng.randint(4, 78) if is_bat else rng.randint(0, 18)
            balls = max(runs, rng.randint(5, 45)) if is_bat else rng.randint(0, 15)
            is_bowl = p.role in ("Bowler", "All-rounder") or p.bowling_style != "No bowling"
            overs = rng.choice([0, 2.0, 3.0, 4.0]) if is_bowl else 0.0
            db.add(PlayerMatchStat(
                match_id=m.id, player_id=p.id, academy_id=a1.id,
                runs=runs, balls=balls, fours=runs // 12, sixes=runs // 35,
                is_out=rng.random() > 0.15, overs=overs,
                maidens=rng.randint(0, 1) if overs else 0,
                runs_conceded=int(overs * rng.randint(5, 9)) if overs else 0,
                wickets=rng.randint(0, 3) if overs else 0,
                catches=rng.randint(0, 2), run_outs=rng.randint(0, 1),
                stumpings=1 if (p.role == "Wicket-keeper" and rng.random() > 0.6) else 0,
                did_not_bat=not is_bat and rng.random() > 0.5,
                did_not_bowl=not is_bowl))
    # Next scheduled match.
    db.add(Match(academy_id=a1.id, opponent_name="City Strikers Cricket Academy",
                 opponent_academy_id=a2.id, type="Inter-Academy", format="T20", overs=20,
                 date=date(2026, 12, 5), venue="Yelahanka Ground", age_group="U16",
                 status="scheduled", created_by=1))
    # Pending match request A1 -> A2.
    db.add(MatchRequest(from_academy_id=a1.id, to_academy_id=a2.id,
                        proposed_date=date(2026, 12, 12), format="T20",
                        age_group="U16", venue="HSR Layout Ground",
                        message="Friendly U16 T20, please confirm.", created_by=1))
    # ---- Complete-build seed data (Plan §17) ----
    anil = u16[6]   # Anil Gowda, All-rounder
    arjun = u16[0]  # Arjun Shetty, Batter
    db.add_all([
        CoachNote(player_id=anil.id, academy_id=a1.id, author_id=1,
                  note="Strong against pace, struggles against left-arm spin — work on sweep in nets."),
        CoachNote(player_id=arjun.id, academy_id=a1.id, author_id=1,
                  note="Good under pressure, opens well. Keep at opener for U16."),
        FitnessTest(player_id=anil.id, academy_id=a1.id, test_date=date(2026, 11, 10),
                    test_type="Yo-Yo", score=17.2, unit="level", note="Baseline"),
        FitnessTest(player_id=anil.id, academy_id=a1.id, test_date=date(2026, 11, 24),
                    test_type="Yo-Yo", score=18.1, unit="level", note="Improved"),
        FitnessTest(player_id=anil.id, academy_id=a1.id, test_date=date(2026, 11, 24),
                    test_type="30m Sprint", score=4.3, unit="seconds"),
        RehabRecord(player_id=kiran.id, academy_id=a1.id, stage="Physio",
                    injury_type="Shoulder strain", start_date=date(2026, 11, 20),
                    expected_return_date=date(2026, 12, 20),
                    note="Physio 3x/week, no bowling yet", updated_by=1),
        Announcement(academy_id=a1.id, author_id=1, author_name="Head Coach",
                     title="Practice on Saturday 7 AM",
                     body="U16 nets at Yelahanka Ground, 7 AM. Bring whites and water bottle."),
        TrialPlayer(academy_id=a1.id, name="Kabir Singh", age_group="U16",
                    role="Bowler", batting_style="Right-hand", bowling_style="Right-arm Fast",
                    trial_date=date(2026, 12, 6), status="Applied",
                    note="Referred by school coach."),
        TrialPlayer(academy_id=a1.id, name="Aarav Patel", age_group="U14",
                    role="Batter", batting_style="Left-hand", bowling_style="No bowling",
                    trial_date=date(2026, 12, 6), status="Selected",
                    note="Scored 68 in trial game."),
        Notification(academy_id=a1.id, title="Match vs City Strikers scheduled",
                     body="U16 T20 on 2026-12-05 at Yelahanka Ground.", kind="match"),
        CalendarEvent(academy_id=a1.id, title="U16 Practice — Nets",
                      event_type="Practice", event_date=date(2026, 12, 2),
                      venue="Yelahanka Ground", age_group="U16",
                      note="Batting nets + fielding drills"),
    ])
    # Attendance for a practice: 2 U16 players absent (one of them 3x — see below).
    for pi, pl in enumerate(u16):
        db.add(Attendance(academy_id=a1.id, player_id=pl.id, date=date(2026, 11, 27),
                          session_type="Practice", session_name="Friday nets",
                          present=(pi not in (2, 5)), recorded_by=1))
    # Karthik Rao (u16[2]) missed 3 practices in total.
    for d in (date(2026, 11, 13), date(2026, 11, 20)):
        db.add(Attendance(academy_id=a1.id, player_id=u16[2].id, date=d,
                          session_type="Practice", session_name="Friday nets",
                          present=False, recorded_by=1))
    db.commit(); db.close()
    print("Seeded: 2 academies, 22 players, 5 completed matches, "
          "1 scheduled match, 1 injured player, 1 pending match request.")
    print("Logins: coach@demo.local / coach123 | assistant@demo.local / assistant123 | "
          "coach2@demo.local / coach123")


if __name__ == "__main__":
    seed()
