"""Model factory (Phase 5). Factory-fixed hyperparameters - no tuning on
validation or test in this phase (Optuna stage is Phase 23; any tuning
must use train/val only and be pre-registered).

Encodings: direction classes -1/0/+1 are encoded 0/1/2 for estimators
that require non-negative labels (notably XGBoost); decode at metrics.
All pipelines median-impute fitted on TRAIN only (fit happens inside
Pipeline.fit on train data) - all-NaN train columns are dropped by the
imputer at transform time.
"""

from __future__ import annotations

import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.dummy import DummyClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


class NeutralClassifier(BaseEstimator, ClassifierMixin):
    """Predict neutral (encoded class 1) always. The no-trade baseline."""

    def fit(self, X, y):
        self.classes_ = np.array([0, 1, 2])
        self.n_features_in_ = X.shape[1]
        return self

    def predict(self, X):
        return np.ones(len(X), dtype=int)

    def predict_proba(self, X):
        proba = np.tile(np.array([0.0, 1.0, 0.0]), (len(X), 1))
        return proba


MODEL_NAMES = [
    "majority",
    "neutral",
    "logistic_regression",
    "random_forest",
    "xgboost",
    "lightgbm",
    "catboost",
]
BASELINE_NAMES = {"majority", "neutral"}


def get_classifier(name: str, random_state: int = 42, params: dict | None = None):
    params = params or {}
    imputer = SimpleImputer(strategy="median")

    if name == "majority":
        return Pipeline([
            ("imputer", imputer),
            ("model", DummyClassifier(strategy="most_frequent")),
        ])
    if name == "neutral":
        return Pipeline([("imputer", imputer), ("model", NeutralClassifier())])
    if name == "logistic_regression":
        return Pipeline([
            ("imputer", imputer),
            ("scaler", StandardScaler()),
            (
                "model",
                LogisticRegression(
                    max_iter=1000,
                    C=float(params.get("C", 1.0)),
                    class_weight="balanced",
                    random_state=random_state,
                ),
            ),
        ])
    if name == "random_forest":
        from sklearn.ensemble import RandomForestClassifier

        return Pipeline([
            ("imputer", imputer),
            ("model", RandomForestClassifier(
                n_estimators=300,
                max_depth=params.get("max_depth"),
                min_samples_leaf=int(params.get("min_samples_leaf", 5)),
                max_features=params.get("max_features", "sqrt"),
                class_weight="balanced_subsample",
                random_state=random_state, n_jobs=-1)),
        ])
    if name == "xgboost":
        from xgboost import XGBClassifier

        return Pipeline([
            ("imputer", imputer),
            ("model", XGBClassifier(
                n_estimators=int(params.get("n_estimators", 300)),
                max_depth=int(params.get("max_depth", 4)),
                learning_rate=float(params.get("learning_rate", 0.05)),
                subsample=float(params.get("subsample", 0.8)),
                colsample_bytree=float(params.get("colsample_bytree", 0.8)),
                reg_lambda=float(params.get("reg_lambda", 1.0)),
                objective="multi:softprob", num_class=3,
                random_state=random_state, n_jobs=-1, tree_method="hist")),
        ])
    if name == "lightgbm":
        from lightgbm import LGBMClassifier

        return Pipeline([
            ("imputer", imputer),
            ("model", LGBMClassifier(
                n_estimators=int(params.get("n_estimators", 300)),
                learning_rate=float(params.get("learning_rate", 0.05)),
                num_leaves=int(params.get("num_leaves", 31)),
                min_child_samples=int(params.get("min_child_samples", 20)),
                class_weight="balanced",
                random_state=random_state, n_jobs=-1, verbose=-1)),
        ])
    if name == "catboost":
        from catboost import CatBoostClassifier

        return Pipeline([
            ("imputer", imputer),
            ("model", CatBoostClassifier(
                iterations=int(params.get("iterations", 300)),
                depth=int(params.get("depth", 6)),
                learning_rate=float(params.get("learning_rate", 0.05)),
                l2_leaf_reg=float(params.get("l2_leaf_reg", 3.0)),
                loss_function="MultiClass", auto_class_weights="Balanced",
                random_seed=random_state, verbose=False)),
        ])
    raise ValueError(f"Unknown model {name!r}; expected one of {MODEL_NAMES}")


def model_classes(model) -> list[int]:
    """Encoded classes of a fitted pipeline (robust across sklearn versions)."""
    if hasattr(model, "classes_"):
        return [int(c) for c in model.classes_]
    last = model.steps[-1][1]
    return [int(c) for c in last.classes_]


def predict_proba_aligned(model, X) -> tuple[np.ndarray, list[int]]:
    """(proba in encoded-class order as returned, encoded class labels)."""
    proba = model.predict_proba(X)
    return np.asarray(proba), model_classes(model)
