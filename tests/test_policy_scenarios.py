"""Policy levers of the cached scenarios in the clean-room model (policy.py).

Internal checks against the cached run the forms were found from: never a
held-out pass, and nothing here is served.
"""

from __future__ import annotations

import pytest

from define_uk.model import policy
from define_uk.model.sectors import build_registry
from test_oracle import SIM_START, _ratio, requires_cached_run

N = 216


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
