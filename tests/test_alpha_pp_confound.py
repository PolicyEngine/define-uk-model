"""The Baseline/policy alpha_PP mismatch: what the cached run itself shows.

Every Baseline file of the pinned run uses alpha_PPLR = 0.2748; every policy
file uses Table 5's 0.2762. It is the only parameter outside the published
policy switches that differs (``Parameters-sorted_*.csv``), and the printed
gap (0.0014) is 28 times the CSV's half-unit of rounding (0.00005), so it is
not a print artefact. No policy switch acts before 2027Q1: all 16 distinct
policy files are identical through 2026Q4. The 2023Q1-2026Q4 policy-minus-
baseline deltas are therefore the alpha_PP effect alone, and the same
effect sits unobserved inside every later delta. Evidence and the size of
the bias per published number: issue "Published deltas carry an alpha_PP
change" and VALIDATION.md (2026-11-06, round 5).

Reads cached CSVs only; skips in CI like test_oracle.py.
"""
from __future__ import annotations

import csv
import itertools

import pytest
from test_oracle import requires_cached_run

POLICY_START = 160  # 2027Q1 (row 0 = 1987Q1)
SIM_START = 144     # 2023Q1


def _tables():
    from define_uk.scenarios import _TABLES, _run_root
    return _run_root() / _TABLES


def _params(path):
    with open(path, newline="") as fh:
        rows = list(csv.reader(fh))
    return dict(zip((h.strip() for h in rows[0][1:]), rows[1][1:]))


