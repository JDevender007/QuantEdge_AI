"""Cycle 27 follow-up - NIFTY derivatives daily ingestion + first study.

Downloads the free NSE UDiFF F&O bhavcopy for a bounded range, keeps a
compact daily summary of NIFTY near-month futures and nearest-expiry option
OI, then runs a descriptive predictive check (basis / OI change / PCR vs
next-day and next-5-day NIFTY returns). No strategy is built.

Usage:  py -3.12 scripts/cycle27_derivatives_study.py [--start 2025-12-01 --end 2026-12-19]
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import time
import zipfile
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.research.validation_stats import (  # noqa: E402
    deflated_sharpe_ratio,
)

RESULTS = ROOT / "experiments" / "cycle_27" / "results"
DATASETS = ROOT / "experiments" / "cycle_27" / "datasets"
REPORTS = ROOT / "experiments" / "cycle_27" / "reports"
STORE = DATASETS / "nifty_derivatives_daily.parquet"
URL = "https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{d}_F_0000.csv.zip"
N_TRIALS = 4


def _download_day(session, day: date) -> pd.DataFrame | None:
    url = URL.format(d=day.strftime("%Y%m%d"))
    try:
        resp = session.get(url, timeout=40)
        if resp.status_code != 200:
            return None
    except Exception:
        return None
    try:
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            name = next(n for n in zf.namelist() if n.endswith(".csv"))
            raw = zf.read(name)
    except (zipfile.BadZipFile, StopIteration):
        return None
    frame = pd.read_csv(io.BytesIO(raw))
    if frame.empty:
        return None
    return frame


def _summarize_day(frame: pd.DataFrame, day: date) -> dict | None:
    nifty = frame[frame["TckrSymb"] == "NIFTY"]
    if nifty.empty:
        return None
    row: dict = {"date": day}
    futures = nifty[nifty["FinInstrmTp"] == "IDF"].copy()
    if not futures.empty:
        futures["XpryDt"] = pd.to_datetime(futures["XpryDt"], errors="coerce")
        near = futures.sort_values("XpryDt").iloc[0]
        row["fut_expiry"] = str(near["XpryDt"].date())
        row["fut_settle"] = float(near["SttlmPric"])
        row["fut_close"] = float(near["ClsPric"])
        row["fut_oi"] = float(near["OpnIntrst"])
        row["fut_volume"] = float(near["TtlTradgVol"])
        row["fut_days_to_expiry"] = int((near["XpryDt"].date() - day).days)
    spot_rows = nifty["UndrlygPric"].dropna()
    if not spot_rows.empty:
        row["spot"] = float(spot_rows.iloc[0])
    options = nifty[nifty["FinInstrmTp"] == "IDO"].copy()
    if not options.empty:
        options["XpryDt"] = pd.to_datetime(options["XpryDt"], errors="coerce")
        nearest = options["XpryDt"].min()
        near_opts = options[options["XpryDt"] == nearest]
        calls = near_opts[near_opts["OptnTp"] == "CE"]["OpnIntrst"].sum()
        puts = near_opts[near_opts["OptnTp"] == "PE"]["OpnIntrst"].sum()
        row["opt_expiry"] = str(nearest.date())
        row["call_oi"] = float(calls)
        row["put_oi"] = float(puts)
    return row


def ingest(start: str, end: str, session) -> pd.DataFrame:
    DATASETS.mkdir(parents=True, exist_ok=True)
    existing = (
        pd.read_parquet(STORE, engine="pyarrow").set_index("date")
        if STORE.is_file()
        else pd.DataFrame()
    )
    rows = []
    day = date.fromisoformat(start)
    stop = date.fromisoformat(end)
    fetched = skipped = 0
    while day <= stop:
        if day.weekday() < 5 and day.isoformat() not in existing.index:
            frame = _download_day(session, day)
            if frame is not None:
                summary = _summarize_day(frame, day)
                if summary:
                    rows.append(summary)
                    fetched += 1
            else:
                skipped += 1
            time.sleep(0.25)
        day += timedelta(days=1)
    print(f"ingest: fetched {fetched}, skipped {skipped}")
    new = pd.DataFrame(rows)
    if not new.empty:
        new["date"] = new["date"].astype(str)
        combined = pd.concat([existing.reset_index(), new], ignore_index=True)
        combined = combined.drop_duplicates(subset=["date"], keep="last").sort_values("date")
        combined.to_parquet(STORE, engine="pyarrow", index=False)
        print(f"stored {len(combined)} days -> {STORE}")
    return pd.read_parquet(STORE, engine="pyarrow")


def study(data: pd.DataFrame) -> dict:
    df = data.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").reset_index(drop=True)
    df["spot"] = df["spot"].astype(float)
    df["ret1"] = df["spot"].pct_change().shift(-1)
    df["ret5"] = df["spot"].shift(-5) / df["spot"] - 1.0
    df["basis_bps"] = (df["fut_settle"].astype(float) - df["spot"]) / df["spot"] * 1e4
    df["basis_chg5"] = df["basis_bps"].diff(5)
    df["oi_chg_pct"] = df["fut_oi"].astype(float).pct_change()
    df["pcr"] = df["put_oi"].astype(float) / df["call_oi"].astype(float).replace(0, np.nan)

    signals = ["basis_bps", "basis_chg5", "oi_chg_pct", "pcr"]
    out: dict = {"n_days": int(len(df)), "n_trials": N_TRIALS, "signals": {}}
    for signal in signals:
        entry: dict = {}
        work = df[["date", signal, "ret1", "ret5"]].dropna()
        if len(work) < 30:
            out["signals"][signal] = {"n": int(len(work)), "status": "insufficient"}
            continue
        ic1 = _ic_t(work[signal], work["ret1"])
        ic5 = _ic_t(work[signal], work["ret5"])
        sub = work.iloc[::5]
        ic5_sub = _ic_t(sub[signal], sub["ret5"])
        entry.update(
            ic1=ic1, ic5=ic5, ic5_nonoverlap=ic5_sub,
            n=int(len(work)), n_nonoverlap=int(len(sub)),
        )
        # simple sign-based long/short daily return for DSR
        sign_ret = np.sign(work[signal].rank(pct=True) - 0.5) * work["ret1"]
        dsr = deflated_sharpe_ratio(sign_ret, n_trials=N_TRIALS, periods_per_year=252)
        entry["dsr_sign_ls"] = None if not np.isfinite(dsr["dsr"]) else round(dsr["dsr"], 4)
        quint = work.assign(q=pd.qcut(work[signal].rank(method="first"), 5, labels=False))
        top = quint[quint["q"] == 4]["ret5"].mean()
        bottom = quint[quint["q"] == 0]["ret5"].mean()
        entry["quintile_spread_5d_pct"] = round(float(top - bottom) * 100, 3)
        same_sign = (
            np.sign(ic1["t"]) == np.sign(ic5["t"]) and np.sign(ic5["t"]) == np.sign(ic5_sub["t"])
        )
        entry["worth_studying"] = bool(
            abs(ic1["t"]) > 2 and abs(ic5["t"]) > 2 and abs(ic5_sub["t"]) > 2 and same_sign
        )
        out["signals"][signal] = entry
        print(
            f"{signal:12s} IC1 {ic1['ic']:+.3f} (t {ic1['t']:+.2f}) IC5 {ic5['ic']:+.3f} "
            f"(t {ic5['t']:+.2f}) IC5sub {ic5_sub['ic']:+.3f} (t {ic5_sub['t']:+.2f}) "
            f"Q5-Q1 {entry['quintile_spread_5d_pct']:+.2f}% -> worth_studying "
            f"{entry['worth_studying']}"
        )
    out["any_worth_studying"] = any(
        v.get("worth_studying") for v in out["signals"].values() if isinstance(v, dict)
    )
    return out


def _ic_t(a: pd.Series, b: pd.Series) -> dict:
    x = a.rank()
    y = b.rank()
    n = len(x)
    if n < 10 or x.std() == 0 or y.std() == 0:
        return {"ic": float("nan"), "t": float("nan"), "n": n}
    r = float(np.corrcoef(x, y)[0, 1])
    t = r * np.sqrt((n - 2) / max(1e-12, 1 - r * r))
    return {"ic": round(r, 4), "t": round(t, 3), "n": int(n)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", default="2025-12-01")
    parser.add_argument("--end", default="2026-12-19")
    parser.add_argument("--study-only", action="store_true")
    parser.add_argument("--tag", default="", help="suffix for the output artifacts")
    args = parser.parse_args()

    if args.study_only:
        data = pd.read_parquet(STORE, engine="pyarrow")
    else:
        import requests

        session = requests.Session()
        session.headers.update({"User-Agent": "Mozilla/5.0 (research; quantedge)"})
        data = ingest(args.start, args.end, session)
    result = study(data)
    suffix = f"_{args.tag}" if args.tag else ""
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"derivatives_study{suffix}.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / f"derivatives_study{suffix}.md").write_text(render(result), encoding="utf-8")
    print(f"written: {RESULTS / f'derivatives_study{suffix}.json'}")
    return 0


def render(out: dict) -> str:
    lines = [
        "# NIFTY Derivatives Daily Study (Cycle 27 follow-up)",
        "",
        f"Pre-registration: `experiments/cycle_27/configs/p4b_derivatives_study.yaml`. "
        f"{out['n_days']} trading days, DSR at n_trials = {out['n_trials']}. "
        "Descriptive only - nothing is promoted.",
        "",
        "| Signal | n | IC 1d | t | IC 5d | t | IC 5d (non-overlap) | t | Q5-Q1 5d | "
        "DSR (sign L/S) | Worth studying |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for signal, e in out["signals"].items():
        if e.get("status") == "insufficient":
            lines.append(f"| {signal} | {e['n']} | insufficient data | | | | | | | | |")
            continue
        lines.append(
            f"| {signal} | {e['n']} | {e['ic1']['ic']} | {e['ic1']['t']} | "
            f"{e['ic5']['ic']} | {e['ic5']['t']} | {e['ic5_nonoverlap']['ic']} | "
            f"{e['ic5_nonoverlap']['t']} | {e['quintile_spread_5d_pct']}% | "
            f"{e['dsr_sign_ls']} | {e['worth_studying']} |"
        )
    lines += [
        "",
        f"Any signal worth studying: **{out['any_worth_studying']}**.",
        "",
        "Rule: worth studying only if |t| > 2 on both 1-day and 5-day targets with the "
        "same sign and non-overlapping 5-day t > 2. This cannot promote a strategy.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
