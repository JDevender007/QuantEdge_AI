"""Momentum portfolio walk-forward (Cycle 26 follow-up, pre-registered).

Invests the validated momentum signal as a compounded portfolio with
overlapping monthly tranches (H=3 primary, H=6 secondary), paying the
verified delivery costs per trade (including the per-scrip DP charge).

Usage:  py -3.12 scripts/cycle26_momentum_portfolio.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.backtesting.cost_model import calculate_costs, load_cost_config  # noqa: E402
from quantedge.models.config import load_models_config  # noqa: E402
from quantedge.models.dataset import load_panel  # noqa: E402
from quantedge.research.factor_portfolio import (  # noqa: E402
    add_factor_columns,
    cross_sectional_rank,
    month_end_dates,
    select_members,
    simulate_overlapping_tranches,
)
from quantedge.research.validation_stats import (  # noqa: E402
    block_bootstrap_ci,
    deflated_sharpe_ratio,
)

RESULTS = ROOT / "experiments" / "cycle_26" / "results"
CAPITAL = 1_000_000.0
HOLDINGS = (3, 6)
N_TRIALS = 16


def metrics(equity: pd.Series, benchmark: pd.Series, costs: pd.Series, traded: pd.Series) -> dict:
    rets = equity.pct_change().dropna()
    bench = benchmark.pct_change().dropna()
    bench = bench.reindex(rets.index).dropna()
    rets = rets.reindex(bench.index)
    months = len(rets)
    if months < 12:
        return {}
    cagr = (equity.iloc[-1] / equity.iloc[0]) ** (12 / months) - 1
    bench_cagr = (benchmark.iloc[-1] / benchmark.iloc[0]) ** (12 / months) - 1
    sharpe = float(rets.mean() / rets.std() * np.sqrt(12)) if rets.std() else None
    bench_sharpe = float(bench.mean() / bench.std() * np.sqrt(12)) if bench.std() else None
    downside = np.sqrt(float((np.minimum(rets, 0) ** 2).mean()))
    sortino = float(rets.mean() / downside * np.sqrt(12)) if downside else None
    curve = equity / equity.iloc[0]
    max_dd = float(((curve - curve.cummax()) / curve.cummax()).min())
    mean_equity = float(equity.mean())
    dsr = deflated_sharpe_ratio(rets, n_trials=N_TRIALS, periods_per_year=12)
    excess = rets - bench
    ci = block_bootstrap_ci(excess, block=3)
    thirds = []
    for chunk in np.array_split(excess.to_numpy(), 3):
        if len(chunk):
            thirds.append(round(float(chunk.mean()) * 100, 3))
    return {
        "months": months,
        "total_return_pct": round(float(equity.iloc[-1] / equity.iloc[0] - 1) * 100, 2),
        "cagr_pct": round(float(cagr) * 100, 2),
        "nifty_cagr_pct": round(float(bench_cagr) * 100, 2),
        "sharpe_annual": None if sharpe is None else round(sharpe, 3),
        "nifty_sharpe_annual": None if bench_sharpe is None else round(bench_sharpe, 3),
        "sortino_annual": None if sortino is None else round(sortino, 3),
        "max_drawdown_pct": round(max_dd * 100, 2),
        "monthly_excess_ci_pct": [round(ci["lo"] * 100, 3), round(ci["hi"] * 100, 3)],
        "excess_thirds_mean_pct": thirds,
        "dsr": round(float(dsr["dsr"]), 4),
        "cost_drag_pct_per_year": round(float(costs.sum()) / mean_equity / months * 12 * 100, 2),
        "turnover_per_year": round(float(traded.sum()) / mean_equity / months * 12, 2),
    }


def main() -> int:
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
    nifty = pd.read_parquet(
        ROOT / "data" / "processed" / "bars" / "IDX_NSEI_1d.parquet",
        columns=["timestamp", "adj_close"],
        engine="pyarrow",
    ).set_index("timestamp")["adj_close"].sort_index()
    dates = [d for d in month_end_dates(panel["timestamp"]) if d in prices.index]

    selections: dict = {}
    for date in dates:
        cross = panel[panel["timestamp"] == date]
        if cross.empty:
            continue
        cross = cross.assign(score=cross_sectional_rank(cross, ["momentum_12_1"]))
        picks = select_members(cross, "score", 10)
        if len(picks) >= 3:
            selections[date] = picks["symbol"].tolist()

    def cost_fn(notional: float, side: str, price: float) -> float:
        qty = max(1, int(round(notional / price)))
        explicit = calculate_costs(side, qty, price, "delivery", cost_config).total_inr
        slippage = (
            notional
            * (cost_config.slippage_bps_per_side + cost_config.half_spread_bps)
            / 1e4
        )
        return explicit + slippage

    out: dict = {"capital_inr": CAPITAL, "n_trials": N_TRIALS, "variants": {}}
    equity_frames = []
    for holding in HOLDINGS:
        equity = simulate_overlapping_tranches(
            dates, prices, selections, holding, capital=CAPITAL, cost_fn=cost_fn
        ).set_index("timestamp")
        benchmark = nifty.reindex(equity.index).ffill()
        m = metrics(
            equity["equity"], benchmark, equity["costs"], equity["traded"]
        )
        verdict = (
            "INVESTABLE_CANDIDATE"
            if m
            and m["cagr_pct"] > m["nifty_cagr_pct"]
            and (m["sharpe_annual"] or -1) > (m["nifty_sharpe_annual"] or 0)
            and m["dsr"] >= 0.95
            else "KILL"
        )
        out["variants"][f"tranches_{holding}"] = {**m, "verdict": verdict}
        frame = equity[["equity", "costs", "traded"]].copy()
        frame["variant"] = f"tranches_{holding}"
        equity_frames.append(frame)
        print(f"tranches_{holding}: {json.dumps(m)} -> {verdict}")

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "p3_momentum_portfolio.json").write_text(
        json.dumps(out, indent=2), encoding="utf-8"
    )
    pd.concat(equity_frames).to_parquet(
        RESULTS / "p3_momentum_equity.parquet", engine="pyarrow"
    )
    with (ROOT / "LONG_HORIZON_PORTFOLIO.md").open("a", encoding="utf-8") as fh:
        fh.write(render(out))
    print(f"written: {RESULTS / 'p3_momentum_portfolio.json'}")
    return 0


def render(out: dict) -> str:
    lines = [
        "",
        "## Momentum portfolio walk-forward (compounded, overlapping tranches)",
        "",
        f"Capital Rs {out['capital_inr']:,.0f}, monthly rebalance, top-10 EW, verified delivery",
        f"costs per trade (incl. DP), DSR at n_trials = {out['n_trials']}.",
        "",
        "| Variant | Months | Total | CAGR | NIFTY CAGR | Sharpe | NIFTY Sharpe | "
        "Sortino | Max DD | DSR | Cost drag/yr | Turnover/yr | Verdict |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, v in out["variants"].items():
        if not v:
            lines.append(f"| {name} | - | insufficient data | | | | | | | | | | KILL |")
            continue
        lines.append(
            f"| {name} | {v['months']} | {v['total_return_pct']}% | {v['cagr_pct']}% | "
            f"{v['nifty_cagr_pct']}% | {v['sharpe_annual']} | {v['nifty_sharpe_annual']} | "
            f"{v['sortino_annual']} | {v['max_drawdown_pct']}% | {v['dsr']} | "
            f"{v['cost_drag_pct_per_year']}% | {v['turnover_per_year']}x | {v['verdict']} |"
        )
    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
