# Regulatory Compliance Checklist (Phase 12)

Live trading **must not** be enabled while any required item below is
`OPEN`. Evidence is recorded honestly: `VERIFIED` = read on an official
source this session; `UNVERIFIED` = could not be confirmed from a
reachable official page (SEBI/NSE sites returned 200-homepage/403/404
probes) — these need the account holder / broker to confirm in writing.

| # | Requirement | Official source | Status | Evidence / owner action |
|---|---|---|---|---|
| 1 | Broker API permissions for the account (developer app, API key) | Kite Connect docs (developer account setup) | VERIFIED (docs) | Zerodha trading a/c + 2FA + developer app required. Owner: create app, store keys in env only. |
| 2 | Daily login/token lifecycle | Kite user docs: access_token expires 06:00 next day (regulatory) | VERIFIED (docs) | Adapter implements checksum exchange; morning login runbook required before any session. |
| 3 | Order types/products/validity supported | Kite orders docs | VERIFIED (docs) | MARKET/LIMIT/SL/SL-M; CNC/MIS/NRML/MTF; DAY/IOC/TTL mapped in adapter. |
| 4 | Rate limits (orders/quotes/historical) | Kite rate-limit docs | OPEN | Not extracted this session (page not fetched). Confirm current per-second/daily limits with broker before any automated submission. |
| 5 | SEBI retail algo-trading framework (registration/approval of algos, responsibilities) | SEBI (sebi.gov.in) | OPEN — UNVERIFIED | SEBI homepage reachable (200) but the specific circular text was not retrieved this session. Obtain current circular + applicability to this setup from SEBI/broker in writing. |
| 6 | Exchange algo identification / approval (NSE/BSE) | NSE/BSE regulations | OPEN — UNVERIFIED | NSE pages returned 403/timeouts in probes. Confirm with broker whether exchange algo registration/static-IP applies to this account/API category. |
| 7 | Static IP requirement for API orders (if applicable) | SEBI/broker | OPEN — UNVERIFIED | Do not assume. Broker must confirm whether order placement from the deployment IP needs whitelisting. |
| 8 | Holdings sell authorisation (depository PIN/PoA flow, HTTP 428) | Kite portfolio docs | VERIFIED (docs) | Adapter surfaces broker errors; human authorisation flow is manual by design. Not automated. |
| 9 | Order-rate / freeze quantities, market protection, LPP ranges | Kite orders docs | VERIFIED (docs) | Adapter sends market_protection=-1 for MARKET; freeze-qty autoslice NOT enabled. |
| 10 | Record-keeping & audit trail | Internal (Phase 10/11 audit logs) | IMPLEMENTED (research) | Risk audit log, engine events, paper journal. Live retention period: confirm with broker/SEBI. |
| 11 | Kill switch & risk controls | Internal risk policy | IMPLEMENTED | Phase 10 engine + Phase 11 drills. Live wiring requires Phase 13 deployment review. |
| 12 | Charges/taxes verification | Broker tariff + SEBI/exchange circulars | OPEN — UNVERIFIED | `config/costs.yaml` rates are research assumptions until verified against the broker's current tariff. |

Reviewer approval: **none granted**. Live order placement remains
double-gated off in code (`allow_live_orders` + env) until items 4–7 and
12 are closed with written evidence and a fresh review.
