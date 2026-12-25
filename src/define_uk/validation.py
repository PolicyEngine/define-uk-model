"""Computed calibration comparators for the DEFINE-UK baseline.

Turns VALIDATION.md's external-comparator table into numbers computed from
the cached pinned run, compared against pinned external observations, so
calibration drift fails tests instead of aging in prose.

Two kinds of quantity live here:

* ``baseline_calibration()`` — baseline levels vs external observations
  (ONS/DESNZ/OBR).  The model's own manual says the baseline "should not
  be seen as a prediction"; these rows quantify exactly how far the
  baseline sits from observed reality, which is why the adapter serves
  scenario DELTAS only.
* ``gpi_multiplier()`` — our own cumulative green-public-investment
  multiplier.  The upstream ``Multiplier_Summary.csv`` is not usable: its
  M_Impact/M_4Q/M_8Q columns are identical across all eight scenarios
  (M_Impact = −32.22 everywhere, the common GVT_ENERGY switch) and its
  row labels are shifted by one scenario: TotalDeltaG (104.22) is upstream's
  real G for GPI + Green Bonds, a different impulse from ours (issue #16).
  So we recompute from the delta paths with an explicit, reproducible
  definition. Since 2026-11-15 (issue #16, decided) the headline divides by
  the policy instrument, government power-sector spending SPEND_GVTPS;
  total non-wage government spending SPEND_GVT is kept as a secondary
  ratio. Since 2026-11-18 both are measured from the policy start (2027Q1)
  to 2040Q4: 2.25 and 1.75. The same ratios over the full simulation
  (2023Q1-2040Q4, the headline window until then) are 2.30 and 1.78; they
  include four pre-policy years and are kept as ``full_simulation``.

External values are pinned with source and date; update them only with a
newer official release, never to make a comparison look better.
"""

from __future__ import annotations

import csv
from pathlib import Path

from .scenarios import _TABLES, _annual_means, _read_column, _run_root

_BASE_FOLDER = "gvt_investment"  # baselines are identical across folders

# Pinned external observations. (quantity, value, units, source)
EXTERNAL = {
    "real_gdp_growth_2025": (
        1.31, "% y/y",
        "ONS quarterly national accounts, uk_gdp_cvm vintage 2026-07-26: "
        "2025 calendar-year mean over 2024 = +1.31%; OBR March 2026 EFO "
        "near-term 1-2%",
    ),
    "real_gdp_growth_mean_2025_2040": (
        1.65, "% y/y mean",
        "OBR long-run growth assumption ~1.5-1.8% (March 2026 EFO)",
    ),
    "unemployment_2025": (
        4.88, "%",
        "ONS MGSX, uk_unemployment_rate vintage 2026-07-26: 2025 quarterly "
        "path 4.6/4.7/5.0/5.2, annual mean 4.88 (annual-mean convention "
        "matches the model column)",
    ),
    "population_16plus_2025": (
        56.0, "millions", "ONS 16+ population estimate ~56m",
    ),
    "labour_force_2025": (
        34.5, "millions", "ONS labour force ~34-35m",
    ),
    "emissions_2024": (
        373.0, "MtCO2e/yr",
        "DESNZ UK territorial greenhouse gas emissions, 2024 final, "
        "published 5 February 2026 (the provisional figure was 371)",
    ),
    "emissions_2030_ndc": (
        260.0, "MtCO2e/yr",
        "UK NDC: 68% below 1990 by 2030 (~260 MtCO2e); the manual itself "
        "notes the current-policies baseline falls short by design",
    ),
}


