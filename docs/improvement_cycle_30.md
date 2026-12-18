# Improvement cycle 30 — catch-up after the break, and deep-history strategy verdicts

Date: 2026-12-17 · Trigger: 2-day break (missed paper sessions Dec 15–17);
catch up the paper clock, refresh all data through today, then re-run the
strategy families on the deep 2010 panel that cycle 29 built.
Outcome: session caught up cleanly; **deep history does not rescue any family —
swing's cycle-28 edge largely evaporates, positional stays strongest but still
fails every promotion gate.**

## 1. Catch-up (data + paper)

- Bars backed up to `data/processed/bars_backup_20261217` (164 files), then a
  full refresh `data download --start 2010-01-01` → **ok=76 failed=0,
  304,473 rows, 2010-01-04 → 2026-12-17**. (`save_processed` overwrites the
  whole parquet, so the start flag is mandatory on every refresh.)
- **`^INDIAVIX` added to `config/universe.yaml`** (instrument_type `index`,
  stored as `IDX_INDIAVIX`). It had never been in the universe and was
  silently stale — a gap the refresh surfaced. Now 4,164 rows through
  2026-12-17.
- Features / labels / regimes regenerated (EXIT=0). HMM re-fit on the longer
  panel: **HIGH_VOLATILITY 1,105 → 1,800 bars**; the Dec 15–17 fall (RELIANCE
  1283 → 1244) sits at ~0.99 HMM regime probability (**0 signals so far**).
  ⚠️ Corrigendum (same day): the live shadow gate checks `regime_rule`, not
  the HMM — and the rule label has been BULL_TREND since 2026-12-07, so the
  barrier is **not** armed. See `docs/regime_diagnostic_20261217.md` §4.
- **Paper clock catch-up** (`--resume`, 1 cycle): 10 → **7 open positions**.
  Three brackets closed during the drop:

  | Symbol | Exit | Entry → Exit | P&L (INR) |
  |---|---|---|---|
  | SBIN | STOP_LOSS | 1135.79 → stop (2026-12-16) | **−233.15** |
  | ITC | STOP_LOSS | 305.71 → 293.38 (2026-12-17) | **−268.27** |
  | SUNPHARMA | TAKE_PROFIT | 1950.36 → target (2026-12-17) | **+388.90** |

  Realized **−112.52** (reconciles exactly to the equity delta), equity
  **₹99,440.32 (−0.56%)**, cash ₹67,019.22, 14 pending orders = 7 brackets ×
  (stop + target). Kill switch inactive, data feed OK, reconciliation ok.
  Risk gates fired as designed: 28 `SIGNAL_REJECTED`
  (mostly `max_open_positions_reached`), 21 incidents all benign break
  artifacts (`state_restored` 13, `clock_stopped_by_user` 8).
- `paper review`: **25 cycles, 200 bars, 0 errors, 0 kill-switch cycles** →
  `reports/paper_trading/paper_review_20261217T162449.md`.

## 2. Deep-history strategy re-runs (2010 panel, 5 calendar folds, 75 symbols)

Same parameters as cycle 28 (positional ₹100k, swing ₹500k, 75 equities,
`--walk-forward-folds 5 --research-override` where gated), only the panel is
deeper (2010-01-04 → 2026-12-17 instead of 2016-12 → 2026-12).
Basis: all old/new numbers are recomputed here from the **walk-forward** runs
of each panel (`…115503`/`…115645` vs `…163105`/`…163245`) so the two columns
are like-for-like — t-stat = mean fold return / SE across the 5 folds, pooled
PF over the fold trade lists. Cycle 28's summary table quoted the single-run
eval basis instead (positional PF 1.260, t 1.10), which is why those absolute
values differ; the verdict is unchanged either way.

