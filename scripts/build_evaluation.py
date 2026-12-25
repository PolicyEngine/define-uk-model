"""Build validation/evaluation.json, this model's entry in the evaluation tab.

    python scripts/build_evaluation.py            # rewrite the file
    python scripts/build_evaluation.py --check    # fail if it is stale (CI)

Reads committed files only, so it runs without the cached run. Every value
is copied from one of them:

* validation/table4_scorecard.csv     the cached run against manual Table 4
* validation/published_targets.json   the manual's printed values
* validation/baseline_vs_external.csv the cached run against outturns
* validation/cleanroom_results.json   the clean-room solve (measure_cleanroom.py)

Check ids and roles are fixed by the evaluation registry in
PolicyEngine/macro (evaluation/registry.json). ROLES is a copy: a mismatch
fails the build there. Verdicts are worked out there, not here.
"""

from __future__ import annotations

import csv
import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VALIDATION = ROOT / "validation"
OUT = VALIDATION / "evaluation.json"

ROLES = {
    "baseline_gdp_growth_2025": "regression_pin",
    "baseline_emissions_near": "held_out",
    "baseline_emissions_mid": "held_out",
    "baseline_emissions_far": "held_out",
    "emissions_2024_outturn": "held_out",
    "cleanroom_gdp_gap_fitted": "internal_check",
    "cleanroom_gdp_gap_unfitted": "internal_check",
    "cleanroom_emissions_gap": "internal_check",
    "world_demand_factor": "calibration_target",
    "exogenous_inputs": "by_construction",
}
HORIZONS = {"near": 2025, "mid": 2030, "far": 2040}
EXOGENOUS = ("population_16plus_m", "labour_force_m", "emission_price_gbp_t")

MANUAL = ("George, A. and Dafermos, Y. (2026), DEFINE-UK Model Manual v1.1, "
          "April 2026")
MANUAL_URL = "https://define-model.org/wp-content/uploads/2026/04/define_uk_1.1.pdf"
OPENED = "2026-12-24"  # the day the PDF was last opened and the quotes read

DESNZ = ("Department for Energy Security and Net Zero, 2024 UK greenhouse gas "
         "emissions: final figures, 5 February 2026")
DESNZ_URL = ("https://assets.publishing.service.gov.uk/media/"
             "698226cd8c1e89ed1e91bbf1/2024-final-greenhouse-gas-emissions-"
             "statistics-statistical-summary.pdf")

ALPHA_PP = (
    "Published policy-minus-baseline deltas from this run carry the alpha_PP "
    "confound of issue #20: the Baseline files use 0.2748 and the policy "
    "files 0.2762, so each delta mixes the policy with that change.")
INTERNAL = (
    "Internal check: our reimplementation against the cached run its "
    "equation forms were diagnosed from. It is not a held-out pass and says "
    "nothing about the UK economy. Nothing served comes from it.")


def _rows(name: str) -> list[dict]:
    with (VALIDATION / name).open(newline="") as fh:
        return list(csv.DictReader(fh))


def _json(name: str) -> dict:
    return json.loads((VALIDATION / name).read_text())


def _manual(value, locator, quote) -> dict:
    return {"kind": "point", "value": value, "low": None, "high": None,
            "source": MANUAL, "locator": locator, "url": MANUAL_URL,
            "quote": quote, "opened": OPENED, "approx": False}


def _no_benchmark(source: str | None) -> dict:
    return {"kind": "none", "value": None, "low": None, "high": None,
            "source": source, "locator": None, "url": None, "quote": None,
            "opened": None, "approx": False}


def _check(id_, value, unit, benchmark, path, test, note) -> dict:
    return {"id": id_, "role": ROLES[id_], "value": value, "unit": unit,
            "interval": None, "benchmark": benchmark,
            "evidence": {"path": path, "test": test}, "note": note}


def _met(gap: dict, limit: float) -> str:
    return ("inside on this internal check" if gap["max_abs_gap"] < limit
            else "outside")


