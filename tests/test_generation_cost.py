"""The two power generation costs, as the run computes them (24 December 2026).

Eqs. (78)-(79) as printed miss the run's own cost columns by up to 36% and
94%. The forms here were found from the printed columns alone, one quarter at
a time, and committed before any whole-model solve used them. They hold no
fitted number. Internal check against the cached run, never a held-out pass.

Two things a reader should know. The forms were found on four files, with three
more looked at, and then tested on all 30 (17 distinct paths, 10 unseen); that first test led to one amendment (public capital, below)
and to three quarters being set aside. And the run's fossil cost uses
the non-fossil share and non-fossil capital. The form reproduces that; the two
costs then stop adding up, which looks like an error in the run but has not
been confirmed with the authors.
"""

import pytest

from define_uk.model.empirical import EMPIRICAL_FORMS
from define_uk.model.sectors import build_registry
from test_oracle import (
    ALPHA_PP_BASELINE_RUN, SIM_START, _GPI_FILE, _Recorder, _load, _ratio, _run_root, _TABLES,
    requires_cached_run)

FORMS = ("COST_PSNFF", "COST_PSFF")
_BAN = "power_sector_regulation/{}/Variables_Fossil Fuel Ban.csv"
# 2035Q3, 2036Q1 and 2033Q1: the run breaks its own identities here.
BROKEN = {(_BAN.format("no_forward_guidance"), 194),
          (_BAN.format("no_forward_guidance"), 196),
          (_BAN.format("unexpected_enforcement"), 184)}


@pytest.fixture(scope="module")
def files():
    root = _run_root() / _TABLES
    out = {str(p.relative_to(root)): _load(str(p.relative_to(root)))
           for p in sorted(root.rglob("Variables_*.csv"))}
    assert len(out) == 30
    return out


def _misses(func, name, files):
    """Every (file, quarter) outside the printing bound."""
    return {(f, t) for f, data in files.items()
            for t in range(SIM_START, len(data))
            if _ratio(func, name, data, t, f) > 1}


def _registered(name):
    return lambda s, l, t, f: EMPIRICAL_FORMS[name][1](s, l)


@requires_cached_run
def test_the_run_breaks_its_own_identities_in_three_quarters(files):
    """The screen does not look at the cost equations: GDP, Eq. (21), and
    power output, Eq. (74), fail in the same three quarters of all 30 files
    and in no other."""
    manual = {e.name: e.func for e in build_registry()}
    for name in ("GDP", "GO_PS", "COST_PS"):
        assert _misses(lambda s, l, t, f: manual[name](s, l), name, files) == BROKEN


@requires_cached_run
@pytest.mark.parametrize("name", FORMS)
def test_the_form_reproduces_every_other_quarter_of_all_files(files, name):
    """2,157 of 2,160 quarters; 17 distinct paths. It does fail in the three broken ones."""
    assert _misses(_registered(name), name, files) == BROKEN


@requires_cached_run
@pytest.mark.parametrize("name", FORMS)
def test_only_one_file_shows_that_public_capital_counts(files, name):
    """Without the government's non-fossil capital the form fails in GPI +
    Green Bonds alone. The other files have none, so this part of the form
    rests on one file."""
    private = lambda s, l, t, f: EMPIRICAL_FORMS[name][1](s, {**l, "K_GVTNFFR": 0.0})
    assert {f for f, _ in _misses(private, name, files) - BROKEN} == {_GPI_FILE}
    assert {f for f, d in files.items()
            if any(r["K_GVTNFFR"] for r in d[SIM_START:])} == {_GPI_FILE}


@requires_cached_run
@pytest.mark.parametrize("name", FORMS)
def test_everything_the_form_reads_is_solved(files, name):
    """The first version read K_GVTNFF, which the run prints and no equation
    here solves. It stayed at the Baseline's zero under green public
    investment, so the public capital did nothing there."""
    data = files["gvt_investment/Variables_Baseline.csv"]
    seen: set = set()
    EMPIRICAL_FORMS[name][1](_Recorder(data[160], seen, "s"),
                             _Recorder(data[159], seen, "l"))
    read = {k for _, k in seen}
    assert read <= set(build_registry("empirical").names())
    assert "K_GVTNFFR" in read


