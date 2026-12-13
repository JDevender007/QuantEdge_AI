# QuantEdge AI

Research-driven algorithmic trading research platform for Indian equity
markets (NSE / BSE), base currency INR. Initial research capital ₹20,000
(max ₹25,000 in Phase 1 config validation).

> **Status: Phases 1–13 + improvement cycles 1–5 complete (169 tests pass); paper clock running in Docker.**
> Full stack: data (10y PIT, NIFTY-50) → features v4 (adjusted, +VIX, +fundamentals) → labels → ML/deep/
> ensemble/walk-forward → strategies → risk engine → event backtester →
> paper broker/service → Kite adapter (non-live) → Docker deployment.
> **Still no validated edge** — PIT + fundamentals reruns confirm it
> (docs/fundamentals.md). Open by design: scalping tick data, live
> compliance items, 8–12wk paper clock.
> **Cannot place real orders.**

## Design principles (non-negotiable)

- No fabricated data, results, or broker responses; no future-information
  leakage; no random shuffling of chronological time series.
- Transaction costs (brokerage, taxes/fees, spread, slippage) in every
  meaningful backtest (later phases).
- No model submits orders directly; every order must pass a central risk
  engine (later phases). Paper trading before any live consideration.
- Secrets never in source code or Git history (`.env` is git-ignored).
- Research / paper / live environments strictly separated.

## Architecture (target)

`Data -> Validation -> Storage (Parquet/PostgreSQL) -> Features -> Labels ->
Models -> Ensemble -> Regime -> Strategy -> Portfolio -> RiskEngine ->
BrokerAdapter -> OrderManager -> Reconciliation -> Monitoring/Audit`

See [docs/architecture.md](docs/architecture.md) for the Phase 1 boundary and
what is deliberately **not** built yet.

## Environment used for Phase 1

| Item | Value |
|---|---|
| Machine | ASUS ROG Strix G17, Ryzen 7 6800HS, RTX 3050 Laptop (4 GB) |
| OS / shell | Windows 11 / PowerShell |
| Python | **3.12.x** via `py -3.12` (the default `python` on this machine is 3.13 — do not use it for this project) |
| Packages | Shared user environment `D:\Environment\Python_Environment\userbase` — **no per-project `.venv`** (standing local policy) |
| Git | 2.55.x |

## Setup (PowerShell, from repo root)

```powershell
cd D:\Projects\QuantEdge-AI
py -3.12 --version
py -3.12 -m pip install --user -r requirements.txt -r requirements-dev.txt
py -3.12 scripts/check_environment.py
```

All Phase 1+2 dependencies (pydantic, pydantic-settings, PyYAML, pandas,
pyarrow, requests, pytest, ruff) may already exist in the shared
environment; `pip install --user` is then a no-op. Do **not** create a
`.venv` in this repo.

Tests run against `src/` via pytest's `pythonpath` setting, so an editable
install is optional:

```powershell
py -3.12 -m pip install --user -e .        # optional, registers `quantedge` script
$env:PYTHONPATH = "src"                     # alternative if not installed
py -3.12 -m quantedge system health
py -3.12 -m quantedge system config
py -3.12 -m quantedge data download --period 1y   # Phase 2 ingestion (config/universe.yaml)
py -3.12 -m quantedge data validate               # validate processed Parquet
py -3.12 -m pytest
py -3.12 -m ruff check src tests scripts
```

## Configuration

- `config/app.yaml` — environment (`dev|research|paper|live`), log level,
  timezones (`Asia/Kolkata` exchange, `UTC` canonical), trading toggles.
- `config/labels.yaml` — label horizons, direction thresholds, triple barriers, splits.
- `config/models.yaml` — Phase 5 target/symbols/cost assumption/approval gate.
- `config/database.yaml` — database URL (env `QUANTEDGE_DATABASE_URL`
  overrides; default local SQLite `data/quantedge.db`). See docs/database.md.
- `config/risk.yaml` — initial equity ₹20,000; risk/trade 0.25% (max 0.50%);
  daily loss limit 1%; weekly 2%; drawdown shutdown 5%; max 2 open
  positions; leverage/derivatives/live/scalping **off**.
- Config directory override: `--config-dir <path>` or `QUANTEDGE_CONFIG_DIR`.
- Validation is fail-closed: live trading, leverage, derivatives, scalping,
  disabling mandatory execution gates, `risk_per_trade > max_risk_per_trade`,
  or unknown keys all raise `ConfigError` and exit code 2.

