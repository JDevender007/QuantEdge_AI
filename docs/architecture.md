# QuantEdge AI — Architecture

## Phase 1 boundary (what exists now)

| Module | Responsibility |
|---|---|
| `quantedge.core.config` | Load + validate `config/app.yaml` & `config/risk.yaml` (pydantic, fail-closed) |
| `quantedge.core.constants` | Project identity, timezones, capital bounds, hard safety defaults |
| `quantedge.core.exceptions` | Typed exception hierarchy (`QuantEdgeError` + subclasses) |
| `quantedge.core.logging` | Stdlib structured logging, UTC ISO timestamps |
| `quantedge.core.hardware` | Read-only python/git/GPU(nvidia-smi)/disk detection |
| `quantedge.main` | CLI: `system health`, `system config`, `--version` |

## Phase 2 additions (data layer)

| Module | Responsibility |
|---|---|
| `quantedge.data.schemas` | Canonical `Bar`/`Instrument`/`Quote`/`CorporateAction` records, UTC timestamps |
| `quantedge.data.providers.base` | `BaseProvider` interface + capabilities |
| `quantedge.data.providers.yahoo` | Yahoo chart adapter (unofficial, research-only; see data_sources.md) |
| `quantedge.data.providers.csv_provider` | Local CSV files (official-download drop-in path) |
| `quantedge.data.validators` / `cleaning` | OHLCV quality checks; counted, explicit cleaning |
| `quantedge.data.storage` | Raw CSV snapshots (never overwritten) + processed Parquet + metadata |
| `quantedge.data.pipeline` | Ingestion orchestration, fail-closed, JSON quality reports |
| `quantedge.main` | CLI adds `data download`, `data validate` |

## Phase 3 additions (database + features)

| Module | Responsibility |
|---|---|
| `quantedge.db.models` / `session` / `repository` | SQLAlchemy schema (PostgreSQL target, SQLite local), Parquet→DB sync |
| `quantedge.features.*_features` | Price / technical / volume / volatility / statistical / market features (all causal) |
| `quantedge.features.feature_pipeline` | `build_features()` + `FEATURE_REGISTRY` (59 specs, `v1`) |
| `quantedge.main` | CLI adds `db init`, `db sync`, `features build` |

Feature availability invariant: features at bar t use bars ≤ t only and are
available at bar close; labels must target strictly future outcomes.

## Phase 4 additions (labels)

| Module | Responsibility |
|---|---|
| `quantedge.labels.config` | Label horizons/thresholds/barriers (`config/labels.yaml`) |
| `quantedge.labels.generation` | Future-return, direction, realized-vol, triple-barrier labels |
| `quantedge.labels.validation` | Independent recomputation checks + overlap reports |
| `quantedge.labels.splits` | Chronological purge+embargo splits, walk-forward folds |
| `quantedge.labels.pipeline` | Generate→validate→save `data/labels/*_v1.parquet`; `attach_labels` 1:1 join to features |
| `quantedge.main` | CLI adds `labels generate` |

## Phase 5 additions (models)

| Module | Responsibility |
|---|---|
| `quantedge.models.dataset` | Pooled panel assembly, per-symbol purged splits, encoding |
| `quantedge.models.classifiers` | Baselines + LogReg/RF/XGBoost/LightGBM/CatBoost factory (fixed defaults) |
| `quantedge.models.metrics` | Classification metrics + cost-aware next-bar signal simulation |
| `quantedge.models.training` | Train/val-gate/test discipline, artifacts |
| `quantedge.models.registry` | JSON experiment records, model cards, DB registry rows |
| `quantedge.models.runner` | End-to-end experiment orchestration |
| `quantedge.main` | CLI adds `models train/evaluate/compare` |

Invariant: approval uses validation only; test is untouched reporting.
Phase 5 result was negative (no model beat baselines on test) — see
docs/model_documentation.md.

## Phase 6 additions (deep learning)

| Module | Responsibility |
|---|---|
| `quantedge.models.deep_learning.device` | CUDA/ROCm/CPU detection (never assumed) |
| `quantedge.models.deep_learning.sequences` | Per-symbol sliding windows, train-only scaling |
| `quantedge.models.deep_learning.models` | LSTM / GRU / causal TCN / Transformer classifiers |
| `quantedge.models.deep_learning.training` | Early stopping, checkpoints+resume, AMP, TorchScript export |
| `quantedge.models.deep_learning.runner` | GPU experiments vs Phase 5 baselines, reports |
| `quantedge.main` | CLI adds `models deep-train` |

