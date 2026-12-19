"""Cycle 27 Phase 1 - portfolio allocation intelligence (pre-registered).

Runs the 22-config matrix from experiments/cycle_27/configs/p1_portfolio_allocation.yaml
on the PIT NIFTY-50 panel with the verified cost model and the delta-rebalanced
simulator, reporting performance, turnover, exposure, Deflated Sharpe and 3
independent period thirds per config.

Usage:  py -3.12 scripts/cycle27_portfolio_allocation.py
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

CONFIG = ROOT / "experiments" / "cycle_27" / "configs" / "p1_portfolio_allocation.yaml"
RESULTS = ROOT / "experiments" / "cycle_27" / "results"
N_TRIALS = 22
COV_WINDOW = 252
MIN_COV_ROWS = 126
TOP_K = 10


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
    month_ends = [d for d in month_end_dates(panel["timestamp"]) if d in prices.index]
    week_ends = list(prices.index.to_series().groupby(prices.index.to_period("W")).max())
    quarter = month_ends[::3]
    halfyear = month_ends[::6]
    regime = _regime_map()

    def cost_fn(notional: float, side: str, price: float) -> float:
        qty = max(1, int(round(notional / price)))
        explicit = calculate_costs(side, qty, price, "delivery", cost_config).total_inr
        slip = notional * (
            cost_config.slippage_bps_per_side + cost_config.half_spread_bps
        ) / 1e4
        return explicit + slip

    def selection(factors: list[str], all_members: bool = False) -> dict:
        picks = {}
        for date in month_ends:
            cross = panel[panel["timestamp"] == date]
            if cross.empty:
                continue
            cross = cross.assign(score=cross_sectional_rank(cross, factors))
            eligible = cross.dropna(subset=["score"])
            if all_members:
                names = eligible["symbol"].tolist()
            else:
                names = (
                    eligible.sort_values("score", ascending=False)["symbol"]
                    .head(TOP_K)
                    .tolist()
                )
            if len(names) >= 3:
                picks[date] = names
        return picks

    def covariance(date, names, method):
        history = daily_returns.loc[:date].tail(COV_WINDOW)[names]
        history = history.dropna(axis=1, how="all").dropna(how="any")
        if len(history) < MIN_COV_ROWS or history.shape[1] < 2:
            return None
        if method == "min_variance":
            return history.cov()
        return shrink_cov(history)

    def weight_fn(picks, method, overlay=None):
        def fn(date, value):
            names = picks.get(date)
            if not names:
                return {}
            if method == "ew":
                weights = pd.Series(1.0 / len(names), index=names)
            else:
                cov = covariance(date, names, method)
                if cov is None:
                    weights = pd.Series(1.0 / len(names), index=names)
                else:
                    weights = weights_from_cov(cov, method)
            if overlay is not None:
                weights = weights * overlay(date, value, names)
            return weights.to_dict()

        return fn

    def vol_target(target=0.15):
        def overlay(date, value, names):
            history = daily_returns.loc[:date].tail(60)[names].dropna(how="any")
            if len(history) < 30:
                return 1.0
            vol = float(history.mean(axis=1).std() * np.sqrt(252))
            return float(min(1.0, target / vol)) if vol > 0 else 1.0
        return overlay

    peak = {"value": 0.0}

    def drawdown_cut(limit=0.10, scale=0.5):
        def overlay(date, value, names):
            peak["value"] = max(peak["value"], value)
            dd = value / peak["value"] - 1.0 if peak["value"] > 0 else 0.0
            return scale if dd < -limit else 1.0
        return overlay

    def regime_half():
        def overlay(date, value, names):
            return 0.5 if regime.get(date) == "HIGH_VOLATILITY" else 1.0
        return overlay

    def cash_buffer(scale=0.8):
        return lambda date, value, names: scale

    combined = selection(FACTORS)
    configs: list[dict] = []
    for method in ("ew", "invvol", "risk_parity", "min_variance_shrunk", "hrp"):
        configs.append({"name": f"w_{method}", "picks": combined, "method": method})
    configs.append({"name": "w_min_variance", "picks": combined, "method": "min_variance"})
    configs.append({"name": "w_ew_all_members", "picks": selection(FACTORS, all_members=True),
                    "method": "ew"})
    configs.append({"name": "w_invvol_all_members", "picks": selection(FACTORS, all_members=True),
                    "method": "invvol"})
    for factor in [*FACTORS, "combined"]:
        factors = FACTORS if factor == "combined" else [factor]
        configs.append({"name": f"f_{factor}", "picks": selection(factors), "method": "ew"})
    base = {"picks": combined, "method": "ew"}
    configs.append({**base, "name": "r_weekly", "dates": week_ends})
    configs.append({**base, "name": "r_quarterly", "dates": quarter})
    configs.append({**base, "name": "r_semiannual", "dates": halfyear})
    configs.append({**base, "name": "a_vol_target_15", "overlay": vol_target()})
    configs.append({**base, "name": "a_drawdown_cut_10", "overlay": drawdown_cut()})
    configs.append({**base, "name": "a_regime_half", "overlay": regime_half()})
    configs.append({**base, "name": "a_cash_20", "overlay": cash_buffer()})
    for capital in (20_000, 50_000, 500_000):
        configs.append({**base, "name": f"c_{capital}", "capital": float(capital)})

    results: dict = {"n_trials": N_TRIALS, "configs": {}}
    equity_frames = []
    for entry in configs:
        capital = entry.get("capital", 100_000.0)
        dates = entry.get("dates", month_ends)
        peak["value"] = 0.0
        fn = weight_fn(entry["picks"], entry["method"], entry.get("overlay"))
        equity = simulate_rebalanced_portfolio(
            dates, prices, fn, capital=capital, cost_fn=cost_fn
        ).set_index("timestamp")
        benchmark = nifty.reindex(equity.index).ffill()
        metrics = _metrics(equity, benchmark)
        if metrics:
            metrics["capital_inr"] = capital
            metrics["verdict"] = (
                "PROMISING"
                if (
                    metrics["cagr_pct"] > metrics["nifty_cagr_pct"]
                    and (metrics["sharpe_annual"] or -1) > (metrics["nifty_sharpe_annual"] or 0)
                    and metrics["dsr"] >= 0.95
                    and sum(1 for t in metrics["excess_thirds_mean_pct"] if t > 0) >= 2
                )
                else "KILL"
            )
            results["configs"][entry["name"]] = metrics
            print(
                f"{entry['name']:24s} CAGR {metrics['cagr_pct']:6.2f}% "
                f"(NIFTY {metrics['nifty_cagr_pct']:5.2f}%) Sharpe {metrics['sharpe_annual']} "
                f"DD {metrics['max_drawdown_pct']:6.1f}% DSR {metrics['dsr']} "
                f"-> {metrics['verdict']}"
            )
        frame = equity[["equity", "costs", "traded", "gross_exposure"]].copy()
        frame["config"] = entry["name"]
        equity_frames.append(frame)

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "portfolio_allocation.json").write_text(
        json.dumps(results, indent=2, default=str), encoding="utf-8"
    )
    pd.concat(equity_frames).to_parquet(
        RESULTS / "portfolio_allocation_equity.parquet", engine="pyarrow"
    )
    (ROOT / "PORTFOLIO_ALLOCATION_RESEARCH.md").write_text(render(results), encoding="utf-8")
    print(f"written: {RESULTS / 'portfolio_allocation.json'}")
    return 0


def _regime_map() -> dict:
    path = ROOT / "data" / "regimes" / "benchmark_regimes_v1.parquet"
    if not path.is_file():
        return {}
    frame = pd.read_parquet(path, columns=["timestamp", "regime_rule"], engine="pyarrow")
    return {
        pd.Timestamp(t).date(): r
        for t, r in zip(pd.to_datetime(frame["timestamp"], utc=True), frame["regime_rule"],
                        strict=True)
    }


def _metrics(equity: pd.DataFrame, benchmark: pd.Series) -> dict:
    series = equity["equity"]
    rets = series.pct_change().dropna()
    bench = benchmark.pct_change().dropna().reindex(rets.index).dropna()
    rets = rets.reindex(bench.index)
    if len(rets) < 12:
        return {}
    years = (rets.index[-1] - rets.index[0]).days / 365.25
    periods_per_year = len(rets) / max(years, 1e-9)
    cagr = (series.iloc[-1] / series.iloc[0]) ** (1 / years) - 1
    bench_cagr = (benchmark.iloc[-1] / benchmark.iloc[0]) ** (1 / years) - 1
    sharpe = float(rets.mean() / rets.std() * np.sqrt(periods_per_year)) if rets.std() else None
    bench_sharpe = (
        float(bench.mean() / bench.std() * np.sqrt(periods_per_year)) if bench.std() else None
    )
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
        "n_periods": int(len(rets)),
        "total_return_pct": round(float(series.iloc[-1] / series.iloc[0] - 1) * 100, 2),
        "cagr_pct": round(float(cagr) * 100, 2),
        "nifty_cagr_pct": round(float(bench_cagr) * 100, 2),
        "sharpe_annual": None if sharpe is None else round(sharpe, 3),
        "nifty_sharpe_annual": None if bench_sharpe is None else round(bench_sharpe, 3),
        "sortino_annual": None if sortino is None else round(sortino, 3),
        "calmar": None if calmar is None else round(calmar, 3),
        "max_drawdown_pct": round(max_dd * 100, 2),
        "avg_gross_exposure_pct": round(float(equity["gross_exposure"].mean()) * 100, 1),
        "turnover_per_year": round(float(equity["traded"].sum()) / mean_equity / years, 2),
        "cost_drag_pct_per_year": round(
            float(equity["costs"].sum()) / mean_equity / years * 100, 2
        ),
        "monthly_excess_ci_pct": [round(ci["lo"] * 100, 3), round(ci["hi"] * 100, 3)],
        "excess_thirds_mean_pct": thirds,
        "dsr": round(float(dsr["dsr"]), 4),
    }


def render(results: dict) -> str:
    lines = [
        "# Portfolio Allocation Research (Cycle 27, Phase 1)",
        "",
        "Pre-registration: `experiments/cycle_27/configs/p1_portfolio_allocation.yaml`.",
        f"22-config matrix, ₹100k unless stated, verified delivery costs, DSR at "
        f"n_trials = {results['n_trials']}. Benchmarks: NIFTY 50 buy & hold.",
        "",
        "| Config | Capital | CAGR | NIFTY | Sharpe | NIFTY | Sortino | Calmar | "
        "Max DD | Exposure | Turnover/yr | Cost/yr | DSR | Excess CI | Verdict |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, m in results["configs"].items():
        lines.append(
            f"| {name} | {int(m['capital_inr']):,} | {m['cagr_pct']}% | "
            f"{m['nifty_cagr_pct']}% | {m['sharpe_annual']} | {m['nifty_sharpe_annual']} | "
            f"{m['sortino_annual']} | {m['calmar']} | {m['max_drawdown_pct']}% | "
            f"{m['avg_gross_exposure_pct']}% | {m['turnover_per_year']}x | "
            f"{m['cost_drag_pct_per_year']}% | {m['dsr']} | "
            f"[{m['monthly_excess_ci_pct'][0]}, {m['monthly_excess_ci_pct'][1]}]% | "
            f"{m['verdict']} |"
        )
    lines += [
        "",
        "Decision rule (pre-registered): PROMISING only if CAGR and Sharpe beat NIFTY, "
        "DSR >= 0.95 and >= 2 of 3 period thirds have positive excess. No weight or "
        "parameter was tuned on returns.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
