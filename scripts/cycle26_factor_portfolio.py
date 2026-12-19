"""Cycle 26 Phase 3 - long-horizon factor portfolios (pre-registered).

PIT-filtered daily panel -> causal factor ranks -> top-10 EW / inverse-vol
cohorts held 1/3/6/12 months, net of the verified round-trip cost, vs NIFTY 50.
Three independent chronological periods are reported per configuration.

Usage:  py -3.12 scripts/cycle26_factor_portfolio.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.models.config import load_models_config  # noqa: E402
from quantedge.models.dataset import load_panel  # noqa: E402
from quantedge.research.factor_portfolio import (  # noqa: E402
    FACTORS,
    add_factor_columns,
    cohort_return,
    cross_sectional_rank,
    month_end_dates,
    select_members,
    summarize_cohorts,
)

CONFIG = ROOT / "experiments" / "cycle_26" / "configs" / "p3_factor_portfolio.yaml"
RESULTS = ROOT / "experiments" / "cycle_26" / "results"
COST = 0.00378
TOP_K = 10
HOLDINGS = (1, 3, 6, 12)


def main() -> int:
    spec = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    del spec
    cfg = load_models_config(ROOT / "config")
    print("loading PIT panel")
    inputs: dict = {}
    panel, _ = load_panel(
        ROOT / "data",
        list(cfg.symbols),
        frequency="1d",
        features_version="v4",
        labels_version="v1",
        pit_index="auto",
        inputs_out=inputs,
    )
    print(
        f"panel rows {len(panel)}, symbols {len(inputs['symbols_effective'])}, "
        f"pit {inputs['pit_mode']}"
    )
    panel = add_factor_columns(panel.sort_values(["symbol", "timestamp"], kind="stable"))
    panel["combined_score"] = cross_sectional_rank(panel, FACTORS)
    prices = panel.pivot_table(index="timestamp", columns="symbol", values="adj_close")
    nifty = pd.read_parquet(
        ROOT / "data" / "processed" / "bars" / "IDX_NSEI_1d.parquet",
        columns=["timestamp", "adj_close"],
        engine="pyarrow",
    ).set_index("timestamp")["adj_close"].sort_index()
    dates = [d for d in month_end_dates(panel["timestamp"]) if d in prices.index]
    print(f"rebalance dates: {len(dates)} ({dates[0].date()} .. {dates[-1].date()})")

    results: dict = {"cost_per_cohort": COST, "top_k": TOP_K, "configs": {}}
    score_sets = {"combined": FACTORS, **{f: [f] for f in FACTORS}}
    for name, holding in [("combined", h) for h in HOLDINGS] + [
        (f, 3) for f in FACTORS
    ]:
        factors = score_sets[name]
        for weighting in ("ew", "invvol"):
            if name != "combined" and weighting != "ew":
                continue
            rows = []
            for i in range(0, len(dates) - holding, holding):
                start, end = dates[i], dates[i + holding]
                if start not in nifty.index or end not in nifty.index:
                    continue
                cross = panel[panel["timestamp"] == start]
                cross = cross.assign(
                    combined_score=cross_sectional_rank(cross, factors)
                )
                selected = select_members(cross, "combined_score", TOP_K)
                names = selected["symbol"].tolist()
                if len(names) < 3:
                    continue
                weights = None
                if weighting == "invvol":
                    vol = (-selected["low_vol_252"]).astype(float)
                    if vol.notna().sum() >= 3:
                        vol = vol.fillna(vol.median()).clip(lower=1e-6)
                        weights = (1.0 / vol).to_numpy()
                gross = cohort_return(prices, start, end, names, weights)
                if gross is None:
                    continue
                bench = float(nifty.loc[end] / nifty.loc[start] - 1.0)
                ew_universe = cohort_return(
                    prices, start, end, cross["symbol"].tolist()
                )
                rows.append(
                    {
                        "start": str(start),
                        "end": str(end),
                        "holding_months": holding,
                        "weighting": weighting,
                        "gross": gross,
                        "net": gross - COST,
                        "benchmark": bench,
                        "ew_universe": ew_universe,
                        "n_names": len(names),
                    }
                )
            frame = pd.DataFrame(rows)
            key = f"{name}_h{holding}_{weighting}"
            if frame.empty:
                continue
            summary = summarize_cohorts(frame, "net", "benchmark", periods=3)
            summary["ew_universe_excess"] = summarize_cohorts(
                frame, "ew_universe", "benchmark", periods=3
            )["overall"]
            period_means = [p["mean_excess"] for p in summary["periods"]]
            summary["verdict"] = (
                "PROMISING"
                if summary["overall"]["mean_excess"] > 0
                and (summary["overall"]["t"] or 0) > 2
                and sum(1 for m in period_means if m > 0) >= 2
                else "KILL"
            )
            results["configs"][key] = summary
            o = summary["overall"]
            print(
                f"{key:32s} n={o['n_cohorts']:3d} excess {o['mean_excess']:+.4f} "
                f"t={o['t']} wr={o['win_rate_vs_bench']} -> {summary['verdict']}"
            )

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "p3_factor_portfolio.json").write_text(
        json.dumps(results, indent=2, default=str), encoding="utf-8"
    )
    (ROOT / "LONG_HORIZON_PORTFOLIO.md").write_text(render(results), encoding="utf-8")
    print(f"written: {RESULTS / 'p3_factor_portfolio.json'} and LONG_HORIZON_PORTFOLIO.md")
    return 0


def render(results: dict) -> str:
    lines = [
        "# Long-Horizon Portfolio Construction (Cycle 26, Phase 3)",
        "",
        f"Top-{results['top_k']} PIT members, cost {results['cost_per_cohort'] * 1e4:.1f} bps "
        "per cohort, benchmark NIFTY 50. Three independent chronological periods. "
        "Factors are equal-weight combined - never optimized on returns.",
        "",
        "| Config | Cohorts | Mean excess | t | Win rate vs NIFTY | Portfolio mean | "
        "NIFTY mean | Periods (+/3) | Verdict |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for key, s in results["configs"].items():
        o = s["overall"]
        positives = sum(1 for p in s["periods"] if p["mean_excess"] > 0)
        lines.append(
            f"| {key} | {o['n_cohorts']} | {o['mean_excess']:+.4f} | {o['t']} | "
            f"{o['win_rate_vs_bench']} | {o['portfolio_mean']} | {o['benchmark_mean']} | "
            f"{positives}/{len(s['periods'])} | {s['verdict']} |"
        )
    lines += [
        "",
        "## Per-period detail (independent thirds)",
        "",
        "| Config | Period | Cohorts | Mean excess | t |",
        "|---|---|---|---|---|",
    ]
    for key, s in results["configs"].items():
        for i, p in enumerate(s["periods"]):
            lines.append(
                f"| {key} | {i + 1} | {p['n_cohorts']} | {p['mean_excess']:+.4f} | {p['t']} |"
            )
    lines += [
        "",
        "## Not available (documented, not faked)",
        "",
        "- Value factor: no PIT valuation multiples (PE/PB/market cap) in the data.",
        "- Sector-relative strength: no sector mapping.",
        "- NIFTY 500 benchmark: no index bars; NIFTY 50 is the only benchmark.",
        "- Delisted securities: the universe is built from current constituents; "
        "survivorship bias is inherited and acknowledged.",
        "",
        "Decision rule: PROMISING only if mean excess > 0, t > 2 and at least 2 of 3 "
        "periods positive; otherwise KILL. No combo is a profitable-strategy claim.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