## CLI (Phases 1-2)

```
python -m quantedge system health   # validated config + environment JSON, exit 0
python -m quantedge system config   # validated configuration JSON, exit 0
python -m quantedge data download [--symbols RELIANCE,TCS] [--period 1y]
python -m quantedge data validate   # validate processed Parquet, exit 0/2
python -m quantedge db init         # create DB tables (idempotent)
python -m quantedge db sync         # processed Parquet -> DB (idempotent)
python -m quantedge features build [--database-url URL]  # feature datasets v1
python -m quantedge labels generate                      # labels v1 (validated)
python -m quantedge models train [--model lightgbm]      # Phase 5 (default all)
python -m quantedge models evaluate --artifact models/<file>.joblib
python -m quantedge models compare                       # latest run summary (JSON)
python -m quantedge models deep-train [--model lstm] [--seq-len 20] [--device cuda]
python -m quantedge news collect [--scorer finbert]
python -m quantedge news build-features
python -m quantedge news evaluate-incremental
python -m quantedge regimes evaluate
python -m quantedge models ensemble-train
python -m quantedge strategies status
python -m quantedge strategies backtest --strategy swing
python -m quantedge backtest run --strategy swing --capital 100000
python -m quantedge backtest run --strategy swing --capital-scenarios
python -m quantedge backtest run --strategy swing --walk-forward-folds 4
python -m quantedge risk test
python -m quantedge paper start --strategy swing [--signal-source ensemble]
python -m quantedge paper live --cycles 2
python -m quantedge paper drill
python -m quantedge paper clock --cycles 2 --interval-seconds 0   # bounded demo; 0 = continuous
python -m quantedge paper report
python -m quantedge models optuna --model lightgbm --trials 20   # train/val only
python -m quantedge broker test-connection --broker kite   # read-only; needs env creds
python -m quantedge monitoring health
python -m quantedge --version
# Deployment: docker compose up -d postgres && docker compose build app
```

`strategies`, `paper`, ... commands are **not** implemented yet; they
arrive in their numbered phases.

## Phase 2 dataset (real, local-only, git-ignored)

Ingested 2026-12-11 via Yahoo Finance chart adapter (daily, 1y):
^NSEI 246 processed bars (1 null-close row dropped+counted), RELIANCE /
TCS / HDFCBANK / INFY / ICICIBANK 247 each; session dates
2025-12-11 → 2026-12-11. Quality report:
`reports/data_quality/ingest_20261211T142141_quality.json`.
See [docs/data_sources.md](docs/data_sources.md) (provider research +
limitations) and [docs/data_dictionary.md](docs/data_dictionary.md).

## Phase 3 outputs (real, local-only, git-ignored)

- SQLite `data/quantedge.db`: 6 instruments, 1,481 bars, 6 datasets,
  59 `features_metadata` rows (re-sync inserts 0 — idempotent).
- Feature datasets `data/features/<SYMBOL>_1d_v1.parquet`: 5 stocks ×
  247 rows × 69 cols (59 features + ids/passthrough), ^NSEI × 246 × 61
  (no self-benchmark features). Warmup NaNs retained by design.
- PostgreSQL: schema + sync verified live on an ephemeral PostgreSQL 16.2
  (Phase 3 verification only); persistent PG17 via `docker-compose.yml`
  or the installed PG17 service — see [docs/database.md](docs/database.md).

## Phase 4 outputs (real, local-only, git-ignored)

Labels v1 for all 6 symbols in `data/labels/<SYMBOL>_1d_v1.parquet`
(29 cols) + meta JSON (config, validation, distributions, split counts).
All 6 passed independent recomputation validation. Example split
(RELIANCE,n=247): train 128 / val 24 / test 45 / dropped(purged+embargo) 50.
See [docs/label_generation.md](docs/label_generation.md).

## Phase 5 results (honest negative — see docs/model_documentation.md)

Pooled train/val/test = 540/120/200. Test buy-hold panel **+20.87%**;
all ML signal sims net-negative (LogReg −0.59% best, others −9.9%…−11.7%);
majority −18.0%, neutral 0%. Only Logistic Regression passed the
validation-only gate (margin 0.3387 vs 0.3333) and then failed on test —
provisional paper eligibility only, **not** a validated edge. Artifacts +
results are git-ignored; model cards/comparison are in
`reports/model_evaluation/`, DB registry rows in SQLite/PG `models` table.

## Phase 6 results (see docs/deep_learning.md)

