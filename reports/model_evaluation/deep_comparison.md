# Phase 6 Deep Learning vs Phase 5 Baselines (direction_5)

Hardware: NVIDIA GeForce RTX 3050 Laptop GPU | torch 2.11.0+cu128 | CUDA True (12.8) | AMP per config

| Model | Seq | Params | Train s | Peak VRAM GB | Val bal-acc | Test bal-acc | Test macro-F1 | Test sim net | Test PF | Gate |
|---|---|---|---|---|---|---|---|---|---|---|
| transformer | 20 | 72131 | 362.411 | 0.0324 | 0.3370 | 0.3475 | 0.3051 | 0.1368 | 1.1458080776894672 | False |

## Phase 5 reference (test, from latest Phase 5 run)

- majority: test bal-acc 0.3333, macro-F1 0.2067, sim net 0.0586
- neutral: test bal-acc 0.3333, macro-F1 0.0620, sim net 0.0000
- logistic_regression: test bal-acc 0.3586, macro-F1 0.3353, sim net 0.0261
- random_forest: test bal-acc 0.3388, macro-F1 0.3204, sim net -0.1305
- xgboost: test bal-acc 0.3437, macro-F1 0.3235, sim net 0.0448
- lightgbm: test bal-acc 0.3541, macro-F1 0.3532, sim net 0.0286
- catboost: test bal-acc 0.3545, macro-F1 0.3465, sim net -0.0642

Negative or flat results are reported as-is; no test-informed selection was performed.
