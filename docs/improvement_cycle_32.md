# Improvement cycle 32 — H1: block positional SIDEWAYS entries (causal labels)

Date: 2026-12-18 · Trigger: pre-registered H1 from
`docs/regime_diagnostic_20261217.md` §5, approved for testing.
Outcome: **KILL** — the filter improves every headline metric but fails two of
the three pre-registered promotion gates (|t| ≥ 2, PF > 1.2). No rule change.

## 1. What was tested

- **H1:** drop positional entry signals whose *entry session's* market regime
  is SIDEWAYS, so the family stops bleeding in chop (diagnostic §2: SIDEWAYS
  trades PF 0.459 vs ex-SIDEWAYS 1.341).
- The production `regime_rule` column is fit ONCE on the train split of the
  whole panel: its vol-quantile thresholds use data that, for early sessions,
  lies in the future. Fine for attribution, **not admissible in a backtest
  entry filter** — so H1 got its own label derivation.

## 2. Point-in-time labels (`src/quantedge/regimes/causal.py`)

- Same rule and branch order as the production `VolatilityRuleDetector`
  (HIGH/LOW vol quantiles → trend > +2% / < −2% → SIDEWAYS), but the
  quantile thresholds are computed on an **expanding window of strictly-past
  sessions only** (`realized_vol_20.shift(1)`), min_history = 252 sessions.
- Days with < 252 prior sessions or NaN vol get **no label**, and the filter
  blocks only on positive evidence: unlabeled = never blocked (production
  labels NaN-vol days SIDEWAYS; for a filter that would block on missing data
  instead of on market state).
- Pre-registration asked for "thresholds fixed on the validation folds only";
  this implementation is **stricter** — thresholds never see any future data,
  not even inside the current fold.
- Agreement with production labels: **85.8%** over 3,893 labeled sessions.
  Differences concentrate exactly where leakage matters: production SIDEWAYS
  → causal LOW_VOLATILITY on 109 days (early-panel vol was lower, so the
  full-sample 25th percentile is too high for early days), causal SIDEWAYS →
  production HIGH_VOLATILITY on 79 (expanding thresholds react faster).
  Labeled sessions: 3,893 of 4,165 (272 = 252 warm-up + ~20 NaN-vol).

## 3. Wiring

- `backtest run --regime-block SIDEWAYS` (research-only flag) →
  `run_event_backtest(regime_block=[...])` drops matching signals before
  fold slicing; blocked counts recorded in the report
  (`regime_blocked_signals_{by_symbol,total}`).
- Signals are keyed by **session date** (UTC-normalized) so intraday 09:15+
  IST stamps resolve to their session; unknown labels fail loud
  (`validate_block`).
- Default path untouched: `regime_block=None` skips the whole block.

## 4. Reproducibility check (and the 50-vs-75 gotcha)

- First re-run of the "baseline" did **not** match the 12-17 report: 232
  trades vs 229, different fold returns. Root cause: the 12-17 deep runs
  used the **75-symbol `universe.yaml` equity list passed via `--symbols`**,
  while a bare `backtest run` uses `models.yaml`'s 50-symbol NIFTY list —
  cycle 30 documented the 50-symbol run as a sensitivity check
  (`improvement_cycle_30.md` §2, "232 trades, mean fold +0.769%"), and
  today's bare run reproduced those numbers exactly. The 75-symbol list was
  reconstructed as `universe.yaml` equities and verified set-equal to the
  12-17 report's symbols.
- With the correct list the baseline reproduces the 12-17 run
  **bit-identically**: 229 trades, PF 1.106486, identical fold returns —
  confirming the cycle-32 code changes altered nothing by default.
- The engine is deterministic across processes: three independent runs
  (two with `PYTHONHASHSEED=0`, one with a random seed) produced identical
  trade sets (232/232/232 on the 50-symbol panel).

## 5. Results (pre-registered gates: |t| ≥ 2, PF > 1.2, PF@2× costs > 1.0)

75-symbol deep panel, positional ₹100k, 5 calendar folds, 2010-01-04 →
2026-12-17, costs in every fold, t = mean fold return / SE over 5 folds,
pooled PF over the fold trade lists (cycle-30 basis, like-for-like).

| | trades | folds | pos | t | PF | PF@2× | net ₹ | wr |
|---|---|---|---|---|---|---|---|---|
| baseline (repro = 12-17) | 229 | +0.38, −1.57, −0.02, +2.30, +1.57 | 3/5 | 0.796 | 1.106 | 1.007 | 2,610 | 0.467 |
| **H1 block SIDEWAYS** | 233 | +0.42, −0.86, +0.71, +3.77, +0.74 | **4/5** | **1.257** | **1.194** | **1.086** | **4,737** | 0.498 |

- 9,272 entry signals blocked.
- **Gate verdict: KILL.** |t| 1.257 < 2 ✗ · PF 1.194 < 1.2 ✗ (by 0.006) ·
  PF@2× 1.086 > 1.0 ✓.
- 50-symbol sensitivity panel (same command without `--symbols`): baseline
  t 0.982 / PF 1.144 / PF@2× 1.045 → H1 t 1.306 / PF 1.179 / PF@2× 1.074
  (7,768 signals blocked). **Same verdict: KILL** — no gate passes there
  either.
- Honest observations: the filter improves *every* metric and flips fold 3
  positive, but the improvement is not large or consistent enough to clear
  the pre-registered bar; trades went **up** (229 → 233), not down to the
  diagnostic's predicted 183 — blocking entries frees the risk budget for
  other entries instead of purely removing trades. Per pre-registration:
  no promotion, no parameter shopping, no "try adjacent labels" iteration.

## 6. Files

- `src/quantedge/regimes/causal.py` — point-in-time rule labels
- `src/quantedge/backtesting/runner.py` — `regime_block` filter + label map
- `src/quantedge/main.py` — `--regime-block` CLI flag
- `tests/unit/test_regime_block.py` — 9 tests (causality, branches, blocker)
- Reports: `positional_event_20261218T062908.json` (75-sym baseline),
  `…T063013.json` (75-sym H1), `…T061208/T061253.json` (50-sym baseline/H1),
  `…T061936/T062022.json` (determinism check, identical trade sets)

Suite: 216 passed + 1 skipped (207 baseline + 9 new), ruff clean.
