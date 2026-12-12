# Market Data Providers — Research Record (Phase 2, 2026-12-11)

Evidence gathered this phase: direct fetches/probes from the dev machine.
Anything not verified below is marked **unverified** — do not rely on it.

## Selected for Phase 2: Yahoo Finance chart endpoint (`yahoo_finance_chart`)

- **Verified live:** `GET https://query2.finance.yahoo.com/v8/finance/chart/<symbol>?range=1y&interval=1d&events=div,split`
  returned HTTP 200 for `^NSEI` and `RELIANCE.NS`; 247 daily bars each.
  A full pipeline run ingested ^NSEI + RELIANCE, TCS, HDFCBANK, INFY,
  ICICIBANK (1,482 raw bars, 2025-12-11 → 2026-12-11 session dates).
- **Nature:** unofficial/undocumented endpoint. No SLA. Rate limits
  **unverified**; it may later require cookies/crumbs or block automated use.
- **Rights:** Yahoo data terms restrict redistribution and commercial use.
  QuantEdge stores data **locally only** (`data/` is git-ignored); nothing is
  redistributed or committed. Research use only. Not for live execution.
- **Frequency/depth (as observed):** 1m/5m/15m/60m/1d intervals accepted by
  the endpoint; depth depends on interval (Yahoo limits intraday history) —
  **unverified** per-interval limits; Phase 2 uses daily only.
- **Known quirks found in real data:** one null close in ^NSEI 1y daily
  (dropped by cleaning, counted); daily timestamps are 09:15 IST bar starts.

## Evaluated, not selected in Phase 2

| Provider | Verified facts | Why not now |
|---|---|---|
| NSE India (official) | `nseindia.com` API returned **503** and archive pages timed out / 404 from this network on 2026-12-11. | Cannot automate reliably yet; retry later with proper session handling and terms acknowledgement. Official files can enter via the CSV provider. |
| BSE India (official) | Not probed successfully this phase (**unverified**). | Same as NSE; future CSV/API adapter behind `BaseProvider`. |
| Zerodha Kite Connect | Docs confirm: paid developer account tied to a Zerodha trading account, `api_key`/`api_secret` app registration, historical candle + WebSocket APIs exist. | Requires credentials/payment; broker integration is Phase 12. No credentials in repo, ever. |
| Upstox / DhanHQ / Angel One SmartAPI | Listed as candidates in the master prompt; official docs **not yet verified** this phase. | Verify docs + algo rules in Phase 12 before any adapter. |
| Alpha Vantage / FMP | **Unverified** this phase (API keys required; Indian-exchange coverage/limits to confirm). | Only if Yahoo/NSE routes fail; key-gated. |

## Adapter contract

All providers implement `quantedge.data.providers.base.BaseProvider`:
`get_instruments`, `get_historical_data`, `get_latest_quote`,
`get_market_status`, `get_corporate_actions`, `get_market_depth`.
Unsupported capabilities raise `ProviderError` explicitly — never fake data.

Current adapters: `YahooChartProvider`, `CsvFileProvider` (local/NSE/BSE
downloaded files, `<SYMBOL>_<freq>.csv`).

## Corporate actions (Phase 2 scope)

Yahoo payload `events` (dividends/splits) are parsed (`CorporateAction`)
but **not yet applied** to adjust prices; `adj_close` is stored alongside
raw `close`. Full split/bonus/rights adjustment pipeline is a later phase —
do not treat `close` as adjusted. This is a known limitation, not a bug.
