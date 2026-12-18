# BASELINE_AUDIT — QuantEdge AI 2.0, Phase 1

Date: 2026-12-18 · Branch: `research/2.0-phase1` (from `5e4c3f6`) · Auditor: automated research agent
Baseline per prompt: `b8d8c02` (cycles 1–24 era, 180 tests). **Verified present**; current HEAD is
**19 commits ahead** (improvement cycles 25–34 — see §1). Audit target confirmed with the user:
**HEAD `5e4c3f6`**, experiment dir **`experiments/2.0_phase1/`**.

## 1. What was inspected

| Area | Result |
|---|---|
| Git | Working tree clean at start; branch `research/2.0-phase1` created; `main` untouched |
| Source | `src/quantedge/` — 270 files, 16 modules (core/data/features/labels/db/models/regimes/news/ensemble/strategies/risk/backtesting/execution/services/monitoring) |
| Tests | `tests/` — 72 files |
| Config | 20 files (`config/*.yaml`: models, labels, risk, costs, universe, regimes, paper…) |
| Data | 77 daily bar files (2010-01-04 → 2026-12-17, 15-col schema, uniform), 5×5m files, `data/external/` 3 fundamentals parquets (4,577 announcement rows through 2026-11-13), `universe_history.csv` (108 intervals, 98 symbols) |
| Features/labels | `data/features/` 550 files (v1/v4/fundamentals), `data/labels/` regenerated 2026-12-17 |
| Artifacts | 41 ML result runs, 10 walk-forward reports, 45 backtest reports, 7 ensemble runs, 11 research JSONs, cycle25/26 experiment dirs, model `.joblib` files with recorded sha256 |
| Docs | 51 docs, cycles 1–34 + final acceptance |

Known baseline caveat (established before this audit): **cycle 28 fixed a fold-slicing bug that had
truncated every backtest before 2026-12-14** — prompt-era backtest numbers (incl. positional/swing
verdicts) were computed on the old engine and superseded by corrected reports. ML numbers were not
affected (different pipeline).

## 2. Baseline reproduction (from saved artifacts, this session)

| Prompt claim | Artifact | Measured value | Verdict |
|---|---|---|---|
| Classification performance weak | `experiments/results/20261211T155140/results.json` (7 models) | val balanced accuracy 0.300–0.391 vs majority 0.333; test net −0.006%…−0.117%; test bacc 0.300–0.367 | ✅ reproduced |
| Triple-barrier gross PF ~1.14 → net ~0.87 | `reports/research/barrier_event_0bps.json` / `_25bps.json` | val 1.1390 / test 1.1473 @0 bps (+24/+25 bps per trade) → val 0.8696 / test 0.8699 @25 bps (−26/−25 bps) | ✅ exact |
| Equal-weight ensemble: positive test, failed validation gate | `experiments/results/ensemble_20261213T095528/results.json` | equal_weight val **−0.059% / PF 0.980** (gate fail), test **+0.077% / PF 1.092** | ✅ exact |
| Positional insufficient | `reports/backtests/positional_event_20261217T163105.json` (corrected engine) | 229 trades, mean t 0.80, PF 1.106, PF@2× 1.007 — no gate passed | ✅ (corrected engine) |
| Small-capital transaction-cost pressure | cycle-25/13 artifacts + cost model | breakeven precision 37.5% gross → **50% net** at 50 bps round-trip; observed ~40% → gross +24 bps, net −26 bps; swing PF@2× 0.875; PEAD costs ₹1,043 on ₹100k/79 trades | ✅ reproduced |

All five prompt findings **reproduce from saved artifacts**. Artifact integrity: **all 7 baseline
model `.joblib` sha256 match their recorded hashes**.

## 3. Test suite

- `pytest`: **219 passed, 1 skipped** (baseline at `5e4c3f6` = 216+1; +3 from cycle 34), exit 0
- `ruff check src tests scripts`: clean

## 4. Current pipeline health (live run, 2026-12-18)

`models train --model logistic_regression` (default config: 50 symbols, **v4 features**, target
direction_5, seed 42, cost 0.001%/side) → run `20261218T131659`:

| Split | balanced accuracy | PF (daily sim) | net return |
|---|---|---|---|
| val | 0.3731 | 1.011 | not positive |
| test | 0.3596 | 0.865 | −0.135% |

