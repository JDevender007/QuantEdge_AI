"""Market-context features for 2.0 Phase 3 (breadth, VIX, causal regime).

Every feature at timestamp t uses data up to and including t's close - the
same availability rule as the per-symbol feature registry - so it may only
predict strictly future outcomes. Regime labels come from the CAUSAL rule
(expanding-window thresholds fit on strictly prior sessions), never from the
production ``regime_rule`` column, whose thresholds are fit on the whole panel
and would leak future information into a model feature.

Read-only: loads bars/features, writes nothing.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from quantedge.data.storage import ParquetStore
from quantedge.regimes.causal import causal_rule_labels
from quantedge.regimes.detectors import REGIME_LABELS
from quantedge.regimes.inputs import build_regime_inputs

BREADTH_COLUMNS = ["mkt_breadth_50", "mkt_breadth_200", "mkt_breadth_50_chg_5d"]
VIX_COLUMNS = ["mkt_vix_close", "mkt_vix_chg_5d", "mkt_vix_rank_252"]
BENCH_COLUMNS = ["mkt_bench_trend_50", "mkt_bench_vol_20"]
REGIME_COLUMNS = [f"mkt_regime_{label}" for label in REGIME_LABELS]
MARKET_FEATURE_COLUMNS = BREADTH_COLUMNS + VIX_COLUMNS + BENCH_COLUMNS + REGIME_COLUMNS


def _feature_files(
    data_dir: Path, frequency: str, features_version: str
) -> list[Path]:
    return sorted((data_dir / "features").glob(f"*_{frequency}_{features_version}.parquet"))


def _breadth_series(
    data_dir: Path,
    config_dir: Path,
    frequency: str,
    features_version: str,
    ma_column: str,
) -> pd.Series:
    """Per-timestamp share of point-in-time members with close above ``ma_column``.

    Reads only timestamp/adj_close/ma columns from every available feature file,
    then applies the same PIT membership filter as the model panel.
    """
    frames: list[pd.DataFrame] = []
    skipped: list[str] = []
    for path in _feature_files(data_dir, frequency, features_version):
        try:
            df = pd.read_parquet(path, columns=["timestamp", "adj_close", ma_column])
        except (KeyError, ValueError, OSError):
            skipped.append(path.name)
            continue
        df["symbol"] = path.name.split(f"_{frequency}_")[0]
        frames.append(df)
    if skipped:
        print(f"breadth({ma_column}): skipped {len(skipped)} files lacking columns")
    if not frames:
        return pd.Series(dtype=float, name=ma_column)
    panel = pd.concat(frames, ignore_index=True)
    history = config_dir / "universe_history.csv"
    if history.is_file():
        from quantedge.data.universe_history import (
            filter_panel_point_in_time,
            load_membership_index,
        )

        panel = filter_panel_point_in_time(panel, load_membership_index(history))
    work = panel.dropna(subset=["adj_close", ma_column])
    above = (work["adj_close"] > work[ma_column]).astype(float)
    return above.groupby(work["timestamp"]).mean()


def compute_market_features(
    data_dir: Path | str,
    config_dir: Path | str,
    frequency: str = "1d",
    features_version: str = "v4",
    vol_lookback: int = 20,
) -> pd.DataFrame:
    """Return a timestamp-indexed frame with MARKET_FEATURE_COLUMNS (causal)."""
    base, cfg = Path(data_dir), Path(config_dir)
    store = ParquetStore(base)

    b50 = _breadth_series(base, cfg, frequency, features_version, "sma_50")
    b200 = _breadth_series(base, cfg, frequency, features_version, "sma_200")
    out = pd.DataFrame({"timestamp": sorted(set(b50.index) | set(b200.index))})
    out["mkt_breadth_50"] = out["timestamp"].map(b50)
    out["mkt_breadth_200"] = out["timestamp"].map(b200)
    out["mkt_breadth_50_chg_5d"] = out["mkt_breadth_50"] - out["mkt_breadth_50"].shift(5)

    bench = pd.read_parquet(store.processed_path("^NSEI", frequency), engine="pyarrow")
    vix_path = store.processed_path("^INDIAVIX", frequency)
    vix = pd.read_parquet(vix_path, engine="pyarrow") if vix_path.is_file() else None
    inputs = build_regime_inputs(bench, vix, vol_lookback=vol_lookback)
    inputs = inputs.sort_values("timestamp", kind="stable").reset_index(drop=True)

    market = pd.DataFrame({"timestamp": inputs["timestamp"]})
    market["mkt_bench_trend_50"] = inputs["trend_dist_sma50"].astype(float)
    market["mkt_bench_vol_20"] = inputs["realized_vol_20"].astype(float)
    market["mkt_vix_close"] = inputs["india_vix"].astype(float)
    market["mkt_vix_chg_5d"] = (
        market["mkt_vix_close"] / market["mkt_vix_close"].shift(5) - 1.0
    )
    vix_close = market["mkt_vix_close"]
    market["mkt_vix_rank_252"] = vix_close.rolling(252, min_periods=126).apply(
        lambda w: float((w <= w[-1]).mean()), raw=True
    )

    labels = causal_rule_labels(inputs)
    for label in REGIME_LABELS:
        market[f"mkt_regime_{label}"] = (labels == label).astype(float)

    merged = out.merge(market, on="timestamp", how="outer").sort_values("timestamp")
    merged = merged.drop_duplicates(subset="timestamp", keep="last").reset_index(drop=True)
    return merged[["timestamp", *MARKET_FEATURE_COLUMNS]]


def summarize_market_features(frame: pd.DataFrame) -> dict:
    """Coverage summary for the experiment register / report."""
    summary: dict = {"rows": int(len(frame)), "columns": {}}
    for col in MARKET_FEATURE_COLUMNS:
        s = frame[col]
        summary["columns"][col] = {
            "non_null": int(s.notna().sum()),
            "mean": None if s.notna().sum() == 0 else round(float(np.nanmean(s)), 6),
        }
    if len(frame):
        summary["start"] = str(frame["timestamp"].min())
        summary["end"] = str(frame["timestamp"].max())
    return summary
