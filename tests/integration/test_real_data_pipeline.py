"""2.0 S1 integration: the REAL dataset must load through the default
production path with healthy splits (guards the feature/label window
mismatch that silently emptied train/val on regenerated v1 files).

Skipped automatically when local research data is not present.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from quantedge.models.dataset import load_panel, resolve_panel_inputs
from quantedge.models.runner import run_experiment

DATA_DIR = Path(__file__).resolve().parents[2] / "data"

pytestmark = pytest.mark.skipif(
    not (DATA_DIR / "features").is_dir()
    or not list((DATA_DIR / "features").glob("*_1d_v4.parquet"))
    or not (DATA_DIR / "labels").is_dir(),
    reason="real research data not present (data/features, data/labels)",
)


def _available_symbols(limit: int = 2) -> list[str]:
    feats = sorted((DATA_DIR / "features").glob("*_1d_v4.parquet"))
    labels = {p.name for p in (DATA_DIR / "labels").glob("*_1d_v1.parquet")}
    out = []
    for p in feats:
        symbol = p.name.replace("_1d_v4.parquet", "")
        if symbol.startswith("IDX_"):
            continue
        if f"{symbol}_1d_v1.parquet" not in labels:
            continue
        out.append(symbol)
        if len(out) >= limit:
            break
    return out


def test_default_load_path_has_healthy_splits():
    """Default path (v4 features + PIT auto) must produce non-empty
    train/val/test, with feature/label windows aligned per symbol."""
    symbols = _available_symbols()
    panel, _ = load_panel(DATA_DIR, symbols, frequency="1d")
    assert len(panel) > 0
    counts = panel["split"].value_counts()
    for split in ("train", "val", "test"):
        assert counts.get(split, 0) > 0, f"empty {split} split: {counts.to_dict()}"

    # Window-alignment guard at the FILE level (PIT filtering truncates
    # groups post-hoc, so purge indices must be checked against the full
    # frames). max_label_end_idx is positional in the label file; the
    # broken v1 state had label-file indices up to ~4180 inside 1235-row
    # feature frames, which pushed every row past the train/val boundary.
    resolved = resolve_panel_inputs(DATA_DIR, symbols, frequency="1d")
    for symbol in resolved.symbols_effective:
        feat = pd.read_parquet(resolved.feature_files[symbol], columns=["timestamp"])
        lab = pd.read_parquet(
            resolved.label_files[symbol], columns=["timestamp", "max_label_end_idx"]
        )
        assert len(feat) == len(lab), (
            f"{symbol}: feature rows {len(feat)} != label rows {len(lab)} "
            "- feature/label window mismatch"
        )
        feat_ts = feat["timestamp"].sort_values().reset_index(drop=True)
        lab_ts = lab["timestamp"].sort_values().reset_index(drop=True)
        assert feat_ts.equals(lab_ts), f"{symbol}: feature/label timestamps differ"
        ends = lab["max_label_end_idx"].dropna()
        assert len(ends) > 0, f"{symbol}: no purge indices"
        assert ends.max() < len(lab), (
            f"{symbol}: label purge index {ends.max()} exceeds label frame "
            f"length {len(lab)} - feature/label window mismatch"
        )


def test_run_experiment_on_real_data_records_verifiable_provenance(tmp_path: Path):
    symbols = _available_symbols()
    assert symbols, "no symbol with both v4 features and v1 labels"
    project = tmp_path / "project"
    project.mkdir()
    summary = run_experiment(
        project_root=project,
        data_dir=DATA_DIR,
        symbols=symbols,
        model_names=["majority"],
        pit_index={},  # explicit symbol set keeps this test fast
    )
    meta = summary["experiment_meta"]
    assert meta["features_version"] == "v4"
    assert meta["label_version"] == "v1"
    assert meta["symbols_effective"] == symbols
    assert all(v > 0 for v in meta["split_rows"].values())
    # Input hashes re-verify against the files on disk.
    assert meta["input_files"], "no input manifest recorded"
    for entry in meta["input_files"]:
        path = Path(entry["path"])
        if not path.is_absolute():
            path = project / path
        assert path.is_file(), entry["path"]
        assert entry["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    # results.json carries the same provenance.
    payload = json.loads(Path(summary["results_path"]).read_text(encoding="utf-8"))
    assert payload["meta"]["features_version"] == "v4"
    assert payload["meta"]["input_files"] == meta["input_files"]
