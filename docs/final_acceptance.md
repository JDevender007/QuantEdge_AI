# Final Acceptance Audit (Phases 1–13 + improvement cycles 1–21)

Audited 2026-12-12 against the master plan §39 checklist; refreshed
2026-12-13 through improvement cycle 21 (see addenda below).
Status key: **Done** = implemented + tested with evidence ·
**Partial** = implemented with a stated limitation ·
**Open** = deliberately not complete (never faked).

## Open / partial items (read first)

1. **Scalping — Open by design.** Hard-disabled; needs licensed tick +
   market-depth data, queue/partial-fill/latency modelling. No candle
   simulation is claimed.
2. **Paper evaluation duration — Open.** Machinery + drills done; the
   continuous Docker paper clock has run since 2026-12-13 (hourly
   cycles, snapshot-resumed, per-cycle journals) but remained
   pre-trading over its first weekend (no new bars; first fills await
   the next completed session). The mandated 8–12 week period is
   operational protocol (docs/paper_trading.md), not completed
   calendar time.
3. **Live broker execution — Open.** Kite adapter is built and
   mock-tested, double-gated OFF. Compliance items 4–7, 12 in
   docs/compliance_checklist.md are UNVERIFIED (SEBI/exchange algo
   framework, rate limits, static IP, tariff verification).
4. **Corporate-action adjustment — Done (cycle 4/5).** Indicators are
   computed on split-adjusted OHLC (features v4); passthrough prices
   stay raw for execution and ATR stops convert back to raw scale in
   both simulators (regression-tested).
5. **Fundamental features — Done with stated residuals (cycles 3/6/7).**
   Point-in-time fundamentals exist (Screener quarterly/annual merged
   as-of actual NSE filing timestamps; 94.1% of quarterly periods
   matched, +60d fallback otherwise). Residuals: Screener restatement
   channel bounded by announcement dates; pre-2023 quarterly PDF
   history deferred as not integration-grade (cycle 11). Sentiment
   incremental value remains INCONCLUSIVE.
6. **Cloud GPU training — Open.** No credentials/path available here;
   local RTX 3050 results + documented ROCm procedure instead.
   AMD 50h credit unused/unclaimed.
7. **TFT/N-BEATS/RL — Deferred by justification test** (dataset too
   small; all model families at chance level on test).
8. **VectorBT Path A — Unavailable** (not installed; adapter reports
   it). Event engine (Path B) is primary and complete.

## Checklist evidence

