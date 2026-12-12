# Phase 5 Model Comparison — direction_5 (pooled equities)

Selection/gate metrics use **validation**; test is untouched reporting.

| Model | Val bal-acc | Val sim net | Val PF | Test acc | Test bal-acc | Test macro-F1 | Test sim net | Test PF | Approved |
|---|---|---|---|---|---|---|---|---|---|
| catboost | 0.3668 | 0.0333 | 1.0354028736970977 | 0.4067 | 0.3628 | 0.3543 | -0.0777 | 0.9235564804502305 | False |
| logistic_regression | 0.3667 | 0.3368 | 1.2235055319159835 | 0.3801 | 0.3660 | 0.3289 | -0.0458 | 0.9424549645498134 | True |
| lightgbm | 0.3621 | -0.3160 | 0.8255410112438439 | 0.4308 | 0.3512 | 0.3520 | -0.1144 | 0.88142558640478 | False |
| random_forest | 0.3421 | -0.5548 | 0.6428729999355028 | 0.4527 | 0.3375 | 0.3201 | -0.1496 | 0.802813773263152 | False |
| xgboost | 0.3409 | -0.3100 | 0.8593695557599024 | 0.4656 | 0.3459 | 0.3258 | -0.0572 | 0.9584475817867475 | False |
| majority | 0.3333 | 0.1717 | 1.0822154285111347 | 0.4494 | 0.3333 | 0.2067 | 0.0586 | 1.049509577586658 | False |
| neutral | 0.3333 | 0.0000 | None | 0.1026 | 0.3333 | 0.0620 | 0.0000 | None | False |

Baselines: `majority` (train prior) and `neutral` (always flat). Simulation: position from predicted direction earns next-bar return, 0.1%/side cost on changes.
