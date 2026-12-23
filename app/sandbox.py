"""Runs the generated project's tests, isolated in Docker."""
import io
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import uuid
from pathlib import Path

from app.config import settings
from app.schemas import TestResult

MAX_OUTPUT = 12000


def problem() -> str | None:
    """Explain why code can't be run right now, or return None if all is well."""
    if settings.demo_mode or settings.sandbox == "local":
        return None  # the demo app is our own trusted code
    if not shutil.which("docker"):
        return "Docker is not installed. It is needed to run generated code safely."
    try:
        check = subprocess.run(["docker", "image", "inspect", settings.sandbox_image],
                               capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        return "Docker is not responding. Start Docker Desktop and try again."
    if check.returncode:
        if "no such image" in check.stderr.lower():
            return f"Sandbox image missing. Run: docker build -t {settings.sandbox_image} sandbox"
        return "Docker is not running. Start Docker Desktop and try again."
    return None


def cannot_start() -> str | None:
    """Like problem(), but also starts a real container. Slower, so it is only used before a new project."""
    if (reason := problem()) or settings.demo_mode or settings.sandbox == "local":
        return reason
    name = f"ai-team-check-{uuid.uuid4().hex[:12]}"
    try:
        check = subprocess.run(["docker", "run", "--rm", "--name", name, "--network", "none",
                                settings.sandbox_image, "true"],
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        return "Docker is open but cannot start containers. Restart Docker Desktop, or your computer, and try again."
    if check.returncode:
        return "Docker could not start the sandbox: " + check.stderr.decode(errors="replace")[-300:]
    return None


def run_tests(folder: Path) -> TestResult:
    if reason := problem():
        raise RuntimeError(reason)
    if settings.demo_mode or settings.sandbox == "local":
        return _run_local(folder)
    return _run_docker(folder)


def _result(code: int, output: bytes) -> TestResult:
    text = output.decode("utf-8", errors="replace").replace("\r\n", "\n").strip()
    if code == 5:
        text += "\nNo tests were found."
    return TestResult(passed=code == 0, output=text[-MAX_OUTPUT:])


def _run_docker(folder: Path) -> TestResult:
    # Files are piped in as a tar archive, so the container never sees the host's disk.
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w") as tar:
        for item in folder.iterdir():  # not the folder itself: the container may not change /work's settings
            tar.add(item, arcname=item.name)
    name = f"ai-team-{uuid.uuid4().hex[:12]}"
    command = [
        "docker", "run", "--rm", "-i", "--name", name,
        "--network", "none", "--memory", "512m", "--cpus", "1", "--pids-limit", "128",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--read-only", "--tmpfs", "/work:mode=1777,size=128m", "--tmpfs", "/tmp:size=64m",
        settings.sandbox_image,
        "sh", "-c", "tar xf - --no-same-owner -C /work || exit 125; python -m pytest -q --tb=short -p no:cacheprovider",
    ]
    try:
        done = subprocess.run(command, input=archive.getvalue(), stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=settings.test_timeout)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        return TestResult(passed=False, output=f"Tests timed out after {settings.test_timeout} seconds.")
    if done.returncode in (125, 126, 127):  # Docker itself failed, not the tests
        raise RuntimeError("The sandbox could not start: " + done.stdout.decode(errors="replace")[-500:])
    return _result(done.returncode, done.stdout)


def _run_local(folder: Path) -> TestResult:
    """No isolation. Used for the built-in demo, or when SANDBOX=local is set on purpose."""
    safe = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME", "USERPROFILE", "LANG")
    env = {k: v for k, v in os.environ.items() if k.upper() in safe}  # no API keys
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        copy = Path(temp) / "project"
        shutil.copytree(folder, copy)
        try:
            done = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider"],
                cwd=copy, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, timeout=settings.test_timeout)
        except subprocess.TimeoutExpired:
            return TestResult(passed=False, output=f"Tests timed out after {settings.test_timeout} seconds.")
    return _result(done.returncode, done.stdout)
