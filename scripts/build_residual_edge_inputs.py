"""Build residual-edge-analyzer inputs for the swing strategy.

Produces reports/skills_review/swing_residual_returns.csv with columns:
date, strategy_return (NET of costs, from swing equity curve),
market_return (NET: NIFTY benchmark, amortized one-time cost),
equal_weight_return (NET: PIT NIFTY-50 members, daily rebalanced,
  25bps/side charged on modeled daily turnover),
volatility_regime (regime_rule, independent of strategy P&L).

Declarations consumed by analyze_residual_edge.py config (written alongside):
  baseline_selection: predeclared (market primary; EW; market+EW sensitivity)
  strategy_return_basis: net, baseline_return_basis: net
  analysis_scope: in_sample (swing rules were designed on this data)
  universe_data: point_in_time (config/universe_history.csv intervals)

Usage: py -3.12 scripts/build_residual_edge_inputs.py
"""

from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(REPO, "reports", "skills_review")
COST_PER_SIDE = 0.0025  # 25 bps, matches config/costs.yaml delivery model


def load_universe_masks(index: pd.DatetimeIndex) -> dict[str, pd.Series]:
    u = pd.read_csv(os.path.join(REPO, "config", "universe_history.csv"))
    masks: dict[str, pd.Series] = {}
    for sym, grp in u.groupby("symbol"):
        m = pd.Series(False, index=index)
        for _, row in grp.iterrows():
            start = pd.Timestamp(row["effective_from"], tz="UTC")
            end = (pd.Timestamp(row["effective_to"], tz="UTC")
                   if pd.notna(row["effective_to"]) else index.max() + pd.Timedelta(days=1))
            m |= (index >= start) & (index <= end)
        masks[sym] = m
    return masks


def main() -> int:
    os.makedirs(OUT_DIR, exist_ok=True)
    regimes = pd.read_parquet(os.path.join(REPO, "data", "regimes", "benchmark_regimes_v1.parquet"))
    regimes["timestamp"] = pd.to_datetime(regimes["timestamp"], utc=True)
    regimes = regimes.set_index("timestamp").sort_index()

    # strategy: NET daily returns from the swing equity curve
    eq = pd.read_parquet(os.path.join(REPO, "reports", "backtests",
                                       "swing_event_20261213T152835_equity.parquet"))
    eq["timestamp"] = pd.to_datetime(eq["timestamp"], utc=True)
    eq = eq.set_index("timestamp").sort_index()
    strat = eq["equity_inr"].pct_change().fillna(0.0)

    idx = regimes.index
    strat = strat.reindex(idx).fillna(0.0)

    # market baseline: benchmark log returns -> simple, net of amortized one-time cost
    market_gross = np.expm1(regimes["bench_log_ret_1"].fillna(0.0))
    amortized = (2 * COST_PER_SIDE) / len(idx)  # entry+exit over full period
    market = market_gross - amortized

    # PIT equal-weight baseline over universe members with bars
    bars_dir = os.path.join(REPO, "data", "processed", "bars")
    masks = load_universe_masks(idx)
    rets: dict[str, pd.Series] = {}
    for sym in masks:
        path = os.path.join(bars_dir, f"{sym}_1d.parquet")
        if not os.path.exists(path):
            continue
        b = pd.read_parquet(path)
        b["timestamp"] = pd.to_datetime(b["timestamp"], utc=True)
        b = b.set_index("timestamp").sort_index()
        col = "adj_close" if "adj_close" in b.columns else "close"
        rets[sym] = b[col].astype(float).pct_change().reindex(idx)

    members = pd.DataFrame({s: masks[s] for s in rets})
    rmat = pd.DataFrame(rets)
    available = members & rmat.notna()
    n = available.sum(axis=1).replace(0, np.nan)
    ew_gross = (rmat * available).sum(axis=1) / n

    # modeled turnover cost: daily drift back to equal weight + membership churn
    w_drift = (rmat * available).div((1 + ew_gross).fillna(1.0), axis=0).div(
        available.sum(axis=1).replace(0, np.nan), axis=0)
    target = 1.0 / available.sum(axis=1).replace(0, np.nan)
    turnover = (w_drift - target).abs().sum(axis=1).fillna(0.0)
    # churn: names leaving/entering the member set are fully traded (~1/N each)
    churn = available.astype(int).diff().abs().sum(axis=1).fillna(0) * target
    ew = ew_gross - COST_PER_SIDE * (turnover + churn.fillna(0.0))

    df = pd.DataFrame({
        "date": idx.strftime("%Y-%m-%d"),
        "strategy_return": strat.values,
        "market_return": market.values,
        "equal_weight_return": ew.fillna(0.0).values,
        "volatility_regime": regimes["regime_rule"].values,
    })
    # contract: finite, > -100%
    for c in ("strategy_return", "market_return", "equal_weight_return"):
        df[c] = df[c].clip(lower=-0.9999)
    df = df.drop_duplicates(subset="date").sort_values("date")
    csv_path = os.path.join(OUT_DIR, "swing_residual_returns.csv")
    df.to_csv(csv_path, index=False)

    config = {
        "schema_version": "1.0",
        "date_column": "date",
        "strategy_column": "strategy_return",
        "return_unit": "decimal",
        "frequency": "daily",
        "primary_model": {"name": "market", "baseline_columns": ["market_return"]},
        "sensitivity_models": [
            {"name": "equal_weight", "baseline_columns": ["equal_weight_return"]},
            {"name": "market_plus_equal_weight",
             "baseline_columns": ["market_return", "equal_weight_return"]},
        ],
        "regime_columns": ["volatility_regime"],
        "rolling_window": 63,
        "minimum_observations": 60,
        "minimum_regime_observations": 20,
        "minimum_rolling_windows": 12,
        "hac_lags": "auto",
        "include_series": False,
        "data_declarations": {
            "baseline_selection": "predeclared",
            "strategy_return_basis": "net",
            "baseline_return_basis": "net",
            "analysis_scope": "in_sample",
            "universe_data": "point_in_time",
        },
    }
    cfg_path = os.path.join(OUT_DIR, "swing_residual_config.json")
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)

    print(f"wrote {csv_path} rows={len(df)}")
    print(f"strategy ann.ret={df['strategy_return'].mean() * 252 * 100:.2f}% "
          f"market={df['market_return'].mean() * 252 * 100:.2f}% "
          f"ew={df['equal_weight_return'].mean() * 252 * 100:.2f}%")
    print(f"wrote {cfg_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
