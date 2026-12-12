"""Config loading and fail-closed safety validation."""

from pathlib import Path

import pytest
import yaml

from quantedge.core.config import load_settings
from quantedge.core.exceptions import ConfigError


def _write(tmp_path: Path, app: dict, risk: dict) -> Path:
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "app.yaml").write_text(yaml.safe_dump(app), encoding="utf-8")
    (cfg / "risk.yaml").write_text(yaml.safe_dump(risk), encoding="utf-8")
    return cfg


BASE_APP = {
    "app_name": "QuantEdge AI",
    "environment": "dev",
    "log_level": "INFO",
    "exchange_timezone": "Asia/Kolkata",
    "canonical_timezone": "UTC",
    "live_trading_enabled": False,
    "paper_trading_enabled": True,
}

BASE_RISK = {
    "initial_equity_inr": 20000,
    "currency": "INR",
    "risk": {
        "risk_per_trade": 0.0025,
        "max_risk_per_trade": 0.005,
        "max_daily_loss": 0.01,
        "max_weekly_loss": 0.02,
        "max_drawdown": 0.05,
        "max_open_positions": 2,
    },
    "trading": {
        "leverage_enabled": False,
        "derivatives_enabled": False,
        "live_trading_enabled": False,
        "paper_trading_enabled": True,
        "scalping_enabled": False,
    },
    "strategies": {
        "intraday_enabled": True,
        "swing_enabled": True,
        "positional_enabled": False,
        "scalping_enabled": False,
    },
    "execution": {
        "broker": "paper",
        "require_risk_approval": True,
        "require_valid_market_data": True,
        "require_approved_model": True,
    },
}


def test_load_shipped_config():
    settings = load_settings()
    assert settings.app.environment == "dev"
    assert settings.app.live_trading_enabled is False
    assert settings.risk.initial_equity_inr == 20000
    assert settings.risk.risk.risk_per_trade == 0.0025
    assert settings.risk.execution.broker == "paper"


def test_missing_config_dir_rejected(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_settings(tmp_path / "does-not-exist")


def test_live_trading_rejected_in_app(tmp_path):
    app = {**BASE_APP, "live_trading_enabled": True}
    with pytest.raises(ConfigError):
        load_settings(_write(tmp_path, app, BASE_RISK))


def test_live_trading_rejected_in_risk(tmp_path):
    risk = yaml.safe_load(yaml.safe_dump(BASE_RISK))
    risk["trading"]["live_trading_enabled"] = True
    with pytest.raises(ConfigError):
        load_settings(_write(tmp_path, BASE_APP, risk))


def test_scalping_rejected(tmp_path):
    risk = yaml.safe_load(yaml.safe_dump(BASE_RISK))
    risk["trading"]["scalping_enabled"] = True
    with pytest.raises(ConfigError):
        load_settings(_write(tmp_path, BASE_APP, risk))


def test_leverage_rejected(tmp_path):
    risk = yaml.safe_load(yaml.safe_dump(BASE_RISK))
    risk["trading"]["leverage_enabled"] = True
    with pytest.raises(ConfigError):
        load_settings(_write(tmp_path, BASE_APP, risk))


def test_risk_per_trade_above_max_rejected(tmp_path):
    risk = yaml.safe_load(yaml.safe_dump(BASE_RISK))
    risk["risk"]["risk_per_trade"] = 0.01  # > max_risk_per_trade 0.005
    with pytest.raises(ConfigError):
        load_settings(_write(tmp_path, BASE_APP, risk))


def test_mandatory_gate_cannot_be_disabled(tmp_path):
    risk = yaml.safe_load(yaml.safe_dump(BASE_RISK))
    risk["execution"]["require_risk_approval"] = False
    with pytest.raises(ConfigError):
        load_settings(_write(tmp_path, BASE_APP, risk))


def test_unknown_key_rejected(tmp_path):
    app = {**BASE_APP, "surprise_key": 1}
    with pytest.raises(ConfigError):
        load_settings(_write(tmp_path, app, BASE_RISK))
