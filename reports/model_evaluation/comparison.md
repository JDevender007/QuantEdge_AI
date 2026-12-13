# Phase 5 Model Comparison — direction_5 (pooled equities)

Selection/gate metrics use **validation**; test is untouched reporting.

| Model | Val bal-acc | Val sim net | Val PF | Test acc | Test bal-acc | Test macro-F1 | Test sim net | Test PF | Approved |
|---|---|---|---|---|---|---|---|---|---|
| catboost | 0.3663 | -0.1373 | 0.938372540303453 | 0.3987 | 0.3545 | 0.3465 | -0.0642 | 0.9384973651963026 | False |
| logistic_regression | 0.3635 | -0.0712 | 0.9587638062276207 | 0.3996 | 0.3586 | 0.3353 | 0.0261 | 1.0429893429814558 | False |
| lightgbm | 0.3572 | -0.1440 | 0.9344023089512942 | 0.4504 | 0.3541 | 0.3532 | 0.0286 | 1.039850272402943 | False |
| xgboost | 0.3484 | 0.0770 | 1.0527823150605877 | 0.4628 | 0.3437 | 0.3235 | 0.0448 | 1.0496778680583518 | False |
| random_forest | 0.3371 | -0.5267 | 0.6684442496766193 | 0.4554 | 0.3388 | 0.3204 | -0.1305 | 0.8318720185500064 | False |
| majority | 0.3333 | 0.1717 | 1.0822154285111347 | 0.4494 | 0.3333 | 0.2067 | 0.0586 | 1.049509577586658 | False |
| neutral | 0.3333 | 0.0000 | None | 0.1026 | 0.3333 | 0.0620 | 0.0000 | None | False |

Baselines: `majority` (train prior) and `neutral` (always flat). Simulation: position from predicted direction earns next-bar return, 0.1%/side cost on changes.
