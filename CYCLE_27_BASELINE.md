# CYCLE_27_BASELINE

Date: 2026-12-19 · Project: QuantEdge AI · Branch: `research/cycle-27` · HEAD: `a14358c`
(`Momentum portfolio walk-forward: KILL at portfolio level`) · `main`: `5e4c3f6` (untouched).

## 1. Git state at Phase 0

- Working tree: **clean** (0 uncommitted changes) - nothing to preserve.
- Branch `research/cycle-27` created from `research/cycle-26` (`a14358c`).
- `main` verified at `5e4c3f6` and never checked out.
- Experiment tree created: `experiments/cycle_27/{configs,datasets,features,models,predictions,backtests,validation,reports,logs}`.

## 2. Baseline research findings (read from the Cycle 26 records)

Sources: `CYCLE_26_COMPARISON.md`, `CYCLE_26_EXPERIMENT_REGISTER.md`, `P5_META_LABELING.md`,
`INTRADAY_EVENT_RESEARCH.md`, `LONG_HORIZON_PORTFOLIO.md`, `RESEARCH_ROADMAP.md`,
`EXPERIMENT_REGISTER.md`, `p9_statistical_validation.{md,json}`, `p3_validation.json`.

- **No strategy family has passed final promotion gates.** Every pre-registered gate failed.
- **Meta-labeling**: no repeatable net improvement (LR retained test expectancy −22 bps,
  CI −42..−1.5; LGBM/CatBoost CIs include 0 on 23-77 trades).
- **Intraday events**: all 7 hypotheses net −18.7..−23.4 bps/trade with CIs below zero.
- **Momentum portfolio**: cohort-level DSR 0.957 was killed at the portfolio level -
  CAGR 8.9-9.1% vs NIFTY 11.4%, Sharpe 0.59-0.60 vs 0.76, DSR 0.61, excess CI includes 0.
- **Cross-sectional ranking (P6)**: statistically confirmed (IC 0.035/0.029) but FRAGILE
  after multiple-testing adjustment (DSR 0.903/0.867) and economically insufficient.
- **Paper trading continues** (equity INR 99,967.72 at the last snapshot, 7 positions);
  **live trading disabled** (`live_trading_enabled: false`).

## 3. Data assets available locally

| Asset | Coverage | Notes |
|---|---|---|
| Daily bars | 75+ symbols, 2010→2026-12-17 | Yahoo, free; processed parquet |
| Feature sets | `_1d_v4` (76 cols) for 500+ symbols; `_1d_v1` legacy (mutated - do not use) | v4 is the default path |
| PIT membership | `config/universe_history.csv` (98 symbols, NIFTY 50 history) | survivorship caveat documented |
| Fundamentals | annual/quarterly + announcement dates (`data/external/`) | PIT via announcement dates |
| News archive | 66,715 articles, 2019-2026, all 50 symbols | NSE + RSS + Yahoo |
| Intraday bars | 5m, 75 symbols, 21 sessions (2026-11-19..12-18) | Yahoo 60-day window; no 15m |
| Regime labels | `benchmark_regimes_v1.parquet` (rule, KMeans, HMM) | attribution caveat for `regime_rule` |
| Benchmarks | NIFTY 50 (`IDX_NSEI`), India VIX | **No NIFTY 500** |

Not available (documented, not fabricated): NIFTY 500 bars, sector mapping, PIT valuation
multiples, delisted-security prices, and any futures/options data (to be audited in Phase 4).

## 4. Reusable infrastructure

- **Models** (`src/quantedge/models/`): dataset loader with provenance, runner with input hashing,
  classifiers (LR, RF, XGB, LGBM, CatBoost), walk-forward, registry/artifact lookup.
- **Research** (`src/quantedge/research/`): calibration, cross-section toolkit, factor portfolios
  (incl. overlapping-tranche simulator), intraday event harness, liquidity/market features,
  meta-labeling utilities, validation statistics (block bootstrap, DSR, PBO).
- **Backtesting** (`src/quantedge/backtesting/`): event engine, cost model (verified schedule +
  conservative preset), execution simulator with participation caps, portfolio simulator
  (`Portfolio`/`Position` with entry/exit fills), walk-forward, reports.
- **Risk** (`src/quantedge/risk/`): engine, daily limits, exposure limits, kill switch,
  position sizing (with optional liquidity cap), risk checks, stop loss.
- **Services**: paper trading service, paper clock; Docker/PostgreSQL deployment.

## 5. Cost configuration

`config/costs.yaml` = verified NSE/discount-broker schedule (2026-12-18): delivery brokerage 0,
STT 0.1%/side, exchange 0.00307%, SEBI ₹10/crore, stamp 0.015% buy, sell-side DP ₹15.34,
GST on brokerage+SEBI+exchange; slippage 5 bps/side + 2 bps half-spread.
`config/costs_conservative.yaml` preserves the pre-2.0 assumptions for promotion gates
(`QUANTEDGE_COST_PRESET=conservative`).

## 6. Risk configuration (verified `config/risk.yaml` - matches the stated assumptions)

₹20,000 initial equity · risk/trade 0.25% · max 0.5% · daily loss 1% · weekly 2% ·
max drawdown 5% shutdown · max 2 open positions · no leverage · no derivatives ·
live trading disabled · paper enabled.

## 7. Test suite

`py -3.12 -m pytest` on `research/cycle-27` @ `a14358c`: **264 passed, 1 skipped** (136 s).
`ruff check src tests scripts`: clean.

## 8. Phase 0 acceptance checklist

- [x] Git state inspected; clean tree; nothing to preserve.
- [x] Latest commit verified; `main` untouched.
- [x] Cycle 26 reports and statistical validation reports read.
- [x] Cost configurations and portfolio/risk modules inspected.
- [x] Existing test suite run (264 passed, 1 skipped).
- [x] Branch `research/cycle-27` created.
- [x] `experiments/cycle_27/` structure created.
- [x] `CYCLE_27_BASELINE.md` created.

## 9. Planned Cycle 27 phases (for approval; not started)

| Phase | Focus | Compute |
|---|---|---|
| 1 | Portfolio allocation intelligence (EW/risk parity/min-var/HRP, factors, adaptive, 4 capital tiers, weekly→semiannual) | Medium: covariance math + the existing tranche simulator |
| 2 | Volatility forecasting (HistVol, EWMA, GARCH family, ML regressors, conformal; 1/5/20d + downside + portfolio) | Medium-high: arch library availability to verify |
| 3 | Portfolio risk intelligence (vol targeting, ES/CVaR, concentration, heat, crash simulations) | Medium |
| 4 | Derivatives data feasibility audit | Low (read-only audit; no purchases) |
| 5 | Regime-aware allocation | Medium |
| 6 | Statistical validation of any survivor (DSR/PBO/bootstrap) | Low-medium |

**Phase 0 is complete. Stopping here per the execution control; awaiting approval before Phase 1
(portfolio allocation intelligence).**
