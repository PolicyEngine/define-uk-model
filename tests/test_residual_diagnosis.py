"""What carries the clean-room model's remaining misses (24 December 2026).

Diagnosis only, from the cached CSVs and the manual. Nothing here changes an
equation or feeds the default solve. The variant with two depreciation rates was measured once
on draft PR #41 (8694c8e), and the decision not to adopt it was made after
seeing that result (VALIDATION.md, 2026-12-24).
"""

import pytest

from define_uk.model.sectors import build_registry
from test_full_model import _SIM, _cum_emissions_gap, _overrides, _ref
from test_oracle import _BASELINE_FILE, _load, requires_cached_run

COSTS = ("COST_PSFF", "COST_PSNFF")


@pytest.fixture(scope="module")
def base():
    return _ref("gvt_investment/Variables_Baseline.csv")


@pytest.fixture(scope="module")
def gpi():
    return _ref("gvt_investment/Variables_GPI + Green Bonds.csv")


def _col(ref, name):
    return [r[name] for r in ref]


def _solve(base, registry=None, **over):
    from define_uk.model.scenario import solve_path
    return solve_path(registry or build_registry("empirical"), base,
                      overrides={**_overrides(base), **over}, max_iter=5000)


def _one_step(func, name, data):
    return max(abs(func(data[t], data[t - 1]) / data[t][name] - 1) for t in _SIM)


@requires_cached_run
def test_the_run_splits_the_power_sector_depreciation_rate(base, gpi):
    """Accounting gap in our capital stocks. Eq. (130) prints one constant
    rate and we apply 0.01227 to both technologies. The run prints two: the
    non-fossil one is that constant, the fossil one moves (up to 0.055 a
    quarter in the Baseline, 0.101 under GPI). Each stock accumulates with
    its own rate and misses with the other. Table 5 lists a curvature
    exponent for fossil decommissioning (exp_KPSFF = 3) that no printed
    equation uses."""
    for data in (base, gpi):
        assert {r["delta_KPSNFF"] for r in data[144:]} == {0.01227}
        assert max(_col(data, "delta_KPSFF")[144:]) > 0.05
        for stock, flow, own, other in (
                ("K_PSFFR", "GCF_PSFFR", "delta_KPSFF", "delta_KPSNFF"),
                ("K_PSNFFR", "GCF_PSNFFR", "delta_KPSNFF", "delta_KPSFF")):
            def step(rate):
                return _one_step(lambda s, l: (1 - s[rate]) * l[stock] + s[flow],
                                 stock, data)
            assert step(own) < 1e-3 and step(other) > 0.04, stock


@requires_cached_run
def test_the_technology_cost_equations_do_not_reproduce():
    """Eqs. (78) and (79) as printed, at the one depreciation rate the manual
    gives, miss the run's own cost columns by up to 36% (non-fossil) and 94%
    (fossil) in the Baseline. At the run's own fossil rate the fossil miss is
    91%, so depreciation is not the cause. By the manual the two add up to
    COST_PS plus depreciation; in the run they exceed that by 22.2 in 2040Q4.
    The forms the run does follow were found later the same day
    (tests/test_generation_cost.py)."""
    data = _load(_BASELINE_FILE)
    eqs = {e.name: e.func for e in build_registry()}
    assert _one_step(eqs["COST_PSNFF"], "COST_PSNFF", data) == pytest.approx(0.36, abs=0.01)
    assert _one_step(eqs["COST_PSFF"], "COST_PSFF", data) == pytest.approx(0.94, abs=0.01)
    own_rate = [{**r, "delta_KPS": r["delta_KPSFF"]} for r in data]
    assert _one_step(eqs["COST_PSFF"], "COST_PSFF", own_rate) == pytest.approx(0.91, abs=0.01)
    s, l = data[-1], data[-2]
    depreciation = sum(s[f"delta_KPS{k}"] * l[f"K_PS{k}"] for k in ("FF", "NFF"))
    excess = sum(s[c] for c in COSTS) - s["COST_PS"] - depreciation
    assert excess == pytest.approx(22.2, abs=0.1)


