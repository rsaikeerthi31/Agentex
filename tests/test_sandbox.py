"""Runs code in the real Docker sandbox. Skipped when Docker is not ready."""
import shutil
from pathlib import Path

import pytest

from app import sandbox
from app.config import settings

ISOLATION = '''
import os, socket, pytest

def test_no_internet():
    with pytest.raises(OSError):
        socket.create_connection(("1.1.1.1", 53), timeout=3)

def test_not_root_and_system_is_read_only():
    assert os.getuid() != 0
    with pytest.raises(OSError):
        open("/usr/x", "w")

def test_no_keys_or_docker_access():
    assert not os.path.exists("/var/run/docker.sock")
    assert not [name for name in os.environ if name.startswith(("GROQ", "ANTHROPIC", "LOGFIRE", "DATABASE"))]
'''


@pytest.fixture(autouse=True)
def docker(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "test")  # leaves demo mode; nothing is sent
    monkeypatch.setattr(settings, "sandbox", "docker")
    if reason := sandbox.cannot_start():
        pytest.skip(reason)


def test_real_application_passes(tmp_path):
    demo = Path(__file__).parent.parent / "demo_app"
    shutil.copytree(demo, tmp_path / "app", ignore=shutil.ignore_patterns("__pycache__"))
    result = sandbox.run_tests(tmp_path / "app")
    assert result.passed and "9 passed" in result.output, result.output


def test_failing_code_is_reported(tmp_path):
    (tmp_path / "test_a.py").write_text("def test_a():\n    assert 1 == 2\n")
    result = sandbox.run_tests(tmp_path)
    assert not result.passed and "1 failed" in result.output


def test_code_is_isolated(tmp_path):
    (tmp_path / "test_a.py").write_text(ISOLATION)
    result = sandbox.run_tests(tmp_path)
    assert result.passed, result.output
