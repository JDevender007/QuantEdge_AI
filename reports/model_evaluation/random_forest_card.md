# Model Card — random_forest (direction_5)

- **Stage:** experimental (gate reasons: ['validation profit factor 0.9632120019870771 does not exceed 1.2', 'validation cost-aware net return is not positive'])
- **Artifact:** `D:\Projects\QuantEdge-AI\models\random_forest_direction_5_20261212T024725.joblib` sha256 `ede39ea0787784c3…`
- **Train/val/test rows:** 3505/1110/1185 (chronological per symbol, purged+embargoed)
- **Symbols:** RELIANCE, TCS, HDFCBANK, INFY, ICICIBANK
- **Feature version:** v1 | **Labels:** v1

## Metrics (test is reported, never used for selection/approval)

| Split | Accuracy | Balanced acc | Macro F1 | Log loss | Sim net return | Sim profit factor |
|---|---|---|---|---|---|---|
| train | 0.9892 | 0.9918 | 0.9881 | 0.4655 | 19.7609 | 5.450441731685475 |
| val | 0.4730 | 0.3580 | 0.3325 | 0.9659 | -0.0221 | 0.9632120019870771 |
| test | 0.3966 | 0.3094 | 0.2664 | 1.0054 | -0.1914 | 0.7888029515437012 |

## Limitations

- Tiny dataset (247 bars/symbol, 1y daily): estimates are noisy; treat all results as exploratory.
- `close` labels are unadjusted close-to-close; costs are a 0.1%/side proxy, not a broker schedule.
- Features use train-fitted median imputation; all-NaN-in-train features (e.g. sma_200) are dropped by the imputer for this split.
- Simulation is a daily-rebalance proxy, not the Phase 10 event-driven backtester.
- A high score here is NOT evidence of future profitability.
