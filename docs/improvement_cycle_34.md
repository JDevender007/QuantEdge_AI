# Improvement cycle 34 — PEAD unblocked: refresh tooling + the walk-forward it never had

Date: 2026-12-18 · Trigger: weekend focus approved as "PEAD earnings-data
unblock". Outcome: **KILL** — the data block was already stale (events existed
all along), the refresh tooling is now safe and proven, and PEAD's first real
5-fold walk-forward fails all three promotion gates on both panels.

## 1. Premise check: the "PEAD needs earnings events" block was stale

`improvement_cycle_30.md` §4 justified skipping PEAD with "PEAD needs earnings
events (stays research-only, `enabled: false`)". That claim is **wrong**:

- `data/external/fundamentals_announcement_dates.parquet` has existed since
  cycle 28: **4,577 rows, 77 symbols, 2004-10-10 → 2026-11-13**, built from
  official NSE corporate-announcements timestamps (`fundamentals/nse_filings.py`),
  point-in-time by construction (only `announced_at` is used, never result
  content; board-meeting intimations excluded so nothing precedes the news).
- `strategies/runner.py::_instantiate` has loaded it into `PeadStrategy` since
  cycle 28 — PEAD has run on real events (50 trades).
- The only genuine blocker was that **PEAD never had a proper walk-forward**:
  the cycle-28 corrected report (`pead_event_20261214T114454.json`) has
  `walk_forward_folds: 1`, and cycle 28's §3 walk-forward table contains only
  swing and positional. Its "67 REFINE, t=0.17" verdict came from a single-fold
  run — not the WF5 basis every other family was judged on.

`enabled: false` + the risk engine's `strategy_disabled` gate stay exactly as
they are: PEAD is research-only until it passes gates. It does not.

## 2. Refresh tooling (`fundamentals refresh-dates`)

`fetch_fundamentals` rewrites **all three** fundamentals parquets wholesale —
one failed symbol silently deletes its whole history (the `save_processed`
trap). Announcement dates needed a refresh path that cannot lose data:

- `pipeline.merge_announcement_dates(existing, fetched)` — existing rows are
  **authoritative**: a re-fetch that fails, truncates, or disagrees can only
  add genuinely new `(symbol, period_end)` pairs, never delete or rewrite.
- `pipeline.refresh_announcement_dates(...)` — fetch-only, per-symbol failures
  recorded loudly in the report (`symbols_failed`), stored rows kept as-is.
- CLI: `fundamentals refresh-dates [--symbols ...] [--delay ...]`.

First live run (75 equities, 0.5 s delay): **75/75 fetched, 0 failures,
`rows_added: 0`, `max_announced_at: 2026-11-13 12:20 UTC`.** Zero additions
confirms the max date is not staleness — it is the latest Q2-FY27 results
announcement season; every re-fetched row matched stored history exactly.

Tests: 3 added to `tests/unit/test_fundamentals.py` (merge adds-new/never-
rewrites, empty-fetch keeps history, failed-symbol retains rows).

## 3. The missing test: PEAD under WF5

Command (like-for-like with cycle 30/32 basis):

```
backtest run --strategy pead --research-override --walk-forward-folds 5 \
  --capital 100000 --symbols <75 universe.yaml equities>
```

Costs in every fold (slippage 5 bps, half-spread 2 bps, participation 5%),
2010-01-04 → 2026-12-17, fresh capital per fold, PIT membership filtering
applied (70 signals dropped at the membership gate, as designed).

## 4. Results (gates: |t| ≥ 2, PF > 1.2, PF@2× costs > 1.0)

| run | trades | folds (%) | pos | t | PF | PF@2× | net ₹ | wr |
|---|---|---|---|---|---|---|---|---|
| **PEAD 75-sym WF5** | 79 | −0.24, −0.14, −1.44, +0.40, −0.15 | 1/5 | −1.04 | 0.724 | 0.469 | −1,579 | 0.481 |
| PEAD 50-sym WF5 (sensitivity) | 66 | −0.24, −0.05, −0.76, +0.67, +0.21 | 2/5 | −0.14 | 0.958 | 0.609 | −167 | 0.515 |
| cycle-28 baseline (50-sym, **1 fold**) | 50 | n/a | — | 0.17 | 1.060 | 0.860 | +182 | 0.540 |

Fold windows: 2010–2013, 2013–2016, 2016–2020, 2020–2023, 2023–2026-12-17.

- **Gate verdict: KILL** on the pre-registered panel (75 syms): |t| 1.04 < 2 ✗ ·
  PF 0.724 < 1.2 ✗ · PF@2× 0.469 > 1.0 ✗ — **all three fail**, and the
  50-symbol sensitivity panel fails all three as well.
- The cycle-28 "REFINE" reading was **single-fold optimism**: under WF5 the
  same strategy on the same 50 symbols goes PF 1.060 → 0.958 and negative.
  Deeper history and a wider panel made it worse, not better (75-sym fold 3
  2016–2020 is the damage: −1.44%).

## 5. Mechanism: the drift never arrives

Exit reasons (75-sym, 79 trades): **TIMEOUT 66**, STOP_LOSS 10,
STOP_LOSS_GAP 2, END_OF_DATA 1 — **not one trade hit the 2.5R target**.
Positions enter on the gap, drift or fade for 7 sessions, and time out; the
6% stop catches the rest. With win rate 0.481 and avg win far below 2.5R,
gross expectancy cannot cover 1,043 ₹ of costs (let alone 2×). This is a
hypothesis-level falsification of the PEAD gap-continuation thesis on NSE
daily bars — not a tuning problem.

Per pre-registration: **no promotion, no parameter shopping** (gap %,
volume multiplier, holding bars, R:R stay as filed in `config/strategies/pead.yaml`).

## 6. Files

- `src/quantedge/fundamentals/pipeline.py` — `merge_announcement_dates`,
  `refresh_announcement_dates`
- `src/quantedge/main.py` — `fundamentals refresh-dates` subcommand
- `tests/unit/test_fundamentals.py` — 3 new tests (10 in file)
- Reports: `reports/backtests/pead_event_20261218T114412.json` (75-sym WF5),
  `pead_event_20261218T114620.json` (50-sym WF5 sensitivity),
  `pead_event_20261214T114454.json` (cycle-28 single-fold baseline, for the record)

Suite: 219 passed + 1 skipped (216 baseline + 3 new), ruff clean.
