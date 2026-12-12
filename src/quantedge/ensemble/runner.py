"""Ensemble experiment runner (Phase 8).

Order of operations (test untouched until final evaluation of every
candidate): collect base probabilities -> eligibility on validation ->
disagreement -> equal/weighted/stack/regime-aware ensembling fitted on
validation -> temperature calibration on validation -> rejection
threshold on validation -> ONE test evaluation per candidate.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score

from quantedge.core.logging import get_logger
from quantedge.ensemble.calibration import (
    apply_temperature,
    brier_multiclass,
    expected_calibration_error,
    fit_temperature,
)
from quantedge.ensemble.config import EnsembleConfig
from quantedge.ensemble.disagreement import (
    apply_rejection,
    disagreement_metrics,
    select_rejection_threshold,
)
from quantedge.ensemble.evaluation import evaluate_probabilities, predictions_to_simulation
from quantedge.ensemble.probabilities import collect_probability_tables, model_names, proba_matrix
from quantedge.models.metrics import classification_metrics

log = get_logger(__name__)
BASELINES = {"majority", "neutral"}


def _merge_regimes(table: pd.DataFrame, data_dir: Path) -> pd.DataFrame:
    path = Path(data_dir) / "regimes" / "benchmark_regimes_v1.parquet"
    if not path.is_file():
        table["regime_rule"] = "UNKNOWN"
        return table
    regimes = pd.read_parquet(path, engine="pyarrow")[["timestamp", "regime_rule"]]
    merged = table.merge(regimes, on="timestamp", how="left")
    merged["regime_rule"] = merged["regime_rule"].fillna("UNKNOWN")
    return merged


def _stack_features(probas: list[np.ndarray]) -> np.ndarray:
    return np.concatenate(probas, axis=1)


def run_ensemble(
    project_root: Path,
    data_dir: Path | str,
    symbols: list[str],
    config: EnsembleConfig | None = None,
    cost_per_side: float = 0.001,
    target: str = "direction_5",
    frequency: str = "1d",
) -> dict:
    from quantedge.ensemble.weighting import optimize_weights, weighted_average
    from quantedge.models.training import approval_gate

    config = config or EnsembleConfig()
    tables = collect_probability_tables(project_root, data_dir, symbols, target, frequency)
    tables = {k: _merge_regimes(v, Path(data_dir)) for k, v in tables.items()}
    val, test = tables["val"], tables["test"]
    names = model_names(val)
    y_val = val["y_true"].astype(int).to_numpy()
    y_test = test["y_true"].astype(int).to_numpy()

    # --- individual validation metrics + eligibility (validation only) ---
    individuals: dict[str, dict] = {}
    for name in names:
        individuals[name] = {
            "val": evaluate_probabilities(val, proba_matrix(val, name), cost_per_side),
            "test": evaluate_probabilities(test, proba_matrix(test, name), cost_per_side),
        }
    majority_val_ba = individuals["majority"]["val"]["classification"]["balanced_accuracy"]
    eligible = [
        n
        for n in names
        if n not in BASELINES
        and individuals[n]["val"]["classification"]["balanced_accuracy"] > majority_val_ba
    ]
    log.info("eligible models (val bal-acc > majority %.4f): %s", majority_val_ba, eligible)

    candidates: dict[str, dict] = {}
    artifact_payload: dict = {
        "eligible_models": eligible,
        "majority_val_balanced_accuracy": majority_val_ba,
        "target": target,
        "created_at": datetime.now(UTC).isoformat(),
    }
    disagreement = {}

    if eligible:
        val_probas = [proba_matrix(val, n) for n in eligible]
        test_probas = [proba_matrix(test, n) for n in eligible]
        disagreement = {
            "val": disagreement_metrics(val_probas),
            "test": disagreement_metrics(test_probas),
        }

        def _record(candidate: str, val_proba, test_proba, extra: dict | None = None):
            entry = {
                "val": evaluate_probabilities(val, val_proba, cost_per_side),
                "test": evaluate_probabilities(test, test_proba, cost_per_side),
                "val_calibration": {
                    "ece": expected_calibration_error(val_proba, y_val),
                    "brier": brier_multiclass(val_proba, y_val),
                },
                "test_calibration": {
                    "ece": expected_calibration_error(test_proba, y_test),
                    "brier": brier_multiclass(test_proba, y_test),
                },
            }
            if extra:
                entry.update(extra)
            candidates[candidate] = entry
            return entry

        # equal weight
        _record("equal_weight", np.mean(val_probas, axis=0), np.mean(test_probas, axis=0))

        # weighted (validation-optimized) + temperature calibration
        opt = optimize_weights(
            val_probas, y_val, n_iter=config.weight_search_iterations, seed=config.random_state
        )
        weights = np.array(opt["weights"])
        w_val_raw = weighted_average(val_probas, weights)
        w_test_raw = weighted_average(test_probas, weights)
        temp_w = fit_temperature(w_val_raw, y_val, config.temperature_grid)
        w_val = apply_temperature(w_val_raw, temp_w["temperature"])
        w_test = apply_temperature(w_test_raw, temp_w["temperature"])
        _record(
            "weighted_calibrated",
            w_val,
            w_test,
            {
                "weights": {n: float(w) for n, w in zip(eligible, weights, strict=True)},
                "temperature": temp_w,
            },
        )
        artifact_payload.update(
            {
                "weights": {n: float(w) for n, w in zip(eligible, weights, strict=True)},
                "temperature_weighted": temp_w["temperature"],
            }
        )

        # stacking (meta-learner trained on validation probabilities)
        meta_model = LogisticRegression(
            max_iter=1000, class_weight="balanced", random_state=config.random_state
        )
        meta_model.fit(_stack_features(val_probas), y_val + 1)
        # meta classes are encoded [0,1,2]; column order matches decoded [-1,0,1]
        s_val = meta_model.predict_proba(_stack_features(val_probas))
        s_test = meta_model.predict_proba(_stack_features(test_probas))
        temp_s = fit_temperature(s_val, y_val, config.temperature_grid)
        _record(
            "stacking_calibrated",
            apply_temperature(s_val, temp_s["temperature"]),
            apply_temperature(s_test, temp_s["temperature"]),
            {
                "temperature": temp_s,
                "note": "meta trained on val; val metrics in-sample for meta step",
            },
        )
        artifact_payload["stacking_meta_model"] = meta_model
        artifact_payload["temperature_stacking"] = temp_s["temperature"]

        # regime-aware: best eligible model per rule-regime on validation
        global_best = max(
            eligible, key=lambda n: individuals[n]["val"]["classification"]["balanced_accuracy"]
        )
        regime_best: dict[str, str] = {}
        for regime, grp_idx in val.groupby("regime_rule").groups.items():
            idx = np.array(sorted(grp_idx))
            if len(idx) < 10:
                regime_best[str(regime)] = global_best
                continue
            best_name, best_ba = global_best, -1.0
            for n in eligible:
                pred = np.array([-1, 0, 1])[np.argmax(proba_matrix(val, n)[idx], axis=1)]
                ba = balanced_accuracy_score(y_val[idx], pred)
                if ba > best_ba:
                    best_ba, best_name = ba, n
            regime_best[str(regime)] = best_name

        def _regime_proba(table):
            out = np.zeros((len(table), 3))
            probas_by_name = {n: proba_matrix(table, n) for n in eligible}
            for i, regime in enumerate(table["regime_rule"].astype(str)):
                out[i] = probas_by_name[regime_best.get(regime, global_best)][i]
            return out

        r_val_raw, r_test_raw = _regime_proba(val), _regime_proba(test)
        temp_r = fit_temperature(r_val_raw, y_val, config.temperature_grid)
        _record(
            "regime_aware_calibrated",
            apply_temperature(r_val_raw, temp_r["temperature"]),
            apply_temperature(r_test_raw, temp_r["temperature"]),
            {"regime_best_model": regime_best, "temperature": temp_r},
        )
        artifact_payload["regime_best_model"] = regime_best

        # uncertainty rejection on the primary (weighted calibrated) candidate:
        # confidence AND cross-model disagreement, thresholds from validation.
        from quantedge.ensemble.disagreement import per_row_prob_std

        std_val = per_row_prob_std(val_probas)
        std_test = per_row_prob_std(test_probas)
        chosen = select_rejection_threshold(
            y_val,
            w_val,
            val,
            config.confidence_thresholds,
            cost_per_side,
            config.min_coverage_after_rejection,
            sim_fn=predictions_to_simulation,
            prob_std=std_val,
        )
        thr = chosen["threshold"]
        std_thr = chosen.get("prob_std_threshold")
        std_thr_value = float("inf") if std_thr is None else float(std_thr)
        artifact_payload["rejection"] = chosen
        for split_name, table, proba, row_std in (
            ("val", val, w_val, std_val),
            ("test", test, w_test, std_test),
        ):
            pred = np.array([-1, 0, 1])[np.argmax(proba, axis=1)]
            kept = apply_rejection(pred, proba, thr, row_std, std_thr_value)
            metrics = classification_metrics(
                table["y_true"].astype(int).to_numpy(), kept, proba, [-1, 0, 1]
            )
            sim = predictions_to_simulation(table, kept, cost_per_side)
            retained = (proba.max(axis=1) >= thr) & (row_std <= std_thr_value)
            if split_name == "val":
                rej_entry = {
                    "val": {"classification": metrics, "simulation": sim},
                    "test": None,
                    "selection": chosen,
                    "coverage_val": float(retained.mean()),
                }
                candidates["weighted_calibrated_rejected"] = rej_entry
            else:
                rej_entry["test"] = {"classification": metrics, "simulation": sim}
                rej_entry["coverage_test"] = float(retained.mean())
                rej_entry["test_calibration"] = {
                    "ece": expected_calibration_error(proba, y_test),
                    "brier": brier_multiclass(proba, y_test),
                }
                rej_entry["val_calibration"] = candidates["weighted_calibrated"]["val_calibration"]

        # stability: chronological halves of test for the primary candidate
        order = np.argsort(test["timestamp"].to_numpy())
        half = len(order) // 2
        stability = {}
        for label, sel in (("test_first_half", order[:half]), ("test_second_half", order[half:])):
            sub_meta = test.iloc[sel]
            sub_proba = w_test[sel]
            stability[label] = evaluate_probabilities(sub_meta, sub_proba, cost_per_side)
    else:
        stability = {}

    majority_val = individuals["majority"]["val"]
    gate = {"approved_for_paper": False, "reasons": ["no eligible base models on validation"]}
    if "weighted_calibrated" in candidates:
        gate_approved, gate_reasons = approval_gate(
            "ensemble_weighted_calibrated",
            candidates["weighted_calibrated"]["val"]["classification"],
            candidates["weighted_calibrated"]["val"]["simulation"],
            majority_val["classification"],
            min_profit_factor=1.2,
        )
        gate = {
            "approved_for_paper": bool(gate_approved),
            "reasons": gate_reasons,
            "based_on": "validation only (primary candidate = weighted_calibrated)",
        }

    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    models_dir = project_root / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = models_dir / f"ensemble_{run_id}.joblib"
    joblib.dump(artifact_payload, artifact_path)

    meta = {
        "run_id": run_id,
        "created_at": datetime.now(UTC).isoformat(),
        "target": target,
        "symbols": symbols,
        "config": config.to_dict(),
        "cost_per_side_pct": cost_per_side,
        "n_val": int(len(val)),
        "n_test": int(len(test)),
        "majority_val_balanced_accuracy": majority_val_ba,
        "eligible_models": eligible,
        "disagreement": disagreement,
        "stability_test_halves": stability,
        "gate": gate,
        "primary_candidate": "weighted_calibrated",
    }
    payload = {
        "meta": meta,
        "individuals": individuals,
        "candidates": candidates,
        "artifact": str(artifact_path),
    }
    out_dir = project_root / "experiments" / "results" / f"ensemble_{run_id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    results_path = out_dir / "results.json"
    results_path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")

    # primary candidate test predictions
    if "weighted_calibrated" in candidates and eligible:
        test_probas_w = apply_temperature(
            weighted_average(
                test_probas,
                np.array([artifact_payload["weights"][n] for n in eligible], dtype=float),
            ),
            artifact_payload["temperature_weighted"],
        )
        pred_frame = test[["timestamp", "symbol", "y_true", "next_log_ret", "regime_rule"]].copy()
        pred_frame["y_pred"] = np.array([-1, 0, 1])[np.argmax(test_probas_w, axis=1)]
        pred_frame["confidence"] = test_probas_w.max(axis=1)
        pred_frame.to_parquet(
            out_dir / "weighted_calibrated_test_predictions.parquet", engine="pyarrow", index=False
        )

    report_path = _write_report(project_root, payload)
    return {
        "run_id": run_id,
        "results_path": str(results_path),
        "report_path": str(report_path),
        "artifact_path": str(artifact_path),
        "meta": meta,
        "individuals": individuals,
        "candidates": candidates,
    }


def _write_report(project_root: Path, payload: dict) -> Path:
    meta = payload["meta"]
    lines = [
        "# Phase 8 Ensemble Report",
        "",
        f"- Eligible models (val bal-acc > majority {meta['majority_val_balanced_accuracy']:.4f}): "
        f"{', '.join(meta['eligible_models']) or 'NONE'}",
        f"- Gate (primary weighted_calibrated, validation only): {meta['gate']}",
        f"- Disagreement (test): {meta['disagreement'].get('test', {})}",
        "",
        "## Candidates (test is reporting only; selection used validation)",
        "",
        "| Candidate | Val bal-acc | Val LL* | Test bal-acc | Test F1 | Test net | PF |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, entry in payload["candidates"].items():
        v, t = entry["val"], entry["test"]
        if t is None:
            continue
        vc, tc = v["classification"], t["classification"]
        ts = t["simulation"]
        lines.append(
            f"| {name} | {vc['balanced_accuracy']:.4f} | {vc.get('log_loss')} "
            f"| {tc['balanced_accuracy']:.4f} | {tc['macro_f1']:.4f} "
            f"| {ts['total_net_return_pct']:.4f} | {ts['profit_factor_daily']} |"
        )
    lines += ["", "*Stacking val metrics are in-sample for the meta-learner.", ""]
    lines += ["## Individual base models (test)", ""]
    for name, entry in payload["individuals"].items():
        tc = entry["test"]["classification"]
        ts = entry["test"]["simulation"]
        lines.append(
            f"- {name}: bal-acc {tc['balanced_accuracy']:.4f}, "
            f"F1 {tc['macro_f1']:.4f}, net {ts['total_net_return_pct']:.4f}"
        )
    if meta.get("stability_test_halves"):
        lines += ["", "## Stability (primary candidate, test halves)", ""]
        for label, entry in meta["stability_test_halves"].items():
            lines.append(
                f"- {label}: bal-acc {entry['classification']['balanced_accuracy']:.4f}, "
                f"sim net {entry['simulation']['total_net_return_pct']:.4f}"
            )
    lines += [
        "",
        "Interpretation: with all base models at chance level in Phases 5-6, any",
        "ensemble gain here must be read skeptically (val n=120). Test results are",
        "reported untouched; no candidate is approved for live use by this report.",
        "",
    ]
    reports_dir = project_root / "reports" / "model_evaluation"
    reports_dir.mkdir(parents=True, exist_ok=True)
    path = reports_dir / "ensemble_report.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