Gate: **rejected** (val PF 1.011 < 1.2; val net not positive). Panel 163,878 rows
(train 83,335 / val 38,511 / test 39,282) — splits healthy on the default (v4) path.
Baseline finding #1 still holds at current scale.

## 5. Findings (new, this audit)

**F1 — `features_version` metadata is hardcoded (reproducibility defect).**
`src/quantedge/models/runner.py:87` writes `"features_version": "v1"` for every run, while
`models/dataset.py:39` loads **v4** by default. Live-confirmed: run `20261218T131659` records
`features_version: v1` with `n_features: 77` (the v4-only column set incl. `india_vix`,
`adj_log_ret_*`). Any reproducer trusting the metadata loads the wrong files. Baseline run
`20261211T155140` (59 features) genuinely used v1 — correct only by coincidence.

**F2 — the frozen baseline run is no longer re-executable (three independent blockers).**
1. `models evaluate --artifact <baseline LR>` fails: current pipeline feeds v4 features to a model
   fit on v1 → sklearn `ValueError: Feature names unseen at fit time (adj_log_ret_*)`. There is no
   `--features-version` flag to force v1.
2. Forcing v1 (temp script, no repo changes): v1 feature files were **regenerated 2026-12-17** with
   a 5-year window (`RELIANCE_1d_v1`: 1,235 rows, 2021-12-13 → 2026-12-10) while labels span the
   full history (4,186 rows, 2010-01-04 → 2026-12-17). `max_label_end_idx` is a **label-file
   positional index**, so after the shorter feature window join, the purge test
   `ends < train_boundary` (`labels/splits.py chronological_split`) can never be true →
   **empirically train=0, val=0, test=1210**. Training on v1 is broken today.
3. The original inputs (1-year-window v1 files the baseline run consumed on 2026-12-11, when
   `panel_rows=1235` total across 5 symbols) no longer exist on disk — feature/label/bar files have
   been rebuilt in place several times since (latest 2026-12-17 21:50).

Consequence: the frozen baseline is reproducible **from its artifacts** (sha256-verified) but not
**by re-execution**. This matches the prompt's "reproduce using saved configurations and artifacts"
only if artifacts — not inputs — are treated as the frozen record.

**F3 — no integration test touches real data.** The suite (219 tests) passes while F2's breakage
exists, because dataset/split tests run on synthetic panels. A config-level regression (v1 window
mismatch, feature-version drift) is invisible to CI.

**F4 — `models evaluate` is not a reproduction tool.** It evaluates against `config/models.yaml`'s
current 50-symbol list, not the run's recorded `meta.symbols` (5 symbols), even absent the
feature-version error.

**F5 — data mutability.** Bars/features/labels/regimes are overwritten in place on rebuild; only
`data/raw/` snapshots, `.meta.json` sidecars, and results/model artifacts are versioned. Any
historical run whose inputs were not copied into `experiments/` cannot be re-executed later.

**F6 (positive) — methodology core is sound and verified.** Causal feature/label generation with
truncation property tests, chronological splits with purge + embargo (`labels/splits.py`), PIT
universe membership filtering, global-calendar walk-forward folds, costs charged in every backtest,
validation-only promotion gates, sha256 model registry, research-only overrides audited in reports.
The five prompt baseline claims all reproduce exactly.

## 6. What could not be reproduced (and why)

| Item | Reason |
|---|---|
| Byte-identical retrain of run `20261211T155140` | Original 1y-window v1 inputs overwritten (F2.3); no snapshot in `experiments/` |
| Re-evaluation of saved baseline models via CLI | F2.1/F2.4 (v1/v4 mismatch, symbol-list mismatch) |
| Prompt's `experiments/cycle_25/` layout & `research/cycle-25` branch | Already exist as completed cycles 25–34; user chose `experiments/2.0_phase1/` + `research/2.0-phase1` |

## 7. Files created / modified in Phase 1

- Created: `BASELINE_AUDIT.md`, `ROOT_CAUSE_ANALYSIS.md`, `RESEARCH_ROADMAP.md`,
  `EXPERIMENT_REGISTER.md` (this phase's four deliverables, repo root)
- Created: `experiments/2.0_phase1/` (required structure + README + evidence)
- Created (research artifacts): `experiments/results/20261218T131659/`, model card + joblib for the
  v4 health run
- Modified: none of `src/`, `tests/`, `config/` — **Phase 1 is read-only w.r.t. the platform**
