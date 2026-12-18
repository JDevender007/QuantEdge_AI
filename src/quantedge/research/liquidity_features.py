"""Liquidity features for 2.0 Phase 4 (Amihud, turnover, VWAP deviation).

All features at timestamp t use bars up to and including t (rolling windows,
grouped per symbol) - the same availability rule as the feature registry.
Delivery-volume data is not available from the free bar feed, so the roadmap's
"delivery volume" item is explicitly out of scope here.

Read-only: loads feature parquets, writes nothing.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

LIQUIDITY_FEATURE_COLUMNS = [
    "liq_amihud_20",  # 1e9 * mean(|log_ret| / turnover_proxy), 20 bars
    "liq_log_turnover_20",  # log1p(median turnover_proxy), 20 bars
    "liq_turnover_z_60",  # turnover vs its trailing 60-bar mean/std
    "liq_vwap_dev",  # close / session VWAP - 1 (intraday execution pressure)
]

_SOURCE_COLUMNS = ["timestamp", "close", "vwap_session", "turnover_proxy", "log_ret_1"]


def liquidity_for_symbol(df: pd.DataFrame) -> pd.DataFrame:
    """Per-symbol causal liquidity columns from one sorted symbol frame."""
    work = df.sort_values("timestamp", kind="stable").reset_index(drop=True)
    turnover = work["turnover_proxy"].astype(float).clip(lower=0.0)
    safe_turnover = turnover.replace(0.0, np.nan)
    abs_ret = work["log_ret_1"].astype(float).abs()

    out = pd.DataFrame(index=work.index)
    out["liq_amihud_20"] = (
        1e9 * (abs_ret / safe_turnover).rolling(20, min_periods=20).mean()
    )
    out["liq_log_turnover_20"] = np.log1p(
        turnover.rolling(20, min_periods=20).median()
    )
    mean60 = turnover.rolling(60, min_periods=60).mean()
    std60 = turnover.rolling(60, min_periods=60).std()
    out["liq_turnover_z_60"] = (turnover - mean60) / std60.replace(0.0, np.nan)
    vwap = work["vwap_session"].astype(float).replace(0.0, np.nan)
    out["liq_vwap_dev"] = work["close"].astype(float) / vwap - 1.0
    return out


def compute_liquidity_features(
    data_dir: Path | str,
    symbols: list[str],
    frequency: str = "1d",
    features_version: str = "v4",
) -> pd.DataFrame:
    """Return timestamp/symbol-keyed liquidity features for the given symbols."""
    base = Path(data_dir) / "features"
    frames: list[pd.DataFrame] = []
    for symbol in symbols:
        safe = symbol.replace("^", "IDX_")
        path = base / f"{safe}_{frequency}_{features_version}.parquet"
        if not path.is_file():
            continue
        raw = pd.read_parquet(path, columns=_SOURCE_COLUMNS, engine="pyarrow")
        feats = liquidity_for_symbol(raw)
        feats["timestamp"] = raw["timestamp"].to_numpy()
        feats["symbol"] = symbol
        frames.append(feats[["timestamp", "symbol", *LIQUIDITY_FEATURE_COLUMNS]])
    if not frames:
        return pd.DataFrame(columns=["timestamp", "symbol", *LIQUIDITY_FEATURE_COLUMNS])
    combined = pd.concat(frames, ignore_index=True)
    return combined.sort_values(["timestamp", "symbol"], kind="stable").reset_index(
        drop=True
    )


def capacity_table(
    data_dir: Path | str,
    symbols: list[str],
    notionals_inr: tuple[float, ...] = (100_000, 500_000, 1_000_000),
    participation_pct: float = 0.05,
    lookback_bars: int = 252,
    frequency: str = "1d",
    features_version: str = "v4",
) -> list[dict]:
    """How many symbols can absorb each notional in ONE bar at the participation cap.

    Uses the trailing median bar volume (shares) as the tradable bar, which is a
    conservative single-bar view: larger orders must be split across bars.
    """
    base = Path(data_dir) / "features"
    rows = []
    for symbol in symbols:
        safe = symbol.replace("^", "IDX_")
        path = base / f"{safe}_{frequency}_{features_version}.parquet"
        if not path.is_file():
            continue
        raw = pd.read_parquet(path, columns=["close", "volume"], engine="pyarrow")
        tail = raw.tail(lookback_bars)
        median_volume = float(tail["volume"].median())
        price = float(tail["close"].iloc[-1])
        if median_volume <= 0 or price <= 0:
            continue
        entry = {"symbol": symbol, "price": price, "median_bar_volume": median_volume}
        for notional in notionals_inr:
            shares = notional / price
            cap_shares = participation_pct * median_volume
            entry[f"days_to_fill_{int(notional)}"] = (
                shares / cap_shares if cap_shares > 0 else float("inf")
            )
            entry[f"participation_{int(notional)}"] = shares / median_volume
        rows.append(entry)
    return rows
