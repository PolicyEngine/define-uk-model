"""The fossil depreciation rate is solved, not read (24 December 2026).

The manual gives delta_KPSFF a first value (Table 6) and no equation. The
form was found from the printed columns delta_KPSFF and u_FF of the cached
CSVs, one quarter at a time, and committed before any GDP gap was measured
with it. It has no fitted number. Internal check against the cached run.
"""

import pytest

from define_uk.model.calibration import INITIAL_VALUES
from define_uk.model.empirical import ADDED_FORMS, EMPIRICAL_FORMS
from define_uk.model.sectors import build_registry
from test_oracle import (
    _BAN_FILE, _BAN_FROM, ORACLE_FILES, SIM_START, _load, _max_ratio, _ratio,
    _run_root, _TABLES, requires_cached_run)

RATE = ADDED_FORMS["delta_KPSFF"][3]


def _files():
    root = _run_root() / _TABLES
    return sorted(str(p.relative_to(root)) for p in root.rglob("Variables_*.csv"))


def _func(s, l, t, f):
    return RATE(s, l)


def test_the_rate_reads_last_quarters_use_and_nothing_else():
    first = INITIAL_VALUES["delta_KPSFF"]
    assert RATE({}, {"u_FF": INITIAL_VALUES["u_FF"]}) == pytest.approx(first)
    assert RATE({}, {"u_FF": INITIAL_VALUES["u_FF"] / 2}) == pytest.approx(2 * first)
    # Idle plant: the lagged rate is held. No other case reads it.
    assert RATE({}, {"u_FF": 0.0, "delta_KPSFF": 0.07}) == 0.07


def test_the_manual_registry_does_not_have_it():
    assert "delta_KPSFF" not in build_registry().names()
    assert "delta_KPSFF" in build_registry("empirical").names()


@requires_cached_run
def test_it_reproduces_every_quarter_of_all_thirty_files():
    files = _files()
    assert len(files) == 30 and set(ORACLE_FILES) <= set(files)
    worst = {}
    for f in files:
        data = _load(f)
        # Every quarter counts: _max_ratio would skip one that raised.
        worst[f] = max(_ratio(_func, "delta_KPSFF", data, t, f)
                       for t in range(SIM_START, len(data)))
    assert {f: r for f, r in worst.items() if r > 1.0} == {}


@requires_cached_run
def test_the_rate_when_the_capital_ban_binds():
    """2032Q1 still follows 2031Q4's use; from then on use is zero and the
    printed rate stays where it was."""
    data = _load(_BAN_FILE)
    assert data[_BAN_FROM - 1]["u_FF"] > 0 == data[_BAN_FROM]["u_FF"]
    assert RATE({}, data[_BAN_FROM - 1]) == pytest.approx(0.0698, rel=1e-3)
    assert {r["delta_KPSFF"] for r in data[_BAN_FROM:]} == {0.0698}


@requires_cached_run
def test_other_timings_and_curvatures_do_not_reproduce():
    """The form is settled by the printed values: use in the same quarter,
    or two quarters back, fails, and so does any exponent on use other than
    one, Table 5's exp_KPSFF = 3 included. A path in time alone cannot fit
    either, since the rate differs between files in the same quarter."""
    u0, d0 = INITIAL_VALUES["u_FF"], INITIAL_VALUES["delta_KPSFF"]
    for f in ORACLE_FILES:
        data = [{**r, "lag2": 0.0} for r in _load(f)]
        for t in range(1, len(data)):
            data[t]["lag2"] = data[t - 1]["u_FF"]
        # Stop before a ban: afterwards use is zero.
        data = data[:_BAN_FROM] if f == _BAN_FILE else data
        assert _max_ratio(lambda s, l, t, f: d0 * u0 / s["u_FF"], "delta_KPSFF", data) > 1
        assert _max_ratio(lambda s, l, t, f: d0 * u0 / l["lag2"], "delta_KPSFF", data) > 1
        for power in (0.95, 1.05, 3.0):
            assert _max_ratio(lambda s, l, t, f: d0 * (u0 / l["u_FF"]) ** power,
                              "delta_KPSFF", data) > 1
    assert len({_load(f)[176]["delta_KPSFF"] for f in ORACLE_FILES}) == 5


@requires_cached_run
def test_illiquidity_as_printed_does_not_reproduce_at_this_rate():
    """Eq. (136) also depreciates fossil capital. It stays as printed by
    default; model/illiquidity.py has an opt-in form."""
    assert "ILLIQ_PS" not in EMPIRICAL_FORMS
    form = lambda s, l, t, f: (
        s["INTP_PS"] + s["ITAX_PS"] + s["DIVP_PS"] + s["GCF_PS"]
        + s["delta_KPS"] * s["K_PSNFF"] + s["delta_KPSFF"] * s["K_PSFF"]
        + s["IBATR_PS"] + s["EQATR_PS"] + s["IC_PPS"] + s["IC_PSPS"]
    ) / (s["GO_PS"] + s["INTR_PS"] + s["DIVR_PS"] + s["EQLTR_PS"]
         + s["IBLTR_PS"] + s["SUBS_PS"])
    assert max(_max_ratio(form, "ILLIQ_PS", _load(f)) for f in ORACLE_FILES) > 1
