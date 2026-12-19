# DERIVATIVES_DATA_AUDIT

Cycle 27, Phase 4 · 2026-12-19 · Branch `research/cycle-27`

**Scope and rules:** read-only feasibility audit. No subscription was purchased, no
credentials requested, and no futures price was fabricated or substituted with equity
prices. Where data is unavailable the blocker is documented instead.

## 1. Verified availability (live probes)

| Probe | URL | Result |
|---|---|---|
| NSE F&O bhavcopy (UDiFF), 2026-12-01 | `nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_20261201_F_0000.csv.zip` | **HTTP 200**, 1,191,935 bytes |
| NSE F&O bhavcopy (UDiFF), 2024-01-01 | same pattern `..._20240101_F_0000.csv.zip` | **HTTP 200**, 1,681,680 bytes |
| Legacy derivatives bhavcopy (2024-01) | `archives.nseindia.com/content/historical/DERIVATIVES/...` | HTTP 503 |
| Legacy derivatives bhavcopy (2023-01) | `archives.nseindia.com/content/historical/DERIVATIVES/...` | HTTP 503 |
| Legacy filename on the new host | `nsearchives.nseindia.com/content/fo/fo01JAN2024bhav.csv.zip` | HTTP 404 |
| NSE live option-chain API | `nseindia.com/api/option-chain-indices?symbol=NIFTY` | HTTP 403 (needs a browser session) |
| Yahoo Indian futures | (documented cycle-20 finding B11) | No tickers - 404s |

One file (2026-12-01) was downloaded to a temp directory and inspected only to document
its real schema - it is not committed and is not redistributed.

## 2. Verified file content (2026-12-01 sample)

- 38,004 contract rows. Columns include: `TradDt`, `BizDt`, `Sgmt`, `FinInstrmTp`, `ISIN`,
  `TckrSymb`, `SctySrs`, `XpryDt`, `FininstrmActlXpryDt`, `StrkPric`, `OptnTp`,
  `FinInstrmNm`, `OpnPric`, `HghPric`, `LwPric`, `ClsPric`, `LastPric`, `PrvsClsgPric`,
  `UndrlygPric`, `SttlmPric`, `OpnIntrst`, `ChngInOpnIntrst`, `TtlTradgVol`, `TtlTrfVal`,
  `TtlNbOfTxsExctd`, `NewBrdLotQty`.
- Instrument types: stock options 30,474 · index options 6,861 · stock futures 651 ·
  index futures 18.
- Underlyings include NIFTY, BANKNIFTY, NIFTYNXT50, MIDCPNIFTY, FINNIFTY and individual
  stocks (ICICIBANK, APLAPOLLO, ...).
- **No bid/ask or depth columns.**

## 3. Requirement-by-requirement audit

| Requirement | Provider / source | Coverage | Resolution | Licensing | API availability | Cost | Data quality | Missing periods | Integration complexity |
|---|---|---|---|---|---|---|---|---|---|
| NSE equity futures | NSE F&O bhavcopy (UDiFF) | verified 2024-01-01 and 2026-12-01; pre-UDiFF history NOT verified | daily | NSE public data; local research only, never redistributed | direct HTTPS archive (200) | free | official exchange data | pre-UDiFF period unconfirmed | LOW: csv.zip, one row per contract |
| Index futures | same | same | daily | same | same | free | official | same | LOW |
| Continuous futures | constructed from daily contracts | from bhavcopy | daily | derived | n/a | free | good (roll rule is our choice) | follows bhavcopy | MEDIUM: roll logic (expiry/OI) |
| Futures open interest | bhavcopy `OpnIntrst`, `ChngInOpnIntrst` | same | daily | same | same | free | official | same | LOW |
| Futures basis | futures settlement/close vs `UndrlygPric` | same | daily | derived | n/a | free | good | same | LOW |
| Contract rollover | expiry + OI in bhavcopy | same | daily | derived | n/a | free | good | same | MEDIUM |
| Expiry calendar | `XpryDt` / `FininstrmActlXpryDt` | same | daily | derived | n/a | free | exact | same | LOW |
| Options implied volatility | COMPUTED from option settlement prices + underlying + strike + expiry (Black-Scholes) | same | daily | derived | n/a | free | model error (rate, dividend, exercise style) | same | MEDIUM: needs a pricing model and filters |
| Options open interest | bhavcopy options rows (`OpnIntrst`) | same | daily | same | same | free | official | same | LOW |
| Bid-ask data | NSE live feed / broker API | none stored | tick | broker terms | live option-chain API 403; broker API requires paid subscription | paid | vendor-dependent | all history | HIGH - **BLOCKED** (no purchase) |
| Market depth | same as bid-ask | none stored | tick | same | same | paid | vendor-dependent | all history | HIGH - **BLOCKED** |

## 4. Blockers and conclusions

- **Available for free, verified:** daily index and equity futures/options prices, open
  interest, underlying price, settlement, expiry and strike - enough to build continuous
  futures, basis, OI analytics, rollover and an expiry calendar, and to *compute* IV.
- **Blocked:** bid-ask spreads and market depth (need a paid live feed or broker API; no
  purchase is permitted). Any execution-quality claim about derivatives is therefore out
  of scope.
- **Unverified:** pre-UDiFF historical coverage (legacy archive paths returned 503/404).
  A later phase may confirm the original archive layout, but until then coverage claims
  are limited to the verified dates.
- **No equity-price substitution** was used anywhere: futures-specific analysis will only
  run if the derivatives data is actually integrated.

**Recommendation:** derivatives work is feasible at the daily-bar level. If approved,
the next step would be a small ingestion module for the UDiFF F&O bhavcopy with the
usual provenance and append-only storage. Nothing is implemented in this phase.
