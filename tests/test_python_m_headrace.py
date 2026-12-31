"""`python -m headrace` (feature wishes of 2026-11-20, ruling A15): src/headrace/__main__.py runs headrace.cli.main and
exits with its return value, so it behaves as the headrace command."""
import os
import subprocess
import sys
from pathlib import Path

import headrace

SRC = Path(__file__).resolve().parents[1] / "src"


def python_m_headrace(*args, cwd):
    env = {**os.environ, "PYTHONPATH": str(SRC), "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, "-m", "headrace", *args], capture_output=True, text=True, env=env, cwd=cwd,
                          timeout=120)


def test_python_m_headrace_prints_the_version(tmp_path):
    proc = python_m_headrace("--version", cwd=tmp_path)
    assert (proc.returncode, proc.stdout.strip()) == (0, f"headrace {headrace.__version__}")


def test_a_failing_check_exits_with_1(tmp_path):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    (tmp_path / "bad.py").write_text("def f(:\n", encoding="utf-8")
    proc = python_m_headrace("check", "bad.py", cwd=tmp_path)
    assert proc.returncode == 1 and "Verdict: ❌ does not pass" in proc.stdout
