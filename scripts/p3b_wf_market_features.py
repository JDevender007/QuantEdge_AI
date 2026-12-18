"""P3b - walk-forward confirmation of the market-feature candidate (pre-registered).

Re-tests the single-split winner (LightGBM + all market features) against its
baseline with the existing walk-forward protocol. Hyperparameters are selected
once on baseline inner data and frozen for both arms, so only features differ.

Usage:  py -3.12 scripts/p3b_wf_market_features.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.models.config import load_models_config  # noqa: E402
from quantedge.models.walkforward import run_walk_forward, select_hyperparams  # noqa: E402

CONFIG = ROOT / "experiments" / "2.0_phase1" / "configs" / "p3b_wf_market_features.yaml"
MARKET_CACHE = ROOT / "experiments" / "2.0_phase1" / "inputs" / "market_features_v1.parquet"
REPORTS = ROOT / "experiments" / "2.0_phase1" / "reports"


def main() -> int:
    spec = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    cfg = load_models_config(ROOT / "config")
    symbols = list(cfg.symbols)
    target = spec["data"]["target"]
    market = pd.read_parquet(MARKET_CACHE, engine="pyarrow")
    cost_per_side = float(cfg.transaction_cost_per_side_pct)

    print("selecting hyperparameters on baseline inner slice (frozen for both arms)")
    chosen = select_hyperparams(ROOT / "data", symbols, target=target)
    print(f"chosen lightgbm params: {chosen['lightgbm']['params']}")

    arms: dict[str, dict] = {}
    for arm, columns in spec["arms"].items():
        print(f"walk-forward arm: {arm} (+{len(columns)} market features)")
        payload = run_walk_forward(
            ROOT / "data",
            symbols,
            model_names=("lightgbm",),
            target=target,
            frequency=spec["data"]["frequency"],
            n_folds=int(spec["protocol"]["n_folds"]),
            random_state=int(spec["data"]["random_state"]),
            cost_per_side=cost_per_side,
            chosen_params=chosen,
            market_features=market if columns else None,
            extra_feature_columns=columns,
            pit_index={},
        )
        arms[arm] = payload["results"]["lightgbm"]
        pooled = arms[arm]["pooled_oof"]
        print(
            f"    pooled bacc {pooled['classification']['balanced_accuracy']:.4f} "
            f"PF {pooled['simulation']['profit_factor_daily']} "
            f"net {pooled['simulation']['total_net_return_pct'] * 100:.2f}%"
        )

    base, cand = arms["baseline"], arms["all"]
    base_pf = _pf(base["pooled_oof"]["simulation"])
    cand_pf = _pf(cand["pooled_oof"]["simulation"])
    base_acc = float(base["pooled_oof"]["classification"]["balanced_accuracy"])
    cand_acc = float(cand["pooled_oof"]["classification"]["balanced_accuracy"])
    base_folds = {f["fold"]: float(f["sim_net_return_pct"]) for f in base["folds"]}
    cand_folds = {f["fold"]: float(f["sim_net_return_pct"]) for f in cand["folds"]}
    folds_better = sum(
        1 for fold, net in cand_folds.items() if net >= base_folds.get(fold, float("inf"))
    )
    n_folds = len(cand_folds)
    better_pf = cand_pf is not None and (base_pf is None or cand_pf > base_pf)
    better_acc = cand_acc >= base_acc
    enough_folds = folds_better >= max(3, (n_folds + 1) // 2)
    verdict = "CONFIRMED" if (better_pf and better_acc and enough_folds) else "KILL"

    out = {
        "pre_registration": str(CONFIG.relative_to(ROOT)),
        "chosen_lightgbm_params": chosen["lightgbm"],
        "arms": {
            arm: {
                "pooled_balanced_accuracy": arm_data["pooled_oof"]["classification"][
                    "balanced_accuracy"
                ],
                "pooled_profit_factor": _pf(arm_data["pooled_oof"]["simulation"]),
                "pooled_net_return_pct": arm_data["pooled_oof"]["simulation"][
                    "total_net_return_pct"
                ],
                "pooled_n": arm_data["pooled_oof"]["n"],
                "folds": arm_data["folds"],
            }
            for arm, arm_data in arms.items()
        },
        "comparison": {
            "pf_better": better_pf,
            "accuracy_not_worse": better_acc,
            "folds_candidate_better": folds_better,
            "folds_total": n_folds,
            "verdict": verdict,
        },
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "p3b_wf_market_features.json").write_text(
        json.dumps(out, indent=2, default=str), encoding="utf-8"
    )
    (REPORTS / "p3b_wf_market_features.md").write_text(render(out), encoding="utf-8")
    print(f"verdict: {verdict}")
    print(f"written: {REPORTS / 'p3b_wf_market_features.md'}")
    return 0


def _pf(sim: dict) -> float | None:
    value = sim.get("profit_factor_daily")
    return None if value is None else float(value)


def _fmt(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.4f}"


def render(out: dict) -> str:
    comp = out["comparison"]
    lines = [
        "# P3b - Walk-Forward Confirmation: LightGBM market features",
        "",
        f"Pre-registration: `{out['pre_registration']}`. Frozen LightGBM params: "
        f"`{out['chosen_lightgbm_params']['params']}` "
        f"(inner-val log-loss {out['chosen_lightgbm_params']['inner_val_log_loss']:.4f}).",
        "",
        "| Arm | Pooled bacc | Pooled PF | Pooled net | Rows |",
        "|---|---|---|---|---|",
    ]
    for arm, a in out["arms"].items():
        lines.append(
            f"| {arm} | {a['pooled_balanced_accuracy']:.4f} | {_fmt(a['pooled_profit_factor'])} "
            f"| {a['pooled_net_return_pct'] * 100:.2f}% | {a['pooled_n']} |"
        )
    lines += [
        "",
        "## Per-fold net return",
        "",
        "| Fold | Baseline | All | Delta |",
        "|---|---|---|---|",
    ]
    for bf, cf in zip(out["arms"]["baseline"]["folds"], out["arms"]["all"]["folds"], strict=True):
        lines.append(
            f"| {bf['fold']} | {float(bf['sim_net_return_pct']) * 100:.2f}% "
            f"| {float(cf['sim_net_return_pct']) * 100:.2f}% "
            f"| {(float(cf['sim_net_return_pct']) - float(bf['sim_net_return_pct'])) * 100:+.2f}% |"
        )
    lines += [
        "",
        "## Verdict",
        "",
        f"- Pooled PF better: {comp['pf_better']}",
        f"- Pooled balanced accuracy not worse: {comp['accuracy_not_worse']}",
        f"- Folds where the candidate net >= baseline: "
        f"{comp['folds_candidate_better']}/{comp['folds_total']}",
        f"- **{comp['verdict']}**",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
