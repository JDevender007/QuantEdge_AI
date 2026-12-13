# Improvement Cycle 8 (2026-12-13): paper-clock audit trail + first forward review

## Forward review #1 (2026-12-13, first hours of live clock)

State inspection of `reports/paper_trading/clock_state.json` after
several hourly cycles:

- 10 PENDING swing MARKET buys (ASIANPAINT, BSE, HDFCBANK, ITC,
  KOTAKBANK, M&M, POWERGRID, SBIN, SUNPHARMA, TATACONSUM) created at the
  Fri 2026-12-11 bar close; correctly unfilled over the weekend — paper
  fills occur on the *next* processed bar (Mon 2026-12-14 open semantics).
  Cash ₹100,000 untouched, no positions, no closed trades, kill switch
  inactive, feed ok.
- `processed_ts` correctly persists for all 50 symbols at the Dec-11 bar.

## Audit-trail gaps found and fixed

1. **Incidents/journal/equity rows were not persisted** in snapshots —
   every container restart silently reset the audit history. They are
   now part of `snapshot_state`/`restore_state` (backward-compatible).
2. **No durable per-cycle evidence during continuous runs** — cycle
   reports existed only in memory until a run ended (potentially weeks).
   The clock now appends one JSON line per cycle (ok or error) to
   `reports/paper_trading/paper_clock_<run_id>_cycles.jsonl`.
3. **SIGTERM killed the clock abruptly** (docker stop): reports/snapshot
   finalization was skipped. A SIGTERM handler now routes into the
   graceful `KeyboardInterrupt` path (snapshot + reports written,
   previous handler restored).

Regression tests: cycles-journal contents, incident/journal/equity
persistence across snapshot-restore, SIGTERM handler behavior.
Verified live: after recreating `quantedge-paper`, the cycles journal
appeared within the first cycle and the snapshot carries
incidents/journal forward.

## Evidence status

Forward evidence remains **pre-trading** (weekend; first fills expected
Mon 2026-12-14). The 8–12 week protocol clock effectively starts then.
Weekly reviews will use the cycles journals + persisted incidents to
track feed failures, kill-switch events, pending-order aging, and
realized-vs-simulated drift.
