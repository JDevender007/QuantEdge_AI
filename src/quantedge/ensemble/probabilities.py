"""Base-model probability collection for val/test (Phase 8).

ML models are refit deterministically on train (same factory/defaults as
Phase 5). Deep models reuse the Phase 6 best-val checkpoints if present
(they were early-stopped on val loss, which is noted as a mild selection
bias); otherwise they are trained fresh. All probability tables are
aligned 1:1 on (timestamp, symbol) per split - misalignment raises.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from quantedge.core.exceptions import ModelError
from quantedge.core.logging import get_logger
from quantedge.labels.config import SplitConfig
from quantedge.models.classifiers import MODEL_NAMES, get_classifier, model_classes
from quantedge.models.dataset import build_experiment_data, xy

log = get_logger(__name__)
CLASSES_DECODED = [-1, 0, 1]


def _align_proba(proba: np.ndarray, encoded_classes: list[int]) -> np.ndarray:
    """Reorder encoded-class columns [0,1,2] into decoded order [-1,0,1]."""
    out = np.zeros((len(proba), 3))
    for j, enc in enumerate(encoded_classes):
        out[:, int(enc)] = proba[:, j]  # enc 0->-1 col0, 1->0 col1, 2->1 col2
    return out


def _ml_probabilities(data_dir, symbols, target, frequency, random_state=42):
    data = build_experiment_data(
        data_dir, symbols, target=target, frequency=frequency, split_config=SplitConfig()
    )
    tables: dict[str, dict[str, pd.DataFrame]] = {}
    for name in MODEL_NAMES:
        model = get_classifier(name, random_state=random_state)
        x_train, y_train = xy(data.splits["train"], data, target)
        model.fit(x_train, y_train)
        tables[name] = {}
        for split in ("val", "test"):
            frame = data.splits[split]
            x, _y = xy(frame, data, target)
            proba = _align_proba(model.predict_proba(x), model_classes(model))
            meta = frame[["timestamp", "symbol", target, "next_log_ret"]].copy()
            meta["y_true"] = frame[target].astype(int).to_numpy()
            for j, cls in enumerate(CLASSES_DECODED):
                meta[f"{name}_p_{cls}"] = proba[:, j]
            tables[name][split] = meta
    return tables


def _deep_checkpoint(project_root: Path, arch: str) -> Path | None:
    base = project_root / "models" / "deep"
    if not base.is_dir():
        return None
    candidates = sorted(base.glob(f"*/{arch}_s20/best.pt"))
    return candidates[-1] if candidates else None


def _deep_probabilities(project_root, data_dir, symbols, target, frequency, config):
    from quantedge.models.deep_learning.sequences import build_sequences
    from quantedge.models.deep_learning.training import (
        load_checkpoint_model,
        predict,
        train_deep_model,
    )

    data = build_sequences(
        data_dir,
        symbols,
        seq_len=20,
        target=target,
        frequency=frequency,
        split_config=SplitConfig(),
    )
    tables: dict[str, dict[str, pd.DataFrame]] = {}
    for arch in ("lstm", "gru", "tcn", "transformer"):
        ckpt = _deep_checkpoint(project_root, arch)
        if ckpt is None:
            log.warning("deep checkpoint missing for %s; training fresh (small)", arch)
            out_dir = project_root / "models" / "deep" / "ensemble_fallback" / f"{arch}_s20"
            result = train_deep_model(arch, data, config, out_dir)
            ckpt = Path(result["checkpoint_best"])
        model, _ck, device = load_checkpoint_model(ckpt, "cpu")
        tables[f"deep_{arch}"] = {}
        for split in ("val", "test"):
            _pred, proba = predict(model, data.X[split], device)
            meta = data.meta[split].copy()
            meta["y_true"] = meta["target"].astype(int)
            out_meta = meta[["timestamp", "symbol", "y_true", "next_log_ret"]].copy()
            for j, cls in enumerate(CLASSES_DECODED):
                out_meta[f"deep_{arch}_p_{cls}"] = proba[:, j]
            tables[f"deep_{arch}"][split] = out_meta
    return tables


def collect_probability_tables(
    project_root: Path,
    data_dir: Path | str,
    symbols: list[str],
    target: str = "direction_5",
    frequency: str = "1d",
    deep_config=None,
) -> dict[str, pd.DataFrame]:
    """Return {val,test} DataFrames with one probability triple per model."""
    ml_tables = _ml_probabilities(data_dir, symbols, target, frequency)
    if deep_config is None:
        from quantedge.models.deep_learning.config import DeepTrainingConfig

        deep_config = DeepTrainingConfig()
    deep_tables = _deep_probabilities(
        project_root, data_dir, symbols, target, frequency, deep_config
    )

    combined: dict[str, pd.DataFrame] = {}
    all_tables = {**ml_tables, **deep_tables}
    for split in ("val", "test"):
        merged: pd.DataFrame | None = None
        for name, per_split in all_tables.items():
            frame = per_split[split]
            prob_cols = [f"{name}_p_{c}" for c in CLASSES_DECODED]
            keys = ["timestamp", "symbol", "y_true", "next_log_ret"] + prob_cols
            piece = frame[keys]
            if merged is None:
                merged = piece.copy()
            else:
                merged = merged.merge(
                    piece,
                    on=["timestamp", "symbol"],
                    how="inner",
                    suffixes=("", "_dup"),
                    validate="one_to_one",
                )
                # y_true/next_log_ret duplicates from merge get suffixes; drop them
                for col in list(merged.columns):
                    if col.endswith("_dup"):
                        merged = merged.drop(columns=[col])
        if merged is None or len(merged) == 0:
            raise ModelError(f"probability alignment produced no rows for split {split}")
        combined[split] = merged.reset_index(drop=True)
    return combined


def model_names(table: pd.DataFrame) -> list[str]:
    names = []
    for col in table.columns:
        if col.endswith("_p_-1"):
            names.append(col[: -len("_p_-1")])
    return names


def proba_matrix(table: pd.DataFrame, name: str) -> np.ndarray:
    return table[[f"{name}_p_{c}" for c in CLASSES_DECODED]].to_numpy(dtype=float)
