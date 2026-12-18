"""Experiment dataset assembly (Phase 5).

Panel = pooled equities (benchmark excluded as a tradable symbol; it is
already inside market features). Splits are assigned per symbol positionally
using Phase 4 purging on max_label_end_idx, so every train timestamp
precedes val/test for every symbol. Rows with NaN target are excluded
from fitting/evaluation (split assignment happens BEFORE that drop).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from quantedge.features.feature_pipeline import FEATURE_REGISTRY
from quantedge.labels.config import SplitConfig
from quantedge.labels.pipeline import attach_labels
from quantedge.labels.splits import assign_split_column

META_COLUMNS = ["timestamp", "symbol"]


@dataclass
class ExperimentData:
    feature_columns: list[str]
    splits: dict[str, pd.DataFrame]  # split name -> panel rows (target valid)
    feature_availability_train: dict[str, float]
    panel_rows: int
    target: str
    # Provenance (2.0 S1): what was ACTUALLY loaded, for honest run metadata.
    features_version: str = "v4"
    labels_version: str = "v1"
    symbols_effective: list[str] = field(default_factory=list)
    pit_mode: str = "disabled"  # auto | explicit | disabled
    input_files: list[str] = field(default_factory=list)


@dataclass
class PanelInputs:
    """Resolved input files for a panel load (2.0 S1)."""

    symbols_effective: list[str]
    feature_files: dict[str, Path]
    label_files: dict[str, Path]
    fundamentals_files: dict[str, Path]
    pit_mode: str  # auto | explicit | disabled

    @property
    def all_files(self) -> list[Path]:
        files: list[Path] = []
        for symbol in self.symbols_effective:
            files.append(self.feature_files[symbol])
            files.append(self.label_files[symbol])
            if symbol in self.fundamentals_files:
                files.append(self.fundamentals_files[symbol])
        return files


def resolve_panel_inputs(
    data_dir: Path | str,
    symbols: list[str],
    frequency: str = "1d",
    features_version: str = "v4",
    labels_version: str = "v1",
    pit_index="auto",
) -> PanelInputs:
    """Resolve which feature/label files a load_panel call would read.

    Mirrors load_panel's symbol resolution exactly (PIT auto/explicit
    index, availability filtering) so run metadata records the real
    inputs instead of the requested symbol list.
    """
    base = Path(data_dir)
    index = None
    effective_symbols = list(symbols)
    pit_mode = "disabled"
    if pit_index == "auto":
        pit_mode = "auto"
        cand = base.parent / "config" / "universe_history.csv"
        if cand.is_file():
            from quantedge.data.universe_history import load_membership_index

            index = load_membership_index(cand)
    elif isinstance(pit_index, dict) and pit_index:
        pit_mode = "explicit"
        index = pit_index
    if index:
        available = []
        for s in sorted(index):
            safe = s.replace("^", "IDX_")
            feat_path = base / "features" / f"{safe}_{frequency}_{features_version}.parquet"
            label_path = base / "labels" / f"{safe}_{frequency}_{labels_version}.parquet"
            if feat_path.is_file() and label_path.is_file():
                available.append(s)
        if available:
            effective_symbols = available
    feature_files: dict[str, Path] = {}
    label_files: dict[str, Path] = {}
    fundamentals_files: dict[str, Path] = {}
    for symbol in effective_symbols:
        safe = symbol.replace("^", "IDX_")
        feature_files[symbol] = base / "features" / f"{safe}_{frequency}_{features_version}.parquet"
        label_files[symbol] = base / "labels" / f"{safe}_{frequency}_{labels_version}.parquet"
        fund_path = base / "features" / f"{safe}_{frequency}_fundamentals_v1.parquet"
        if fund_path.is_file():
            fundamentals_files[symbol] = fund_path
    return PanelInputs(
        symbols_effective=effective_symbols,
        feature_files=feature_files,
        label_files=label_files,
        fundamentals_files=fundamentals_files,
        pit_mode=pit_mode,
    )


def load_panel(
    data_dir: Path | str,
    symbols: list[str],
    frequency: str = "1d",
    features_version: str = "v4",
    labels_version: str = "v1",
    split_config: SplitConfig | None = None,
    pit_index="auto",
    inputs_out: dict | None = None,
    market_features: pd.DataFrame | None = None,
    symbol_features: pd.DataFrame | None = None,
    extra_feature_columns: list[str] | None = None,
) -> tuple[pd.DataFrame, dict[str, float]]:
    """Load pooled panel. With pit_index="auto" (default), if
    <data_dir>/../config/universe_history.csv exists, the panel is
    restricted to point-in-time membership rows and the symbol set
    expands to all ever-member symbols with local feature/label files.
    Pass pit_index={} to disable, or an explicit index dict.
    When given, inputs_out is filled with provenance keys
    (symbols_effective, pit_mode, input_files) for run metadata."""
    base = Path(data_dir)
    resolved = resolve_panel_inputs(
        data_dir, symbols, frequency=frequency,
        features_version=features_version, labels_version=labels_version,
        pit_index=pit_index,
    )
    # PIT membership index is applied post-concat (filter, not resolution).
    index = None
    if resolved.pit_mode == "auto":
        cand = base.parent / "config" / "universe_history.csv"
        if cand.is_file():
            from quantedge.data.universe_history import load_membership_index

            index = load_membership_index(cand)
    elif resolved.pit_mode == "explicit":
        index = pit_index
    frames: list[pd.DataFrame] = []
    for symbol in resolved.symbols_effective:
        features = pd.read_parquet(resolved.feature_files[symbol], engine="pyarrow")
        labels = pd.read_parquet(resolved.label_files[symbol], engine="pyarrow")
        merged = attach_labels(features, labels)
        # Point-in-time fundamentals features (separate files) when present.
        if symbol in resolved.fundamentals_files:
            fund = pd.read_parquet(resolved.fundamentals_files[symbol], engine="pyarrow")
            merged = merged.merge(
                fund, on=["timestamp", "symbol"], how="left", validate="one_to_one"
            )
        merged = merged.sort_values("timestamp", kind="stable").reset_index(drop=True)
        # Evaluation-only next-bar return (never a feature): return earned
        # by a position decided at t over the next bar.
        close = merged["close"].astype(float)
        merged["next_log_ret"] = np.log(close.shift(-1) / close)
        ends = merged["max_label_end_idx"].to_numpy(dtype=float)
        sc = split_config or SplitConfig()
        merged["split"] = assign_split_column(
            len(merged), ends, sc.train_frac, sc.val_frac, sc.embargo_bars
        ).to_numpy()
        frames.append(merged)
    panel = pd.concat(frames, ignore_index=True)
    if index:
        from quantedge.data.universe_history import filter_panel_point_in_time

        panel = filter_panel_point_in_time(panel, index)
    if market_features is not None:
        # Market-context columns (breadth/VIX/regime) are timestamp-level and
        # causal; merging after the PIT filter cannot change the row set.
        market = market_features.drop_duplicates(subset="timestamp", keep="last")
        panel = panel.merge(market, on="timestamp", how="left", validate="many_to_one")
    if symbol_features is not None:
        # Symbol-level derived features (e.g. liquidity) keyed by timestamp+symbol.
        extra = symbol_features.drop_duplicates(subset=["timestamp", "symbol"], keep="last")
        panel = panel.merge(
            extra, on=["timestamp", "symbol"], how="left", validate="many_to_one"
        )
    if inputs_out is not None:
        inputs_out.update(
            symbols_effective=list(resolved.symbols_effective),
            pit_mode=resolved.pit_mode,
            pit_filter_applied=bool(index),
            input_files=[str(p) for p in resolved.all_files],
        )
    feature_columns = [s.name for s in FEATURE_REGISTRY if s.name in panel.columns]
    train = panel[panel["split"] == "train"]
    availability = {
        c: float(train[c].notna().mean()) if len(train) else 0.0 for c in feature_columns
    }
    return panel, availability


def prepare_splits(
    panel: pd.DataFrame, target: str, feature_columns: list[str]
) -> ExperimentData:
    train_all = panel[panel["split"] == "train"]
    availability = {
        c: float(train_all[c].notna().mean()) if len(train_all) else 0.0
        for c in feature_columns
    }
    splits: dict[str, pd.DataFrame] = {}
    for name in ("train", "val", "test"):
        rows = panel[(panel["split"] == name) & panel[target].notna()].copy()
        splits[name] = rows.reset_index(drop=True)
    return ExperimentData(
        feature_columns=feature_columns,
        splits=splits,
        feature_availability_train=availability,
        panel_rows=int(len(panel)),
        target=target,
    )


def build_experiment_data(
    data_dir: Path | str,
    symbols: list[str],
    target: str = "direction_5",
    frequency: str = "1d",
    split_config: SplitConfig | None = None,
    features_version: str = "v4",
    labels_version: str = "v1",
    pit_index="auto",
    market_features: pd.DataFrame | None = None,
    symbol_features: pd.DataFrame | None = None,
    extra_feature_columns: list[str] | None = None,
) -> ExperimentData:
    inputs_out: dict = {}
    panel, _ = load_panel(
        data_dir, symbols, frequency=frequency, split_config=split_config,
        features_version=features_version, labels_version=labels_version,
        pit_index=pit_index, inputs_out=inputs_out,
        market_features=market_features, symbol_features=symbol_features,
        extra_feature_columns=extra_feature_columns,
    )
    feature_columns = [s.name for s in FEATURE_REGISTRY if s.name in panel.columns]
    from quantedge.fundamentals.features import FUNDAMENTAL_FEATURE_COLUMNS

    feature_columns += [c for c in FUNDAMENTAL_FEATURE_COLUMNS if c in panel.columns]
    feature_columns += [c for c in (extra_feature_columns or []) if c in panel.columns]
    data = prepare_splits(panel, target, feature_columns)
    data.features_version = features_version
    data.labels_version = labels_version
    data.symbols_effective = list(inputs_out.get("symbols_effective", []))
    data.pit_mode = str(inputs_out.get("pit_mode", "disabled"))
    data.input_files = list(inputs_out.get("input_files", []))
    return data


def xy(frame: pd.DataFrame, data: ExperimentData, target: str) -> tuple[pd.DataFrame, np.ndarray]:
    """X (features) and encoded y (direction -1/0/1 -> 0/1/2) for a split."""
    x = frame[data.feature_columns]
    y_decoded = frame[target].astype(int).to_numpy()
    return x, (y_decoded + 1)


def decode(y_enc: np.ndarray) -> np.ndarray:
    return np.asarray(y_enc) - 1
