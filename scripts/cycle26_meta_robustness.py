"""Cycle 26 Phase 1 follow-up - robustness of the P5 meta-labeling result.

The pre-registered decision uses the MEAN net return, but 5-day forward
returns are fat-tailed (std 4.7%, extremes +/-50-66%). This script reports
median / winsorized mean / PF / top-1% contribution and the cluster-bootstrap
CIs already stored by the main run, for the primary and every retained cohort.

Read-only; writes experiments/cycle_26/results/p5_meta_labeling_robustness.json.

Usage:  py -3.12 scripts/cycle26_meta_robustness.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "experiments" / "cycle_26" / "results"
PREDICTIONS = ROOT / "experiments" / "cycle_26" / "predictions"


def _winsorized(x: np.ndarray, lo: float = 0.01, hi: float = 0.99) -> float:
    if len(x) < 10:
        return float(np.mean(x))
    a, b = np.quantile(x, [lo, hi])
    return float(np.mean(np.clip(x, a, b)))


def stats(net) -> dict:
    net = np.asarray(net, dtype=float)
    if len(net) == 0:
        return {}
    gains, losses = float(net[net > 0].sum()), float(net[net < 0].sum())
    pf = gains / abs(losses) if losses < 0 else None
    top = float(np.sort(net)[-max(1, int(0.01 * len(net))) :].sum())
    return {
        "n": int(len(net)),
        "mean_bps": round(float(net.mean()) * 1e4, 2),
        "median_bps": round(float(np.median(net)) * 1e4, 2),
        "winsorized_mean_bps": round(_winsorized(net) * 1e4, 2),
        "profit_factor": None if pf is None else round(pf, 3),
        "top1pct_share_of_total": round(top / float(net.sum()), 3)
        if net.sum() != 0
        else None,
        "win_rate": round(float((net > 0).mean()), 3),
    }


def main() -> int:
    results = json.loads((RESULTS / "p5_meta_labeling.json").read_text(encoding="utf-8"))
    out: dict = {"primary_only": {}, "retained": {}}
    for split in ("val", "test"):
        df = pd.read_parquet(PREDICTIONS / f"p5_logistic_regression_{split}.parquet")
        out["primary_only"][split] = stats(df["net_ret"])
    for name in ("logistic_regression", "lightgbm", "catboost"):
        tau = results["secondary"][name]["threshold"]
        out["retained"][name] = {"threshold": tau}
        for split in ("val", "test"):
            df = pd.read_parquet(PREDICTIONS / f"p5_{name}_{split}.parquet")
            entry = stats(df[df["meta_proba"] >= tau]["net_ret"])
            ci = results["secondary"][name][f"{split}"]["retained_ci"]
            entry["mean_ci_bps"] = [round(ci["lo"] * 1e4, 1), round(ci["hi"] * 1e4, 1)]
            out["retained"][name][split] = entry
    (RESULTS / "p5_meta_labeling_robustness.json").write_text(
        json.dumps(out, indent=2), encoding="utf-8"
    )
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
