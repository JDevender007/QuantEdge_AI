# Phase 5 Model Comparison — direction_5 (pooled equities)

Selection/gate metrics use **validation**; test is untouched reporting.

| Model | Val bal-acc | Val sim net | Val PF | Test acc | Test bal-acc | Test macro-F1 | Test sim net | Test PF | Approved |
|---|---|---|---|---|---|---|---|---|---|
| logistic_regression | 0.3903 | -0.0941 | 0.8112216015421887 | 0.3181 | 0.3067 | 0.2717 | -0.1934 | 0.7406983952594216 | False |
| catboost | 0.3628 | -0.0245 | 0.9569613942926369 | 0.3814 | 0.3099 | 0.2870 | -0.0726 | 0.9150791584913709 | False |
| random_forest | 0.3580 | -0.0221 | 0.9632120019870771 | 0.3966 | 0.3094 | 0.2664 | -0.1914 | 0.7888029515437012 | False |
| lightgbm | 0.3524 | -0.0751 | 0.8544534012098426 | 0.4110 | 0.3133 | 0.2854 | -0.1216 | 0.8573233942946411 | False |
| xgboost | 0.3424 | -0.0470 | 0.9124683241274154 | 0.4093 | 0.3116 | 0.2835 | -0.0628 | 0.9326475830449136 | False |
| majority | 0.3333 | -0.0442 | 0.9510109655414417 | 0.3983 | 0.3333 | 0.1899 | -0.1298 | 0.8881924283763234 | False |
| neutral | 0.3333 | 0.0000 | None | 0.0903 | 0.3333 | 0.0552 | 0.0000 | None | False |

Baselines: `majority` (train prior) and `neutral` (always flat). Simulation: position from predicted direction earns next-bar return, 0.1%/side cost on changes.