GPU-trained (RTX 3050, 1–4 s/model, ≤0.09 GB VRAM). Best val epoch 0–4 for
every architecture. Test: GRU only positive sim (+5.88%, still ≪ +20.87%
buy-hold, gate failed on val balanced accuracy); LSTM −17.4%, TCN −15.8%,
Transformer −8.9%; LSTM seq 40/60 no better than seq 20. All exports are
verified-loadable TorchScript. Cloud/TFT deferred with rationale documented.

## Phase 7 outputs (real, local-only)

`data/news/scored_articles.parquet` (106 FinBERT-scored articles, deduped),
sentiment feature files per symbol (coverage ~0% historically — see docs),
India VIX bars ingested into processed Parquet, and causal regimes for all
246 benchmark bars (`data/regimes/benchmark_regimes_v1.parquet` + meta JSON
with stability/conditional-performance reports).

## Phase 8 results at a glance

Eligible (val-gated): LogReg, deep LSTM, deep TCN. Weights: TCN 0.58 /
LogReg 0.41 / LSTM 0.003. Test: weighted −2.68%, equal −3.78%, stacking
+2.49% (PF 1.22, best bal-acc 0.391 — but ≪ buy-hold, meta val in-sample),
regime-aware −15.82% (degenerated to TCN-only), rejection worsened test
(−5.07%). Stability halves degrade (0.367 → 0.237 bal-acc). Artifact:
`models/ensemble_<run>.joblib`; report `reports/model_evaluation/ensemble_report.md`.

## Phase 9 results at a glance (prototype, in-sample — see docs/strategy_documentation.md)

Swing: 20 trades, PF 1.39, expectancy +0.87% (benchmarks: buy-hold −9.75%,
SMA50 timing +4.21% mean). Intraday (real 5m, ~21 sessions): 50 trades,
PF 1.39, expectancy +0.11%. Positional (disabled): PF 0.61. Scalping:
disabled_missing_tick_data. Reports in `reports/strategies/`.

## Phase 10 results at a glance (event engine, risk-sized)

Swing ₹100k: 17 trades, −0.66%, PF 0.74, maxDD −1.23% (₹20k scenario: only
7 trades — 0.25% risk budget buys 0 shares at median ATR). Walk-forward:
all 4 folds negative. Intraday ₹100k: 35 trades, −0.67%, PF 0.74, costs
₹1,129. Positional: −0.16%. VectorBT path: unavailable (reported, not faked).

## Phase 11 results at a glance

Drills: duplicate prevention ✓, broker disconnect ✓, feed interruption ✓,
kill switch ✓ (all pass). Replay swing ₹100k: 16 closed, −0.63%,
reconciliation ok. Ensemble replay (150 bars): 19 closed, +0.45%.
Live 1 cycle (real Yahoo poll): healthy, 1 pending, no fills yet.
8–12 week evaluation protocol is documented, NOT claimed complete
(see docs/paper_trading.md).

## Repository layout (Phases 1-13 + improvements)

```
Dockerfile / docker-compose.yml / .dockerignore   slim image (built+smoked) + PG17
docs/deployment.md, broker_integration.md, compliance_checklist.md, final_acceptance.md
src/quantedge/execution/adapters/kite.py          Kite adapter (non-live default)
src/quantedge/monitoring/{health,alerts}.py       Phase 13 monitoring
scripts/{backup_database,restore_database,health_check}.py
```

## Repository layout (Phases 1-11)

