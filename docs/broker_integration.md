# Broker Integration (Phase 12)

## Selection: Zerodha Kite Connect (primary), others evaluated

Verified from official docs fetched 2026-12-12 (`kite.trade/docs/connect/v3/`):

| Capability | Kite Connect evidence |
|---|---|
| Auth | Web login → `request_token` → POST `/session/token` with SHA-256 checksum `sha256(api_key+request_token+api_secret)` → `access_token`. **Expires 06:00 next day (regulatory)** unless invalidated earlier. Headers: `X-Kite-Version: 3`, `Authorization: token api_key:access_token`. |
| Account | `GET /user/profile`, `GET /user/margins[/equity]` verified. |
| Positions/holdings | `GET /portfolio/positions` (net/day), `GET /portfolio/holdings` verified. Holdings sells may need depository authorisation (HTTP 428 flow documented). |
| Orders | POST/PUT/DELETE `/orders/regular[/:id]`, GET `/orders`, `/orders/:id`, `/trades`. Varieties regular/amo/co/iceberg/auction; products CNC/NRML/MIS/MTF; types MARKET/LIMIT/SL/SL-M; validity DAY/IOC/TTL; `tag` ≤20 chars + `guid` dedupe field; market protection −1 auto. Statuses include OPEN/COMPLETE/CANCELLED/REJECTED + interim PENDING states. |
| Historical | `GET /instruments/historical/:token/:interval`, intervals minute…day, candles `[ts,o,h,l,c,v]`, needs instrument_token from instruments dump. |
| Streaming/depth | WebSocket documented; market depth via quotes/WebSocket (not implemented here — scalping stays disabled). |

Evaluated but not selected now: **Upstox** (docs hub is JS-heavy; auth/token
details not extracted this session), **DhanHQ** (docs verified reachable:
client_id+token context, orders/quotes/depth/historical incl. super/conditional
orders — viable second candidate), **Angel One SmartAPI** (not fetched this
session — marked unverified, not assumed).

Developer account prerequisite (verified Phase 2): active Zerodha account
with 2FA + developer app registration; access token renewal is a **daily**
manual login flow. No credentials exist in this environment.

## Adapter safety contract (`execution/adapters/kite.py`)

- Credentials only from constructor/env (`KITE_API_KEY`, `KITE_ACCESS_TOKEN`,
  `KITE_API_SECRET`); never logged, never persisted by the adapter.
- **Live gate:** place/modify require BOTH `allow_live_orders=True` AND
  `QUANTEDGE_ALLOW_LIVE_ORDERS=1`. Default refuses before any HTTP call.
  Cancel is permitted with credentials (safety action).
- **No blind retries:** before submitting, the adapter searches today's
  orderbook by the deterministic tag (sha256(client_order_id)[:20]); on
  transport failure it reconciles by tag and reports uncertainty instead
  of re-posting.
- Read-only methods (profile, margins, positions, holdings, orders,
  quotes, historical) work with a valid token; unit tests use a fake
  session — **no real-account test was performed in Phase 12**.

## Security

HTTPS only; secrets in environment/secret manager only; least-privilege
(read-only profile/margins access is the default usage here); token
rotation daily by design (06:00 expiry) — operational runbook must
include the morning login step before any future live session; no keys
in Git history (`.env` git-ignored, `.env.example` placeholders only);
incident path = invalidate token via `DELETE /session/token` + kill
switch in the risk engine.

## Status

Adapter built + mock-tested. **Live execution remains disabled** pending
the compliance checklist in `docs/compliance_checklist.md` — in
particular SEBI/exchange algo-trading requirements that could not be
verified from reachable official pages this session stay OPEN.
