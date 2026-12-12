# Model Card — xgboost (direction_5)

- **Stage:** experimental (gate reasons: ['validation profit factor 0.9124683241274154 does not exceed 1.2', 'validation cost-aware net return is not positive'])
- **Artifact:** `D:\Projects\QuantEdge-AI\models\xgboost_direction_5_20261212T024725.joblib` sha256 `edf05abcad0f6377…`
- **Train/val/test rows:** 3505/1110/1185 (chronological per symbol, purged+embargoed)
- **Symbols:** RELIANCE, TCS, HDFCBANK, INFY, ICICIBANK
- **Feature version:** v1 | **Labels:** v1

## Metrics (test is reported, never used for selection/approval)

| Split | Accuracy | Balanced acc | Macro F1 | Log loss | Sim net return | Sim profit factor |
|---|---|---|---|---|---|---|
| train | 0.9113 | 0.8153 | 0.8537 | 0.4350 | 16.0260 | 4.682314490660914 |
| val | 0.4505 | 0.3424 | 0.3257 | 1.0524 | -0.0470 | 0.9124683241274154 |
| test | 0.4093 | 0.3116 | 0.2835 | 1.2497 | -0.0628 | 0.9326475830449136 |

## Limitations

- Tiny dataset (247 bars/symbol, 1y daily): estimates are noisy; treat all results as exploratory.
- `close` labels are unadjusted close-to-close; costs are a 0.1%/side proxy, not a broker schedule.
- Features use train-fitted median imputation; all-NaN-in-train features (e.g. sma_200) are dropped by the imputer for this split.
- Simulation is a daily-rebalance proxy, not the Phase 10 event-driven backtester.
- A high score here is NOT evidence of future profitability.
