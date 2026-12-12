# Model Card — majority (direction_5)

- **Stage:** experimental (gate reasons: ['baseline models are never approved for paper trading'])
- **Artifact:** `D:\Projects\QuantEdge-AI\models\majority_direction_5_20261212T024725.joblib` sha256 `fa4256999ac715e6…`
- **Train/val/test rows:** 3505/1110/1185 (chronological per symbol, purged+embargoed)
- **Symbols:** RELIANCE, TCS, HDFCBANK, INFY, ICICIBANK
- **Feature version:** v1 | **Labels:** v1

## Metrics (test is reported, never used for selection/approval)

| Split | Accuracy | Balanced acc | Macro F1 | Log loss | Sim net return | Sim profit factor |
|---|---|---|---|---|---|---|
| train | 0.4913 | 0.3333 | 0.2196 | 17.5699 | 0.1245 | 1.0611235376443275 |
| val | 0.4378 | 0.3333 | 0.2030 | 19.4164 | -0.0442 | 0.9510109655414417 |
| test | 0.3983 | 0.3333 | 0.1899 | 20.7816 | -0.1298 | 0.8881924283763234 |

## Limitations

- Tiny dataset (247 bars/symbol, 1y daily): estimates are noisy; treat all results as exploratory.
- `close` labels are unadjusted close-to-close; costs are a 0.1%/side proxy, not a broker schedule.
- Features use train-fitted median imputation; all-NaN-in-train features (e.g. sma_200) are dropped by the imputer for this split.
- Simulation is a daily-rebalance proxy, not the Phase 10 event-driven backtester.
- A high score here is NOT evidence of future profitability.
