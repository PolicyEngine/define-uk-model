"""Policy levers of the cached scenarios in the clean-room model (policy.py).

Internal checks against the cached run the forms were found from: never a
held-out pass, and nothing here is served.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from define_uk.model import policy
from define_uk.model.sectors import build_registry
from test_oracle import SIM_START, _ratio, requires_cached_run

N = 216
ROOT = Path(__file__).resolve().parents[1]
RESULTS = json.loads((ROOT / "validation" / "cleanroom_scenarios.json").read_text())
FITTED = RESULTS["solves"]["fitted_world_demand"]
PRINTED = RESULTS["solves"]["printed_world_demand"]
# The run hits its generating capacity in these five; no form for it.
SHORTAGE = set(RESULTS["diagnosis"]["shortage"])
FOLLOWED = set(FITTED) - SHORTAGE


# --- hermetic -------------------------------------------------------------

def test_every_lever_off_leaves_the_switches_at_zero():
    inputs = policy.policy_inputs({}, N)
    assert set(inputs.pop("BAN_ROW")) == {float("inf")}
    assert all(set(v) == {0.0} for v in inputs.values())


def test_a_ban_date_without_the_ban_does_nothing():
    """The Baseline prints CRED 0.9 and a ban date with FF_BAN off."""
    inputs = policy.policy_inputs({"FF_BAN": 0, "FF_CAP_BAN": 226, "CRED": 0.9}, N)
    assert not any(inputs["FF_BAN"]) and not any(inputs["BAN_CRED"])


def test_switches_start_in_the_printed_quarters():
    inputs = policy.policy_inputs(
        {"FF_BAN": 1, "FF_CAP_BAN": 181, "CRED": 0.9, "GVT_CRED": 1,
         "HSELL": 0.012, "THIBAN": 165, "THENBAN": 181,
         "HOUSING_SUB_RATE": 0.4}, N)
    first = {k: next(t for t, x in enumerate(v) if x)
             for k, v in inputs.items() if k not in ("BAN_ROW", "SPARE")}
    assert first == {"BAN_CRED": 160, "RETROFIT_SUB": 160,  # 2027Q1
                     "SOLD_I": 165,  # 2028Q2
                     "FF_BAN": 180,  # 2032Q1
                     "SOLD_EN": 181}  # 2032Q2


def test_an_unenforced_ban_scraps_nothing():
    inputs = policy.policy_inputs(
        {"FF_BAN": 1, "FF_CAP_BAN": 181, "CRED": 0.9, "GVT_CRED": 0}, N)
    assert not any(inputs["FF_BAN"]) and any(inputs["BAN_CRED"])


def test_policy_levers_are_not_in_the_adopted_registries():
    for forms in ("manual", "empirical"):
        assert not set(policy.ADDED) & set(build_registry(forms).names())


def test_the_forms_keep_the_manual_references():
    adopted = {e.name: e for e in build_registry("empirical")}
    levered = {e.name: e for e in policy.apply(build_registry("empirical"))}
    assert set(levered) - set(adopted) == {"SUBS_HH"}
    changed = {n for n in adopted if levered[n].func is not adopted[n].func
               and levered[n].func.__code__ is not adopted[n].func.__code__}
    assert changed == set(policy.POLICY_FORMS)
    assert all(levered[n].manual_ref == adopted[n].manual_ref for n in adopted)


# The accuracy reached, from the committed measurement. Limits sit just above
# the worst scenario; they describe the fit, they were not set in advance.

def _worst(table, names, variable, key="level_gap"):
    return max(table[n][variable][key] for n in names)


def test_every_scenario_solves_and_is_stock_flow_consistent():
    for table in RESULTS["solves"].values():
        assert len(table) == 17
        assert all("failed" not in r and r["sum_of_net_lending"]
                   for r in table.values())
    assert len(SHORTAGE) == 5


@pytest.mark.parametrize("table, limits", [
    (FITTED, {"GDP": 0.0034, "GDP_R": 0.0027, "EMIS": 0.0065}),
    (PRINTED, {"GDP": 0.0346, "GDP_R": 0.0136, "EMIS": 0.0174})],
    ids=["fitted", "printed"])
def test_level_gaps_outside_a_capacity_shortage(table, limits):
    for v, limit in limits.items():
        assert limit - 1e-3 < _worst(table, FOLLOWED, v) < limit, v


@pytest.mark.parametrize("table, limits", [
    (FITTED, {"GDP": 0.0027, "GDP_R": 0.0030, "EMIS": 0.0051}),
    (PRINTED, {"GDP": 0.0029, "GDP_R": 0.0032, "EMIS": 0.0073})],
    ids=["fitted", "printed"])
def test_effect_gaps_outside_a_capacity_shortage(table, limits):
    """Largest quarterly miss in the effect, over the run's Baseline level."""
    for v, limit in limits.items():
        assert limit - 1e-3 < _worst(table, FOLLOWED, v, "effect_worst") < limit, v


