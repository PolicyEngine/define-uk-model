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
    REAL_PATHS, SIM_START, load_reference, quarter_label, scenario_inputs, solve_path)
from define_uk.model.registry import TEST_REF, Equation  # noqa: E402
from define_uk.model.sectors import build_registry  # noqa: E402
from define_uk.scenarios import _TABLES, _run_root  # noqa: E402
from define_uk.upstream import UPSTREAM_COMMIT  # noqa: E402

OUT = ROOT / "validation" / "cleanroom_results.json"
BASELINE = "gvt_investment/Variables_Baseline.csv"
PARAMETER_FILE = "gvt_investment/Parameters-sorted_Baseline.csv"
POLICY_START = 160  # 2027Q1
# Nominal columns the run computes from its own price level. The solve reads
# only their real paths (empirical.ADDED_FORMS).
PRICED_BY_THE_RUN = REAL_PATHS
# What the solve still reads from the run after 2022Q4 although it differs
# between the run's Baseline and policy files: the power subsidy.
SUBSIDY = ("SUBS_PS", "SPEND_GVTPS")
VARIABLES = ("GDP", "GDP_R", "EMIS")
DIGITS = 5


def _alpha_pp() -> float:
    """The Baseline file's own alpha_PPLR (issue #20), read, not typed."""
    import csv
    with (_run_root() / _TABLES / PARAMETER_FILE).open(newline="") as fh:
        head, row = list(csv.reader(fh))[:2]
    return float(dict(zip((h.strip() for h in head), row))["alpha_PPLR"])


# Eqs. (78), (79), (127) and (137): the forms of 2026-12-24 that the solves
# "as it stood" below must not have.
GENERATION_COSTS = ("COST_PSNFF", "COST_PSFF", "K_PSFFR", "DSR_PS")


def registry(fitted_world_demand: bool, lagged_markup: bool = True,
             generation_costs: bool = True):
    """Empirical forms; Eq. (372) at the fitted or at the printed factor;
    Eq. (49) with the mark-up lagged or as the manual prints it; the
    generation costs and fossil depreciation as the run has them or as the
    manual prints them."""
    reg = build_registry("empirical")
    printed = (() if fitted_world_demand else ("ROW_DR",)) + (
        () if lagged_markup else ("P_P",)) + (
        () if generation_costs else GENERATION_COSTS)
    for eq in build_registry():
        if eq.name in printed:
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
    given = {name: [r[name] for r in ref] for name in PRICED_BY_THE_RUN}
    printed_rate = {"ROW_Pg": [r["RoW_Pg"] for r in ref]}
    # printed_world_prices is the model as it stood before the derived world
    # price growth. The last two also keep Eq. (49) as printed and the run's
    # own nominal columns: the model as it stood before the lagged mark-up, and the one
    # measurement fixed in advance by
    # validation/growth_parameter_candidates.json, which was made on it.
    solves = {
        name: gaps(solve_path(registry(fitted, lagged, costs), ref, max_iter=5000,
                              overrides={"alpha_PP": alpha, **extra}), ref)
        for name, fitted, lagged, costs, extra in (
            ("fitted_world_demand", True, True, True, {}),
            ("printed_world_demand", False, True, True, {}),
            ("printed_world_prices", True, True, False, printed_rate),
            ("printed_markup", True, False, False, {**given, **printed_rate}),
            ("printed_markup_fitted_prices", True, False, False,
             {**given, "ROW_Pg": price}))}
    p_p = [r["P_P"] for r in ref]
    forms = registry(True)
    for name in SUBSIDY:  # its real path in the Baseline file times our P_P
        forms.add(Equation(name, TEST_REF, "identity",
                           lambda s, l, n=name: s[f"{n}_REAL"] * s["P_P"]))
    real = {f"{n}_REAL": [r[n] / p for r, p in zip(ref, p_p)] for n in SUBSIDY}
    with_run_prices = {
        name: gaps(solve_path(reg, ref, max_iter=5000,
                              overrides={"alpha_PP": alpha, **over}), ref)
        for name, reg, over in (
            *((k, registry(True), {k: v}) for k, v in given.items()),
            ("all_three", registry(True), given),
            ("none_and_the_subsidy_from_our_prices", forms, real))}
    return {
        "generator": "scripts/measure_cleanroom.py",
        "what": "Clean-room whole-model baseline (empirical forms, no variable "
                "with an equation held) against the cached run. It reads the "
                "run's power subsidy and no other outcome of the run after "
                "2022Q4. Internal check only.",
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
        "run_price_level_read": {
            "what": "The run computes these nominal columns as a fixed real "
                    "path times its own producer price. The headline solve "
                    "uses the real path and our price. Here the run's "
                    "nominal column is read instead, one at a time and "
                    "together: what each one is worth to the gap. The last "
                    "entry goes the other way and also prices the Baseline's "
                    "power subsidy with our prices.",
            "solves": with_run_prices},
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
