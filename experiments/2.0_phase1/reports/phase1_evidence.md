# Phase 1 evidence — raw measured outputs (2026-12-18)

All values below were produced this session from the tools/commands cited; no value is hand-typed
from memory. Repo state: branch `research/2.0-phase1` @ `5e4c3f6`.

## 1. Baseline reproduction (artifacts)

```
barrier_event_0bps.json   -> splits.val.profit_factor  1.1389566890893834
                             splits.test.profit_factor 1.1473023751825917
barrier_event_25bps.json  -> splits.val.profit_factor  0.8695561750017917
                             splits.test.profit_factor 0.8698556864780522

ensemble_20261213T095528  -> equal_weight val net% -0.0592 PF 0.9795 | test net% +0.0772 PF 1.0924
                             (gate: validation-side failure; test positive)

run 20261211T155140 (7 models, val bacc / test net%):
  majority            0.333 / -0.180   (baseline, never approved)
  neutral             0.333 /  0.000
  logistic_regression 0.339 / -0.006   approved=True (validation-only reasons empty)
  random_forest       0.322 / -0.099   rejected (bacc & PF gates)
  xgboost             0.322 / -0.106   rejected
  lightgbm            0.327 / -0.117   rejected
  catboost            0.300 / -0.114   rejected

sha256 integrity: 7/7 model artifacts MATCH recorded hash.
```

## 2. Current pipeline health (live run `20261218T131659`)

```
models train --model logistic_regression   (50 syms, v4 default, seed 42, cost 0.001%/side)
exit=0
panel_rows=163878   split: train 83335 / val 38511 / test 39282
val  bacc 0.3731  PF 1.011   -> gate REJECTED (PF < 1.2; val net not positive)
test bacc 0.3596  PF 0.865   net -0.1351%
meta records features_version="v1" with n_features=77   <-- F1 mislabel (77 = v4 set)
```

## 3. Reproduction attempt of frozen baseline run (F2 blockers)

```
(a) models evaluate --artifact models/logistic_regression_direction_5_20261211T155140.joblib
    -> exit 2: "Feature names unseen at fit time: adj_log_ret_1 ..."   (v4 fed to v1 model)

(b) forced-v1 re-execution (temp script; original 5 symbols):
    panel_rows=6175   split: train 0 / val 0 / test 1210
    -> chronological_split purge test `max_label_end_idx < b1` never true:
       features v1: 1235 rows  2021-12-13 -> 2026-12-10
       labels    v1: 4186 rows 2010-01-04 -> 2026-12-17   (index-space mismatch)
    -> evaluate then fails: "Feature names unseen at fit time: fund_annual_age_days ..."

(c) input availability: baseline run consumed 1y-window inputs (panel_rows=1235 TOTAL,
    run started 2026-12-11T15:51Z); current v1 files are 5y-window, written 2026-12-17 21:50.
    Original inputs no longer on disk.
```

## 4. Dataset window scan (all v1 files)

```
aligned: 0 | mismatched: 7
  HDFCBANK_1d_v1  feat 1235 2021-12-13->2026-12-10 vs lab 4186 2010-01-04->2026-12-17
  ICICIBANK_1d_v1 feat 1235 2021-12-13->2026-12-10 vs lab 4186 2010-01-04->2026-12-17
  IDX_INDIAVIX_1d_v1 feat 245 2025-12-11->2026-12-11 vs lab 4164 ...
  IDX_NSEI_1d_v1  feat 1235 2021-12-13->2026-12-11 vs lab 4165 ...
  INFY_1d_v1 / RELIANCE_1d_v1 / TCS_1d_v1  feat 1235 2021-12-13->2026-12-10 vs lab 4186 ...
v4 (current default) vs labels: aligned True (sampled ABB/ACC/ADANIENT/ADANIPORTS/AMBUJACEM,
  4186 rows 2010-01-04 -> 2026-12-17)
```

## 5. Test suite / lint (research branch)

```
pytest -q -p no:warnings : exit 0, 220 collected = 219 passed + 1 skipped (leading "s")
ruff check src tests scripts : All checks passed! (exit 0)
```

## 6. Session context

```
git: research/2.0-phase1 @ 5e4c3f6 (from main); working tree clean before Phase 1 docs
paper (from cycle 33): equity 99,967.72 INR, 7 open positions, regime BULL_TREND
automation: paper-clock cron next Mon 2026-12-21 09:30 IST; weekly review Sat 2026-12-19 10:00 IST
```
