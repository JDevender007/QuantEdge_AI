# Phase 8 Ensemble Report

- Eligible models (val bal-acc > majority 0.3333): logistic_regression, random_forest, xgboost, lightgbm, catboost, deep_lstm, deep_gru, deep_tcn, deep_transformer
- Gate (primary weighted_calibrated, validation only): {'approved_for_paper': False, 'reasons': ['validation profit factor 0.9635204119768045 does not exceed 1.2', 'validation cost-aware net return is not positive'], 'based_on': 'validation only (primary candidate = weighted_calibrated)'}
- Disagreement (test): {'n_models': 9, 'prediction_agreement_rate': 0.07396651861974718, 'mean_pairwise_kl': 0.05390279439785043, 'mean_prob_std': 0.06361953483270556}

## Candidates (test is reporting only; selection used validation)

| Candidate | Val bal-acc | Val LL* | Test bal-acc | Test F1 | Test net | PF |
|---|---|---|---|---|---|---|
| equal_weight | 0.3583 | 1.0192714739570514 | 0.3517 | 0.3458 | -0.0308 | 0.9743210980940413 |
| weighted_calibrated | 0.3510 | 0.9422321585935165 | 0.3409 | 0.3177 | -0.0424 | 0.9724398088430729 |
| stacking_calibrated | 0.3997 | 1.0856308260530132 | 0.3683 | 0.3381 | -0.0626 | 0.9157527521462996 |
| regime_aware_calibrated | 0.3795 | 1.0727219949148847 | 0.3579 | 0.3475 | -0.1240 | 0.8609891936133778 |
| weighted_calibrated_rejected | 0.3510 | 0.9422321585935165 | 0.3409 | 0.3177 | -0.0424 | 0.9724398088430729 |

*Stacking val metrics are in-sample for the meta-learner.

## Individual base models (test)

- majority: bal-acc 0.3333, F1 0.2073, net 0.0732
- neutral: bal-acc 0.3333, F1 0.0621, net 0.0000
- logistic_regression: bal-acc 0.3672, F1 0.3377, net -0.0803
- random_forest: bal-acc 0.3365, F1 0.3171, net -0.1806
- xgboost: bal-acc 0.3409, F1 0.3177, net -0.0424
- lightgbm: bal-acc 0.3520, F1 0.3510, net -0.0741
- catboost: bal-acc 0.3550, F1 0.3485, net -0.1034
- deep_lstm: bal-acc 0.3527, F1 0.3439, net -0.0352
- deep_gru: bal-acc 0.3574, F1 0.3581, net -0.0378
- deep_tcn: bal-acc 0.3508, F1 0.3465, net -0.1266
- deep_transformer: bal-acc 0.3530, F1 0.3493, net -0.0687

## Stability (primary candidate, test halves)

- test_first_half: bal-acc 0.3414, sim net -0.0513
- test_second_half: bal-acc 0.3380, sim net 0.0086

Interpretation: with all base models at chance level in Phases 5-6, any
ensemble gain here must be read skeptically (val n=120). Test results are
reported untouched; no candidate is approved for live use by this report.
