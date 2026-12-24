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
