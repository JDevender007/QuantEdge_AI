# Phase 6 Deep Learning vs Phase 5 Baselines (direction_5)

Hardware: NVIDIA GeForce RTX 3050 Laptop GPU | torch 2.11.0+cu128 | CUDA True (12.8) | AMP per config

| Model | Seq | Params | Train s | Peak VRAM GB | Val bal-acc | Test bal-acc | Test macro-F1 | Test sim net | Test PF | Gate |
|---|---|---|---|---|---|---|---|---|---|---|
| lstm | 20 | 12003 | 7.898 | 0.0454 | 0.3864 | 0.3491 | 0.3225 | -0.0001 | 1.0084826795685975 | True |
| gru | 20 | 9027 | 7.493 | 0.0426 | 0.3826 | 0.3434 | 0.3290 | -0.0996 | 0.838917661851715 | False |
| tcn | 20 | 11523 | 12.37 | 0.0236 | 0.3760 | 0.3501 | 0.3070 | -0.0734 | 0.9000788772694619 | False |
| transformer | 20 | 70979 | 19.827 | 0.0311 | 0.3824 | 0.3435 | 0.3236 | -0.0729 | 0.8996377057757917 | True |
| lstm | 40 | 12003 | 7.89 | 0.0638 | 0.4099 | 0.3260 | 0.3107 | -0.1742 | 0.7423567732396601 | True |
| lstm | 60 | 12003 | 7.425 | 0.0829 | 0.4116 | 0.3400 | 0.3136 | -0.0873 | 0.8474637863678999 | True |

## Phase 5 reference (test, from latest Phase 5 run)

- majority: test bal-acc 0.3333, macro-F1 0.1899, sim net -0.1298
- neutral: test bal-acc 0.3333, macro-F1 0.0552, sim net 0.0000
- logistic_regression: test bal-acc 0.3067, macro-F1 0.2717, sim net -0.1934
- random_forest: test bal-acc 0.3094, macro-F1 0.2664, sim net -0.1914
- xgboost: test bal-acc 0.3116, macro-F1 0.2835, sim net -0.0628
- lightgbm: test bal-acc 0.3133, macro-F1 0.2854, sim net -0.1216
- catboost: test bal-acc 0.3099, macro-F1 0.2870, sim net -0.0726

Negative or flat results are reported as-is; no test-informed selection was performed.
