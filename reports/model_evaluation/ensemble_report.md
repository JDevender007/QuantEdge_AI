# Phase 8 Ensemble Report

- Eligible models (val bal-acc > majority 0.3333): logistic_regression, random_forest, xgboost, lightgbm, catboost, deep_lstm, deep_gru, deep_tcn, deep_transformer
- Gate (primary weighted_calibrated, validation only): {'approved_for_paper': False, 'reasons': ['validation profit factor 0.8749693480813724 does not exceed 1.2', 'validation cost-aware net return is not positive'], 'based_on': 'validation only (primary candidate = weighted_calibrated)'}
- Disagreement (test): {'n_models': 9, 'prediction_agreement_rate': 0.08364629566404916, 'mean_pairwise_kl': 0.0549690586189142, 'mean_prob_std': 0.06375130006054805}

## Candidates (test is reporting only; selection used validation)

| Candidate | Val bal-acc | Val LL* | Test bal-acc | Test F1 | Test net | PF |
|---|---|---|---|---|---|---|
| equal_weight | 0.3600 | 1.0281058663269476 | 0.3535 | 0.3497 | 0.0588 | 1.0723984301666012 |
| weighted_calibrated | 0.3406 | 0.9488372670394395 | 0.3462 | 0.3261 | -0.0535 | 0.9617412655171012 |
| stacking_calibrated | 0.3887 | 1.088532710074518 | 0.3661 | 0.3319 | -0.0449 | 0.9343790435640451 |
| regime_aware_calibrated | 0.3747 | 1.0705799357967996 | 0.3623 | 0.3510 | -0.0799 | 0.9107172660502999 |
| weighted_calibrated_rejected | 0.3496 | 0.9488372670394395 | 0.3519 | 0.3476 | -0.0612 | 0.9538733655875058 |

*Stacking val metrics are in-sample for the meta-learner.

## Individual base models (test)

- majority: bal-acc 0.3333, F1 0.2067, net 0.0598
- neutral: bal-acc 0.3333, F1 0.0621, net 0.0000
- logistic_regression: bal-acc 0.3663, F1 0.3292, net -0.0455
- random_forest: bal-acc 0.3375, F1 0.3201, net -0.1499
- xgboost: bal-acc 0.3462, F1 0.3261, net -0.0535
- lightgbm: bal-acc 0.3512, F1 0.3521, net -0.1126
- catboost: bal-acc 0.3629, F1 0.3545, net -0.0780
- deep_lstm: bal-acc 0.3563, F1 0.3567, net -0.0059
- deep_gru: bal-acc 0.3718, F1 0.3705, net 0.1490
- deep_tcn: bal-acc 0.3558, F1 0.3511, net 0.0532
- deep_transformer: bal-acc 0.3565, F1 0.3429, net -0.0606

## Stability (primary candidate, test halves)

- test_first_half: bal-acc 0.3460, sim net -0.0453
- test_second_half: bal-acc 0.3428, sim net -0.0090

Interpretation: with all base models at chance level in Phases 5-6, any
ensemble gain here must be read skeptically (val n=120). Test results are
reported untouched; no candidate is approved for live use by this report.
