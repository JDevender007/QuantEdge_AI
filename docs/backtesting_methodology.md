# Backtesting Methodology (Phase 10)

## Event-driven engine (`quantedge.backtesting.engine`)

Per timestamp, in causal order: roll day/week baselines → fill pending
entries at this bar's open → manage exits on this bar → mark closes →
evaluate signals through the **risk engine** → record equity.
No fill can occur at or before its signal bar's close.

- **Fills:** next-bar open adjusted by slippage (5 bps) + half-spread
  (2 bps), adverse-only. Liquidity: at most 5% of the bar's volume fills
  per bar; remainders stay pending (daily) or expire (intraday).
- **Exits:** gap-aware — if the open is already through the stop, exit
  at the open (`STOP_LOSS_GAP`), not the stop price. Same-bar stop+target
  ⇒ stop first. Trailing updates at close, applies next bar. Timeout at
  close of the max-holding bar. Intraday forced exit at 15:15 IST bar.
- **Orders:** client IDs, PENDING → PARTIALLY_FILLED → FILLED/CANCELLED,
  full audit events (SIGNAL, RISK_REJECTION, ORDER_PENDING, FILL, EXIT).

## Costs (`config/costs.yaml` — assumptions, not a tariff)

Per-side brokerage 0.05% capped ₹20, STT (delivery 0.1%/side; intraday
0.025% sell-side), exchange txn 0.00297%, SEBI 0.0001%, stamp duty
(buy-only), GST 18% on brokerage+exchange. Verify current charges
before any paper/live use; results are sensitive to these inputs.

## Metrics

Total/CAGR return, Sharpe, Sortino, max drawdown, Calmar, win rate,
profit factor, avg win/loss, expectancy, trades, avg holding, turnover,
average exposure, total costs, benchmark-relative (vs ^NSEI buy-hold
curve), monthly/yearly returns. VectorBT path is **unavailable** in this
environment (module reports that explicitly); the event engine is primary.

## Real results (event engine, risk-sized — NOT Phase 9 prototype %)

| Run | Capital | Trades | Total return | PF | Max DD |
|---|---|---|---|---|---|
| swing | ₹20,000 | 7 | −0.89% | 0.26 | −1.19% |
| swing | ₹100,000 | 17 | −0.66% | 0.74 | −1.23% |
| swing | ₹500,000 | 17 | −0.70% | 0.77 | −1.38% |
| swing walk-forward (4 folds) | ₹100,000 | 1/2/7/7 | all folds negative (mean −0.22%) | 0–0.92 | — |
| intraday | ₹100,000 | 35 | −0.67% | 0.74 | −1.77% |
| positional (research override) | ₹100,000 | 9 | −0.16% | 0.83 | −1.04% |

Benchmark ^NSEI buy-hold over the swing window: +0.09%. Average swing
exposure is only ~2.6% of equity because 0.25% risk sizing on
₹1,000–3,000 shares with 2×ATR stops yields single-digit quantities.

**Conclusion:** under realistic sizing, fills, and costs, none of the
Phase 9 strategies shows an edge on this sample. The Phase 9 prototype's
positive per-trade percentages assumed full-notional exposure and
2×0.1% flat costs — the event engine supersedes those numbers.

## Stress testing (`tests/stress/`)

Gap-through-stop fills at the (worse) open; missing-calendar bars don't
crash the engine; 60 bars of ±8% daily volatility keep equity finite;
−7% drawdown trips the kill switch and blocks new signals until an
explicit authorized reset.
