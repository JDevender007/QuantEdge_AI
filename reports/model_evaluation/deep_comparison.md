# Phase 6 Deep Learning vs Phase 5 Baselines (direction_5)

Hardware: NVIDIA GeForce RTX 3050 Laptop GPU | torch 2.11.0+cu128 | CUDA True (12.8) | AMP per config

| Model | Seq | Params | Train s | Peak VRAM GB | Val bal-acc | Test bal-acc | Test macro-F1 | Test sim net | Test PF | Gate |
|---|---|---|---|---|---|---|---|---|---|---|
| transformer | 20 | 71107 | 455.035 | 0.0311 | 0.3623 | 0.3566 | 0.3430 | -0.0596 | 0.9194393246251589 | False |

## Phase 5 reference (test, from latest Phase 5 run)

- majority: test bal-acc 0.3333, macro-F1 0.2067, sim net 0.0586
- neutral: test bal-acc 0.3333, macro-F1 0.0620, sim net 0.0000
- logistic_regression: test bal-acc 0.3660, macro-F1 0.3289, sim net -0.0458
- random_forest: test bal-acc 0.3375, macro-F1 0.3201, sim net -0.1496
- xgboost: test bal-acc 0.3459, macro-F1 0.3258, sim net -0.0572
- lightgbm: test bal-acc 0.3512, macro-F1 0.3520, sim net -0.1144
- catboost: test bal-acc 0.3628, macro-F1 0.3543, sim net -0.0777

Negative or flat results are reported as-is; no test-informed selection was performed.
