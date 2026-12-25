"""Power-sector illiquidity, Eq. (136), as the cached run computes it. Opt-in.

The manual's equation does not reproduce the run's column in any scenario.
This module holds one form that does, the rivals it was compared with, and
``apply``, which puts it in an empirical registry. Without ``apply`` the model
keeps the printed equation, which stays the default.

What it changes: each technology's capital depreciates at its own rate, on
last quarter's stock (the forms Eqs. (127) and (137) already have), and the
power subsidy, which Eq. (136) adds to inflows, is also taken from outflows.
In the run power investment GCF_PS already contains the subsidy (the form of
Eq. (102)), so the outflow is investment net of it. The manual does not say
this; its text mentions the inflow side only.

No number is fitted: both rates are Table 6's, and the fossil one moves by the
form in ``empirical.ADDED_FORMS``.

How it was found, and what can be claimed
-----------------------------------------
The form was found on 24 December 2026 as a by-product of the work on the
generation costs. Every candidate in ``RIVALS`` was scored that day on all 30
cached files. So no cached file is unseen, and nothing in the one-quarter
check is a held-out pass. It was left out then because no rivals had been set
out beforehand and it was outside that change, not because it failed. The list
below was written after all of them had been scored, so it does not cure that;
hence opt-in.

Written down on 25 December before any further run:

- The form must be singled out by two files, the Baseline and Green Power
  Subsidy (``SETTLE``). The second has the largest power subsidy, which is
  what tells the subsidy terms apart. The main scenario, GPI + Green Bonds,
  is left out on purpose. The rivals are the ones tried on 24 December and no
  others.
- A candidate passes a file if every solved quarter is inside the printing
  bound of ``tests/test_oracle.py::_ratio``. If more than one passes both
  files, the form is not settled and the work stops.
- It is then run unchanged on the other 15 distinct paths. The only quarters
  it may miss are the three where the run breaks its own GDP identity
  (``tests/test_generation_cost.py::BROKEN``). Any other miss is a failure.
- The whole-model solve with the form has not been run before, so it is the
  only new evidence. Expected from solves that read ILLIQ_PS from the run:
  green public investment effect about +217.7 nominal and +249.4 real (run
  +205.1 and +252.2; +263.1 and +283.0 with the printed equation), and
  Baseline gaps near 0.185% nominal GDP, 0.061% real GDP and 0.085%
  emissions. It is run once and reported either way.
"""

from __future__ import annotations

from .calibration import INITIAL_VALUES
from .registry import Equation, Registry

_NFF = INITIAL_VALUES["delta_KPSNFF"]

SETTLE = ("gvt_investment/Variables_Baseline.csv",
          "gvt_investment/Variables_Green Power Subsidy.csv")


def _ratio_of_flows(wear, inflow: float, outflow: float):
    """Eq. (136) with ``wear(s, l)`` for depreciation, and SUBS_PS counted
    ``inflow`` times among inflows and taken ``outflow`` times from outflows."""
    def illiq(s, l):
        return ((s["INTP_PS"] + s["ITAX_PS"] + s["DIVP_PS"] + s["GCF_PS"]
                 - outflow * s["SUBS_PS"] + wear(s, l) + s["IBATR_PS"]
                 + s["EQATR_PS"] + s["IC_PPS"] + s["IC_PSPS"])
                / (s["GO_PS"] + s["INTR_PS"] + s["DIVR_PS"] + s["EQLTR_PS"]
                   + s["IBLTR_PS"] + inflow * s["SUBS_PS"]))
    return illiq


def _wear(fossil: str, lagged: bool):
    """Non-fossil capital at its rate, plus the fossil rate on ``fossil``."""
    def wear(s, l):
        k = l if lagged else s
        return _NFF * k["K_PSNFF"] + s["delta_KPSFF"] * k[fossil]
    return wear


def _swapped(lagged: bool):
    def wear(s, l):
        k = l if lagged else s
        return _NFF * k["K_PSFF"] + s["delta_KPSFF"] * k["K_PSNFF"]
    return wear


FORM = _ratio_of_flows(_wear("K_PSFF", True), 1.0, 1.0)

RIVALS = {
    "as printed": _ratio_of_flows(lambda s, l: _NFF * s["K_PS"], 1.0, 0.0),
    "two rates, same quarter": _ratio_of_flows(_wear("K_PSFF", False), 1.0, 0.0),
    "two rates, lagged": _ratio_of_flows(_wear("K_PSFF", True), 1.0, 0.0),
    # The run's fossil cost charges the fossil rate on non-fossil capital.
    "both rates on non-fossil, same quarter":
        _ratio_of_flows(_wear("K_PSNFF", False), 1.0, 0.0),
    "both rates on non-fossil, lagged":
        _ratio_of_flows(_wear("K_PSNFF", True), 1.0, 0.0),
    "rates swapped, same quarter": _ratio_of_flows(_swapped(False), 1.0, 0.0),
    "rates swapped, lagged": _ratio_of_flows(_swapped(True), 1.0, 0.0),
    "two rates, lagged, subsidy off outflows only":
        _ratio_of_flows(_wear("K_PSFF", True), 0.0, 1.0),
    "two rates, lagged, no subsidy":
        _ratio_of_flows(_wear("K_PSFF", True), 0.0, 0.0),
}


def apply(registry: Registry) -> Registry:
    """Put ``FORM`` in place of Eq. (136) in an empirical registry."""
    old = next(eq for eq in registry if eq.name == "ILLIQ_PS")
    registry.replace(Equation("ILLIQ_PS", old.manual_ref, old.kind, FORM))
    return registry