def test_few_scenarios_are_inside_the_milestone_2_limit():
    """0.2% on both nominal and real GDP. The world-demand factor here is
    fitted to the run; with the manual's 1.007 no path is inside. Milestone 2
    is about the Baseline and stays open."""
    inside = {n.split("/", 1)[1] for n, r in FITTED.items()
              if r["GDP"]["level_gap"] < 2e-3 and r["GDP_R"]["level_gap"] < 2e-3}
    assert inside == {"Baseline", "Housing Regulation + Subsidy",
                      "false_confidence/Power Sector Subsidy",
                      "poor_credibility/Fossil Fuel Ban + Subsidy"}
    assert not [n for n, r in PRINTED.items() if r["GDP"]["level_gap"] < 2e-3]


def test_the_capacity_shortage_is_missed():
    """Pinned misses. The run's nominal GDP rises by thousands of billions in
    the worst one, on an electricity price the model does not produce."""
    def cell(name, v):
        return FITTED[f"power_sector_regulation/{name}"][v]["level_gap"]
    for name, nominal, real in (
            ("unexpected_enforcement/Fossil Fuel Ban + Subsidy", 0.0019, 0.0023),
            ("mutual_trust/Fossil Fuel Ban", 0.0048, 0.0110),
            ("no_forward_guidance/Fossil Fuel Ban + Subsidy", 0.0333, 0.0655),
            ("unexpected_enforcement/Fossil Fuel Ban", 0.0322, 0.0733),
            ("no_forward_guidance/Fossil Fuel Ban", 0.2608, 0.2655)):
        assert cell(name, "GDP") == pytest.approx(nominal, abs=1e-3), name
        assert cell(name, "GDP_R") == pytest.approx(real, abs=1e-3), name


def test_the_five_shortage_equations_carry_the_misses():
    """Read from the run, they bring four of the five within 0.3% on nominal
    and real GDP. The fifth, at 1.2%, is the ban without forward guidance,
    where the run breaks its own accounting in 2035Q3 and 2036Q1."""
    for name, r in RESULTS["diagnosis"]["shortage"].items():
        limit = 0.013 if name.endswith("no_forward_guidance/Fossil Fuel Ban") else 0.003
        assert r["GDP"]["level_gap"] < limit and r["GDP_R"]["level_gap"] < limit, name


def test_illiquidity_carries_most_of_what_is_left():
    """Eq. (136) read from the run: real GDP within 0.08% and emissions
    within 0.14% in every scenario without a shortage."""
    held = RESULTS["diagnosis"]["illiquidity"]
    assert _worst(held, FOLLOWED, "GDP_R") < 0.0008
    assert _worst(held, FOLLOWED, "EMIS") < 0.0014


# --- cached run -----------------------------------------------------------

def _distinct_files():
    import hashlib
    from define_uk.scenarios import _TABLES, _run_root
    try:
        root = _run_root() / _TABLES
    except FileNotFoundError:
        return []
    seen = {}
    for f in sorted(root.rglob("Variables_*.csv")):
        seen.setdefault(hashlib.md5(f.read_bytes()).hexdigest(), f)
    return list(seen.values())


def _levers(path):
    from define_uk.scenarios import _parameter_row
    row = _parameter_row(path.with_name(
        path.name.replace("Variables_", "Parameters-sorted_")))
    assert float(row["H_PS"]) == policy.HORIZON
    assert float(row["delta_PS"]) == policy.DISCOUNT
    return {k: float(row[k]) for k in policy.LEVERS_OFF}


@requires_cached_run
def test_there_are_seventeen_distinct_paths():
    assert len(_distinct_files()) == 17


