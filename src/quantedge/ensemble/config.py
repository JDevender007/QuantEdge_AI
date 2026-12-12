"""Ensemble configuration (config/ensemble.yaml)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from quantedge.core.exceptions import ConfigError


@dataclass(frozen=True)
class EnsembleConfig:
    weight_search_iterations: int = 2000
    temperature_grid: tuple[float, ...] = (0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0)
    confidence_thresholds: tuple[float, ...] = (0.34, 0.45, 0.55, 0.65)
    min_coverage_after_rejection: float = 0.5
    random_state: int = 42

    def to_dict(self) -> dict:
        return {
            "weight_search_iterations": self.weight_search_iterations,
            "temperature_grid": list(self.temperature_grid),
            "confidence_thresholds": list(self.confidence_thresholds),
            "min_coverage_after_rejection": self.min_coverage_after_rejection,
            "random_state": self.random_state,
        }


def load_ensemble_config(config_dir: Path | str) -> EnsembleConfig:
    path = Path(config_dir) / "ensemble.yaml"
    if not path.is_file():
        raise ConfigError(f"Config file not found: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    known = {f for f in EnsembleConfig.__dataclass_fields__}
    unknown = set(data) - known
    if unknown:
        raise ConfigError(f"Unknown ensemble.yaml keys: {sorted(unknown)}")
    if "temperature_grid" in data:
        data["temperature_grid"] = tuple(data["temperature_grid"])
    if "confidence_thresholds" in data:
        data["confidence_thresholds"] = tuple(data["confidence_thresholds"])
    return EnsembleConfig(**data)
