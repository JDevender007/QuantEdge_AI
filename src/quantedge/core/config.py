"""Configuration loading and fail-closed validation (Phase 1).

Sources, in priority order for the config directory:
  1. explicit argument to load_settings()
  2. QUANTEDGE_CONFIG_DIR environment variable
  3. <repo-root>/config

Unsafe values are rejected with ConfigError. In particular, in Phase 1:
live trading, leverage, derivatives, and scalping cannot be enabled via
config alone. A config file must never bypass a mandatory safety check.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from quantedge.core.constants import (
    BASE_CURRENCY,
    MAX_INITIAL_EQUITY_INR,
    MIN_INITIAL_EQUITY_INR,
    SUPPORTED_ENVIRONMENTS,
)
from quantedge.core.exceptions import ConfigError

Environment = Literal["dev", "research", "paper", "live"]


def _strict() -> ConfigDict:
    return ConfigDict(extra="forbid")


class AppConfig(BaseModel):
    model_config = _strict()

    app_name: str = "QuantEdge AI"
    environment: Environment = "dev"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    exchange_timezone: str = "Asia/Kolkata"
    canonical_timezone: str = "UTC"
    live_trading_enabled: bool = False
    paper_trading_enabled: bool = True

    @model_validator(mode="after")
    def check_safety(self) -> AppConfig:
        if self.environment not in SUPPORTED_ENVIRONMENTS:  # defensive; Literal enforces
            raise ConfigError(f"Unsupported environment: {self.environment!r}")
        if self.live_trading_enabled:
            raise ConfigError(
                "live_trading_enabled must be false in Phase 1; live trading "
                "requires separate regulatory/broker/risk approval (not config alone)."
            )
        return self


class RiskLimits(BaseModel):
    model_config = _strict()

    risk_per_trade: float = Field(default=0.0025, gt=0, le=0.05)
    max_risk_per_trade: float = Field(default=0.005, gt=0, le=0.05)
    max_daily_loss: float = Field(default=0.01, gt=0, le=0.10)
    max_weekly_loss: float = Field(default=0.02, gt=0, le=0.20)
    max_drawdown: float = Field(default=0.05, gt=0, le=0.50)
    max_open_positions: int = Field(default=2, ge=1, le=20)

    @model_validator(mode="after")
    def check_ordering(self) -> RiskLimits:
        if self.risk_per_trade > self.max_risk_per_trade:
            raise ConfigError("risk_per_trade must be <= max_risk_per_trade")
        if self.max_daily_loss > self.max_weekly_loss:
            raise ConfigError("max_daily_loss must be <= max_weekly_loss")
        return self


class TradingFlags(BaseModel):
    model_config = _strict()

    leverage_enabled: bool = False
    derivatives_enabled: bool = False
    live_trading_enabled: bool = False
    paper_trading_enabled: bool = True
    scalping_enabled: bool = False

    @model_validator(mode="after")
    def check_safety(self) -> TradingFlags:
        if self.live_trading_enabled:
            raise ConfigError("live_trading_enabled=true rejected in Phase 1 (fail-closed).")
        if self.leverage_enabled:
            raise ConfigError("leverage_enabled=true rejected in Phase 1 (fail-closed).")
        if self.derivatives_enabled:
            raise ConfigError("derivatives_enabled=true rejected in Phase 1 (fail-closed).")
        if self.scalping_enabled:
            raise ConfigError(
                "scalping_enabled=true rejected: requires tick/1-min data, spread/"
                "slippage/queue modelling, and latency measurement (not Phase 1)."
            )
        return self


class StrategyFlags(BaseModel):
    model_config = _strict()

    intraday_enabled: bool = True
    swing_enabled: bool = True
    positional_enabled: bool = False
    scalping_enabled: bool = False

    @model_validator(mode="after")
    def check_scalping(self) -> StrategyFlags:
        if self.scalping_enabled:
            raise ConfigError("scalping strategy cannot be enabled in Phase 1 (fail-closed).")
        return self


class ExecutionConfig(BaseModel):
    model_config = _strict()

    broker: Literal["paper"] = "paper"
    require_risk_approval: bool = True
    require_valid_market_data: bool = True
    require_approved_model: bool = True

    @model_validator(mode="after")
    def check_mandatory(self) -> ExecutionConfig:
        # These three gates are mandatory and may not be configured away.
        if not self.require_risk_approval:
            raise ConfigError("require_risk_approval must stay true (mandatory safety gate).")
        if not self.require_valid_market_data:
            raise ConfigError("require_valid_market_data must stay true (mandatory safety gate).")
        if not self.require_approved_model:
            raise ConfigError("require_approved_model must stay true (mandatory safety gate).")
        return self


class RiskConfig(BaseModel):
    model_config = _strict()

    initial_equity_inr: float = Field(
        default=20_000, ge=MIN_INITIAL_EQUITY_INR, le=MAX_INITIAL_EQUITY_INR
    )
    currency: Literal["INR"] = BASE_CURRENCY  # type: ignore[assignment]
    risk: RiskLimits = Field(default_factory=RiskLimits)
    trading: TradingFlags = Field(default_factory=TradingFlags)
    strategies: StrategyFlags = Field(default_factory=StrategyFlags)
    execution: ExecutionConfig = Field(default_factory=ExecutionConfig)


class Settings(BaseModel):
    model_config = _strict()

    app: AppConfig = Field(default_factory=AppConfig)
    risk: RiskConfig = Field(default_factory=RiskConfig)


def default_config_dir() -> Path:
    """<repo-root>/config, derived from this file's location (src/quantedge/core).

    Falls back to ./config or /app/config for site-packages (container)
    installs where parents[3] is not the project root."""
    env_dir = os.environ.get("QUANTEDGE_CONFIG_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    candidates = (
        Path(__file__).resolve().parents[3] / "config",
        Path.cwd() / "config",
        Path("/app/config"),
    )
    for cand in candidates:
        if (cand / "app.yaml").is_file():
            return cand
    return Path(__file__).resolve().parents[3] / "config"


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ConfigError(f"Config file not found: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in {path}: {exc}") from exc
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ConfigError(f"Config root must be a mapping in {path}")
    return data


def load_settings(config_dir: Path | str | None = None) -> Settings:
    """Load and validate app.yaml + risk.yaml. Raises ConfigError on any problem."""
    base = Path(config_dir) if config_dir is not None else default_config_dir()
    try:
        app = AppConfig.model_validate(_load_yaml(base / "app.yaml"))
        risk = RiskConfig.model_validate(_load_yaml(base / "risk.yaml"))
    except ConfigError:
        raise
    except Exception as exc:  # pydantic ValidationError and friends
        raise ConfigError(f"Invalid configuration in {base}: {exc}") from exc

    if app.live_trading_enabled or risk.trading.live_trading_enabled:
        raise ConfigError("Live trading enabled in config; rejected fail-closed (Phase 1).")
    if risk.trading.scalping_enabled or risk.strategies.scalping_enabled:
        raise ConfigError("Scalping enabled in config; rejected fail-closed (Phase 1).")
    return Settings(app=app, risk=risk)
