"""End-to-end Phase 5 experiment runner: data -> train -> gate -> report."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from quantedge.core.logging import get_logger
from quantedge.labels.config import SplitConfig
from quantedge.models.classifiers import MODEL_NAMES
from quantedge.models.dataset import build_experiment_data
from quantedge.models.registry import (
    register_in_database,
    write_comparison,
    write_model_card,
    write_run_results,
    write_test_predictions,
)
from quantedge.models.training import predictions_frame, save_artifact, train_one

log = get_logger(__name__)


def hash_input_files(files: list[str], project_root: Path | None = None) -> list[dict]:
    """Content hashes for every dataset file a run actually read (2.0 S1).

    Lets later runs verify they are reproducing the same inputs instead
    of silently training on regenerated parquets.
    """
    manifest: list[dict] = []
    root = Path(project_root) if project_root else None
    for raw in files:
        path = Path(raw)
        digest = hashlib.sha256()
        size = 0
        with path.open("rb") as fh:
            while chunk := fh.read(1 << 20):
                digest.update(chunk)
                size += len(chunk)
        shown = str(path)
        if root:
            try:
                shown = str(path.resolve().relative_to(root.resolve()))
            except ValueError:
                shown = str(path.resolve())
        manifest.append({"path": shown, "bytes": size, "sha256": digest.hexdigest()})
    return manifest


def run_experiment(
    project_root: Path,
    data_dir: Path | str,
    symbols: list[str],
    model_names: list[str] | None = None,
    target: str = "direction_5",
    frequency: str = "1d",
    random_state: int = 42,
    cost_per_side: float = 0.001,
    min_profit_factor: float = 1.2,
    database_url: str | None = None,
    git_commit: str | None = None,
    features_version: str = "v4",
    labels_version: str = "v1",
    pit_index="auto",
    market_features: pd.DataFrame | None = None,
    symbol_features: pd.DataFrame | None = None,
    extra_feature_columns: list[str] | None = None,
) -> dict:
    names = model_names or list(MODEL_NAMES)
    unknown = [n for n in names if n not in MODEL_NAMES]
    if unknown:
        raise ValueError(f"Unknown models {unknown}; expected subset of {MODEL_NAMES}")

    split_cfg = SplitConfig()
    data = build_experiment_data(
        data_dir, symbols, target=target, frequency=frequency, split_config=split_cfg,
        features_version=features_version, labels_version=labels_version,
        pit_index=pit_index, market_features=market_features,
        symbol_features=symbol_features, extra_feature_columns=extra_feature_columns,
    )
    if not len(data.splits["train"]):
        raise ValueError(
            "Empty train split - feature/label window mismatch or no labeled rows; "
            f"features_version={features_version} labels_version={labels_version}"
        )
    # Hash inputs BEFORE training so the manifest reflects what was read.
    input_manifest = hash_input_files(data.input_files, project_root)
    # Majority val metrics are the gate reference (computed first, train-fit only).
    _, majority_result = train_one(
        "majority", data, target, random_state=random_state,
        cost_per_side=cost_per_side, majority_val_metrics=None,
        min_profit_factor=min_profit_factor,
    )
    majority_val = majority_result["splits"]["val"]["classification"]

    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    models_dir = project_root / "models"
    results: list[dict] = []
    artifacts: dict[str, dict] = {}
    test_predictions: dict[str, pd.DataFrame] = {}

    ordered = (["majority"] if "majority" in names else []) + [n for n in names if n != "majority"]
    for name in ordered:
        if name == "majority":
            # reuse the reference fit's metrics; still need the fitted model+artifact
            model, result = train_one(
                name, data, target, random_state=random_state, cost_per_side=cost_per_side,
                majority_val_metrics=None, min_profit_factor=min_profit_factor,
            )
        else:
            model, result = train_one(
                name, data, target, random_state=random_state, cost_per_side=cost_per_side,
                majority_val_metrics=majority_val, min_profit_factor=min_profit_factor,
            )
        artifact = save_artifact(model, name, target, models_dir, run_id)
        artifacts[name] = artifact
        results.append(result)
        # rebuild test meta for predictions file
        from quantedge.models.training import _evaluate_split  # local: internal helper reuse

        _, _, meta = _evaluate_split(model, data.splits["test"], data, target, cost_per_side)
        test_predictions[name] = predictions_frame(meta, target)

    experiment_meta = {
        "target": target,
        "symbols": symbols,
        "frequency": frequency,
        # True provenance (2.0 S1/F1 fix): the versions actually loaded,
        # the effective symbol set after PIT resolution, and content
        # hashes of every input file read. Older runs recorded a
        # hardcoded "v1" here regardless of what was loaded.
        "features_version": data.features_version,
        "label_version": data.labels_version,
        "symbols_effective": data.symbols_effective,
        "pit_mode": data.pit_mode,
        "split_config": split_cfg.model_dump(),
        "input_files": input_manifest,
        "market_features_merged": market_features is not None,
        "symbol_features_merged": symbol_features is not None,
        "market_feature_columns": list(extra_feature_columns or []),
        "random_state": random_state,
        "cost_per_side_pct": cost_per_side,
        "panel_rows": data.panel_rows,
        "split_rows": {k: int(len(v)) for k, v in data.splits.items()},
        "feature_availability_train": data.feature_availability_train,
        "n_features": len(data.feature_columns),
        "feature_columns": data.feature_columns,
        "git_commit": git_commit,
        "started_at": datetime.now(UTC).isoformat(),
    }
    results_path = write_run_results(run_id, results, artifacts, experiment_meta, project_root)
    for name, frame in test_predictions.items():
        write_test_predictions(run_id, name, frame, project_root)
    cards = []
    for result in results:
        cards.append(
            str(write_model_card(result, artifacts[result["model"]], experiment_meta, project_root))
        )
    comparison_path = None
    if len(names) > 1 or names == MODEL_NAMES:
        comparison_path = str(write_comparison(results, project_root))

    db_summary = None
    if database_url:
        db_summary = register_in_database(
            database_url, run_id, results, artifacts, experiment_meta, git_commit
        )

    return {
        "run_id": run_id,
        "results_path": str(results_path),
        "comparison_path": comparison_path,
        "model_cards": cards,
        "artifacts": artifacts,
        "database": db_summary,
        "results": results,
        "experiment_meta": experiment_meta,
    }
