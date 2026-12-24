"""What separates our model's green public investment response from the run's.

Writes validation/multiplier_breakdown.json. It needs the local cached run
(output CSVs only), so CI never runs it: CI reads the committed file, and
tests/test_multiplier_breakdown.py re-measures it wherever a cache exists.

    python scripts/multiplier_breakdown.py           # rewrite the file
    python scripts/multiplier_breakdown.py --check   # fail if it is stale

This is a diagnosis with our clean-room model, not validated. It explains a
difference between two models. It does not change the published multiplier
of 2.25, and none of its figures is a replacement for it.

Our policy solve changes one thing, the spending. The run's policy file
differs from its Baseline file in more than that. Four differences are put
into our solves here, in every combination. The steps are close to additive.
"""

from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from measure_cleanroom import _alpha_pp, _same  # noqa: E402

from define_uk.model.calibration import PARAMETERS  # noqa: E402
from define_uk.model.scenario import (  # noqa: E402
    SIM_START, load_reference, quarter_label, scenario_inputs, solve_path)
from define_uk.model.sectors import build_registry  # noqa: E402
from define_uk.scenarios import _TABLES, _run_root  # noqa: E402
from define_uk.upstream import UPSTREAM_COMMIT  # noqa: E402

OUT = ROOT / "validation" / "multiplier_breakdown.json"
FILES = {"baseline": "gvt_investment/Variables_Baseline.csv",
         "policy": "gvt_investment/Variables_GPI + Green Bonds.csv"}
WINDOW_START = 160  # 2027Q1
SEEN_UNTIL = 180  # 2032Q1, when the first file's ban starts
WITNESSES = {
    "ban_that_starts_in_2032": "power_sector_regulation/no_forward_guidance/"
                               "Variables_Fossil Fuel Ban.csv",
    "housing_regulation": "housing_regulation/Variables_Housing Regulation.csv"}

STEPS = {
    "alpha_PP": {
        "what": "Policy solve at alpha_PP = 0.2762, the policy file's value; "
                "the Baseline file has 0.2748 (issue #20).",
        "reads_run_outcomes": False},
    "starting_markup": {
        "what": "Policy solve starts from the policy file's 2022Q4 mark-up, "
                "0.1704; the Baseline file has 0.176.",
        "reads_run_outcomes": False},
    "subsidy": {
        "what": "Policy solve takes the power sector subsidy SUBS_PS from the "
                "policy file, where public investment replaces it. In this "
                "file the subsidy is zero in every quarter, so the step "
                "removes it. In other policy files the same column is an "
                "outcome of the run.",
        "reads_run_outcomes": True},
    "investment_split": {
        "what": "Both solves read the run's own non-fossil share of power "
                "investment, prop_NFF, each from its own file. Diagnosis "
                "only: this is an outcome of the run.",
        "reads_run_outcomes": True},
}
ORDERS = [tuple(STEPS), tuple(reversed(STEPS))]


def _column(path, name):
    return [r[name] for r in path]


def _effect(policy, base, spending) -> dict:
    window = range(WINDOW_START, len(base))
    nominal, real = (sum(policy[t][v] - base[t][v] for t in window)
                     for v in ("GDP", "GDP_R"))
    price = policy[-1]["P"] / base[-1]["P"] - 1
    return {"nominal_gdp_per_pound": round(nominal / spending, 3),
            "cumulative_nominal_gdp_bn": round(nominal, 1),
            "cumulative_real_gdp_bn": round(real, 1),
            "price_level_effect_2040Q4_pct": round(100 * price, 2)}


def _key(steps) -> str:
    return "+".join(s for s in STEPS if s in steps) or "none"


