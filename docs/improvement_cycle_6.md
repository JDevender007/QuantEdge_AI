# Improvement Cycle 6 (2026-12-13): exact NSE announcement dates for fundamentals

## What changed

Fundamental features previously became usable at a conservative
`period_end + 60d` for every filing. They now use the **actual exchange
filing timestamp** from NSE's official corporate-announcements API
(`src/quantedge/fundamentals/nse_filings.py`): items whose text states
financial results for the "period/quarter/year ended <date>" are parsed
to `period_end -> earliest filing datetime (IST converted to UTC)`,
stored in `data/external/fundamentals_announcement_dates.parquet`, and
merged point-in-time in `build_fundamental_features`. Periods without a
parsed filing date keep the +60d fallback.

Anti-leakage guardrails, each regression-tested:

- **Board-meeting intimations excluded** (descriptions/text indicating a
  scheduled meeting to consider/approve results are filed *before*
  results are submitted — using them would leak).
- **Announcement before period_end rejected** → +60d fallback (one live
  case found: COALINDIA FY22 matched a comparative-period mention dated
  6 days before period end).
- Keys/values normalized across `date`/`Timestamp` round-trips.

## Coverage (full 85-symbol fetch, 2026-12-13)

- Screener results: 77/85 symbols (943 quarterly + 693 annual rows,
  identical to cycle 3; same 8 renamed/delisted failures, recorded).
- NSE announcement dates: **4,325 rows, 77 symbols, periods
  2004-06-30 → 2026-09-30, zero fetch failures.**
- Matched to Screener periods: quarterly **828/943 (87.8%)**, median lag
  **31d** (mean 32.2, max 73); annual **581/693 (83.8%)**, median lag
  **46d** (mean 43.7). 824/828 matched quarters become usable earlier
  than the +60d fallback; 42 annual periods (mostly COVID-delayed
  2020/21 filings) become usable *later* — the fallback would have
  leaked those, actual dates fix that too.
- Unmatched periods (12.2% quarterly / 16.2% annual) use +60d.

## Re-evaluation (PIT universe, v4 features, exact-date fundamentals)

| Evaluation | Result |
|---|---|
| ML single-split | LogReg test +0.23%, XGB +2.81%, LGBM −7.47%, CatBoost −10.95%, RF −9.29%; majority +5.86% still best; no gates pass |
| Walk-forward OOF | LogReg bal-acc 0.365, sim −19.7% (PF 0.84); LGBM 0.355, sim −33.3% (PF 0.79) |
| Positional event (PIT + fund filter) | 51 trades, PF 1.06, +0.43% (was PF 1.13, +0.87% under +60d) — still < 1.2, stays disabled |

Exact announcement timing removes a lookahead approximation and a
timeliness sacrifice, and slightly improves walk-forward expectancy,
but **no candidate passes validation gates or beats baselines net of
costs**. The evidence bar for any approval claim is unchanged.
