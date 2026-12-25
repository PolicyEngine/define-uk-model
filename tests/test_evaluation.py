"""validation/evaluation.json: complete, current and honestly labelled.

Hermetic except the last test, which re-measures the clean-room solve
against the cached run and skips without one.
"""

import importlib.util
import json
import re
from pathlib import Path

import pytest

from test_oracle import requires_cached_run

ROOT = Path(__file__).resolve().parents[1]


def _script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build_evaluation = _script("build_evaluation")


@pytest.fixture(scope="module")
def doc():
    return json.loads((ROOT / "validation" / "evaluation.json").read_text())


@pytest.fixture(scope="module")
def by_id(doc):
    return {c["id"]: c for c in doc["checks"]}


def test_committed_file_is_current():
    assert build_evaluation.OUT.read_text() == build_evaluation.render()


def test_every_registered_check_is_present_once_with_its_role(doc):
    assert {c["id"]: c["role"] for c in doc["checks"]} == build_evaluation.ROLES
    assert len(doc["checks"]) == 10
    assert (doc["schema"], doc["model_id"]) == (1, "define-uk")


def test_rows_have_the_contract_s_fields_and_no_verdict(doc):
    for c in doc["checks"]:
        assert set(c) == {"id", "role", "value", "unit", "interval",
                          "benchmark", "evidence", "note"}
        assert set(c["benchmark"]) == {
            "kind", "value", "low", "high", "source", "locator", "url",
            "quote", "opened", "approx"}
        if c["benchmark"]["kind"] == "point":
            assert all(c["benchmark"][k] for k in ("value", "locator", "url",
                                                    "quote", "opened"))
            assert len(c["benchmark"]["quote"].split()) <= 15


def test_quotes_show_the_benchmark_value(doc):
    for c in doc["checks"]:
        if c["benchmark"]["kind"] == "point":
            assert f'{c["benchmark"]["value"]:g}' in c["benchmark"]["quote"].split()


def test_evidence_exists(doc):
    for c in doc["checks"]:
        assert (ROOT / c["evidence"]["path"]).is_file()
        path, _, name = c["evidence"]["test"].partition("::")
        source = (ROOT / path).read_text()
        assert not name or re.search(rf"^def {name}\(", source, re.M), c["id"]


def test_cleanroom_rows_are_never_offered_as_validation(by_id):
    rows = [c for i, c in by_id.items() if i.startswith("cleanroom_")]
    assert len(rows) == 3
    for c in rows:
        assert c["role"] == "internal_check"
        assert c["benchmark"]["kind"] == "none"
        assert "not a held-out pass" in c["note"]


def test_only_the_emissions_rows_have_a_benchmark(by_id):
    """The registry names none for the others; the figures they are read
    against stay in the notes."""
    assert {i for i, c in by_id.items() if c["benchmark"]["kind"] != "none"} == {
        "baseline_emissions_near", "baseline_emissions_mid", "baseline_emissions_far",
        "emissions_2024_outturn"}
    growth = by_id["baseline_gdp_growth_2025"]["note"]
    assert "1.31% (ONS)" in growth and "4.96%" in growth
    assert "1.007 " in by_id["world_demand_factor"]["note"]


def test_the_known_limits_travel_with_the_rows(by_id):
    assert "band was set at this cell's own miss" in by_id["baseline_gdp_growth_2025"]["note"]
    for horizon in ("near", "mid", "far"):
        note = by_id[f"baseline_emissions_{horizon}"]["note"]
        assert "authors' own published baseline" in note
        assert "issue #20" in note
    assert "1.84" not in json.dumps(list(by_id.values()))


def test_the_outturn_row_is_the_committed_comparison(by_id):
    row = by_id["emissions_2024_outturn"]
    (outturn,) = [r for r in build_evaluation._rows("baseline_vs_external.csv")
                  if r["quantity"] == "emissions_2024"]
    assert row["value"] == float(outturn["model"]) == 401.5
    assert row["benchmark"]["value"] == float(outturn["external"]) == 373.0
    assert "coverage" in row["note"]


@requires_cached_run
def test_cleanroom_results_are_not_stale():
    assert _script("measure_cleanroom").is_current()
