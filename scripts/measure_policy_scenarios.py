"""Solve the clean-room model for every distinct cached policy scenario.

Writes validation/cleanroom_scenarios.json. It needs the local cached run
(output CSVs only), so CI never runs it.

    python scripts/measure_policy_scenarios.py           # rewrite the file
    python scripts/measure_policy_scenarios.py --check   # fail if it is stale

An internal check: our model against the run its forms were found from.
Nothing here is served, and nothing here is an estimate of a policy effect.

Each scenario starts from its own file's 2022Q4 row and uses the alpha_PP its
own file prints, as the run does (issue #20), so both sides of every effect
carry the same mismatch.

- level gap: largest |solved / run - 1| over 2023Q1-2040Q4.
- effect: scenario minus Baseline. ``ours`` and ``run`` are sums over
  2027Q1-2040Q4 (GBP bn, or MtCO2e). ``worst`` is the largest quarterly
  difference between the two effects, over the run's Baseline level.
- before_policy: the level gap over 2023Q1-2026Q4, when no policy acts.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from define_uk.model import illiquidity, policy  # noqa: E402
from define_uk.model.scenario import (  # noqa: E402
    ConvergenceError, SIM_START, load_reference, quarter_label,
    scenario_inputs, solve_path)
from define_uk.scenarios import _TABLES, _parameter_row, _run_root  # noqa: E402
from define_uk.upstream import UPSTREAM_COMMIT  # noqa: E402
from measure_cleanroom import registry  # noqa: E402

OUT = ROOT / "validation" / "cleanroom_scenarios.json"
BASELINE = "gvt_investment/Baseline"
VARIABLES = {"GDP": "nominal GDP", "GDP_R": "real GDP", "EMIS": "total emissions"}
SECTORS = ("LEND_NFC", "LEND_PS", "LEND_MFI", "LEND_NMFI", "LEND_GVT",
           "LEND_HH", "LEND_ROW")
START = policy.POLICY_START
# Scenarios in which the run hits its generating capacity when the ban scraps
# fossil plant: the files where Eq. (8) misses (tests/test_policy_scenarios.py).
# The manual gives no equations for that (footnote 22 only).
SHORTAGE = ("power_sector_regulation/mutual_trust/Fossil Fuel Ban",
            "power_sector_regulation/no_forward_guidance/Fossil Fuel Ban",
            "power_sector_regulation/no_forward_guidance/Fossil Fuel Ban + Subsidy",
            "power_sector_regulation/unexpected_enforcement/Fossil Fuel Ban",
            "power_sector_regulation/unexpected_enforcement/Fossil Fuel Ban + Subsidy")
SHORTAGE_EQUATIONS = ("P_ELEC", "GDP_RMAX", "E_ELECP", "E_NELEC", "P_P")
DIGITS = 5


def distinct_paths() -> dict[str, list[str]]:
    """Scenario -> the other cached files that are the same solve."""
    root, first, out = _run_root() / _TABLES, {}, {}
    for f in sorted(root.rglob("Variables_*.csv")):
        name = f"{f.parent.relative_to(root)}/{f.stem[len('Variables_'):]}"
        key = hashlib.md5(f.read_bytes()).hexdigest()
        if key in first:
            out[first[key]].append(name)
        else:
            first[key] = name
            out[name] = []
    return out


def files(name: str) -> tuple[Path, Path]:
    folder, label = name.rsplit("/", 1)
    root = _run_root() / _TABLES / folder
    return root / f"Variables_{label}.csv", root / f"Parameters-sorted_{label}.csv"


def solve(name: str, fitted: bool = True, levers: bool = True,
          illiquidity_form: bool = False, hold=()):
    """(solved path, run) for one scenario. ``levers=False`` gives the model
    only the public power spending and the subsidy. ``illiquidity_form``
    replaces the printed Eq. (136) (model/illiquidity.py). ``hold`` reads the named
    variables from the run: a diagnosis, never a result."""
    variables, parameters = files(name)
    row = _parameter_row(parameters)
    ref = scenario_inputs(load_reference(variables))
    over = {"alpha_PP": float(row["alpha_PPLR"])}
    reg = registry(fitted)
    if illiquidity_form:
        illiquidity.apply(reg)
    if levers:
        policy.apply(reg)
        over.update(policy.policy_inputs(
            {k: float(row[k]) for k in policy.LEVERS_OFF}, len(ref)))
    else:
        over["SUBS_HH"] = 0.0
    over.update({v: [r[v] for r in ref] for v in hold})
    return solve_path(reg, ref, max_iter=5000, overrides=over), ref


def compare(path, run, base_path, base_run) -> dict:
    out = {}
    end = len(run)
    for v in VARIABLES:
        gap = {t: path[t][v] / run[t][v] - 1 for t in range(SIM_START, end)}
        worst = max(gap, key=lambda t: abs(gap[t]))
        ours = {t: path[t][v] - base_path[t][v] for t in range(START, end)}
        theirs = {t: run[t][v] - base_run[t][v] for t in range(START, end)}
        miss = {t: (ours[t] - theirs[t]) / base_run[t][v] for t in ours}
        far = max(miss, key=lambda t: abs(miss[t]))
        out[v] = {
            "level_gap": round(abs(gap[worst]), DIGITS),
            "level_gap_quarter": quarter_label(worst),
            "before_policy": round(max(abs(gap[t]) for t in range(SIM_START, START)), DIGITS),
            "effect_ours": round(sum(ours.values()), 2),
            "effect_run": round(sum(theirs.values()), 2),
            "effect_worst": round(abs(miss[far]), DIGITS),
            "effect_worst_quarter": quarter_label(far)}
    out["sum_of_net_lending"] = max(
        abs(sum(path[t][s] for s in SECTORS)) for t in range(SIM_START, end)) < 1e-6
    return out


def attempt(name, base, **kw) -> dict:
    try:
        path, run = solve(name, **kw)
    except ConvergenceError as e:
        return {"failed": e.quarter, "why": str(e.__cause__ or e)[:160]}
    return compare(path, run, *base)


def measure() -> dict:
    paths = distinct_paths()
    out: dict = {
        "generator": "scripts/measure_policy_scenarios.py",
        "what": "Clean-room whole-model solves of the cached policy "
                "scenarios (empirical forms plus model/policy.py) against the "
                "cached run. Internal check only: not validation, not served.",
        "upstream_commit": UPSTREAM_COMMIT,
        "variables": VARIABLES,
        "units": "gaps are shares; effects are sums over 2027Q1-2040Q4 in "
                 "GBP bn (real: 2022 prices) and MtCO2e",
        "same_solve_as": {k: v for k, v in paths.items() if v},
        "solves": {}}
    for setting, kw in (("fitted_world_demand", {}),
                        ("printed_world_demand", {"fitted": False}),
                        ("fitted_without_policy_levers", {"levers": False}),
                        ("illiquidity_form", {"illiquidity_form": True}),
                        ("illiquidity_form_printed_world_demand",
                         {"illiquidity_form": True, "fitted": False})):
        base = solve(BASELINE, **kw)
        table = out["solves"][setting] = {}
        for name in paths:
            table[name] = attempt(name, base, **kw)
            print(setting, name, json.dumps(table[name]), flush=True)
    base = solve(BASELINE)
    ours = solve(BASELINE, hold=("ILLIQ_PS",))
    out["diagnosis"] = {
        "what": "The same solves (fitted world demand) with the named "
                "equations read from the run. They show which equation a gap "
                "comes from. They are not results of the model.",
        "illiquidity": {n: attempt(n, ours, hold=("ILLIQ_PS",)) for n in paths},
        "shortage": {n: attempt(n, base, hold=SHORTAGE_EQUATIONS)
                     for n in SHORTAGE}}
    return out


def is_current() -> bool:
    from measure_cleanroom import _same

    def close(a, b):
        if isinstance(a, dict):
            return isinstance(b, dict) and a.keys() == b.keys() and all(
                close(a[k], b[k]) for k in a)
        if isinstance(a, float) and isinstance(b, (int, float)) and abs(b) > 1:
            return abs(a - b) <= 0.05
        return _same(a, b)
    return close(json.loads(json.dumps(measure())), json.loads(OUT.read_text()))


if __name__ == "__main__":
    if "--check" in sys.argv:
        if not is_current():
            sys.exit(f"{OUT} is stale: run python scripts/measure_policy_scenarios.py")
        print("current")
    else:
        OUT.write_text(json.dumps(measure(), indent=1) + "\n")
