"""scripts/test-matrix.sh --coverage (G-19): the py3.12 environment runs its suite under coverage.py, and when the suite
passes, the JSON report of coverage.py becomes a record in docs/COVERAGE.md (scripts/coverage_record.py); every other
environment runs as without the option, and without the option nothing of it happens.

The script runs with stand-ins on PATH, as in tests/test_matrix_jobs.py: a `uv` that records each install and makes
each environment's `bin/python`, and that interpreter, which records its arguments and COVERAGE_FILE and prints the
output given for its environment. No environment is built, no suite runs, and nothing is written into docs/."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from _matrix_jobs import SCRIPT, _bashes

pytestmark = pytest.mark.skipif(os.name != "posix" or not _bashes(), reason="the matrix script is a bash script")

VERSIONS = ("3.10", "3.11", "3.12", "3.13", "3.14", "3.15")
SUITE = "-m pytest -q -p no:cacheprovider -rfEsx --basetemp={work}/tmp/{name}/pytest"  # MX-1: a root per lane
TABLES = [f"skips by reason: none in the {len(VERSIONS)} lanes read", "tests run in no lane (skipped in every lane): none"]
UV = """#!/bin/sh
if [ "$1" = venv ]; then
  mkdir -p "$4/bin"; cp "$STANDIN" "$4/bin/python"; chmod +x "$4/bin/python"
else
  name=$(basename "$(dirname "$(dirname "$5")")"); shift 5; echo "install $name $*" >> "$CALLS"
  case "$*" in coverage*) if [ -f "$NO_INSTALL" ]; then echo "error: offline: $*" >&2; exit 2; fi ;; esac
