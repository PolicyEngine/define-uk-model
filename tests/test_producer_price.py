"""Why Eq. (49), the producer price, missed the cached run (24 Dec 2026).

The manual prints P_P = (1 + mu) UC(-1). The run lags the mark-up too. This
was settled on the run's printed P_P, mu and UC alone, before the form was
used in any solve. Each candidate below changes one thing.
"""

import math

import pytest

from define_uk.model.empirical import EMPIRICAL_FORMS
from define_uk.scenarios import _TABLES, _run_root
from test_oracle import SIM_START, _load, _max_ratio, _ratio, requires_cached_run

BAN_FILES = {
    "power_sector_regulation/mutual_trust/Variables_Fossil Fuel Ban.csv",
    "power_sector_regulation/no_forward_guidance/Variables_Fossil Fuel Ban + Subsidy.csv",
    "power_sector_regulation/no_forward_guidance/Variables_Fossil Fuel Ban.csv",
    "power_sector_regulation/unexpected_enforcement/Variables_Fossil Fuel Ban.csv",
}
FIRST = SIM_START


def _tax(r):
    return r["ITAX_P"] / r["GO_PR"]


# name -> P_P given this quarter, the last one and its index. UC2 and mu2 are
# two quarters back.
REJECTED = {
    "as printed": lambda s, l, t: (1 + s["mu"]) * l["UC"],
    "cost not lagged": lambda s, l, t: (1 + s["mu"]) * s["UC"],
    "cost lagged twice": lambda s, l, t: (1 + s["mu"]) * s["UC2"],
    "cost averaged over t and t-1":
        lambda s, l, t: (1 + s["mu"]) * (s["UC"] + l["UC"]) / 2,
    "cost averaged over t-1 and t-2":
        lambda s, l, t: (1 + s["mu"]) * (l["UC"] + s["UC2"]) / 2,
    "cost expected by extrapolation":
        lambda s, l, t: (1 + s["mu"]) * (2 * l["UC"] - s["UC2"]),
    "mark-up averaged over t and t-1":
        lambda s, l, t: (1 + (s["mu"] + l["mu"]) / 2) * l["UC"],
    "mark-up lagged twice": lambda s, l, t: (1 + s["mu2"]) * l["UC"],
    "mark-up lagged, cost not": lambda s, l, t: (1 + l["mu"]) * s["UC"],
    "initial condition: lagged mark-up in 2023Q1 only":
        lambda s, l, t: (1 + (l if t == FIRST else s)["mu"]) * l["UC"],
    "calibration: Table 6 mark-up in 2023Q1":
        lambda s, l, t: (1 + (0.1704 if t == FIRST else s["mu"])) * l["UC"],
    "tax added after the mark-up":
        lambda s, l, t: (1 + s["mu"]) * l["UC"] + _tax(s),
    "tax not lagged":
        lambda s, l, t: (1 + s["mu"]) * (l["UC"] - _tax(l) + _tax(s)),
    "index rebased so that 2023Q1 is exact":
        lambda s, l, t: s["rebase"] * (1 + s["mu"]) * l["UC"],
}


@pytest.fixture(scope="module")
def files():
    root = _run_root() / _TABLES
    out = {}
    for path in sorted(root.rglob("Variables_*.csv")):
        data = _load(str(path.relative_to(root)))
        a, b = data[FIRST - 1], data[FIRST]
        rebase = b["P_P"] / ((1 + b["mu"]) * a["UC"])
        for t in range(2, len(data)):
            data[t].update(UC2=data[t - 2]["UC"], mu2=data[t - 2]["mu"],
                           rebase=rebase)
        out[str(path.relative_to(root))] = data
    assert len(out) == 30
    return out


def _form(s, l, t, rel):
    return EMPIRICAL_FORMS["P_P"][1](s, l)


