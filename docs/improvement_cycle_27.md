# Improvement Cycle 27 (2026-12-13): HIGH_VOLATILITY barrier shadow signal

## Rationale

Cycle 25's breakdown found one positive cell: baseline barrier trades
in HIGH_VOLATILITY regime pooled PF 1.35 (+54 bps/trade, 189 trades),
while every other regime lost money. That cell was discovered using
pooled val+test data, so it **cannot** be selected or adopted from
historical data — it can only be validated forward. This cycle wires
it into the paper clock as a *shadow* signal: logged, never traded.

## Implementation

- `src/quantedge/research/shadow.py` — `evaluate_shadow` (fires only
  when causal regime == HIGH_VOLATILITY and barrier model predicts
  take-profit) + append-only JSONL recorder. Pure decision logic.
- `PaperClockRunner` gains optional shadow plumbing
  (`--shadow-barrier-hv` CLI flag; compose paper service enables it
  and mounts `./models`): per cycle, each symbol's latest *complete*
  bar is scored with the latest barrier LogReg artifact
  (feature-aligned via `feature_names_in_`, fundamentals merged by
  timestamp), regime from `benchmark_regimes_v1.parquet`. Records go
  to `reports/paper_trading/shadow_barrier_hv.jsonl`; counts and
  status (`active`/`inactive:<reason>`/`disabled`) are fields on every
  cycle journal entry. A missing/broken artifact disables shadow
  only — the clock itself never fails because of it.
- **No orders are ever created from shadow evaluation** (regression
  test asserts every broker order remains a swing order).

## Tests

- Pure gating: HV+TP fires; other regimes/predictions/model-missing
  return None.
- Runner integration with a fake barrier artifact + HV regime file:
  shadow JSONL written, `shadow_signals=1`, `shadow_status=active`,
  zero shadow-originated orders.

## Forward protocol

Shadow records accumulate from 2026-12-13. After sufficient forward
samples (≥100 shadow signals across varied regimes/dates), evaluate
shadow outcomes with the same faithful barrier simulator semantics
(entry next open, +5%/−3%/20-bar) on *forward* bars only. Adoption,
if ever, requires that forward PF > 1.2 net — historical pooled
numbers are not evidence for promotion.
