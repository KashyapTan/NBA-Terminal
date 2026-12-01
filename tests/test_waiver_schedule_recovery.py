"""Current public schedule evidence; all league, roster and counter fields are synthetic."""

import asyncio
import copy
import json
from datetime import datetime, timezone
from pathlib import Path

from nba_terminal.services import espn_fantasy as espn
from nba_terminal.services import fantasy_planner_adapter as adapter
from nba_terminal.services.fantasy_schedule import coverage
from tests.test_espn_fantasy_api import HEADERS, PREFIX, client, connect_body, isolated  # noqa: F401

NOW = datetime(2026, 12, 1, 3, 50, tzinfo=timezone.utc)
DATES = ["2026-11-30"] + [f"2026-12-{day:02}" for day in range(1, 7)]
PUBLIC = Path(__file__).parents[1] / "docs/evidence/waiver-data-recovery/public-schedule.json"


def public_schedule():
    return json.loads(PUBLIC.read_text())


def test_complete_team_survives_other_teams_unassigned_cup_games():
    schedules = espn.normalize_schedule(public_schedule(), NOW)
    assert coverage(schedules, 2027, [f"2026-11-{d}" for d in range(23, 30)])["complete"]
    proof = coverage(schedules, 2027, DATES)
    # GSW has a legitimate six-day break, but all 82 games are assigned.
    assert proof["team_game_counts"][9] == 82
    assert 9 in proof["verified_team_ids"]
    # ATL's 81-game inventory has an unresolved hole intersecting Dec5/6.
    assert proof["team_game_counts"][1] == 81
    assert 1 not in proof["verified_team_ids"]
    assert not proof["complete"] and "NBA Cup" in proof["reason"]
    # Complete game count does not waive reciprocity or other malformed evidence.
    broken = copy.deepcopy(schedules)
    broken[9][0]["opponent_pro_team_id"] = 9
    assert 9 not in coverage(broken, 2027, DATES)["verified_team_ids"]


def test_current_cup_blocker_survives_api_refresh_without_erasing_complete_roster(monkeypatch, request):
    raw = request.getfixturevalue("isolated")
    league = raw["league"]
    league["scoringPeriodId"] = 42
    league["settings"]["scheduleSettings"]["matchupPeriods"] = {"2": list(range(42, 49))}
    league["settings"]["acquisitionSettings"].update(matchupAcquisitionLimit=7, matchupLimitPerScoringPeriod=False)
    for team in league["teams"]:
        team["transactionCounter"]["matchupAcquisitionTotals"] = {"2": 2}  # synthetic, never live usage
        for entry in team["roster"]["entries"]:
            p = espn.player_body(entry)
            p.update(proTeamId=9 if team["id"] == 1 else 1, injuryStatus="ACTIVE", injured=False)
            for card in raw["cards"]["players"]:
                if espn.player_id(card) == p["id"]:
                    espn.player_body(card).update(proTeamId=p["proTeamId"], injuryStatus="ACTIVE", injured=False)
    monkeypatch.setattr(
        espn.EspnClient,
        "snapshot",
        lambda self, league, selected: espn.normalize(
            league, public_schedule(), raw["pool"], raw["cards"], raw["transactions"], selected, now=NOW
        ),
    )

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.astimezone(tz) if tz else NOW.replace(tzinfo=None)

    monkeypatch.setattr(adapter, "datetime", Clock)

    async def scenario():
        async with client() as browser:
            assert (await browser.post(PREFIX + "/connect", headers=HEADERS, json=connect_body())).status_code == 200
            for suffix in ("", "?refresh=true"):
                response = await browser.get(PREFIX + "/snapshot" + suffix)
                assert response.status_code == 200
                snapshot = response.json()
                assert snapshot["period"]["dates"] == DATES
                assert snapshot["teams"][0]["roster"][0]["schedule"] is not None
                assert snapshot["teams"][1]["roster"][0]["schedule"] is None
                assert snapshot["projection_metadata"]["schedule_coverage"]["complete"] is False
                result = await browser.post(
                    PREFIX + "/plan",
                    headers=HEADERS | {"X-Fantasy-Search": "progressive"},
                    json={
                        "context": {
                            "league_id": snapshot["league"]["id"],
                            "season_id": 2027,
                            "team_id": 1,
                            "matchup_period_id": 2,
                        }
                    },
                )
                assert result.status_code == 200
                plan = result.json()
                assert plan["evaluation_state"] == "required_inputs_unknown"
                assert plan["actions"] == []
                assert snapshot["teams"][0]["weekly_used_adds"] == 2
                assert snapshot["teams"][0]["remaining_adds"] == 5
                assert "NBA Cup" in plan["projection_metadata"]["schedule_coverage"]["reason"]
            assert (await browser.get(PREFIX + "/status")).json()["connected"] is True

    asyncio.run(scenario())
