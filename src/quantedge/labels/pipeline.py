"""Label pipeline: generate -> validate -> save versioned Parquet (Phase 4)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from quantedge.core.exceptions import DataQualityError
from quantedge.labels.config import LabelConfig
from quantedge.labels.generation import generate_labels
from quantedge.labels.splits import assign_split_column, chronological_split
from quantedge.labels.validation import validate_labels


def attach_labels(features: pd.DataFrame, labels: pd.DataFrame) -> pd.DataFrame:
    """Join labels onto a feature frame 1:1 on (timestamp, symbol).

    Raises DataQualityError on any misalignment instead of silently
    mislabelling rows. Features at t + labels at t is the only legal join.
    """
    keys = ["timestamp", "symbol"]
    for df, name in ((features, "features"), (labels, "labels")):
        if df["timestamp"].duplicated().any():
            raise DataQualityError(f"{name} frame has duplicate timestamps")
    merged = features.merge(
        labels, on=keys, how="left", validate="one_to_one", suffixes=("", "_label")
    )
    missing = (
        merged["entry_close"].isna()
        if "entry_close" in merged
        else pd.Series(True, index=merged.index)
    )
    if missing.any():
        raise DataQualityError(f"{int(missing.sum())} feature rows have no matching label row")
    return merged


def generate_and_save(
    bars: pd.DataFrame,
    data_dir: Path | str,
    config: LabelConfig,
    built_at: datetime | None = None,
) -> dict:
    """Generate, validate, and save labels for one symbol. Returns summary."""
    labels = generate_labels(bars, config)
    report = validate_labels(bars, labels, config)
    if report["status"] != "pass":
        raise DataQualityError(
            f"label validation failed for {report['symbol']}: {report['critical_reasons']}"
        )

    symbol = str(labels["symbol"].iloc[0])
    frequency = str(labels["data_frequency"].iloc[0])
    safe = symbol.replace("^", "IDX_")
    out_dir = Path(data_dir) / "labels"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{safe}_{frequency}_{config.version}.parquet"
    labels.to_parquet(path, engine="pyarrow", index=False)

    # NaN ends (tail rows with no complete label) compare False against any
    # boundary, so chronological_split purges them from train/val naturally.
    ends_filled = labels["max_label_end_idx"].to_numpy(dtype=float)
    parts = chronological_split(
        len(labels),
        ends_filled,
        train_frac=config.split.train_frac,
        val_frac=config.split.val_frac,
        embargo_bars=config.split.embargo_bars,
    )
    split_labels = assign_split_column(
        len(labels),
        ends_filled,
        train_frac=config.split.train_frac,
        val_frac=config.split.val_frac,
        embargo_bars=config.split.embargo_bars,
    )
    meta = {
        "symbol": symbol,
        "data_frequency": frequency,
        "label_version": config.version,
        "rows": int(len(labels)),
        "columns": list(labels.columns),
        "first_timestamp": str(labels["timestamp"].min()),
        "last_timestamp": str(labels["timestamp"].max()),
        "built_at": (built_at or datetime.now(UTC)).astimezone(UTC).isoformat(),
        "config": config.model_dump(),
        "validation": report,
        "split_counts": {k: int(v) for k, v in split_labels.value_counts().items()},
        "split_boundaries": [int(b) for b in parts["boundaries"]],
        "entry_convention": "close_t (close-to-close); see labels/generation.py",
    }
    meta_path = path.with_suffix(".meta.json")
    meta_path.write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")
    return {
        "symbol": symbol,
        "rows": int(len(labels)),
        "path": str(path),
        "meta_path": str(meta_path),
        "validation_status": report["status"],
        "direction_distribution": report["direction_distribution"],
        "barrier_distribution": report["barrier_distribution"],
        "split_counts": meta["split_counts"],
    }
