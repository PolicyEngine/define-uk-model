"""Three nominal columns of the run are a real path times its producer price.

P_GAS, P_OIL and government investment are inputs in the manual. In the run
they move with the producer price of the same quarter, so a solve that reads
them is partly given the run's price level. The empirical forms compute them
from the solved P_P instead. The form is settled by the printed values alone
(24 December 2026, committed before any solve with it).
"""

import json
import math
from pathlib import Path

import pytest

from define_uk.model.empirical import ADDED_FORMS
from define_uk.model.scenario import REAL_PATHS, load_reference
from define_uk.scenarios import _TABLES, _run_root
from test_oracle import requires_cached_run

ROOT = Path(__file__).resolve().parents[1]
_SIM = range(144, 216)
COLUMNS = {"P_GAS": "P_GAS", "P_OIL": "P_OIL", "GCF_GVTBASE": "GCF_GVT"}


def _half_unit(x):
    """Half of the last printed digit (the files print 4 significant)."""
    return 0.5 * 10 ** (math.floor(math.log10(abs(x))) - 3) if x else 0.0


@pytest.fixture(scope="module")
def files():
    root = _run_root() / _TABLES
    return {str(f.relative_to(root)): load_reference(f)
            for f in sorted(root.rglob("Variables_*.csv"))}


def _disagreements(rows, column, price, lag=0, quarters=_SIM):
    """Quarters in which no single value of column / price fits every file."""
    n = 0
    for t in quarters:
        low, high = -math.inf, math.inf
        for r in rows:
            x, p = r[t][column], r[t - lag][price]
            low = max(low, (x - _half_unit(x)) / (p + _half_unit(p)))
            high = min(high, (x + _half_unit(x)) / (p - _half_unit(p)))
        n += low > high
    return n


def test_the_forms_are_the_real_path_times_our_producer_price():
    assert set(REAL_PATHS) == set(COLUMNS) <= set(ADDED_FORMS)
    for name in REAL_PATHS:
        func = ADDED_FORMS[name][-1]
        assert func({f"{name}_REAL": 3.0, "P_P": 2.0}, {}) == 6.0


@requires_cached_run
@pytest.mark.parametrize("name", REAL_PATHS)
def test_the_real_path_is_the_same_in_all_30_files(name, files):
    """Seventeen different price paths, up to 25% apart by 2040, and one real
    path. No other price fits, and neither does a one-quarter lag."""
    rows = list(files.values())
    assert len(rows) == 30
    assert len({tuple(r[t]["P_P"] for t in _SIM) for r in rows}) == 17
    column = COLUMNS[name]
    assert _disagreements(rows, column, "P_P") == 0
    assert _disagreements(rows, column, "P_P", lag=1) > 40
    for other in ("P", "UC", "P_ELEC", "GDP"):
        for lag in (0, 1):
            assert _disagreements(rows, column, other, lag) > 40, (other, lag)


@requires_cached_run
def test_the_subsidy_is_a_real_path_only_where_no_power_policy_acts(files):
    """SUBS_PS and SPEND_GVTPS over P_P agree across the Baseline files and
    Housing Regulation, but not across the files with a power policy: there
    they are the policy. So the printed values do not settle one form for
    them, and they stay inputs."""
    plain = [r for f, r in files.items()
             if f.endswith(("Variables_Baseline.csv", "Variables_Housing Regulation.csv"))]
    assert len(plain) >= 9
    policy = range(160, 216)
    for column in ("SUBS_PS", "SPEND_GVTPS"):
        assert _disagreements(plain, column, "P_P", quarters=policy) == 0
        assert _disagreements(plain, column, "P", quarters=policy) > 40
        assert _disagreements(files.values(), column, "P_P", quarters=policy) > 40


@requires_cached_run
def test_the_columns_are_solved_with_the_producer_price_of_the_same_quarter():
    """No silent lag, and no loop inside the quarter. Eq. (49) sets P_P from
    last quarter's unit cost and mark-up, so P_P reads nothing solved in the
    same quarter. The three columns read that P_P, and feed costs, which move
    P_P one quarter later. solve_path raises if a quarter does not converge;
    here every equation is also evaluated again on the solved path."""
    from define_uk.model.scenario import scenario_inputs, solve_path
    from define_uk.model.sectors import build_registry
    from test_oracle import ALPHA_PP_BASELINE_RUN, _Recorder

    ref = scenario_inputs(load_reference(
        _run_root() / _TABLES / "gvt_investment" / "Variables_Baseline.csv"))
    registry = build_registry("empirical")
    registry_without = [eq for eq in registry if eq.name != "alpha_PP"]
    path = solve_path(registry, ref, overrides={"alpha_PP": ALPHA_PP_BASELINE_RUN})
    solved = {eq.name: eq for eq in registry_without}  # alpha_PP is set
    seen: set = set()
    solved["P_P"].func(_Recorder(path[160], seen, "s"), _Recorder(path[159], seen, "l"))
    assert not {k for tag, k in seen if tag == "s"} & set(solved)
    assert ("l", "UC") in seen
    assert {"P_GAS", "P_OIL"} & _reads(solved["P_NELEC"], path)
    for t in _SIM:
        for name in REAL_PATHS:
            assert path[t][name] == pytest.approx(
                ref[t][f"{name}_REAL"] * path[t]["P_P"], rel=1e-12), (name, t)
        for name, eq in solved.items():
            again = eq.func(path[t], path[t - 1])
            assert again == pytest.approx(path[t][name], rel=1e-8, abs=1e-6), (name, t)
    # Not the run's price level: ours is up to 0.30% off it.
    gap = max(abs(path[t]["P_P"] / ref[t]["P_P"] - 1) for t in _SIM)
    assert gap == pytest.approx(0.0030, abs=1e-4)


def test_what_reading_the_runs_prices_was_worth():
    """The committed measurement. At the headline solve, where our producer
    price is within 0.30% of the run's, reading the run's prices was worth
    under 0.01 points on either GDP gap. With the printed world-demand factor
    it had flattered the emissions gap by 0.7 points (7.05% to 7.77%); the
    7.05% was measured before the change."""
    results = json.loads((ROOT / "validation" / "cleanroom_results.json").read_text())
    ours = results["solves"]["fitted_world_demand"]
    runs = results["run_price_level_read"]["solves"]["all_three"]
    assert (ours["GDP"]["max_abs_gap"], runs["GDP"]["max_abs_gap"]) == (0.00178, 0.0018)
    assert (ours["GDP_R"]["max_abs_gap"], runs["GDP_R"]["max_abs_gap"]) == (0.00559, 0.00557)
    assert (ours["EMIS"]["max_abs_gap"], runs["EMIS"]["max_abs_gap"]) == (0.08868, 0.08915)
    printed = results["solves"]["printed_world_demand"]["EMIS"]["max_abs_gap"]
    assert printed == 0.0777 and round(printed - 0.0705, 3) == 0.007


def _reads(eq, path):
    from test_oracle import _Recorder

    seen: set = set()
    eq.func(_Recorder(path[160], seen, "s"), _Recorder(path[159], seen, "l"))
    return {k for _, k in seen}
