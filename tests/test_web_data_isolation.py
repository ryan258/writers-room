"""Regression for artifact route tests operating on a disposable checkout."""

import os
from pathlib import Path
import subprocess
import sys


def test_artifact_routes_preserve_existing_checkout_files(tmp_path):
    root = Path(__file__).resolve().parents[1]
    checkout = tmp_path / "checkout"
    for directory in ("lib", "web"):
        for source in (root / directory).rglob("*"):
            relative = source.relative_to(root)
            if (not source.is_file() or source.is_symlink()
                    or source.suffix not in {".py", ".html", ".css", ".js"}
                    or any(part.startswith(".") or part == "__pycache__" for part in relative.parts)):
                continue
            target = checkout / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read_bytes())
    for name in ("conftest.py", "test_web_app.py"):
        target = checkout / "tests" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((root / "tests" / name).read_bytes())

    sentinels = {}
    for name in (
        "transcripts/test_latest_brief.html",
        "final/test_latest_final.md",
        "transcripts/test_latest_run-report.md",
    ):
        path = checkout / name
        path.parent.mkdir(parents=True, exist_ok=True)
        sentinels[path] = b"Synthetic existing artifact: keep these bytes.\n"
        path.write_bytes(sentinels[path])
    # Stop dotenv's ancestor search even on versions predating its disabled flag.
    (checkout / ".env").write_text("# Synthetic checkout; no credentials.\n", encoding="utf-8")
    (checkout / "sitecustomize.py").write_text(
        "import sys\n"
        "def no_network(event, args):\n"
        "    if event in {'socket.connect', 'socket.getaddrinfo'}:\n"
        "        raise RuntimeError('Network is disabled in artifact isolation test')\n"
        "sys.addaudithook(no_network)\n",
        encoding="utf-8",
    )
    env = {
        "PATH": os.defpath,
        "PYTHONPATH": str(checkout),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
        "PYTHON_DOTENV_DISABLED": "1",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "WRITERS_ROOM_SKIP_API_VALIDATION": "1",
        "OPENROUTER_API_KEY": "sk-or-v1-test-token",
    }
    tests = [
        "tests/test_web_app.py::test_latest_brief_route_returns_html",
        "tests/test_web_app.py::test_latest_final_draft_route_returns_markdown",
        "tests/test_web_app.py::test_latest_run_report_route_returns_markdown",
    ]
    result = subprocess.run(
        [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests],
        cwd=checkout, env=env, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    for path, expected in sentinels.items():
        assert path.is_file(), f"Artifact route test deleted existing {path.name}"
        assert path.read_bytes() == expected, f"Artifact route test overwrote existing {path.name}"
