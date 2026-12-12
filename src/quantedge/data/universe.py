"""Universe and ingestion-settings loading for Phase 2.

Universe membership is point-in-time as of config/universe.yaml `as_of`.
Using today's members for years of history would be survivorship bias;
Phase 2 collects forward from now and documents that limitation.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from quantedge.core.exceptions import ConfigError
from quantedge.data.schemas import Instrument


class UniverseEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str
    exchange: str = "NSE"
    yahoo_symbol: str | None = None
    instrument_type: str = "equity"
    name: str | None = None


class UniverseConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    as_of: str
    symbols: list[UniverseEntry] = Field(min_length=1)

    def instruments(self) -> list[Instrument]:
        result: list[Instrument] = []
        for e in self.symbols:
            itype = (
                e.instrument_type
                if e.instrument_type in ("equity", "benchmark", "index")
                else "unknown"
            )
            result.append(
                Instrument(
                    symbol=e.symbol,
                    exchange=e.exchange,
                    instrument_type=itype,  # type: ignore[arg-type]
                    name=e.name,
                    provider_symbol=e.yahoo_symbol,
                )
            )
        return result


class DataSourceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str = "yahoo"
    frequency: str = "1d"
    period: str = "1y"
    request_timeout_seconds: int = 20


def _load_yaml(path: Path) -> dict:
    if not path.is_file():
        raise ConfigError(f"Config file not found: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ConfigError(f"Config root must be a mapping: {path}")
    return data


def load_universe(config_dir: Path | str) -> UniverseConfig:
    try:
        return UniverseConfig.model_validate(_load_yaml(Path(config_dir) / "universe.yaml"))
    except ConfigError:
        raise
    except Exception as exc:
        raise ConfigError(f"Invalid universe.yaml: {exc}") from exc


def load_data_source_config(config_dir: Path | str) -> DataSourceConfig:
    try:
        return DataSourceConfig.model_validate(_load_yaml(Path(config_dir) / "data_sources.yaml"))
    except ConfigError:
        raise
    except Exception as exc:
        raise ConfigError(f"Invalid data_sources.yaml: {exc}") from exc
