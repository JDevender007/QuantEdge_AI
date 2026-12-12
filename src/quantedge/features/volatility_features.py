"""Volatility features. Annualization uses approximate bars/year per
frequency from the NSE session (375 minutes/day, 252 trading days)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from quantedge.features.technical_features import atr_wilder

BARS_PER_YEAR = {"1m": 94_500, "5m": 18_900, "15m": 6_300, "60m": 1_575, "1d": 252, "1wk": 52}


def add_volatility_features(df: pd.DataFrame, frequency: str = "1d") -> pd.DataFrame:
    out = df.copy()
    close, high, low = (out[c].astype(float) for c in ("close", "high", "low"))
    ppy = BARS_PER_YEAR.get(frequency, 252)
    log_ret = np.log(close / close.shift(1))

    for w in (20, 60):
        out[f"realized_vol_{w}"] = log_ret.rolling(w, min_periods=w).std() * np.sqrt(ppy)
    parkinson = ((np.log(high / low.replace(0, np.nan))) ** 2) / (4 * np.log(2))
    out["hl_vol_20"] = np.sqrt(parkinson.rolling(20, min_periods=20).mean() * ppy)

    hl_range = high - low
    baseline = hl_range.rolling(20, min_periods=20).mean().shift(1)
    out["range_expansion_20"] = hl_range / baseline.replace(0, np.nan)
    out["atr_pct_14"] = atr_wilder(out, 14) / close
    return out
