# Phase 5 Model Comparison — direction_5 (pooled equities)

Selection/gate metrics use **validation**; test is untouched reporting.

| Model | Val bal-acc | Val sim net | Val PF | Test acc | Test bal-acc | Test macro-F1 | Test sim net | Test PF | Approved |
|---|---|---|---|---|---|---|---|---|---|
| catboost | 0.3737 | 0.0400 | 1.0338708072249818 | 0.4034 | 0.3550 | 0.3485 | -0.1034 | 0.8970820644731394 | False |
| logistic_regression | 0.3684 | 0.0546 | 1.0429891518548282 | 0.4012 | 0.3672 | 0.3377 | -0.0803 | 0.9023987012837867 | False |
| lightgbm | 0.3632 | -0.3338 | 0.8599194049644902 | 0.4384 | 0.3520 | 0.3510 | -0.0741 | 0.9258246919340957 | False |
| xgboost | 0.3510 | -0.1559 | 0.9635204119768045 | 0.4595 | 0.3409 | 0.3177 | -0.0424 | 0.9724398088430729 | False |
| random_forest | 0.3390 | -0.4500 | 0.8055465106587233 | 0.4532 | 0.3365 | 0.3171 | -0.1806 | 0.7776474596793752 | False |
| majority | 0.3333 | 0.4059 | 1.1249761079103062 | 0.4511 | 0.3333 | 0.2073 | 0.0732 | 1.0581682291187713 | False |
| neutral | 0.3333 | 0.0000 | None | 0.1027 | 0.3333 | 0.0621 | 0.0000 | None | False |

Baselines: `majority` (train prior) and `neutral` (always flat). Simulation: position from predicted direction earns next-bar return, 0.1%/side cost on changes.
