# Paper Trading (Phase 11)

Simulated only — no real broker, no real orders, no credentials anywhere.
Live broker adapters are Phase 12.

## Components

- `execution/base_broker.py` — provider-independent broker contract.
- `execution/paper_broker.py` — PaperBroker: market/limit/stop orders,
  next-bar-open fills with slippage/spread, participation-capped partial
  fills, cash/holdings checks, **idempotent client order IDs** (duplicates
  return the existing order and are counted), disconnect behaviour
  (fills nothing, submissions raise `BrokerError`).
- `execution/order_manager.py` — signal → risk engine → MARKET entry →
  attached STOP_LOSS + LIMIT target (OCO: first fill cancels sibling),
  trailing-stop modification, max-holding timeout force-exit, intraday
  forced exit. Every submission passes `RiskEngine.evaluate()` first.
- `execution/reconciliation.py` — independent positions recomputation
  from the broker's own fill ledger vs the live position book.
- `services/paper_trading_service.py` — bar-by-bar driver with two modes:
  - **replay:** bounded historical session over processed bars.
  - **live cycles:** poll an injected fetcher (Yahoo in CLI) for N cycles;
    first cycle primes history and processes only the latest bar;
    later cycles process only new bars. Fetch failures are incidents,
    never crashes, and mark data stale for the risk gate.
- Signal sources: Phase 9 rule strategies, or the Phase 8 ensemble via
  `services/model_inference.EnsembleSignalProvider` (loads the ensemble
  artifact + eligible ML/deep artifacts; fails fast if any are missing).

## Runs performed (2026-12-11)

| Session | Source | Trades (closed) | Return @₹100k | Reconciliation |
|---|---|---|---|---|
| swing replay (247 bars × 5) | rule | 16 | −0.63% | ok |
| swing replay, last 150 bars | ensemble | 19 | +0.45% | ok |
| live, 1 cycle (priming) | rule | 0 (1 pending) | 0.00% | ok |

Reports + JSONL journals: `reports/paper_trading/paper_<run>_report.{json,md}`.

## Incident drills (all pass, `paper drill`)

1. **Duplicate prevention:** resubmitting the same signal is rejected
   (`duplicate_pending_order`); broker layer also dedupes by client ID.
2. **Broker disconnect:** submissions raise `broker_disconnected`,
   zero orders created; fills halt until reconnect.
3. **Feed interruption:** fetcher raising mid-run → incident recorded,
   health reports `data_feed_ok=false`, service continues safely.
4. **Kill switch:** manual trip cancels pending orders; new signals are
   rejected (`kill_switch_active`) until an explicit authorized reset.

## Fidelity caveats (honest)

- Protective stop/target orders attach after the entry fills, so a
  same-bar stop-out after entry fills on the NEXT bar in paper mode
  (the Phase 10 event engine remains the authoritative backtester).
- Live mode uses delayed Yahoo bars (research source), not a licensed
  real-time feed. Latency is fetch-cycle granularity, not measured ms.
- Daily-bar completeness guard (cycle 10): live drivers never process
  the current session's in-progress bar (partial close); a bar counts
  only after session close (open + 6h15m), matching backtest semantics.
- Costs/slippage are the Phase 10 configurable assumptions.

## Live clock status (2026-12-13)

The paper clock is **running** in Docker (`quantedge-paper`, compose
`paper` profile, hourly interval, `--cycles 0` continuous, `--resume`
from the bind-mounted state snapshot). First live start exposed two bugs, both fixed + regression
tested: (1) resume priming treated missing per-symbol timestamps as
"process all history", replaying full history and legitimately tripping
the drawdown kill switch — priming is now per-symbol (latest bar only
for unseen symbols); (2) trailing-stop modification crashed on orders
cancelled by the kill switch — bracket handling now guards cancelled
orders. Container health is `healthy`, monitoring `ok`. Since cycle 8
the clock also persists incidents/journal/equity rows across restarts,
appends a per-cycle journal (`paper_clock_<run_id>_cycles.jsonl`) during
continuous runs, and finalizes snapshot + reports on SIGTERM
(docs/improvement_cycle_8.md).

## Operational protocol (8–12 weeks)

The system above is the machinery; the calendar evaluation cannot be
compressed honestly inside a development session. Required protocol
before any live consideration: run `paper live` continuously (scheduler
is Phase 13 deployment) for **8–12 weeks**, reviewing daily reports,
reconciliation status, incident log, and realized-vs-simulated fill
drift weekly. Since cycle 9, `quantedge paper review` generates that
weekly evidence summary (cycles journals + snapshot) as JSON + markdown
(`docs/improvement_cycle_9.md`). Any unexplained mismatch, repeated feed failure, or
kill-switch trip pauses the evaluation clock until root-caused.
No Phase 11 result in this repo should be read as completing that period.
