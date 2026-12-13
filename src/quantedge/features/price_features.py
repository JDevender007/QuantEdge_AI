"""Price-based features. Causal: every value at row t uses bars <= t."""

from __future__ import annotations

import numpy as np
import pandas as pd


def add_price_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    close = out["close"].astype(float)
    open_ = out["open"].astype(float)
    high = out["high"].astype(float)
    low = out["low"].astype(float)

    for n in (1, 3, 5, 10, 20):
        out[f"log_ret_{n}"] = np.log(close / close.shift(n))
    # Split/dividend-adjusted returns (v3): adj_close removes corporate-action
    # jumps. The adjustment factor between consecutive bars is known at the
    # later bar (ex-date), so adj returns are causal. Falls back to raw close
    # per-row where adj_close is missing.
    adj_src = out["adj_close"].astype(float).fillna(close) if "adj_close" in out.columns else close
    for n in (1, 3, 5, 10, 20):
        out[f"adj_log_ret_{n}"] = np.log(adj_src / adj_src.shift(n))
    out["gap_1"] = open_ / close.shift(1) - 1.0
    price_range = high - low
    out["hl_range_pct"] = price_range / close
    safe_range = price_range.replace(0, np.nan)
    out["body_ratio"] = (close - open_) / safe_range
    out["upper_wick_ratio"] = (high - np.maximum(open_, close)) / safe_range
    out["lower_wick_ratio"] = (np.minimum(open_, close) - low) / safe_range
    for n in (10, 20):
        out[f"momentum_{n}"] = close / close.shift(n) - 1.0
    out["price_accel_5"] = out["log_ret_5"] - out["log_ret_5"].shift(5)
    return out