def _rows(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def _policy_files():
    return sorted(p for p in _tables().rglob("Variables_*.csv")
                  if p.name != "Variables_Baseline.csv")


@requires_cached_run
def test_alpha_pplr_is_the_only_non_switch_parameter_that_differs():
    files = sorted(_tables().rglob("Parameters-sorted_*.csv"))
    assert len(files) == 30
    params = {f: _params(f) for f in files}
    base = {f: p for f, p in params.items() if f.name.endswith("_Baseline.csv")}
    pol = {f: p for f, p in params.items() if f not in base}
    assert {p["alpha_PPLR"] for p in base.values()} == {"0.2748"}
    assert {p["alpha_PPLR"] for p in pol.values()} == {"0.2762"}
    # Every other parameter that varies is a policy switch, never set away
    # from the Baseline value in a Baseline file.
    varying = {k for k in next(iter(params.values()))
               if len({p[k] for p in params.values()}) > 1}
    switches = varying - {"alpha_PPLR"}
    assert all(len({p[k] for p in base.values()}) == 1 for k in switches)
    assert abs(0.2762 - 0.2748) / 0.00005 > 20  # far beyond print rounding


@requires_cached_run
def test_no_policy_acts_before_2027q1():
    """All policy files are identical, every column, through 2026Q4."""
    files = _policy_files()
    data = {f: _rows(f) for f in files}
    first = {}
    for a, b in itertools.combinations(files, 2):
        for t in range(len(data[a])):
            if data[a][t] != data[b][t]:
                first[(a, b)] = t
                break
    assert min(first.values()) == POLICY_START


@requires_cached_run
def test_2023_26_deltas_are_the_alpha_pp_effect_alone():
    """So the pinned GPI 2026 real-GDP delta (-1.125, test_scenarios.py) is
    no policy effect: every scenario carries the same number."""
    base = _rows(_tables() / "gvt_investment" / "Variables_Baseline.csv")
    for f in _policy_files():
        s = _rows(f)
        d = [float(s[t]["GDP_R"]) - float(base[t]["GDP_R"])
             for t in range(POLICY_START - 4, POLICY_START)]
        assert sum(d) / 4 == pytest.approx(-1.125, abs=1e-9), f.name
    # Nonzero from the first simulated quarter, before any switch acts.
    s = _rows(_tables() / "gvt_investment" / "Variables_GPI + Green Bonds.csv")
    assert float(s[SIM_START]["GDP_R"]) - float(base[SIM_START]["GDP_R"]) == pytest.approx(3.1)
    # Mark-up calibrated on the last data row already differs (0.176 vs 0.1704).
    assert float(s[SIM_START - 1]["MU"]) - float(base[SIM_START - 1]["MU"]) == pytest.approx(-0.0056)


@requires_cached_run
def test_the_withdrawn_alpha_pp_ranges_are_what_was_published():
    """The range each GPI multiplier carried in its caveat until 2026-12-24.
    Kept to show where 2.08 and 1.73 came from. They are not lower limits:
    see the tests on the no-forward-guidance ban file below.
    After 2026 the alpha_PP effect is unobserved; extrapolate it as zero,
    as its 2026Q4 level, or as its 2026Q4 share of baseline, in numerator
    and denominator alike. Headline (SPEND_GVTPS, issue #16): 2.08-2.25,
    where 2.25, the "zero" case, is the headline itself since 2026-11-18
    (measured from the policy start; 2.30 over the full simulation).
    Secondary (SPEND_GVT): 1.73-1.75, top = the secondary 1.75 (1.78 over
    the full simulation) (round 5)."""
    gv = _tables() / "gvt_investment"
    b = _rows(gv / "Variables_Baseline.csv")
    s = _rows(gv / "Variables_GPI + Green Bonds.csv")
    n = len(b)

    def d(v, t):
        return float(s[t][v]) - float(b[t][v])

    def adjusted(den):
        g = sum(d("GDP", t) for t in range(SIM_START, n))
        x = sum(d(den, t) for t in range(SIM_START, n))
        pg = sum(d("GDP", t) for t in range(SIM_START, POLICY_START))
        px = sum(d(den, t) for t in range(SIM_START, POLICY_START))
        q = POLICY_START - 1
        sg = d("GDP", q) / float(b[q]["GDP"])
        # SPEND_GVTPS is zero in the 2026Q4 Baseline (its delta is zero too).
        sx = d(den, q) / float(b[q][den]) if float(b[q][den]) else 0.0
        return [
            (g - pg) / (x - px),
            (g - pg - d("GDP", q) * (n - POLICY_START))
            / (x - px - d(den, q) * (n - POLICY_START)),
            (g - pg - sum(sg * float(b[t]["GDP"]) for t in range(POLICY_START, n)))
            / (x - px - sum(sx * float(b[t][den]) for t in range(POLICY_START, n))),
        ]

    head, sec = adjusted("SPEND_GVTPS"), adjusted("SPEND_GVT")
    assert (round(min(head), 2), round(max(head), 2)) == (2.08, 2.25)
    assert (round(min(sec), 2), round(max(sec), 2)) == (1.73, 1.75)
    # The top of each range is the "zero after 2026" case, which is what
    # measuring from the policy start computes: the published headline and
    # secondary.
    from define_uk import validation

    m = validation.gpi_multiplier()
    assert round(head[0], 2) == m["multiplier"] == 2.25
    assert round(sec[0], 2) == m["secondary"]["multiplier"] == 1.75


# --- 2.08 is not a lower limit (24 December 2026) ----------------------------

_NO_GUIDANCE = "power_sector_regulation/no_forward_guidance/Variables_"
_BAN_ACTS = 180  # 2032Q1


@requires_cached_run
def test_the_ban_does_nothing_before_2032_without_forward_guidance():
    """Two policy files of one folder, the same alpha_PP, one with the ban.
    Through 2031Q4 they differ only in what is expected of fossil capital and
    utilisation, which credibility zero keeps out of behaviour, and in the
    economy-wide sums that are zero up to rounding. In 2032Q1 they part."""
    ban = _rows(_tables() / f"{_NO_GUIDANCE}Fossil Fuel Ban + Subsidy.csv")
    without = _rows(_tables() / f"{_NO_GUIDANCE}Power Sector Subsidy.csv")
    differ = {c for c in ban[0] if any(ban[t][c] != without[t][c]
                                       for t in range(SIM_START, _BAN_ACTS))}
    expected = {f"{v}.{i}" for v in ("K_PSFF_E", "u_PS_E") for i in range(1, 81)}
    sums = {"LEND", "LEND_M", "FNW", "FNW_M"}
    assert differ == expected | sums and len([c for c in ban[0] if c]) == 817
    for t in range(SIM_START, _BAN_ACTS):
        assert abs(float(ban[t]["LEND"])) < 1e-6 and abs(float(without[t]["LEND"])) < 1e-6
    assert ban[_BAN_ACTS]["GDP"] != without[_BAN_ACTS]["GDP"]
    # The ban file itself: its subsidy and spending are the Baseline's (the
    # small difference follows the price level), so no other lever is on.
    base = _rows(_tables() / f"{_NO_GUIDANCE}Baseline.csv")
    alone = _rows(_tables() / f"{_NO_GUIDANCE}Fossil Fuel Ban.csv")
    for t in range(POLICY_START, _BAN_ACTS):
        for v in ("SPEND_GVTPS", "SUBS_PS", "GCF_PSFFD", "K_PSFFR"):
            assert float(alone[t][v]) == pytest.approx(float(base[t][v]), rel=5e-3), (v, t)


@requires_cached_run
@pytest.mark.parametrize("file,nominal,real,total,total_real", [
    (f"{_NO_GUIDANCE}Fossil Fuel Ban.csv",
     (1.0, 1.3, 2.6, 3.2, 3.9, 4.7), (-4.5, -4.3, -4.3, -5.0, -5.3, -5.2), 15.7, -24.1),
    ("housing_regulation/Variables_Housing Regulation.csv",
     (1.0, 1.3, 3.3, 4.3, 3.9, 4.3), (-4.5, -4.3, -4.2, -5.8, -6.5, -5.9), 17.1, -26.7),
])
def test_the_mismatch_effect_grows_after_2026(file, nominal, real, total, total_real):
    base = _rows(_tables() / file.replace(file.split("Variables_")[1], "Baseline.csv"))
    policy = _rows(_tables() / file)

    def change(v, start, end):
        return sum(float(policy[t][v]) - float(base[t][v]) for t in range(start, end))
    for v, years, whole in (("GDP", nominal, total), ("GDP_R", real, total_real)):
        assert [change(v, t, t + 4) for t in range(POLICY_START - 4, _BAN_ACTS, 4)
                ] == pytest.approx(years, abs=0.05)
        assert change(v, POLICY_START, _BAN_ACTS) == pytest.approx(whole, abs=0.05)


@requires_cached_run
def test_five_years_of_the_mismatch_already_reach_the_old_low_ends():
    """Arithmetic, not a policy-only multiplier: that would also need the
    effect after 2031 and that the two effects add."""
    gv = _tables() / "gvt_investment"
    base, gpi = (_rows(gv / f"Variables_{n}.csv") for n in ("Baseline", "GPI + Green Bonds"))
    ban = _rows(_tables() / f"{_NO_GUIDANCE}Fossil Fuel Ban.csv")

    def change(rows, v, end):
        return sum(float(rows[t][v]) - float(base[t][v]) for t in range(POLICY_START, end))
    n = len(base)
    gdp, five = change(gpi, "GDP", n), change(ban, "GDP", _BAN_ACTS)
    assert five / change(gpi, "SPEND_GVTPS", n) == pytest.approx(0.17, abs=0.005)
    ratios = [(gdp - five) / (change(gpi, v, n) - change(ban, v, _BAN_ACTS))
              for v in ("SPEND_GVTPS", "SPEND_GVT")]
    assert [round(r, 2) for r in ratios] == [2.08, 1.72]
    # What the old low end allowed for all fourteen years.
    q = POLICY_START - 1
    share = (float(gpi[q]["GDP"]) - float(base[q]["GDP"])) / float(base[q]["GDP"])
    old = share * sum(float(base[t]["GDP"]) for t in range(POLICY_START, n))
    assert old == pytest.approx(15.7, abs=0.05)


# --- The gate run_scenario applies (issue #20) -------------------------------
# The mismatch is in the upstream run's own parameter files, so nothing here
# can remove it; these tests pin what the package does about it.

@requires_cached_run
def test_policy_levers_are_exactly_the_other_parameters_that_vary():
    """POLICY_LEVERS is not a permissive list: it is every parameter that
    varies across the 30 cached parameter files, less alpha_PPLR."""
    from define_uk.scenarios import KNOWN_PARAMETER_MISMATCHES, POLICY_LEVERS

    params = [_params(f) for f in sorted(_tables().rglob("Parameters-sorted_*.csv"))]
    varying = {k for k in params[0] if len({p[k] for p in params}) > 1}
    assert varying - set(KNOWN_PARAMETER_MISMATCHES) == POLICY_LEVERS
    assert all(set(p) == set(params[0]) for p in params)


@requires_cached_run
def test_every_registered_scenario_differs_from_its_baseline_only_in_levers_and_alpha_pplr():
    from define_uk import scenarios as sc

    for name, _, folder, label, _ in sc._REGISTRY:
        d = _tables() / folder
        c = sc.parameter_check(d / f"Parameters-sorted_{label}.csv",
                               d / "Parameters-sorted_Baseline.csv")
        assert c["checked"] and c["passed"] and c["undocumented"] == [], name
        assert c["non_lever"] == {
            "alpha_PPLR": {"baseline": "0.2748", "scenario": "0.2762"}}, name
        assert set(c["levers"]) <= sc.POLICY_LEVERS, name


@requires_cached_run
def test_served_results_carry_the_computed_check():
    from define_uk import scenarios as sc

    r = sc.run_scenario("green_public_investment")
    assert r["parameter_check"]["shared_except_levers"] is False
    assert set(r["parameter_check"]["levers"]) == {
        "CO_NFF", "CRED", "GREEN_BONDS", "GREEN_POWER", "GVT_CRED",
        "GVT_INVEST", "sh_rGVTNMFIG"}
    m = r["baseline_parameter_mismatch"]
    assert (m["baseline_files"], m["policy_files"]) == (0.2748, 0.2762)


@requires_cached_run
@pytest.mark.xfail(strict=True, reason="issue #20: the pinned upstream run's "
                   "Baseline files use alpha_PPLR = 0.2748, its policy files "
                   "0.2762. Passes only against a matched Baseline, which "
                   "needs an upstream re-run")
def test_baseline_and_policy_share_every_parameter_except_the_levers():
    """The property a scenario-minus-baseline delta needs to be a policy
    effect. Strict xfail: when a cache with a matched Baseline is pinned this
    passes, the xfail turns red, and the issue #20 caveats and ranges must
    be withdrawn in the same change."""
    from define_uk import scenarios as sc

    for name, _, folder, label, _ in sc._REGISTRY:
        d = _tables() / folder
        c = sc.parameter_check(d / f"Parameters-sorted_{label}.csv",
                               d / "Parameters-sorted_Baseline.csv")
        assert c["shared_except_levers"], (name, c["non_lever"])


# --- What happens to the alpha_PP effect after 2026? -------------------------

@requires_cached_run
def test_clean_room_alpha_pp_counterfactual_persists_after_2026():
    """The cached run cannot show the alpha_PP effect after 2026Q4 (it is
    mixed with the policies). The clean-room model can be solved twice on
    the Baseline's inputs, with alpha_PP = 0.2748 and 0.2762 and nothing
    else changed. Diagnostic only: its baseline was within 1.23% of the
    oracle on nominal GDP and 1.40% on real GDP (issue #17), so two closures are run: every
    equation solved, and the nine that were undiagnosed until 2026-11-27
    held at the oracle.

    Real GDP: in 2026 the clean-room effect is -1.10 / -0.91 a quarter
    against the cached run's -1.125, and it does not fade: -1.08 / -1.36 in
    2040Q4. Summed over 2027-2040 it is -69 / -66 (-77 / -58 before the
    forms of 2026-11-27), the size of the
    "constant share of baseline" extrapolation (-74). So "the effect stops
    in 2027", the assumption behind the top of every published range (2.25
    for the multiplier, +252 for cumulative real GDP), is the case this
    evidence does not support; the policy-only cumulative real GDP effect
    of green public investment is nearer +317 to +318 than +252 (the
    two closures).

    What it does not reproduce is the transition. The cached run opens
    with real GDP +3.1 and the price level -0.7% in 2023Q1 (its mark-up on
    the last data quarter differs too, 0.176 against 0.1704) and reaches
    the negative level only in 2024Q4; the clean-room starts at zero and
    builds. By 2025-26 the two agree on real GDP, the price level (+0.2%)
    and the unemployment rate (+0.04pp). The support is for the level the
    effect settles at, not for its path.

    Nominal GDP: the clean-room effect in 2026 is 2 to 4 times the cached
    run's (+0.60 / +1.03 against +0.25) and rises where the cached run's
    falls (+0.8 to +0.2 over 2025-26), and the two closures disagree by
    36% on its 2027-2040 sum (185 against 252). It is not validated, so it does not size the
    multiplier, a ratio of nominal sums. The run's own files show that
    2.08 is not a lower limit (the tests above). Measured
    2026-11-27.

    Since the lagged mark-up (2026-12-24) the values are those in ``want``:
    real GDP -1.02 / -0.90 in 2026, -65 / -66 over 2027-2040, nominal 196 /
    254. The transition is explained: it is the policy files' own 2022Q4
    mark-up (test_producer_price.py), which this test leaves out.
    """
    from define_uk.model.scenario import load_reference, scenario_inputs, solve_path
    from define_uk.model.sectors import build_registry
    from test_full_model import FORMERLY_UNDIAGNOSED as UNDIAGNOSED

    gv = _tables() / "gvt_investment"
    base = scenario_inputs(load_reference(gv / "Variables_Baseline.csv"))
    gpi = scenario_inputs(load_reference(gv / "Variables_GPI + Green Bonds.csv"))
    y2026 = range(POLICY_START - 4, POLICY_START)
    policy = range(POLICY_START, len(base))
    d_gdp = sum(gpi[t]["GDP"] - base[t]["GDP"] for t in policy)
    d_spend = sum(gpi[t]["SPEND_GVTPS"] - base[t]["SPEND_GVTPS"] for t in policy)
    assert d_gdp / d_spend == pytest.approx(2.248, abs=1e-3)
    assert sum(gpi[t]["GDP_R"] - base[t]["GDP_R"] for t in policy) == pytest.approx(252.2)

    def oracle(v):
        return sum(gpi[t][v] - base[t][v] for t in y2026) / 4

    assert oracle("GDP_R") == pytest.approx(-1.125) and oracle("GDP") == pytest.approx(0.25)

    # Pins of the current solve, at the tolerances the test had before
    # 2026-11-27 (2e-3; 0.01 on the two ratios). raw and scaled are the
    # policy-only ratio of nominal sums with the clean-room nominal effect
    # at face value and scaled to the observed 2026 effect. The two disagree
    # by more than one, which is the finding: neither is a multiplier.
    want = {  # hold: (real 2026, real 2040Q4, real 2027-40 sum, nominal 2026,
        #          band of real 2026 / observed, nominal 2026 / observed,
        #          raw, scaled)
        (): (-1.0185, -1.0115, -64.68, 0.8245, (0.95, 1.0), 3.298, 0.11, 1.60),
        UNDIAGNOSED: (-0.9046, -1.3630, -65.89, 1.0497, (0.7, 0.95), 4.199,
                      -0.53, 1.59),
    }
    nominal_sums = []
    for hold, (r26, r40, rsum, n26, band, nratio, raw, scaled) in want.items():
        def solve(alpha):
            over = {"alpha_PP": alpha, **{n: [r[n] for r in base] for n in hold}}
            return solve_path(build_registry("empirical"), base, overrides=over,
                              max_iter=5000)

        lo, hi = solve(0.2748), solve(0.2762)

        def effect(v, t):
            return hi[t][v] - lo[t][v]

        real26 = sum(effect("GDP_R", t) for t in y2026) / 4
        nom26 = sum(effect("GDP", t) for t in y2026) / 4
        assert real26 == pytest.approx(r26, abs=2e-3)
        if hold:  # every equation solved: the next test
            assert band[0] < real26 / oracle("GDP_R") < band[1]  # the observed effect
        assert all(effect("GDP_R", t) < -0.85 for t in policy)  # no fading
        assert effect("GDP_R", len(base) - 1) == pytest.approx(r40, abs=2e-3)
        assert sum(effect("GDP_R", t) for t in policy) == pytest.approx(rsum, abs=0.5)
        # The transition is not reproduced: +3.1 in the cached run's first
        # quarter, about zero here.
        assert gpi[SIM_START]["GDP_R"] - base[SIM_START]["GDP_R"] == pytest.approx(3.1)
        assert abs(effect("GDP_R", SIM_START)) < 0.01
        # ... but the settled unemployment-rate effect is (+0.0004).
        assert effect("ru", POLICY_START - 1) == pytest.approx(
            gpi[POLICY_START - 1]["ru"] - base[POLICY_START - 1]["ru"], abs=1.5e-4)
        assert nom26 == pytest.approx(n26, abs=2e-3)
        # Not the observed one: the floor was 3.3 until 2026-11-27.
        assert nom26 / oracle("GDP") == pytest.approx(nratio, abs=0.01)
        cum = sum(effect("GDP", t) for t in policy)
        nominal_sums.append(cum)
        assert (d_gdp - cum) / d_spend == pytest.approx(raw, abs=0.01)
        assert (d_gdp - cum * oracle("GDP") / nom26) / d_spend == pytest.approx(
            scaled, abs=0.01)
        # A building price effect: far more than the 20.5 the published
        # range allows for in the multiplier's numerator.
        assert nominal_sums[-1] > 100
    assert nominal_sums == pytest.approx([195.5, 253.7], abs=0.5)


@requires_cached_run
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="with the lagged "
                   "mark-up (2026-12-24) the clean-room real GDP effect in 2026 "
                   "is 0.905 of the cached run's, below the 0.95 it had to reach")
