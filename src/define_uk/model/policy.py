"""Policy levers of the cached scenarios, for clean-room diagnostic solves.

Not part of ``build_registry``: neither the manual nor the empirical registry
reads this module. ``apply`` adds it to an empirical registry, which can then
be solved for a cached policy scenario. Internal diagnostics only: nothing
here is served or published.

What the manual says about each policy, and what is added here
--------------------------------------------------------------
* Power subsidies and public green investment (SUBS_PS, SPEND_GVTPS) are
  already in the empirical forms. Nothing is added.
* An announced fossil-fuel ban: the manual gives the expectation rule, Eqs.
  (88)-(89), with a ban quarter, a credibility, a horizon and a discount
  factor that Table 5 does not list. The run's parameter files print all
  four (FF_CAP_BAN, CRED, H_PS, delta_PS). The run removes fossil capacity from
  the ban quarter on, as the manual's prose says; the printed inequality of
  Eq. (88) is the other way round (power.MANUAL_GAPS).
* Scrapping fossil capital when the ban binds: said in the manual's section
  1, no equation. ``FF_BAN`` in the empirical forms.
* The housing subsidy: the manual says a subsidy lowers the retrofit costs of
  Eqs. (362)-(363) and enters Eq. (281). It gives no equation for the
  subsidy.
* Housing regulation: NO equation in the manual. The forms were
  found from the cached output CSVs, one quarter at a time.

Every number comes from the run's own parameter files or from Tables 5 and
6; none is estimated. Two things have no form: the green-bond stock of
GPI + Green Bonds, and what the run does when electricity demand exceeds
capacity (manual footnote 22 says only that pricing moves to average cost).

Conditions (2026-12-25; committed before the measurement was committed)
----------------------------------------------------------------------
1. Each form reproduces the run one quarter at a time, within the printing
   bound, in every simulated quarter of all 17 distinct cached paths.
2. No estimated number: only printed levers and Tables 5 and 6.
3. With every lever off the solve equals the adopted model's.
4. The whole-model solves are measured once and reported whatever they show.
   No form is changed to close a gap.
"""

from __future__ import annotations

import math
from typing import Callable, Mapping

from .calibration import INITIAL_VALUES, PARAMETERS as _P
from .registry import Equation, Registry
from .scenario import START_YEAR

State = Mapping[str, float]

POLICY_START = (2027 - START_YEAR) * 4  # row of 2027Q1

# The run's parameter files print these two in all 30 files and Table 5 does
# not list them (tests/test_policy_scenarios.py).
HORIZON = 80  # H_PS, quarters: the manual's T
DISCOUNT = 0.9659  # delta_PS, quarterly: the manual's delta

# Baseline value of every lever read below.
LEVERS_OFF = {"FF_BAN": 0.0, "FF_CAP_BAN": math.inf, "CRED": 0.0,
              "GVT_CRED": 1.0, "HOUSING_SUB_RATE": 0.0, "HSELL": 0.0,
              "THIBAN": math.inf, "THENBAN": math.inf, "ELEC_BUFFER": 0.0}

_CHI_ENR = INITIAL_VALUES["CHI_ENR"]
_CHI_EER = INITIAL_VALUES["CHI_EER"]


def policy_inputs(levers: Mapping[str, float], n: int) -> dict[str, list[float]]:
    """The switches as one value per quarter, from a scenario's printed
    levers. The run numbers quarters from 1, so FF_CAP_BAN = 181 is row 180,
    2032Q1. The housing dates name the last quarter without the rule:
    THIBAN = 165 (2028Q1) binds from 2028Q2."""
    v = {**LEVERS_OFF, **{k: x for k, x in levers.items() if k in LEVERS_OFF}}
    ban = v["FF_BAN"] > 0
    quarter = v["FF_CAP_BAN"] - 1 if ban else math.inf
    rows = range(n)
    return {
        "BAN_ROW": [quarter] * n,
        "BAN_CRED": [v["CRED"] if ban and t >= POLICY_START else 0.0 for t in rows],
        "FF_BAN": [1.0 if v["GVT_CRED"] > 0 and t >= quarter else 0.0 for t in rows],
        "RETROFIT_SUB": [v["HOUSING_SUB_RATE"] if t >= POLICY_START else 0.0
                         for t in rows],
        "SOLD_I": [v["HSELL"] if t >= v["THIBAN"] else 0.0 for t in rows],
        "SPARE": [v["ELEC_BUFFER"] if t >= POLICY_START else 0.0 for t in rows],
        "SOLD_EN": [v["HSELL"] if t >= v["THENBAN"] else 0.0 for t in rows],
    }


def _forward_utilisation(s: State, l: State) -> float:
    if s["BAN_CRED"] == 0.0:
        return s["u_PS"]
    after_ban = s["E_ELEC"] / (s["CF_NFF"] * s["K_PSNFFR"])
    weights = [DISCOUNT ** tau for tau in range(HORIZON + 1)]
    first = max(1, int(s["BAN_ROW"] - s["t_PS"]))
    share = sum(weights[first:]) / sum(weights)
    return s["u_PS"] + s["BAN_CRED"] * share * (after_ban - s["u_PS"])