| Family | trades old→new | mean fold old→new | t old→new | pooled PF old→new | PF @2× costs old→new | harness old→new |
|---|---|---|---|---|---|---|
| positional (₹100k) | 153 → **229** | +0.580% → **+0.532%** | 0.85 → 0.80 | 1.188 → **1.106** | 1.076 → **1.007** | 79 → **76 DEPLOY** |
| swing (₹500k) | 384 → **532** | +1.180% → **+0.095%** | 0.86 → **0.21** | 1.122 → **1.006** | 0.973 → **0.875** | 74 → **73 DEPLOY** |

Fold windows (new): 2010-01-04→2013-05-20, 2013-05-21→2016-10-18,
2016-10-19→2020-03-11, 2020-03-12→2023-07-26, 2023-07-27→2026-12-17.

- positional folds: **+0.38%, −1.57%, −0.02%, +2.30%, +1.57%** (3/5 positive)
- swing folds: **+0.70%, −0.24%, −1.01%, +1.51%, −0.48%** (2/5 positive)
- Symbol-set sensitivity check: positional on the 50-symbol `models.yaml`
  list = 232 trades, mean fold **+0.769%** — same gate verdict either way.

Reports: `positional_event_20261217T163105.json` (75 syms; the earlier
`…T162714.json` is the 50-sym run), `swing_event_20261217T163245.json`.
Eval artifacts: `reports/backtest_eval_2026-12-17_220544.*` (positional, 76
DEPLOY), `…_220545.*` (swing, 73 DEPLOY).

## 3. Era stability (calendar-year P&L from the trade lists)

Like-for-like across panels, since old/new fold windows are not comparable:

- **positional**: 10/15 positive years (2012–2026). Worst: 2013 −1,372,
  2015 −1,388, **2026 −1,582** (old panel agrees: 2026 −1,471).
- **swing**: 9/15 positive years. Worst: 2016 −16,054, 2020 −8,252,
  **2026 −15,155** (old panel: 2026 −9,338).
- **Both families are losing in 2026** — consistent with the paper session's
  −0.56% and the active HIGH_VOLATILITY regime. The current regime is not one
  these rules make money in.

## 4. Honest verdict

- **Swing does not survive deeper history.** Mean fold +1.18% → +0.09%,
  t 0.21, PF 1.006, and it dies at 2× costs (0.875). Its cycle-28 "positive"
  reading was substantially a 2016+ sample artifact.
- **Positional remains the strongest family but clears nothing.** t=0.80
  (gate |t|≥2), PF 1.106 (gate >1.2), PF@2× costs 1.007 — one more friction
  notch and it is dead. Harness says DEPLOY (76); the significance and
  friction gates say no. Same optimism split as cycle 28.
- **More data did not flip the verdict** — echoing cycle 29's ML result
  (6-fold walk-forward unchanged at deeper history). The problem is not sample
  size.
- **No family is promoted.** PEAD (67 REFINE) and intraday (43 REJECT) were
  not re-run: PEAD needs earnings events (stays research-only, `enabled:
  false`), intraday needs intraday bars (the deep panel is daily).
  *Corrigendum (cycle 34): the PEAD justification was wrong — earnings
  announcement events existed since cycle 28 (`fundamentals_announcement_dates.parquet`),
  and PEAD's REFINE reading came from a 1-fold run. Its first proper WF5 run
  (75-sym) KILLs all three gates: t −1.04, PF 0.724, PF@2× 0.469. See
  `improvement_cycle_34.md`.*
- Paper continues as the real out-of-sample test (8–12-week verdict window
  from 2026-12-14); shadow barrier stays armed under the active
  HIGH_VOLATILITY regime.

## 5. Files

- `config/universe.yaml` — `^INDIAVIX` entry (was silently missing/stale)
- `reports/backtests/{positional_event_20261217T162714,positional_event_20261217T163105,swing_event_20261217T163245}.json`
- `reports/backtest_eval_2026-12-17_{220544,220545}.{json,md}`
- `reports/data_quality/ingest_20261217T{161819,161955}_quality.json`
- `reports/paper_trading/paper_clock_20261217T162259_report.{json,md}`,
  `paper_review_20261217T162449.md` (journal `.jsonl` is git-ignored)

Suite: 207 passed, 1 skipped, ruff clean.
