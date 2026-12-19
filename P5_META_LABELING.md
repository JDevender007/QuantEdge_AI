# P5 - Meta-Labeling (Cycle 26, Phase 1)

Pre-registration: `experiments\cycle_26\configs\p5_meta_labeling.yaml`. Cost per round trip 37.8 bps. Thresholds are selected on validation only; test is reported untouched.

## Primary only (all non-flat candidates)

| Split | Trades | Win rate | PF | Mean net | Total net | Max DD | Sharpe/date |
|---|---|---|---|---|---|---|---|
| val | 25825 | 0.4827 | 0.9873 | -2.081 bps | -537.415% | -284.537% | -0.1561 |
| test | 29268 | 0.4562 | 0.8148 | -27.606 bps | -8079.761% | -6107.246% | -3.8999 |

## Secondary (meta-labeled) at the validation-selected threshold

| Model | Val AUC | Threshold | Retained (val) | Val mean | Val PF | Rejected mean | Test retained | Test mean | Test PF | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| logistic_regression | 0.5483 | 0.5 | 827 | 138.221 bps | 1.7219 | -6.723 bps | 1523 | -21.978 bps | 0.8656 | USEFUL |
| lightgbm | 0.5548 | 0.6 | 138 | 562.884 bps | 5.8746 | -5.116 bps | 23 | 132.14 bps | 3.4304 | USEFUL |
| catboost | 0.5609 | 0.55 | 535 | 337.727 bps | 3.563 | -9.269 bps | 77 | 92.433 bps | 1.6799 | USEFUL |

**Status: EVALUATED.**

Decision rule: USEFUL only if val mean net and val PF both beat the primary-only figures AND test PF does not regress. A statistically significant improvement would still have to clear the 37.8 bps cost floor to be a profitable strategy.

## Robustness and interpretation (written after the run)

5-day forward returns are fat-tailed (std 4.7%, range −54%..+66%), so the
pre-registered MEAN-based screen is fragile. `scripts/cycle26_meta_robustness.py`
recomputes median / winsorized mean / PF / cluster-bootstrap CIs
(`experiments/cycle_26/results/p5_meta_labeling_robustness.json`):

| Cohort | Split | n | Mean | Median | Winsorized | PF | Mean 95% CI |
|---|---|---|---|---|---|---|---|
| primary only | val | 25,825 | −2.1 bps | −14.2 | −3.4 | 0.987 | |
| primary only | test | 29,268 | −27.6 bps | −32.9 | −26.8 | 0.815 | |
| LR τ=0.50 | val | 827 | +138.2 bps | +47.3 | +133.4 | 1.722 | [22.1, 257.1] |
| LR τ=0.50 | test | 1,523 | **−22.0 bps** | −28.2 | −20.5 | 0.866 | **[−42.0, −1.5]** |
| LGBM τ=0.60 | val | 138 | +562.9 bps | +515.2 | +562.7 | 5.875 | [311.4, 789.8] |
| LGBM τ=0.60 | test | 23 | +132.1 bps | +105.9 | +132.2 | 3.430 | [−26.4, 272.3] |
| CatBoost τ=0.55 | val | 535 | +337.7 bps | +302.7 | +338.3 | 3.563 | [207.0, 464.1] |
| CatBoost τ=0.55 | test | 77 | +92.4 bps | **−37.8** | +95.3 | 1.680 | [−67.3, 308.0] |

**Reading:**
- The primary signal alone has no edge (val PF 0.987, test PF 0.815), and the
  secondary models' val AUC is only 0.548–0.561 - barely above chance.
- The mechanical verdict is USEFUL for all three (val mean and PF improve; test
  PF does not regress), but it is not corroborated: Logistic Regression's
  retained test expectancy is **negative**, and LightGBM/CatBoost keep only
  23–77 test trades with CIs that include zero and (CatBoost) a negative median.
- The val gains are therefore threshold-selection artifacts on a fat-tailed,
  small retained set, not repeatable net-of-cost improvement.
- **Branch stopped**: no meta-labeling variant is usable. A revisit would need
  a primary with val PF > 1.1 and stable AUC > 0.6 across walk-forward folds,
  evaluated with robust (median) statistics and larger retained samples.

