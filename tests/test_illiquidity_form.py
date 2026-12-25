"""The opt-in form of Eq. (136), power-sector illiquidity (illiquidity.py).

Internal check against the cached run. The form was scored on every cached
file the day it was found, so no test here is a held-out pass.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from define_uk.model import illiquidity
from define_uk.model.calibration import INITIAL_VALUES
from define_uk.model.sectors import build_registry
from test_generation_cost import BROKEN, _misses, files  # noqa: F401
from test_oracle import requires_cached_run

RESULTS = json.loads((Path(__file__).resolve().parents[1] / "validation"
                      / "cleanroom_scenarios.json").read_text())
SOLVES = RESULTS["solves"]
SHORTAGE = set(RESULTS["diagnosis"]["shortage"])
FOLLOWED = set(SOLVES["illiquidity_form"]) - SHORTAGE
GPI = "gvt_investment/GPI + Green Bonds"


def _form(func):
    return lambda s, l, t, f: func(s, l)


# --- hermetic -------------------------------------------------------------

def test_the_printed_equation_stays_the_default():
    printed = {e.name: e for e in build_registry()}
    default = {e.name: e for e in build_registry("empirical")}
    assert default["ILLIQ_PS"].func.__code__ is printed["ILLIQ_PS"].func.__code__
    changed = {e.name for e in illiquidity.apply(build_registry("empirical"))
               if e.func.__code__ is not default[e.name].func.__code__}
    assert changed == {"ILLIQ_PS"}


def test_it_is_the_printed_equation_at_one_rate_without_growth_or_subsidy():
    state = dict(INITIAL_VALUES, SUBS_PS=0.0, GCF_PS=2.0)
    state.update(delta_KPS=0.01227, delta_KPSFF=0.01227,
                 K_PS=state["K_PSFF"] + state["K_PSNFF"])
    printed = {e.name: e.func for e in build_registry()}["ILLIQ_PS"]
    assert illiquidity.FORM(state, state) == pytest.approx(printed(state, state), rel=1e-12)


def test_scenarios_without_a_shortage_follow_the_run():
    for setting, limits in (
            ("illiquidity_form", {"GDP": 0.0023, "GDP_R": 0.0008, "EMIS": 0.0015}),
            ("illiquidity_form_printed_world_demand",
             {"GDP": 0.0345, "GDP_R": 0.0136, "EMIS": 0.0122})):
        for v, limit in limits.items():
            assert max(SOLVES[setting][n][v]["level_gap"] for n in FOLLOWED) < limit


def test_green_public_investment_moves_towards_the_run():
    for setting, nominal, real in (
            ("fitted_world_demand", 263.1, 283.0),
            ("illiquidity_form", 217.5, 249.2),
            ("illiquidity_form_printed_world_demand", 222.9, 253.1)):
        r = SOLVES[setting][GPI]
        assert r["GDP"]["effect_ours"] == pytest.approx(nominal, abs=0.1)
        assert r["GDP_R"]["effect_ours"] == pytest.approx(real, abs=0.1)
        assert r["GDP"]["effect_run"] == pytest.approx(205.1, abs=0.1)
        assert r["GDP_R"]["effect_run"] == pytest.approx(252.2, abs=0.1)


def test_some_nominal_effects_move_away_from_the_run():
    """Recorded so that the improvement is not read as one in every row."""
    def miss(setting, name):
        r = SOLVES[setting][name]["GDP"]
        return abs(r["effect_ours"] - r["effect_run"])
    assert {n for n in FOLLOWED
            if miss("illiquidity_form", n) > miss("fitted_world_demand", n)} == {
        "gvt_investment/Green Power Subsidy",
        "housing_regulation/Housing Regulation",
        "housing_regulation/Housing Regulation + Subsidy",
        "power_sector_regulation/false_confidence/Power Sector Subsidy",
        "power_sector_regulation/poor_credibility/Fossil Fuel Ban + Subsidy"}


# --- cached run -----------------------------------------------------------

@requires_cached_run
def test_two_files_single_out_the_form(files):  # noqa: F811
    two = {f: files[f] for f in illiquidity.SETTLE}
    assert not _misses(_form(illiquidity.FORM), "ILLIQ_PS", two)
    for name, rival in illiquidity.RIVALS.items():
        missed = {f for f, _ in _misses(_form(rival), "ILLIQ_PS", two)}
        assert missed == set(two), name


@requires_cached_run
def test_each_part_of_the_change_is_needed(files):  # noqa: F811
    """Added after the main check: the form less one part at a time. The
    subsidy term is the rival "two rates, lagged"."""
    i, two = illiquidity, {f: files[f] for f in illiquidity.SETTLE}
    same_quarter = i._ratio_of_flows(i._wear("K_PSFF", False), 1.0, 1.0)
    one_rate = i._ratio_of_flows(
        lambda s, l: i._NFF * (l["K_PSNFF"] + l["K_PSFF"]), 1.0, 1.0)
    count = lambda form: [len(_misses(_form(form), "ILLIQ_PS", {f: d}))
                          for f, d in two.items()]
    assert count(same_quarter) == [3, 18]
    assert count(one_rate) == [59, 67]


@requires_cached_run
def test_it_misses_only_where_the_run_breaks_its_own_accounting(files):  # noqa: F811
    assert _misses(_form(illiquidity.FORM), "ILLIQ_PS", files) == BROKEN
