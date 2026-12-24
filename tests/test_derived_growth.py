"""The fitted world-demand factor uses the world-demand column and no other.

The factor 1.00742 is fitted, so it must be shown not to be fitted to GDP.
"""

import csv
import json
from pathlib import Path

import pytest

from define_uk.model import derived
from define_uk.model.calibration import PARAMETERS
from define_uk.model.empirical import ROW_DG_IMPLIED
from test_oracle import _TABLES, _run_root, requires_cached_run

ROOT = Path(__file__).resolve().parents[1]
QUARTERS = 216


def _write(path, columns):
    with path.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(columns)
        w.writerows(zip(*columns.values()))
    return path


def _demand(factor=1.00742):
    return [float(f"{100 * factor ** max(0, t - 143):.4g}") for t in range(QUARTERS)]


def test_the_fit_needs_only_the_world_demand_column(tmp_path):
    only = _write(tmp_path / "only.csv", {"RoW_DR": _demand()})
    assert derived.fit_world_demand_growth(only) == pytest.approx(1.00742, abs=1.5e-5)


def test_no_other_column_can_move_the_fit(tmp_path):
    """GDP and exports are unusable text here: reading either would raise."""
    junk = ["not a number"] * QUARTERS
    clean = _write(tmp_path / "clean.csv", {"RoW_DR": _demand()})
    dirty = _write(tmp_path / "dirty.csv", {
        "GDP": junk, "GDP_R": junk, "RoW_DR": _demand(), "EXP": junk, "RoW_D": junk})
    assert (derived.fit_world_demand_growth(dirty)
            == derived.fit_world_demand_growth(clean))


def test_the_fit_follows_the_world_demand_column(tmp_path):
    other = _write(tmp_path / "other.csv", {"RoW_DR": _demand(1.005)})
    assert derived.fit_world_demand_growth(other) == pytest.approx(1.005, abs=1.5e-5)


def test_both_gdp_gaps_are_reported():
    """The fitted factor is never quoted without the result it replaces."""
    results = json.loads((ROOT / "validation" / "cleanroom_results.json").read_text())
    assert results["world_demand_factor"] == {
        "fitted": ROW_DG_IMPLIED, "printed": PARAMETERS["ROW_Dg"]}
    evaluation = json.loads((ROOT / "validation" / "evaluation.json").read_text())
    values = {c["id"]: c["value"] for c in evaluation["checks"]}
    for id_, solve in (("cleanroom_gdp_gap_fitted", "fitted_world_demand"),
                       ("cleanroom_gdp_gap_unfitted", "printed_world_demand")):
        assert values[id_] == results["solves"][solve]["GDP"]["max_abs_gap"]


@requires_cached_run
def test_the_constant_is_the_fit_in_every_cached_file():
    files = sorted((_run_root() / _TABLES).rglob("Variables_*.csv"))
    assert len(files) == 30
    assert {derived.fit_world_demand_growth(f) for f in files} == {ROW_DG_IMPLIED}


# --- the list committed before anything was derived (issue #17) -----------

CANDIDATES = json.loads(
    (ROOT / "validation" / "growth_parameter_candidates.json").read_text())


def test_world_price_growth_reads_only_the_price_column(tmp_path):
    prices = [float(f"{1.02 ** (t / 10):.4g}") for t in range(QUARTERS)]
    path = _write(tmp_path / "p.csv", {"GDP": ["x"] * QUARTERS, "P_F": prices})
    growth = derived.world_price_growth(path)
    assert growth[1:] == [b / a for a, b in zip(prices, prices[1:])]


def test_the_one_measurement_is_reported_as_it_came_out():
    """World prices are the one candidate. Putting its own column's growth
    in moved the nominal GDP gap from 1.232% to 1.260% (real GDP 1.402%
    both times), with Eq. (49) as printed: slightly worse, so it does
    not explain the residual. Nothing else was tried. The default solve has
    used it since, for its derivation and not for this result. The committed
    file re-solves both with every later form: 1.218% and 1.248%."""
    assert [c["parameter"] for c in CANDIDATES["candidates"]] == ["ROW_Pg"]
    solves = json.loads(
        (ROOT / "validation" / "cleanroom_results.json").read_text())["solves"]
    before = solves["printed_markup"]["GDP"]["max_abs_gap"]
    after = solves["printed_markup_fitted_prices"]["GDP"]["max_abs_gap"]
    assert (before, after) == (0.01218, 0.01248)


@requires_cached_run
def test_printed_world_price_growth_drifts_from_the_printed_price_level():
    """What the rounding costs: 1.007 or 1.006 a quarter, compounded, is up
    to 0.56% off the run's own foreign price level."""
    path = _run_root() / _TABLES / "gvt_investment" / "Variables_Baseline.csv"
    level = derived.read_column(path, "P_F")
    printed = derived.read_column(path, "RoW_Pg")
    solved, worst = level[derived.SIM_START - 1], 0.0
    for t in range(derived.SIM_START, len(level)):
        solved *= printed[t]
        worst = max(worst, abs(solved / level[t] - 1))
    assert worst == pytest.approx(0.0056, abs=1e-4)


# --- used by the default solve since 24 December 2026 ---------------------
# Decided on its derivation: it met the four conditions of the rule above,
# which was written first, and g_LFOBR is already derived the same way.


def test_the_solve_uses_the_derived_world_price_growth():
    from define_uk.model.scenario import scenario_inputs

    rows = [{"P_F": 1.0, "RoW_Pg": 1.007}, {"P_F": 1.01, "RoW_Pg": 1.007}]
    assert scenario_inputs(rows)[1]["ROW_Pg"] == pytest.approx(1.01)
    # A reference that already carries the registry's name keeps its value.
    rows[1]["ROW_Pg"] = 1.5
    assert scenario_inputs(rows)[1]["ROW_Pg"] == 1.5


@requires_cached_run
def test_world_prices_are_an_input_and_both_columns_agree():
    """P_F is the same in all 30 files, so no policy moves it: it is an
    input of the run, not an outcome. And P_F / P_F(-1) agrees with the
    run's own RoW_Pg in every quarter, to what printing both allows, so it
    is that parameter with more figures and not another one."""
    files = sorted((_run_root() / _TABLES).rglob("Variables_*.csv"))
    level = derived.read_column(files[0], "P_F")
    assert len(files) == 30
    for f in files:
        assert derived.read_column(f, "P_F") == level
        ratio = derived.world_price_growth(f)
        printed = derived.read_column(f, "RoW_Pg")
        for t in range(derived.SIM_START, QUARTERS):
            # half a unit of the 4th figure of each of the three numbers
            bound = 5e-4 * (1 / level[t] + 1 / level[t - 1] + 1 / printed[t])
            assert abs(ratio[t] / printed[t] - 1) <= bound, (f, t)


@requires_cached_run
def test_the_solved_world_price_now_returns_its_own_column():
    """By construction: Eq. (376) then rebuilds P_F, so the foreign price
    level is an input and no longer tests anything about the model."""
    from define_uk.model.registry import Registry
    from define_uk.model.scenario import load_reference, scenario_inputs, solve_path
    from define_uk.model.sectors import build_registry

    ref = scenario_inputs(load_reference(
        _run_root() / _TABLES / "gvt_investment" / "Variables_Baseline.csv"))
    only = Registry()
    only.add(next(e for e in build_registry() if e.name == "PF"))
    path = solve_path(only, ref)
    for t in range(derived.SIM_START, QUARTERS):
        assert path[t]["PF"] == pytest.approx(ref[t]["P_F"], rel=1e-9)
