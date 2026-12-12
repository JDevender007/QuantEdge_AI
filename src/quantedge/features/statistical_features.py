"""Statistical rolling features (all causal, windows include current bar)."""

from __future__ import annotations

import numpy as np
import pandas as pd


def add_statistical_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    close = out["close"].astype(float)
    log_ret = np.log(close / close.shift(1))

    out["rolling_skew_20"] = log_ret.rolling(20, min_periods=20).skew()
    out["rolling_kurt_20"] = log_ret.rolling(20, min_periods=20).kurt()
    mean20 = close.rolling(20, min_periods=20).mean()
    std20 = close.rolling(20, min_periods=20).std()
    out["close_zscore_20"] = (close - mean20) / std20.replace(0, np.nan)
    out["autocorr_lag1_20"] = log_ret.rolling(20, min_periods=20).corr(log_ret.shift(1))
    rolling_max = close.rolling(252, min_periods=1).max()
    out["drawdown_from_252high"] = close / rolling_max - 1.0
    return out
