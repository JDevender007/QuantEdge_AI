# Improvement cycle 28 — the PEAD pivot, and a fold-slicing bug that changed every verdict

Date: 2026-12-14 · Trigger: strategy-pivot-designer `pivot` (cost_defeat) → build the
PEAD gap-up continuation candidate. Outcome: PEAD built and gated, **plus a
methodology bug found in the backtest runner that had been silently truncating
every strategy's history.**

## 1. What happened

The first PEAD backtest (`pead_event_20261214T112721.json`) produced only
**13 trades in 10 years** from a funnel of 2,775 announcement events → 132
candidate signals. A signal-level diagnostic (`_run_once` replay) executed
**58 trades** from the same signals — a runner discrepancy.

### Root cause

`run_event_backtest` sliced every symbol's bars/signals to the **shortest
symbol's row count** (`ref_len = min(len(f) for f in features)`). Symbols list
on different dates, so "first 817 rows" (JIOFIN, listed 2023-08) meant
2023–2026 for one name but 2016–2020 for ABB. Consequences:

- signals outside each symbol's truncated window were **silently discarded**
  (PEAD: 71 → 17 signals; swing: same class of loss across all families);
- fold windows were **calendar-scrambled** (fold 1 = "first 20% of rows" =
  different date ranges per symbol);
- the union equity curve still spanned 2016→2026, so the truncation was
  invisible in top-line metrics.

The bug was present since the initial commit (`bd57139`) — **every historical
event-backtest verdict in the repo was computed on truncated data.**

### Fix (`src/quantedge/backtesting/runner.py`)

- `build_global_calendar(features)` — sorted union of all symbol timestamps.
- `slice_fold_by_calendar(...)` — folds are now **date ranges** on the global
  calendar; each symbol keeps the bars whose timestamp lies in the window and
  signal `bar_index` values are remapped.
- Benchmark slicing per fold uses the same date window.
- Regression tests: `tests/unit/test_backtest_engine.py`
  (`test_fold_slice_*`, 3 cases: unequal lengths, window remap+drop, empty).

## 2. Corrected results (same parameters as the original runs)

| Family | trades old→new | PF old→new | harness old→new | t-stat | 2×-costs PF |
|---|---|---|---|---|---|
| swing (₹500k, 75 syms) | 125 → **354** | 0.807 → **1.046** | 66 REJECT → **74 DEPLOY** | 0.37 | 0.908 (dies) |
| positional (₹100k, 75 syms) | 51 → **145** | 0.978 → **1.260** | 60 REJECT → **79 DEPLOY** | 1.10 | 1.14 (survives) |
| intraday (₹100k, 5 syms) | 35 → 34 | 0.970 → 0.733 | 43 REJECT → **43 REJECT** | −0.74 | unchanged |
| pead (₹100k, 50 syms, override) | 13 → **50** | n/a → 1.060 | — → **67 REFINE** | 0.17 | 0.860 (dies) |

Eval artifacts: `reports/backtest_eval_2026-12-14_171840.*` (swing),
`…_172331.*` (positional), `…_172332.*` (intraday), `…_171841.*` (PEAD).
Source reports: `reports/backtests/{swing_event_20261214T114714,
positional_event_20261214T115216,intraday_event_20261214T115239,
pead_event_20261214T114454}.json`.

## 3. Walk-forward (5 calendar folds, fresh capital per fold)

| Family | fold returns (ratio) | positive folds | compounded |
|---|---|---|---|
| swing | +3.2%, −1.8%, +1.4%, +5.0%, −2.0% | 3/5 | ≈ +5.9% |
| positional | +0.48%, +0.10%, +0.79%, +2.89%, **−1.36%** | 4/5 | ≈ +2.9% |

Reports: `swing_event_20261214T115645.json`, `positional_event_20261214T115503.json`.

## 4. Honest verdict (backtest-expert methodology applied fully)

The harness's DEPLOY for swing/positional rests on expectancy and drawdown
alone. The skill's own significance and friction tests do **not** clear:

- **No family reaches statistical significance** (|t| < 2): swing 0.37,
  positional 1.10, PEAD 0.17.
- Swing **dies at 2× recorded costs** (PF 0.908). Positional survives 2× costs
  (≈1.14) and is the strongest candidate, but its **most recent fold is
  negative** (−1.36%, PF 0.70) — the opposite of a promotion signal.
- PEAD: REFINE — 50 trades, 5/10 positive years, t=0.17, dies at 2× costs.
  Stays research-only (`enabled: false`, risk gate `strategy_disabled`).
  *Superseded by cycle 34: that run was `walk_forward_folds: 1`; under a real
  5-fold walk-forward PEAD KILLs all gates (PF 0.724 on the 75-sym panel) —
  see `improvement_cycle_34.md`.*

**Conclusion: the corrected numbers upgrade "clearly broken" to "marginally
positive but unproven". No family passes promotion gates.** The pivot
recommendation stands but nothing is adopted without gates; paper continues on
the existing 10-position swing session as the out-of-sample test.

## 5. Files

- `src/quantedge/backtesting/runner.py` — calendar-based folds (the fix)
- `tests/unit/test_backtest_engine.py` — 3 regression tests
- `src/quantedge/strategies/pead.py`, `config/strategies/pead.yaml`,
  `tests/unit/test_pead.py` — PEAD strategy (8 tests), research-only
- `src/quantedge/strategies/{config,runner}.py`, `src/quantedge/main.py` —
  pead registration
- `docs/skills_review_20261214.md` — addendum pointing here (verdicts superseded)

Suite: 198 passed, ruff clean.
