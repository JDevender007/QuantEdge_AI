"""Benchmark-relative market features.

Benchmark bars are aligned to the stock's timestamps by exact timestamp
merge (same-frequency daily/intraday grids). No forward-fill across gaps:
missing benchmark matches stay NaN rather than inventing alignment.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def add_market_features(
    df: pd.DataFrame, benchmark: pd.DataFrame, vix: pd.DataFrame | None = None
) -> pd.DataFrame:
    out = df.copy()
    bench = benchmark[["timestamp", "close"]].copy()
    bench.columns = ["timestamp", "bench_close"]
    bench = bench.drop_duplicates(subset="timestamp").sort_values("timestamp")
    merged = out.merge(bench, on="timestamp", how="left", sort=False)

    bench_close = merged["bench_close"].astype(float)
    stock_lr1 = np.log(merged["close"].astype(float) / merged["close"].astype(float).shift(1))
    bench_lr1 = np.log(bench_close / bench_close.shift(1))

    merged["bench_log_ret_1"] = bench_lr1
    merged["bench_log_ret_5"] = np.log(bench_close / bench_close.shift(5))
    merged["bench_log_ret_20"] = np.log(bench_close / bench_close.shift(20))
    merged["bench_realized_vol_20"] = bench_lr1.rolling(20, min_periods=20).std() * np.sqrt(252)
    merged["excess_log_ret_1"] = stock_lr1 - bench_lr1
    merged["relative_strength_20"] = merged["bench_log_ret_20"] * -1 + np.log(
        merged["close"].astype(float) / merged["close"].astype(float).shift(20)
    )
    rolling_cov = stock_lr1.rolling(60, min_periods=60).cov(bench_lr1)
    rolling_var = bench_lr1.rolling(60, min_periods=60).var()
    merged["rolling_beta_60"] = rolling_cov / rolling_var.replace(0, np.nan)
    merged["rolling_corr_60"] = stock_lr1.rolling(60, min_periods=60).corr(bench_lr1)

    if vix is not None and not vix.empty:
        v = vix[["timestamp", "close"]].copy()
        v = v.drop_duplicates(subset="timestamp").sort_values("timestamp")
        v["india_vix"] = v["close"].astype(float)
        v["india_vix_change_5d"] = v["india_vix"] / v["india_vix"].shift(5) - 1.0
        merged = merged.merge(
            v[["timestamp", "india_vix", "india_vix_change_5d"]], on="timestamp", how="left"
        )
    return merged
