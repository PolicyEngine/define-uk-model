# Clean-room reimplementation of DEFINE-UK 1.1

A from-scratch Python implementation of DEFINE-UK, built so PolicyEngine can
license and host the model (the upstream R code carries no license and cannot
be vendored or hosted — see README). Same play as
[obr-macroeconomic-model](https://github.com/PolicyEngine/obr-macroeconomic-model):
implement the published equations, validate against independent output.

## Protocol

**Specification sources (the only inputs to the implementation):**

- *DEFINE-UK Model Manual, Version 1.1* (George & Dafermos, April 2026)
  — full equation listing by sector (§3), calibration approach (§4), and
  parameters/initial values (§5).
  <https://define-model.org/wp-content/uploads/2026/04/define_uk_1.1.pdf>
- *"Evaluating climate policy mixes in the UK: an E-SFC approach"* — the
  published scenario results.
- Dafermos, Nikolaidi & Galanis (2017) for framework-level derivations the
  manual references.

**The upstream repository is an output oracle only.** `define_uk.upstream`
and `define_uk.runner` run the unlicensed R code at the pinned commit; its
*numerical outputs* are compared against ours in the oracle tests. Its
*source code is never read to write equations here* — every equation in
`src/define_uk/model/` must carry a `manual_ref` naming the manual section
and equation number it implements. An equation without a manual (or paper)
reference does not get merged.

**Data:** the model is calibrated to ONS Blue Book / UKEA national accounts
(manual §2.2). Input data are fetched from the official sources, not taken
from the upstream repo's `input/` spreadsheets.

## Architecture

```
src/define_uk/model/
  registry.py    # Equation(name, manual_ref, kind, func) + ordered registry
  solver.py      # per-period Gauss–Seidel iteration to SFC convergence
  sectors/       # one module per manual §3 section; equations register here
  calibration.py # manual §5 parameters and initial values (Tables 5–6)
  accounting.py  # §2.2 transactions + balance-sheet matrices and residuals
```

The solver is the standard SFC treatment: within each period, iterate all
registered equations until the maximum relative change falls below
tolerance; stock-flow norms (every flow from somewhere to somewhere, balance
sheets sum) are asserted each period, not assumed.

## Milestones

| # | Slice (manual §) | Gate | Status |
|---|------------------|------|--------|
| 1 | Accounting core: transactions + balance-sheet matrices (§2.2), residual instruments | matrices identically satisfied on initial values (§5) | **PASS** (2026-08-04) — `model/accounting.py` + `model/calibration.py` (§5 Tables 5–6 fully transcribed); all Table 1/2 row and column identities hold on the §5 initial values within the manual's own 4-significant-figure printing precision (`tests/test_accounting.py`). One documented manual inconsistency (Table 6 LENDM_ROW omits the DIVN_ROW term of Eq. (383); overall LENDM tabulated as 5.44 where "should equal 0"): the MFI/RoW transaction columns miss LEND by ∓DIVN_ROW, pinned exactly in the tests. |
| 2 | High-level macro + production (§3.2–3.3) | baseline GDP path vs oracle | Open. Inside 0.2% with the world-demand factor fitted to the run (nominal 0.195%, real 0.068%); outside with the manual's 1.007 (3.40%, 1.32%). Not claimed as met. (2026-12-24) Every equation is transcribed and the gate is a real solve (`tests/test_oracle.py::test_baseline_gdp_path_matches_oracle` for nominal GDP and `test_baseline_real_gdp_path_matches_oracle`). With §3.1/§3.4 held at the oracle, solved GDP is within 0.09% (empirical forms; 0.41% before 2026-11-27) / 0.43% (manual) of it every quarter; the empirical figure is now inside the 2e-3 printing tolerance that closure was measured against, but the gate is the whole-model solve. Solved as a whole model (milestones 3–4 landed) with the 44 oracle-derived forms, baseline nominal GDP is within 0.195% of the oracle in every quarter and real GDP within 0.068% (2026-12-24; 0.297% and 0.562% before the run's generation costs; 1.23% and 1.40% on 2026-11-27, nominal GDP 3.7% with the 25 forms of 2026-11-24, 44% low before them). Milestone 2 asks for 2e-3 on both nominal and real GDP (issue #17). The forms come from the run they are compared with, so this is not a held-out pass, and both figures use the world-demand factor fitted to the run's exogenous column (3.40% nominal and 1.32% real with the printed one). See "Scenario solver" and "Whole model" below. |
| 3 | Sectoral equations (§3.4.1–3.4.7) | full S1 baseline vs oracle within tolerance | **transcribed, not passed** (2026-11-06) — every equation registered and solving. Status 2026-11-24: with the consumption form of Eq. (318) and five equity-revaluation forms found from the cached outputs, the whole-model baseline was within 3.7% of the oracle on GDP and 4.9% on household consumption. Status 2026-11-27: the nine equations then undiagnosed are explained (below); nominal GDP is within 1.23% (real GDP 1.40%) and consumption 1.8%, and with the nine held at the oracle GDP is within 0.5% (`tests/test_full_model.py`). Status 2026-12-24: see milestone 2 for the current GDP gaps. |
| 4 | Ecosystem block (§3.1) | emissions/energy paths vs oracle | **transcribed, not passed** (2026-11-06) — registered and solving inside the whole model. Status 2026-12-24: emissions are within 0.48% of the oracle in every quarter and end 0.26% below it in 2040Q4 (8.75% above before the run's generation costs, 85% before the power-sector parameters were read from the run's own parameter files; pinned in `tests/test_full_model.py`). |
| 5 | Policy scenarios (regulation, green public investment, 1.1 extensions) | scenario deltas vs published figures per `VALIDATION.md` | **not possible as specified**: no v1.1 scenario results are published (VALIDATION.md targets 2–3). Cumulative nominal GDP per pound of GPI is 0.22 (real GDP 3.22) against the oracle's 2.25 (real GDP 2.76) when only the spending moves, which is one point on a curve that is not monotone: per unit of the shock, nominal GDP is about +39 for a very small one, +5 at a quarter, −28 at a half, −11 at three quarters and +20 in full; with the subsidy also removed, as in the oracle's GPI file, it is 1.36 (real GDP 3.91) (-0.08 before the run's generation costs and 0.13 before the lagged mark-up of 2026-12-24, 1.84 before the power-sector forms of 2026-11-27, 1.52 before 2026-11-24); the clean-room price level falls 2.5 times as far by 2040, so this is not a multiplier estimate. The oracle's 2.25 is measured from the policy start (2.30 over the full simulation from 2023; the clean-room shock has no delta before 2027, so the policy window is the like-for-like one). Diagnostic only; nothing served comes from the clean-room model. |

Tolerances are set per-milestone when the first comparison runs, and recorded
in `VALIDATION.md` alongside the replication-gate entries — the oracle
comparison and the published-figure replication are the same standard applied
to two references.

### Consumption and equity forms (2026-11-24)

Six equations joined `model/empirical.py` (25 forms in all at that date), each found
from the cached CSVs alone and pinned in `tests/test_oracle.py::ORACLE_FORMS`:

| Eq. | Manual as printed | Cached run |
|---|---|---|
| (318) CONS_HHP | error correction with a speed ε_CHHP that Table 5 does not give | ln C = α0 + α1 ln C(−1) + α2 ln YD(−1) + α3 ln FA(−1), Table 5's four α_CHHP |
| (184) OTEQL_NFC | DIVP_NFC / (r_IBL_GVT + β_EQLNFC) − EQL_NFC(−1) | discount rate r_IBL_GVT − β_EQLNFC |
| (114) OTEQL_PS | DIVP_PS / (r_IBL_GVT + β_EQLPS) − EQL_PS(−1) | discount rate r_IBL_GVT − β_EQLPS |
| (240) OTEQL_NMFI | DIVP_NMFI / (r_IBL_GVT + β_EQLNMFI) − EQL_NMFI(−1) | the same, floored at zero |
| (344) OTEQA_HH | δ_EQAHH · EQA_HH(−1) | β_dhh · EQA_HH(−1) / (EQL_NMFI(−1) − EQN_RoW(−1)) · OTEQL_NMFI |
| (113) OTEQA_PS | β_dps · EQA_PS(−1) / EQL_NMFI(−1) · OTEQL_NMFI | denominator EQL_NMFI(−1) − EQN_RoW(−1) |

The earlier reading of Eq. (318), α3 as the missing ε_CHHP
(`households.MANUAL_GAPS`), stays in the manual registry because the manual
gives nothing else, but it is not what the cached run does. With these
forms the whole-model baseline is within 3.7% of the oracle on GDP (44%
before). Nine equations were then undiagnosed: GCF_NFCD, SOCB_GVT, CF_NFF,
r_IBA_PSLR, r_IBL_NMFILR, r_IBL_GVTLR, prop_NFF, CR_PS, GCF_PSD.

### The run's own parameters, and six more forms (2026-11-27)

The cached run's parameter files (`Parameters-sorted_*.csv`, outputs of the
run, the same in all 30) print eight values that differ from the manual's
Table 5 and three coefficients Table 5 omits. They are
`empirical.RUN_PARAMETERS`; `calibration.PARAMETERS` stays Table 5. With
them, six printed equations reproduce the cached run within the printing
bound, and a seventh, Eq. (138), does with slopes borrowed from the NFC
equation:

| Eq. | Variable | Run's parameters (Table 5) |
|---|---|---|
| (269) | SOCB_GVT | α_0-2SOCB = 0.0601, 0.5317, 0.1392 (0.05561, 0.5263, 0.151) |
| (17) | CF_NFF | CF_min = 0.6, π_2 = −1.084 (0.5, −1.164) |
| (186) | DEF_NFC | def_max = 0.04664, def_0NFC = 2909 (0.2, 12580) |
| (117) | DEF_PS | def_max = 0.04664, def_0PS = 5737 (0.2, 24820) |
| (96) | GCF_PSD | α_0GCFPS = 0.02129 (not tabulated) |
| (99) | prop_NFF | α_0bNFF = 1.347, α_1bNFF = 10 (not tabulated) |
| (138) | CR_PS | Table 5's α_0CRPS with the NFC slopes α_1-3CRNFC (no power-sector slopes are tabulated or printed) |

Six equations are forms:

| Eq. | Manual as printed | Cached run |
|---|---|---|
| (166) GCF_NFCD | utilisation u at t | u at t−1 |
| (168) beta_nfc | tanh(P_NELEC / P_ELEC) | tanh(P_NELECT / P_ELEC), the tax-inclusive price |
| (6) E_ELECNFF | cap CF_NFF · K_PSNFFR | cap CF_NFF · (K_PSNFFR + K_GVTNFFR) |
| (399) r_IBA_PSLR | no floor or spread tabulated for the power sector | the NFC floor and spread |
| (401) r_IBL_NMFILR | δ_jt undefined | δ_jt = −δ_IBLNMFI |
| (401) r_IBL_GVTLR | δ_jt undefined | δ_jt = −δ_IBLGVT |

Eq. (99) reads two profit rates the manual never defines. In the cached run
r_KNFF = (P_ELEC · E_ELECNFF − COST_PSNFF) / (K_PSNFF + P_P · K_GVTNFFR)
and r_KFF = (P_ELEC · E_ELECFF − COST_PSFF) / K_PSFF, zero once fossil
capital is zero. The empirical registry adds both (`empirical.ADDED_FORMS`);
under the manual as printed they stay exogenous and inert.

Eq. (324), GCF_HHNB, reproduces as printed. It was listed as divergent
because the comparison loader handed second-lag equations the third lag;
`scenario_inputs` had the same error for the first solved quarter. Both are
fixed.

Eq. (372), world demand, is a parameter-precision case. Table 5 and the
run's parameter file print the growth factor as 1.007; the cached ROW_DR
path implies 1.00742 in all 30 files (`empirical.ROW_DG_IMPLIED`). Each
quarter on its own reproduces with either, so the per-equation comparison
could not see it; compounded over 72 quarters, 1.007 leaves world demand
3.0% low. Any other growth parameter printed to 4 s.f. and compounded over
the horizon could hide the same way. The rule for which ones qualify was
committed before any was derived
(`validation/growth_parameter_candidates.json`). One does: world price
growth, Eq. (376), read from the run at 4 s.f. and compounded into the
foreign price level, up to 0.56% off the run's own. Recovered from that
column alone (`define_uk.model.derived`) and measured once, it moves the
nominal GDP gap from 1.232% to 1.260% (real GDP 1.402% both times). It does not explain the residual.

The default solve uses it since 2026-12-24 (`scenario_inputs`). The reason is
its derivation, not its effect:

- it meets the same four conditions as world demand growth, in a rule
  written before it was derived. World demand growth was found first, on
  2026-11-27, so the rule was not a test for that one;
- P_F is the same in all 30 files, so it is an input of the run and not an
  outcome, and P_F / P_F(−1) agrees with the run's own printed growth rate in
  every quarter, to printing;
- the method is the one already used for labour force growth, LF / LF(−1).

There is one difference from world demand, and it does not decide the matter.
World demand grows at one constant rate, so one number has to match 72
printed levels. World price growth varies by quarter, so its 72 ratios
rebuild the printed level by construction. The solved foreign price level is
therefore an input now and tests nothing.

It had first been left out because the GDP gap got slightly worse, which was
the wrong reason. Measured on the current model, printed → derived: nominal
GDP 0.178% → 0.297%, real GDP 0.559% → 0.562%, emissions 8.87% → 8.75%. The
nominal GDP gate of milestone 2 (0.2%) is no longer met. (Superseded the same
day by *The cost of generation* below: 0.195% and 0.068% with the fitted
world-demand factor. Milestone 2 is open.)

With the forms of 2026-11-27 the whole-model baseline was within 1.23% of the
oracle on nominal GDP (worst in 2025Q1), 1.40% on real GDP, and emissions
ended 9.2% high. The milestone 2 row above has the current figures.

### The producer price (2026-12-24)

Eq. (49) prints P_P = (1 + μ) UC(−1). The published run follows
P_P = (1 + μ(−1)) UC(−1): the mark-up is lagged like the unit cost. This is
a divergence between the manual's printed equation and the run, settled on
the run's printed P_P, μ and UC alone and committed before any solve used it
(`tests/test_producer_price.py`):

- it reproduces every simulated quarter of 26 of the 30 files within
  printing, and 84 data quarters (2002–2022) within 0.03%, where the printed
  form misses by up to 3.8%;
- the other four are fossil-fuel ban files. They leave it, and the printed
  form, from 2032Q1, the quarter generation hits capacity. What the run does
  there is not known;
- fourteen other candidates, changing one thing each (cost lag, averaged or
  extrapolated cost, other mark-up timings, first-quarter conditions, tax
  terms, a rebased index), each fail in all 30 files.

It also explains something it was not chosen on. The policy files start from
a different 2022Q4 mark-up (0.1704 against 0.176). With that value and their
α_PP, our model has the run's policy-minus-Baseline differences in real GDP
and prices before 2027. Its nominal GDP difference is larger, +5.4 summed
over 2023–2026 against +4.8.

Measured once, largest gaps, printed → lagged: nominal GDP 1.232% → 0.180%,
real GDP 1.402% → 0.557%, emissions 9.23% → 8.92%. The next section has the
current figures.

### Our own price level (2026-12-24)

The manual calls gas and oil prices and government investment inputs. In the
run each is a fixed real path times the producer price P_P of the same
quarter. The quotient is one number per quarter in all 30 files, which have
17 different price paths; no other price and no lag fits
(`tests/test_own_price_level.py`). A solve that reads the nominal columns is
therefore partly given the run's price level. The empirical registry now
computes them from our own P_P (`empirical.ADDED_FORMS`). This was adopted
because it removes a leak, before the result was known.

| Largest gap | Nominal GDP | Real GDP | Emissions |
|---|---|---|---|
| Our own price level (the model's result) | 0.195% | 0.068% | 0.48% |
| Run's gas price | 0.193% | 0.066% | 0.46% |
| Run's oil price | 0.195% | 0.068% | 0.44% |
| Run's government investment | 0.198% | 0.069% | 0.48% |
| All three from the run | 0.195% | 0.068% | 0.42% |
| Our own prices, for the power subsidy too | 0.195% | 0.068% | 0.48% |

The table is the current model. When the change was
made, before that, the first and fifth rows were 0.178% and 0.180% on nominal
GDP.

When the change was made, our producer price was within 0.30% of the run's at
the headline solve (0.12% now), and reading the run's prices was worth under 0.01 points on either GDP gap. With
the printed world-demand factor it had flattered the emissions gap by 0.7
points (7.05% to 7.77%). An earlier version of
this section held each column at its 2022Q4 value and concluded that the
nominal fit rests on the gas price. That was a stress test, since 2022Q4 is
the gas price peak, and not a measure of the leak. The real paths are still
inputs from the run, the same in all its files.

One gap got worse with §3.1 and §3.4 held at the run: the electricity price,
0.434% to 0.460%.

There is no loop inside the quarter: Eq. (49) sets P_P from last quarter's
costs, so fuel prices move P_P one quarter later. No column with an equation
is read (`test_the_solve_does_not_read_the_runs_outcomes`). The solve still
reads the run's power subsidy and the spending that pays for it, which in the
Baseline carry the run's price level; pricing them with ours leaves the gaps
at 0.195% and 0.068%. They follow P_P only in the files without a power
policy, so the printed values do not settle one form.

### What is still not reproduced

One equation at a time
(`tests/test_oracle.py::DIVERGENT`):

- the green-bond gilt stock of GPI + Green Bonds and the housing retrofit
  subsidy, neither of which has a manual equation (the subsidy and the housing
  rules now have opt-in forms, *The other cached scenarios* below);
- illiquidity, Eq. (136), which at the manual's one depreciation rate does not
  reproduce. A form that does (two rates, last quarter's capital, and the
  subsidy both added to inflows and taken from outflows) is available as an
  opt-in and is not the default (*Illiquidity, Eq. (136), as an opt-in form*
  below);
- in the combined-policy and seven other fossil-ban files the run scraps the
  fossil stock to zero in 2032Q1. The model does this only where it is told
  a ban binds (`FF_BAN`).

### The cost of generation (2026-12-24)

Eqs. (78) and (79) split the power sector's operating cost by last quarter's
share of non-fossil **generation**, and charge each technology for the wear of
its **own** capital. The run does this in its 2022Q4 data row and stops in
2023Q1, its first solved quarter. From then on:

| | Share of operating cost | Depreciation |
|---|---|---|
| Non-fossil, manual | non-fossil share of generation | constant rate × non-fossil capital |
| Non-fossil, run | non-fossil share of **capital** | constant rate × non-fossil capital |
| Fossil, manual | fossil share of generation | the same rate × fossil capital |
| Fossil, run | **non-fossil** share of capital | fossil rate × **non-fossil** capital |

In the fossil row, fossil plant is charged for the other technology's share
and the other technology's capital. Under the manual, the two costs equal total generation cost plus depreciation. In the historical data they do, within 0.06%. From the first simulated quarter they do not: net of depreciation their sum is 0.90 of the total in 2023Q1 and 2.15 times it by 2040Q4 in the Baseline. This looks like an error in the run, but we have not confirmed that with the authors. We reproduce it and do not endorse it.

| Baseline, sum of the two costs over COST_PS | 2020Q1 | 2022Q4 | 2023Q1 | 2027Q1 | 2032Q1 | 2037Q1 | 2039Q1 | 2040Q4 |
|---|---|---|---|---|---|---|---|---|
| Net of depreciation | 1.00 | 1.00 | 0.90 | 1.02 | 1.28 | 1.70 | 2.18 | 2.15 |
| Gross | 1.08 | 1.04 | 0.97 | 1.12 | 1.41 | 1.91 | 2.47 | 2.37 |

Depreciation is each technology's own rate on its own capital. The manual's
rule holds by construction: in Eqs. (78) and (79) the two shares sum to one,
the two indirect taxes to the sector's, and fuel and other inputs to IC_PPS
(Eq. (151)), while Eq. (75) has no depreciation. The data hold to it in every
quarter from 1998Q2 to 2022Q4. In the simulation the shares no longer sum to
one.

It matters for policy: it makes fossil plant look ever more costly as non-fossil capital
grows, which pushes all new investment to non-fossil by 2040. With Eqs.
(78)-(79) as printed the split ends at 0.81 and emissions end 9.1% above the
run. The
manual registry keeps both equations as printed.

The fossil rate itself is 0.01227 × 0.3083 / u_FF(−1), both numbers from
Table 6: plant that runs half as much wears out twice as fast. Table 5's
exp_KPSFF and T_KPSFFoffset appear in neither form.

*How it was settled.* From printed columns alone, with no fitted number and
no outcome of the run read by the solve, and committed (`92461d1`) before any
solve. A wiring error was fixed after the first measurement (`04f5538`): the
forms read the government's non-fossil capital from a column nothing here
solves, so it stayed at zero under green public investment. They now use the
solved real stock times the price level, which fits the same quarters. The
Baseline has no such capital and did not change. Both cost forms hold in 2,157 of 2,160 quarters of the 30 files, 17 distinct
paths. Ten rivals, the manual's shares and capital among them, each fail in
all 30. Four limits on that:

- the forms were found before the acceptance conditions were written. The
  search ran on four files (`gvt_investment` Baseline and GPI + Green Bonds,
  `housing_regulation` Housing Regulation, and `power_sector_regulation`
  Power Sector Subsidy, mutual trust), and columns of three more had been
  printed and looked at (Fossil Fuel Ban with mutual trust and without forward
  guidance, and Both Regulations + Subsidies with mutual trust). That is 7 of
  the 17 paths, so 10 were out of sample;
- the direction was known beforehand, because holding the run's fossil cost
  had already closed the emissions gap. Committing first protects against
  tuning the form, not against knowing that it would help;
- the first condition asked for every quarter, and it is not met as written.
  The three failures (2035Q3 and 2036Q1 without forward guidance, 2033Q1 with
  unexpected enforcement, all Fossil Fuel Ban) are the only quarters in the 30
  files where the run also breaks its own GDP and power output identities.
  They were set aside after the test, before any solve;
- government non-fossil capital was added after the form without it failed in
  GPI + Green Bonds, the only file that has any.

*Measured.* Largest Baseline gaps, before and after, by part:

| | Nominal GDP | Real GDP | Emissions |
|---|---|---|---|
| Before | 0.297% | 0.562% | 8.75% |
| Fossil depreciation rate only | 0.304% | 0.569% | 9.11% |
| Generation costs only | 0.187% | 0.118% | 1.18% |
| Both (the model's result) | 0.195% | 0.068% | 0.48% |

Of 428 variables that can be compared, 379 end closer to the run and 23
further away. One of the 23 is the fossil depreciation rate, which was not
solved before and is now up to 5.0% off (2037Q3; fossil utilisation, which
sets it, up to 4.8%, 2037Q2). For the count and the figures that follow, a gap
is measured against the column's largest value. The largest of the others are net
interest paid by the rest of the world (0.41% to 0.56%) and the net worth of
banks (0.12% to 0.26%). Other
things that got worse are in VALIDATION.md.

Milestone 2 (issue #17): open. Inside 0.2% with the world-demand factor fitted to the run (nominal 0.195%, real 0.068%); outside with the manual's 1.007 (3.40%, 1.32%). Not claimed as met. This is an internal check
against the run the forms come from, not a held-out pass, and the nominal
margin is 0.005 points.

### What separates our investment response from the run's (2026-12-24)

This is our model's estimate and is not validated. It explains a difference
between two models. The published multiplier stays 2.25, and no figure below
replaces it.

Both columns of money are policy minus baseline, summed over 2027Q1-2040Q4,
for the same £91.2bn of green public investment. Our policy
solve changes the spending and nothing else. The run's policy file differs
from its Baseline file in more than that, so the differences are put into
our solves one at a time. The steps are close to additive (third table); two
orders are shown.

| Order 1: each row adds one step | Nominal GDP per pound | Nominal GDP, £bn | Real GDP, £bn | Price level, 2040Q4 |
|---|---|---|---|---|
| Our solve as it stands | 0.22 | +19.8 | +293.8 | -0.81% |
| + α_PP at the policy file's 0.2762 (Baseline file 0.2748, issue #20) | 2.21 | +202.0 | +225.9 | -0.24% |
| + 2022Q4 mark-up at the policy file's 0.1704 (Baseline file 0.176) | 1.75 | +159.7 | +220.3 | -0.30% |
| + Power sector subsidy as in the policy file | 2.89 | +263.6 | +283.1 | -0.26% |
| + The run's own investment split in both solves (diagnosis only) | 2.89 | +263.6 | +283.4 | -0.27% |
| Cached run | 2.25 | +205.1 | +252.2 | -0.33% |

| Order 2: the reverse | Nominal GDP per pound | Nominal GDP, £bn | Real GDP, £bn | Price level, 2040Q4 |
|---|---|---|---|---|
| Our solve as it stands | 0.22 | +19.8 | +293.8 | -0.81% |
| + The run's own investment split in both solves (diagnosis only) | 0.22 | +19.7 | +294.0 | -0.81% |
| + Power sector subsidy as in the policy file | 1.36 | +124.0 | +357.3 | -0.78% |
| + 2022Q4 mark-up at the policy file's 0.1704 (Baseline file 0.176) | 0.87 | +79.0 | +350.8 | -0.84% |
| + α_PP at the policy file's 0.2762 (Baseline file 0.2748, issue #20) | 2.89 | +263.6 | +283.4 | -0.27% |
| Cached run | 2.25 | +205.1 | +252.2 | -0.33% |

| What each step adds, over every order | Nominal GDP, £bn | Real GDP, £bn |
|---|---|---|
| α_PP at the policy file's 0.2762 (Baseline file 0.2748, issue #20) | +181.8 to +184.9 | -68.4 to -67.0 |
| 2022Q4 mark-up at the policy file's 0.1704 (Baseline file 0.176) | -45.1 to -42.3 | -6.5 to -5.5 |
| Power sector subsidy as in the policy file | +103.9 to +104.3 | +62.8 to +63.3 |
| The run's own investment split in both solves (diagnosis only) | -0.1 to +0.0 | +0.2 to +0.3 |

- The first row is one point on a curve that is not monotone: per unit of the shock, nominal GDP is about +39 for a very small one, +5 at a quarter, −28 at a half, −11 at three quarters and +20 in full. It changes sign twice. The ceiling on non-fossil
  generation, with government capital counted in it, is the cause: with Eq.
  (6) as printed the response stays between +300 and +312 for every positive
  size. The fossil depreciation rate moves the curve, by up to 19 per unit,
  but with it held at our Baseline's path the signs still change.
- α_PP and the starting mark-up are differences between the run's two files
  that are not the policy. The α_PP step is additive: with no policy at all
  it gives +183.9 on nominal GDP and -66.4 on real GDP over 2027-2040.
- Our solve overstates that effect where the run shows it, over 2027-2031
  (last table): on nominal GDP by 57% to 71% with α_PP alone and 5% to 14% with the
  mark-up too, which the run's files also carry. On real GDP it is within 7%.
  After 2031 the files cannot check it, and 85% of the step falls there. So
  how much of the run's 2.25 comes from α_PP is not established.
- The policy replaces the Baseline's subsidy with public investment. In this
  file the subsidy is zero in every quarter, so the step removes it. In other
  policy files the same column is an outcome of the run.
- The investment split is an outcome of the run. Reading it is a diagnosis
  and never part of a model result. It adds nothing now: our split follows
  the run's since the generation costs changed (the section above). Before that
  it added about 15 to nominal and took 87 from real GDP. With the run's
  electricity price read in both solves in its place, the end point is
  2.88 per pound of nominal GDP and +294.2 on real GDP.
- With all four steps in, our solve does not match the run: nominal GDP is
  +58.5 away and real GDP +31.2. That remainder is not explained,
  and it is larger than before the generation costs changed (+38.5 and +9.8).

| No policy, 2027Q1-2031Q4 | Nominal GDP, £bn | Real GDP, £bn |
|---|---|---|
| Ours, α_PP alone | +26.9 | -24.8 |
| Ours, α_PP and the starting mark-up | +17.9 | -25.5 |
| Run, fossil fuel ban that starts in 2032 | +15.7 | -24.1 |
| Run, housing regulation (an active policy) | +17.1 | -26.7 |

Every combination is in `validation/multiplier_breakdown.json`, written by
`scripts/multiplier_breakdown.py` (`--check` with a cached run).

### The other cached scenarios (2026-12-25)

Until now the model had been solved for the Baseline and for green public
investment only. It now solves all 17 distinct cached paths, with the
stock-flow check holding in each. This compares the model with the run its
forms were found from. It is an internal check: not validation, not an
estimate of any policy, and not served. Milestone 2 stays open.

**Result.** The model follows the run in the Baseline and 11 policy scenarios:
within 0.34% on nominal GDP, 0.27% on real GDP and 0.65% on emissions, with
the world-demand factor fitted to the run. With the manual's 1.007 the limits
are 3.46%, 1.36% and 1.74%. In the five scenarios marked † the run reaches its
generating capacity, which the model cannot reproduce. Four of them are
missed; in the fifth, unexpected enforcement with the subsidy, the shortage is
brief and GDP stays within 0.24%.

Largest gap in any quarter, 2023Q1-2040Q4, fitted (1.00742) / printed (1.007):

| Scenario | Nominal GDP | Real GDP | Emissions |
|---|---|---|---|
| Baseline | 0.20% / 3.40% | 0.07% / 1.32% | 0.48% / 1.19% |
| GPI + Green Bonds | 0.33% / 3.33% | 0.27% / 1.28% | 0.15% / 0.76% |
| Green Power Subsidy | 0.20% / 3.38% | 0.08% / 1.34% | 0.08% / 0.82% |
| Housing Regulation + Subsidy | 0.20% / 3.45% | 0.08% / 1.30% | 0.65% / 1.73% |
| Housing Regulation | 0.22% / 3.39% | 0.08% / 1.32% | 0.50% / 1.31% |
| Both Regulations + Subsidies | 0.25% / 3.41% | 0.21% / 1.36% | 0.43% / 1.08% |
| Fossil Fuel Ban + Subsidy | 0.26% / 3.39% | 0.20% / 1.33% | 0.38% / 0.84% |
| Fossil Fuel Ban + Subsidy, false confidence | 0.24% / 3.41% | 0.20% / 1.34% | 0.38% / 0.84% |
| Fossil Fuel Ban, false confidence | 0.30% / 3.42% | 0.23% / 1.33% | 0.23% / 0.80% |
| Power Sector Subsidy, false confidence | 0.18% / 3.42% | 0.08% / 1.35% | 0.55% / 1.08% |
| Fossil Fuel Ban + Subsidy, poor credibility | 0.20% / 3.40% | 0.08% / 1.33% | 0.50% / 0.90% |
| Fossil Fuel Ban, poor credibility | 0.23% / 3.40% | 0.08% / 1.32% | 0.31% / 0.86% |
| Fossil Fuel Ban, mutual trust † | 0.48% / 3.86% | 1.10% / 1.45% | 1.48% / 1.80% |
| Fossil Fuel Ban, no forward guidance † | 26.08% / 28.73% | 26.55% / 25.66% | 18.68% / 19.28% |
| Fossil Fuel Ban + Subsidy, no forward guidance † | 3.33% / 6.80% | 6.55% / 6.01% | 5.42% / 5.89% |
| Fossil Fuel Ban, unexpected enforcement † | 3.22% / 6.69% | 7.33% / 6.76% | 4.98% / 4.80% |
| Fossil Fuel Ban + Subsidy, unexpected enforcement † | 0.19% / 3.51% | 0.23% / 1.36% | 0.53% / 0.94% |

Sum of the policy effect over 2027Q1-2040Q4, ours fitted / ours printed / run:

| Scenario minus Baseline | Nominal GDP, £bn | Real GDP, £bn | Emissions, MtCO2e |
|---|---|---|---|
| GPI + Green Bonds | +263.1 / +269.1 / +205.1 | +283.0 / +287.3 / +252.2 | -568.0 / -562.9 / -580.1 |
| Green Power Subsidy | -253.7 / -255.0 / -252.9 | -63.1 / -65.7 / -47.3 | -521.3 / -519.5 / -531.5 |
| Housing Regulation + Subsidy | +278.1 / +257.9 / +271.1 | -154.5 / -154.3 / -149.9 | -427.1 / -426.4 / -426.1 |
| Housing Regulation | +194.1 / +182.0 / +186.4 | -108.1 / -107.3 / -104.2 | -216.5 / -216.5 / -216.6 |
| Both Regulations + Subsidies | -93.3 / -113.9 / -115.8 | -79.0 / -85.0 / -83.0 | -961.8 / -957.3 / -967.8 |
| Fossil Fuel Ban + Subsidy | -251.4 / -250.8 / -267.4 | -61.8 / -63.0 / -63.1 | -511.9 / -508.1 / -517.7 |
| Fossil Fuel Ban + Subsidy, false confidence | -261.3 / -261.2 / -279.4 | -70.0 / -71.3 / -74.6 | -511.9 / -508.1 / -517.8 |
| Fossil Fuel Ban, false confidence | -166.8 / -164.4 / -197.0 | -54.2 / -54.0 / -68.1 | -409.7 / -403.9 / -416.9 |
| Power Sector Subsidy, false confidence | -53.2 / -57.0 / -54.3 | -50.2 / -50.4 / -42.4 | -281.0 / -280.9 / -283.5 |
| Fossil Fuel Ban + Subsidy, poor credibility | -144.2 / -145.7 / -151.9 | -49.8 / -50.4 / -45.5 | -393.6 / -391.7 / -397.9 |
| Fossil Fuel Ban, poor credibility | +3.7 / +3.5 / -11.7 | -44.0 / -42.8 / -45.1 | -213.6 / -210.1 / -217.8 |
| Fossil Fuel Ban, mutual trust † | -163.7 / -162.5 / -7.5 | -51.8 / -52.3 / -61.8 | -409.8 / -403.9 / -398.5 |
| Fossil Fuel Ban, no forward guidance † | +30.4 / +24.8 / +8853.2 | -71.2 / -71.3 / -4144.2 | -113.3 / -111.4 / -121.3 |
| Fossil Fuel Ban + Subsidy, no forward guidance † | -114.5 / -120.0 / +1142.4 | -85.2 / -86.6 / -359.8 | -300.0 / -299.3 / -243.7 |
| Fossil Fuel Ban, unexpected enforcement † | -19.6 / -22.7 / +1159.1 | -58.3 / -58.3 / -409.1 | -212.7 / -209.4 / -183.4 |
| Fossil Fuel Ban + Subsidy, unexpected enforcement † | -151.9 / -153.7 / -127.5 | -66.6 / -67.4 / -59.3 | -378.4 / -376.5 / -381.6 |

Small sums hide large relative misses. The model overstates green public
investment by 28% on nominal GDP and 12% on real GDP. Under the ban with poor
credibility nominal GDP has the wrong sign (+3.7 against -11.7).
Other large relative misses: Green Power Subsidy +33% (real GDP),
the ban with false confidence -15% (nominal) and -21% (real), Both
Regulations + Subsidies -19% (nominal), Power Sector Subsidy with false confidence
+18% (real), and the ban with subsidy and poor credibility +10% (real).
Each file's own alpha_PP is
used, so every effect also carries issue #20, in the run and in ours. No
figure here replaces the published 2.25.

**What each solve is given.** The scenario's 2022Q4 row, its printed levers,
and two columns that differ from the Baseline: SUBS_PS and SPEND_GVTPS. In
the files with a power policy the subsidy is partly an outcome of the run, so
those solves are given part of the answer. The housing subsidy is computed.

**What was added** (`model/policy.py`; neither registry reads it):

| Policy | In the manual | Added |
|---|---|---|
| Announced ban | Eqs. (88)-(89); credibility, horizon and discount factor not tabulated | the run's printed CRED, H_PS = 80, delta_PS = 0.9659 and ban date |
| Ban in force | "can directly depreciate the capital stock" (section 1), no equation | fossil capital to zero when FF_CAP_BAN binds and GVT_CRED = 1 |
| Housing subsidy | lowers the costs in Eqs. (362)-(363), enters Eq. (281); no formula | rate 0.4 on chosen retrofits, paid by the government to households |
| Housing regulation | **no equation** | HSELL = 1.2% a quarter of inefficient homes must be retrofitted from 2028Q2, and of efficient non-electric homes electrified from 2032Q2 |
| Unexpected enforcement | **no equation** | 5% spare capacity (ELEC_BUFFER) |

Every number is printed by the run or in Tables 5 and 6; none is fitted. Each
form holds within printing in every quarter of the 17 paths. They were found
by looking at those same files, so that is a description of the run, not a
test on new data. They were committed (`6ad90ea`) before the
measurement was committed, and are unchanged since. Without any levers the
Baseline and the 11 scenarios are already within 1.10% on nominal GDP and
0.51% on real GDP, so the close GDP levels are mostly the Baseline fit.
Emissions are where the levers show: without them the gap is up to 38%
(`fitted_without_policy_levers`).

The LENDM_GVT correction (Eq. (281), SUBS_HH added) is not a lever. It is in
the adopted registry, and inert for everything published, because SUBS_HH is
zero in the Baseline and in green public investment.

**Where it misses, and why.**

- **A capacity shortage (†).** When the ban scraps fossil plant in 2032Q1,
  these five runs reach generating capacity. The run then raises the
  electricity price (P_ELEC, Eq. (84)), cuts production's electricity use
  (E_ELECP, Eq. (8)) and moves it to other energy (E_NELEC, Eq. (10)), lowers
  the output ceiling (GDP_RMAX, Eq. (38)) and raises the producer price (P_P,
  Eq. (49)). The manual has one sentence on this (footnote 22), and the model
  has no form for it. Reading those five from the run brings four of the five
  within 0.3% on both GDP measures. The fifth, the ban alone without forward
  guidance, stays 1.2% out; there the run breaks its own accounting in 2035Q3
  and 2036Q1.
- **Illiquidity, Eq. (136).** Most of the rest. It does not reproduce in any
  scenario at the manual's one depreciation rate. Read from the run, real GDP is
  within 0.08% and emissions within 0.14% in the 11 scenarios and the
  Baseline, and the green public investment effect falls from +263.1 to
  +217.7 nominal, against +205.1. That accounts for most of the remainder
  *What separates our investment response from the run's* calls unexplained.
- **Green bonds.** The gilt stock of GPI + Green Bonds has no equation. Read
  from the run it moves that effect by about 10.
- **World demand.** The manual's 1.007 moves levels by up to 3.5%. It moves
  effects much less.

Figures: `validation/cleanroom_scenarios.json`, written by
`scripts/measure_policy_scenarios.py` (`--check` with a cached run).

### Illiquidity, Eq. (136), as an opt-in form (2026-12-25)

`model/illiquidity.py` holds a form of Eq. (136) that reproduces the run.
**The printed equation is still the default.** Nothing above changes, and
adopting the form is a separate decision. This is an internal check.

**The form.** Three things differ from the manual: fossil capital depreciates
at its own rate, both stocks are last quarter's, and the power subsidy is
taken from outflows as well as added to inflows. The first two are what Eqs.
(127) and (137) already do. On the third, power investment in the run already
contains the subsidy, so the outflow is investment net of it. The manual's
text mentions only the inflow side. No number is fitted.

**Why it was left out on 24 December.** It turned up while we worked on the
generation costs, with no rivals set out for it beforehand. It had not
failed. That reason still holds in substance: the rivals and the pass condition
are now written down (`894449f`), but only after all of them had been scored.
This is why the form is an opt-in.

**There is no held-out file.** On 24 December the form and its rivals were
scored on all 30 cached files, so the plan to keep some unseen came too late.
What can be said is less:

- Two files are enough to pick it. On the Baseline and Green Power Subsidy it
  misses no quarter. Each of the nine rivals tried on 24 December misses at
  least 56 of 72 in both.
- Every part is needed. With this quarter's capital it misses 3 and 18
  quarters, with one depreciation rate 59 and 67. These two were added after
  the main check.
- On the other 15 paths it misses three quarters, the ones where the run
  breaks its own accounting. This repeats 24 December and is not new evidence.
- The whole-model solve had not been run before, but it is a consistency
  check, not a passed prediction. Solves that read illiquidity from the run
  give green public investment +217.7 nominal and +249.4 real, and a form that
  matches that column should land close. It gives +217.5 and +249.2, so the
  solve is stable with the form in it.

**Levels.** Largest gap to the run over 2023Q1-2040Q4, printed equation →
form, at the fitted world-demand factor / at the manual's 1.007. † marks a
capacity shortage.

| Scenario | Nominal GDP | Real GDP | Emissions |
|---|---|---|---|
| Baseline | 0.20% → 0.19% / 3.40% → 3.40% | 0.07% → 0.06% / 1.32% → 1.33% | 0.48% → 0.09% / 1.19% → 0.90% |
| GPI + Green Bonds | 0.33% → 0.23% / 3.33% → 3.35% | 0.27% → 0.07% / 1.28% → 1.31% | 0.15% → 0.08% / 0.76% → 0.78% |
| Green Power Subsidy | 0.20% → 0.21% / 3.38% → 3.37% | 0.08% → 0.07% / 1.34% → 1.33% | 0.08% → 0.08% / 0.82% → 0.82% |
| Housing Regulation + Subsidy | 0.20% → 0.21% / 3.45% → 3.45% | 0.08% → 0.07% / 1.30% → 1.32% | 0.65% → 0.14% / 1.73% → 1.21% |
| Housing Regulation | 0.22% → 0.21% / 3.39% → 3.39% | 0.08% → 0.07% / 1.32% → 1.33% | 0.50% → 0.11% / 1.31% → 1.07% |
| Both Regulations + Subsidies | 0.25% → 0.22% / 3.41% → 3.40% | 0.21% → 0.07% / 1.36% → 1.36% | 0.43% → 0.08% / 1.08% → 1.02% |
| Fossil Fuel Ban + Subsidy | 0.26% → 0.22% / 3.39% → 3.38% | 0.20% → 0.07% / 1.33% → 1.33% | 0.38% → 0.08% / 0.84% → 0.79% |
| Fossil Fuel Ban + Subsidy, false confidence | 0.24% → 0.19% / 3.41% → 3.40% | 0.20% → 0.07% / 1.34% → 1.34% | 0.38% → 0.08% / 0.84% → 0.79% |
| Fossil Fuel Ban, false confidence | 0.30% → 0.20% / 3.42% → 3.42% | 0.23% → 0.07% / 1.33% → 1.34% | 0.23% → 0.08% / 0.80% → 0.78% |
| Power Sector Subsidy, false confidence | 0.18% → 0.20% / 3.42% → 3.39% | 0.08% → 0.07% / 1.35% → 1.33% | 0.55% → 0.08% / 1.08% → 0.86% |
| Fossil Fuel Ban, mutual trust † | 0.48% → 0.47% / 3.86% → 3.85% | 1.10% → 1.01% / 1.45% → 1.44% | 1.48% → 1.41% / 1.80% → 1.72% |
| Fossil Fuel Ban + Subsidy, no forward guidance † | 3.33% → 3.32% / 6.80% → 6.78% | 6.55% → 6.55% / 6.01% → 6.01% | 5.42% → 5.24% / 5.89% → 5.71% |
| Fossil Fuel Ban, no forward guidance † | 26.08% → 26.07% / 28.73% → 28.72% | 26.55% → 26.53% / 25.66% → 25.64% | 18.68% → 18.59% / 19.28% → 19.19% |
| Fossil Fuel Ban + Subsidy, poor credibility | 0.20% → 0.21% / 3.40% → 3.39% | 0.08% → 0.07% / 1.33% → 1.33% | 0.50% → 0.08% / 0.90% → 0.81% |
| Fossil Fuel Ban, poor credibility | 0.23% → 0.21% / 3.40% → 3.39% | 0.08% → 0.07% / 1.32% → 1.33% | 0.31% → 0.08% / 0.86% → 0.80% |
| Fossil Fuel Ban + Subsidy, unexpected enforcement † | 0.19% → 0.19% / 3.51% → 3.49% | 0.23% → 0.21% / 1.36% → 1.35% | 0.53% → 0.28% / 0.94% → 0.88% |
| Fossil Fuel Ban, unexpected enforcement † | 3.22% → 3.20% / 6.69% → 6.67% | 7.33% → 7.33% / 6.76% → 6.76% | 4.98% → 5.21% / 4.80% → 4.93% |

**Policy effects.** Sum over 2027Q1-2040Q4, printed equation → form, fitted /
manual's 1.007 / run:

| Scenario minus Baseline | Nominal GDP, £bn | Real GDP, £bn | Emissions, MtCO2e |
|---|---|---|---|
| GPI + Green Bonds | +263.1 → +217.5 / +269.1 → +222.9 / +205.1 | +283.0 → +249.2 / +287.3 → +253.1 / +252.2 | -568.0 → -579.0 / -562.9 → -574.3 / -580.1 |
| Green Power Subsidy | -253.7 → -244.2 / -255.0 → -244.4 / -252.9 | -63.1 → -50.5 / -65.7 → -52.7 / -47.3 | -521.3 → -529.9 / -519.5 → -528.4 / -531.5 |
| Housing Regulation + Subsidy | +278.1 → +281.2 / +257.9 → +261.0 / +271.1 | -154.5 → -153.3 / -154.3 → -153.2 / -149.9 | -427.1 → -426.6 / -426.4 → -425.8 / -426.1 |
| Housing Regulation | +194.1 → +195.0 / +182.0 → +182.9 / +186.4 | -108.1 → -107.4 / -107.3 → -106.6 / -104.2 | -216.5 → -216.8 / -216.5 → -216.8 / -216.6 |
| Both Regulations + Subsidies | -93.3 → -104.2 / -113.9 → -123.6 / -115.8 | -79.0 → -86.1 / -85.0 → -91.7 / -83.0 | -961.8 → -966.4 / -957.3 → -962.0 / -967.8 |
| Fossil Fuel Ban + Subsidy | -251.4 → -257.9 / -250.8 → -256.8 / -267.4 | -61.8 → -66.1 / -63.0 → -67.1 / -63.1 | -511.9 → -516.4 / -508.1 → -512.6 / -517.7 |
| Fossil Fuel Ban + Subsidy, false confidence | -261.3 → -271.9 / -261.2 → -271.7 / -279.4 | -70.0 → -77.7 / -71.3 → -79.0 / -74.6 | -511.9 → -516.4 / -508.1 → -512.7 / -517.8 |
| Fossil Fuel Ban, false confidence | -166.8 → -191.0 / -164.4 → -189.0 / -197.0 | -54.2 → -71.6 / -54.0 → -71.7 / -68.1 | -409.7 → -416.1 / -403.9 → -410.2 / -416.9 |
| Power Sector Subsidy, false confidence | -53.2 → -46.8 / -57.0 → -50.0 / -54.3 | -50.2 → -45.7 / -50.4 → -45.5 / -42.4 | -281.0 → -282.5 / -280.9 → -282.8 / -283.5 |
| Fossil Fuel Ban, mutual trust † | -163.7 → -167.2 / -162.5 → -164.6 / -7.5 | -51.8 → -51.5 / -52.3 → -51.4 / -61.8 | -409.8 → -416.0 / -403.9 → -410.1 / -398.5 |
| Fossil Fuel Ban + Subsidy, no forward guidance † | -114.5 → -105.5 / -120.0 → -110.9 / +1142.4 | -85.2 → -76.3 / -86.6 → -77.6 / -359.8 | -300.0 → -304.2 / -299.3 → -303.6 / -243.7 |
| Fossil Fuel Ban, no forward guidance † | +30.4 → +36.3 / +24.8 → +31.1 / +8853.2 | -71.2 → -65.1 / -71.3 → -64.9 / -4144.2 | -113.3 → -116.0 / -111.4 → -114.1 / -121.3 |
| Fossil Fuel Ban + Subsidy, poor credibility | -144.2 → -143.3 / -145.7 → -144.7 / -151.9 | -49.8 → -48.8 / -50.4 → -49.4 / -45.5 | -393.6 → -396.6 / -391.7 → -394.7 / -397.9 |
| Fossil Fuel Ban, poor credibility | +3.7 → -4.6 / +3.5 → -4.8 / -11.7 | -44.0 → -48.5 / -42.8 → -47.4 / -45.1 | -213.6 → -217.5 / -210.1 → -213.9 / -217.8 |
| Fossil Fuel Ban + Subsidy, unexpected enforcement † | -151.9 → -142.9 / -153.7 → -144.7 / -127.5 | -66.6 → -58.2 / -67.4 → -58.9 / -59.3 | -378.4 → -381.9 / -376.5 → -380.2 / -381.6 |
| Fossil Fuel Ban, unexpected enforcement † | -19.6 → -13.8 / -22.7 → -16.1 / +1159.1 | -58.3 → -52.7 / -58.3 → -52.3 / -409.1 | -212.7 → -215.3 / -209.4 → -212.1 / -183.4 |

**Better.** With the fitted factor, the largest gap in the Baseline and the 11
scenarios without a shortage falls from 0.33% to 0.23% on nominal GDP, 0.27%
to 0.07% on real GDP and 0.65% to 0.14% on emissions. Across the 11, the
absolute misses in the effects add up to 98 instead of 184 (nominal), 36
instead of 92 (real) and 11 instead of 60 MtCO2e. Green public investment is
overstated by 6% on nominal GDP instead of 28%, and is 1% below the run on
real GDP instead of 12% above. The ban with poor credibility now has the
run's sign.

**Worse.** With the fitted factor:

- The nominal effect moves away from the run in five of the 11: Green Power
  Subsidy (0.8 out before, 8.7 now), Power Sector Subsidy (1.1, 7.5), Housing
  Regulation + Subsidy (7.0, 10.1), Housing Regulation (7.7, 8.6) and the ban
  with subsidy and poor credibility (7.7, 8.6). In all five the real effect
  moves closer (Green Power Subsidy 15.8 out before, 3.2 now). It moves away in
  two: the ban with subsidy (1.3, 3.0) and the ban with poor credibility (1.1,
  3.4). Emissions move away in one, Housing Regulation (0.1, 0.3).
- The nominal GDP level gap grows in five scenarios, by at most 0.03 points.
- The shortage scenarios barely move on GDP, and some of their effects get
  worse. Emissions under the ban with unexpected enforcement go from 4.98% to
  5.21% out.

At 1.007 the real GDP level gap also grows in seven paths, the Baseline
included, and the nominal GDP and emissions gaps grow in green public
investment, all by at most 0.03 points. Outside a shortage, the effect that
worsens most there is Both Regulations + Subsidies (nominal 1.9 out before, 7.8 now; real
2.0, 8.7).

### Whole model (2026-11-06, round 4)

§3.1 (Eqs. (1)-(20)) and §3.4.1-§3.4.7 (Eqs. (159)-(401)) are implemented from
the manual (pp. 9-13, 28-48), so every printed equation is in the registry
(420 registrations; §3.4.7's sector-indexed Eqs. (398)-(401) carry a tag,
`§3.4.7 eq. (398)[NFC]`). The reference path supplies only start-quarter lags
and exogenous inputs. Each module's `MANUAL_GAPS` lists what the manual does
not define (GOS_P, r_BOEQ, beta_dnfc, spr_psa/minr_ps, delta_rlhh, delta_jt,
epsilon_CHHP, GCF_HHHIS, TREND_betaHH_t, GCF_GVTNFFR).

Stock-flow closure is the redundant equation Σ_s LEND_s = 0, with MFIs as the
residual sector (Eqs. (211), (213), (214), (216)). As printed it fails in the
dividend row: Eqs. (93), (163), (313) give each holder β_j × its equity share
of DIVP_NMFI with β's that do not sum to one, and Eq. (221) omits the RoW.
The oracle's forms (DIVR_NFC residual, DIVR_HH over EQL_NMFI − EQN_RoW,
DIVR_NMFI net of DIVN_RoW), with Eq. (281) SUBS_GVT = SPEND_GVTPS + SUBS_HH, close it
to machine precision in every solved quarter (`forms="empirical"`). See
VALIDATION.md for the baseline and shock results.

The CSV alias map (`scenario.CSV_ALIASES`) was incomplete before this round:
inputs spelt differently in the CSVs (r_IBA_PS, r_IBL_PS, r_IBL_GVT,
OTEQL_NMFI, WS, ...) sat at Table 6 in every round-3 solved quarter.

### Scenario solver (2026-11-06, round 3)

`model/scenario.py::solve_path` solves the registry quarter by quarter
(Gauss–Seidel per quarter via `solver.solve_period`, relative tolerance
1e-10, 2,000-sweep cap; `ConvergenceError` names the quarter; a non-finite
value raises — before this round a NaN compared false and "converged").
(Superseded 2026-11-06 round 4, see *Whole model* below; the round-3 tests keep this closure by holding §3.1/§3.4 explicitly.) Closure is **block-exogenous**: everything the registry does not determine
(§3.1, §3.4.1–§3.4.7) is read from a reference path (a cached oracle CSV),
so a shock moves only §3.2–§3.3.3. `build_registry(forms="empirical")`
swaps in the 12 oracle-derived forms of `model/empirical.py`; the default
is the manual as printed. Inputs the CSVs do not print are recovered as
documented in `scenario.scenario_inputs` (g_LFOBR from LF by inverting Eq.
(39); policy switches at `power.POLICY_DEFAULTS`).

Why the baseline solve does not reproduce, equation by equation:
- Eq. (96) intercept α_0GCFPS not in Table 5 (defaulted 0): solved GCF_PSD
  misses by >100% from 2023Q3 and the power-sector finance block (YD_PS,
  RP_PS, DSR_PS, LEND_PS, FNW_PS) follows. Exogenising prop_NFF, CR_PS and
  DEF_PS at the oracle does not fix it.
- Price level 1.2% low from 2023Q1 (P, GO_P): Eq. (49) marks up last
  quarter's UC. Corrected 2026-12-24: the CSVs do print `UC`, and the solve
  starts from the run's own 2022Q4 value, not from Table 6. The miss is in
  Eq. (49) itself: the run lags the mark-up (*The producer price* above).
- Manual Eq. (84): the solved P_ELEC ends 110% above the oracle (the
  empirical form keeps it within 0.4%).
- Eq. (139): every Baseline file uses α_PP = 0.2748, every policy file
  Table 5's 0.2762; baseline solves override it.
- Σ sectoral LEND in the solve is up to 8.5 (empirical) / 48 (manual)
  against 0.05 in the oracle: it is exactly the LEND_PS divergence, since
  every other sector is held at the oracle. Stock-flow consistency of a
  solve waits on §3.4.

### Milestone 2 progress

**§3.2 High-level macroeconomic variables** (2026-08-11) — `model/sectors/macro.py`
implements Eqs. (21)–(43), all 23 equations, and the section solves as a
system (`tests/test_macro.py`). Every identity holds against the §5 Table 6
initial values at the manual's 4-significant-figure printing precision except
**Eq. (27)**, `GCF_R = GCF/P_P`, which gives 111.88 against a tabulated 112.30
(0.37%, ~10× the rounding noise), and Eq. (25) only reproduces the tabulated
`GDP_R` using 112.30. This is not a §3.2 finding on its own: Table 6 deflates
its *entire* capital block at 1.031 — GCF, GCF_NFC, GCF_HH, GCF_GVT, K_P,
K_NFC all give nominal/real ratios of 1.0309–1.0312 — while the equations
prescribe P_P = 1.035, which is the same 0.4% that shows up in §3.3.2's
Eqs. (104), (105), (132) and (133). One systematic property of Table 6's
capital rows, most likely a national-accounts investment deflator where the
equations want the production deflator. Pinned in the tests, not absorbed
into a tolerance. Also **Eq. (31) uses an intercept
α₀λ that Table 5 never tabulates** (the α₀ block ends at α₀WS); defaulted to
0.0, recorded in `macro.MANUAL_GAPS`, pinned by a test that fails if a value
is later published.

**§3.3.1 Domestic production module** (2026-08-12) — `model/sectors/production.py`
implements Eqs. (44)–(70), all 27 equations (final demand and the Leontief
gross-output block, mark-up pricing over lagged unit costs, the
wage-share/wage-rate distribution block, direct-energy prices and costs, and
the productive capital aggregates), tested in `tests/test_production.py`.
Nineteen identities hold against Table 6 within its printing precision (worst
8.1e-4, Eq. (46), which is exactly what L_PP's four printed digits predict).
Findings, all implemented as printed and pinned rather than patched:

- **Five gaps at the manual's own initial values**, one to three orders of
  magnitude beyond the rounding noise — but only three of them are the manual
  contradicting itself, and the list is split accordingly, because Table 5
  states the provenance of every parameter and that provenance decides which
  is which.

  *Contradictions.* Eq. (52)'s wage-share logistic gives 0.5997 vs a
  tabulated 0.6233 (3.8%): Table 5 says α₀WS was "calibrated so [the
  wage-share] equation equals observed at t=L", and it is not, while the
  tabulated share is exactly W/GDP on two data figures. Eq. (61) gives
  P_FUEL = 0.6788 against a tabulated 1 (32%; implied α_PFUEL 16.18), where
  Table 5 calls α_PFUEL "based on initial data" and says of α_FUELPSLR that
  "at the initial condition fuel price is normalised to equal 1" — and
  §3.3.2 supplies a third witness, tabulating IC_FUELPS and IC_FUELPSR at the
  same 15.75, which is only possible at P_FUEL = 1. Eq. (70) equates δ_KP to
  δ_kpc, but Table 5 prints 0.02375 and Table 6 0.02149 (10.5%), both marked
  "Free" — two data estimates of one constant.

  *First-period jumps*, where Table 5 describes the parameter as a historical
  mean and so never claims it reproduces t=L. Eq. (51) `MU = α_MU·u` gives
  0.1584 vs a tabulated µ of 0.1704 (7.1%), and α₁MU is "calibrated so LR
  markup at initial utilisation equals mean of 45:88 and 109:132 (excl. COVID
  and GFC)". Eq. (59) gives a direct-energy price of 0.1491 vs a tabulated
  0.09337 (60%; implied α_NELEC 1.601, not 2.557), and α_NELEC is "calculated
  using the mean over past data" while P_GAS and P_OIL are tabulated at the
  2022Q4 spike that Table 6's own INF_A = 0.107 and "GDP price deflator
  indexed at Q4 2022" date. These matter — a run started from Table 6 takes
  both jumps in its first quarter, and the second moves a price that steers
  green investment — but they are *not* reported as the manual disagreeing
  with itself.

  On Eq. (51) specifically, an earlier version of this file claimed the
  equation was "the corroborated one" because Eqs. (49)+(50) imply 0.1598.
  That inference does not hold and has been withdrawn: Eq. (49) reads
  UC_{t−1}, and 0.1598 is what it gives only if unit costs were flat into the
  initial period. Honouring the lag, the tabulated µ implies +0.91% quarterly
  unit-cost growth and Eq. (51)'s µ implies −0.12% (deflation) — and the
  manual's own initial period is growing and inflating (Eq. (29)'s quarterly
  nominal GDP growth g = 1.019, INF_A = 0.107), which favours the tabulated
  value if anything. Neither side is the outlier on the evidence a snapshot
  provides.
- **Two equations a single-period snapshot cannot check at all**: Eqs. (49)
  and (55) read lagged variables. Eq. (55)'s implied wage-rate growth is
  1.0189 against the tabulated g = 1.019, three-significant-figure agreement
  on a quantity never fitted to it — evidence that Table 6 is the snapshot of
  a growing economy, so neither is treated as a defect.
- **Two symbol gaps**, in `production.MANUAL_GAPS`: the body's "direct
  energy" D-subscript family (P_D, P_DT, ITAX_D, E_D, COST_D) appears nowhere
  in Tables 5–6, and the tables' NELEC family appears nowhere in the body —
  they are the same variables, which Eqs. (60) and (62) confirm to ~1e-5, and
  we use the tabulated names; and Table 6 omits both components of Eq. (68)
  (K_NFCGR, K_GVTGR), tabulating only their sum K_PGR.
- A **prose/equation mismatch**: §3.3.1's text lists only household
  consumption, government consumption and exports in Eq. (44), but the
  printed equation also carries GCF, and Table 6 confirms the equation (the
  four components sum to F_P = 805.0 exactly).

**§3.3.2 Power generation sector** (2026-08-12) — `model/sectors/power.py`
implements Eqs. (71)–(138), all 68 equations (electricity final demand and
the Leontief block, the fossil/non-fossil cost split, marginal-cost
electricity pricing, the utilisation and forward-looking-expectation block
that drives investment, credit-rationed capital formation, and the sector's
full financial account through to leverage, illiquidity and credit
rationing), tested in `tests/test_power.py`. Thirty identities hold against
Table 6 within its printing precision (worst 9.1e-4, Eq. (73), exactly what
L_PSP's four printed digits predict).

The section is, however, in materially worse shape than §3.2 or §3.3.1, and
the two findings that matter most are about what §5 does *not* contain:

- **§3.3.2 as published cannot be simulated forward.** Six parameters it
  uses are absent from Table 5 — α₀GCFPS (Eq. (96)), α₀bNFF and α₁bNFF
  (Eq. (99)), and α₁CRPS, α₂CRPS, α₃CRPS (Eq. (138)) — and two *variables*,
  the capital profit rates r_KNFF and r_KFF of Eq. (99), are never defined
  anywhere in the manual. All are defaulted to 0.0 in `power.MANUAL_GAPS`
  and pinned. The consequences are not cosmetic: credit rationing degenerates
  to a constant logistic(α₀CRPS) = 0.939, the green/fossil investment split
  degenerates to 50:50 against the 69:31 Table 6 implies, and desired
  power-sector investment turns negative. Held at its own initial values the
  section returns GCF_PS = −0.021 against a tabulated +2.15.
- **Ten identities disagree with Table 6 by one to three orders of magnitude
  more than the printing noise**, all implemented as printed and pinned
  individually. The largest is Eq. (84), P_ELEC = (1+MU_ELEC)·MC_ELEC, which
  gives 0.9725 against a tabulated 0.3198 — a factor of 3.04, and an implied
  mark-up of −0.267, i.e. electricity sold below marginal cost. Both sides
  are corroborated independently (MC_ELEC by Eqs. (82)+(83) to 4.5e-5,
  P_ELEC by Eq. (74) to 3.7e-4), so the manual's two chains meet at a
  contradiction — and the likeliest reason is the missing price rule
  described below, not a wrong number. Then Eq. (108) EQATR_PS 0.5025 vs
  0.3836 (α_EQAPS is "model-constrained", i.e. its remark names the equation
  it fails); Eq. (131) K_PS 136.6 vs 132.5, where Table 6's entry equals
  K_PSR to all four digits — the real value copied into the nominal row, and
  propagated consistently into its own Eqs. (134) and (135); Eq. (136)
  ILLIQ_PS 1.271 vs 1.046, which matters because Eq. (117) is exponential in
  it; and Eqs. (104), (105), (132), (133), all ~3.9e-3 out — one finding, not
  four, and the same one as §3.2's Eq. (27): Table 6's capital block is
  deflated at 1.031 throughout while the equations prescribe P_P = 1.035.

  Two of the ten are **first-period jumps rather than contradictions**, on
  Table 5's own account of the parameter: Eq. (94) DIVP_PS 2.111 vs 1.251,
  where α_DIVPPS is "set as the mean of past implied values", and Eq. (111)
  RESTR_PS −30.76 vs −8.569 (3.6×), where η_PSB is "taken as the mean of past
  data" (and is within 1% of η_NFCT, which Table 5 reuses for the power
  sector in nine other places). Both tabulated values are corroborated —
  Eq. (95) reproduces RP_PS exactly from DIVP_PS, and Eq. (110) reproduces
  IBLTR_PS to 2e-4 from RESTR_PS — so the jump is real; it is simply not
  evidence of a defect.
- **Four are sign contradictions no lag or vintage can rescue**: Eqs. (107),
  (112), (113) and (116) each have a determinate-sign right-hand side and
  Table 6 tabulates the opposite one. Table 6 is the corroborated side —
  Eqs. (90)/(118) and (91)/(119) are two independent routes to each lagged
  interest-bearing stock and agree to 1.4e-4 and 3.6e-5, and Eq. (110)
  reproduces the tabulated IBLTR_PS from the tabulated transfers to 2e-4.
  Table 5 makes it worse, since α_IBAPS and δ_IBAPS are both marked
  "model-constrained" with remarks naming these very equations (the manual
  never defines the category, so "derived so the equation reproduces the
  initial value" is our reading of the remark, not a stated rule).

  One qualification that belongs with the finding wherever it is quoted:
  **Eq. (107) is not a power-sector defect.** The manual prints the same α·GO
  rule for three other sectors — Eq. (177) IBATR_NFC, Eq. (231) IBATR_NMFI,
  Eq. (284) IBATR_GVT — every α is positive and Table 6 tabulates all four
  transfers negative (−37.73, −141.5, −9.236, −1.065), with magnitudes out by
  1.7× to 4.6× as well. Whatever is wrong is wrong in the interest-bearing
  asset transfer rule, or in Table 6's sign convention for it, model-wide;
  §3.3.2 is only where we meet it first. Confirming that needs §3.4.1, §3.4.3
  and §3.4.4, which are not implemented yet. **Resolved 2026-11-06 (round 4):**
  with §3.4 implemented, IBATR_NFC = α_IBANFC·GO_P, IBATR_NMFI = α_IBANMFI·GO
  and IBATR_GVT = α_IBAGVT·GO reproduce the oracle from 2023Q1 (12.58, 30.85,
  5.371); Table 6's negatives are the 2022Q4 data row, which the rule is never
  asked to reproduce.
- **§5 calibrates an electricity price rule §3 never prints.** Table 5 gives
  t_ELECswitch = 153, "Time index (quarter) for the switch in the electricity
  price long-run formation rule", and Table 6 gives P_ELECLR, "Long run
  electricity price", set equal to the initial price. Neither symbol occurs
  anywhere in §§1–4, and the only electricity price equation printed is
  Eq. (84) — a fixed mark-up with no long-run term and no switch. This is the
  mirror image of the missing-parameter gaps above (a tabulated symbol with
  no equation, like Table 5's α₀GCFFF and α₀GCFNFF, which the v1.1 body
  replaced but §5 still carries), and it is the most economical explanation
  of Eq. (84)'s factor of 3.04.
- **Nine equations a single-period snapshot cannot check**: Eqs. (78), (79),
  (90), (91), (114), (115), (117), (127), (128). Eqs. (78)–(79)'s sum
  matches Table 6's total power-sector cost to 8.6e-4, which localises their
  disagreement to the split alone — β_NFF,t−1 = 0.5095 closes it, against a
  current 0.5976, which the model's own dispatch structure (fossil is the
  swing plant at u_FF = 0.31) makes plausible. Eqs. (127)–(128) imply fossil
  generation capital fell 0.40% and non-fossil rose 1.42% over the initial
  quarter — the decarbonisation mechanism, visible in the snapshot.
- **Eq. (61) propagates but does not contaminate the checks.** §3.3.1's fuel
  price gap (0.6788 against a normalised 1) reaches this section only through
  IC_FUELPS, which §3.3.3 determines and Table 6 tabulates, so no identity
  above is affected. In a *simulation* it cuts IC_FUELPS 32%, and since the
  carbon bill is under 0.5% of Eq. (82)'s numerator at the baseline ETS price
  it carries that −32% essentially undiluted into MC_FF, MC_ELEC and P_ELEC,
  and −18% into COST_PSFF. It does not cancel Eq. (84): 3.04 × 0.68 still leaves the
  electricity price 2.07× Table 6's. §3.3.2 also supplies a third,
  independent witness that the normalisation is the right side of that
  finding — Table 6 tabulates IC_FUELPS and IC_FUELPSR at the same 15.75,
  which is only possible at P_FUEL = 1.
- **Two structural notes.** Eq. (88)'s printed inequality points the opposite
  way from the prose above it (as printed, fossil capacity is removed from
  expected utilisation when the ban date is at or *beyond* the planning
  horizon); the printed form is implemented and the baseline switch is −∞ so
  that the no-ban case returns u_PS, which is what the manual's own
  annotation asserts. And the price block is undefined at full
  decarbonisation — Eqs. (81), (82) and (85) all divide by fossil quantities
  that go to zero on exactly the path Eq. (88) exists to simulate — so those
  guards raise rather than invent a limit.

## Attribution

This is the suite's standard adapted-model stance (as with the OBR
macroeconometric emulator and the Bank of England SVAR replication): the
**model design belongs to its authors**, the **implementation is ours**.
Every surface that presents results names DEFINE-UK and its authors (George,
Dafermos, Nikolaidi and co-authors), links the manual and papers, and states
that this is an independent Python implementation of the published
equations — not the authors' code, and not endorsed by them. The
implementation itself is AGPL-3.0 like the rest of the repository, which is
what makes hosting possible without any upstream licence.