@requires_cached_run
def test_generation_costs_carried_the_emissions_gap(base):
    """What each part of the change of 2026-12-24 does, by putting the
    manual's equations back. Fossil cost sets the fossil profit rate, which
    steers new investment to non-fossil plant (Eq. (99)). With Eqs. (78)-(79)
    as printed our split ends at 0.81 against 1.00 and emissions are 9.1%
    high. The depreciation rate alone is worth little, and made emissions
    slightly worse (8.75% with neither)."""
    manual = {e.name: e for e in build_registry()}
    want = {  # put back: largest gap in GDP, GDP_R, EMIS (%), final split
        (): (0.195, 0.068, 0.480, 1.000),
        ("COST_PSNFF", "COST_PSFF"): (0.304, 0.569, 9.105, 0.812),
        ("K_PSFFR", "DSR_PS"): (0.187, 0.118, 1.180, 0.999),
        ("COST_PSNFF", "COST_PSFF", "K_PSFFR", "DSR_PS"):
            (0.297, 0.562, 8.750, 0.798)}
    for names, (gdp, real, emis, split) in want.items():
        reg = build_registry("empirical")
        for name in names:
            reg.replace(manual[name])
        path = _solve(base, reg)
        for v, gap in (("GDP", gdp), ("GDP_R", real), ("EMIS", emis)):
            worst = max(abs(path[t][v] / base[t][v] - 1) for t in _SIM)
            assert 100 * worst == pytest.approx(gap, abs=0.005), (names, v)
        assert path[-1]["prop_NFF"] == pytest.approx(split, abs=0.001), names


@requires_cached_run
def test_reading_the_runs_fossil_cost_no_longer_adds_anything(base):
    """The block is closed: the run's own column in place of our solved one
    moves 2040Q4 emissions by less than 0.01 points."""
    ours, theirs = _solve(base), _solve(base, COST_PSFF=_col(base, "COST_PSFF"))
    assert theirs[-1]["EMIS"] / ours[-1]["EMIS"] - 1 == pytest.approx(0, abs=1e-4)


@requires_cached_run
def test_what_carries_the_price_level_gap_under_gpi(base, gpi):
    """The price level in 2040Q4 under green public investment: -0.81% here
    against -0.33% in the cached run. Added in this order (the parts depend
    on the order):

    -0.81  as solved
    -0.24  the cached GPI file's alpha_PP = 0.2762 (issue #20): the cached
           delta contains a parameter change that raises prices by 0.6%
    -0.20  the subsidy removed, as in the cached GPI file
    -0.20  each solve on its own cached investment split prop_NFF

    So, by our own model's estimate of that effect, all of the difference
    is the cached delta's own confound, and it overshoots by 0.13 points.
    Until the run's generation costs (2026-12-24) the steps were -1.42,
    -0.84, -0.76 and -0.19: the investment split carried 0.57 points and
    now carries none."""
    spend = {"SPEND_GVTPS": _col(gpi, "SPEND_GVTPS")}
    alpha = {**spend, "alpha_PP": 0.2762}
    both = {**alpha, "SUBS_PS": _col(gpi, "SUBS_PS")}

    def effect(shock, own_split=False):
        b = _solve(base, **({"prop_NFF": _col(base, "prop_NFF")} if own_split else {}))
        p = _solve(base, **shock, **(
            {"prop_NFF": _col(gpi, "prop_NFF")} if own_split else {}))
        return 100 * (p[-1]["P"] / b[-1]["P"] - 1)

    assert 100 * (gpi[-1]["P"] / base[-1]["P"] - 1) == pytest.approx(-0.33, abs=0.01)
    steps = [effect(spend), effect(alpha), effect(both), effect(both, True)]
    assert steps == pytest.approx([-0.81, -0.24, -0.20, -0.20], abs=0.02)
