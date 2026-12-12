"""Volume features. Causal; relative-volume baseline excludes current bar."""

from __future__ import annotations

import numpy as np
import pandas as pd


def add_volume_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    close = out["close"].astype(float)
    volume = out["volume"].astype(float)

    # Zero-volume prior bar would produce inf; represent as NaN (missing), never inf.
    out["volume_change_1"] = volume.pct_change().replace([np.inf, -np.inf], np.nan)
    baseline = volume.rolling(20, min_periods=20).mean().shift(1)
    out["relative_volume_20"] = volume / baseline.replace(0, np.nan)
    out["volume_ma_20"] = volume.rolling(20, min_periods=20).mean()

    direction = np.sign(close.diff()).fillna(0)
    out["obv"] = (direction * volume.fillna(0)).cumsum()
    out["vpt"] = (volume.fillna(0) * close.pct_change().fillna(0)).cumsum()
    out["turnover_proxy"] = close * volume

    mean20 = volume.rolling(20, min_periods=20).mean()
    std20 = volume.rolling(20, min_periods=20).std()
    out["volume_zscore_20"] = (volume - mean20) / std20.replace(0, np.nan)
    return out
