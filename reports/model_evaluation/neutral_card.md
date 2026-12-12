# Model Card — neutral (direction_5)

- **Stage:** experimental (gate reasons: ['baseline models are never approved for paper trading'])
- **Artifact:** `D:\Projects\QuantEdge-AI\models\neutral_direction_5_20261212T024725.joblib` sha256 `289cc2a0578b7650…`
- **Train/val/test rows:** 3505/1110/1185 (chronological per symbol, purged+embargoed)
- **Symbols:** RELIANCE, TCS, HDFCBANK, INFY, ICICIBANK
- **Feature version:** v1 | **Labels:** v1

## Metrics (test is reported, never used for selection/approval)

| Split | Accuracy | Balanced acc | Macro F1 | Log loss | Sim net return | Sim profit factor |
|---|---|---|---|---|---|---|
| train | 0.0961 | 0.3333 | 0.0585 | 31.2179 | 0.0000 | None |
| val | 0.1099 | 0.3333 | 0.0660 | 30.7426 | 0.0000 | None |
| test | 0.0903 | 0.3333 | 0.0552 | 31.4201 | 0.0000 | None |

## Limitations

- Tiny dataset (247 bars/symbol, 1y daily): estimates are noisy; treat all results as exploratory.
- `close` labels are unadjusted close-to-close; costs are a 0.1%/side proxy, not a broker schedule.
- Features use train-fitted median imputation; all-NaN-in-train features (e.g. sma_200) are dropped by the imputer for this split.
- Simulation is a daily-rebalance proxy, not the Phase 10 event-driven backtester.
- A high score here is NOT evidence of future profitability.
