# Improvement Cycle 26 (2026-12-13): probability calibration diagnostic

## Method

Barrier LogReg fitted on a per-symbol time-split slice of train
(53,404 rows; last 20 bars/symbol purged), Platt (sigmoid-on-logit)
and isotonic calibrators fitted on the disjoint later slice
(13,719 rows) via `src/quantedge/research/calibration.py`.
Validation/test untouched by fitting. Metrics: log-loss, balanced
accuracy, ECE for P(take-profit), faithful barrier event sim
(net 25 bps/side), plus EV-gate retest on calibrated probabilities.
Artifact: `experiments/cycle26/calibration.json`.

## Results

| Variant | Split | Log-loss | BA | ECE(P_TP) | Event PF | Trades |
|---|---|---|---|---|---|---|
| Raw | val | 1.2198 | 0.3961 | 0.1421 | 0.800 | 739 |
| Sigmoid | val | **0.9327** | 0.3334 | **0.0324** | 2.136 | **5** |
| Isotonic | val | 0.9403 | 0.3333 | 0.0348 | — | 2 |
| Raw | test | 1.2420 | 0.4383 | 0.0704 | 0.833 | 1,258 |
| Sigmoid | test | **0.8975** | 0.3338 | 0.0650 | **0.659** | 63 |
| Isotonic | test | 0.9055 | 0.3333 | 0.0608 | 0.635 | 60 |

EV-filtered variants ≈ unfiltered calibrated (argmax under calibrated
probas already implies EV > cost in the rare cases it fires).

## Interpretation

Calibration works exactly as intended — log-loss improves by ~0.3 and
ECE falls from 0.14 to 0.03 on validation — and in doing so it
**dissolves the barrier signal**: honestly calibrated
P(take-profit) is almost never the largest class probability
(balanced accuracy collapses to the 0.333 chance floor; 63 test
trades remain, PF 0.66, −74 bps/trade). The cycle-15 "gross edge"
existed only because raw argmax treated inflated probabilities as
signals. The PF 2.14 validation cell rests on **5 trades** and is
noise, explicitly not a lead.

**Verdict:** calibration confirms RC2 definitively — raw probabilities
were artifacts, and after calibration there is no tradeable
subpopulation. Not adopted. This closes the threshold/EV/uncertainty
family of fixes: the binding constraint is signal quality after
honest probabilities, not the decision rule applied to them.