```
config/        app.yaml, risk.yaml, data_sources.yaml, universe.yaml, database.yaml
src/quantedge/ __init__.py, __main__.py, main.py
               core/{config,constants,exceptions,logging,hardware}.py
               data/{schemas,universe,universe_history,trading_calendar,validators,cleaning,storage,pipeline}.py
               data/providers/{base,yahoo,csv_provider}.py
               db/{models,session,repository}.py
               features/{price,technical,volume,volatility,statistical,market}_features.py
               features/feature_pipeline.py        # build_features + FEATURE_REGISTRY (59, v1)
               labels/{config,generation,validation,splits,pipeline}.py
               models/{config,dataset,classifiers,metrics,training,registry,runner,walkforward}.py
               models/deep_learning/{config,device,sequences,models,training,runner}.py
               news/{schemas,providers,storage,sentiment,features,pipeline}.py
               regimes/{inputs,detectors,evaluation,pipeline}.py
               ensemble/{config,probabilities,calibration,weighting,disagreement,evaluation,runner}.py
               strategies/{base,config,swing,intraday,positional,scalping,evaluation,selector,runner}.py
               risk/{engine,position_sizing,stop_loss,kill_switch,daily_limits,exposure_limits,risk_checks}.py
               backtesting/{cost_model,slippage_model,execution_simulator,portfolio_simulator,engine,reports,walk_forward,vectorbt_adapter,runner}.py
               execution/{base_broker,paper_broker,order_manager,reconciliation,broker_factory}.py
               services/{paper_trading_service,model_inference,paper_clock}.py
               models/optuna_search.py
               fundamentals/{screener,features,pipeline}.py
config/        news.yaml, regimes.yaml, costs.yaml, paper.yaml, strategies/{swing,intraday,positional,scalping}.yaml
scripts/       check_environment.py, download_data.py, validate_data.py
               sync_database.py, build_features.py, generate_labels.py
               train_models.py, evaluate_models.py, train_deep_models.py
               collect_news.py, evaluate_regimes.py, train_ensemble.py, backtest_strategies.py
               run_backtest.py, test_risk.py, run_paper_trading.py, run_walkforward.py, build_universe_history.py, fetch_fundamentals.py
tests/unit/    test_config.py, test_exceptions_and_logging.py, test_main_and_hardware.py
               test_data_providers.py, test_data_validation_pipeline.py
               test_db.py, test_features.py, test_labels.py, test_label_splits.py, test_models.py, test_deep_learning.py
               test_news.py, test_regimes.py, test_ensemble.py, test_strategies.py
               test_risk_and_costs.py, test_backtest_engine.py, test_paper_broker.py, test_paper_service.py, test_walkforward.py, test_universe_history.py, test_fundamentals.py, test_paper_clock_optuna.py
tests/stress/  test_stress.py
tests/leakage/ test_feature_no_lookahead.py, test_label_no_lookahead.py
tests/integration/ test_postgres_smoke.py          # gated by QUANTEDGE_TEST_PG_URL
docs/          architecture.md, data_sources.md, data_dictionary.md, database.md, label_generation.md, model_documentation.md, deep_learning.md, news_and_regimes.md, strategy_documentation.md, backtesting_methodology.md, risk_policy.md, paper_trading.md, fundamentals.md, improvement_cycle_2.md, final_acceptance.md
docker-compose.yml  (PostgreSQL 17 service)
data/          raw/, processed/bars/, features/, labels/, news/, regimes/ (git-ignored), quantedge.db (git-ignored)
models/        <model>_direction_5_<run>.joblib artifacts (git-ignored)
               deep/<run_id>/<tag>/{best,last}.pt checkpoints + <tag>.torchscript.pt exports (git-ignored models/)
experiments/   results/<run_id>/results.json + test predictions (git-ignored)
reports/       data_quality/, model_evaluation/, strategies/<id>_backtest_<run>.json, backtests/<id>_event_<run>.json, paper_trading/paper_<run>_report.{json,md} + journal.jsonl
```

## Limitations / safety status

- Yahoo endpoint is unofficial (research only, no redistribution); NSE
  official routes were unreachable from this machine in Phase 2 — see
  docs/data_sources.md. CSV adapter is the drop-in path for official files.
- `close` is **unadjusted**; `adj_close` stored separately. Corporate-action
  adjustment pipeline is a later phase. Do not backtest returns off raw
  `close` across splits until then.
- Universe membership is as-of 2026-12-11 only (no historical membership yet).
- Missing-session warnings use weekday expectations; official NSE/BSE
  holiday calendar not yet integrated (15 weekday gaps = holiday pattern).
- Fundamental/sentiment features are **not** built (no point-in-time data
  pipelines yet — later phases). DB `experiments`/`models` tables are
  schema-only until Phase 5. Alembic deferred to first schema evolution.
- **Live trading: disabled and config-rejected. Do not enable.**

## Next phase

All 13 phases + improvement cycles 1–2 + point-in-time universe +
fundamentals are implemented — see docs/final_acceptance.md,
docs/improvement_cycle_2.md and docs/fundamentals.md.
Next levers, in order: let the paper clock accumulate forward evidence
(it is running in Docker now), deeper fundamental history (filings
archive; Moneycontrol probed — no deeper history found), corporate-action
parity in remaining paths — each must beat current baselines on
untouched test data before any approval claim. Optuna (train/val only)
and adjusted-level features (v4) are implemented; neither produced a
tradable edge (docs/improvement_cycle_4.md, docs/improvement_cycle_5.md).