| Item | Status | Evidence |
|---|---|---|
| Modular architecture | Done | `src/quantedge/{core,data,features,labels,db,models,regimes,news,ensemble,strategies,risk,backtesting,execution,services,monitoring}` |
| Reproducible environment | Done | Python 3.12 pinned (`pyproject.toml`), shared-env policy, Dockerfile built + compose smoke (Phase 13) |
| Historical data collection | Done | Yahoo 10y daily (2,472 bars/symbol × 85 PIT ever-members), 5m 1mo, India VIX; raw snapshots never overwritten |
| Data validation | Done | OHLC/duplicates/gaps/outliers reports; fail-closed pipeline |
| Corporate-action handling | Done | Parser + `adj_close`; v4 adjusted-series indicators with raw passthrough (cycles 4/5) |
| Versioned Parquet storage | Done | `*_v1.parquet` + `.meta.json` sidecars (provider/ingestion/config) |
| PostgreSQL integration | Done | SQLAlchemy models; verified on SQLite, ephemeral PG 16.2, and container PG 17 (9,398 bars synced) |
| Feature engineering | Done | 66 causal features (v4: +VIX, +adjusted returns) + 11 PIT fundamental features + registry |
| Target generation | Done | Returns/direction/vol/triple-barrier v1 with validation |
| Leakage prevention | Done | Truncation property tests (features + labels), purge+embargo splits, train-only fitting |
| Baseline models | Done | Majority, neutral, historical rules |
| Traditional ML | Done | LogReg/RF/XGBoost/LightGBM/CatBoost (Phase 5, rerun on 5y) |
| Deep learning | Done | LSTM/GRU/TCN/Transformer on RTX 3050 CUDA (TFT deferred) |
| NLP sentiment pipeline | Done | FinBERT on GPU; incremental value INCONCLUSIVE (documented) |
| Market regime detection | Done | Rule/KMeans/HMM causal detectors; HMM instability documented |
| Ensemble learning | Done | Weighted/stacking/regime-aware/calibrated (Phase 8, rerun on 5y) |
| Uncertainty rejection | Done | Confidence+disagreement rejection; does not generalize (documented) |
| Intraday strategy | Done | 5m ORB rule, real-data backtests |
| Swing strategy | Done | Daily rule, prototype + event-engine evaluation |
| Positional strategy | Done | Module built, disabled, negative research result |
| Scalping strategy | Open | Hard-disabled stub with explicit requirements |
| Strategy selector | Done | Regime/vol/freshness NO_TRADE-aware engine |
| Portfolio management | Partial | Cash/positions/exposure/PnL simulator; correlation model not implemented (sector caps instead) |
| Position sizing | Done | Risk/cash/notional-capped, limiting factor audited |
| Central risk engine | Done | 15+ fail-closed checks, kill switch, audit log (Phase 10/11) |
| Event-driven backtesting | Done | Causal loop, gap fills, partials, OCO in paper path |
| Transaction-cost modeling | Done* | Configurable Indian charges (*tariff unverified, see compliance #12) |
| Walk-forward evaluation | Done | 4-fold sequential evaluation (all folds negative for swing) |
| Stress testing | Done | Gap/missing-data/volatility/kill-switch suite |
| Paper broker | Done | Idempotent orders, simulated fills, disconnect behaviour |
| Paper trading | Partial | Machinery + drills + continuous Docker clock running since 2026-12-13 (per-cycle journals, persisted incidents, partial-bar guard); 8–12wk duration open |
| Order lifecycle management | Done | PENDING→PARTIAL→FILLED/CANCELLED/REJECTED + OCO brackets |
| Reconciliation | Done | Fill-ledger vs position-book verifier + tamper test |
| Monitoring | Done | Health checks (config/DB/data/disk) + alerts CLI |
| Experiment tracking | Done | JSON run records + DB `experiments` table (MLflow-equivalent) |
| Model registry | Done | DB stages experimental/paper_approved, sha256 artifacts, model cards |
| Security controls | Partial | Env-only secrets, double-gated live orders, https-only adapter; formal rotation/audit policy is runbook-level |
| Regulatory compliance review | Done (review) | `docs/compliance_checklist.md` — live stays OFF while items open |
| Docker deployment | Done | Slim image built (2.12 GB), compose stack smoked on PG17 |
| Complete documentation | Done | README + docs/ (architecture, data, models, strategies, risk, backtesting, broker, compliance, deployment, paper, final acceptance) |
| Automated test suite | Done | **184 passed, 1 skipped** (PG-gated; PG verified separately) |
| Reproducible final research reports | Done | `reports/{data_quality,model_evaluation,strategies,backtests,paper_trading}` + `experiments/results/` (git-ignored artifacts) |

## Improvement cycle (post-Phase 13): 1y → 5y data

Daily history expanded 247 → 1,235 bars/symbol; features/labels/regimes
rebuilt; ML, deep, ensemble, strategies, event backtests, and paper
replay re-run like-for-like. Headline deltas:

- ML validation balanced accuracy rose (0.30–0.34 → 0.34–0.39) but
  **test balanced accuracy fell to ~0.31 (below chance) for all models**;
  none approved. More data improved validation fit, not OOS edge.
- Deep: LSTM20 test sim ~0.00% (PF 1.01) vs pooled benchmark −12.9%;
  GRU flipped from +5.9% (1y) to −10.0% (5y test window). Regime-dependent.
- Ensemble (7 eligible models): weighted gate now **rejected on
  validation itself** (PF 0.96); test −19.1%. Stacking −13.9%.
- Swing event engine 5y: 124 trades, PF 0.88, −1.89% vs ^NSEI +48.08%
  buy-hold; walk-forward fold 0 positive (PF 1.13), folds 1–3 negative.
- Positional 5y: 60 trades, PF 0.87 — remains disabled.

Conclusion unchanged but now evidence-backed at 5× scale: **no validated
edge exists in this system yet.** Next accuracy levers (not done here):
10y history + full NIFTY-50 point-in-time universe, point-in-time
fundamentals, India-VIX as a model feature, walk-forward retraining,
and Optuna search restricted to train/validation. Each must beat the
baselines above on untouched test data before any approval claim.

## Addendum — Improvement Cycle 2 (2026-12-12)

Done since the audit above: **10y daily data** (2,472 bars/symbol),
**full current NIFTY-50 universe downloaded** (point-in-time membership
still OPEN — current list backfilled, survivorship bias applies),
**India-VIX features (v2, 61 features)**, **walk-forward ML retraining**
with validation-only hyperparameter selection, and full reruns of
ML/deep/ensemble/event-backtests. Verdict unchanged: validation fit
improved, untouched-test performance stayed at-chance to negative
(full table in docs/improvement_cycle_2.md). Positional showed PF 1.75
on the survivorship-biased universe — explicitly not promoted.
Test suite now **180 passed, 1 skipped** (incl. point-in-time
universe-history parser/interval/filter tests). The first PIT
walk-forward pooled simulation (+2,599%) was diagnosed as a
mixed-calendar pooling artifact (no leakage; verified 0 overlapping
symbols) and replaced with global-calendar folds — corrected sims
are −28%/−29%. See docs/improvement_cycle_2.md correction note.

## Addendum — Improvement Cycles 3–21 (2026-12-13)

- **Cycle 3:** PIT fundamentals v1 (Screener, +60d lag) + Optuna
  (train/val only; gains did not transfer to walk-forward).
- **Cycle 4/5:** features v4 — indicators on split-adjusted OHLC with
  raw passthrough; swing/positional adjusted-level rules and raw-scale
  ATR stops in both simulators. PIT positional PF 1.75 → 0.69
  (survivorship artifact removed); swing PF 0.94.
- **Cycle 6/7:** exact NSE announcement dates replace the +60d lag
  (4,577 dates; quarterly matched 94.1%, median lag 31d), with
  intimation-exclusion and pre-period-end guards. Reruns unchanged.
- **Cycle 8–10:** paper-clock hardening — persisted
  incidents/journal/equity, per-cycle journals, SIGTERM finalize,
  `paper review` tooling, and the completed-bar guard (live drivers
  never process partial daily bars).
- **Cycle 11:** filing-PDF quarterly history probed — deferred as not
  integration-grade (layout/OCR variance, ~10 GB scale).
- **Cycle 12:** label-horizon diagnostic (1/3/5/10/20) — val PF < 1.0
  everywhere; no horizon adopted.
- **Cycle 13/17/18:** PIT factor portfolios — momentum trails
  equal-weight (t = −0.74), low-vol ties Sharpe with shallower DD
  (no excess return), value excess ≈ 0 (t = 0.08).
- **Cycle 14–16:** triple-barrier target — best classification yet
  (LogReg val BA 0.405) with a small gross edge (PF ~1.14) that is
  cost-bound in cash delivery (net PF 0.87); confidence thresholds
  degrade results. Not adopted.
- **Cycle 19:** operating runbook consolidation
  (`docs/operating_runbook.md`).
- **Cycle 20:** futures-execution scoping — Yahoo exposes no Indian
  futures tickers (all 404); data-blocked, deferred on evidence.
- **Cycle 21 (this refresh):** acceptance audit updated; full suite
  re-verified (**184 passed, 1 skipped** after cycle 25, ruff clean); paper clock
  running continuously since 2026-12-13 with 0 feed errors, awaiting
  the next completed trading bar for first fills.

**Bottom line (unchanged):** no candidate in any family passes the
validation gates net of costs; the always-long / PIT equal-weight
benchmarks remain unbeaten. The system is complete, audited research
infrastructure whose remaining evidence channel is forward paper
trading over the mandated 8–12 weeks.
