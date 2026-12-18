"""Deep-learning experiment runner (Phase 6): trains the requested
architectures at the configured sequence length, plus an LSTM
sequence-length sweep, evaluates against Phase 5 baselines, exports
TorchScript artifacts, and writes reports. Test metrics are reporting
only; the approval gate (Phase 5 rules, validation-based) is applied
unchanged and defaults to experimental.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from quantedge.core.logging import get_logger
from quantedge.labels.config import SplitConfig
from quantedge.models.deep_learning.config import DeepTrainingConfig
from quantedge.models.deep_learning.device import device_info
from quantedge.models.deep_learning.models import MODEL_NAMES_DEEP
from quantedge.models.deep_learning.sequences import build_sequences
from quantedge.models.deep_learning.training import (
    export_torchscript,
    load_checkpoint_model,
    train_deep_model,
)
from quantedge.models.training import approval_gate

log = get_logger(__name__)


def _latest_phase5(project_root: Path) -> dict | None:
    results_dir = project_root / "experiments" / "results"
    candidates = sorted(results_dir.glob("*/results.json")) if results_dir.is_dir() else []
    for path in reversed(candidates):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if any(r.get("model") == "majority" for r in payload.get("results", [])):
            return payload
    return None


def _phase5_majority_val(payload: dict | None) -> dict | None:
    if not payload:
        return None
    for r in payload["results"]:
        if r["model"] == "majority":
            return r["splits"]["val"]["classification"], r["splits"]["val"]["simulation"]
    return None


def run_deep_experiment(
    project_root: Path,
    data_dir: Path | str,
    symbols: list[str],
    model_names: list[str] | None = None,
    config: DeepTrainingConfig | None = None,
    seq_sweep: tuple[int, ...] = (40, 60),
    cost_per_side: float = 0.001,
    target: str = "direction_5",
    frequency: str = "1d",
) -> dict:
    config = config or DeepTrainingConfig()
    names = model_names or list(MODEL_NAMES_DEEP)
    unknown = [n for n in names if n not in MODEL_NAMES_DEEP]
    if unknown:
        raise ValueError(f"Unknown deep models {unknown}; expected subset of {MODEL_NAMES_DEEP}")

    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    hw = device_info()
    log.info("deep run %s device=%s", run_id, hw)

    plan: list[tuple[str, int]] = [(n, config.seq_len) for n in names]
    if "lstm" in names:
        plan += [("lstm", s) for s in seq_sweep if s != config.seq_len]

    phase5_payload = _latest_phase5(project_root)
    majority = _phase5_majority_val(phase5_payload)
    majority_val_metrics = majority[0] if majority else None

    results: list[dict] = []
    exports: dict[str, str] = {}
    for arch, seq_len in plan:
        tag = f"{arch}_s{seq_len}"
        data = build_sequences(
            data_dir,
            symbols,
            seq_len=seq_len,
            target=target,
            frequency=frequency,
            split_config=SplitConfig(),
        )
        if len(data.y["train"]) == 0 or len(data.y["test"]) == 0:
            log.warning("skipping %s: empty train/test sequences", tag)
            continue
        out_dir = project_root / "models" / "deep" / run_id / tag
        result = train_deep_model(arch, data, config, out_dir, cost_per_side=cost_per_side)
        approved, reasons = approval_gate(
            f"deep_{arch}",
            result["splits"]["val"]["classification"],
            result["splits"]["val"]["simulation"],
            majority_val_metrics,
            min_profit_factor=1.2,
        )
        result["tag"] = tag
        result["gate"] = {
            "approved_for_paper": approved,
            "reasons": reasons,
            "based_on": "validation only",
        }
        # Export the best checkpoint as TorchScript and verify it loads.
        # An export failure must not discard trained results: record it.
        try:
            model, _ckpt, _dev = load_checkpoint_model(result["checkpoint_best"], "cpu")
            export_path = project_root / "models" / "deep" / run_id / f"{tag}.torchscript.pt"
            exports[tag] = export_torchscript(model, data.X["val"], export_path)
        except Exception as exc:  # noqa: BLE001 - recorded, not swallowed silently
            exports[tag] = f"FAILED: {exc}"
            result["export_error"] = str(exc)
            log.warning("export failed for %s: %s", tag, exc)
        results.append(result)

    meta = {
        "run_id": run_id,
        "created_at": datetime.now(UTC).isoformat(),
        "target": target,
        "symbols": symbols,
        "frequency": frequency,
        "config": config.to_dict(),
        "hardware": hw,
        "phase5_majority_val_balanced_accuracy": (
            majority_val_metrics["balanced_accuracy"] if majority_val_metrics else None
        ),
    }
    out_dir = project_root / "experiments" / "results" / f"deep_{run_id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    results_path = out_dir / "results.json"
    results_path.write_text(
        json.dumps({"meta": meta, "exports": exports, "results": results}, indent=2, default=str),
        encoding="utf-8",
    )

    # Comparison report vs Phase 5 baselines/models
    reports_dir = project_root / "reports" / "model_evaluation"
    reports_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Phase 6 Deep Learning vs Phase 5 Baselines (direction_5)",
        "",
        f"Hardware: {hw.get('device_name', 'CPU')} | torch {hw.get('torch_version')} | "
        f"CUDA {hw.get('cuda_available')} ({hw.get('cuda_version')}) | AMP per config",
        "",
        "| Model | Seq | Params | Train s | Peak VRAM GB | Val bal-acc | Test bal-acc | "
        "Test macro-F1 | Test sim net | Test PF | Gate |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r['architecture']} | {r['seq_len']} | {r['params']} | {r['train_seconds']} "
            f"| {r['peak_vram_gb']} "
            f"| {r['splits']['val']['classification']['balanced_accuracy']:.4f} "
            f"| {r['splits']['test']['classification']['balanced_accuracy']:.4f} "
            f"| {r['splits']['test']['classification']['macro_f1']:.4f} "
            f"| {r['splits']['test']['simulation']['total_net_return_pct']:.4f} "
            f"| {r['splits']['test']['simulation']['profit_factor_daily']} "
            f"| {r['gate']['approved_for_paper']} |"
        )
    if phase5_payload:
        lines += ["", "## Phase 5 reference (test, from latest Phase 5 run)", ""]
        for r in phase5_payload["results"]:
            t = r["splits"]["test"]
            lines.append(
                f"- {r['model']}: test bal-acc {t['classification']['balanced_accuracy']:.4f}, "
                f"macro-F1 {t['classification']['macro_f1']:.4f}, "
                f"sim net {t['simulation']['total_net_return_pct']:.4f}"
            )
    lines += [
        "",
        "Negative or flat results are reported as-is; no test-informed selection was performed.",
        "",
    ]
    comparison_path = reports_dir / "deep_comparison.md"
    comparison_path.write_text("\n".join(lines), encoding="utf-8")

    return {
        "run_id": run_id,
        "results_path": str(results_path),
        "comparison_path": str(comparison_path),
        "exports": exports,
        "results": results,
        "hardware": hw,
    }
