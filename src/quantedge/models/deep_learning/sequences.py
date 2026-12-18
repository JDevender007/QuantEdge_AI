"""Sliding-window sequence dataset (Phase 6).

A sample for target bar t is feature rows [t-seq_len+1 .. t] of ONE symbol
(no cross-symbol windows), labelled with t's `direction_5`. Windows are
causal by construction. Imputation/scaling statistics are fitted on
train-split rows ONLY and applied to val/test (no scaler leakage).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from quantedge.labels.config import SplitConfig
from quantedge.models.dataset import load_panel


@dataclass
class SequenceData:
    X: dict[str, np.ndarray]  # split -> [n, seq_len, n_features] float32
    y: dict[str, np.ndarray]  # split -> encoded labels 0/1/2
    meta: dict[str, pd.DataFrame]  # split -> timestamp/symbol/target/next_log_ret
    feature_columns: list[str]
    seq_len: int
    target: str
    scaler_stats: dict


def _fit_scaler(panel: pd.DataFrame, feature_columns: list[str]) -> dict:
    train = panel[panel["split"] == "train"][feature_columns].astype(float)
    medians = train.median(numeric_only=True)
    medians = medians.fillna(0.0)
    filled = train.fillna(medians)
    means = filled.mean()
    stds = filled.std(ddof=0).replace(0, 1.0).fillna(1.0)
    return {
        "median": medians.to_dict(),
        "mean": means.to_dict(),
        "std": stds.to_dict(),
    }


def _transform(values: np.ndarray, feature_columns: list[str], stats: dict) -> np.ndarray:
    median = np.array([stats["median"][c] for c in feature_columns], dtype=np.float64)
    mean = np.array([stats["mean"][c] for c in feature_columns], dtype=np.float64)
    std = np.array([stats["std"][c] for c in feature_columns], dtype=np.float64)
    filled = np.where(np.isnan(values), median, values)
    scaled = (filled - mean) / std
    return np.clip(scaled, -10.0, 10.0).astype(np.float32)


def build_sequences_from_panel(
    panel: pd.DataFrame,
    feature_columns: list[str],
    seq_len: int = 20,
    target: str = "direction_5",
) -> SequenceData:
    if seq_len < 1:
        raise ValueError("seq_len must be >= 1")
    stats = _fit_scaler(panel, feature_columns)
    windows: dict[str, list[np.ndarray]] = {"train": [], "val": [], "test": []}
    labels: dict[str, list[int]] = {"train": [], "val": [], "test": []}
    metas: dict[str, list[dict]] = {"train": [], "val": [], "test": []}

    for symbol, group in panel.groupby("symbol", sort=False):
        g = group.sort_values("timestamp", kind="stable").reset_index(drop=True)
        values = g[feature_columns].to_numpy(dtype=float)
        for pos in range(seq_len - 1, len(g)):
            row = g.iloc[pos]
            split = str(row["split"])
            if split not in windows:
                continue  # dropped (purged/embargoed) targets are never trained/evaluated
            target_val = row[target]
            if pd.isna(target_val):
                continue
            window = values[pos - seq_len + 1 : pos + 1]
            windows[split].append(window)
            labels[split].append(int(target_val) + 1)
            metas[split].append(
                {
                    "timestamp": row["timestamp"],
                    "symbol": symbol,
                    "target": int(target_val),
                    "next_log_ret": float(row["next_log_ret"])
                    if "next_log_ret" in g.columns
                    else np.nan,
                }
            )

    x_out, y_out, meta_out = {}, {}, {}
    for split in ("train", "val", "test"):
        if windows[split]:
            stacked = np.stack(windows[split])
            x_out[split] = _transform(stacked, feature_columns, stats)
        else:
            x_out[split] = np.empty((0, seq_len, len(feature_columns)), dtype=np.float32)
        y_out[split] = np.array(labels[split], dtype=np.int64)
        meta_out[split] = pd.DataFrame(metas[split])
    return SequenceData(
        X=x_out,
        y=y_out,
        meta=meta_out,
        feature_columns=list(feature_columns),
        seq_len=seq_len,
        target=target,
        scaler_stats=stats,
    )


def build_sequences(
    data_dir,
    symbols: list[str],
    seq_len: int = 20,
    target: str = "direction_5",
    frequency: str = "1d",
    split_config: SplitConfig | None = None,
) -> SequenceData:
    panel, _ = load_panel(data_dir, symbols, frequency=frequency, split_config=split_config)
    from quantedge.features.feature_pipeline import FEATURE_REGISTRY
    from quantedge.fundamentals.features import FUNDAMENTAL_FEATURE_COLUMNS

    feature_columns = [s.name for s in FEATURE_REGISTRY if s.name in panel.columns]
    feature_columns += [c for c in FUNDAMENTAL_FEATURE_COLUMNS if c in panel.columns]
    return build_sequences_from_panel(panel, feature_columns, seq_len=seq_len, target=target)
