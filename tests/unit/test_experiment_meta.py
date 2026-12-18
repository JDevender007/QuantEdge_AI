"""2.0 S1: experiment provenance - true version recording, input hashes,
run->artifact lookup. Synthetic data only (fast, hermetic)."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from quantedge.data.cleaning import bars_to_frame
from quantedge.data.schemas import Bar
from quantedge.data.storage import ParquetStore
from quantedge.features.feature_pipeline import build_features, save_feature_dataset
from quantedge.labels.config import LabelConfig
from quantedge.labels.pipeline import generate_and_save
from quantedge.models.dataset import build_experiment_data
from quantedge.models.registry import find_run_for_artifact
from quantedge.models.runner import hash_input_files, run_experiment


def _bars(n=360, symbol="TEST"):
    rows = []
    for i in range(n):
        close = 100.0 * np.exp(0.002 * i + 0.03 * np.sin(i / 9.0))
        rows.append(
            Bar(
                timestamp=(datetime(2024, 1, 1, tzinfo=UTC) + timedelta(days=i)),
                exchange="NSE",
                symbol=symbol,
                open=float(close),
                high=float(close * 1.01),
                low=float(close * 0.99),
                close=float(close),
                adj_close=float(close),
                volume=50_000 + i,
                data_source="fixture",
                data_frequency="1d",
                ingestion_timestamp=datetime(2025, 1, 1, tzinfo=UTC),
            )
        )
    return rows


@pytest.fixture()
def data_dir(tmp_path: Path) -> Path:
    frame = bars_to_frame(_bars())
    store = ParquetStore(tmp_path)
    store.save_processed(frame, "TEST", "1d", "fixture", datetime(2025, 1, 1, tzinfo=UTC))
    features = build_features(frame, benchmark=None, frequency="1d")
    save_feature_dataset(features, "TEST", "1d", tmp_path, version="v4")
    generate_and_save(frame, tmp_path, LabelConfig())
    return tmp_path


def test_build_experiment_data_records_true_versions_and_inputs(data_dir: Path):
    data = build_experiment_data(
        data_dir, ["TEST"], features_version="v4", labels_version="v1", pit_index={}
    )
    assert data.features_version == "v4"
    assert data.labels_version == "v1"
    assert data.symbols_effective == ["TEST"]
    assert data.pit_mode == "disabled"
    assert len(data.input_files) == 2  # feature + label file
    for p in data.input_files:
        assert Path(p).is_file()
    # F2-class regression guard: with aligned windows, the purge index must
    # stay inside the frame (the broken v1 state had ends > frame length).
    train = data.splits["train"]
    assert len(train) > 0 and len(data.splits["val"]) > 0 and len(data.splits["test"]) > 0


def test_hash_input_files_matches_direct_sha256(data_dir: Path):
    data = build_experiment_data(data_dir, ["TEST"], pit_index={})
    manifest = hash_input_files(data.input_files, data_dir)
    assert len(manifest) == 2
    for entry in manifest:
        raw = (data_dir / entry["path"]).read_bytes()
        assert entry["sha256"] == hashlib.sha256(raw).hexdigest()
        assert entry["bytes"] == len(raw)


def test_run_experiment_meta_records_true_provenance(data_dir: Path, tmp_path: Path):
    project = tmp_path / "project"
    project.mkdir()
    summary = run_experiment(
        project_root=project,
        data_dir=data_dir,
        symbols=["TEST"],
        model_names=["majority"],
        features_version="v4",
        labels_version="v1",
        pit_index={},
        git_commit="deadbeef",
    )
    meta = summary["experiment_meta"]
    # F1 regression: recorded version must equal the loaded version.
    assert meta["features_version"] == "v4"
    assert meta["label_version"] == "v1"
    assert meta["n_features"] == len(meta["feature_columns"])
    assert meta["n_features"] > 0
    assert meta["symbols_effective"] == ["TEST"]
    assert meta["pit_mode"] == "disabled"
    assert meta["split_config"] == {"train_frac": 0.6, "val_frac": 0.2, "embargo_bars": 5}
    assert meta["git_commit"] == "deadbeef"
    # Input manifest: real files, hashes verify, all splits non-empty.
    assert len(meta["input_files"]) == 2
    for entry in meta["input_files"]:
        path = project / entry["path"]
        assert path.is_file()
        assert entry["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert all(v > 0 for v in meta["split_rows"].values())
    results_path = Path(summary["results_path"])
    assert results_path.is_file()
    payload = json.loads(results_path.read_text(encoding="utf-8"))
    assert payload["meta"]["features_version"] == "v4"


def test_find_run_for_artifact_sha256_and_tamper(data_dir: Path, tmp_path: Path):
    project = tmp_path / "project"
    project.mkdir()
    summary = run_experiment(
        project_root=project,
        data_dir=data_dir,
        symbols=["TEST"],
        model_names=["majority"],
        pit_index={},
    )
    artifact_path = Path(summary["artifacts"]["majority"]["artifact_path"])

    found = find_run_for_artifact(project, artifact_path)
    assert found is not None
    assert found["run_id"] == summary["run_id"]
    assert found["match"] == "sha256"
    assert found["meta"]["features_version"] == "v4"

    # Tampered artifact: filename still maps to the run, hash does not.
    with artifact_path.open("ab") as fh:
        fh.write(b"\x00tampered")
    found2 = find_run_for_artifact(project, artifact_path)
    assert found2 is not None
    assert found2["run_id"] == summary["run_id"]
    assert found2["match"] == "filename"

    # Unknown artifact: no run references it.
    unknown = project / "models" / "logistic_regression_direction_5_20990101T000000.joblib"
    unknown.parent.mkdir(exist_ok=True)
    unknown.write_bytes(b"not a real artifact")
    assert find_run_for_artifact(project, unknown) is None
