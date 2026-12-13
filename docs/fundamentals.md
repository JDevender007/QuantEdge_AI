# Point-in-Time Fundamentals (Improvement Cycle 3)

## Source and availability convention

- **Source:** Screener.in consolidated quarterly + annual results tables
  (public pages, fetched politely with a descriptive UA and delay).
  77/85 ever-member symbols fetched (943 quarterly rows, 693 annual rows);
  failures are renamed/delisted slugs (HPCL, LTIM, TATAMOTORS, ZOMATO,
  INFRATEL, IBULHSGFIN, ULTRATECH, HINDUNILVR.NCBBS) recorded in the fetch
  report — those symbols simply have no fundamental features.
- **Availability (anti-leakage):** since cycle 6, results become usable at
  the **actual NSE filing timestamp** parsed from official
  financial-result announcements (`fundamentals/nse_filings.py`;
  4,577 dates, 77 symbols, zero fetch failures; 94.1% of quarterly and
  86.6% of annual Screener periods matched, median lags 31d/44d —
  cycle 7 added ordinal-date and terse-text patterns).
  Board-meeting intimations are excluded and announcements dated before
  period_end are rejected. Unmatched periods fall back to the
  conservative **period_end + 60 days** (quarterly due ≤45d, annual ≤60d
  under LODR timelines) — late filings beyond 60d would leak under the
  fallback, which is why actual dates matter (42 annual periods,
  mostly COVID-era, were filed >60d after period end).
- **Coverage:** quarterly table visible from Sep 2023 (13 quarters), so
  quarterly features exist only from ~Nov 2023 announcements; annual
  table spans Mar 2015–2026, giving long history from 2017 announcements.

## Features (11, PIT as-of merged per bar)

Annual: sales/profit YoY growth, operating margin, net margin.
Quarterly: sales/profit/EPS YoY growth, operating/net margin.
Ages: days since latest announced annual/quarterly period-end.
Files: `data/features/<SYM>_1d_fundamentals_v1.parquet` (git-ignored,
rebuildable via `fundamentals fetch` + `fundamentals build-features`).

## Integration results (all with PIT universe + fundamentals)

| Evaluation | With fundamentals | Before (PIT, no fund) |
|---|---|---|
| ML single-split test sim | LogReg **+2.83%** (PF 1.05), XGB +0.67%; RF/LGBM/CatBoost −2.6%…−13.2%; majority +5.86% still beats all | LogReg −4.58%, all negative |
| Walk-forward OOF | bal-acc 0.362–0.363; sims −23.7% / −35.6% (LogReg/LGBM) | bal-acc 0.362–0.367; sims −28.3% / −29.1% |
| Inner-val log-loss (LGBM) | 0.8366 | 0.8445 (fundamentals help validation slightly) |
| Positional event | **identical trades** (63, PF 0.69) — quality filter (net margin ≤0 or sales YoY < −20%) never triggers: large-caps here rarely print negative quarterly margins (RELIANCE: 0 such quarters in window) | same without filter |

Single-split ML test sims improved for LogReg/XGB with fundamentals
but remain below the always-long majority baseline in a bull test
window, and walk-forward pooled sims got no better. **Fundamentals
add a small validation-log-loss gain and no tradable edge.**

Cycle 6 replaced the +60d availability lag with actual NSE filing
dates where parsed (see docs/improvement_cycle_6.md): ML/WF/positional
reruns were materially unchanged (positional PF 1.06, still disabled).

## Limitations

- Screener history depth (13 quarters visible) caps quarterly features;
  annual features carry the long history. Recovering pre-2023 quarters
  from original NSE filing PDFs was probed in cycle 11
  (docs/improvement_cycle_11.md): attachments are multi-MB ZIPs with
  layout-dependent, partly OCR-corrupted table text — deferred as not
  integration-grade, given fundamentals show no edge on clean data.
- Renamed/delisted tickers (LTIM, TATAMOTORS→TMPV, ZOMATO→ETERNAL)
  have gaps; TMPV/ETERNAL pages cover recent economics only.
- Values are as-displayed consolidated figures (Rs crores); restatements
  are not tracked (Screener shows restated history — a mild
  lookahead channel vs original filings, bounded by the announcement
  date now applied).
