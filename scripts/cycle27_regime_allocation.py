"""Cycle 27 Phase 5 - regime-aware allocation (pre-registered).

Six fixed configs (R0-R5) on the combined-factor top-10 monthly portfolio,
using the CAUSAL regime one-hots (never the production `regime_rule`).
Benchmark NIFTY 50; verified delivery costs; DSR at n_trials = 6.

Usage:  py -3.12 scripts/cycle27_regime_allocation.py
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

CONFIG = ROOT / "experiments" / "cycle_27" / "configs" / "p5_regime_allocation.yaml"
MARKET_CACHE = ROOT / "experiments" / "2.0_phase1" / "inputs" / "market_features_v1.parquet"
RESULTS = ROOT / "experiments" / "cycle_27" / "results"
N_TRIALS = 6
REGIME_LABELS = [
    "BULL_TREND",
    "BEAR_TREND",
    "SIDEWAYS",
    "HIGH_VOLATILITY",
    "LOW_VOLATILITY",
]
EXPOSURE_MAPS = {
    "R0_static": {},
    "R1_trend_exposure": {
        "BULL_TREND": 1.0, "SIDEWAYS": 0.5, "BEAR_TREND": 0.25,
        "HIGH_VOLATILITY": 0.5, "LOW_VOLATILITY": 1.0,
    },
    "R2_defensive_cash": {
        "BULL_TREND": 1.0, "SIDEWAYS": 0.5, "BEAR_TREND": 0.0,
        "HIGH_VOLATILITY": 0.0, "LOW_VOLATILITY": 1.0,
    },
    "R5_low_vol_boost": {
        "BULL_TREND": 1.0, "SIDEWAYS": 1.0, "BEAR_TREND": 0.25,
        "HIGH_VOLATILITY": 0.25, "LOW_VOLATILITY": 1.0,
    },
}


def _regime_series() -> pd.Series:
    frame = pd.read_parquet(MARKET_CACHE, engine="pyarrow")
    cols = [f"mkt_regime_{label}" for label in REGIME_LABELS]
    present = [c for c in cols if c in frame.columns]
    labels = frame[present].idxmax(axis=1).str.replace("mkt_regime_", "", regex=False)
    unlabeled = frame[present].sum(axis=1) == 0
    labels[unlabeled] = None
    return pd.Series(labels.to_numpy(), index=pd.to_datetime(frame["timestamp"], utc=True))


def _transition_flags(labels: pd.Series, cooldown_sessions: int = 5) -> set:
    changed = labels.ne(labels.shift(1)) & labels.notna()
    cut: set = set()
    order = list(labels.index)
    for i in range(len(order)):
        if changed.iloc[i]:
            cut.update(order[i : i + cooldown_sessions])
    return cut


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
    regimes = _regime_series()
    transition_cut = _transition_flags(regimes)
    print(f"regime coverage: {regimes.notna().mean():.1%} of sessions labeled (causal)")

    def cost_fn(notional: float, side: str, price: float) -> float:
        qty = max(1, int(round(notional / price)))
        explicit = calculate_costs(side, qty, price, "delivery", cost_config).total_inr
        slip = notional * (
            cost_config.slippage_bps_per_side + cost_config.half_spread_bps
        ) / 1e4
        return explicit + slip

    def regime_at(date) -> str | None:
        sub = regimes.loc[:date]
        return None if sub.empty else sub.iloc[-1]

    def covariance(date, names):
        history = daily_returns.loc[:date].tail(252)[names].dropna(how="any")
        if len(history) < 126 or history.shape[1] < 2:
            return None
        return shrink_cov(history)

    def make_weight_fn(name: str):
        exposure_map = EXPOSURE_MAPS.get(name, {})

        def fn(date, value):
            cross = panel[panel["timestamp"] == date]
            if cross.empty:
                return {}
            cross = cross.assign(score=cross_sectional_rank(cross, FACTORS))
            names = cross.dropna(subset=["score"]).nlargest(10, "score")["symbol"].tolist()
            if len(names) < 3:
                return {}
            label = regime_at(date)
            if name == "R3_regime_weight_switch" and label in ("HIGH_VOLATILITY", "BEAR_TREND"):
                cov = covariance(date, names)
                weights = (
                    weights_from_cov(cov, "min_variance_shrunk")
                    if cov is not None
                    else pd.Series(1.0 / len(names), index=names)
                )
            else:
                weights = pd.Series(1.0 / len(names), index=names)
            if name == "R4_transition_cut":
                exposure = 0.5 if date in transition_cut else 1.0
            else:
                exposure = exposure_map.get(label, 1.0) if label else 1.0
            return (weights * exposure).to_dict()

        return fn

    out: dict = {"n_trials": N_TRIALS, "regime_coverage_pct": round(
        100 * float(regimes.notna().mean()), 2), "configs": {}}
    for name in EXPOSURE_MAPS | {"R3_regime_weight_switch": {}, "R4_transition_cut": {}}:
        equity = simulate_rebalanced_portfolio(
            dates, prices, make_weight_fn(name), capital=100_000.0, cost_fn=cost_fn
        ).set_index("timestamp")
        benchmark = nifty.reindex(equity.index).ffill()
        metrics = _metrics(equity, benchmark)
        if metrics:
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
            out["configs"][name] = metrics
            print(
                f"{name:26s} CAGR {metrics['cagr_pct']:6.2f}% Sharpe {metrics['sharpe_annual']} "
                f"DD {metrics['max_drawdown_pct']:6.1f}% DSR {metrics['dsr']} "
                f"-> {metrics['verdict']}"
            )
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "regime_allocation.json").write_text(
        json.dumps(out, indent=2, default=str), encoding="utf-8"
    )
    print(f"written: {RESULTS / 'regime_allocation.json'}")
    return 0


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


if __name__ == "__main__":
    raise SystemExit(main())
