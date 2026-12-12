"""CLI (system health/config) and hardware detection."""

import json
import platform
import sys

from quantedge.core.hardware import detect_environment
from quantedge.main import main


def test_version(capsys):
    assert main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == "0.1.0"


def test_no_command_returns_2(capsys):
    assert main([]) == 2


def test_system_health_ok(capsys):
    assert main(["system", "health"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "ok"
    assert report["live_trading_enabled"] is False
    assert report["environment_check"]["python_version"] == platform.python_version()


def test_system_config_ok(capsys):
    assert main(["system", "config"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["app"]["environment"] == "dev"
    assert data["risk"]["trading"]["live_trading_enabled"] is False


def test_system_health_bad_config_dir(tmp_path, capsys):
    assert main(["--config-dir", str(tmp_path), "system", "health"]) == 2
    assert "CONFIG ERROR" in capsys.readouterr().err


def test_detect_environment_shape():
    env = detect_environment()
    assert env["python_version"] == platform.python_version()
    assert env["python_executable"] == sys.executable
    assert "disk" in env and "free_gb" in env["disk"]
    # gpu may be None on machines without nvidia-smi; shape must still hold
    assert env["gpu"] is None or "name" in env["gpu"]
