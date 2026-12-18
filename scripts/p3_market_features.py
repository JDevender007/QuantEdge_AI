"""P3 - market-context feature ablation (QUANTEDGE AI 2.0, pre-registered).

Compares per-symbol features only (baseline) against the same data plus
breadth / India VIX / causal regime features, using the pre-registered matrix
in experiments/2.0_phase1/configs/p3_market_features.yaml.

Runs write to a temp project root so the repository is not polluted; the
committed evidence is the report + JSON written under
experiments/2.0_phase1/reports/.

Usage:  py -3.12 scripts/p3_market_features.py [--smoke]
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.models.config import load_models_config  # noqa: E402
from quantedge.models.runner import run_experiment  # noqa: E402
from quantedge.research.market_features import (  # noqa: E402
    compute_market_features,
    summarize_market_features,
)

CONFIG = ROOT / "experiments" / "2.0_phase1" / "configs" / "p3_market_features.yaml"
INPUTS = ROOT / "experiments" / "2.0_phase1" / "inputs"
REPORTS = ROOT / "experiments" / "2.0_phase1" / "reports"
CACHE = INPUTS / "market_features_v1.parquet"


def load_or_build_market_features(features_version: str = "v4") -> pd.DataFrame:
    if CACHE.is_file():
        print(f"market features: using cache {CACHE}")
        return pd.read_parquet(CACHE, engine="pyarrow")
    frame = compute_market_features(
        ROOT / "data", ROOT / "config", features_version=features_version
    )
    INPUTS.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(CACHE, engine="pyarrow", index=False)
    summary = summarize_market_features(frame)
    (INPUTS / "market_features_v1.summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(f"market features: built {len(frame)} rows -> {CACHE}")
    return frame


def _pf(sim: dict) -> float | None:
    value = sim.get("profit_factor_daily")
    return None if value is None else float(value)


def main(smoke: bool = False) -> int:
    spec = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    cfg = load_models_config(ROOT / "config")
    symbols = list(cfg.symbols)[:5] if smoke else list(cfg.symbols)
    market = load_or_build_market_features(spec["data"]["features_version"])
    target = spec["data"]["target"]
    banned = {"next_log_ret", "close", target}
    assert not banned & set(market.columns), "market features must not contain outcome columns"

    runs = spec["runs"][:2] if smoke else spec["runs"]
    rows: list[dict] = []
    for i, run in enumerate(runs):
        feature_set, model = run["feature_set"], run["model"]
        columns = spec["feature_sets"][feature_set]
        project = Path(tempfile.gettempdir()) / "quantedge_p3" / f"{i:02d}_{feature_set}_{model}"
        print(f"[{i + 1}/{len(runs)}] {feature_set} / {model} ({len(columns)} market cols)")
        summary = run_experiment(
            project_root=project,
            data_dir=ROOT / "data",
            symbols=symbols,
            model_names=[model],
            target=target,
            frequency=spec["data"]["frequency"],
            random_state=int(spec["data"]["random_state"]),
            cost_per_side=float(cfg.transaction_cost_per_side_pct),
            min_profit_factor=float(cfg.approval_gate.min_profit_factor),
            pit_index={},
            market_features=market if columns else None,
            extra_feature_columns=columns,
            git_commit="p3-ablation",
        )
        result = next(r for r in summary["results"] if r["model"] == model)
        val, test = result["splits"]["val"], result["splits"]["test"]
        rows.append(
            {
                "feature_set": feature_set,
                "model": model,
                "n_features": summary["experiment_meta"]["n_features"],
                "val_balanced_accuracy": round(
                    float(val["classification"]["balanced_accuracy"]), 6
                ),
                "val_profit_factor": _pf(val["simulation"]),
                "val_net_return_pct": round(float(val["simulation"]["total_net_return_pct"]), 6),
                "test_balanced_accuracy": round(
                    float(test["classification"]["balanced_accuracy"]), 6
                ),
                "test_profit_factor": _pf(test["simulation"]),
                "test_net_return_pct": round(float(test["simulation"]["total_net_return_pct"]), 6),
                "approved_for_paper": bool(result["gate"]["approved_for_paper"]),
                "gate_reasons": result["gate"]["reasons"],
                "run_id": summary["run_id"],
                "results_path": summary["results_path"],
            }
        )
        r = rows[-1]
        print(
            f"    val bacc {r['val_balanced_accuracy']:.4f} PF {r['val_profit_factor']} | "
            f"test PF {r['test_profit_factor']} | approved {r['approved_for_paper']}"
        )

    for row in rows:
        base = next(
            (b for b in rows if b["model"] == row["model"] and b["feature_set"] == "baseline"),
            None,
        )
        if base is None or row is base:
            row["verdict"] = "baseline"
            continue
        pf, base_pf = row["val_profit_factor"], base["val_profit_factor"]
        better_pf = pf is not None and (base_pf is None or pf > base_pf)
        better_acc = row["val_balanced_accuracy"] > base["val_balanced_accuracy"]
        row["verdict"] = "USEFUL" if better_pf and better_acc else "KILL"

    REPORTS.mkdir(parents=True, exist_ok=True)
    suffix = "_smoke" if smoke else ""
    out = {
        "pre_registration": str(CONFIG.relative_to(ROOT)),
        "market_features": summarize_market_features(market),
        "symbols": symbols,
        "runs": rows,
    }
    (REPORTS / f"p3_market_features{suffix}.json").write_text(
        json.dumps(out, indent=2), encoding="utf-8"
    )
    (REPORTS / f"p3_market_features{suffix}.md").write_text(
        render_markdown(out), encoding="utf-8"
    )
    print(f"written: {REPORTS / f'p3_market_features{suffix}.md'}")
    return 0


def render_markdown(out: dict) -> str:
    lines = [
        "# P3 - Market-Context Feature Ablation",
        "",
        f"Pre-registration: `{out['pre_registration']}`. Symbols: {len(out['symbols'])}. "
        "Selection is validation-only; test is reported, never used.",
        "",
        "| Model | Feature set | #Feat | Val bal-acc | Val PF | Val net | "
        "Test bal-acc | Test PF | Test net | Approved | Verdict |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in out["runs"]:
        lines.append(
            f"| {r['model']} | {r['feature_set']} | {r['n_features']} | "
            f"{r['val_balanced_accuracy']:.4f} | {_fmt(r['val_profit_factor'])} | "
            f"{r['val_net_return_pct'] * 100:.2f}% | {r['test_balanced_accuracy']:.4f} | "
            f"{_fmt(r['test_profit_factor'])} | {r['test_net_return_pct'] * 100:.2f}% | "
            f"{r['approved_for_paper']} | {r['verdict']} |"
        )
    lines += [
        "",
        "Verdict rule (pre-registered): USEFUL only if val PF AND val balanced accuracy "
        "both beat the same model's baseline; otherwise KILL.",
        "",
        "## Market feature coverage",
        "",
    ]
    mf = out["market_features"]
    if "start" in mf:
        lines.append(f"Rows {mf['rows']}, {mf['start']} .. {mf['end']}.")
        lines.append("")
    lines.append("| Column | Non-null | Mean |")
    lines.append("|---|---|---|")
    for col, stats in mf["columns"].items():
        lines.append(f"| {col} | {stats['non_null']} | {stats['mean']} |")
    lines.append("")
    return "\n".join(lines)


def _fmt(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.4f}"


if __name__ == "__main__":
    raise SystemExit(main(smoke="--smoke" in sys.argv))