Phase 6 result was also negative (all architectures at chance level on
540 training sequences; see docs/deep_learning.md). Cloud training and
TFT were deliberately deferred with documented rationale.

## Phase 7 additions (news + regimes)

| Module | Responsibility |
|---|---|
| `quantedge.news.providers` | NSE announcements (official), ET/Moneycontrol RSS, Yahoo news search |
| `quantedge.news.sentiment` | FinBERT (GPU, USE_TF=0) + labelled lexicon fallback |
| `quantedge.news.features` | Causal as-of sentiment features (published_at ≤ bar t only) |
| `quantedge.news.pipeline` | Collect→dedupe→score→store; incremental-value protocol |
| `quantedge.regimes.detectors` | Volatility rules, KMeans, HMM with manual forward filtering |
| `quantedge.main` | CLI adds `news collect/build-features/evaluate-incremental`, `regimes evaluate` |

Phase 7 findings: sentiment incremental value INCONCLUSIVE (no historical
archive); HMM regimes unstable (57% daily switches); rule detector most
stable. See docs/news_and_regimes.md.

## Phase 8 additions (ensemble)

| Module | Responsibility |
|---|---|
| `quantedge.ensemble.probabilities` | Aligned val/test probability tables from ML refits + deep checkpoints |
| `quantedge.ensemble.weighting` / `calibration` | Validation-fitted weights; temperature scaling, ECE/Brier |
| `quantedge.ensemble.disagreement` | Agreement/KL/std metrics; confidence+disagreement rejection |
| `quantedge.ensemble.runner` | Eligibility → candidates → gate → report/artifact |

Phase 8 result: primary weighted ensemble passes validation gate but fails
test; stacking positive on test but ≪ buy-hold with in-sample val caveat;
regime-aware degenerates to one model; rejection does not generalize.
See docs/model_documentation.md.

## Phase 9 additions (strategies)

| Module | Responsibility |
|---|---|
| `quantedge.strategies.base` | `Signal` schema + `BaseStrategy` common interface |
| `quantedge.strategies.swing` / `positional` | Daily long-only rule strategies (positional disabled by default) |
| `quantedge.strategies.intraday` | 5m opening-range breakout with VWAP/EMA filters, forced exit |
| `quantedge.strategies.scalping` | Hard-disabled stub (`scalping_disabled_missing_tick_data`) |
| `quantedge.strategies.evaluation` | Prototype simulator (next-open entries, stop-first, trailing, costs) + benchmarks |
| `quantedge.strategies.selector` | Regime/vol/freshness NO_TRADE-aware selection engine |
| `quantedge.main` | CLI adds `strategies backtest/status` |

Prototype results are in-sample (swing PF 1.39/20 trades; intraday PF 1.39/
50 trades; positional PF 0.61) — Phase 10 walk-forward is the arbiter.
See docs/strategy_documentation.md.

## Phase 10 additions (risk + event backtester)

| Module | Responsibility |
|---|---|
| `quantedge.risk.engine` | Central fail-closed gate: 15+ audited pre-trade checks |
| `quantedge.risk.position_sizing` / `stop_loss` / `daily_limits` / `exposure_limits` / `kill_switch` | Sizing, stop geometry, loss limits, exposure caps, authorized-reset kill switch |
| `quantedge.backtesting.cost_model` | Configurable Indian charges (brokerage/STT/exchange/SEBI/stamp/GST) |
| `quantedge.backtesting.engine` | Causal event loop: fills → exits → marks → risk-gated signals |
| `quantedge.backtesting.portfolio_simulator` | Cash/positions/realized-PnL accounting |
| `quantedge.backtesting.reports` / `walk_forward` | 20-metric suite; sequential fold stability |
| `quantedge.main` | CLI adds `backtest run`, `risk test` |

Phase 10 verdict: all strategies negative on a capital basis under
realistic sizing/costs (swing −0.66% @₹100k; walk-forward all folds
negative). See docs/backtesting_methodology.md + docs/risk_policy.md.

