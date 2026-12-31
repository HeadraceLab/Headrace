"""scripts/test-matrix.sh keeps what failed.

Each environment's whole pytest output is written to $WORK/logs/<name>.log; the summary line stays the last line of
that output, and the lines of pytest's short summary that start with `FAILED ` or `ERROR ` are printed under it,
indented by two spaces, at most 20 of them (then `  ... and N more`), followed by `  full output: <log>`. An
environment without such lines prints its summary line only, and the exit status is non-zero when any environment
fails.

The script is run with a stand-in `uv` on PATH that creates each environment's `bin/python` as a stand-in
interpreter, so no environment is built and no test suite runs; HEADRACE_MATRIX_DIR points the work directory at this
test's temporary directory. The container part is checked on the script's text.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "test-matrix.sh"
BASH = shutil.which("bash")

FAILING = ("....F..F\n"
           "=========================== short test summary info ============================\n"
           "FAILED tests/test_a.py::test_one - AssertionError: one\n"
           "FAILED tests/test_b.py::test_two - ValueError: two\n"
           "2 failed, 6 passed in 0.10s\n")
PASSING = "........\n8 passed in 0.10s\n"
MANY = ("E" * 23 + "\n=========================== short test summary info ============================\n"
        + "".join(f"ERROR tests/test_c.py::test_{i} - OSError\n" for i in range(23))
        + "23 errors in 0.20s\n")

UV = """#!/bin/sh
# stand-in uv: "uv venv -q --allow-existing DIR -p VERSION" makes DIR/bin/python; everything else succeeds
if [ "$1" = venv ]; then
  mkdir -p "$4/bin"
  cp "$STANDIN_PYTHON" "$4/bin/python"
  chmod +x "$4/bin/python"
fi
exit 0
"""


def _python(outputs):
    cases = "".join(f"  */{name}/bin/python) cat '{path}'; exit {code} ;;\n" for name, (path, code) in outputs.items())
    # no test of measured time is listed (tests/_timed.py), so only the six blocks, the timing line and the two tables
    # (the real scripts/matrix_skips.py) are printed
    return (f'#!/bin/sh\ncase "$2" in */tests/_timed.py) exit 0 ;; */scripts/matrix_skips.py) exec "$REAL_PYTHON" "$@" ;; '
            f'esac\ncase "$0" in\n{cases}esac\n')


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    if os.name != "posix" or BASH is None:
        pytest.skip("the matrix script is a bash script")
    base = tmp_path_factory.mktemp("matrix")
    outputs = {}
    for name, text, code in (("py3.10", FAILING, 1), ("py3.11", PASSING, 0), ("py3.12", PASSING, 0),
                             ("py3.13", MANY, 1), ("py3.14", PASSING, 0), ("py3.15", PASSING, 0)):
        path = base / f"{name}.out"
        path.write_text(text, encoding="utf-8")
        outputs[name] = (path, code)
    bin_dir = base / "bin"
    bin_dir.mkdir()
    (bin_dir / "uv").write_text(UV, encoding="utf-8")
    (bin_dir / "uv").chmod(0o755)
    (base / "python").write_text(_python(outputs), encoding="utf-8")
    work = base / "work"
    env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}",
           "HEADRACE_MATRIX_DIR": str(work), "STANDIN_PYTHON": str(base / "python"), "REAL_PYTHON": sys.executable}
    done = subprocess.run([BASH, str(SCRIPT)], env=env, capture_output=True, text=True, timeout=60)
    return done, work


def test_the_names_of_the_failed_tests_follow_the_summary_line(run):
    done, work = run
    lines = done.stdout.splitlines()
    start = lines.index("py3.10     2 failed, 6 passed in 0.10s")
    assert lines[start + 1:start + 4] == [
        "  FAILED tests/test_a.py::test_one - AssertionError: one",
        "  FAILED tests/test_b.py::test_two - ValueError: two",
        f"  full output: {work / 'logs' / 'py3.10.log'}",
    ]


def test_the_log_holds_the_whole_output(run):
    _, work = run
    assert (work / "logs" / "py3.10.log").read_text(encoding="utf-8") == FAILING
    assert (work / "logs" / "py3.11.log").read_text(encoding="utf-8") == PASSING


def test_a_passing_environment_prints_its_summary_line_only(run):
    done, _ = run
    lines = done.stdout.splitlines()
    start = lines.index("py3.11     8 passed in 0.10s")
    assert lines[start + 1] == "py3.12     8 passed in 0.10s"
    assert lines[start + 2] == "py3.13     23 errors in 0.20s"


def test_at_most_twenty_names_are_printed(run):
    done, work = run
    lines = done.stdout.splitlines()
    start = lines.index("py3.13     23 errors in 0.20s")
    assert lines[start + 1:start + 23] == ([f"  ERROR tests/test_c.py::test_{i} - OSError" for i in range(20)]
                                           + ["  ... and 3 more", f"  full output: {work / 'logs' / 'py3.13.log'}"])
    assert lines[start + 23:] == ["py3.14     8 passed in 0.10s", "py3.15     8 passed in 0.10s",
                                  "timing     PASS 0 tests alone in py3.12, none to run",
                                  "skips by reason: none in the 6 lanes read",
                                  "tests run in no lane (skipped in every lane): none"]


def test_the_exit_status_is_non_zero_when_an_environment_fails(run):
    done, _ = run
    assert done.returncode != 0, done.stdout + done.stderr


def _linux_block():
    text = SCRIPT.read_text(encoding="utf-8")
    return text[text.index("if [[ $WITH_LINUX == 1 ]]"):]


def test_the_container_prints_its_whole_output_with_a_pipeline_last():
    """bash execs a last simple command, which would make su process 1 of the container; su does not reap the
    orphans the suite leaves, bash does"""
    block = _linux_block()
    assert re.search(r'''\n\s*su tester -c "[^\n]*" 2>&1 \| cat'[^\n]*\n''', block), block
    assert "tail -1" not in block
    assert "set -eo pipefail" in block


def test_the_usage_says_where_the_logs_are():
    head = SCRIPT.read_text(encoding="utf-8").split("set -euo pipefail")[0]
    assert "logs/<name>.log" in head
