# Research Cycle 25 — Root-Cause Analysis (Part 1: reproduction + hypotheses)

Lab rules: chronological splits, PIT data, purge/embargo inherited
from the panel builder, test reported once per experiment and never
used for selection, realistic delivery costs (25 bps/side base,
0 bps gross sensitivity), everything recorded under
`experiments/cycle25/`. Existing experiments are not overwritten.

## 1. Baseline reproduction (from stored artifacts, 2026-12-13)

| Claim | Stored artifact | Verified value |
|---|---|---|
| Barrier LogReg gross PF ~1.14 | `reports/research/barrier_event_0bps.json` | val 1.139 / test 1.147, +24/+25 bps per trade |
| Barrier net PF 0.87 | `reports/research/barrier_event_25bps.json` | val 0.870 / test 0.870, −26/−25 bps |
| Equal-weight ensemble test +7.72% | `experiments/results/ensemble_20261213T095528/results.json` | testNet +0.0772, testPF 1.092; **gate rejected** (val PF 0.953 primary) |
| WF LogReg PF 0.843 | `reports/model_evaluation/walkforward_20261213T121428.json` | pooled BA 0.3668, sim PF 0.843 (from cycle-7 extraction) |
| Swing negative net | `reports/backtests/swing_event_20261213T152736.json` | 253 trades, −2.08%, PF 0.930 |

All four headline numbers reproduce exactly from artifacts.

## 2. Root-cause analysis

**RC1 — Edge-per-trade < cost-per-trade (primary).** Barrier math is
exact: with TP +5% / SL −3%, gross EV = 5p − 3(1−p) bps-equivalent;
breakeven precision p* = 37.5% gross, **50% net** of 50 bps round-trip
delivery costs. Observed signal precision is ~40% → gross +24 bps,
net −26 bps. The signal is real but an order of magnitude too weak
for cash-delivery costs. Same structure explains WF daily-sim decay
(BA 0.367 traded daily with constant flipping) and swing
(expectancy −0.17%/trade net at 100k).

**RC2 — Probability miscalibration.** Raising the confidence threshold
(cycle 16) *degraded* event outcomes at every level: high-probability
predictions concentrate in regimes/stocks with worse barrier payoffs.
Ranking quality (BA) does not imply calibrated sizing-grade
probabilities.

**RC3 — Regime dependence.** Factor diagnostics show crash-regime
whipsaws (momentum 2020: −1.9% vs bench +18.5%). Signal quality is
unlikely regime-uniform; unfiltered firing spends cost budget in
regimes where the edge vanishes or reverses.

**RC4 — Beta masquerading as skill.** The test window is a bull
window (majority always-long +5.86%, EW bench CAGR 13–15%): test
positives (ensemble EW +7.72%, barrier LGBM +5.7% daily-sim) are
mostly beta. Validation-gated rejection of all of them was correct.

**RC5 — Label/economics mismatch.** Barrier BA 0.40 partly reflects
volatility-regime predictability (TP/SL race outcome correlates with
vol state), not directional edge; precision gains do not convert
linearly to expectancy because payoff asymmetry + timeouts dominate.

## 3. Predeclared experiments (one at a time, val selects)

All evaluated in the faithful barrier event simulator (next-open
entry, +5%/−3%/20-bar timeout, one position/symbol), net 25 bps/side
with gross sensitivity, vs the cycle-15 argmax baseline
(val PF 0.870, test PF 0.870):

- **E1 Regime selection:** fire only when causal market regime
  (`regime_rule` in `benchmark_regimes_v1.parquet`) is not
  HIGH_VOLATILITY. Breakdown by regime also reported.
- **E2 Breadth selection:** fire only when market breadth (share of
  PIT members with adj_close > sma_50 that bar) ≥ 0.50. Sector-RS
  component **blocked**: no sector metadata exists in-repo and
  external procurement is out of scope.
- **E3 Liquidity selection:** fire only when the symbol's trailing
  20-bar median turnover ranks in the top half of that day's
  cross-section (causal PIT computation).