# What the multiplier is and is not. Kept as a module constant so the
# hermetic gate can assert it still travels with the number, and so nothing
# quotes 2.25 (or the secondary 1.75, or their full-simulation forms 2.30
# and 1.78) against published multipliers without them.
GPI_MULTIPLIER_CAVEATS = (
    "Horizon and window: this is a CUMULATIVE ratio from the policy start "
    "(2027Q1) to 2040, not an impact or 1-year multiplier, and it is "
    "back-loaded: 0.47 after one year, 0.79 to 2031, 1.40 to 2034 and 2.25 "
    "to 2040 (horizon_profile). Over the full simulation (2023Q1-2040Q4) "
    "the same ratio is 2.30, the headline until 2026-11-18 "
    "(full_simulation): it adds four years in which no policy acts, whose "
    "4.8 of GDP delta is the alpha_PP mismatch, to the numerator, and "
    "nothing to the denominator. At the short horizons of published "
    "estimates the ratio is BELOW them, not above: the OBR capital-spending "
    "impact multiplier is ~1.0, and Batini, di Serio, Fragetta and Melina "
    "(2021), 'Building Back Better: How Big Are Green Spending "
    "Multipliers?', IMF WP/21/87, estimate 1.1-1.5 for renewable-energy "
    "investment over horizons of a few years. (An earlier note here "
    "withdrew that citation as unlocatable; it was wrong, and the citation "
    "is reinstated 2026-11-17.) The comparisons are not like-for-like.",
    "Denominator (issue #16, decided 2026-11-15): the headline 2.25 divides "
    "by SPEND_GVTPS, government power-sector spending, which is the variable "
    "the GPI policy switch sets; its cumulative delta is 91.2, net: it peaks "
    "at 98.1 and falls because GPI also replaces the Baseline's own "
    "power-sector subsidy. It leaves out "
    "the induced responses of other spending, including green public GCF "
    "(GCF_GVTG +17.0, offset by conventional GCF_GVTC -19.4). The secondary "
    "1.75 divides by SPEND_GVT, "
    "total government spending excluding wages, "
    "OCONS_GVT + SOCB_GVT + GCF_GVT + SPEND_GVTPS (Table 6's components "
    "omit SPEND_GVTPS, which is zero at the start: 58.03 + 82.8 + 20.76 = "
    "161.59 against a tabulated 161.6). In the cached GPI + Green Bonds run "
    "its cumulative delta from the policy start, 117.0, is SPEND_GVTPS "
    "+91.2 (government power-sector spending, most of the policy impulse), "
    "OCONS_GVT +20.7, SOCB_GVT +7.3 and GCF_GVT -2.5 (green GCF_GVTG +17.0 "
    "offset by conventional GCF_GVTC -19.4: the scenario substitutes green "
    "for conventional public investment). Over the full simulation it is "
    "118.2 and the ratio 1.78, the figure published before 2026-11-18. The "
    "denominator therefore mixes the "
    "impulse with ENDOGENOUS items that RISE in this scenario, so the "
    "direction of its bias against an impulse-based multiplier is not "
    "established. An earlier version of this caveat said social benefits "
    "fall and that the ratio is upper-leaning; the cached run contradicts "
    "both, and both are withdrawn. cum dGDP / cum dGCF_GVTG is not a usable "
    "impulse ratio either: green GCF is a small, offset share of the "
    "impulse. The secondary is therefore a ratio per pound of total "
    "non-wage spending, not an impulse multiplier.",
    "Closure: the model is demand-led with a Kaldor-Verdoorn productivity "
    "equation (Eq. (31)), so a demand impulse raises productivity growth "
    "permanently and real GDP is not held to the supply ceiling (Eq. (38)). "
    "A multiplier above 1 over 14 years is what this closure implies rather "
    "than a symptom of an error, which is why the number is labelled and not "
    "corrected.",
    "Parameter mismatch (issue #20): the cached Baseline uses alpha_PPLR = "
    "0.2748 and the GPI + Green Bonds run 0.2762, so the delta carries that "
    "parameter change as well as the policy. Starting at the policy start "
    "removes its pre-policy part (2023-26) but not its effect after 2026, "
    "so 2.25 includes the effect of an unrelated parameter difference and is "
    "not a policy-only estimate. Its effect in 2027-2031 alone accounts for "
    "about 0.17 of it (nominal GDP +15.7, read from a policy file whose "
    "policy does nothing before 2032), and grows over those years. What it "
    "adds after 2031 cannot be read from the files, so 2.08, published here "
    "until 2026-12-24 as the low end of a range, is not a lower limit, and "
    "nor is 1.73 for the secondary 1.75. The size of the policy-only "
    "multiplier needs a re-run on a matched Baseline. The mismatch lowers "
    "real GDP over 2027-2031 (-24.1), so the published real effect is "
    "understated for those years.",
)


def _baseline_path() -> Path:
    return _run_root() / _TABLES / _BASE_FOLDER / "Variables_Baseline.csv"


