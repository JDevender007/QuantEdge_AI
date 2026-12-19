"""R1 - cross-sectional reversal vs 12-1 momentum (pre-registered).

Rule-based signals on the same panel/toolkit as P6: rank IC and top-10 cohort
economics net of the verified 37.8 bps round trip, non-overlapping cohorts.

Usage:  py -3.12 scripts/r1_reversal_momentum.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.models.config import load_models_config  # noqa: E402
from quantedge.models.dataset import build_experiment_data  # noqa: E402
from quantedge.research.cross_section import (  # noqa: E402
    cohort_returns,
    mean_t,
    non_overlapping,
    rank_ic,
)

CONFIG = ROOT / "experiments" / "2.0_phase1" / "configs" / "r1_reversal_momentum.yaml"
REPORTS = ROOT / "experiments" / "2.0_phase1" / "reports"
FWD = "future_return_5"
K = 10
H = 5
COST = 0.00378
N_SIGNALS = 2


def main() -> int:
    spec = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    del spec
    cfg = load_models_config(ROOT / "config")
    data = build_experiment_data(
        ROOT / "data", list(cfg.symbols), target="direction_5", pit_index={}
    )
    out: dict = {"signals": {}}
    for split_name in ("val", "test"):
        frame = data.splits[split_name].copy()
        if split_name == "val":
            out["t_star_bonferroni"] = round(_t_star(N_SIGNALS), 3)
        close = frame["close"].astype(float)
        frame["score_reversal"] = -(
            close / frame.groupby("symbol")["close"].shift(5).astype(float) - 1.0
        )
        grouped = frame.groupby("symbol")["close"]
        frame["score_momentum"] = (
            grouped.shift(21).astype(float) / grouped.shift(252).astype(float) - 1.0
        )
        for signal in ("reversal", "momentum"):
            score_col = f"score_{signal}"
            work = frame[["timestamp", FWD, score_col]].rename(
                columns={score_col: "score"}
            )
            ic = rank_ic(work, "score", FWD)
            ic_mean, ic_t = mean_t(ic)
            cohorts = cohort_returns(
                work, "score", FWD, k=K, cost=COST
            ).set_index("timestamp")
            net = non_overlapping(cohorts["net_excess"], every=H)
            gross = non_overlapping(cohorts["gross_excess"], every=H)
            net_mean, net_t = mean_t(net)
            gross_mean, gross_t = mean_t(gross)
            entry = {
                "n_dates": int(len(ic)),
                "ic_mean": round(ic_mean, 5),
                "ic_t": round(ic_t, 3),
                "n_cohorts": int(net.notna().sum()),
                "gross_excess_mean": round(gross_mean, 6),
                "gross_t": round(gross_t, 3),
                "net_excess_mean": round(net_mean, 6),
                "net_t": round(net_t, 3),
            }
            out["signals"].setdefault(signal, {})[split_name] = entry
            print(
                f"{signal} {split_name}: IC {ic_mean:.4f} (t {ic_t:.2f}) | "
                f"gross {gross_mean * 1e4:.1f} bps (t {gross_t:.2f}) | "
                f"net {net_mean * 1e4:.1f} bps (t {net_t:.2f})"
            )

    t_star = out["t_star_bonferroni"]
    for splits in out["signals"].values():
        v = splits["val"]
        splits["verdict"] = (
            "USEFUL"
            if v["net_excess_mean"] > 0 and v["net_t"] > float(t_star)
            else "KILL"
        )

    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "r1_reversal_momentum.json").write_text(
        json.dumps(out, indent=2), encoding="utf-8"
    )
    (REPORTS / "r1_reversal_momentum.md").write_text(render(out), encoding="utf-8")
    print(f"written: {REPORTS / 'r1_reversal_momentum.md'}")
    return 0


def _t_star(n: int) -> float:
    from statistics import NormalDist

    return NormalDist().inv_cdf(1.0 - 0.025 / n)


def render(out: dict) -> str:
    lines = [
        "# R1 - Cross-Sectional Reversal vs Momentum",
        "",
        f"Pre-registration: `experiments/2.0_phase1/configs/r1_reversal_momentum.yaml`. "
        f"Top-10 cohort, 5-day hold, 37.8 bps cost, non-overlapping t. "
        f"Bonferroni t* = {out['t_star_bonferroni']}.",
        "",
        "| Signal | Split | IC | t | Cohorts | Gross excess | t | Net excess | t | Verdict |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for signal, splits in out["signals"].items():
        for split in ("val", "test"):
            s = splits[split]
            lines.append(
                f"| {signal} | {split} | {s['ic_mean']:.4f} | {s['ic_t']} | "
                f"{s['n_cohorts']} | {s['gross_excess_mean'] * 1e4:.1f} bps | "
                f"{s['gross_t']} | {s['net_excess_mean'] * 1e4:.1f} bps | {s['net_t']} | "
                f"{splits.get('verdict', '') if split == 'val' else ''} |"
            )
    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
