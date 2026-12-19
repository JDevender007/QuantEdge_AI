"""Cycle 27 follow-up - allocation robustness battery (pre-registered).

Eight fixed variants of the risk-based weighting family on the same panel,
dates and costs as Phase 1. Decides the family label; promotes nothing.

Usage:  py -3.12 scripts/cycle27_allocation_robustness.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.backtesting.cost_model import calculate_costs, load_cost_config  # noqa: E402
from quantedge.models.config import load_models_config  # noqa: E402
from quantedge.models.dataset import load_panel  # noqa: E402
from quantedge.research.factor_portfolio import (  # noqa: E402
    FACTORS,
    add_factor_columns,
    cross_sectional_rank,
    month_end_dates,
)
from quantedge.research.portfolio_allocation import (  # noqa: E402
    shrink_cov,
    simulate_rebalanced_portfolio,
    weights_from_cov,
)
from quantedge.research.validation_stats import (  # noqa: E402
    block_bootstrap_ci,
    deflated_sharpe_ratio,
)

CONFIG = ROOT / "experiments" / "cycle_27" / "configs" / "p1b_allocation_robustness.yaml"
RESULTS = ROOT / "experiments" / "cycle_27" / "results"
N_TRIALS = 8
EW_BASELINE_SHARPE = 0.810

VARIANTS = {
    "minvar_k10_w252": {"method": "min_variance", "k": 10, "window": 252},
    "minvar_k5_w252": {"method": "min_variance", "k": 5, "window": 252},
    "minvar_k20_w252": {"method": "min_variance", "k": 20, "window": 252},
    "minvar_k10_w126": {"method": "min_variance", "k": 10, "window": 126},
    "minvar_k10_w504": {"method": "min_variance", "k": 10, "window": 504},
    "riskparity_k10_w252": {"method": "risk_parity", "k": 10, "window": 252},
    "invvol_k10_w252": {"method": "invvol", "k": 10, "window": 252},
    "minvar_shrunk_k10_w252": {"method": "min_variance_shrunk", "k": 10, "window": 252},
}


def main() -> int:
    yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    cfg = load_models_config(ROOT / "config")
    cost_config = load_cost_config(ROOT / "config")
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
    daily_returns = prices.pct_change()
    nifty = pd.read_parquet(
        ROOT / "data" / "processed" / "bars" / "IDX_NSEI_1d.parquet",
        columns=["timestamp", "adj_close"],
        engine="pyarrow",
    ).set_index("timestamp")["adj_close"].sort_index()
    dates = [d for d in month_end_dates(panel["timestamp"]) if d in prices.index]

    def cost_fn(notional: float, side: str, price: float) -> float:
        qty = max(1, int(round(notional / price)))
        explicit = calculate_costs(side, qty, price, "delivery", cost_config).total_inr
        slip = notional * (
            cost_config.slippage_bps_per_side + cost_config.half_spread_bps
        ) / 1e4
        return explicit + slip

    out: dict = {"n_trials": N_TRIALS, "ew_baseline_sharpe": EW_BASELINE_SHARPE, "variants": {}}
    for name, spec in VARIANTS.items():
        window = spec["window"]
        k = spec["k"]

        def weight_fn(date, value, spec=spec, window=window, k=k):
            cross = panel[panel["timestamp"] == date]
            if cross.empty:
                return {}
            cross = cross.assign(score=cross_sectional_rank(cross, FACTORS))
            names = cross.dropna(subset=["score"]).nlargest(k, "score")["symbol"].tolist()
            if len(names) < 3:
                return {}
            history = daily_returns.loc[:date].tail(window)[names].dropna(how="any")
            if spec["method"] == "min_variance":
                cov = history.cov() if len(history) >= 60 else None
            elif len(history) >= 60:
                cov = shrink_cov(history)
            else:
                cov = None
            if cov is None or len(cov) < 2:
                weights = pd.Series(1.0 / len(names), index=names)
            else:
                weights = weights_from_cov(cov, spec["method"])
            return weights.to_dict()

        equity = simulate_rebalanced_portfolio(
            dates, prices, weight_fn, capital=100_000.0, cost_fn=cost_fn
        ).set_index("timestamp")
        benchmark = nifty.reindex(equity.index).ffill()
        metrics = _metrics(equity, benchmark)
        out["variants"][name] = metrics
        print(
            f"{name:26s} CAGR {metrics['cagr_pct']:6.2f}% Sharpe {metrics['sharpe_annual']} "
            f"DD {metrics['max_drawdown_pct']:6.1f}% DSR {metrics['dsr']}"
        )

    sharpes = [v["sharpe_annual"] for v in out["variants"].values()]
    dsrs = [v["dsr"] for v in out["variants"].values()]
    out["summary"] = {
        "variants_beating_ew": int(sum(1 for s in sharpes if s and s > EW_BASELINE_SHARPE)),
        "median_dsr": round(float(np.median(dsrs)), 4),
        "reference_dsr": out["variants"]["minvar_k10_w252"]["dsr"],
        "spec_robust": bool(
            sum(1 for s in sharpes if s and s > EW_BASELINE_SHARPE) >= 6
            and float(np.median(dsrs)) >= 0.90
        ),
        "deflated_significant": bool(out["variants"]["minvar_k10_w252"]["dsr"] >= 0.95),
    }
    summary = out["summary"]
    out["family_label"] = (
        "ESTABLISHED"
        if summary["spec_robust"] and summary["deflated_significant"]
        else ("PROMISING_AT_BEST" if summary["spec_robust"] else "KILLED")
    )
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "allocation_robustness.json").write_text(
        json.dumps(out, indent=2, default=str), encoding="utf-8"
    )
    print(json.dumps({**summary, "family_label": out["family_label"]}, indent=2))
    with (ROOT / "CYCLE_27_COMPARISON.md").open("a", encoding="utf-8") as fh:
        fh.write(render(out))
    print(f"written: {RESULTS / 'allocation_robustness.json'}")
    return 0


def _metrics(equity: pd.DataFrame, benchmark: pd.Series) -> dict:
    series = equity["equity"]
    rets = series.pct_change().dropna()
    bench = benchmark.pct_change().dropna().reindex(rets.index).dropna()
    rets = rets.reindex(bench.index)
    years = (rets.index[-1] - rets.index[0]).days / 365.25
    periods_per_year = len(rets) / max(years, 1e-9)
    cagr = (series.iloc[-1] / series.iloc[0]) ** (1 / years) - 1
    sharpe = float(rets.mean() / rets.std() * np.sqrt(periods_per_year)) if rets.std() else None
    downside = np.sqrt(float((np.minimum(rets, 0) ** 2).mean()))
    sortino = float(rets.mean() / downside * np.sqrt(periods_per_year)) if downside else None
    curve = series / series.iloc[0]
    max_dd = float(((curve - curve.cummax()) / curve.cummax()).min())
    calmar = float(cagr / abs(max_dd)) if max_dd else None
    mean_equity = float(series.mean())
    dsr = deflated_sharpe_ratio(rets, n_trials=N_TRIALS, periods_per_year=int(periods_per_year))
    excess = rets - bench
    ci = block_bootstrap_ci(excess, block=3)
    thirds = [
        round(float(chunk.mean()) * 100, 3)
        for chunk in np.array_split(excess.to_numpy(), 3)
        if len(chunk)
    ]
    return {
        "cagr_pct": round(float(cagr) * 100, 2),
        "sharpe_annual": None if sharpe is None else round(sharpe, 3),
        "sortino_annual": None if sortino is None else round(sortino, 3),
        "calmar": None if calmar is None else round(calmar, 3),
        "max_drawdown_pct": round(max_dd * 100, 2),
        "turnover_per_year": round(float(equity["traded"].sum()) / mean_equity / years, 2),
        "cost_drag_pct_per_year": round(
            float(equity["costs"].sum()) / mean_equity / years * 100, 2
        ),
        "excess_ci_pct": [round(ci["lo"] * 100, 3), round(ci["hi"] * 100, 3)],
        "excess_thirds_pct": thirds,
        "dsr": round(float(dsr["dsr"]), 4),
    }


def render(out: dict) -> str:
    lines = [
        "",
        "## Follow-up: allocation robustness battery (pre-registered)",
        "",
        f"8 fixed variants, DSR at n_trials = {out['n_trials']}, EW baseline Sharpe "
        f"{out['ew_baseline_sharpe']}.",
        "",
        "| Variant | CAGR | Sharpe | Sortino | Calmar | Max DD | Turnover/yr | Cost/yr | DSR |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for name, m in out["variants"].items():
        lines.append(
            f"| {name} | {m['cagr_pct']}% | {m['sharpe_annual']} | {m['sortino_annual']} | "
            f"{m['calmar']} | {m['max_drawdown_pct']}% | {m['turnover_per_year']}x | "
            f"{m['cost_drag_pct_per_year']}% | {m['dsr']} |"
        )
    s = out["summary"]
    lines += [
        "",
        f"- Variants beating EW Sharpe: {s['variants_beating_ew']}/8 · median DSR "
        f"{s['median_dsr']} · reference DSR {s['reference_dsr']}",
        f"- Spec-robust: {s['spec_robust']} · Deflated-significant (reference): "
        f"{s['deflated_significant']}",
        f"- **Family label: {out['family_label']}**",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