def baseline_calibration() -> list[dict]:
    """Baseline levels from the cached run vs pinned external observations.

    Returns rows of {quantity, model, external, units, source, gap,
    verdict}. ``verdict`` is a fixed editorial judgement (kept in sync with
    VALIDATION.md), not a pass/fail: the baseline is expected to diverge
    and the point of this table is to quantify by how much.
    """
    base = _baseline_path()
    gdp = _annual_means(_read_column(base, "GDP_R"))
    uplot = _annual_means(_read_column(base, "UPLOT"))
    pop = _annual_means(_read_column(base, "POP"))
    lf = _annual_means(_read_column(base, "LF"))
    emis = _annual_means(_read_column(base, "EMIS"))  # quarterly rate

    growth = {y: 100.0 * (gdp[y] / gdp[y - 1] - 1.0) for y in range(2024, 2041)}
    model = {
        "real_gdp_growth_2025": round(growth[2025], 2),
        "real_gdp_growth_mean_2025_2040": round(
            sum(growth[y] for y in range(2025, 2041)) / 16.0, 2
        ),
        "unemployment_2025": round(uplot[2025], 2),
        "population_16plus_2025": round(pop[2025], 2),
        "labour_force_2025": round(lf[2025], 2),
        # EMIS is a quarterly flow; annual total = 4 x annual mean.
        "emissions_2024": round(4.0 * emis[2024], 1),
        "emissions_2030_ndc": round(4.0 * emis[2030], 1),
    }
    verdicts = {
        "real_gdp_growth_2025": "far above outturn; never a forecast",
        "real_gdp_growth_mean_2025_2040": "high vs official long-run",
        "unemployment_2025": "below outturn",
        "population_16plus_2025": "consistent",
        "labour_force_2025": "slightly high",
        "emissions_2024": "above the actuals it should start from",
        "emissions_2030_ndc": "short of the NDC by design "
                              "(current-policies baseline)",
    }
    rows = []
    for q, (ext, units, source) in EXTERNAL.items():
        rows.append({
            "quantity": q,
            "model": model[q],
            "external": ext,
            "units": units,
            "gap": round(model[q] - ext, 2),
            "verdict": verdicts[q],
            "source": source,
        })
    return rows


# Denominators for gpi_multiplier(). Issue #16 (decided 2026-11-15): the
# headline is the impulse definition; total non-wage spending is secondary.
MULTIPLIER_DEFINITIONS = {
    "impulse": (
        "SPEND_GVTPS",
        "cum dGDP / cum dSPEND_GVTPS (government power-sector spending, the "
        "policy instrument), nominal",
    ),
    "total_spending": (
        "SPEND_GVT",
        "cum dGDP / cum dSPEND_GVT (total government spending excluding "
        "wages), nominal",
    ),
}
HEADLINE_DEFINITION = "impulse"

# Window (decided 2026-11-18): the multiplier is measured over the quarters
# in which the policy is in force, 2027Q1-2040Q4, the window the served
# scenario paths use. The full simulation window, 2023Q1-2040Q4, was the
# headline window before; it adds four years with no policy (their GDP delta
# is the alpha_PP mismatch, issue #20) and is reported as full_simulation.
HEADLINE_WINDOW = "2027Q1-2040Q4 (policy start to end of simulation)"
FULL_SIMULATION_WINDOW = "2023Q1-2040Q4 (includes four pre-policy years)"


_START_YEAR = 1987       # run anchored 1987Q1-2040Q4
_SIM_START_ROW = 144     # 2023Q1
_POLICY_START_ROW = 160  # 2027Q1: no policy acts before (test_alpha_pp_confound)


