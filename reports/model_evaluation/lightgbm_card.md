# Model Card — lightgbm (direction_5)

- **Stage:** experimental (gate reasons: ['validation profit factor 0.8544534012098426 does not exceed 1.2', 'validation cost-aware net return is not positive'])
- **Artifact:** `D:\Projects\QuantEdge-AI\models\lightgbm_direction_5_20261212T024725.joblib` sha256 `534bf888dd8d1f53…`
- **Train/val/test rows:** 3505/1110/1185 (chronological per symbol, purged+embargoed)
- **Symbols:** RELIANCE, TCS, HDFCBANK, INFY, ICICIBANK
- **Feature version:** v1 | **Labels:** v1

## Metrics (test is reported, never used for selection/approval)

| Split | Accuracy | Balanced acc | Macro F1 | Log loss | Sim net return | Sim profit factor |
|---|---|---|---|---|---|---|
| train | 1.0000 | 1.0000 | 1.0000 | 0.0947 | 19.6125 | 5.504531119162124 |
| val | 0.4640 | 0.3524 | 0.3369 | 1.2645 | -0.0751 | 0.8544534012098426 |
| test | 0.4110 | 0.3133 | 0.2854 | 1.5691 | -0.1216 | 0.8573233942946411 |

## Limitations

- Tiny dataset (247 bars/symbol, 1y daily): estimates are noisy; treat all results as exploratory.
- `close` labels are unadjusted close-to-close; costs are a 0.1%/side proxy, not a broker schedule.
- Features use train-fitted median imputation; all-NaN-in-train features (e.g. sma_200) are dropped by the imputer for this split.
- Simulation is a daily-rebalance proxy, not the Phase 10 event-driven backtester.
- A high score here is NOT evidence of future profitability.
