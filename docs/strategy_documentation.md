# Strategy Documentation (Phase 9)

Common interface: `quantedge.strategies.base.BaseStrategy` —
`initialize`, `validate_market_data`, `generate_features`, `generate_signal`,
`estimate_expected_return`, `estimate_risk`, `calculate_position_size`,
`generate_exit_conditions`, `get_strategy_status`. Signals are intentions
only; the Phase 10 risk engine must approve before any paper order.
Configs: `config/strategies/*.yaml`.

Simulation conventions (prototype, superseded by Phase 10 engine):
next-bar-open entries, stop-first on same-bar ambiguity, trailing stop
updated at close, costs 2×cost_per_side in simple-return space,
one open position per symbol.

## Swing (daily, long-only rule v1) — ENABLED for research/paper path

- **Hypothesis:** pullbacks toward EMA20 inside an EMA50 uptrend with
  20-bar momentum intact tend to resume.
- **Entry:** close > EMA50, momentum_20 > 2%, low ≤ 1.01×EMA20 < close,
  RSI 45–75, ATR% < 5%. **Stop:** entry − 2×ATR14. **Target:** 2R.
  **Trailing:** after +1R, stop trails at close − 2×ATR. Max hold 20 bars.
- **Prototype backtest (full 247-bar sample, in-sample — see caveat):**
  61 signals → 20 trades; win rate 45%, PF 1.39, expectancy +0.87%/trade,
  sum of trade nets +17.4% (not a compounded portfolio return).
  Benchmarks over the same bars (mean across symbols): buy-and-hold
  −9.75%, SMA50-timing +4.21%, momentum20-timing −5.92%, cash 0%.
  Regime-filtered variant: 18 trades, PF 1.38.
- **Weaknesses:** 20 trades is tiny; rules were designed on the same sample
  used for evaluation (no untouched holdout yet — Phase 10 walk-forward
  is the arbiter); long-only (no bear capture); gap risk beyond stop
  refills is not modeled; costs are a proxy.

## Intraday (5-minute opening-range breakout) — ENABLED for research

- **Hypothesis:** a close above the first-30-min range high, with price
  above session VWAP, EMA9 > EMA20, and relative volume ≥ 1, continues
  intraday. One entry/day/symbol. Entry cutoff 14:30 IST, forced exit
  15:15 IST. Stop: min(entry − 1.5×ATR, OR low); target 2R.
- **Data:** real Yahoo 5m bars via Phase 2 pipeline, 1mo window
  (Yahoo rejects 5m ranges beyond 60 days — verified by 422 error),
  ~1,556 processed bars/symbol over ~21 sessions.
- **Prototype backtest:** 50 trades, win rate 50%, PF 1.39,
  expectancy +0.11%/trade, 42/50 exits forced at 15:15.
- **Weaknesses:** 21 sessions only; intraday cost proxy (0.05%/side) is
  not a broker schedule (STT/exchange charges differ intraday vs delivery);
  no intraday benchmark computed yet; opening-range definitions use
  completed bars only (no forming-candle entries).

## Positional (daily, long-only) — DISABLED by default

Momentum-60 + EMA100 trend + benchmark relative strength; stop 3×ATR,
target 3R, max hold 60 bars, trailing after 1R. No fundamentals are used
(no point-in-time fundamentals pipeline exists) — quality claims would
be fabricated, so v1 is price-only.
Research-override backtest: 12 trades, PF 0.61, expectancy −1.65% —
negative, consistent with staying disabled. Needs more years of daily
data (247 bars barely covers SMA100/60-bar windows) before any judgement.

## Scalping — HARD DISABLED

`ScalpingStrategy` always reports
`scalping_disabled_missing_tick_data` regardless of config. Requirements
before reconsideration: licensed tick data, market depth (bid/ask +
quantities), spread/slippage/queue-position modelling, partial fills,
latency measurement, broker execution review. Candles are never used
to simulate scalping fills.

## Strategy selector (`strategies/selector.py`)

Inputs: causal rule-regime label, realized vol, data freshness, manual
enablement, intraday session state. NO_TRADE is first-class: stale data,
bear-trend long stand-aside, and high-volatility reduction (swing only,
0.5×) are explicit. Scalping enablement in config is ignored by design.
Selection never uses recent returns alone.

## Next

Phase 10 replaces the prototype simulator with the event-driven engine
(order lifecycle, realistic fills/costs) and re-evaluates swing/intraday
walk-forward and by regime, behind the central risk engine.