@requires_cached_run
def test_no_rival_reproduces_a_single_file(files):
    """The manual's own shares and capital, and the other timing."""
    def pool(s):
        return s["IC_PSPS"] + s["IC_OPPS"]

    def nff(r):
        return r["K_PSNFF"] + r["P_P"] * r["K_GVTNFFR"]

    def share(r):
        return nff(r) / (r["K_PS"] + r["P_P"] * r["K_GVTNFFR"])

    def fossil(weight, wear):
        return "COST_PSFF", lambda s, l, t, f: (
            s["ITAX_PSFF"] + s["IC_FUELPS"] + pool(s) * weight(s, l) + wear(s, l))

    def clean(weight, wear):
        return "COST_PSNFF", lambda s, l, t, f: (
            s["ITAX_PSNFF"] + pool(s) * weight(s, l) + wear(s, l))

    rivals = {
        "fossil, as printed": fossil(
            lambda s, l: 1 - l["beta_NFF"], lambda s, l: s["delta_KPS"] * l["K_PSFF"]),
        "fossil, manual share": fossil(
            lambda s, l: 1 - l["beta_NFF"], lambda s, l: s["delta_KPSFF"] * nff(l)),
        "fossil, fossil capital share": fossil(
            lambda s, l: 1 - share(l), lambda s, l: s["delta_KPSFF"] * l["K_PSFF"]),
        "fossil, fossil capital wears": fossil(
            lambda s, l: share(l), lambda s, l: s["delta_KPSFF"] * l["K_PSFF"]),
        "fossil, one constant rate": fossil(
            lambda s, l: share(l), lambda s, l: s["delta_KPS"] * nff(l)),
        "fossil, last quarter's rate": fossil(
            lambda s, l: share(l), lambda s, l: l["delta_KPSFF"] * nff(l)),
        "fossil, this quarter's capital": fossil(
            lambda s, l: share(s), lambda s, l: s["delta_KPSFF"] * nff(s)),
        "non-fossil, as printed": clean(
            lambda s, l: l["beta_NFF"], lambda s, l: s["delta_KPS"] * l["K_PSNFF"]),
        "non-fossil, fossil rate": clean(
            lambda s, l: share(l), lambda s, l: s["delta_KPSFF"] * nff(l)),
        "non-fossil, this quarter's capital": clean(
            lambda s, l: share(s), lambda s, l: s["delta_KPS"] * nff(s)),
    }
    for label, (name, func) in rivals.items():
        failed = {f for f, _ in _misses(func, name, files) - BROKEN}
        assert len(failed) == 30, label


@requires_cached_run
def test_the_run_changes_rule_in_its_first_solved_quarter(files):
    """2022Q4 is data, not a solved quarter. There Eqs. (78)-(79) as printed
    hold within printing and the forms here do not; from 2023Q1 it is the
    other way round."""
    data = files["gvt_investment/Variables_Baseline.csv"]
    manual = {e.name: e.func for e in build_registry()}
    for name in FORMS:
        printed = lambda s, l, t, f: manual[name](s, l)
        assert _ratio(printed, name, data, SIM_START - 1, "") < 1
        assert _ratio(_registered(name), name, data, SIM_START - 1, "") > 1
        assert _ratio(printed, name, data, SIM_START, "") > 1
        assert _ratio(_registered(name), name, data, SIM_START, "") < 1


@requires_cached_run
def test_an_illiquidity_form_fits_but_is_not_adopted(files):
    """Eq. (136) with each technology at its own rate on last quarter's
    capital, and the subsidy added to inflows and also taken from outflows.
    It fits the same quarters. Recorded only: it was found while looking at
    the costs, no rivals were set out for it, and the model does not use it."""
    form = lambda s, l, t, f: (
        s["INTP_PS"] + s["ITAX_PS"] + s["DIVP_PS"] + s["GCF_PS"] - s["SUBS_PS"]
        + s["delta_KPSNFF"] * l["K_PSNFF"] + s["delta_KPSFF"] * l["K_PSFF"]
        + s["IBATR_PS"] + s["EQATR_PS"] + s["IC_PPS"] + s["IC_PSPS"]
    ) / (s["GO_PS"] + s["INTR_PS"] + s["DIVR_PS"] + s["EQLTR_PS"]
         + s["IBLTR_PS"] + s["SUBS_PS"])
    assert _misses(form, "ILLIQ_PS", files) == BROKEN
    assert "ILLIQ_PS" not in EMPIRICAL_FORMS


@requires_cached_run
def test_the_runs_two_costs_stop_adding_up(files):
    """Eqs. (78) + (79) are Eq. (75) plus depreciation by construction. The
    data follow that; the simulation does not."""
    assert len({tuple((r["COST_PSFF"], r["COST_PSNFF"]) for r in d[SIM_START:])
                for d in files.values()}) == 17
    data = files["gvt_investment/Variables_Baseline.csv"]

    def ratio(t, net=False):
        s, l = data[t], data[t - 1]
        wear = (s["delta_KPSNFF"] * l["K_PSNFF"] + s["delta_KPSFF"] * l["K_PSFF"])
        return (s["COST_PSNFF"] + s["COST_PSFF"] - net * wear) / s["COST_PS"]

    # 1987Q1 is row 0. The columns start in 1998.
    for t in range(45, SIM_START):
        assert ratio(t, net=True) == pytest.approx(1, abs=6e-4), t
    assert all(1.03 < ratio(t) < 1.085 for t in range(132, SIM_START))  # 2020-22
    want = {133: 1.08, 143: 1.04, 144: 0.97, 160: 1.12, 180: 1.41, 200: 1.91,
            208: 2.47, 215: 2.37}
    assert {t: round(ratio(t), 2) for t in want} == want
    assert max(range(SIM_START, 216), key=ratio) == 208


@requires_cached_run
def test_how_far_the_solved_fossil_rate_is_from_the_runs():
    from define_uk.model.scenario import load_reference, scenario_inputs, solve_path
    ref = scenario_inputs(load_reference(
        _run_root() / _TABLES / "gvt_investment" / "Variables_Baseline.csv"))
    path = solve_path(build_registry("empirical"), ref, max_iter=5000,
                      overrides={"alpha_PP": ALPHA_PP_BASELINE_RUN})
    for name, worst, quarter in (("delta_KPSFF", 0.0505, 202), ("u_FF", -0.0481, 201)):
        gap = {t: path[t][name] / ref[t][name] - 1 for t in range(SIM_START, 216)}
        t = max(gap, key=lambda t: abs(gap[t]))
        assert (t, gap[t]) == (quarter, pytest.approx(worst, abs=2e-4))
