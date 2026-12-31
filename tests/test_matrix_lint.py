"""scripts/test-matrix.sh --lint (G-18): after its suite, the py3.12 environment installs the linters at the versions
LINT_DEPS pins and runs `ruff check src tests scripts`, which is required (a finding, or linters that cannot be
installed, fails the run), and `mypy src/headrace`, whose last line is reported and never fails the run; their lines
follow the environment's summary line, with or without --jobs, and without the option nothing of it happens.

The script runs with stand-ins on PATH, as in tests/test_matrix_coverage.py: a `uv` that records each install and
makes each environment's `bin/python`, and that interpreter, which records its arguments and prints the output given
for its environment or tool. No environment is built and no tool runs."""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from _matrix_jobs import SCRIPT, _bashes

pytestmark = pytest.mark.skipif(os.name != "posix" or not _bashes(), reason="the matrix script is a bash script")

VERSIONS = ("3.10", "3.11", "3.12", "3.13", "3.14", "3.15")
SUITE = "-m pytest -q -p no:cacheprovider -rfEsx --basetemp={work}/tmp/{name}/pytest"  # MX-1: a root per lane
RUFF = "-m ruff check --no-cache src tests scripts"
MYPY_LAST = "Found 2070 errors in 208 files (checked 316 source files)"
UV = """#!/bin/sh
if [ "$1" = venv ]; then
  mkdir -p "$4/bin"; cp "$STANDIN" "$4/bin/python"; chmod +x "$4/bin/python"
else
  name=$(basename "$(dirname "$(dirname "$5")")"); shift 5; echo "install $name $*" >> "$CALLS"
  case "$*" in ruff*) if [ -f "$NO_INSTALL" ]; then echo "error: offline: $*" >&2; exit 2; fi ;; esac
fi
"""
PYTHON = """#!/bin/sh
case "$2" in */tests/_timed.py) exit 0 ;; esac  # no test of measured time is listed
case "$2" in */scripts/matrix_skips.py) exec "$REAL_PYTHON" "$@" ;; esac  # the tables at the end, read by the script
name=$(basename "$(dirname "$(dirname "$0")")")
echo "run $name $*" >> "$CALLS"
case "$*" in
  "-m ruff"*) cat "$OUTS/ruff.out"; exit "$(cat "$OUTS/ruff.code")" ;;
  "-m mypy"*) printf 'src/headrace/a.py:1: error: wrong  [misc]\\n%s\\n' "$MYPY_LAST"; exit 1 ;;
  *) cat "$OUTS/$name.out"; exit "$(cat "$OUTS/$name.code")" ;;
esac
"""


# This module's own matrix (a runner) takes the place of the one of conftest.py (the toy) for this module
@pytest.fixture(params=_bashes())
def matrix(request, tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "uv").write_text(UV, encoding="utf-8")
    (bin_dir / "uv").chmod(0o755)
    (tmp_path / "python").write_text(PYTHON, encoding="utf-8")
    (tmp_path / "outs").mkdir()
    for version in VERSIONS:
        _output(tmp_path, f"py{version}", "8 passed in 0.10s\n", 0)
    _output(tmp_path, "ruff", "All checks passed!\n", 0)
    env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}", "STANDIN": str(tmp_path / "python"),
           "HEADRACE_MATRIX_DIR": str(tmp_path / "work"), "CALLS": str(tmp_path / "calls"), "OUTS": str(tmp_path / "outs"),
           "NO_INSTALL": str(tmp_path / "no-install"), "MYPY_LAST": MYPY_LAST, "REAL_PYTHON": sys.executable}
    env.pop("HEADRACE_PRIVATE_TERMS", None)
    env.pop("HEADRACE_TEST_PARSE_ISOLATION", None)

    def run(*args):
        (tmp_path / "calls").write_text("", encoding="utf-8")
        shutil.rmtree(tmp_path / "work", ignore_errors=True)
        done = subprocess.run([request.param, str(SCRIPT), *args], env=env, capture_output=True, text=True,
                              timeout=120)
        return done, (tmp_path / "calls").read_text(encoding="utf-8").splitlines()
    run.base = tmp_path
    return run


def _output(base: Path, name: str, text: str, code: int) -> None:
    (base / "outs" / f"{name}.out").write_text(text, encoding="utf-8")
    (base / "outs" / f"{name}.code").write_text(str(code), encoding="utf-8")


