# Model Card — logistic_regression (direction_5)

- **Stage:** experimental (gate reasons: ['validation profit factor 0.8112216015421887 does not exceed 1.2', 'validation cost-aware net return is not positive'])
- **Artifact:** `D:\Projects\QuantEdge-AI\models\logistic_regression_direction_5_20261212T024725.joblib` sha256 `1b8cc0aaefdce9f9…`
- **Train/val/test rows:** 3505/1110/1185 (chronological per symbol, purged+embargoed)
- **Symbols:** RELIANCE, TCS, HDFCBANK, INFY, ICICIBANK
- **Feature version:** v1 | **Labels:** v1

## Metrics (test is reported, never used for selection/approval)

| Split | Accuracy | Balanced acc | Macro F1 | Log loss | Sim net return | Sim profit factor |
|---|---|---|---|---|---|---|
| train | 0.4425 | 0.4462 | 0.4037 | 1.0490 | 0.3915 | 1.259012165079817 |
| val | 0.3568 | 0.3903 | 0.3266 | 1.1269 | -0.0941 | 0.8112216015421887 |
| test | 0.3181 | 0.3067 | 0.2717 | 1.1711 | -0.1934 | 0.7406983952594216 |

## Limitations

- Tiny dataset (247 bars/symbol, 1y daily): estimates are noisy; treat all results as exploratory.
- `close` labels are unadjusted close-to-close; costs are a 0.1%/side proxy, not a broker schedule.
- Features use train-fitted median imputation; all-NaN-in-train features (e.g. sma_200) are dropped by the imputer for this split.
- Simulation is a daily-rebalance proxy, not the Phase 10 event-driven backtester.
- A high score here is NOT evidence of future profitability.
