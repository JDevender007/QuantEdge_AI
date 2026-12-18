# P3b - Walk-Forward Confirmation: LightGBM market features

Pre-registration: `experiments\2.0_phase1\configs\p3b_wf_market_features.yaml`. Frozen LightGBM params: `{'learning_rate': 0.05, 'num_leaves': 31}` (inner-val log-loss 0.8462).

| Arm | Pooled bacc | Pooled PF | Pooled net | Rows |
|---|---|---|---|---|
| baseline | 0.3610 | 0.9292 | -26.89% | 81902 |
| all | 0.3601 | 0.9475 | -23.20% | 81902 |

## Per-fold net return

| Fold | Baseline | All | Delta |
|---|---|---|---|
| 0 | 7.27% | 10.65% | +3.37% |
| 1 | -16.42% | -21.19% | -4.77% |
| 2 | -8.41% | -1.54% | +6.86% |
| 3 | -12.63% | -5.92% | +6.71% |
| 4 | 1.84% | -5.00% | -6.84% |

## Verdict

- Pooled PF better: True
- Pooled balanced accuracy not worse: False
- Folds where the candidate net >= baseline: 3/5
- **KILL**
