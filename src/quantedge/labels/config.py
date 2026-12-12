"""Label configuration (config/labels.yaml)."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from quantedge.core.exceptions import ConfigError


class TripleBarrierConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    take_profit_pct: float = Field(default=0.05, gt=0, lt=1)
    stop_loss_pct: float = Field(default=0.03, gt=0, lt=1)
    max_holding_bars: int = Field(default=20, ge=1, le=250)


class SplitConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    train_frac: float = Field(default=0.6, gt=0, lt=1)
    val_frac: float = Field(default=0.2, gt=0, lt=1)
    embargo_bars: int = Field(default=5, ge=0)

    @model_validator(mode="after")
    def check_fracs(self) -> SplitConfig:
        if self.train_frac + self.val_frac >= 1.0:
            raise ConfigError("train_frac + val_frac must be < 1 (test needs a remainder)")
        return self


class LabelConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str = "v1"
    horizons: list[int] = Field(default=[1, 3, 5, 10, 20], min_length=1)
    base_threshold_pct: float = Field(default=0.002, ge=0, lt=0.1)
    vol_multiplier: float = Field(default=0.25, ge=0, le=5)
    vol_lookback: int = Field(default=20, ge=2, le=250)
    vol_horizon: int = Field(default=20, ge=1, le=250)
    triple_barrier: TripleBarrierConfig = Field(default_factory=TripleBarrierConfig)
    split: SplitConfig = Field(default_factory=SplitConfig)

    @model_validator(mode="after")
    def check_horizons(self) -> LabelConfig:
        if any(h < 1 for h in self.horizons):
            raise ConfigError("label horizons must be >= 1 bar")
        if len(set(self.horizons)) != len(self.horizons):
            raise ConfigError("label horizons must be unique")
        self.horizons = sorted(self.horizons)
        return self

    @property
    def max_horizon(self) -> int:
        return max(max(self.horizons), self.vol_horizon, self.triple_barrier.max_holding_bars)


def load_label_config(config_dir: Path | str) -> LabelConfig:
    path = Path(config_dir) / "labels.yaml"
    if not path.is_file():
        raise ConfigError(f"Config file not found: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return LabelConfig.model_validate(data)
    except ConfigError:
        raise
    except Exception as exc:
        raise ConfigError(f"Invalid labels.yaml: {exc}") from exc
