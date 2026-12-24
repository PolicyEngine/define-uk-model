"""The breakdown of the investment response: a diagnosis, never served."""

import json
import re
import sys
from pathlib import Path

import pytest

from test_oracle import requires_cached_run

ROOT = Path(__file__).resolve().parents[1]
RESULT = json.loads((ROOT / "validation" / "multiplier_breakdown.json").read_text())
COLUMNS = ("nominal_gdp_per_pound", "cumulative_nominal_gdp_bn",
           "cumulative_real_gdp_bn", "price_level_effect_2040Q4_pct")


def test_two_opposite_orders_share_their_end_points():
    first, second = RESULT["orders"]
    assert first["order"] == second["order"][::-1] == list(RESULT["steps"])
    for end in (0, -1):
        assert ({c: first["rows"][end][c] for c in COLUMNS}
                == {c: second["rows"][end][c] for c in COLUMNS})
    assert len(RESULT["every_combination"]) == 2 ** len(RESULT["steps"])


def test_nominal_and_real_gdp_are_always_given_together():
    rows = [RESULT["run"], *RESULT["every_combination"].values(),
            *(r for o in RESULT["orders"] for r in o["rows"])]
    for row in rows:
        assert set(COLUMNS) <= set(row)


def test_steps_that_read_an_outcome_of_the_run_say_so():
    assert [s for s, v in RESULT["steps"].items() if v["reads_run_outcomes"]] == [
        "subsidy", "investment_split"]
    assert "Diagnosis only" in RESULT["steps"]["investment_split"]["what"]


def test_the_published_multiplier_is_untouched_and_nothing_serves_this():
    served = json.loads((ROOT / "validation" / "reference_outputs.json").read_text())
    assert re.findall(r'"multiplier": ([\d.]+)', json.dumps(served))[0] == "2.25"
    assert "stays 2.25" in RESULT["what"] and "Not validated" in RESULT["what"]
    for path in (ROOT / "src").rglob("*.py"):
        assert "multiplier_breakdown" not in path.read_text(), path
    assert "multiplier_breakdown" not in (
        ROOT / "validation" / "evaluation.json").read_text()


def test_the_document_quotes_the_file():
    text = (ROOT / "REIMPLEMENTATION.md").read_text()
    for order in RESULT["orders"]:
        for r in order["rows"]:
            assert (f"| {r['nominal_gdp_per_pound']:.2f} | "
                    f"{r['cumulative_nominal_gdp_bn']:+.1f} | "
                    f"{r['cumulative_real_gdp_bn']:+.1f} | "
                    f"{r['price_level_effect_2040Q4_pct']:+.2f}% |") in text


def test_the_alpha_pp_step_is_additive_and_overstates_the_run():
    """With no policy at all the step is as large as with it, and where the
    run's own files show the effect (2027-2031) ours is larger on nominal
    GDP. So the size of the alpha_PP step here is not the run's."""
    alone = RESULT["without_the_policy"]
    nominal = "cumulative_nominal_gdp_bn"
    step = RESULT["what_each_step_adds_over_all_orders"]["alpha_PP"][nominal]
    ours = alone["ours_2027_2040"]["alpha_PP"][nominal]
    assert step["min"] - 1 < ours < step["max"] + 1
    run = [r[nominal] for r in alone["run_2027_2031"].values()]
    assert run == [15.7, 17.1]
    over = {k: sorted(round(100 * (v[nominal] / r - 1)) for r in run)
            for k, v in alone["ours_2027_2031"].items()}
    assert over == {"alpha_PP": [57, 71], "alpha_PP+starting_markup": [5, 14]}
    text = (ROOT / "REIMPLEMENTATION.md").read_text()
    assert "57% to 71%" in text and "5% to 14%" in text
    assert "is not established" in text and "largest part" not in text


@requires_cached_run
def test_the_run_figures_are_the_published_multiplier():
    assert RESULT["run"]["nominal_gdp_per_pound"] == pytest.approx(2.25, abs=0.005)


@requires_cached_run
def test_the_breakdown_is_not_stale():
    sys.path.insert(0, str(ROOT / "scripts"))
    import multiplier_breakdown

    assert multiplier_breakdown.is_current()