fi
"""
PYTHON = """#!/bin/sh
case "$2" in */tests/_timed.py) cat "$TIMED" 2>/dev/null; exit 0 ;; esac  # the tests of measured time (none by default)
case "$2" in */scripts/matrix_skips.py) exec "$REAL_PYTHON" "$@" ;; esac  # the tables at the end, read by the script
name=$(basename "$(dirname "$(dirname "$0")")")
echo "run $name [$COVERAGE_FILE] $*" >> "$CALLS"
case "$*" in
  *coverage_record.py*) echo "lines 81.2 %, branches 70.4 %: recorded in docs/COVERAGE.md" ;;
  *"coverage json"*) ;;
  "-c import coverage") if [ -f "$NO_MODULE" ]; then echo "ModuleNotFoundError: No module named 'coverage'" >&2; exit 1; fi ;;
  *) cat "$OUTS/$name.out"
     # a run alone (HEADRACE_TIMED_RESULTS=1): the conftest's result line for each test named (review N1: items)
     if [ "$HEADRACE_TIMED_RESULTS" = 1 ]; then for a in "$@"; do case "$a" in tests/*) printf 'timed-result\tpassed\t%s\t\n' "$a" ;; esac; done; fi
     exit "$(cat "$OUTS/$name.code")" ;;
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
    env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}", "STANDIN": str(tmp_path / "python"),
           "HEADRACE_MATRIX_DIR": str(tmp_path / "work"), "CALLS": str(tmp_path / "calls"), "OUTS": str(tmp_path / "outs"),
           "REAL_PYTHON": sys.executable,
           "NO_INSTALL": str(tmp_path / "no-install"), "NO_MODULE": str(tmp_path / "no-module"),
           "TIMED": str(tmp_path / "timed")}
    env.pop("HEADRACE_PRIVATE_TERMS", None)
    env.pop("HEADRACE_TEST_PARSE_ISOLATION", None)
    env.pop("COVERAGE_FILE", None)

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


def _suite(base: Path, name: str) -> str:
    return SUITE.format(work=base / "work", name=name)


def _plain(base: Path, name: str) -> str:
    return f"run {name} [] {_suite(base, name)}"


def test_without_the_option_every_environment_runs_its_plain_suite(matrix):
    done, calls = matrix()
    assert done.returncode == 0 and done.stderr == ""
    assert [call for call in calls if call.startswith("run ")] == [_plain(matrix.base, f"py{v}") for v in VERSIONS]
    assert all("coverage" not in call for call in calls)
    assert "coverage" not in done.stdout


@pytest.fixture
def outer_coverage_file(monkeypatch, tmp_path):
    """COVERAGE_FILE set in the environment of the test run, as the coverage lane itself sets it; requested before
    matrix, so the fixture's environment is built after it is set"""
    monkeypatch.setenv("COVERAGE_FILE", str(tmp_path / "outer.coverage"))


def test_a_coverage_file_of_the_test_run_does_not_reach_the_script(outer_coverage_file, matrix):
    done, calls = matrix("--coverage")
    data = f"{matrix.base / 'work'}/logs/py3.12.coverage"
    assert done.returncode == 0, done.stderr
    assert [call for call in calls if call.startswith("run ") and not call.startswith("run py3.12 ")] == \
        [_plain(matrix.base, f"py{v}") for v in VERSIONS if v != "3.12"]
    assert [call for call in calls if call.startswith("run py3.12 ")][:2] == [
        "run py3.12 [] -c import coverage", f"run py3.12 [{data}] -m coverage run --branch --source=src/headrace {_suite(matrix.base, 'py3.12')}"]


@pytest.mark.parametrize("jobs", [(), ("--jobs=3",)], ids=["serial", "jobs-3"])
def test_the_coverage_lane_runs_under_coverage_and_records_the_figures(matrix, jobs):
    done, calls = matrix("--coverage", *jobs)
    work = matrix.base / "work"
    data = f"{work}/logs/py3.12.coverage"
    assert done.returncode == 0, done.stderr
    lane = [call for call in calls if call.startswith("run py3.12 ")]
    assert lane == ["run py3.12 [] -c import coverage",
                    f"run py3.12 [{data}] -m coverage run --branch --source=src/headrace {_suite(matrix.base, 'py3.12')}",
                    f"run py3.12 [{data}] -m coverage json -q -o {data}.json",
                    f"run py3.12 [{data}] scripts/coverage_record.py {data}.json --output docs/COVERAGE.md"]
    others = sorted(call for call in calls if call.startswith("run ") and not call.startswith("run py3.12 "))
    assert others == sorted(_plain(matrix.base, f"py{v}") for v in VERSIONS if v != "3.12")
    installs = [call for call in calls if call.startswith("install ")]
    assert [call for call in installs if "coverage" in call] == ["install py3.12 coverage>=7.4"]
    assert installs.count(f"install py3.12 {_deps()}") == 1
    lines = done.stdout.splitlines()
    # review L3 of 322d96bc: the record is made after the timed tests ran alone, so its line follows the timing line
    assert lines[-4:-2] == [f"{'timing':<10} PASS 0 tests alone in py3.12, none to run",
                            "  coverage: lines 81.2 %, branches 70.4 %: recorded in docs/COVERAGE.md"]
    assert lines[-2:] == TABLES  # the two tables come last
    assert len(lines) == len(VERSIONS) + 4  # and the timing line and the two tables


def test_a_failing_coverage_lane_records_nothing(matrix):
    _output(matrix.base, "py3.12", "1 failed, 7 passed in 0.10s\n", 1)
    done, calls = matrix("--coverage")
    assert done.returncode == 1
    assert [call for call in calls if call.startswith("run py3.12 ")] == [
        "run py3.12 [] -c import coverage",
        f"run py3.12 [{matrix.base / 'work'}/logs/py3.12.coverage] -m coverage run --branch --source=src/headrace {_suite(matrix.base, 'py3.12')}"]
    assert "  coverage not recorded: the suite did not pass" in done.stdout.splitlines()


@pytest.mark.parametrize("jobs", [(), ("--jobs=3",)], ids=["serial", "jobs-3"])
@pytest.mark.parametrize("missing", ["no-install", "no-module"])
def test_without_coverage_py_the_lane_says_so_and_the_other_lanes_run(matrix, missing, jobs):
    (matrix.base / missing).write_text("", encoding="utf-8")
    done, calls = matrix("--coverage", *jobs)
    log = matrix.base / "work" / "logs" / "py3.12.log"
    assert done.returncode == 1
    assert sorted(call for call in calls if call.startswith("run ") and "pytest" in call) == sorted(
        _plain(matrix.base, f"py{v}") for v in VERSIONS if v != "3.12")
    lines = done.stdout.splitlines()
    assert (f"{'py3.12':<10} coverage.py could not be installed or imported in py3.12, so its suite did "
            f"not run: see {log}") in lines
    assert lines[-4] == "  coverage not recorded: coverage.py could not be installed or imported"  # after the timing line
    assert lines[-3:] == [f"skips by reason: none in the {len(VERSIONS) - 1} lanes read",
                          "  not read: py3.12 (the log ends without pytest's summary line)",
                          "tests run in no lane (skipped in every lane): not made, since not every lane was read"]
    assert [line.split()[0] for line in lines if not line.startswith(" ")] == [f"py{v}" for v in VERSIONS] + [
        "timing", "skips", "tests"]


def _deps() -> str:
    return "pytest>=7 pyyaml>=5.1 setuptools>=77 tomli>=1.1; python_version<'3.11'"


@pytest.mark.parametrize("jobs", [(), ("--jobs=3",)], ids=["serial", "jobs-3"])
def test_the_timed_tests_run_alone_in_the_coverage_lane_too_and_count_in_the_record(matrix, jobs):
    """Review L3 of 322d96bc: the lanes leave the timed tests out, so after they ran alone the coverage lane runs them
    once more under coverage.py, appending to its data, before the record is made"""
    (matrix.base / "timed").write_text("tests/test_t.py::test_x\n", encoding="utf-8")
    done, calls = matrix("--coverage", *jobs)
    work = matrix.base / "work"
    data = f"{work}/logs/py3.12.coverage"
    assert done.returncode == 0, done.stdout + done.stderr
    tail = [call for call in calls if call.startswith("run py3.12 ")][2:]
    assert tail == [
        f"run py3.12 [] -m pytest -q -p no:cacheprovider -rfEsx --basetemp={work}/tmp/timing/pytest tests/test_t.py::test_x",
        f"run py3.12 [{data}] -m coverage run --append --branch --source=src/headrace -m pytest -q -p no:cacheprovider "
        f"-rfEsx --basetemp={work}/tmp/timing-coverage/pytest tests/test_t.py::test_x",
        f"run py3.12 [{data}] -m coverage json -q -o {data}.json",
        f"run py3.12 [{data}] scripts/coverage_record.py {data}.json --output docs/COVERAGE.md"]
    assert done.stdout.splitlines()[-4:] == [f"{'timing':<10} PASS 1 test alone in py3.12 (1 of 3 runs)",
                                             "  coverage: lines 81.2 %, branches 70.4 %: recorded in docs/COVERAGE.md",
                                             *TABLES]
    assert not (work / "tmp").exists()


def test_the_coverage_documents_say_the_timed_tests_count():
    root = SCRIPT.parent.parent
    assert "the tests of measured time, which the lanes leave out, run once more alone in that environment under " \
           "coverage.py" in (root / "docs" / "COVERAGE.md").read_text(encoding="utf-8")
    assert "the timed tests run once more alone in `py3.12` under coverage.py" in \
           (root / "docs" / "TESTING.md").read_text(encoding="utf-8")
