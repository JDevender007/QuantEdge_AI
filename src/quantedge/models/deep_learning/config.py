"""Deep-learning experiment configuration (config/deep_learning.yaml)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from quantedge.core.exceptions import ConfigError


@dataclass(frozen=True)
class DeepTrainingConfig:
    seq_len: int = 20
    hidden_size: int = 32
    batch_size: int = 32
    learning_rate: float = 0.001
    weight_decay: float = 0.0001
    max_epochs: int = 40
    early_stopping_patience: int = 6
    dropout: float = 0.2
    random_state: int = 42
    device: str = "auto"
    use_amp: bool = True

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}


def load_deep_config(config_dir: Path | str) -> DeepTrainingConfig:
    path = Path(config_dir) / "deep_learning.yaml"
    if not path.is_file():
        raise ConfigError(f"Config file not found: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        known = set(DeepTrainingConfig.__dataclass_fields__)
        unknown = set(data) - known
        if unknown:
            raise ConfigError(f"Unknown deep_learning.yaml keys: {sorted(unknown)}")
        return DeepTrainingConfig(**data)
    except ConfigError:
        raise
    except Exception as exc:
        raise ConfigError(f"Invalid deep_learning.yaml: {exc}") from exc
