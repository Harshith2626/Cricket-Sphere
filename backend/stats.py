"""Derived stats + Best 11. All numbers come from PlayerMatchStat
rows only — there is no stored career total anywhere (Plan §6).

Cricket-overs note: overs are stored as e.g. 4.2 meaning 4 overs and
2 balls. balls_bowled() converts that correctly (4.2 -> 26 balls),
instead of the naive 4.2*6 = 25.2.
"""
from sqlalchemy.orm import Session
from .models import Player, PlayerMatchStat, Match


def balls_bowled(overs: float) -> int:
    whole = int(overs)
    frac = round((overs - whole) * 10)  # .2 -> 2 balls
    return whole * 6 + frac


def _r2(x):
    return round(x, 2) if x is not None else 0


def compute_player_stats(db: Session, player_id: int) -> dict:
    rows = (db.query(PlayerMatchStat, Match)
            .join(Match, PlayerMatchStat.match_id == Match.id)
            .filter(PlayerMatchStat.player_id == player_id)
            .order_by(Match.date.desc()).all())
    matches = len(rows)
    innings = runs = balls = not_outs = fours = sixes = 0
    highest = 0; fifties = hundreds = 0
    balls_b = maidens = runs_conc = wickets = 0
    catches = run_outs = stumpings = 0
    best_wkts = 0; best_runs = 0
    history = []
    for s, m in rows:
        if not s.did_not_bat:
            innings += 1
            runs += s.runs; balls += s.balls
            fours += s.fours; sixes += s.sixes
            highest = max(highest, s.runs)
            if s.runs >= 100: hundreds += 1
            elif s.runs >= 50: fifties += 1
            if not s.is_out: not_outs += 1
        if not s.did_not_bowl:
            bb = balls_bowled(s.overs or 0)
            balls_b += bb; maidens += s.maidens
            runs_conc += s.runs_conceded; wickets += s.wickets
            if s.wickets > best_wkts or (s.wickets == best_wkts and s.runs_conceded < best_runs):
                best_wkts, best_runs = s.wickets, s.runs_conceded
        catches += s.catches; run_outs += s.run_outs; stumpings += s.stumpings
        history.append({"match_id": m.id, "date": str(m.date), "opponent": m.opponent_name,
                        "result": m.result, "runs": s.runs, "balls": s.balls,
                        "wickets": s.wickets, "catches": s.catches,
                        "did_not_bat": s.did_not_bat})
    dismissed = innings - not_outs
    bat_avg = _r2(runs / dismissed) if dismissed else float(runs)
    bat_sr = _r2(runs / balls * 100) if balls else 0
    overs_bowled = _r2(balls_b / 6) if balls_b else 0
    economy = _r2(runs_conc / (balls_b / 6)) if balls_b else 0
    bowl_avg = _r2(runs_conc / wickets) if wickets else 0
    # Last-5 form (most recent first in history, which is date-desc)
    last5 = history[:5]
    form_runs = sum(h["runs"] for h in last5 if not h["did_not_bat"])
    form_wkts = sum(h["wickets"] for h in last5)
    return {
        "matches": matches, "innings": innings, "runs": runs, "balls": balls,
        "not_outs": not_outs, "highest": highest, "fifties": fifties,
        "hundreds": hundreds, "fours": fours, "sixes": sixes,
        "batting_avg": bat_avg, "strike_rate": bat_sr,
        "overs_bowled": overs_bowled, "maidens": maidens,
        "runs_conceded": runs_conc, "wickets": wickets,
        "best_bowling": f"{best_wkts}/{best_runs}" if best_wkts else "0/0",
        "bowling_avg": bowl_avg, "economy": economy,
        "catches": catches, "run_outs": run_outs, "stumpings": stumpings,
        "fielding_points": catches + run_outs + stumpings,
        "form_runs_last5": form_runs, "form_wickets_last5": form_wkts,
        "form": [{"runs": h["runs"], "wickets": h["wickets"]} for h in last5],
        "history": history,
    }


def player_public(db: Session, p: Player) -> dict:
    """Public view — strips phone/address/medical/fitness notes (Plan §4)."""
    st = compute_player_stats(db, p.id)
    return {"id": p.id, "academy_id": p.academy_id, "name": p.name,
            "age_group": p.age_group, "role": p.role,
            "batting_style": p.batting_style, "bowling_style": p.bowling_style,
            "batting_position": p.batting_position, "photo_path": p.photo_path,
            "stats": st}


