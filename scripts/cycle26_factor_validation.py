"""Cycle 26 follow-up - validation battery for the two borderline factor leads.

Pre-registered in experiments/cycle_26/configs/p3_validation.yaml:
block-bootstrap CIs, Deflated Sharpe (n_trials=16), PBO over the H=3 config
matrix and a 7-variant specification curve for momentum.

Read-only beyond writing its own JSON/parquet and appending a section to
LONG_HORIZON_PORTFOLIO.md.

Usage:  py -3.12 scripts/cycle26_factor_validation.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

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
)
from quantedge.research.validation_stats import (  # noqa: E402
    block_bootstrap_ci,
    deflated_sharpe_ratio,
    probability_of_backtest_overfitting,
)

RESULTS = ROOT / "experiments" / "cycle_26" / "results"
COST = 0.00378
N_TRIALS = 16


def month_start_dates(timestamps: pd.Series) -> list[pd.Timestamp]:
    ts = pd.to_datetime(pd.Series(timestamps), utc=True)
    keys = ts.dt.to_period("M")
    return list(ts.groupby(keys).min().sort_index())


def _cohorts(
    panel: pd.DataFrame,
    prices: pd.DataFrame,
    nifty: pd.Series,
    dates: list[pd.Timestamp],
    factors: list[str],
    holding: int,
    k: int = 10,
    weighting: str = "ew",
    benchmark_ew: bool = False,
) -> pd.DataFrame:
    rows = []
    for i in range(0, len(dates) - holding, holding):
        start, end = dates[i], dates[i + holding]
        if start not in nifty.index or end not in nifty.index:
            continue
        cross = panel[panel["timestamp"] == start]
        if cross.empty:
            continue
        cross = cross.assign(combined_score=cross_sectional_rank(cross, factors))
        selected = select_members(cross, "combined_score", k)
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
        bench = (
            cohort_return(prices, start, end, cross["symbol"].tolist())
            if benchmark_ew
            else float(nifty.loc[end] / nifty.loc[start] - 1.0)
        )
        if bench is None:
            continue
        rows.append({"start": start, "net": gross - COST, "benchmark": bench})
    return pd.DataFrame(rows)


def main() -> int:
    cfg = load_models_config(ROOT / "config")
    panel, _ = load_panel(
        ROOT / "data",
        list(cfg.symbols),
        frequency="1d",
        features_version="v4",
        labels_version="v1",
        pit_index="auto",
    )
    panel = add_factor_columns(panel.sort_values(["symbol", "timestamp"], kind="stable"))
    prices = panel.pivot_table(index="timestamp", columns="symbol", values="adj_close")
    nifty = pd.read_parquet(
        ROOT / "data" / "processed" / "bars" / "IDX_NSEI_1d.parquet",
        columns=["timestamp", "adj_close"],
        engine="pyarrow",
    ).set_index("timestamp")["adj_close"].sort_index()
    end_dates = [d for d in month_end_dates(panel["timestamp"]) if d in prices.index]
    start_dates = [d for d in month_start_dates(panel["timestamp"]) if d in prices.index]

    h3_configs = {
        "combined_ew": (FACTORS, "ew", 10, False),
        "combined_invvol": (FACTORS, "invvol", 10, False),
        "momentum": (["momentum_12_1"], "ew", 10, False),
        "low_vol": (["low_vol_252"], "ew", 10, False),
        "quality": (["quality_margin"], "ew", 10, False),
        "earnings_growth": (["earnings_growth"], "ew", 10, False),
    }
    h3: dict[str, pd.DataFrame] = {}
    for name, (factors, weighting, k, be) in h3_configs.items():
        h3[name] = _cohorts(panel, prices, nifty, end_dates, factors, 3, k, weighting, be)
    lead2 = _cohorts(panel, prices, nifty, end_dates, FACTORS, 6, 10, "invvol")

    out: dict = {"n_trials": N_TRIALS, "leads": {}}
    for lead, cohorts in (("L1_momentum_h3", h3["momentum"]), ("L2_combined_h6_invvol", lead2)):
        excess = cohorts["net"] - cohorts["benchmark"]
        ci = block_bootstrap_ci(excess, block=2)
        dsr = deflated_sharpe_ratio(cohorts["net"], n_trials=N_TRIALS, periods_per_year=4)
        out["leads"][lead] = {
            "n_cohorts": int(len(cohorts)),
            "mean_excess": round(float(excess.mean()), 5),
            "bootstrap_ci": [round(ci["lo"], 5), round(ci["hi"], 5)],
            "ci_excludes_zero": bool(ci["lo"] > 0),
            "dsr": round(float(dsr["dsr"]), 4),
            "sharpe_annual": round(float(dsr["sharpe_annual"]), 3),
            "deflated_significant": bool(dsr["dsr"] >= 0.95),
        }

    matrix = pd.DataFrame({name: c.set_index("start")["net"] for name, c in h3.items()})
    # A config without a valid cohort on a date is "not invested" that period.
    matrix = matrix.fillna(0.0)
    pbo = probability_of_backtest_overfitting(matrix, n_blocks=8)
    out["pbo_h3"] = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in pbo.items()}

    variants = {
        "V1_base": dict(holding=3),
        "V2_k5": dict(holding=3, k=5),
        "V3_k20": dict(holding=3, k=20),
        "V4_bench_ew": dict(holding=3, benchmark_ew=True),
        "V5_h6": dict(holding=6),
        "V6_month_start": dict(holding=3, month_start=True),
        "V7_invvol": dict(holding=3, weighting="invvol"),
    }
    curve = []
    for name, kwargs in variants.items():
        dates = start_dates if kwargs.pop("month_start", False) else end_dates
        cohorts = _cohorts(panel, prices, nifty, dates, ["momentum_12_1"], **kwargs)
        excess = cohorts["net"] - cohorts["benchmark"]
        n = len(excess)
        t = (
            float(excess.mean() / (excess.std(ddof=1) / np.sqrt(n)))
            if n > 1 and excess.std()
            else None
        )
        curve.append(
            {
                "variant": name,
                "n_cohorts": int(n),
                "mean_excess": round(float(excess.mean()), 5),
                "t": None if t is None else round(t, 3),
            }
        )
    positives = sum(1 for v in curve if v["mean_excess"] > 0)
    ts = [v["t"] for v in curve if v["t"] is not None]
    spec_robust = positives >= 5 and float(np.median(ts)) > 1.0
    out["specification_curve"] = {
        "variants": curve,
        "positive_variants": positives,
        "median_t": round(float(np.median(ts)), 3),
        "spec_robust": bool(spec_robust),
    }

    for lead, entry in out["leads"].items():
        passes = (
            entry["ci_excludes_zero"]
            and entry["deflated_significant"]
            and out["pbo_h3"]["pbo"] < 0.5
            and (spec_robust if lead.startswith("L1") else True)
        )
        entry["final"] = "INVITE_DEEPER_VALIDATION" if passes else "KILL"

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "p3_validation.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    frames = {f"h3_{k}": v["net"] for k, v in h3.items()}
    frames["h6_combined_invvol"] = lead2["net"]
    pd.concat(frames, axis=1).to_parquet(
        RESULTS / "p3_cohorts.parquet", engine="pyarrow"
    )
    with (ROOT / "LONG_HORIZON_PORTFOLIO.md").open("a", encoding="utf-8") as fh:
        fh.write(render(out))
    print(json.dumps(out, indent=2))
    return 0


def render(out: dict) -> str:
    lines = [
        "",
        "## Validation battery (Cycle 26 follow-up, pre-registered)",
        "",
        f"Deflated Sharpe uses n_trials = {out['n_trials']}; PBO uses the 6-config H=3 matrix.",
        "",
        "| Lead | Cohorts | Mean excess | Bootstrap 95% CI | CI > 0 | DSR | DSR >= 0.95 | Final |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for lead, e in out["leads"].items():
        lines.append(
            f"| {lead} | {e['n_cohorts']} | {e['mean_excess']:+.4f} | "
            f"[{e['bootstrap_ci'][0]:+.4f}, {e['bootstrap_ci'][1]:+.4f}] | "
            f"{e['ci_excludes_zero']} | {e['dsr']} | {e['deflated_significant']} | {e['final']} |"
        )
    pbo = out["pbo_h3"]
    lines += [
        "",
        f"PBO (H=3 matrix): **{pbo['pbo']:.3f}** over {pbo['n_combinations']} combinations "
        f"({pbo['n_configs']} configs x {pbo['t_obs']} cohorts).",
        "",
        "Specification curve (momentum):",
        "",
        "| Variant | Cohorts | Mean excess | t |",
        "|---|---|---|---|",
    ]
    for v in out["specification_curve"]["variants"]:
        lines.append(f"| {v['variant']} | {v['n_cohorts']} | {v['mean_excess']:+.4f} | {v['t']} |")
    sc = out["specification_curve"]
    lines += [
        "",
        f"Specification robustness: {sc['positive_variants']}/7 variants positive, "
        f"median t {sc['median_t']} -> "
        f"**{'SPEC-ROBUST' if sc['spec_robust'] else 'SPEC-FRAGILE'}**.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
