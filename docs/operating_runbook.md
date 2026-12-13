# QuantEdge AI — Operating Runbook (consolidated, cycle 19)

Single entry point for running the system. Deep detail lives in the
linked cycle docs; this file is the operational summary. **No real
orders can be placed by default** — live trading is disabled, the Kite
adapter is double-gated (config flag + env var), and compliance items
remain unverified (docs/compliance_checklist.md).

## 1. Environment (non-negotiable setup)

- Repo: `D:\Projects\QuantEdge-AI` — **always run from the repo root**
  (running elsewhere makes pytest collect the home directory).
- Shared Python 3.12 env on D: only (no per-project `.venv`). Every
  shell call must set:
  `$env:PYTHONUSERBASE='D:\Environment\Python_Environment\userbase'`
  and `$env:PYTHONUTF8='1'`, then invoke `py -3.12 -m quantedge ...`.
- Docker (optional): set
  `$env:QUANTEDGE_PG_PASSWORD='phase13-local-dev-only'` first.
  Services: `postgres` (PG17), `app` (one-shot health), `paper`
  (compose profile, continuous clock). The paper service bind-mounts
  `src/` read-only with `PYTHONPATH=/app/src`, so host code changes
  take effect on container recreate without a rebuild; rebuild the
  baked image (`docker compose build app`) to ship code in the image.

## 2. Data → features → labels → fundamentals refresh

```powershell
py -3.12 -m quantedge data download        # Yahoo daily bars (10y, PIT symbols)
py -3.12 -m quantedge features build --database-url "sqlite:///data/quantedge.db"
py -3.12 -m quantedge labels build         # horizons 1/3/5/10/20 + triple barrier
py -3.12 -m quantedge fundamentals fetch   # Screener results + exact NSE filing dates
py -3.12 -m quantedge fundamentals build-features
```

Universe is point-in-time (quarterly Wikipedia snapshots,
`config/universe_history.csv`, 85 ever-members). Features are v4:
indicators on split-adjusted OHLC, raw passthrough prices for
execution. Fundamentals become usable at actual NSE filing timestamps
(94.1% of quarterly periods matched; +60d fallback otherwise).

## 3. Models & evaluation discipline

```powershell
py -3.12 -m quantedge models train --model all --database-url "sqlite:///data/quantedge.db"
py -3.12 -m quantedge models walkforward
py -3.12 -m quantedge models deep-train --model lstm --device cuda   # gru/tcn/transformer
py -3.12 -m quantedge models ensemble-train
py -3.12 -m quantedge models optuna                                  # train/val only
```

Promotion gate (validation only): balanced accuracy beats majority
baseline **and** validation PF > 1.2 **and** validation net return > 0.
Baselines can never be approved. Test is reported, never selected on.
Targets: `direction_5` primary (pre-registered); horizons 1/3/10/20 and
`barrier_label` are diagnostics (cycles 12/14/15/16).

## 4. Backtests (event engine is authoritative for economics)

```powershell
py -3.12 -m quantedge backtest run --strategy swing --capital 100000 --symbols "<PIT list>"
py -3.12 -m quantedge backtest run --strategy positional --capital 100000 --research-override --symbols "<PIT list>"
```

Research scripts (diagnostics, not strategies): `scripts/momentum_research.py`,
`scripts/lowvol_research.py`, `scripts/value_research.py`,
`scripts/barrier_event_research.py` (accept `--cost-bps`, barrier also
`--min-proba`).

## 5. Paper clock operations (the live evidence path)

```powershell
# Docker (normal operation)
docker compose --profile paper up -d paper
docker compose logs paper --tail 20
docker compose stop paper          # SIGTERM -> graceful snapshot + reports

# Weekly forward-evidence review (safe while running)
py -3.12 -m quantedge paper review # JSON + markdown artifact in reports/paper_trading/
py -3.12 -m quantedge paper report # latest finalized session report
py -3.12 -m quantedge monitoring health
```

Clock semantics that matter operationally:

- Hourly polls; **only completed daily bars process** (current
  session's partial bar is skipped until close — cycle 10).
- Resume is per-symbol priming (latest complete bar only, never
  full-history replay); state snapshot saved every cycle to
  `reports/paper_trading/clock_state.json` (git-ignored).
- Per-cycle evidence appends to `paper_clock_<run>_cycles.jsonl`;
  incidents/journal/equity rows persist across restarts (cycle 8).
- Feed/processing failures are incidents; the clock aborts after 5
  consecutive failures. Kill switch cancels pending orders; reset is
  explicit/manual only. `docker compose stop` finalizes cleanly.

Protocol: 8–12 weeks of continuous paper runtime before any live
consideration; weekly `paper review` + reconciliation/incident checks;
any unexplained mismatch, repeated feed failure, or kill-switch trip
pauses the evaluation clock until root-caused.

## 6. Evidence summary (why nothing is approved today)

| Family | Best result | Gate |
|---|---|---|
| ML single-split (dir_5) | LogReg test +0.6% | fail (val PF 0.88) |
| Walk-forward OOF | BA ~0.36, sims −19…−33% | fail |
| Deep (LSTM/GRU/TCN/Transformer) | test sims mixed | fail (val) |
| Ensemble | gate rejected (val PF 0.95) | fail |
| Swing event (PIT, adj.) | PF 0.94, −1.9% | fail |
| Positional event (PIT+fund) | PF 1.06, +0.4% | fail (<1.2) |
| Barrier event sim | gross PF 1.14, net 0.87 | fail (costs) |
| Momentum / LowVol / Value | all ≤ PIT equal-weight | fail |

Always-long majority / PIT equal-weight beat every selection signal
net of costs. The barrier signal's small gross edge (~24 bps/trade)
is below delivery costs (~50 bps round trip) and confidence
thresholds make it worse (cycles 15–16).

## 7. Known limitations / open items

- Scalping: hard-disabled — no licensed tick/depth data.
- Live trading: blocked by design (SEBI/exchange algo framework,
  rate limits, static IP, tariff items unverified).
- Fundamentals: 5.9% quarterly / 13.4% annual periods still on +60d
  fallback (mostly legacy empty filing texts); Screener restatements
  bounded by announcement dates; pre-2023 quarterly PDFs deferred
  (cycle 11 — not integration-grade).
- Data source is unofficial Yahoo (local research only, git-ignored);
  CSV provider is the drop-in for official files.
- Docker image builds need network for pip; `--no-build-isolation`
  with preinstalled setuptools/wheel avoids isolated-build timeouts.
