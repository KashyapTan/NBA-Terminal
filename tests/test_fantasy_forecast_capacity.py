"""Forecast playing volume must not depend on unrequested strategic benching."""

import pytest

from nba_terminal.services.fantasy_optimizer import TOTALS, plan_waivers
from tests.test_fantasy_optimizer import fixture, player, rates, totals
from tests.test_fantasy_v8_lineups import FIVE, SHOTS, reconcile


@pytest.mark.parametrize("focus", [FIVE, SHOTS, ["stl", "blk", "to", "fg_pct", "ft_pct"], None])
@pytest.mark.parametrize("banked", [False, True])
def test_identical_rosters_with_open_slots_have_identical_full_volume_forecasts(focus, banked):
    data = fixture()
    data.update(available_adds=0, lineup_slots=["UTIL"] * 2)
    if focus is not None:
        data["selected_categories"] = focus
    data["current_totals"] = data["opponent_totals"] = totals() if banked else dict.fromkeys(TOTALS, 0)
    data["players"] = []
    samples = [
        rates(pts=15, reb=8, ast=3, stl=1, blk=1, to=1, fgm=6, fga=10, ftm=3, fta=3),
        rates(pts=30, reb=5, ast=8, stl=1, blk=0.5, to=5, fgm=10, fga=25, ftm=6, fta=9),
    ]
    for owner in ("user", "opponent"):
        data["players"].extend(
            player(f"{owner}-{index}", owner, data["dates"], current_rates=sample)
            for index, sample in enumerate(samples)
        )
    result = plan_waivers(data)
    for scenario in ("baseline", "projected"):
        forecast = result[scenario]
        assert forecast["games"] == {"user": 4, "opponent": 4}
        assert forecast["user_totals"] == forecast["opponent_totals"]
        for key in TOTALS:
            expected = data["current_totals"][key] + 2 * sum(sample[key] for sample in samples)
            assert forecast["user_totals"][key] == pytest.approx(expected)
    reconcile(result, data)
