# Phase 8 Ensemble Report

- Eligible models (val bal-acc > majority 0.3333): logistic_regression, random_forest, xgboost, lightgbm, catboost, deep_lstm, deep_gru, deep_tcn, deep_transformer
- Gate (primary weighted_calibrated, validation only): {'approved_for_paper': False, 'reasons': ['validation profit factor 0.9632120019870771 does not exceed 1.2', 'validation cost-aware net return is not positive'], 'based_on': 'validation only (primary candidate = weighted_calibrated)'}
- Disagreement (test): {'n_models': 9, 'prediction_agreement_rate': 0.1620253164556962, 'mean_pairwise_kl': 0.2039638379714711, 'mean_prob_std': 0.11926455053955398}

## Candidates (test is reporting only; selection used validation)

| Candidate | Val bal-acc | Val LL* | Test bal-acc | Test F1 | Test net | PF |
|---|---|---|---|---|---|---|
| equal_weight | 0.3612 | 1.0095421591727027 | 0.3109 | 0.2858 | -0.1785 | 0.7833758675271798 |
| weighted_calibrated | 0.3580 | 0.9611383805473884 | 0.3094 | 0.2664 | -0.1914 | 0.7888029515437012 |
| stacking_calibrated | 0.4595 | 1.0525704948998622 | 0.3488 | 0.3112 | -0.1392 | 0.8166103178904012 |
| regime_aware_calibrated | 0.4078 | 1.0718679197977803 | 0.2955 | 0.2831 | -0.1878 | 0.7422784112547285 |
| weighted_calibrated_rejected | 0.3580 | 0.9611383805473884 | 0.3094 | 0.2665 | -0.1913 | 0.7889885110195346 |

*Stacking val metrics are in-sample for the meta-learner.

## Individual base models (test)

- majority: bal-acc 0.3333, F1 0.1899, net -0.1298
- neutral: bal-acc 0.3333, F1 0.0552, net 0.0000
- logistic_regression: bal-acc 0.3067, F1 0.2717, net -0.1934
- random_forest: bal-acc 0.3094, F1 0.2664, net -0.1914
- xgboost: bal-acc 0.3116, F1 0.2835, net -0.0628
- lightgbm: bal-acc 0.3133, F1 0.2854, net -0.1216
- catboost: bal-acc 0.3099, F1 0.2870, net -0.0726
- deep_lstm: bal-acc 0.3491, F1 0.3225, net -0.0001
- deep_gru: bal-acc 0.3434, F1 0.3290, net -0.0996
- deep_tcn: bal-acc 0.3501, F1 0.3070, net -0.0734
- deep_transformer: bal-acc 0.3435, F1 0.3236, net -0.0729

## Stability (primary candidate, test halves)

- test_first_half: bal-acc 0.3321, sim net -0.1290
- test_second_half: bal-acc 0.2912, sim net -0.0659

Interpretation: with all base models at chance level in Phases 5-6, any
ensemble gain here must be read skeptically (val n=120). Test results are
reported untouched; no candidate is approved for live use by this report.
