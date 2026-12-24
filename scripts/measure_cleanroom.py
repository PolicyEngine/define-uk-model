"""Measure the clean-room baseline against the cached run.

Writes validation/cleanroom_results.json. It needs the local cached run
(output CSVs only), so CI never runs it: CI reads the committed file, and
tests/test_evaluation.py re-measures it wherever a cache exists.

    python scripts/measure_cleanroom.py           # rewrite the file
    python scripts/measure_cleanroom.py --check   # fail if it is stale

Everything here compares our model with the cached run it was diagnosed
from. It is an internal check, never validation against an outside number.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from define_uk.model import derived, empirical  # noqa: E402
from define_uk.model.calibration import PARAMETERS  # noqa: E402
from define_uk.model.scenario import (  # noqa: E402
    SIM_START, load_reference, quarter_label, scenario_inputs, solve_path)
from define_uk.model.sectors import build_registry  # noqa: E402
from define_uk.scenarios import _TABLES, _run_root  # noqa: E402
from define_uk.upstream import UPSTREAM_COMMIT  # noqa: E402

OUT = ROOT / "validation" / "cleanroom_results.json"
BASELINE = "gvt_investment/Variables_Baseline.csv"
PARAMETER_FILE = "gvt_investment/Parameters-sorted_Baseline.csv"
POLICY_START = 160  # 2027Q1
VARIABLES = ("GDP", "GDP_R", "EMIS")
DIGITS = 5


def _alpha_pp() -> float:
    """The Baseline file's own alpha_PPLR (issue #20), read, not typed."""
    import csv
    with (_run_root() / _TABLES / PARAMETER_FILE).open(newline="") as fh:
        head, row = list(csv.reader(fh))[:2]
    return float(dict(zip((h.strip() for h in head), row))["alpha_PPLR"])


def registry(fitted_world_demand: bool, split_rate: bool = True):
    """Empirical forms; Eq. (372) at the fitted or at the printed factor;
    power capital at two depreciation rates or at the manual's one."""
    reg = build_registry("empirical")
    drop = () if fitted_world_demand else ("ROW_DR",)
    drop += () if split_rate else empirical.SPLIT_RATE_FORMS
    for eq in build_registry():
        if eq.name in drop:
            reg.replace(eq)
    return reg


def gaps(path, ref) -> dict:
    out = {}
    for v in VARIABLES:
        rel = {t: path[t][v] / ref[t][v] - 1 for t in range(SIM_START, len(ref))}
        worst = max(rel, key=lambda t: abs(rel[t]))
        out[v] = {"max_abs_gap": round(abs(rel[worst]), DIGITS),
                  "worst_quarter": quarter_label(worst),
                  "signed_gap_worst_quarter": round(rel[worst], DIGITS),
                  "signed_gap_2040Q4": round(rel[len(ref) - 1], DIGITS)}
        if v == "EMIS":
            window = range(POLICY_START, len(ref))
            out[v]["cumulative_gap_2027_2040"] = round(
                sum(path[t][v] for t in window)
                / sum(ref[t][v] for t in window) - 1, DIGITS)
    return out


def measure() -> dict:
    ref = scenario_inputs(load_reference(_run_root() / _TABLES / BASELINE))
    alpha = _alpha_pp()
    price = derived.world_price_growth(_run_root() / _TABLES / BASELINE)
    # The last two keep the manual's one depreciation rate: the model as it
    # stood before the second rate, and the one measurement fixed in advance
    # by validation/growth_parameter_candidates.json, which was made on it.
    solves = {
        name: gaps(solve_path(registry(fitted, split), ref, max_iter=5000,
                              overrides={"alpha_PP": alpha, **extra}), ref)
        for name, fitted, split, extra in (
            ("fitted_world_demand", True, True, {}),
            ("printed_world_demand", False, True, {}),
            ("one_depreciation_rate", True, False, {}),
            ("one_depreciation_rate_fitted_prices", True, False,
             {"ROW_Pg": price}))}
    return {
        "generator": "scripts/measure_cleanroom.py",
        "what": "Clean-room whole-model baseline (empirical forms) against "
                "the cached run. Internal check only.",
        "read_from_the_run": "delta_KPSFF, the fossil capital depreciation "
                             "rate. It is an outcome in the run and an input "
                             "path here. The one_depreciation_rate solves do "
                             "not use it.",
        "upstream_commit": UPSTREAM_COMMIT,
        "file": BASELINE,
        "quarters": f"{quarter_label(SIM_START)}-{quarter_label(len(ref) - 1)}",
        "gap": "solved / cached - 1, a share",
        "variables": {"GDP": "nominal GDP", "GDP_R": "real GDP",
                      "EMIS": "total emissions"},
        "alpha_PP": alpha,
        "world_demand_factor": {"fitted": empirical.ROW_DG_IMPLIED,
                                "printed": PARAMETERS["ROW_Dg"]},
        "solves": solves,
    }


def _same(a, b, tol=2e-5) -> bool:
    if isinstance(a, dict):
        return (isinstance(b, dict) and a.keys() == b.keys()
                and all(_same(a[k], b[k], tol) for k in a))
    if isinstance(a, float):
        return abs(a - b) <= tol
    return a == b


def is_current() -> bool:
    """Two units of the last digit: summation differs across Pythons."""
    return _same(measure(), json.loads(OUT.read_text()))


if __name__ == "__main__":
    if "--check" in sys.argv:
        if not is_current():
            sys.exit(f"{OUT} is stale: run python scripts/measure_cleanroom.py")
        print("current")
    else:
        OUT.write_text(json.dumps(measure(), indent=2) + "\n")
        print(OUT.read_text())
