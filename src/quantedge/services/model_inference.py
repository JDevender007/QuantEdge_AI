"""Approved-model inference provider (Phase 11).

Loads the Phase 8 ensemble artifact (weights/temperatures/eligible set)
plus the eligible base artifacts (Phase 5 ML pipelines, Phase 6 deep
checkpoints) and produces swing-style long signals from weighted
probabilities. This is the ONLY model path into the paper service;
rule strategies use the strategy classes directly. Missing artifacts
raise ModelError at construction (fail fast, never silently fall back).
"""

from __future__ import annotations

from collections import deque
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from quantedge.core.exceptions import ModelError
from quantedge.ensemble.calibration import apply_temperature
from quantedge.ensemble.probabilities import _align_proba
from quantedge.labels.config import SplitConfig
from quantedge.models.classifiers import model_classes
from quantedge.models.dataset import load_panel
from quantedge.models.deep_learning.sequences import (
    _fit_scaler,
    _transform,
    build_sequences_from_panel,
)
from quantedge.strategies.base import Signal


def _latest_artifact(models_dir: Path, pattern: str) -> Path | None:
    candidates = sorted(Path(models_dir).glob(pattern))
    return candidates[-1] if candidates else None


class EnsembleSignalProvider:
    """Stateful sequential provider: call signals_at() in bar order."""

    def __init__(
        self,
        project_root: Path,
        data_dir: Path | str,
        symbols: list[str],
        stop_atr_mult: float = 2.0,
        reward_risk: float = 2.0,
        max_holding_bars: int = 20,
        seq_len: int = 20,
    ):
        self.project_root = Path(project_root)
        self.symbols = symbols
        self.seq_len = seq_len
        self.stop_atr_mult = stop_atr_mult
        self.reward_risk = reward_risk
        self.max_holding_bars = max_holding_bars

        ens_path = _latest_artifact(self.project_root / "models", "ensemble_*.joblib")
        if ens_path is None:
            raise ModelError("no ensemble artifact found under models/ (run Phase 8 first)")
        payload = joblib.load(ens_path)
        self.payload = payload
        self.weights: dict[str, float] = dict(payload["weights"])
        self.temperature = float(payload.get("temperature_weighted", 1.0))
        self.eligible = [m for m in payload.get("eligible_models", []) if m in self.weights]

        panel, _ = load_panel(data_dir, symbols, split_config=SplitConfig())
        from quantedge.features.feature_pipeline import FEATURE_REGISTRY

        self.feature_columns = [s.name for s in FEATURE_REGISTRY if s.name in panel.columns]
        from quantedge.fundamentals.features import FUNDAMENTAL_FEATURE_COLUMNS

        self.feature_columns += [c for c in FUNDAMENTAL_FEATURE_COLUMNS if c in panel.columns]
        self.scaler_stats = _fit_scaler(panel, self.feature_columns)

        self.ml_models: dict[str, object] = {}
        self.deep_models: dict[str, object] = {}
        for name in self.eligible:
            if name.startswith("deep_"):
                arch = name.removeprefix("deep_")
                ckpt = _latest_artifact(
                    self.project_root / "models" / "deep", f"*/{arch}_s{seq_len}/best.pt"
                )
                if ckpt is None:
                    raise ModelError(f"missing deep checkpoint for {name}")
                from quantedge.models.deep_learning.training import load_checkpoint_model

                model, _ck, _dev = load_checkpoint_model(ckpt, "cpu")
                self.deep_models[name] = model
            else:
                art = _latest_artifact(self.project_root / "models", f"{name}_direction_5_*.joblib")
                if art is None:
                    raise ModelError(f"missing ML artifact for {name}")
                self.ml_models[name] = joblib.load(art)
        # prime deep scaler sanity via a dummy build (also validates panel shapes)
        _ = build_sequences_from_panel(panel, self.feature_columns, seq_len=seq_len)
        bench_path = Path(data_dir) / "processed" / "bars" / "IDX_NSEI_1d.parquet"
        self._benchmark = (
            pd.read_parquet(bench_path, engine="pyarrow") if bench_path.is_file() else None
        )
        vix_path = Path(data_dir) / "processed" / "bars" / "IDX_INDIAVIX_1d.parquet"
        self._vix = pd.read_parquet(vix_path, engine="pyarrow") if vix_path.is_file() else None
        self._history: dict[str, deque] = {s: deque(maxlen=seq_len) for s in symbols}

    def build_features(self, bars: pd.DataFrame) -> pd.DataFrame:
        """Feature frame WITH benchmark market features (matching training)."""
        from quantedge.features.feature_pipeline import build_features

        built = build_features(bars, benchmark=self._benchmark, frequency="1d", vix=self._vix)
        # Merge PIT fundamental features when available for this symbol.
        sym = str(bars["symbol"].iloc[0]) if "symbol" in bars.columns and len(bars) else None
        if sym:
            fund_path = (
                self.project_root
                / "data"
                / "features"
                / f"{sym.replace('^', 'IDX_')}_1d_fundamentals_v1.parquet"
            )
            if fund_path.is_file():
                fund = pd.read_parquet(fund_path, engine="pyarrow")
                fund_cols = [c for c in fund.columns if c.startswith("fund_")]
                built = built.merge(
                    fund[["timestamp"] + fund_cols],
                    on="timestamp",
                    how="left",
                    validate="one_to_one",
                )
        return built

    def _probabilities_for_row(self, symbol: str, row: pd.Series) -> np.ndarray | None:
        probs: dict[str, np.ndarray] = {}
        # reindex: missing columns (e.g. fundamentals not merged) become NaN
        # and are handled by the pipelines' train-fitted imputers.
        x_frame = pd.DataFrame([row.reindex(self.feature_columns).to_dict()])
        for name, model in self.ml_models.items():
            proba = model.predict_proba(x_frame)
            probs[name] = _align_proba(np.asarray(proba), model_classes(model))[0]
        window = self._history[symbol]
        if len(window) == self.seq_len:
            raw = np.array(list(window), dtype=float)
            scaled = _transform(raw[None, :, :], self.feature_columns, self.scaler_stats)
            import torch

            from quantedge.models.deep_learning.training import predict

            for name, model in self.deep_models.items():
                _pred, proba = predict(model, scaled, torch.device("cpu"))
                probs[name] = proba[0]
        available = [n for n in self.eligible if n in probs]
        if not available:
            return None
        w = np.array([self.weights[n] for n in available], dtype=float)
        if w.sum() <= 0:
            return None
        w = w / w.sum()
        blended = np.tensordot(w, np.stack([probs[n] for n in available]), axes=(0, 0))
        return apply_temperature(blended[None, :], self.temperature)[0]

    def signals_at(self, features: pd.DataFrame, bar_index: int) -> list[Signal]:
        """features is the full causal feature frame; called sequentially."""
        row = features.iloc[bar_index]
        symbol = str(row["symbol"])
        window = self._history.setdefault(symbol, deque(maxlen=self.seq_len))
        window.append(row.reindex(self.feature_columns).to_numpy(dtype=float))
        if pd.isna(row.get("atr_14")) or pd.isna(row.get("close")):
            return []
        proba = self._probabilities_for_row(symbol, row)
        if proba is None:
            return []
        decoded = int(np.array([-1, 0, 1])[int(np.argmax(proba))])
        if decoded != 1:
            return []  # long-only execution in this provider (documented)
        entry = float(row["close"])
        stop = entry - self.stop_atr_mult * float(row["atr_14"])
        target = entry + self.reward_risk * (entry - stop)
        return [
            Signal(
                strategy_id="ensemble",
                symbol=symbol,
                timestamp=row["timestamp"],
                direction=1,
                entry_ref=entry,
                stop_ref=stop,
                target_ref=target,
                expected_holding_bars=self.max_holding_bars,
                estimated_risk_pct=abs(entry - stop) / entry,
                expected_return_pct=(target - entry) / entry,
                confidence=float(proba.max()),
                model_version="ensemble_phase8",
                bar_index=int(bar_index),
            )
        ]
