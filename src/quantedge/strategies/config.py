"""Strategy configuration loading (config/strategies/*.yaml)."""

from __future__ import annotations

from pathlib import Path

import yaml

from quantedge.core.exceptions import ConfigError

STRATEGY_FILES = {
    "swing": "swing.yaml",
    "intraday": "intraday.yaml",
    "positional": "positional.yaml",
    "scalping": "scalping.yaml",
    "pead": "pead.yaml",
}


def load_strategy_config(config_dir: Path | str, strategy_id: str) -> dict:
    if strategy_id not in STRATEGY_FILES:
        raise ConfigError(f"Unknown strategy {strategy_id!r}; expected {sorted(STRATEGY_FILES)}")
    path = Path(config_dir) / "strategies" / STRATEGY_FILES[strategy_id]
    if not path.is_file():
        raise ConfigError(f"Strategy config not found: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ConfigError(f"Strategy config root must be a mapping: {path}")
    return data