## Phase 11 additions (paper trading)

| Module | Responsibility |
|---|---|
| `quantedge.execution.base_broker` | Broker contract (authenticate/balance/positions/orders/place/modify/cancel) |
| `quantedge.execution.paper_broker` | Simulated fills, idempotency, disconnect behaviour, ledger |
| `quantedge.execution.order_manager` | Risk-gated submission, OCO brackets, trailing, timeout/forced exits |
| `quantedge.execution.reconciliation` | Fill-ledger vs position-book verification |
| `quantedge.services.paper_trading_service` | Replay + live-cycle drivers, incidents, daily reports, drills |
| `quantedge.services.model_inference` | Phase 8 ensemble artifact inference (approved-model path) |
| `quantedge.main` | CLI adds `paper start/live/report/drill` |

Drills all pass (duplicate/disconnect/feed/kill-switch). The 8-12 week
paper evaluation is documented protocol, not claimed complete.
See docs/paper_trading.md.

## Phase 12-13 + improvement cycle

| Component | Responsibility |
|---|---|
| `quantedge.execution.adapters.kite` | Kite Connect adapter: checksum auth, 06:00 token expiry, tag-reconciled orders, dual-gated live orders (default OFF) |
| `quantedge.monitoring.health` / `alerts` | Config/DB/data/disk checks + alert evaluation (`monitoring health` CLI) |
| `scripts/backup_database.py` / `restore_database.py` | Data-level backup/restore with count verification + PG sequence reset |
| `Dockerfile` / `docker-compose.yml` | Slim runtime image (built, 2.12 GB) + PostgreSQL 17 app stack (smoked end-to-end) |

Improvement cycle: daily history expanded 1y→5y and the full pipeline
(ML → deep → ensemble → strategies → event backtests → paper replay)
re-run. Validation fit improved; untouched-test performance did not
(all models ≈chance or below, all strategies negative vs buy-hold).
See docs/final_acceptance.md for the complete audit and open items.

## Improvement cycle 2b (point-in-time universe): membership history
built from 42 quarterly Wikipedia revision snapshots (93 intervals,
85 symbols; `data/universe_history.py`), ML panel auto-filters to
member-on-date rows, backtester gates signals by membership.
Positional PF 1.75 → 0.69 under PIT (survivorship artifact removed).

Improvement cycle 3 (fundamentals): Screener quarterly/annual results
with a conservative +60d announcement lag (`fundamentals/` package),
11 PIT fundamental features merged into ML/deep panels, positional
quality filter. Validation log-loss improves slightly; no tradable
edge (docs/fundamentals.md).

Improvement cycle 2 (10y / NIFTY-50 / VIX v2 / walk-forward)

Data expanded to 10y × 51 instruments (current NIFTY-50 constituents;
survivorship caveat in `config/universe.yaml`), features v2 adds
India-VIX market features, and `quantedge.models.walkforward` provides
validation-selected expanding-window retraining. All model/strategy
families re-evaluated: classification ≈0.35 balanced accuracy OOF but
simulations remain negative after costs; positional PF 1.75 carries a
survivorship caveat and stays disabled. See docs/improvement_cycle_2.md.

## Target architecture (later phases, interfaces not yet built)

```
MARKET DATA SOURCES -> INGESTION -> VALIDATION/CLEANING -> STORAGE (Parquet + PostgreSQL)
  -> FEATURES -> LABELS -> MODELS -> ENSEMBLE -> REGIME DETECTION -> STRATEGY SELECTION
  -> SIGNALS -> PORTFOLIO -> CENTRAL RISK ENGINE -> PAPER/BROKER ADAPTER
  -> ORDER MANAGEMENT -> RECONCILIATION -> MONITORING/AUDIT
```

Invariants that later phases must preserve:

1. No model or strategy bypasses the risk engine; no AI component places orders.
2. Features/labels use only information available at the prediction timestamp;
   chronological splits with purge/embargo; scalers fitted on train only.
3. Raw data is never overwritten; datasets/models are versioned with config,
   seed, and git commit recorded.
4. Research, paper, and live are separate environments; live stays disabled
   until regulatory/broker/security/risk approvals are documented.
5. Every signal, risk decision, order, fill, and error lands in an audit trail.
