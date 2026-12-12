# Phase 5 Model Comparison — direction_5 (pooled equities)

Selection/gate metrics use **validation**; test is untouched reporting.

| Model | Val bal-acc | Val sim net | Val PF | Test acc | Test bal-acc | Test macro-F1 | Test sim net | Test PF | Approved |
|---|---|---|---|---|---|---|---|---|---|
| catboost | 0.3680 | -0.2045 | 0.8964280883020055 | 0.4055 | 0.3586 | 0.3511 | -0.0904 | 0.9078316866150172 | False |
| logistic_regression | 0.3626 | -0.1044 | 0.9323656347221917 | 0.4000 | 0.3585 | 0.3346 | 0.0283 | 1.0457819773331514 | False |
| lightgbm | 0.3594 | -0.1872 | 0.9062901718478338 | 0.4475 | 0.3534 | 0.3529 | -0.0262 | 0.9790234032152437 | False |
| xgboost | 0.3473 | -0.3852 | 0.8119577667750539 | 0.4617 | 0.3429 | 0.3219 | 0.0067 | 1.0160922699508048 | False |
| random_forest | 0.3391 | -0.3467 | 0.8045012202430986 | 0.4592 | 0.3416 | 0.3228 | -0.1321 | 0.8283093111853221 | False |
| majority | 0.3333 | 0.1717 | 1.0822154285111347 | 0.4494 | 0.3333 | 0.2067 | 0.0586 | 1.049509577586658 | False |
| neutral | 0.3333 | 0.0000 | None | 0.1026 | 0.3333 | 0.0620 | 0.0000 | None | False |

Baselines: `majority` (train prior) and `neutral` (always flat). Simulation: position from predicted direction earns next-bar return, 0.1%/side cost on changes.
