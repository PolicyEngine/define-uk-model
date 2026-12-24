"""What carries the clean-room model's remaining misses (24 December 2026).

Diagnosis only, from the cached CSVs and the manual. Nothing here changes an
equation or feeds the default solve. The GDP gap of these counterfactuals is
not measured here. The variant with two depreciation rates was measured once
on draft PR #41 (8694c8e), and the decision not to adopt it was made after
seeing that result (VALIDATION.md, 2026-12-24).
"""

import pytest

from define_uk.model.registry import Equation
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
    The run's form is not known; none was searched for. Both are in
    test_oracle.DIVERGENT."""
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
def test_fossil_cost_carries_the_emissions_gap(base):
    """Fossil cost sets the fossil profit rate, which steers new investment
    to non-fossil plant (Eq. (99)). Ours stays near -0.04 where the run's
    falls to -0.83, so our split ends at 0.80 against 1.00. With fossil cost
    alone read from the run, 2040Q4 emissions go from 8.9% high to 0.3%
    (9.2% to 0.7% before the lagged mark-up of 2026-12-24).
    The depreciation split alone only takes them to 7.6%; it corrects the
    fossil capital stock (166% too high to 57%)."""
    def emissions(path):
        return path[-1]["EMIS"] / base[-1]["EMIS"] - 1

    cost = _solve(base, COST_PSFF=_col(base, "COST_PSFF"))
    assert cost[-1]["prop_NFF"] == pytest.approx(0.995, abs=0.003)
    assert emissions(cost) == pytest.approx(0.0029, abs=0.002)
    assert _cum_emissions_gap(cost, base) == pytest.approx(0.0066, abs=0.002)

    reg = build_registry("empirical")
    old = next(e for e in reg if e.name == "K_PSFFR")
    reg.replace(Equation("K_PSFFR", old.manual_ref, old.kind, lambda s, l: (
        1 - s["delta_KPSFF"]) * l["K_PSFFR"] + s["GCF_PSFFR"]))
    split = _solve(base, reg)
    assert emissions(split) == pytest.approx(0.076, abs=0.002)
    excess = [p[-1]["K_PSFFR"] / base[-1]["K_PSFFR"] - 1
              for p in (_solve(base), split)]
    assert excess == pytest.approx([1.66, 0.57], abs=0.02)


@requires_cached_run
def test_what_carries_the_price_level_gap_under_gpi(base, gpi):
    """The price level in 2040Q4 under green public investment: -1.42% here
    against -0.33% in the cached run. Added in this order (the parts depend
    on the order):

    -1.42  as solved
    -0.84  the cached GPI file's alpha_PP = 0.2762 (issue #20): the cached
           delta contains a parameter change that raises prices by 0.6%
    -0.76  the subsidy removed, as in the cached GPI file
    -0.19  each solve on its own cached investment split prop_NFF

    So, by our own model's estimate of that effect, just over half is not
    a model error but the cached delta's own confound. Most of the rest is the investment split, that is, fossil
    cost (above): our Baseline keeps fossil plant to displace in 2040, so
    our electricity price is still 23% lower under GPI where the run's is
    back at its Baseline. The last step overshoots by 0.14 points."""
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
    assert steps == pytest.approx([-1.42, -0.84, -0.76, -0.19], abs=0.02)
