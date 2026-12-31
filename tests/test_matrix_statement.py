"""What scripts/test-matrix.sh says of what it ran (the designer's answers of 2026-12-05 (3) on the gate's coverage
statement): the two tables at its end, read from the lanes' logs by scripts/matrix_skips.py ("the same coverage
statement for a contributor's own run, so that the contributor learns which tests ran nowhere. It changes no exit
status."); the lanes run with -rfEsx, so that their logs give the reasons of the expected failures too; pytest at one
version in the containers, "so that the versions the lanes ran are recorded rather than installed at each run"; and,
with --tree-sitter --linux, a Linux lane with the tree-sitter extra.

The matrix runs with the stand-ins of tests/_matrix_jobs.py (the fixture `matrix` of tests/conftest.py); the script
that makes the tables is the real one, run in this interpreter on logs written here."""
import os
import re
import shlex

import pytest

from _matrix_jobs import ALL, CONTAINERS, HOSTS, SCRIPT, TS_CONTAINER, _bashes

matrix_only = pytest.mark.skipif(os.name != "posix" or not _bashes(), reason="the matrix script is a bash script")


def _log(*skipped, summary=None):
    """A lane's log: its SKIPPED lines (count, place, reason) and a summary line that counts them"""
    lines = [f"SKIPPED [{count}] {place}: {reason}" for count, place, reason in skipped]
    total = sum(count for count, _, _ in skipped)
    return "\n".join(["....s", *lines, summary or f"4 passed, {total} skipped in 0.10s", ""])


EVERYWHERE = (2, "tests/test_a.py:10", "the clones are not available")
NO_EXTRA = (5, "tests/test_b.py:20", "the grammar's reading needs the tree-sitter extra")



@matrix_only
@pytest.mark.parametrize("args", [(), ("--jobs=4",)], ids=["serial", "jobs-4"])
def test_the_matrix_prints_the_tables_last_and_they_change_no_exit_status(matrix, args):
    skipping = {name: (_log(EVERYWHERE), 0) for name in HOSTS[:6]}
    skipping["py3.11"] = (_log(EVERYWHERE, NO_EXTRA).replace("4 passed", "1 failed, 3 passed"), 1)
    matrix.set_outputs(skipping)
    done = matrix.run(*args)
    assert done.returncode == 1, done.stdout + done.stderr  # py3.11 failed, as without the tables
    tail = done.stdout.split(matrix.timing("py3.12"), 1)[1].splitlines()
    assert tail == ["skips by reason (count per lane; 2 reasons; the SKIPPED lines of each lane's log):",
                    "  in every lane (6): 1 reason, 2 each",
                    "        2  the clones are not available",
                    "  in py3.11: 1 reason, 5 each",
                    "        5  the grammar's reading needs the tree-sitter extra",
                    "  check: in each of these 6 lanes the reasons' counts add up to the lane's 'skipped'.",
                    "tests run in no lane (skipped in every lane at the same place for the same reason; 2 by the "
                    "smallest lane's count; places, not test names):",
                    "        2  the clones are not available"]
    matrix.set_outputs({"py3.11": (_log(EVERYWHERE), 0)})
    assert matrix.run(*args).returncode == 0


@matrix_only
@pytest.mark.parametrize("args", [(), ("--jobs=4",)], ids=["serial", "jobs-4"])
def test_a_failure_of_the_tables_script_prints_one_line_in_their_place_and_changes_no_exit_status(matrix, args):
    # scripts/test-matrix.sh: "a run of scripts/matrix_skips.py, which changes no exit status"; docs/TESTING.md: "The
    # tables change no exit status". Here the script itself fails (its interpreter exits 3), every lane is green
    failing = matrix.base / "failing-python"
    failing.write_text("#!/bin/sh\nexit 3\n", encoding="utf-8")
    failing.chmod(0o755)
    done = matrix.run(*args, env={"REAL_PYTHON": str(failing)})
    assert done.returncode == 0, done.stdout + done.stderr
    tail = done.stdout.split(matrix.timing("py3.12"), 1)[1].splitlines()
    assert tail == ["skips by reason: not read (scripts/matrix_skips.py failed)"]


def _container_script(matrix, name):
    """The command the container runs (the argument after `bash -c`, whole: the record has one argument a line)"""
    return (matrix.base / "engines" / name).read_text(encoding="utf-8").split("\n-c\n", 1)[1]


@matrix_only
@pytest.mark.parametrize("args", [(), ("--jobs=10",)], ids=["serial", "jobs-10"])
def test_with_tree_sitter_and_linux_a_third_container_runs_the_suite_with_the_extra(matrix, args):
    done = matrix.run(*args, "--tree-sitter", "--linux")
    assert done.returncode == 0, done.stdout + done.stderr
    assert [line.split()[0] for line in done.stdout.splitlines()[:len(ALL)]] == list(ALL)
    assert ALL[-1] == TS_CONTAINER == "linuxts3.12"
    seen = matrix.engine_args(TS_CONTAINER)
    assert "docker.io/library/python:3.12-slim" in seen
    deps = re.search(r"^TS_DEPS=\((.*?)\)$", SCRIPT.read_text(encoding="utf-8"), re.S | re.M).group(1)
    assert f"MATRIX_EXTRA={' '.join(shlex.split(deps))}" in seen  # the packages of ts3.12, from the one list
    assert seen[seen.index("HEADRACE_NO_TIMED=1") - 1] == "-e"
    assert "$MATRIX_EXTRA" in _container_script(matrix, TS_CONTAINER)
    for name in CONTAINERS:  # the other two install no extra
        assert not [arg for arg in matrix.engine_args(name) if arg.startswith("MATRIX_EXTRA=")]
    # the timed tests run alone in the two containers as before, not in the third
    assert sorted(c.split()[1] for c in matrix.timing_calls() if c.startswith("alone linux")) == list(CONTAINERS)


@matrix_only
@pytest.mark.parametrize("flags", [("--linux",), ("--tree-sitter",)], ids=["linux-only", "tree-sitter-only"])
def test_the_third_container_needs_both_options(matrix, flags):
    done = matrix.run("--jobs=9", *flags)
    assert done.returncode == 0, done.stdout + done.stderr
    assert TS_CONTAINER not in done.stdout
    assert not (matrix.base / "engines" / TS_CONTAINER).exists()


@matrix_only
def test_the_containers_pin_pytest_and_every_suite_names_its_expected_failures(matrix):
    done = matrix.run("--jobs=10", "--tree-sitter", "--linux")
    assert done.returncode == 0, done.stdout + done.stderr
    for name in CONTAINERS + (TS_CONTAINER,):
        script = _container_script(matrix, name)
        assert re.search(r'pip install [^\n]*"pytest==\d+\.\d+\.\d+"', script), script
        assert "pytest>=" not in script
        assert re.search(r"python -m pytest -q -p no:cacheprovider -rfEsx ", script), script
    text = SCRIPT.read_text(encoding="utf-8")
    assert not re.search(r"-rfEs(?!x)", text)  # every suite, on the host and in the containers