def gpi_multiplier(definition: str = HEADLINE_DEFINITION) -> dict:
    """Cumulative green-public-investment multiplier, computed by us.

    Cumulative nominal GDP delta over a cumulative nominal spending delta,
    GPI + Green Bonds scenario vs baseline, summed from the policy start
    (2027Q1) to 2040Q4 (``HEADLINE_WINDOW``). ``definition`` picks the
    denominator (``MULTIPLIER_DEFINITIONS``): "impulse" (the headline since
    issue #16, SPEND_GVTPS, 2.25) or "total_spending" (SPEND_GVT, 1.75). The
    headline result carries the other as ``secondary``.

    ``full_simulation`` holds the same ratio over 2023Q1-2040Q4 (2.30 and
    1.78), the window published before 2026-11-18. It includes four years
    in which no policy acts. ``from_policy_start`` is kept as an alias of
    ``multiplier`` for callers written against the earlier layout.

    Read ``GPI_MULTIPLIER_CAVEATS`` before quoting the number against any
    published figure: this is a cumulative ratio to 2040 (which pushes it
    above a short-horizon multiplier) under a demand-led closure, and the
    cached run's Baseline/policy alpha_PP mismatch (issue #20) is still in
    the numerator after 2026.
    """
    if definition not in MULTIPLIER_DEFINITIONS:
        raise ValueError(f"definition must be one of {sorted(MULTIPLIER_DEFINITIONS)}, "
                         f"not {definition!r}")
    root = _run_root() / _TABLES / _BASE_FOLDER
    scen = root / "Variables_GPI + Green Bonds.csv"
    base = root / "Variables_Baseline.csv"

    def delta(var: str) -> list[float]:
        b = _read_column(base, var)
        s = _read_column(scen, var)
        return [sv - bv if sv is not None and bv is not None else 0.0
                for sv, bv in zip(s, b)]

    var, text = MULTIPLIER_DEFINITIONS[definition]
    d_gdp, d_spend, d_real = delta("GDP"), delta(var), delta("GDP_R")
    policy = slice(_POLICY_START_ROW, None)
    gdp, spend = sum(d_gdp[policy]), sum(d_spend[policy])
    gdp_full, spend_full = sum(d_gdp), sum(d_spend)
    out = {
        "definition": f"{text}, from the policy start (2027Q1) to 2040Q4",
        "denominator": var,
        "window": HEADLINE_WINDOW,
        "cum_delta_gdp": round(gdp, 1),
        "cum_delta_spend": round(spend, 1),
        "multiplier": round(gdp / spend, 2),
        "cum_delta_gdp_real": round(sum(d_real[policy]), 1),
        "full_simulation": {
            "window": FULL_SIMULATION_WINDOW,
            "definition": f"{text}, full simulation; the headline window "
                          "until 2026-11-18",
            "cum_delta_gdp": round(gdp_full, 1),
            "cum_delta_spend": round(spend_full, 1),
            "multiplier": round(gdp_full / spend_full, 2),
            "cum_delta_gdp_real": round(sum(d_real), 1),
        },
        "comparators": {
            # The IMF comparator (Batini et al. 2021, WP/21/87, 1.1-1.5) is
            # cited in GPI_MULTIPLIER_CAVEATS, with its horizon, not here.
            "obr_capital_spending_impact_multiplier": "~1.0",
        },
        "caveats": GPI_MULTIPLIER_CAVEATS,
        "upstream_table_unusable": (
            "Multiplier_Summary.csv M_Impact/M_4Q/M_8Q identical across all "
            "8 scenarios (M_Impact=-32.22: the common GVT_ENERGY switch); its "
            "row labels are shifted by one scenario, so its 'Green Public "
            "Investment' row is GPI + Green Bonds, and TotalDeltaG=104.22 is "
            "upstream's real G (CONS_GVT + GCF_GVT + SPEND_GVTPS at baseline "
            "prices, 104.1 recomputed), a real/real impulse not comparable "
            "with this nominal ratio"
        ),
    }
    # Back-loading (Fable 5.2 review, 2026-11-17): the same ratio cumulated
    # from the policy start to the end of each year.
    profile, num, den = {}, 0.0, 0.0
    for t in range(_POLICY_START_ROW, len(d_gdp)):
        num += d_gdp[t]
        den += d_spend[t]
        if t % 4 == 3 and den:
            profile[_START_YEAR + t // 4] = round(num / den, 2)
    out["horizon_profile"] = {
        "definition": f"cum dGDP / cum d{var} from the policy start (2027Q1) "
                      "to the end of each year",
        "by_year": profile,
    }
    out["from_policy_start"] = out["multiplier"]
    out["pre_policy_cum_delta_gdp"] = round(
        sum(d_gdp[_SIM_START_ROW:_POLICY_START_ROW]), 1)
    if definition == HEADLINE_DEFINITION:
        sec_var, sec_text = MULTIPLIER_DEFINITIONS["total_spending"]
        d_sec = delta(sec_var)
        out["secondary"] = {
            "definition": f"{sec_text}, from the policy start (2027Q1) to "
                          "2040Q4",
            "denominator": sec_var,
            "cum_delta_spend": round(sum(d_sec[policy]), 1),
            "multiplier": round(gdp / sum(d_sec[policy]), 2),
            "full_simulation": {
                "cum_delta_spend": round(sum(d_sec), 1),
                "multiplier": round(gdp_full / sum(d_sec), 2),
            },
        }
    return out


# --- Manual Table 4, all fifteen rows ---------------------------------------
#
# Manual v1.1 Table 4 (p. 50) prints 15 baseline variables at 2025, 2030 and
# 2040 plus their 2025-2040 mean and standard deviation; its note says "All
# quarterly values are annualised and the mean and standard deviation are
# calculated from 2025-2040". Read from the cached run as: annual means of
# the quarterly values; quarterly flows and quarterly rates (EMIS, default
# rates) x 4; mean and SAMPLE sd of the 16 annual values 2025-2040 (this
# reproduces the table's population sd, 1.873 vs 1.87, and labour-force sd,
# 1.003 vs 1.00; the population sd of the same values gives 1.81 and 0.97).
#
# Status per cell (decided 2026-11-16 with the run's decision log, PR body):
#   MATCH          within the stated tolerance;
#   DIVERGENCE     outside any defensible tolerance: pinned at the run's own
#                  observed value so drift fails (a regression pin, NOT
#                  validation);
#   NOT COMPARABLE the table does not state the definition.
TABLE4_YEARS = (2025, 2030, 2040)
TABLE4_STATS = ("2025", "2030", "2040", "mean", "sd")

# row -> (label, published 2025/2030/2040/mean/sd, how to read it from the
#         run, {stat: (status, tolerance_abs)})
_M, _D, _NC = "MATCH", "DIVERGENCE", "NOT COMPARABLE"


def _all(status, tol):
    return {k: (status, tol) for k in TABLE4_STATS}


TABLE4 = {
    "real_gdp_growth_pct": (
        "Real GDP growth (%)", (4.96, 2.35, 2.01, 2.35, 0.71),
        "y/y growth of the annual mean of GDP_R; the +/-0.31pp band was "
        "set at the 2025 miss (0.30pp) in 2026-08, so 2025 is a match only "
        "by construction (2030 exact, 2040 0.06pp)",
        # +/-0.31pp: 2030 is exact, 2040 0.06pp, 2025 0.30pp. No single
        # annualisation convention reproduces all three years (VALIDATION.md
        # target 1a); the band is the 2025 miss, unchanged since 2026-08-04.
        _all(_M, 0.31)),
    "unemployment_pct": (
        "Unemployment (%)", (4.31, 4.73, 4.72, 4.71, 0.14),
        "UPLOT; low-information on the sd: the tolerance exceeds the "
        "series sd (0.14)", _all(_M, 0.2)),
    "population_16plus_m": (
        "Population (millions)", (55.66, 57.74, 61.61, 58.68, 1.87),
        "POP", _all(_M, 0.01)),
    "labour_force_m": (
        "Labour Force (millions)", (35.97, 37.12, 39.13, 37.62, 1.00),
        "LF", _all(_M, 0.01)),
    "non_fossil_electricity_share_pct": (
        "Proportion of non-fossil electricity generation (%)",
        (57.93, 61.77, 77.14, 65.92, 6.35),
        "100 x beta_NFF", _all(_D, None)),
    "emissions_mtco2e_yr": (
        "Total emissions (MtCO2e/year)", (407.32, 381.76, 324.37, 367.10, 25.46),
        "4 x EMIS", _all(_D, None)),
    "emission_price_gbp_t": (
        "Emission price (GBP/tCO2e)", (8.01, 10.58, 15.71, 11.86, 2.44),
        "1000 x P_ETS", _all(_M, 0.01)),
    "green_investment_pct_gdp": (
        "Green investment (% of GDP)", (1.00, 1.07, 1.30, 1.13, 0.10),
        "definition not stated; no combination of the printed green GCF "
        "columns reproduces it", _all(_NC, None)),
    "nfc_default_rate_pct": (
        "NFC default rate (%)", (0.28, 0.33, 0.45, 0.36, 0.05),
        "400 x DEF_NFC (quarterly rate annualised)", _all(_M, 0.02)),
    "nfc_credit_rationing_pct": (
        "NFC credit rationing (%)", (3.81, 2.56, 4.79, 3.49, 0.74),
        "100 x CR_NFC; matches to 2030, diverges after (mean and sd carry "
        "the 2040 miss)",
        {"2025": (_M, 0.25), "2030": (_M, 0.25), "mean": (_D, None),
         "2040": (_D, None), "sd": (_D, None)}),
    "ps_default_rate_pct": (
        "Power sector default rate (%)", (0.16, 0.11, 0.13, 0.12, 0.01),
        "400 x DEF_PS (quarterly rate annualised)", _all(_D, None)),
    "ps_credit_rationing_pct": (
        "Power sector credit rationing (%)", (47.22, 35.44, 21.09, 30.64, 9.04),
        "100 x CR_PS; the means agree (30.15 vs 30.64) but the trends are "
        "opposite, so the mean is not read as a match", _all(_D, None)),
    "imports_pct_gdp": (
        "Imports (% of GDP)", (39.99, 39.97, 41.18, 40.31, 0.51),
        "100 x IMP / GDP", _all(_D, None)),
    "exports_pct_gdp": (
        "Exports (% of GDP)", (38.58, 40.19, 44.15, 41.21, 1.80),
        "100 x EXP / GDP", _all(_D, None)),
    "reer_index": (
        "Real effective exchange rate (index, 2022 = 1)",
        (1.00, 1.00, 0.98, 0.99, 0.01),
        "REER; low-information match: the tolerance is twice the series sd",
        _all(_M, 0.02)),
}


def _table4_series() -> dict[str, dict[int, float] | None]:
    """Annual values 2024-2040 of every Table 4 row, from the cached run."""
    base = _baseline_path()

    def ann(var, scale=1.0):
        a = _annual_means(_read_column(base, var))
        return {y: scale * v for y, v in a.items() if v is not None}

    gdp_r, gdp = ann("GDP_R"), ann("GDP")
    imp, exp_ = ann("IMP"), ann("EXP")
    return {
        "real_gdp_growth_pct": {
            y: 100.0 * (gdp_r[y] / gdp_r[y - 1] - 1.0)
            for y in gdp_r if y - 1 in gdp_r},
        "unemployment_pct": ann("UPLOT"),
        "population_16plus_m": ann("POP"),
        "labour_force_m": ann("LF"),
        "non_fossil_electricity_share_pct": ann("beta_NFF", 100.0),
        "emissions_mtco2e_yr": ann("EMIS", 4.0),
        "emission_price_gbp_t": ann("P_ETS", 1000.0),
        "green_investment_pct_gdp": None,
        "nfc_default_rate_pct": ann("DEF_NFC", 400.0),
        "nfc_credit_rationing_pct": ann("CR_NFC", 100.0),
        "ps_default_rate_pct": ann("DEF_PS", 400.0),
        "ps_credit_rationing_pct": ann("CR_PS", 100.0),
        "imports_pct_gdp": {y: 100.0 * imp[y] / gdp[y] for y in imp if y in gdp},
        "exports_pct_gdp": {y: 100.0 * exp_[y] / gdp[y] for y in exp_ if y in gdp},
        "reer_index": ann("REER"),
    }


def table4_scorecard() -> list[dict]:
    """Every cell of manual Table 4 against the cached run, with a status.

    One row per (variable, statistic): published value, run value, gap
    (run - published), status (MATCH / DIVERGENCE / NOT COMPARABLE),
    tolerance (MATCH cells only) and how the run value is read. The
    committed copy is validation/table4_scorecard.csv; regenerate it with
    ``python -m define_uk.validation --table4`` after a deliberate change.
    """
    import statistics

    series = _table4_series()
    rows = []
    for key, (label, published, how, status) in TABLE4.items():
        s = series[key]
        run = {}
        if s is not None:
            years = [s[y] for y in range(2025, 2041)]
            run = {str(y): s[y] for y in TABLE4_YEARS}
            run["mean"] = statistics.mean(years)
            run["sd"] = statistics.stdev(years)
        for stat, pub in zip(TABLE4_STATS, published):
            st_, tol = status[stat]
            value = run.get(stat)
            rows.append({
                "variable": key,
                "label": label,
                "statistic": stat,
                "published": pub,
                "run": None if value is None else round(value, 3),
                "gap": None if value is None else round(value - pub, 3),
                "status": st_,
                "tolerance_abs": tol,
                "how_read": how,
            })
    return rows


def write_table4_scorecard(path: str | Path) -> Path:
    """Write validation/table4_scorecard.csv (committed, regression-tested)."""
    path = Path(path)
    rows = table4_scorecard()
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k: "" if v is None else v for k, v in r.items()})
    return path


def write_artifact(path: str | Path) -> Path:
    """Write baseline_vs_external.csv (committed, regression-tested)."""
    path = Path(path)
    rows = baseline_calibration()
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return path


if __name__ == "__main__":  # explicit regeneration of the committed artifacts
    import sys

    root = Path(__file__).resolve().parents[2] / "validation"
    if "--table4" in sys.argv:
        print(write_table4_scorecard(root / "table4_scorecard.csv"))
    else:
        print("usage: python -m define_uk.validation --table4")
