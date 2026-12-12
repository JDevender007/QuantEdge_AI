# Data Dictionary — Canonical Bars (Phase 2)

Canonical schema for every provider (`quantedge.data.schemas.CANONICAL_COLUMNS`),
stored as Parquet in `data/processed/bars/<SYMBOL>_<freq>.parquet`
(index symbols use the `IDX_` filename prefix, e.g. `IDX_NSEI_1d.parquet`).

| Column | Type | Definition | Notes |
|---|---|---|---|
| timestamp | timestamptz (UTC) | Bar start, canonical UTC | Daily NSE bars arrive as 09:15 IST (=03:45 UTC) session starts. Never naive. |
| exchange | string | NSE / BSE | Exchange session timezone is Asia/Kolkata. |
| symbol | string | Canonical symbol, e.g. `RELIANCE`, `^NSEI` | Provider symbol kept in `provider_symbol` (Instrument), e.g. `RELIANCE.NS`. |
| instrument_token | string, nullable | Broker/exchange token | Null until a broker adapter supplies one. |
| open/high/low/close | float INR | Traded OHLC (unadjusted) | Null only in raw data; cleaning drops+counts such rows. |
| adj_close | float INR, nullable | Split/dividend-adjusted close | From provider when available; adjustment methodology is provider's — verify before research use. |
| volume | Int64, nullable | Shares traded in bar | Nulls flagged by validator (common for indices). |
| turnover | float, nullable | Traded value (INR) | Null from Yahoo; CSV/official files may supply it. |
| vwap | float, nullable | Bar VWAP | Null from Yahoo daily; compute only from intraday bars later. |
| data_source | string | e.g. `yahoo_finance_chart`, `csv_file` | Provenance for every row. |
| data_frequency | string | `1m,5m,15m,60m,1d,1wk` | |
| ingestion_timestamp | timestamptz (UTC) | When QuantEdge fetched/stored the row | One timestamp per ingestion run/symbol fetch. |

Missing-value policy: raw rows keep nulls and are stored verbatim in
`data/raw/<provider>/` (unique filename per run, never overwritten).
Cleaning drops missing-OHLC and exact-duplicate rows **with counts recorded**
in the quality report; conflicting duplicates are never silently resolved.

Universe point-in-time note: `config/universe.yaml` membership is as of its
`as_of` date only. Historical constituent membership is not yet implemented.