def _must_retrofit_inefficient(s: State, l: State) -> float:
    return s["SOLD_I"] * l["H_I"] * _CHI_ENR


def _must_electrify(s: State, l: State) -> float:
    return s["SOLD_EN"] * l["H_EN"] * _CHI_EER


POLICY_FORMS: dict[str, tuple[str, Callable[[State, State], float]]] = {
    "Fu_PS": (
        "Eq. (89) with the run's CRED, delta_PS and H_PS. This quarter's "
        "term is actual utilisation; later terms drop fossil capacity from "
        "the ban quarter on. Capital and demand stay at today's values. "
        "(addition not in the manual)",
        _forward_utilisation,
    ),
    "u_FF": (
        "Eq. (85), and 0 once there is no fossil capital (the printed "
        "equation divides by zero there; the run prints 0). "
        "(addition not in the manual)",
        lambda s, l: (s["E_ELECFF"] / (_P["CF_FF"] * s["K_PSFFR"])
                      if s["K_PSFFR"] else 0.0),
    ),
    "E_ELECMAX": (
        "Eq. (5) times 1 + ELEC_BUFFER, the spare capacity of the unexpected "
        "enforcement runs. "
        "(addition not in the manual)",
        lambda s, l: (1.0 + s["SPARE"]) * (
            _P["CF_FF"] * s["K_PSFFR"]
            + s["CF_NFF"] * (s["K_PSNFFR"] + s["K_GVTNFFR"])),
    ),
    "CHI_ENR": (
        "Eq. (362) less the subsidy: (1 - rate) CHI_ENR_B. "
        "(addition not in the manual)",
        lambda s, l: (1.0 - s["RETROFIT_SUB"]) * _CHI_ENR,
    ),
    "CHI_EER": (
        "Eq. (363) less the subsidy. "
        "(addition not in the manual)",
        lambda s, l: (1.0 - s["RETROFIT_SUB"]) * _CHI_EER,
    ),
    "GCF_HHHIR": (
        "Eq. (328) plus required retrofits: the share HSELL of last quarter's "
        "inefficient homes, at the unsubsidised cost. "
        "(addition not in the manual)",
        lambda s, l: s["GCF_HHHI"] / s["P_P"] + _must_retrofit_inefficient(s, l),
    ),
    "GCF_HHHIER": (
        "Eq. (329) grossed up by the subsidy, plus required retrofits and "
        "required electrification (HSELL of last quarter's efficient "
        "non-electric homes). "
        "(addition not in the manual)",
        lambda s, l: s["beta_GCFHH"] * s["GCF_HHHIR"] / (1.0 - s["RETROFIT_SUB"])
        + _must_retrofit_inefficient(s, l) + _must_electrify(s, l),
    ),
    "GCF_HHHIENR": (
        "Eq. (332) plus required retrofits. "
        "(addition not in the manual)",
        lambda s, l: s["GCF_HHHIER"] * _P["kappa_hie"] * l["H_I"]
        / (_P["kappa_hie"] * l["H_I"] + l["H_EN"])
        + _must_retrofit_inefficient(s, l),
    ),
    "GCF_HH": (
        "Eq. (323) plus required spending and the subsidy, which is spent on "
        "retrofits. "
        "(addition not in the manual)",
        lambda s, l: s["GCF_HHNB"] + s["GCF_HHHI"] + s["P_P"] * (
            _must_retrofit_inefficient(s, l) + _must_electrify(s, l))
        + s["SUBS_HH"],
    ),
    "LENDM_HH": (
        "Eq. (334) plus the subsidy received, the other side of the "
        "LENDM_GVT form of Eq. (281). "
        "(addition not in the manual)",
        lambda s, l: s["SAV_HH"] - s["GCF_HH"] + s["INSR"] + s["PENSR"]
        + s["PENS_ADJ"] + s["SUBS_HH"],
    ),
}

ADDED: dict[str, tuple[str, str, str, Callable[[State, State], float]]] = {
    "SUBS_HH": (
        "§3.4.5 eq. (323)[SUB]", "identity",
        "Housing retrofit subsidy, which the manual names and does not "
        "define: rate / (1 - rate) times the chosen share beta_GCFHH of home "
        "improvement spending, required electrification included. "
        "(addition not in the manual)",
        lambda s, l: s["RETROFIT_SUB"] / (1.0 - s["RETROFIT_SUB"])
        * s["beta_GCFHH"] * (s["GCF_HHHIR"] + _must_electrify(s, l)) * s["P_P"],
    ),
}


def apply(registry: Registry) -> Registry:
    """Add the policy levers to an empirical registry, in place."""
    by_name = {eq.name: eq for eq in registry}
    for name, (_why, func) in POLICY_FORMS.items():
        old = by_name[name]
        registry.replace(Equation(name, old.manual_ref, old.kind, func))
    for name, (ref, kind, _why, func) in ADDED.items():
        registry.add(Equation(name, ref, kind, func))
    return registry