@requires_cached_run
@pytest.mark.parametrize(
    "path", _distinct_files(), ids=lambda p: f"{p.parent.name}/{p.stem[10:]}")
def test_policy_forms_reproduce_every_quarter_of_every_path(path):
    from define_uk.model.scenario import load_reference, scenario_inputs
    data = scenario_inputs(load_reference(path))
    inputs = policy.policy_inputs(_levers(path), len(data))
    for t, r in enumerate(data):
        r.update({k: v[t] for k, v in inputs.items()})
    forms = {**{n: f for n, (_, f) in policy.POLICY_FORMS.items()},
             **{n: f for n, (*_, f) in policy.ADDED.items()}}
    for name, form in forms.items():
        for t in range(SIM_START, len(data)):
            assert _ratio(lambda s, l, *_: form(s, l), name, data, t, "") <= 1.0, (name, t)


def _measure():
    sys.path.insert(0, str(ROOT / "scripts"))
    import measure_policy_scenarios
    return measure_policy_scenarios


@requires_cached_run
def test_the_shortage_list_is_where_the_run_leaves_eq_8():
    """Production's electricity use falls short of theta_P E_P only where the
    run is at its generating capacity."""
    from define_uk.model.scenario import load_reference, scenario_inputs
    eq = next(e for e in build_registry("empirical") if e.name == "E_ELECP")
    short = set()
    for path in _distinct_files():
        data = scenario_inputs(load_reference(path))
        if any(_ratio(lambda s, l, *_: eq.func(s, l), "E_ELECP", data, t, "") > 1.0
               for t in range(SIM_START, N)):
            short.add(f"power_sector_regulation/{path.parent.name}/{path.stem[10:]}")
    assert short == SHORTAGE


@requires_cached_run
def test_levers_off_is_the_adopted_model():
    m = _measure()
    (a, _), (b, _) = m.solve(m.BASELINE), m.solve(m.BASELINE, levers=False)
    for t in range(SIM_START, N):
        for v in ("GDP", "GDP_R", "EMIS", "K_PS", "H_I", "LENDM_HH"):
            assert a[t][v] == pytest.approx(b[t][v], rel=1e-9), (v, t)


@requires_cached_run
def test_a_scenario_solve_reads_only_two_columns_that_differ_from_the_baseline():
    """Combined policy. Every column the levered registry determines,
    SUBS_HH included, can be scrambled without moving the solve. Of the rest
    it reads, only the power subsidy and the public power spending differ from
    the Baseline file. In files with a power policy those two are partly an
    outcome of the run."""
    import random

    from define_uk.model.scenario import (
        SECOND_LAGS, load_reference, scenario_inputs, solve_path)
    from define_uk.scenarios import _parameter_row
    from test_oracle import _Recorder

    m = _measure()
    variables, parameters = m.files("mixed/mutual_trust/Both Regulations + Subsidies")
    row = _parameter_row(parameters)
    ref = scenario_inputs(load_reference(variables))
    base = scenario_inputs(load_reference(m.files(m.BASELINE)[0]))
    registry = policy.apply(build_registry("empirical"))
    outcomes = set(registry.names()) | set(SECOND_LAGS.values())
    draw = random.Random(1)
    scrambled = [
        r if t < SIM_START else
        {k: v * draw.uniform(0.5, 2.0) if k in outcomes else v for k, v in r.items()}
        for t, r in enumerate(ref)]
    over = {"alpha_PP": float(row["alpha_PPLR"]),
            **policy.policy_inputs(_levers(variables), N)}
    a, b = (solve_path(registry, r, overrides=over, max_iter=5000)
            for r in (ref, scrambled))
    names, read = set(registry.names()), set()
    for t in range(SIM_START, N):
        assert all(a[t][v] == b[t][v] for v in names), t
        for eq in registry:
            seen: set = set()
            eq.func(_Recorder(a[t], seen, "s"), _Recorder(a[t - 1], seen, "l"))
            read |= {k for tag, k in seen if tag == "s"}
    read -= names | set(over)
    # The real paths are the same up to printing (test_own_price_level.py).
    differ = {k for k in read if not k.endswith("_REAL")
              and any(ref[t].get(k) != base[t].get(k) for t in range(SIM_START, N))}
    assert differ == {"SUBS_PS", "SPEND_GVTPS"}


@requires_cached_run
def test_the_committed_measurement_is_current():
    assert _measure().is_current()