def player_full(db: Session, p: Player) -> dict:
    d = player_public(db, p)
    d.update({"dob": str(p.dob) if p.dob else None,
              "joining_date": str(p.joining_date) if p.joining_date else None,
              "status": p.status, "injury_type": p.injury_type,
              "injury_date": str(p.injury_date) if p.injury_date else None,
              "expected_return_date": str(p.expected_return_date) if p.expected_return_date else None,
              "phone": p.phone, "parent_phone": p.parent_phone,
              "address": p.address, "medical_notes": p.medical_notes})
    return d


def compute_best11(db: Session, academy_id: int, age_group: str) -> dict:
    """Best 11 — Plan §10. Hard filter: Available + age group + own academy.
    Scoring: form (last 5) weighted highest, then career avg/economy.
    Buckets: 1 keeper, 4-5 batters, 1-2 all-rounders, 4 bowlers (total 11).
    Shortfalls are reported as warnings, never filled with unfit players.
    """
    players = (db.query(Player).filter(Player.academy_id == academy_id,
                                       Player.age_group == age_group,
                                       Player.status == "Available").all())
    unavailable = (db.query(Player).filter(Player.academy_id == academy_id,
                                           Player.age_group == age_group,
                                           Player.status != "Available").all())
    scored = []
    for p in players:
        st = compute_player_stats(db, p.id)
        if p.role in ("Batter", "Wicket-keeper Batter"):
            score = st["form_runs_last5"] + st["batting_avg"] * 1.5 + st["strike_rate"] / 10
        elif p.role == "Bowler":
            score = st["form_wickets_last5"] * 20 + st["wickets"] * 5 - st["economy"] * 5
        elif p.role == "All-rounder":
            score = (st["form_runs_last5"] + st["form_wickets_last5"] * 15
                     + st["batting_avg"] + st["wickets"] * 3)
        else:  # Wicket-keeper
            score = st["form_runs_last5"] + st["batting_avg"] * 1.5 + st["fielding_points"] * 5
        if p.role == "Wicket-keeper Batter":
            reason = f"In form: {st['form_runs_last5']} runs in last 5, avg {st['batting_avg']}"
        elif p.role == "Batter":
            reason = f"In form: {st['form_runs_last5']} runs in last 5, avg {st['batting_avg']}, SR {st['strike_rate']}"
        elif p.role == "Bowler":
            reason = f"{st['form_wickets_last5']} wickets in last 5, {st['wickets']} career, economy {st['economy']}"
        elif p.role == "All-rounder":
            reason = f"{st['form_runs_last5']} runs + {st['form_wickets_last5']} wickets in last 5"
        else:
            reason = f"Keeper, {st['fielding_points']} fielding points, avg {st['batting_avg']}"
        scored.append({"player": player_public(db, p), "score": round(score, 1),
                       "reason": reason, "role": p.role})
    by_role = {}
    for s in scored:
        by_role.setdefault(s["role"], []).append(s)
    for v in by_role.values():
        v.sort(key=lambda x: x["score"], reverse=True)

    def take(role, n):
        return by_role.get(role, [])[:n]

    picked, warnings = [], []
    keepers = take("Wicket-keeper", 1) or take("Wicket-keeper Batter", 1)
    if not keepers:
        warnings.append("No wicket-keeper available")
    picked += keepers
    batters = take("Batter", 4)
    if len(batters) < 4:
        warnings.append(f"Only {len(batters)} batters available")
    picked += batters
    # A keeper-batter not already picked can count as a batter
    ars = take("All-rounder", 1)
    if len(ars) < 1:
        warnings.append("No all-rounder available")
    picked += ars
    bowlers = take("Bowler", 4)
    if len(bowlers) < 4:
        warnings.append(f"Only {len(bowlers)} bowlers available — "
                        f"{len(unavailable)} player(s) unavailable in this age group")
    picked += bowlers
    # Fill to 11 from the best remaining Available players, any role.
    picked_ids = {x["player"]["id"] for x in picked}
    rest = sorted([s for s in scored if s["player"]["id"] not in picked_ids],
                  key=lambda x: x["score"], reverse=True)
    while len(picked) < 11 and rest:
        picked.append(rest.pop(0))
    picked = picked[:11]
    if len(picked) < 11:
        warnings.append(f"Only {len(picked)} Available players in {age_group} — "
                        f"need {11 - len(picked)} more")
    # Batting order: keepers/batters first, then all-rounders, then bowlers.
    order = {"Wicket-keeper": 0, "Wicket-keeper Batter": 1, "Batter": 2,
             "All-rounder": 3, "Bowler": 4}
    picked.sort(key=lambda x: order.get(x["role"], 5))
    return {"age_group": age_group, "count": len(picked),
            "players": picked, "warnings": warnings,
            "unavailable_count": len(unavailable)}
