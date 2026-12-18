"""Optuna hyperparameter search on TRAIN/VALIDATION only (cycle 3).

The objective is validation log-loss. Test data is never loaded by the
search. Search spaces are pre-registered below; chosen parameters are
reported with the default-parameter validation score for comparison
and are meant to be consumed by walk-forward evaluation afterwards.
"""

from __future__ import annotations

import numpy as np
from sklearn.metrics import log_loss

from quantedge.ensemble.probabilities import _align_proba
from quantedge.labels.config import SplitConfig
from quantedge.models.classifiers import get_classifier, model_classes
from quantedge.models.dataset import ExperimentData, build_experiment_data, xy

CLASSES = [-1, 0, 1]


def _plain(params: dict) -> dict:
    """JSON-safe copy of trial params (numpy floats -> python floats)."""
    return {k: (float(v) if isinstance(v, np.floating) else v) for k, v in params.items()}


def _suggest(trial, model_name: str) -> dict:
    if model_name == "logistic_regression":
        return {"C": trial.suggest_float("C", 1e-3, 1e2, log=True)}
    if model_name == "lightgbm":
        return {
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.2, log=True),
            "num_leaves": trial.suggest_int("num_leaves", 7, 127),
            "min_child_samples": trial.suggest_int("min_child_samples", 5, 100),
            "n_estimators": trial.suggest_int("n_estimators", 100, 500),
        }
    if model_name == "xgboost":
        return {
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.2, log=True),
            "max_depth": trial.suggest_int("max_depth", 3, 8),
            "subsample": trial.suggest_float("subsample", 0.6, 1.0),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.6, 1.0),
            "reg_lambda": trial.suggest_float("reg_lambda", 1e-3, 10.0, log=True),
            "n_estimators": trial.suggest_int("n_estimators", 100, 500),
        }
    if model_name == "random_forest":
        return {
            "max_depth": trial.suggest_categorical("max_depth", [None, 4, 8, 12, 20]),
            "min_samples_leaf": trial.suggest_int("min_samples_leaf", 1, 20),
            "max_features": trial.suggest_categorical("max_features", ["sqrt", "log2", 0.3, 0.5]),
        }
    if model_name == "catboost":
        return {
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.2, log=True),
            "depth": trial.suggest_int("depth", 4, 8),
            "l2_leaf_reg": trial.suggest_float("l2_leaf_reg", 1e-2, 10.0, log=True),
            "iterations": trial.suggest_int("iterations", 100, 500),
        }
    raise ValueError(f"No Optuna space for {model_name!r}")


def _val_logloss(model_name: str, params: dict, data: ExperimentData, target: str,
                 random_state: int) -> float:
    x_tr, y_tr = xy(data.splits["train"], data, target)
    x_va, y_va = xy(data.splits["val"], data, target)
    model = get_classifier(model_name, random_state=random_state, params=params)
    model.fit(x_tr, y_tr)
    proba = _align_proba(model.predict_proba(x_va), model_classes(model))
    return float(log_loss(y_va - 1, proba, labels=CLASSES))


def search_hyperparams(model_name: str, data: ExperimentData, target: str = "direction_5",
                       n_trials: int = 20, random_state: int = 42) -> dict:
    import optuna

    optuna.logging.set_verbosity(optuna.logging.WARNING)

    def objective(trial):
        params = _suggest(trial, model_name)
        return _val_logloss(model_name, params, data, target, random_state)

    default_ll = _val_logloss(model_name, {}, data, target, random_state)
    study = optuna.create_study(
        direction="minimize", sampler=optuna.samplers.TPESampler(seed=random_state)
    )
    study.optimize(objective, n_trials=int(n_trials))
    # Incumbent guarantee: never return parameters worse than the defaults
    # on validation (empty params == factory defaults).
    if float(default_ll) < float(study.best_value):
        best_params: dict = {}
        best_value = float(default_ll)
    else:
        best_params = _plain(study.best_params)
        best_value = float(study.best_value)
    return {
        "model": model_name,
        "n_trials": int(n_trials),
        "default_val_log_loss": float(default_ll),
        "best_params": best_params,
        "best_val_log_loss": best_value,
        "trials": [
            {
                "number": int(t.number),
                "params": _plain(t.params),
                "val_log_loss": float(t.value) if t.value is not None else None,
            }
            for t in study.trials
        ],
    }


def search_for_model(model_name: str, data_dir, symbols: list[str], target: str = "direction_5",
                     frequency: str = "1d", n_trials: int = 20, random_state: int = 42) -> dict:
    data = build_experiment_data(data_dir, symbols, target=target, frequency=frequency,
                                 split_config=SplitConfig())
    return search_hyperparams(model_name, data, target=target, n_trials=n_trials,
                              random_state=random_state)
