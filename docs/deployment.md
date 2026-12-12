# Deployment Runbook (Phase 13)

## Verified in this environment (2026-12-12)

- Docker Desktop started via CLI; daemon ServerVersion 29.7.2.
- `docker compose config` validates.
- Slim image built: **quantedge-ai:slim (2.12 GB)**. First build failed with a
  pip `ReadTimeoutError` after ~23 min; Dockerfile now uses pip
  `--timeout=600 --retries=10` + a BuildKit pip-cache mount, and the retry
  build succeeded.
- Compose smoke: `postgres:17-alpine` reached healthy; app container
  `system health` ok (Python 3.12.16 in-image); `db init` created all 7
  tables in container PostgreSQL; `db sync` inserted **9,398 bars**
  (daily + 5m processed files via the `/app/data` bind mount);
  `monitoring health` all-ok with zero alerts. Test stack was then
  torn down (`docker compose down -v`); image retained locally.
- Bug found by the smoke test and fixed: project-root resolution assumed
  the src/ layout (`parents[2]`), which points into `site-packages` in a
  container. Resolution now falls back to cwd/`/app` when they contain the
  config files. Verified by the successful in-container sync.

## Run it

```powershell
$env:QUANTEDGE_PG_PASSWORD = "<local-dev-password>"   # never commit a real one
docker compose up -d postgres
docker compose build app
docker compose run --rm app python -m quantedge db init
docker compose run --rm app python -m quantedge monitoring health
docker compose exec app python -m quantedge paper live --strategy swing --cycles 2
```

Environment variables: `QUANTEDGE_PG_USER` (default quantedge),
`QUANTEDGE_PG_PASSWORD` (required), `QUANTEDGE_PG_DB` (default quantedge),
`QUANTEDGE_DATABASE_URL` (inside compose network use host `postgres`),
`QUANTEDGE_CONFIG_DIR` (compose sets `/app/config`).
The slim image excludes torch/transformers (`INSTALL_DL=true` build arg
for the full DL image); paper rule/backtest/monitoring paths run slim.

## Backup / restore

```powershell
py -3.12 scripts/backup_database.py --database-url <url> --output-dir backups
py -3.12 scripts/restore_database.py backups/quantedge_backup_<stamp>.json.gz --database-url <url>
```

Data-level backup via SQLAlchemy (all tables → gzipped JSON, row-count
manifest, restore verifies counts; PostgreSQL sequences are reset after
restore). Tested round-trip on SQLite (unit test). For production
PostgreSQL, ALSO schedule `pg_dump` from the postgres container:
`docker compose exec postgres pg_dump -U quantedge quantedge > backup.sql`
(the JSON path is a portable fallback, not a substitute for pg_dump PITR).

## Recovery / restart / interruption behaviour (tested)

- **Restart:** `db init` and `db sync` are idempotent (re-sync inserts 0);
  app containers are stateless (`--rm` runs); Postgres data persists in
  the `quantedge_pgdata` volume across `docker compose down` (without -v).
- **Network interruption:** paper live cycles record a `feed_interruption`
  incident, mark data stale (risk gate then rejects new entries), and
  continue without crashing (Phase 11 drill).
- **Broker disconnect:** submissions are refused and journaled; pending
  paper orders simply do not fill until reconnect (Phase 11 drill).
- **Health alerts:** `monitoring health` exits 2 only on a failed check
  (config/DB unreachable/python mismatch); stale data and low disk are
  warnings with alerts emitted as JSON.

## Paper clock (continuous paper session)

```powershell
# foreground bounded run (2 cycles, real Yahoo fetch):
py -3.12 -m quantedge paper clock --strategy swing --cycles 2 --interval-seconds 0
# continuous (Ctrl-C stops gracefully, writes report + state snapshot):
py -3.12 -m quantedge paper clock --strategy swing --cycles 0 --interval-seconds 300
# via compose profile:
docker compose --profile paper up -d paper
docker compose stop paper
```

- State every cycle: broker cash/positions/orders, manager brackets,
  last closes and per-symbol processed timestamps are saved to
  `reports/paper_trading/clock_state.json` (git-ignored journals;
  state file is local operational data). `--resume` restores it on
  restart — verified by unit test (equity round-trips exactly).
- Feed failures: incident recorded, data marked stale (risk gate then
  rejects new entries), clock aborts after 5 consecutive failures.
  Kill-switch trip cancels pending orders and blocks new signals.
- This is the mechanism for the 8–12 week evaluation protocol in
  docs/paper_trading.md; starting the clock begins that accumulation
  but does not complete it. Review `paper report` + `monitoring health`
  weekly; any reconciliation mismatch pauses the clock pending review.

## Operational notes / limits

- The app service default command is the health smoke, not a daemon.
  A continuous paper scheduler (cron/systemd/compose profile) is the
  Phase 13 follow-up needed to accumulate the 8–12 week evaluation.
- Daily Kite login (06:00 token expiry) would be a required manual step
  before any future live session; no live broker is wired in deployment.
- Bind-mounted `./data` and `./reports` are the persistence boundary on
  this host; container writes as appuser (uid 10001).
