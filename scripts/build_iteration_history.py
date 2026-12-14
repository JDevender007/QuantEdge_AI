"""Build strategy-pivot-designer iteration history from real chronological swing runs.

For each swing_event JSON (oldest -> newest): compute trade stats, run the
backtest-expert evaluator, and append to the iteration history via
detect_stagnation.py --append-eval. Finally runs detection to emit the diagnosis.

Usage: py -3.12 scripts/build_iteration_history.py
"""

from __future__ import annotations

import datetime as dt
import glob
import json
import os
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.expanduser(r"~\.config\opencode\skills")
EVAL_SCRIPT = os.path.join(SKILLS, "backtest-expert", "scripts", "evaluate_backtest.py")
STAG_SCRIPT = os.path.join(SKILLS, "strategy-pivot-designer", "scripts", "detect_stagnation.py")
OUT_DIR = os.path.join(REPO, "reports", "skills_review")
ITER_DIR = os.path.join(OUT_DIR, "iterations")
HISTORY = os.path.join(OUT_DIR, "iteration_history.json")

NUM_PARAMS = {"swing": 6, "positional": 5, "intraday": 5}


def main() -> int:
    os.makedirs(ITER_DIR, exist_ok=True)
    files = sorted(glob.glob(os.path.join(REPO, "reports", "backtests", "swing_event_*.json")),
                   key=os.path.getmtime)
    appended = 0
    for i, f in enumerate(files):
        try:
            with open(f, encoding="utf-8") as fh:
                d = json.load(fh)
        except (json.JSONDecodeError, OSError):
            continue
        m = d.get("metrics") or {}
        tr = d.get("trades") or []
        if not tr or len(tr) < 30 or "start" not in m:
            print(f"skip {os.path.basename(f)}: trades={len(tr)} (needs >=30)")
            continue
        wins = [t for t in tr if t["exit_price"] > t["entry_price"]]
        losses = [t for t in tr if t["exit_price"] <= t["entry_price"]]
        if not wins or not losses:
            print(f"skip {os.path.basename(f)}: one-sided outcomes")
            continue
        aw = sum(t["exit_price"] / t["entry_price"] - 1 for t in wins) / len(wins) * 100
        al = sum(1 - t["exit_price"] / t["entry_price"] for t in losses) / len(losses) * 100
        s = dt.date.fromisoformat(m["start"][:10])
        e = dt.date.fromisoformat(m["end"][:10])
        years = max(1, round((e - s).days / 365.25))
        stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%S") + f"_{i}"
        iter_out = os.path.join(ITER_DIR, stamp)
        os.makedirs(iter_out, exist_ok=True)
        cmd = [sys.executable, EVAL_SCRIPT,
               "--total-trades", str(len(tr)),
               "--win-rate", f"{m['win_rate'] * 100:.1f}",
               "--avg-win-pct", f"{aw:.3f}",
               "--avg-loss-pct", f"{al:.3f}",
               "--max-drawdown-pct", f"{abs(m['max_drawdown_pct']) * 100:.2f}",
               "--years-tested", str(years),
               "--num-parameters", str(NUM_PARAMS["swing"]),
               "--slippage-tested",
               "--output-dir", iter_out]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print(f"eval failed {os.path.basename(f)}: {r.stderr.strip()[:200]}")
            continue
        evals = sorted(glob.glob(os.path.join(iter_out, "*.json")))
        if not evals:
            print(f"no eval output for {os.path.basename(f)}")
            continue
        change = (f"run {i}: {os.path.basename(f)} (trades={len(tr)}, "
                  f"pf={m['profit_factor']:.3f}, ret={m['total_return_pct'] * 100:.2f}%)")
        r2 = subprocess.run([sys.executable, STAG_SCRIPT,
                             "--append-eval", evals[0],
                             "--history", HISTORY,
                             "--strategy-id", "swing_rule_v1",
                             "--changes", change],
                            capture_output=True, text=True, cwd=REPO)
        if r2.returncode != 0:
            print(f"append failed: {r2.stderr.strip()[:300]}")
            continue
        appended += 1
        print(f"appended {os.path.basename(f)}")
        time.sleep(1.1)  # avoid same-second eval filename collisions
    if appended < 3:
        print(f"only {appended} iterations appended; detection needs >=3")
        return 1
    r3 = subprocess.run([sys.executable, STAG_SCRIPT,
                         "--history", HISTORY, "--output-dir", OUT_DIR],
                        capture_output=True, text=True, cwd=REPO)
    print(r3.stdout[-2000:] if r3.stdout else r3.stderr[-2000:])
    return r3.returncode


if __name__ == "__main__":
    raise SystemExit(main())
