# Improvement Cycle 10 (2026-12-13): no partial daily bars in live drivers

## Bug found (live-vs-backtest drift)

Canonical daily bars are timestamped at session open (09:15 IST =
03:45 UTC). Both live drivers — the paper clock (hourly polls) and
`paper live` (`run_live_cycles`) — processed the newest fetched bar
unconditionally. During market hours that is **today's in-progress
bar**: its close is a partial-day value. Signals generated from it
would diverge from backtest semantics (completed bars only), and
because `processed_ts` advanced to that bar, the completed bar would
never be re-evaluated — the partial-day signal would stand.

## Fix

`bar_is_complete(ts, now)` (in `paper_trading_service.py`): a daily
bar is complete only once its 6h15m session has ended
(`now >= ts + 6h15m`). Both drivers now:

- process only complete bars (prime = latest *complete* bar),
- never advance `processed_ts` past an incomplete bar,
- skip the in-progress bar entirely until close, then process the
  completed bar exactly once (fills keep next-bar-open semantics).

Both runners accept an injectable `now_fn` for deterministic tests.
Regression tests pin the session boundary (6h14m incomplete, 6h15m
complete) and the mid-session-skip → post-close-process flow through
the clock runner. Feature computation is unaffected: indicators are
causal, so complete-bar features do not depend on the partial tail bar.

## Consequence for the live clock

Monday-morning polls will now pass over Monday's partial bar; the
Friday pending MARKET orders fill when the completed Monday bar is
processed after close (at Monday-open paper semantics, as documented).
No signal can be generated from partial-day data in either driver.
