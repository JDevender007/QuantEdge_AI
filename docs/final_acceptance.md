# Final Acceptance Audit (Phases 1–13 + improvement cycle)

Audited 2026-12-12 against the master plan §39 checklist.
Status key: **Done** = implemented + tested with evidence ·
**Partial** = implemented with a stated limitation ·
**Open** = deliberately not complete (never faked).

## Open / partial items (read first)

1. **Scalping — Open by design.** Hard-disabled; needs licensed tick +
   market-depth data, queue/partial-fill/latency modelling. No candle
   simulation is claimed.
2. **Paper evaluation duration — Open.** Machinery + drills done; the
   mandated 8–12 week forward paper period is operational protocol
   (docs/paper_trading.md), not completed calendar time.
3. **Live broker execution — Open.** Kite adapter is built and
   mock-tested, double-gated OFF. Compliance items 4–7, 12 in
   docs/compliance_checklist.md are UNVERIFIED (SEBI/exchange algo
   framework, rate limits, static IP, tariff verification).
4. **Corporate-action adjustment — Partial.** Events parsed and
   `adj_close` stored; raw `close` is NOT adjusted. Returns across
   splits must use adjusted series when that pipeline lands.
5. **Fundamental features — Partial.** No point-in-time fundamentals
   pipeline exists; positional v1 is price-only and says so.
   Sentiment features exist but incremental value is INCONCLUSIVE.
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
| Historical data collection | Done | Yahoo 5y daily (1,236 bars × 6), 5m 1mo, India VIX; raw snapshots never overwritten |
| Data validation | Done | OHLC/duplicates/gaps/outliers reports; fail-closed pipeline |
| Corporate-action handling | Partial | Parser + `adj_close`; adjustment pipeline pending (see above) |
| Versioned Parquet storage | Done | `*_v1.parquet` + `.meta.json` sidecars (provider/ingestion/config) |
| PostgreSQL integration | Done | SQLAlchemy models; verified on SQLite, ephemeral PG 16.2, and container PG 17 (9,398 bars synced) |
| Feature engineering | Done* | 59 causal features + registry (*fundamentals partial, see above) |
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
| Paper trading | Partial | Machinery + drills + replays done; 8–12wk duration open |
| Order lifecycle management | Done | PENDING→PARTIAL→FILLED/CANCELLED/REJECTED + OCO brackets |
| Reconciliation | Done | Fill-ledger vs position-book verifier + tamper test |
| Monitoring | Done | Health checks (config/DB/data/disk) + alerts CLI |
| Experiment tracking | Done | JSON run records + DB `experiments` table (MLflow-equivalent) |
| Model registry | Done | DB stages experimental/paper_approved, sha256 artifacts, model cards |
| Security controls | Partial | Env-only secrets, double-gated live orders, https-only adapter; formal rotation/audit policy is runbook-level |
| Regulatory compliance review | Done (review) | `docs/compliance_checklist.md` — live stays OFF while items open |
| Docker deployment | Done | Slim image built (2.12 GB), compose stack smoked on PG17 |
| Complete documentation | Done | README + docs/ (architecture, data, models, strategies, risk, backtesting, broker, compliance, deployment, paper, final acceptance) |
| Automated test suite | Done | **149 passed, 1 skipped** (PG-gated; PG verified separately) |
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
Test suite now **169 passed, 1 skipped** (incl. point-in-time
universe-history parser/interval/filter tests). The first PIT
walk-forward pooled simulation (+2,599%) was diagnosed as a
mixed-calendar pooling artifact (no leakage; verified 0 overlapping
symbols) and replaced with global-calendar folds — corrected sims
are −28%/−29%. See docs/improvement_cycle_2.md correction note.
