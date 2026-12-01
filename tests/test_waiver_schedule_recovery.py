"""Current public schedule evidence; all league, roster and counter fields are synthetic."""

import asyncio
import copy
import gzip
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

from nba_terminal.services import espn_fantasy as espn
from nba_terminal.services import fantasy_nba as nba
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
    # ATL's remaining assignment is outside this horizon under the dated NBA bracket.
    assert proof["team_game_counts"][1] == 81
    assert 1 in proof["verified_team_ids"]
    assert proof["complete"] and proof["assignment_boundary"] == "2026-12-07"
    later = coverage(schedules, 2027, ["2026-12-07", "2026-12-13"])
    assert not later["complete"] and 1 not in later["verified_team_ids"]
    cropped = copy.deepcopy(schedules)
    cropped[1] = cropped[1][:-1]
    assert 1 not in coverage(cropped, 2027, DATES)["verified_team_ids"]
    # Complete game count does not waive reciprocity or other malformed evidence.
    broken = copy.deepcopy(schedules)
    broken[9][0]["opponent_pro_team_id"] = 9
    assert 9 not in coverage(broken, 2027, DATES)["verified_team_ids"]


@pytest.mark.parametrize("nba_available", [False, True])
def test_current_matchup_schedule_recovers_through_api_refresh(monkeypatch, request, nba_available):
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
            league,
            public_schedule(),
            raw["pool"],
            raw["cards"],
            raw["transactions"],
            selected,
            now=NOW,
            nba={"schedule": nba_schedule(), "schedule_status": "fresh"} if nba_available else None,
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
                assert snapshot["teams"][1]["roster"][0]["schedule"] is not None
                assert snapshot["projection_metadata"]["schedule_coverage"]["complete"] is True
                assert snapshot["period"]["schedule_coverage"]["source"] == (
                    "nba_schedule" if nba_available else "espn_schedule"
                )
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
                assert plan["evaluation_state"] != "required_inputs_unknown", plan["data_gaps"]
                assert plan["actions"] == []
                assert snapshot["teams"][0]["weekly_used_adds"] == 2
                assert snapshot["teams"][0]["remaining_adds"] == 5
                assert plan["projection_metadata"]["schedule_coverage"]["complete"] is True
            assert (await browser.get(PREFIX + "/status")).json()["connected"] is True

    asyncio.run(scenario())


def nba_schedule():
    return json.loads(gzip.decompress(PUBLIC.with_name("nba-schedule-stats.json.gz").read_bytes()))


def test_primary_nba_tbd_semifinals_do_not_erase_assigned_current_week():
    raw = nba_schedule()
    schedules = nba.schedule_games(raw, 2027, NOW)
    assert len(schedules) == 30
    proof = coverage(schedules, 2027, DATES)
    assert proof["complete"] and len(proof["verified_team_ids"]) == 30
    assert sum(proof["team_game_counts"].values()) == 2452
    assert nba.validate_schedule(raw, 2027)["complete"]
    assert not coverage(schedules, 2027, ["2026-12-07"])["complete"]
    assert not coverage(schedules, 2027, ["2027-01-04"])["complete"]
    # NBA and ESPN independently report the same actual starts, not invented off days.
    espn_games = espn.normalize_schedule(public_schedule(), NOW)
    for team, games in schedules.items():

        def observations(rows):
            return {(g["date"], g["start_at"], g["opponent_pro_team_id"]) for g in rows if g["date"] in DATES}

        assert observations(games) == observations(espn_games[team])


@pytest.mark.parametrize(
    "corruption", ["earlier", "unknown_team", "stage", "missing_quarterfinal", "one_slot", "timing"]
)
def test_tbd_exception_never_accepts_other_unknown_or_cropped_sources(corruption):
    raw = nba_schedule()
    rows = [g for day in raw["leagueSchedule"]["gameDates"] for g in day["games"]]
    slots = [g for g in rows if g.get("gameSubLabel") == "Semifinal"]
    if corruption == "earlier":
        slots[0]["gameDateEst"] = "2026-12-06T00:00:00Z"
    elif corruption == "timing":
        slots[0]["gameDateTimeUTC"] = "2026-12-03T05:00:00Z"
    elif corruption == "unknown_team":
        slots[0]["homeTeam"]["teamId"] = 999999
    elif corruption == "stage":
        slots[0]["gameSubLabel"] = "Unverified Round"
    else:
        target = (
            slots[0]
            if corruption == "one_slot"
            else next(g for g in rows if g.get("gameSubLabel") == "East Quarterfinal")
        )
        for day in raw["leagueSchedule"]["gameDates"]:
            day["games"] = [g for g in day["games"] if g["gameId"] != target["gameId"]]
    assert nba.schedule_games(raw, 2027, NOW) == {}


def test_dated_contract_does_not_follow_inventory_to_another_year_or_wrong_bracket():
    schedules = espn.normalize_schedule(public_schedule(), NOW)
    assert not coverage(schedules, 2028, DATES)["complete"]
    for game in schedules[1]:
        if game["date"] == "2026-12-04":
            game["opponent_pro_team_id"] = 2
    assert 1 not in coverage(schedules, 2027, DATES)["verified_team_ids"]


def test_primary_stats_fallback_retains_valid_assigned_schedule_after_cdn_failure(monkeypatch):
    calls = []

    def blocked(*args, **kwargs):
        calls.append("cdn")
        raise requests.HTTPError("synthetic CDN 403")

    def stats(**kwargs):
        calls.append("stats")
        assert kwargs == {"season": "2026-27", "timeout": 6}
        return SimpleNamespace(get_dict=nba_schedule)

    monkeypatch.setattr(nba.requests, "get", blocked)
    monkeypatch.setattr(nba.scheduleleaguev2, "ScheduleLeagueV2", stats)
    data = nba.fetch_schedule(2027)
    assert data["_schedule_source"] == "https://stats.nba.com/stats/scheduleleaguev2"
    assert coverage(nba.schedule_games(data, 2027, NOW), 2027, DATES)["complete"]
    assert calls == ["cdn", "stats"]