- **E4 Cost-aware EV:** fire only if
  `p_TP·5% − p_SL·3% − 0.50% > 0` using full class probabilities
  (distinct from cycle-16's p_TP threshold).
- **E5 News/events:** **data-starved** — only 106 scored articles
  exist (2019–2026). No experiment run; blocker documented.
- **E6 Uncertainty rejection:** fire only if top-1 minus top-2
  probability margin ≥ 0.25.

Adoption rule (unchanged): validation PF > 1.2 and val net > 0, with
test merely reported. Anything else is a negative result, recorded.

# Part 2 — Experiment results (2026-12-13)

Harness: `scripts/cycle25_experiments.py` (barrier LogReg retrained
per invocation, seed 42; baseline mode reproduces cycle 15 exactly:
val 561 trades PF 0.8696, test 622 PF 0.8699). Filters live in
`src/quantedge/research/filters.py` with unit tests. All net at
25 bps/side. Artifacts in `experiments/cycle25/*.json`.

| Exp | Filter | Val trades | Val PF | Val exp. | Test trades | Test PF | Test exp. |
|---|---|---|---|---|---|---|---|
| E0 baseline | argmax | 561 | 0.870 | −26 bps | 622 | 0.870 | −25 bps |
| E1 regime | ≠ HIGH_VOLATILITY | 513 | 0.777 | −47 bps | 497 | 0.838 | −32 bps |
| E2 breadth | breadth ≥ 0.50 | 418 | **0.902** | −19 bps | 360 | 0.801 | −41 bps |
| E3 liquidity | top-half turnover | 317 | 0.807 | −40 bps | 375 | 0.881 | −23 bps |
| E4 cost-EV | EV > cost | 561 | 0.870 | −26 bps | 622 | 0.870 | −25 bps |
| E6 uncertainty | margin ≥ 0.25 | 11 | 0.684 | −78 bps | 114 | 0.549 | −103 bps |

E5 (news): not run — 106 scored articles total (data-starved).
E2 sector component: blocked — no sector metadata in repo.

## Findings

- **E4 is vacuous:** every argmax signal passes the model-proba EV
  gate (filt == raw). Model-implied EV > 0 while realized EV < 0 is
  direct evidence for RC2 miscalibration: probabilities overstate
  take-profit likelihood relative to outcomes (precision 40% vs
  breakeven 50% net).
- **E6/cycle-16 pattern repeats:** confidence anti-predicts outcomes.
- **E2 breadth** is the only val improvement (0.902) but reverses on
  test (0.801) — classic divergence; gate fails regardless.
- **Baseline regime breakdown (pooled):** HIGH_VOLATILITY PF **1.35**
  (+54 bps/trade, 189 trades) is the only profitable regime;
  BULL_TREND −62 bps, LOW_VOLATILITY −55 bps, SIDEWAYS −42 bps,
  BEAR_TREND −4 bps. Barrier payoffs concentrate in high-volatility
  states (larger excursions reach +5% before −3%).
- **Per-symbol dispersion (≥15 trades, pooled):** PF 0.39 (JIOFIN)
  to 1.74 (HINDALCO) — wide, but selecting symbols/regimes from these
  pooled numbers would be test-informed; recorded as hypotheses only.

## Ranking (by validation PF, gate unchanged)

1. E2 breadth 0.902 — fails gate, test-worse
2. E0/E4 baseline 0.870 — fails gate
3. E3 liquidity 0.807 — fails gate
4. E1 regime-exclusion 0.777 — fails gate (excluded the best regime)
5. E6 uncertainty 0.684 — fails gate, fewest trades

## Recommendations for Cycle 26

1. **HIGH_VOLATILITY-only barrier hypothesis** — the single
   positive breakdown cell (PF 1.35 pooled). Must be validated on
   *future* paper data (test set is now thoroughly observed);
   candidate for the live paper clock as a shadow signal.
2. **Probability calibration** (isotonic/Platt on train folds) before
   any EV/threshold logic — E4's vacuity proves raw probas unusable
   for sizing/gating.
3. **Breadth-conditioned sizing** rather than binary filtering, if
   E2's val signal is pursued — with forward-paper validation.
4. **News/event data procurement decision** — 106 articles cannot
   support E5; NSE announcement-count features are the feasible
   variant if pursued.
5. Sector metadata acquisition (public NIFTY sector map) before any
   sector-RS work.

**Verdict:** no experiment passes the gate; nothing adopted. The
barrier signal's losses are concentrated outside high-volatility
regimes — the one actionable, forward-testable lead.
