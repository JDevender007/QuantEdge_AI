# Database (Phase 3)

SQLAlchemy 2.x models (`quantedge.db.models`) run unchanged on
PostgreSQL (target) and SQLite (local default / tests).

## Tables created now

| Table | Purpose | Notes |
|---|---|---|
| `instruments` | Symbol/exchange master data | Unique (symbol, exchange) |
| `historical_bars` | Canonical OHLCV bars | Unique (instrument_id, timestamp); tz-aware UTC |
| `market_calendar` | Trading calendar | Schema only — population needs an official NSE/BSE calendar (not yet integrated) |
| `datasets` | Dataset versions | name+version unique; version = ingestion date (YYYYMMDD) |
| `features_metadata` | Feature registry mirror | 59 rows registered for feature version `v1` |
| `experiments`, `models` | Schema only | Workflows arrive Phase 5 (tracking/registry) |

Signals/orders/executions/risk_events/audit tables arrive in their phases
(9-11); they are intentionally absent rather than dead schema.

## Configuration precedence

`--database-url` > `QUANTEDGE_DATABASE_URL` env > `config/database.yaml`
> default `sqlite:///data/quantedge.db` (resolved against project root,
git-ignored). Passwords are never printed by the CLI (URL rendering hides
them) and never committed.

## Persistent PostgreSQL options

1. **Docker (recommended, provided):** `docker-compose.yml` defines a
   `postgres:17-alpine` service bound to 127.0.0.1:5432.
   ```powershell
   $env:QUANTEDGE_PG_PASSWORD = "<choose-a-local-password>"
   docker compose up -d postgres
   $env:QUANTEDGE_DATABASE_URL = "postgresql+psycopg://quantedge:<password>@127.0.0.1:5432/quantedge"
   py -3.12 -m quantedge db init
   py -3.12 -m quantedge db sync
   ```
   (Docker Desktop daemon was stopped on this machine during Phase 3, so
   this compose path itself was not started here.)
2. **Installed PostgreSQL 17 service** (`postgresql-x64-17` exists on this
   machine, Stopped): needs elevation to start + the install-time
   `postgres` password, then use the same URL form on port 5432.

`create_all` is the Phase 3 migration mechanism. Introduce Alembic with
the first incompatible schema change.

## Verification performed in Phase 3 (2026-12-11)

- SQLite (repo-local `data/quantedge.db`): 7 tables created; sync inserted
  1,481 bars / 6 instruments / 6 datasets; second sync inserted 0
  (idempotent); `features_metadata` = 59 rows.
- **Real PostgreSQL 16.2** (ephemeral `pgserver` binaries — verification
  tool only, not a project dependency): `db sync` inserted 1,481 bars;
  counts confirmed from PG itself (6 / 1,481 / 6); gated integration test
  `tests/integration/test_postgres_smoke.py` passed (1 passed) with
  `QUANTEDGE_TEST_PG_URL` pointed at it. Ephemeral server stopped after.

SQLite and PostgreSQL share the same models, so the PG17 persistent
instance differs only in server version/config, not application schema.