@requires_cached_run
def test_the_lagged_mark_up_reproduces_the_producer_price(files):
    """Every simulated quarter of 26 files, within printing. The other four
    leave it in 2032Q1, the first quarter in which generation is at
    capacity; what the run does there is not known."""
    fails = {rel for rel, d in files.items() if _max_ratio(_form, "P_P", d) > 1}
    assert fails == BAN_FILES
    for rel in fails:
        d = files[rel]
        first = next(t for t in range(SIM_START, len(d))
                     if _ratio(_form, "P_P", d, t, rel) > 1)
        assert first == 180 == next(
            t for t in range(SIM_START, len(d))
            if d[t]["E_ELEC"] >= d[t]["E_ELECMAX"] * (1 - 1e-3))


@requires_cached_run
def test_it_holds_in_the_data_quarters_too(files):
    """2002Q1-2022Q4: within 0.03%. The manual's form misses by up to 3.8%.
    So this is a timing rule of the run, not a first-quarter effect."""
    d = files["gvt_investment/Variables_Baseline.csv"]
    def worst(form):
        return max(abs(form(d[t], d[t - 1], t) / d[t]["P_P"] - 1)
                   for t in range(60, FIRST))
    assert worst(lambda s, l, t: _form(s, l, t, "")) < 5e-4
    assert worst(REJECTED["as printed"]) == pytest.approx(0.038, abs=0.001)
    assert not math.isnan(d[60]["UC2"])


@requires_cached_run
@pytest.mark.parametrize("name", REJECTED)
def test_no_other_candidate_reproduces_a_single_file(files, name):
    func = REJECTED[name]
    assert all(_max_ratio(lambda s, l, t, f: func(s, l, t), "P_P", d) > 1
               for d in files.values())


@requires_cached_run
def test_the_starting_mark_up_explains_the_runs_first_quarters():
    """Evidence the form was not chosen on. The policy files differ from the
    Baseline in alpha_PP (issue #20) and in one starting value, the 2022Q4
    mark-up (0.1704 against 0.176). As the manual prints Eq. (49), that value
    is never read. Lagged, it is, and our model then has the run's policy-
    minus-Baseline differences in real GDP and prices before any policy
    starts (not in nominal GDP, +7.4 summed over 2023-26 against +4.8): real GDP +3.2 in
    2023Q1 against +3.1, the price level -0.66% against -0.67%, and real GDP
    within 0.15 a quarter through 2026. With alpha_PP alone it has zero in
    2023Q1."""
    from define_uk.model.scenario import load_reference, scenario_inputs, solve_path
    from define_uk.model.sectors import build_registry
    tables = _run_root() / _TABLES / "gvt_investment"
    base, gpi = (scenario_inputs(load_reference(tables / f"Variables_{n}.csv"))
                 for n in ("Baseline", "GPI + Green Bonds"))
    start = SIM_START - 1
    assert (base[start]["mu"], gpi[start]["mu"]) == (0.176, 0.1704)

    def solve(alpha, mu):
        ref = [dict(r) for r in base]
        ref[start]["mu"] = mu
        return solve_path(build_registry("empirical"), ref, max_iter=5000,
                          overrides={"alpha_PP": alpha})
    b, one, both = solve(0.2748, 0.176), solve(0.2762, 0.176), solve(0.2762, 0.1704)
    t = SIM_START
    assert abs(one[t]["GDP_R"] - b[t]["GDP_R"]) < 0.01
    assert both[t]["GDP_R"] - b[t]["GDP_R"] == pytest.approx(3.21, abs=0.02)
    assert gpi[t]["GDP_R"] - base[t]["GDP_R"] == pytest.approx(3.1)
    assert both[t]["P"] / b[t]["P"] - 1 == pytest.approx(-0.0066, abs=1e-4)
    assert gpi[t]["P"] / base[t]["P"] - 1 == pytest.approx(-0.0067, abs=1e-4)
    for t in range(SIM_START, 160):  # to 2026Q4, before any policy
        ours = both[t]["GDP_R"] - b[t]["GDP_R"]
        assert abs(ours - (gpi[t]["GDP_R"] - base[t]["GDP_R"])) < 0.15, t
    before = range(SIM_START, 160)
    assert sum(both[t]["GDP"] - b[t]["GDP"] for t in before) == pytest.approx(7.4, abs=0.1)
    assert sum(gpi[t]["GDP"] - base[t]["GDP"] for t in before) == pytest.approx(4.8)
