# Label Generation (Phase 4, v1)

Config: `config/labels.yaml`. Code: `src/quantedge/labels/`
(`generation.py`, `validation.py`, `splits.py`, `pipeline.py`).

## Targets generated per bar t

| Column(s) | Definition |
|---|---|
| `future_return_{1,3,5,10,20}` | `close_{t+h}/close_t - 1` (close-to-close entry convention) |
| `direction_{h}` | +1 / 0 / −1 vs per-bar threshold `max(0.002, 0.25·σ20)` where σ20 = causal rolling std of log returns. The 0.20% base is a **research cost assumption**, not a broker schedule. |
| `future_realized_vol_20` | Std of log returns arriving at t+1…t+20 |
| `barrier_label` | Triple barrier: TP +5% / SL −3% / max 20 bars. Same-bar double touch ⇒ stop first (conservative). Fill assumed **at** barrier price (no overshoot/slippage — Phase 10 backtester will refine). |
| `barrier_exit_bars`, `barrier_exit_return`, `barrier_reason` | Exit timing/return/reason (`TAKE_PROFIT`, `STOP_LOSS`, `STOP_LOSS_AMBIGUOUS`, `TIMEOUT`, `INSUFFICIENT_FUTURE`) |
| `end_idx_*`, `max_label_end_idx` | Positional index where each label window ends — the input to purging |
| `entry_close`, `direction_threshold` | Entry reference and threshold audit trail |

Rows without a complete future window are NaN / `INSUFFICIENT_FUTURE`,
never fabricated. Direction warmup (first 20 bars) is NaN because σ20 is
undefined there.

## Splits: purge + embargo (`labels/splits.py`)

Random shuffling is forbidden. `chronological_split` (60/20/20 default):
a train (val) sample is kept only if `label_end < next_segment_start`
(purge), and the first `embargo_bars` of val/test are dropped.
`walk_forward_splits` provides expanding-window folds with the same
guarantees. `assign_split_column` marks purged/embargoed rows `dropped`.

Real-data example (RELIANCE, n=247, h_max=20): boundaries (148, 197) →
train 128, val 24, test 45, dropped 50. Overlap: consecutive h=20 labels
overlap 100% of pairs (mean 20 bars) — which is exactly why purging is
mandatory before any model training in Phase 5.

## Validation

`validate_labels` recomputes every future return and direction label
from source bars, recomputes barriers, checks 1:1 timestamp alignment,
and reports distributions + overlap. Generation fails closed
(`DataQualityError`, nothing saved) if validation is not `pass`.
A tampered-label test proves the validator catches corruption.
Leakage test: truncating future bars cannot change earlier labels.

## Deferred (later phases)

- Risk-class labels (needs a validated risk definition, Phase 9/10).
- Executable entry pricing (next-bar open) — backtester concern (Phase 10).
- Intraday horizons (6/12 bars) once intraday data is collected (Phase 9).