def test_clean_room_alpha_pp_real_effect_in_2026_is_within_5_percent():
    effect, _ = _alpha_effect(())
    observed = -1.125  # asserted from the files in the test above
    assert 0.95 < sum(effect("GDP_R", t) for t in range(156, 160)) / 4 / observed < 1.0


@requires_cached_run
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="with the lagged "
                   "mark-up (2026-12-24) the two closures' nominal sums differ "
                   "by a factor of 1.298, just under the 1.3 asserted before")
def test_clean_room_alpha_pp_closures_disagree_on_nominal_gdp():
    from test_full_model import FORMERLY_UNDIAGNOSED
    sums = []
    for hold in ((), FORMERLY_UNDIAGNOSED):
        effect, n = _alpha_effect(hold)
        sums.append(sum(effect("GDP", t) for t in range(POLICY_START, n)))
    assert max(sums) / min(sums) > 1.3


def _alpha_effect(hold):
    """Clean-room solve at alpha_PP = 0.2762 less the one at 0.2748, on the
    Baseline's inputs, with ``hold`` kept at the cached Baseline."""
    from define_uk.model.scenario import load_reference, scenario_inputs, solve_path
    from define_uk.model.sectors import build_registry
    base = scenario_inputs(load_reference(
        _tables() / "gvt_investment" / "Variables_Baseline.csv"))
    held = {n: [r[n] for r in base] for n in hold}
    lo, hi = (solve_path(build_registry("empirical"), base, max_iter=5000,
                         overrides={"alpha_PP": a, **held}) for a in (0.2748, 0.2762))
    return (lambda v, t: hi[t][v] - lo[t][v]), len(base)