def measure() -> dict:
    root = _run_root() / _TABLES
    ref, gpi = (scenario_inputs(load_reference(root / f)) for f in FILES.values())
    registry, alpha = build_registry("empirical"), _alpha_pp()
    spending = sum(g["SPEND_GVTPS"] - b["SPEND_GVTPS"]
                   for g, b in zip(gpi[SIM_START:], ref[SIM_START:]))
    other_start = [dict(r) for r in ref]
    other_start[SIM_START - 1]["mu"] = gpi[SIM_START - 1]["mu"]

    def solve(reference=ref, **over):
        return solve_path(registry, reference, max_iter=5000,
                          overrides={"alpha_PP": alpha, **over})

    def shocked(steps, **extra):
        over = {"SPEND_GVTPS": _column(gpi, "SPEND_GVTPS"), **extra}
        if "alpha_PP" in steps:
            over["alpha_PP"] = PARAMETERS["alpha_PPLR"]
        if "subsidy" in steps:
            over["SUBS_PS"] = _column(gpi, "SUBS_PS")
        if "investment_split" in steps:
            over["prop_NFF"] = _column(gpi, "prop_NFF")
        return solve(other_start if "starting_markup" in steps else ref, **over)

    bases = {False: solve(), True: solve(prop_NFF=_column(ref, "prop_NFF"))}
    combos = {}
    for n in range(len(STEPS) + 1):
        for steps in itertools.combinations(STEPS, n):
            combos[_key(steps)] = _effect(
                shocked(steps), bases["investment_split" in steps], spending)

    orders = []
    for order in ORDERS:
        rows = [{"after": "none", **combos["none"]}]
        for i, step in enumerate(order, 1):
            rows.append({"after": step, **combos[_key(order[:i])]})
        orders.append({"order": list(order), "rows": rows})

    adds = {}
    for step in STEPS:
        others = [s for s in STEPS if s != step]
        adds[step] = {}
        for measure_ in ("cumulative_nominal_gdp_bn", "cumulative_real_gdp_bn"):
            parts = [combos[_key((*c, step))][measure_] - combos[_key(c)][measure_]
                     for n in range(len(others) + 1)
                     for c in itertools.combinations(others, n)]
            adds[step][measure_] = {"min": round(min(parts), 1),
                                    "max": round(max(parts), 1)}

    # The file differences with no policy at all, against the two policy files
    # that show them through 2031: one whose policy does nothing before 2032,
    # and one with an active policy (tests/test_alpha_pp_confound.py).
    def summed(policy, base, end) -> dict:
        return {f"cumulative_{k}_gdp_bn": round(sum(
            policy[t][v] - base[t][v] for t in range(WINDOW_START, end)), 1)
            for k, v in (("nominal", "GDP"), ("real", "GDP_R"))}
    other_alpha = {"alpha_PP": PARAMETERS["alpha_PPLR"]}
    differences = {"alpha_PP": solve(**other_alpha),
                   "alpha_PP+starting_markup": solve(other_start, **other_alpha)}
    seen = {}
    for name, f in WITNESSES.items():
        rows = load_reference(root / f)
        own = load_reference((root / f).with_name("Variables_Baseline.csv"))
        seen[name] = summed(rows, own, SEEN_UNTIL)
    no_policy = {
        "what": "The two file differences with no policy at all. Ours are "
                "solved; the run's are read from two policy files, which "
                "show them through 2031 only.",
        "ours_2027_2031": {k: summed(p, bases[False], SEEN_UNTIL)
                           for k, p in differences.items()},
        "ours_2027_2040": {k: summed(p, bases[False], len(ref))
                           for k, p in differences.items()},
        "run_2027_2031": seen}

    no_split = ("alpha_PP", "starting_markup", "subsidy")
    return {
        "generator": "scripts/multiplier_breakdown.py",
        "what": "Our clean-room model's estimate of what separates its green "
                "public investment response from the cached run's. Not "
                "validated. The published multiplier stays 2.25; no figure "
                "here replaces it.",
        "upstream_commit": UPSTREAM_COMMIT,
        "files": FILES,
        "window": f"{quarter_label(WINDOW_START)}-{quarter_label(len(ref) - 1)}",
        "spending_bn": round(spending, 3),
        "units": "GBP bn summed over the window, policy minus baseline; real "
                 "GDP in the run's 2022 prices",
        "run": _effect(gpi, ref, spending),
        "steps": STEPS,
        "orders": orders,
        "what_each_step_adds_over_all_orders": adds,
        "every_combination": combos,
        "without_the_policy": no_policy,
        "electricity_price_instead_of_the_split": {
            "what": "The first three steps, with both solves reading the "
                    "run's electricity price P_ELEC, each from its own file, "
                    "in place of the investment split. Diagnosis only: an "
                    "outcome of the run.",
            **_effect(shocked(no_split, P_ELEC=_column(gpi, "P_ELEC")),
                      solve(P_ELEC=_column(ref, "P_ELEC")), spending)},
    }


def is_current() -> bool:
    return _close(measure(), json.loads(OUT.read_text()))


def _close(a, b) -> bool:
    """One unit of the last printed digit: summation differs across Pythons."""
    if isinstance(a, dict):
        return (isinstance(b, dict) and a.keys() == b.keys()
                and all(_close(a[k], b[k]) if not k.endswith("_bn")
                        else _bn(a[k], b[k]) for k in a))
    if isinstance(a, list):
        return len(a) == len(b) and all(map(_close, a, b))
    return _same(a, b, tol=0.011 if isinstance(a, float) else 0)


def _bn(a, b) -> bool:
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_bn(a[k], b[k]) for k in a)
    return abs(a - b) <= 0.11


if __name__ == "__main__":
    if "--check" in sys.argv:
        if not is_current():
            sys.exit(f"{OUT} is stale: run python scripts/multiplier_breakdown.py")
        print("current")
    else:
        OUT.write_text(json.dumps(measure(), indent=2) + "\n")
        print(OUT.read_text())