def _pins() -> str:
    text = SCRIPT.read_text(encoding="utf-8")
    return " ".join(re.findall(r'"([^"]+)"', re.search(r"^LINT_DEPS=\(([^)]*)\)", text, re.M).group(1)))


def _lane(lines):
    position = lines.index(f"{'py3.12':<10} 8 passed in 0.10s")
    return lines[position + 1:position + 3]


def test_without_the_option_no_linter_runs(matrix):
    done, calls = matrix()
    assert done.returncode == 0 and done.stderr == ""
    assert not [call for call in calls if "ruff" in call or "mypy" in call]
    assert "ruff" not in done.stdout and "mypy" not in done.stdout


@pytest.mark.parametrize("jobs", [(), ("--jobs=3",)], ids=["serial", "jobs-3"])
def test_the_lint_lane_runs_ruff_and_reports_mypy_after_its_suite(matrix, jobs):
    done, calls = matrix("--lint", *jobs)
    work = matrix.base / "work"
    assert done.returncode == 0, done.stdout + done.stderr
    assert [call for call in calls if call.startswith("run py3.12 ")] == [
        f"run py3.12 {SUITE.format(work=work, name='py3.12')}", f"run py3.12 {RUFF}", f"run py3.12 -m mypy --cache-dir {work}/mypy-cache src/headrace"]
    assert f"install py3.12 {_pins()}" in calls
    assert not [call for call in calls if (" -m ruff" in call or " -m mypy" in call) and " py3.12 " not in call]
    lines = done.stdout.splitlines()
    assert _lane(lines) == ["  ruff: no findings", f"  mypy (reported, not required): {MYPY_LAST}"]
    assert [line.split()[0] for line in lines if not line.startswith(" ")] == [f"py{v}" for v in VERSIONS] + [
        "timing", "skips", "tests"]


@pytest.mark.parametrize("jobs", [(), ("--jobs=3",)], ids=["serial", "jobs-3"])
def test_a_ruff_finding_fails_the_run_and_names_its_log(matrix, jobs):
    _output(matrix.base, "ruff", "src/headrace/a.py:1:8: F401 [*] `os` imported but unused\nFound 1 error.\n"
            "[*] 1 fixable with the `--fix` option.\n", 1)
    done, calls = matrix("--lint", *jobs)
    log = matrix.base / "work" / "logs" / "py3.12.ruff.log"
    assert done.returncode == 1
    assert _lane(done.stdout.splitlines()) == [f"  ruff failed (Found 1 error.): see {log}",
                                              f"  mypy (reported, not required): {MYPY_LAST}"]
    assert "F401" in log.read_text(encoding="utf-8")


@pytest.mark.parametrize("jobs", [(), ("--jobs=3",)], ids=["serial", "jobs-3"])
def test_linters_that_cannot_be_installed_fail_the_run(matrix, jobs):
    (matrix.base / "no-install").write_text("", encoding="utf-8")
    done, calls = matrix("--lint", *jobs)
    log = matrix.base / "work" / "logs" / "py3.12.ruff.log"
    assert done.returncode == 1
    assert not [call for call in calls if call.startswith("run ") and ("ruff" in call or "mypy" in call)]
    lines = done.stdout.splitlines()
    position = lines.index(f"{'py3.12':<10} 8 passed in 0.10s")
    assert lines[position + 1] == f"  ruff not run: the linters could not be installed: see {log}"
    assert not lines[position + 2].startswith(" ")


def test_mypy_errors_alone_do_not_fail_the_run(matrix):
    done, _ = matrix("--lint")
    assert done.returncode == 0
    assert f"  mypy (reported, not required): {MYPY_LAST}" in done.stdout.splitlines()


@pytest.mark.parametrize("jobs", [(), ("--jobs=3",)], ids=["serial", "jobs-3"])
def test_a_failing_suite_still_gets_its_lint_lines(matrix, jobs):
    _output(matrix.base, "py3.12", "1 failed, 7 passed in 0.10s\n", 1)
    done, _ = matrix("--lint", *jobs)
    lines = done.stdout.splitlines()
    position = lines.index(f"{'py3.12':<10} 1 failed, 7 passed in 0.10s")
    assert done.returncode == 1
    assert lines[position + 1:position + 3] == ["  ruff: no findings", f"  mypy (reported, not required): {MYPY_LAST}"]
