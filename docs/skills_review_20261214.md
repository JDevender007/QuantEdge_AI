# Trading Skills Review — 2026-12-14

Four methodology skills from the agent skill library were applied to QuantEdge AI's
existing research artifacts. Scope was **methodology only**: no strategy was adopted,
no live/paper setting was changed by a skill, and every number below comes from a real
project artifact (no fabricated results).

| Skill | Applied to | Headline result |
|---|---|---|
| backtest-expert | canonical swing / positional / intraday backtests | **REJECT (Abandon) ×3** |
| residual-edge-analyzer | 10y swing daily returns vs market + PIT equal-weight | **no independent edge** |
| strategy-pivot-designer | 9 chronological swing iterations | **stagnation → `pivot`** |
| position-sizer | 10 live paper positions + strategy trade stats | **Kelly budget = $0** |

Cross-check: all four skills independently point the same way — the current rule
families have no positive expectancy net of costs.

---

## 1. backtest-expert — rule-based families

Evaluated the canonical backtest reports with the skill's scoring harness
(`reports/backtest_eval_*.json`, `reports/skills_review/backtest_eval_*.json`).

| Family | Score | Decision | PF | Net expectancy / trade |
|---|---:|---|---:|---:|
| swing (rule, 10y event backtest) | 66/100 | **REJECT** | 0.807 | −0.494% |
| positional | 60/100 | **REJECT** | 0.978 | −0.080% |
| intraday | 43/100 | **REJECT** | 0.970 | −0.010% |

All three carry verdict `Abandon`. Key evidence already documented in
`docs/improvement_cycle_25.md`: the swing edge is **cost-defeated** (raw edge thin,
round-trip costs + modeled 0.07% slippage consume it). The intraday score is further
depressed by the short test period. No parameter tuning was performed — per the
skill's own guidance, tuning a negative-expectancy family is overfitting.

Artifacts: `reports/backtest_eval_2026-12-14_155939.{json,md}` (swing),
`…155940…` (intraday), `reports/skills_review/backtest_eval_2026-12-14_160146.{json,md}` (positional).

## 2. residual-edge-analyzer — is there alpha beyond the market?

Inputs built by `scripts/build_residual_edge_inputs.py`:
`reports/skills_review/swing_residual_returns.csv` (2,467 daily rows, 2016-12-12 →
2026-12-11), `swing_residual_config.json` (predeclared baselines, point-in-time
equal-weight universe, cost model applied).

| Model | R² | Annualized alpha | HAC t | Residual edge ratio |
|---|---:|---:|---:|---:|
| market (primary) | 0.0154 | **−0.544%** | −1.188 | −0.429 |
| PIT equal-weight | 0.0196 | −0.589% | — | −0.465 |
| market + equal-weight | 0.0204 | −0.603% | — | −0.476 |

**Verdict: `RESIDUAL_FRAGILE` / `REVIEW_REQUIRED` — no independent residual edge.**
Alpha is *negative*, insignificant (|t| < 2), and R² ≈ 0.015: the strategy's return
series is essentially unexplained noise relative to the market, and what it does
explain is on the wrong side.

Honest interpretation of the warnings (not config bugs):

- `ROLLING_ANALYSIS_INCOMPLETE` (2,009 of 2,405 windows unestimable): the strategy
  holds cash **86% of days**, so 2,009/2,405 63-day windows have zero return
  variance and the rolling regression cannot be fit. This is a structural property
  of a rarely-trading strategy, not a parameter error.
- `NOT_OUT_OF_SAMPLE`: true — inputs are in-sample by construction; treat as exploratory.
- `MULTICOLLINEARITY` (VIF > 10 on market + equal-weight): expected — the two equity
  baselines are near-collinear; only affects the sensitivity model, not the primary.

Report: `reports/skills_review/swing_residual_report.{json,md}`.

## 3. strategy-pivot-designer — iteration history says stop tuning

`scripts/build_iteration_history.py` appended 9 chronological real swing runs to
`reports/skills_review/iteration_history.json` and ran the stagnation detector.

- **Diagnosis: `pivot`** — trigger `cost_defeat` (expectancy −0.494, PF 0.81, slippage already tested).
- Score trajectory: `[62, 72, 65, 70, 76, 75, 68, 75, 66]` — no upward trend across 9 runs.

Three pivot proposals generated (`pivot_report_swing_rule_v1_20261214_103828.md`,
manifest + drafts under `reports/skills_review/pivot_drafts/`):

| # | Proposal | Type | Combined score |
|---|---|---|---:|
| 1 | **PEAD earnings-drift (gap-up continuation, 7d horizon, 6% stop)** | exportable (ticket draft) | 0.72 |
| 2 | statistical pairs | research_only | 0.69 |
| 3 | mean-reversion reframe | research_only | 0.68 |

