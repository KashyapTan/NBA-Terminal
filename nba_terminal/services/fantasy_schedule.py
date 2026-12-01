"""Coverage checks shared by NBA and ESPN schedule observations.

An endpoint name or 30 dictionary keys alone cannot attest full season coverage.
The Cup initially leaves two games per team unassigned; its open window stays unknown.
"""

from __future__ import annotations

from datetime import date, timedelta


def cup_assignment_boundary(schedules: dict, year: int) -> date | None:
    """Recognize the observed 2026 knockout inventory, never guess from a gap.

    NBA's Nov 28 dated bracket assigns these quarterfinals on Dec 4/5. Its
    rules put the quarterfinal losers' next game on Dec 7, 9 or 10 and the
    semifinals on Dec 8/9. Thus the one unresolved assignment cannot affect
    Nov 30-Dec 6. This season-specific proof expires at Dec 7; other seasons,
    missing quarterfinals, or a cropped inventory retain conservative checks.
    Sources: https://www.nba.com/news/emirates-nba-cup-key-dates-schedule
    and https://www.nba.com/news/nba-cup-101 (verified Dec 1, 2026 UTC).
    """
    if year != 2027 or set(schedules) != set(range(1, 31)):
        return None
    quarterfinals = ((1, 20, "2026-12-04"), (6, 24, "2026-12-04"), (8, 2, "2026-12-05"), (22, 29, "2026-12-05"))
    participants = {team for home, away, _ in quarterfinals for team in (home, away)}
    if any(
        len({str(g.get("game_id")) for g in games}) != (81 if team in participants else 82)
        for team, games in schedules.items()
    ):
        return None
    for home, away, day in quarterfinals:
        for team, opponent in ((home, away), (away, home)):
            if not any(g.get("date") == day and g.get("opponent_pro_team_id") == opponent for g in schedules[team]):
                return None
    return date(2026, 12, 7)


def coverage(schedules: dict, year: int, dates=()) -> dict:
    reasons = []
    teams = set(range(1, 31))
    if set(schedules) != teams:
        reasons.append("All 30 NBA team schedules are required")
    counts = {team: len({str(g.get("game_id")) for g in games}) for team, games in schedules.items()}
    if any(n < 80 or n > 82 for n in counts.values()) or not counts:
        reasons.append("Season inventory must contain 80–82 distinct regular-season games per team")
    invalid = {team for team, n in counts.items() if not 80 <= n <= 82}
    if dates and any(date.fromisoformat(d) >= date(year - 1, 12, 20) for d in dates):
        incomplete_cup = {team for team, n in counts.items() if n < 82}
        if incomplete_cup:
            reasons.append("After the NBA Cup, all 82 regular-season game assignments are required")
            invalid.update(incomplete_cup)
    observations = {}
    anchors = set()
    boundary = None
    try:
        for team, games in schedules.items():
            for g in games:
                day = date.fromisoformat(g["date"])
                if not date(year - 1, 7, 1) <= day < date(year, 7, 1):
                    reasons.append("Schedule season/date mismatch")
                    invalid.add(team)
                anchors.add(day - timedelta(days=g["scoring_period_id"]))
                key = (str(g["game_id"]), g["start_at"])
                observations.setdefault(key, set()).add((team, g["opponent_pro_team_id"]))
                if g.get("game_id") is None:
                    reasons.append("Missing game identity")
                    invalid.add(team)
        for pairs in observations.values():
            if len(pairs) != 2 or any((other, team) not in pairs for team, other in pairs):
                reasons.append("Missing reciprocal team/game observation")
                invalid.update(team for pair in pairs for team in pair)
        if len(anchors) != 1:
            reasons.append("Conflicting scoring calendar anchors")
            invalid.update(schedules)
        # 80 assigned games are legitimate outside the as-yet-undecided Cup gap.
        # Refuse a zero-game assertion within any long late-Nov/Dec schedule hole.
        boundary = cup_assignment_boundary(schedules, year)
        horizon_verified = boundary and dates and all(date.fromisoformat(d) < boundary for d in dates)
        if boundary and dates and not horizon_verified:
            reasons.append("NBA Cup assignment coverage is unverified on or after " + boundary.isoformat())
            invalid.update(team for team, n in counts.items() if n < 82)
        if dates and not horizon_verified and any(n < 82 for n in counts.values()):
            for team, games in schedules.items():
                # An unassigned game on another team cannot make this team's
                # complete 82-game inventory unknown. Other structural checks
                # above still apply, including reciprocal observations.
                if counts[team] >= 82:
                    continue
                days = sorted({date.fromisoformat(g["date"]) for g in games})
                for first, last in zip(days, days[1:]):
                    if first.month in (11, 12) and (last - first).days > 5:
                        if any(first < date.fromisoformat(d) < last for d in dates):
                            reasons.append("NBA Cup dates/opponents are not yet fully assigned")
                            invalid.add(team)
    except (KeyError, ValueError, TypeError):
        reasons.append("Malformed schedule observation")
        invalid.update(schedules)
    reasons = list(dict.fromkeys(reasons))
    return {
        "complete": not reasons,
        "reason": "; ".join(reasons) or "Verified reciprocal season inventory for requested horizon",
        "team_game_counts": counts,
        "verified_team_ids": sorted(set(schedules) - invalid),
        "assignment_boundary": boundary.isoformat() if boundary else None,
        "assignment_basis": "NBA 2026 dated quarterfinal bracket and earliest next-round date" if boundary else None,
    }
