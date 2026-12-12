"""Regime input features from benchmark (+VIX) bars. Causal rolling stats."""

from __future__ import annotations

import numpy as np
import pandas as pd


def build_regime_inputs(
    benchmark: pd.DataFrame, vix: pd.DataFrame | None = None, vol_lookback: int = 20
) -> pd.DataFrame:
    work = benchmark.sort_values("timestamp", kind="stable").reset_index(drop=True).copy()
    close = work["close"].astype(float)
    log_ret = np.log(close / close.shift(1))
    out = pd.DataFrame(
        {
            "timestamp": work["timestamp"],
            "bench_close": close,
            "bench_log_ret_1": log_ret,
            "realized_vol_20": log_ret.rolling(vol_lookback, min_periods=vol_lookback).std(),
            "momentum_20": close / close.shift(20) - 1.0,
            "trend_dist_sma200": close / close.rolling(200, min_periods=200).mean() - 1.0,
            "trend_dist_sma50": close / close.rolling(50, min_periods=50).mean() - 1.0,
        }
    )
    if vix is not None and not vix.empty:
        v = vix[["timestamp", "close"]].drop_duplicates(subset="timestamp")
        v = v.rename(columns={"close": "india_vix"})
        out = out.merge(v, on="timestamp", how="left")
    else:
        out["india_vix"] = np.nan
    out["next_log_ret"] = np.log(close.shift(-1) / close)
    return out