def build() -> dict:
    cells = {(r["variable"], r["statistic"]): r
             for r in _rows("table4_scorecard.csv")}
    outturns = {r["quantity"]: r for r in _rows("baseline_vs_external.csv")}
    targets = {(t["variable"], t["year"]): t["value"]
               for t in _json("published_targets.json")["targets"]
               if t["source"] == "manual v1.1"}
    clean = _json("cleanroom_results.json")
    fitted = clean["solves"]["fitted_world_demand"]
    printed = clean["solves"]["printed_world_demand"]
    factor = clean["world_demand_factor"]
    scorecard, results = ("validation/table4_scorecard.csv",
                          "validation/cleanroom_results.json")

    def published(variable, name, year):
        value = float(cells[variable, str(year)]["published"])
        if value != targets[name, year]:
            raise ValueError(f"{name} {year}: table4_scorecard.csv prints "
                             f"{value}, published_targets.json {targets[name, year]}")
        return value

    checks = []
    growth = cells["real_gdp_growth_pct", "2025"]
    ons = outturns["real_gdp_growth_2025"]
    checks.append(_check(
        "baseline_gdp_growth_2025", float(growth["run"]), "% a year",
        _no_benchmark(None),
        scorecard, "tests/test_replication_baseline.py",
        f"Regression pin, not a pass. The +/-{growth['tolerance_abs']}pp band "
        f"was set at this cell's own miss ({growth['gap']}pp), so it matches "
        "by construction and has no benchmark. The outturn was "
        f"{ons['external']}% (ONS): this is not a forecast. For reference, the "
        "authors' own table prints "
        f"{published('real_gdp_growth_pct', 'Real GDP growth', 2025)}% "
        "(Manual v1.1, Table 4, p. 50). Growth is of the annual mean of real "
        f"GDP. {ALPHA_PP}"))

    for horizon, year in HORIZONS.items():
        cell = cells["emissions_mtco2e_yr", str(year)]
        actual = outturns["emissions_2024"]
        checks.append(_check(
            f"baseline_emissions_{horizon}", float(cell["run"]), "MtCO2e a year",
            _manual(published("emissions_mtco2e_yr", "Total emissions", year),
                    f"Table 4, p. 50, {year} column",
                    "Total emissions (MT CO2e/year) 407.32 381.76 324.37 "
                    "367.10 25.46"),
            scorecard,
            "tests/test_replication_baseline.py::"
            "test_emissions_divergence_from_table_4_does_not_widen",
            f"Horizon: {year}. The benchmark is external to this repository "
            "but not to the model: it is the DEFINE authors' own published "
            "baseline, so this tests whether the cached run reproduces their "
            "table, not whether the projection is right. Units match: four "
            "times the annual mean of quarterly emissions against a table "
            "that annualises quarterly values. For scale, the run has "
            f"{actual['model']} in 2024 against {actual['external']} "
            f"published by DESNZ. {ALPHA_PP}"))

    checks.append(_check(
        "emissions_2024_outturn", float(actual["model"]), "MtCO2e a year",
        {"kind": "point", "value": float(actual["external"]), "low": None,
         "high": None, "source": DESNZ, "locator": "Statistical summary, p. 1",
         "url": DESNZ_URL,
         "quote": "UK territorial greenhouse gas emissions were 373 million "
                  "tonnes CO2 equivalent",
         "opened": "2026-12-25", "approx": False},
        "validation/baseline_vs_external.csv",
        "tests/test_evaluation.py::test_the_outturn_row_is_the_committed_comparison",
        "The cached run against what happened, not against the authors' "
        "table. 2024 is early in the run, so this tests where the projection "
        "starts, not its path. This repository does not document whether the "
        "model's total covers exactly the official territorial total, so "
        "part of the gap may be coverage. The tolerance is ours, the same as for the "
        "rows against the manual. Added on 25 December 2026 with its value "
        "known."))

    against = _no_benchmark("Cached run of the upstream model at commit "
                            + clean["upstream_commit"][:7])
    test = "tests/test_evaluation.py::test_cleanroom_results_are_not_stale"
    ours = clean["run_price_level_read"]["solves"][
        "none_and_the_subsidy_from_our_prices"]
    reads = (
        "Gas and oil prices and government investment follow our own price "
        "level. The solve still reads the run's power subsidy and the "
        "spending that pays for it, which in the Baseline carry the run's "
        "price level; pricing them with ours leaves the gaps at "
        f"{ours['GDP']['max_abs_gap']:.3%} (nominal GDP), "
        f"{ours['GDP_R']['max_abs_gap']:.3%} (real GDP) and "
        f"{ours['EMIS']['max_abs_gap']:.2%} (emissions), with the fitted "
        "world-demand factor. ")
    for id_, solve, how in (
            ("cleanroom_gdp_gap_fitted", fitted,
             f"World demand grows by the fitted factor {factor['fitted']}. "
             "Milestone not claimed: outside with the manual's factor."),
            ("cleanroom_gdp_gap_unfitted", printed,
             "World demand grows by the manual's printed factor "
             f"{factor['printed']}; no fitted factor.")):
        g, r = solve["GDP"], solve["GDP_R"]
        checks.append(_check(
            id_, g["max_abs_gap"], "share", against, results, test,
            f"Largest absolute gap in nominal GDP over {clean['quarters']} "
            f"(in {g['worst_quarter']}); {g['signed_gap_2040Q4']:+} in 2040Q4. "
            f"Real GDP: {r['max_abs_gap']}. {how} Milestone 2 asks for "
            "0.2% on both (issue #17). Nominal GDP: "
            f"{_met(g, 0.002)}. Real GDP: {_met(r, 0.002)}. {reads}{INTERNAL}"))
    e = fitted["EMIS"]
    checks.append(_check(
        "cleanroom_emissions_gap", e["max_abs_gap"], "share", against, results,
        test,
        f"Largest absolute gap in emissions over {clean['quarters']} (in "
        f"{e['worst_quarter']}), fitted world demand; "
        f"{e['cumulative_gap_2027_2040']:+} summed over 2027-2040. With the "
        f"printed factor it is {printed['EMIS']['max_abs_gap']}. "
        f"{reads}{INTERNAL}"))
    checks.append(_check(
        "world_demand_factor", factor["fitted"], "quarterly growth factor",
        _no_benchmark(None),
        results,
        "tests/test_oracle.py::"
        "test_world_demand_growth_is_finer_than_the_printed_parameter",
        "Fitted to the cached run's rest-of-world real demand column "
        "(ROW_DR), so its agreement with that column is not evidence, and it "
        f"has no benchmark. The manual prints {factor['printed']} to 4 "
        "significant figures (Table 5, p. 54; Eq. (372), p. 46). The unfitted GDP "
        "gap is reported next to the fitted one."))

    exo = [r for r in cells.values() if r["variable"] in EXOGENOUS]
    # Decimal: the committed gaps are decimal text, compared exactly.
    hits = [r for r in exo if abs(Decimal(r["gap"])) <= Decimal("0.01")]
    checks.append(_check(
        "exogenous_inputs", len(hits) / len(exo), "share of cells",
        _no_benchmark(f"{MANUAL}, Table 4, p. 50"), scorecard,
        "tests/test_table4_scorecard.py::"
        "test_scorecard_statuses_hold_on_the_committed_numbers",
        f"{len(hits)} of {len(exo)} Table 4 cells for population, labour "
        "force and the emission price (three years, mean and sd) agree "
        "within 0.01. The run takes these paths as inputs, so agreement is "
        "true by construction and shows only that the inputs are the same."))

    return {"schema": 1, "model_id": "define-uk",
            "generator": "scripts/build_evaluation.py",
            "data_vintage": "Cached upstream run at commit "
                            f"{clean['upstream_commit'][:7]}; Model Manual "
                            "v1.1 (April 2026)",
            "checks": checks}


def render() -> str:
    return json.dumps(build(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    text = render()
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text() != text:
            sys.exit(f"{OUT.relative_to(ROOT)} is stale: run "
                     "python scripts/build_evaluation.py")
        print(f"{OUT.relative_to(ROOT)} is current")
    else:
        OUT.write_text(text)
        print(f"wrote {OUT.relative_to(ROOT)}")
