# Phase 5 Model Comparison — direction_5 (pooled equities)

Selection/gate metrics use **validation**; test is untouched reporting.

| Model | Val bal-acc | Val sim net | Val PF | Test acc | Test bal-acc | Test macro-F1 | Test sim net | Test PF | Approved |
|---|---|---|---|---|---|---|---|---|---|
| catboost | 0.3708 | -0.0035 | 1.0166798102575225 | 0.4020 | 0.3559 | 0.3486 | -0.1095 | 0.8834126183515213 | False |
| logistic_regression | 0.3668 | -0.0636 | 0.9667228974900035 | 0.4030 | 0.3586 | 0.3361 | 0.0023 | 1.009213624257562 | False |
| lightgbm | 0.3619 | -0.2050 | 0.8970260278141752 | 0.4314 | 0.3468 | 0.3473 | -0.0747 | 0.9192018876382277 | False |
| xgboost | 0.3456 | -0.3207 | 0.8497561735502076 | 0.4600 | 0.3416 | 0.3223 | 0.0281 | 1.0354762262873791 | False |
| random_forest | 0.3423 | -0.4279 | 0.743684746136048 | 0.4608 | 0.3429 | 0.3251 | -0.0929 | 0.8796482817948329 | False |
| majority | 0.3333 | 0.1717 | 1.0822154285111347 | 0.4494 | 0.3333 | 0.2067 | 0.0586 | 1.049509577586658 | False |
| neutral | 0.3333 | 0.0000 | None | 0.1026 | 0.3333 | 0.0620 | 0.0000 | None | False |

Baselines: `majority` (train prior) and `neutral` (always flat). Simulation: position from predicted direction earns next-bar return, 0.1%/side cost on changes.
