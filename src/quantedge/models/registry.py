"""Experiment records + model registry writes (Phase 5).

Local equivalent of an MLflow-style tracker: immutable JSON result files
under experiments/results/<run_id>/ plus rows in the SQLAlchemy
`experiments`/`models` tables when a database URL is supplied.
Registry stages: experimental -> paper_approved (gate) | rejected_baseline.
No artifact is ever marked live/approved on test metrics.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd


def find_run_for_artifact(project_root: Path, artifact: Path | str) -> dict | None:
    """Locate the experiment run that produced a model artifact (2.0 S1).

    Match order: sha256 content hash against the recorded artifact hash
    (strongest), then the run id embedded in the default artifact
    filename. Returns {run_id, meta, artifact_sha256, match} where match
    is "sha256", "filename" (hash mismatch - artifact modified), or
    None when no run references this artifact.
    """
    artifact = Path(artifact)
    results_dir = Path(project_root) / "experiments" / "results"
    if not results_dir.is_dir() or not artifact.is_file():
        return None
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()

    def load(run_id: str) -> dict | None:
        path = results_dir / run_id / "results.json"
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def artifacts_of(payload: dict) -> list[dict]:
        arts = payload.get("artifacts") or {}
        return [a for a in arts.values() if isinstance(a, dict)]

    # Fast path: run id embedded in "<model>_<target>_<run_id>.joblib".
    embedded = re.search(r"_(\d{8}T\d{6})\.joblib$", artifact.name)
    if embedded:
        payload = load(embedded.group(1))
        if payload is not None:
            for a in artifacts_of(payload):
                if a.get("artifact_sha256") == digest:
                    return {
                        "run_id": embedded.group(1),
                        "meta": payload.get("meta") or {},
                        "artifact_sha256": digest,
                        "match": "sha256",
                    }
            # Filename says this run, hash differs: artifact was modified.
            return {
                "run_id": embedded.group(1),
                "meta": payload.get("meta") or {},
                "artifact_sha256": digest,
                "match": "filename",
            }
    # Full scan: artifact copied/renamed (or written by older naming).
    for run_dir in sorted(results_dir.iterdir(), key=lambda p: p.name, reverse=True):
        if not (run_dir / "results.json").is_file():
            continue
        payload = load(run_dir.name)
        if payload is None:
            continue
        for a in artifacts_of(payload):
            if a.get("artifact_sha256") == digest:
                return {
                    "run_id": run_dir.name,
                    "meta": payload.get("meta") or {},
                    "artifact_sha256": digest,
                    "match": "sha256",
                }
    return None


def write_run_results(
    run_id: str,
    results: list[dict],
    artifacts: dict[str, dict],
    experiment_meta: dict,
    project_root: Path,
) -> Path:
    out_dir = project_root / "experiments" / "results" / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "run_id": run_id,
        "created_at": datetime.now(UTC).isoformat(),
        "meta": experiment_meta,
        "artifacts": artifacts,
        "results": results,
    }
    path = out_dir / "results.json"
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return path


def write_test_predictions(
    run_id: str, model_name: str, frame: pd.DataFrame, project_root: Path
) -> Path:
    out_dir = project_root / "experiments" / "results" / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{model_name}_test_predictions.parquet"
    frame.to_parquet(path, engine="pyarrow", index=False)
    return path


def write_model_card(
    result: dict, artifact: dict, experiment_meta: dict, project_root: Path
) -> Path:
    model = result["model"]
    out_dir = project_root / "reports" / "model_evaluation"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{model}_card.md"
    splits = result["splits"]
    lines = [
        f"# Model Card — {model} ({result['target']})",
        "",
        f"- **Stage:** "
        f"{'paper_approved' if result['gate']['approved_for_paper'] else 'experimental'}"
        f" (gate reasons: {result['gate']['reasons']})",
        f"- **Artifact:** `{artifact.get('artifact_path', 'n/a')}` "
        f"sha256 `{artifact.get('artifact_sha256', 'n/a')[:16]}…`",
        f"- **Train/val/test rows:** {result['n_train']}/{result['n_val']}/{result['n_test']} "
        "(chronological per symbol, purged+embargoed)",
        f"- **Symbols:** {', '.join(experiment_meta.get('symbols', []))}",
        f"- **Feature version:** {experiment_meta.get('features_version')} "
        f"| **Labels:** {experiment_meta.get('label_version')}",
        "",
        "## Metrics (test is reported, never used for selection/approval)",
        "",
        "| Split | Accuracy | Balanced acc | Macro F1 | Log loss | "
        "Sim net return | Sim profit factor |",
        "|---|---|---|---|---|---|---|",
    ]
    for split in ("train", "val", "test"):
        m = splits[split]["classification"]
        s = splits[split]["simulation"]
        ll = "n/a" if m.get("log_loss") is None else f"{m['log_loss']:.4f}"
        lines.append(
            f"| {split} | {m['accuracy']:.4f} | {m['balanced_accuracy']:.4f} | {m['macro_f1']:.4f} "
            f"| {ll} | {s['total_net_return_pct']:.4f} | {s['profit_factor_daily']} |"
        )
    lines += [
        "",
        "## Limitations",
        "",
        "- Tiny dataset (247 bars/symbol, 1y daily): estimates are noisy; "
        "treat all results as exploratory.",
        "- `close` labels are unadjusted close-to-close; costs are a 0.1%/side proxy, "
        "not a broker schedule.",
        "- Features use train-fitted median imputation; all-NaN-in-train features "
        "(e.g. sma_200) are dropped by the imputer for this split.",
        "- Simulation is a daily-rebalance proxy, not the Phase 10 event-driven backtester.",
        "- A high score here is NOT evidence of future profitability.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def write_comparison(results: list[dict], project_root: Path) -> Path:
    out_dir = project_root / "reports" / "model_evaluation"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "comparison.md"
    lines = [
        "# Phase 5 Model Comparison — direction_5 (pooled equities)",
        "",
        "Selection/gate metrics use **validation**; test is untouched reporting.",
        "",
        "| Model | Val bal-acc | Val sim net | Val PF | Test acc | Test bal-acc | "
        "Test macro-F1 | Test sim net | Test PF | Approved |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    ranked = sorted(
        results,
        key=lambda x: x["splits"]["val"]["classification"]["balanced_accuracy"],
        reverse=True,
    )
    for r in ranked:
        v, t = r["splits"]["val"], r["splits"]["test"]
        lines.append(
            f"| {r['model']} | {v['classification']['balanced_accuracy']:.4f} "
            f"| {v['simulation']['total_net_return_pct']:.4f} "
            f"| {v['simulation']['profit_factor_daily']} | {t['classification']['accuracy']:.4f} "
            f"| {t['classification']['balanced_accuracy']:.4f} "
            f"| {t['classification']['macro_f1']:.4f} "
            f"| {t['simulation']['total_net_return_pct']:.4f} "
            f"| {t['simulation']['profit_factor_daily']} "
            f"| {r['gate']['approved_for_paper']} |"
        )
    lines += [
        "",
        "Baselines: `majority` (train prior) and `neutral` (always flat). "
        "Simulation: position from predicted direction earns next-bar return, "
        "0.1%/side cost on changes.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def register_in_database(
    database_url: str,
    run_id: str,
    results: list[dict],
    artifacts: dict[str, dict],
    experiment_meta: dict,
    git_commit: str | None,
) -> dict:
    import sqlalchemy as sa

    from quantedge.db.models import ExperimentRow, ModelRow
    from quantedge.db.session import get_engine, init_db, session_factory

    engine = get_engine(database_url)
    init_db(engine)
    session = session_factory(engine)()
    try:
        session.add(ExperimentRow(
            name=f"phase5_{run_id}",
            git_commit=git_commit,
            random_seed=int(experiment_meta.get("random_state", 42)),
            config=dict(experiment_meta),
            status="completed",
        ))
        registered = 0
        for r in results:
            stage = "paper_approved" if r["gate"]["approved_for_paper"] else "experimental"
            name = f"{r['model']}_{r['target']}"
            existing = session.scalar(
                sa.select(ModelRow).where(ModelRow.name == name, ModelRow.version == run_id)
            )
            if existing is None:
                session.add(ModelRow(
                    name=name, version=run_id, stage=stage,
                    artifact_path=artifacts.get(r["model"], {}).get("artifact_path"),
                ))
                registered += 1
        session.commit()
        return {"registered_models": registered, "experiment": f"phase5_{run_id}"}
    finally:
        session.close()
        engine.dispose()
