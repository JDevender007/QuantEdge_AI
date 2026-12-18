"""Phase 5 experiment configuration (config/models.yaml)."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from quantedge.core.exceptions import ConfigError


class ApprovalGateConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_profit_factor: float = 1.2
    require_beats_majority_balanced_accuracy: bool = True


class ModelsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target: str = "direction_5"
    symbols: list[str] = Field(default=["RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK"])
    random_state: int = 42
    transaction_cost_per_side_pct: float = 0.001
    approval_gate: ApprovalGateConfig = Field(default_factory=ApprovalGateConfig)


def load_models_config(config_dir: Path | str) -> ModelsConfig:
    path = Path(config_dir) / "models.yaml"
    if not path.is_file():
        raise ConfigError(f"Config file not found: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return ModelsConfig.model_validate(data)
    except ConfigError:
        raise
    except Exception as exc:
        raise ConfigError(f"Invalid models.yaml: {exc}") from exc
