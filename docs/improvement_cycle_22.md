# Improvement Cycle 22 (2026-12-13): reproducibility audit (swing backtest rerun)

## Method

Re-ran the committed PIT swing event backtest
(`reports/backtests/swing_event_20261213T095649.json`, cycle 4) with
identical parameters (75 PIT symbols, ₹100,000, current code + data)
and compared headline metrics.

## Result

| Metric | Committed (cycle 4) | Rerun (cycle 22) |
|---|---|---|
| Trades | 253 | 253 |
| Total return | −1.9107% | −2.0829% |
| Profit factor | 0.9360 | 0.9302 |
| Win rate | 46.25% | 44.66% |

Same trade count and signal set; small return drift fully explained
by the cycle-5 fix that landed after that report was generated:
trailing-stop ATR conversion to raw scale in the event engine
(`backtesting/engine.py`, commit `9990512`). The conversion changed
trailing-stop exits on split-affected symbols (win rate −1.6pp,
return −17 bps) — the rerun numbers are the corrected ones, and the
verdict is unchanged (PF 0.93, no edge). No other drift: data files,
features (v4), signals, and cost model reproduce identically.

New artifact: `reports/backtests/swing_event_20261213T152437.json`.
