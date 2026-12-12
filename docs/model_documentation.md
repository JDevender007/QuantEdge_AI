# Model Documentation

## Phase 5 — Baselines + Traditional ML (direction_5, pooled equities)

- **Target:** `direction_5` (long/neutral/short over next 5 bars, Phase 4 thresholds).
- **Data:** RELIANCE, TCS, HDFCBANK, INFY, ICICIBANK daily, 247 bars each.
  Purged chronological splits per symbol → train 540 / val 120 / test 200 rows.
- **Features:** 59 registered v1 features; train-fitted median imputation
  (all-NaN-in-train `sma_200`/`ema_200` dropped by the imputer for this split).
- **Models (fixed pre-registered defaults, no tuning):** majority & neutral
  baselines, Logistic Regression, Random Forest, XGBoost, LightGBM, CatBoost.
- **Approval gate (validation only):** balanced accuracy > majority AND
  val profit factor > 1.2 AND val sim net > 0. Test never used for approval.
- **Simulation:** position from predicted direction earns next-bar return;
  0.1%/side on position changes; panel = daily mean across symbols.

### Results (run 20261211T155140) — negative finding

| Model | Val bal-acc | Test bal-acc | Test macro-F1 | Test sim net | Test PF | Gate |
|---|---|---|---|---|---|---|
| majority | 0.3333 | 0.3333 | 0.1479 | −18.02% | 0.42 | baseline |
| neutral | 0.3333 | 0.3333 | 0.0633 | 0.00% | — | baseline |
| logistic_regression | 0.3387 | 0.3002 | 0.2702 | −0.59% | 0.96 | **paper_approved (val gate)** |
| random_forest | 0.3223 | 0.3400 | 0.2484 | −9.88% | 0.60 | experimental |
| xgboost | 0.3223 | 0.3669 | 0.2536 | −10.64% | 0.59 | experimental |
| lightgbm | 0.3274 | 0.3139 | 0.2331 | −11.69% | 0.52 | experimental |
| catboost | 0.3003 | 0.3603 | 0.2624 | −11.39% | 0.52 | experimental |

Buy-and-hold panel benchmark over the test window: **+20.87%** (strong rally
period; every model was net short/flat-biased and lost money after costs).

Interpretation (honest): **no model demonstrated an edge over baselines on
test.** Logistic Regression passed the pre-registered validation gate by a
razor-thin margin (0.3387 vs 0.3333) and then failed on test (−0.59%, PF 0.96)
— treat its registry stage as *provisional eligibility for paper-stage
evaluation only*, not as validated. Do not deploy any Phase 5 model live.

Per-model cards: `reports/model_evaluation/<model>_card.md`.
Full metrics: `experiments/results/20261211T155140/results.json` (git-ignored),
artifacts `models/<model>_direction_5_20261211T155140.joblib` (git-ignored, sha256 in results),
DB rows in `models`/`experiments` tables.

### Known limitations

- 1 year daily data / 5 symbols is far below institutional sample sizes;
  one test window (~40 trading days) cannot validate an edge.
- Single split (purged) — walk-forward evaluation is Phase 10/22 work.
- No calibration yet (Phase 8 ensemble stage), no hyperparameter search
  (Optuna, Phase 23 — train/val only when done).
- Majority/neutral log-loss values are degenerate (one-hot probabilities);
  compare them on accuracy/sim, not log-loss.

## Addendum — Optuna (train/val only, 2026-12-12)

20-trial TPE searches on the PIT+fundamentals panel (test untouched):

| Model | Default val LL | Best val LL | Best params | Walk-forward with best |
|---|---|---|---|---|
| LogisticRegression | 1.09209 | 1.09136 | C≈0.0011 | — (gain −0.07% relative, negligible) |
| LightGBM | 1.04880 | 1.01798 | lr 0.0398, leaves 127, min_child 59, n_est 385 | bal-acc 0.347 (vs 0.357 default), sim −29.3% |

Validation gains do not transfer to walk-forward folds — the search
fits the validation period's regime. No Optuna parameters are adopted
into defaults. Search is incumbent-safe (never worse than defaults on
validation by construction). Reports: `reports/model_evaluation/optuna_*.json`.

## Phase 8 — Ensemble (run ensemble_20261211T165844)

Eligibility (validation balanced accuracy > majority 0.3333): only
**logistic_regression (0.339), deep_lstm (0.345), deep_tcn (0.394)** qualify.
All fitting (weights, stacking meta, temperatures, rejection) used
validation (n=120) only; test evaluated once.

Weights (validation Dirichlet search): TCN 0.583, LogReg 0.414, LSTM 0.003.
Temperature: weighted 1.0 (no change), stacking 0.75. Disagreement is high:
eligible models agree on only 28% (val) / 34% (test) of predictions.

| Candidate | Val bal-acc | Test bal-acc | Test macro-F1 | Test sim net | Test PF |
|---|---|---|---|---|---|
| equal_weight | 0.3810 | 0.2914 | — | −3.78% | 0.73 |
| weighted_calibrated (primary) | 0.3890 | 0.3056 | — | −2.68% | 0.79 |
| stacking_calibrated | 0.4561* | 0.3913 | — | +2.49% | 1.22 |
| regime_aware_calibrated | 0.3939 | 0.3727 | — | −15.82% | 0.27 |
| weighted+rejection | 0.3512 | 0.2811 | — | −5.07% | — |

\* stacking val metrics are in-sample for the meta-learner.

Findings:
- **Primary weighted ensemble passes the validation gate** (bal-acc, PF 1.70,
  net +3.1% on val) **but fails on test** (−2.68%). Same pattern as Phase 5 LogReg.
- **Stacking** is the only positive test simulation (+2.49%, PF 1.22, best test
  bal-acc 0.391) — still ≪ +20.87% buy-hold, and its validation estimate is
  in-sample-biased. Interesting, not evidence of edge.
- **Regime-aware selection degenerated**: validation contains only
  BULL_TREND/LOW_VOLATILITY rule regimes and TCN wins both, so the candidate
  collapses to TCN-alone on test (−15.82%).
- **Uncertainty rejection did not generalize**: confidence-only rejection
  selected θ=0.34 (100% coverage, no effect); adding disagreement (prob-std
  > 90th pct) improved val PF slightly (1.70→1.77, coverage 90%) but worsened
  test (−2.68% → −5.07%, coverage 71.5%).
- **Stability**: primary candidate test halves: bal-acc 0.367 (net −0.29%)
  then 0.237 (net −2.48%) — degrades over time.
- Sentiment model excluded from the ensemble (Phase 7 INCONCLUSIVE).

Conclusion: ensembling chance-level models on 120 validation rows cannot
manufacture an edge. The ensemble artifact (`models/ensemble_<run>.joblib`)
records weights/temperatures/meta/thresholds for Phase 9 evaluation, with
registry-stage = experimental in effect (gate pass is validation-only and
contradicted by test). Full report: `reports/model_evaluation/ensemble_report.md`.
