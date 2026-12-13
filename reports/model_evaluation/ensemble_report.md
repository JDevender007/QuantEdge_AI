# Phase 8 Ensemble Report

- Eligible models (val bal-acc > majority 0.3333): logistic_regression, random_forest, xgboost, lightgbm, catboost, deep_lstm, deep_gru, deep_tcn, deep_transformer
- Gate (primary weighted_calibrated, validation only): {'approved_for_paper': False, 'reasons': ['validation profit factor 0.9531946047380552 does not exceed 1.2', 'validation cost-aware net return is not positive'], 'based_on': 'validation only (primary candidate = weighted_calibrated)'}
- Disagreement (test): {'n_models': 9, 'prediction_agreement_rate': 0.05799761010583817, 'mean_pairwise_kl': 0.05811529152139921, 'mean_prob_std': 0.06627725279657093}

## Candidates (test is reporting only; selection used validation)

| Candidate | Val bal-acc | Val LL* | Test bal-acc | Test F1 | Test net | PF |
|---|---|---|---|---|---|---|
| equal_weight | 0.3564 | 1.0224496019633968 | 0.3509 | 0.3430 | 0.0772 | 1.0924492941691049 |
| weighted_calibrated | 0.3445 | 0.9484043463876993 | 0.3402 | 0.3199 | -0.0018 | 1.0086739544463377 |
| stacking_calibrated | 0.3917 | 1.0883099754999106 | 0.3637 | 0.3304 | -0.0277 | 0.9661710876463288 |
| regime_aware_calibrated | 0.3739 | 1.0734756587208447 | 0.3509 | 0.3430 | -0.0615 | 0.9276479668622715 |
| weighted_calibrated_rejected | 0.3445 | 0.9484043463876993 | 0.3402 | 0.3199 | -0.0018 | 1.0086739544463377 |

*Stacking val metrics are in-sample for the meta-learner.

## Individual base models (test)

- majority: bal-acc 0.3333, F1 0.2067, net 0.0598
- neutral: bal-acc 0.3333, F1 0.0621, net 0.0000
- logistic_regression: bal-acc 0.3582, F1 0.3358, net 0.0243
- random_forest: bal-acc 0.3400, F1 0.3216, net -0.1255
- xgboost: bal-acc 0.3402, F1 0.3199, net -0.0018
- lightgbm: bal-acc 0.3479, F1 0.3469, net -0.0510
- catboost: bal-acc 0.3517, F1 0.3443, net -0.0440
- deep_lstm: bal-acc 0.3582, F1 0.3554, net -0.0623
- deep_gru: bal-acc 0.3554, F1 0.3501, net -0.0092
- deep_tcn: bal-acc 0.3531, F1 0.3435, net -0.1028
- deep_transformer: bal-acc 0.3561, F1 0.3495, net 0.0532

## Stability (primary candidate, test halves)

- test_first_half: bal-acc 0.3388, sim net -0.0308
- test_second_half: bal-acc 0.3390, sim net 0.0296

Interpretation: with all base models at chance level in Phases 5-6, any
ensemble gain here must be read skeptically (val n=120). Test results are
reported untouched; no candidate is approved for live use by this report.
