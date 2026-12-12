# Model Card — catboost (direction_5)

- **Stage:** experimental (gate reasons: ['validation profit factor 0.9569613942926369 does not exceed 1.2', 'validation cost-aware net return is not positive'])
- **Artifact:** `D:\Projects\QuantEdge-AI\models\catboost_direction_5_20261212T024725.joblib` sha256 `2c46e88ff8ddf019…`
- **Train/val/test rows:** 3505/1110/1185 (chronological per symbol, purged+embargoed)
- **Symbols:** RELIANCE, TCS, HDFCBANK, INFY, ICICIBANK
- **Feature version:** v1 | **Labels:** v1

## Metrics (test is reported, never used for selection/approval)

| Split | Accuracy | Balanced acc | Macro F1 | Log loss | Sim net return | Sim profit factor |
|---|---|---|---|---|---|---|
| train | 0.8536 | 0.8907 | 0.8345 | 0.6993 | 10.3716 | 3.9557539493702283 |
| val | 0.4559 | 0.3628 | 0.3595 | 1.0065 | -0.0245 | 0.9569613942926369 |
| test | 0.3814 | 0.3099 | 0.2870 | 1.0850 | -0.0726 | 0.9150791584913709 |

## Limitations

- Tiny dataset (247 bars/symbol, 1y daily): estimates are noisy; treat all results as exploratory.
- `close` labels are unadjusted close-to-close; costs are a 0.1%/side proxy, not a broker schedule.
- Features use train-fitted median imputation; all-NaN-in-train features (e.g. sma_200) are dropped by the imputer for this split.
- Simulation is a daily-rebalance proxy, not the Phase 10 event-driven backtester.
- A high score here is NOT evidence of future profitability.