Proposal 1 is the only exportable candidate and requires a **data feasibility check**
before anything else: earnings-gap metadata locally is thin (E5 news was data-starved
at 106 articles, no sector metadata). Pairs research is blocked on sector metadata.

## 4. position-sizer — sizing vs. the live paper book

Skill script run against the real paper account (₹100,000) and the real strategy stats:

- **Kelly budget = $0.00 for both swing (wr 38.4%, win 5.386 / loss 4.160) and
  positional (wr 41.2%, win 8.74 / loss 6.26).** Negative-edge statistics ⇒ Kelly
  says do not trade at all — an independent, quantitative confirmation of the
  backtest-expert REJECT verdicts.
- Fixed-fractional check on the ASIANPAINT fill (entry 2,641.848 / stop 2,497.748):
  skill sizes **1 share** (risk ₹144.10 = 0.14% of equity) at fill prices; the paper
  engine bought **2 shares** because it sizes at *signal-time* entry_ref (2026-12-11
  close), where the per-share stop distance was smaller.
- Actual risk of the held 2 shares at fill: 2 × ₹144.10 = **₹288.20 = 0.29% of equity**
  — within `max_risk_per_trade` (0.50%) but **above the 0.25% target**. The gap is the
  signal→next-open price gap, a real (small) sizing drift worth remembering: sizing is
  computed pre-gap, risk is realized post-gap.

Artifacts: `reports/skills_review/position_sizer_*.json`, `position_sizer_{asianpaint_ff,kelly_swing,kelly_positional}.json`.

---

## 5. Bug found and fixed while applying position-sizer

**`max_open_positions: 2` (config/risk.yaml) was not being enforced against pending orders.**

The risk engine counted only *filled* positions. In a same-cycle batch every signal
sees an empty/partial book, so the cap never trips:

- paper run opened **10 positions on a declared cap of 2** (2026-12-14);
- the canonical swing backtest reached **12 concurrent** positions (242 days above 2) —
  i.e. historical results were produced while ignoring the declared cap.

**Fix** (`src/quantedge/risk/engine.py`): a pending order on a symbol with *no filled
position* is a pending **entry** and now occupies a slot
(`pending_entries = pending_symbols − open_positions.keys()`); pending **exits** on
held symbols do not consume a slot. No call-site changes — both the paper service and
the backtest engine already pass `pending_symbols`.

**Regression test** (`tests/unit/test_risk_and_costs.py`): 1 filled + 1 pending entry ⇒
`max_open_positions_reached`; 1 filled + pending exit on the same symbol ⇒ approved.

Consequences (deliberate, no trading decisions taken unilaterally):

- The 10 already-open paper positions are untouched (they carry OCO brackets);
- all **new** entries are now correctly blocked until positions close, per config;
- caveat: the REJECT verdicts above were computed under cap-ignoring behavior. A
  stricter cap can only reduce trades, so it cannot turn a negative-expectancy
  family positive — but a re-run under the fixed cap is the honest next experiment
  if any further swing iteration is attempted.

Suite after the fix: **189 passed, 1 skipped**, `ruff check src tests scripts` clean.

---

## Synthesis

1. **Do not trade the current rule families.** Three independent methods agree:
   backtest-expert (REJECT ×3), Kelly ($0), residual alpha (negative, insignificant).
2. **Stop tuning swing.** Nine iterations, flat score trajectory, cost-defeat trigger → pivot.
3. **Best next research candidate: PEAD gap-up continuation** — gated on an earnings-gap
   data feasibility check (do not build it before the data exists).
4. **Risk enforcement gap closed** — the declared position cap now actually binds.

## Artifact index

- `reports/skills_review/` — all skill outputs (evals, iteration history, pivot
  diagnosis/report/manifest/drafts, residual inputs+report, position-sizer reports)
- `reports/backtest_eval_*.json` — family evaluations
- `scripts/build_iteration_history.py`, `scripts/build_residual_edge_inputs.py` — reproducible input builders
- `src/quantedge/risk/engine.py`, `tests/unit/test_risk_and_costs.py` — cap fix + regression test

## ADDENDUM (2026-12-14, cycle 28): verdicts superseded

A fold-slicing bug found while building PEAD showed that every backtest above ran
on **truncated, calendar-scrambled data** (`ref_len = min(rows)` sliced each
symbol at a different date). Corrected runs change the picture: swing 66→74
DEPLOY, positional 60→79 DEPLOY, intraday 43→43 REJECT (unchanged), PEAD 67
REFINE — but **no family passes significance (|t|<2) or the promotion gates**,
and swing dies at 2× costs. See `docs/improvement_cycle_28.md` for the fix,
corrected numbers, and walk-forward folds. The top-line recommendation ("do not
trade the rule families yet") still holds, now for a stronger reason: the old
REJECTs were computed on broken data, and the new DEPLOYs are not significant.
