"""scripts/test-matrix.sh --jobs=N runs up to N environments at the same time.

Without the option, and with --jobs=1, the script runs the environments one after another as before: the same
steps in the same order and the same output byte for byte. With N above 1, up to N environments (the Linux
containers among them) run at once; their blocks (the summary line, the FAILED and ERROR lines, the log path) are
printed whole and in the usual order (py3.10, py3.11, py3.12, py3.13, py3.14, py3.15, ts3.12, linux3.10,
linux3.15, linuxts3.12) whatever finishes first, and the exit status is 1 when any environment failed. An environment that cannot be set up, or a
container that cannot start, fails with a block that says so while the other environments finish. A value of N
that is not a positive whole number is refused with status 2, like an unknown argument.

As in tests/test_matrix_failed_names.py, the script runs with stand-ins on PATH: a `uv` that creates each
environment's `bin/python` as a stand-in interpreter, and a `podman` (and `docker`) that answers for the containers,
so no environment is built and no suite runs. Every stand-in appends its steps to a calls file and its start and
end to an events file, from which the order of the steps and the number of environments running at once are read.
Each case runs with the bash found on PATH and with /bin/bash (on macOS the old bash the system ships).
The stand-ins and the runner are in tests/_matrix_jobs.py; the interrupt tests are in
tests/test_matrix_jobs_interrupts.py.
"""
import os
import re
import shutil

import pytest

from _matrix_jobs import SCRIPT, HOSTS, CONTAINERS, ALL, TS_CONTAINER, _bashes, FAILING, MANY, MIXED, _serial_calls

pytestmark = pytest.mark.skipif(os.name != "posix" or not _bashes(), reason="the matrix script is a bash script")


@pytest.mark.parametrize("args", [(), ("--jobs=1",)], ids=["default", "jobs-1"])
def test_serial_runs_print_the_usual_output_step_by_step(matrix, args):
    matrix.set_outputs(MIXED)
    done = matrix.run(*args, "--tree-sitter", "--linux")
    assert done.stdout == matrix.expected(ALL) + matrix.timing() + matrix.tables(ALL), done.stdout + done.stderr
    assert done.stderr == ""
    assert done.returncode == 1
    assert matrix.calls() == _serial_calls(ALL)
    assert matrix.log("py3.13").read_text(encoding="utf-8") == MANY
    # MX-4 (h): each run alone is a job with its status in jobs/, and the containers' runs alone have logs of their own
    assert sorted(p.name for p in matrix.work.iterdir()) == sorted(HOSTS + ("jobs", "logs"))
    assert sorted(p.name for p in (matrix.work / "logs").iterdir()) == sorted(
        [f"{n}.log" for n in ALL] + ["timing.1.log", "timing.list.log", "timing.nodes"]
        + [f"timing-{n}.1.log" for n in CONTAINERS])


@pytest.mark.parametrize("args", [(), ("--jobs=1",)], ids=["default", "jobs-1"])
def test_a_serial_run_stops_where_an_environment_cannot_be_set_up(matrix, args):
    matrix.set_outputs(MIXED)
    done = matrix.run(*args, "--tree-sitter", "--linux", fail_venv=["py3.11"])
    assert done.returncode == 2
    assert done.stdout == matrix.expected(["py3.10"])
    # MX-4 (b): errexit ended the run before its summary, and the EXIT trap says so with the status
    assert done.stderr == "error: no interpreter found for py3.11\ntest-matrix.sh ended before its summary (status 2)\n"
    assert matrix.calls() == _serial_calls(["py3.10"]) + ["uv venv py3.11"]


def test_jobs_1_is_the_default_byte_for_byte(matrix):
    matrix.set_outputs(MIXED)
    results = []
    for args in ((), ("--jobs=1",)):
        done = matrix.run(*args, "--tree-sitter", "--linux")
        logs = {name: matrix.log(name).read_bytes() for name in ALL}
        results.append((done.stdout, done.stderr, done.returncode, matrix.calls(), logs,
                        sorted(p.name for p in matrix.work.iterdir())))
    assert results[0] == results[1]


def test_parallel_blocks_keep_the_usual_order_when_a_later_environment_finishes_first(matrix):
    matrix.set_outputs(MIXED)
    matrix.set_delays({"py3.10": 1.5, "py3.11": 1})
    done = matrix.run("--jobs=9", "--tree-sitter", "--linux")
    ends = [e[2:] for e in matrix.events() if e.startswith("- ") and not e.startswith("- timing")]
    assert ends[-2:] == ["py3.11", "py3.10"], ends  # the first two environments finished last
    assert done.stdout == matrix.expected(ALL) + matrix.timing() + matrix.tables(ALL), done.stdout + done.stderr
    assert done.returncode == 1


def test_parallel_blocks_are_whole_when_every_environment_finishes_at_once(matrix):
    lots = ("F" * 5 + "\n=========================== short test summary info ============================\n"
            + "".join(f"FAILED tests/test_d.py::test_{i} - AssertionError\n" for i in range(5))
            + "5 failed in 0.10s\n")
    matrix.set_outputs({name: (lots, 1) for name in ALL})
    done = matrix.run("--jobs=9", "--tree-sitter", "--linux")
    assert done.stdout == matrix.expected(ALL) + matrix.timing() + matrix.tables(ALL), done.stdout + done.stderr
    for name in ALL:
        assert matrix.log(name).read_text(encoding="utf-8") == lots


def test_a_parallel_run_exits_1_when_one_environment_fails(matrix):
    matrix.set_outputs({"linux3.15": (FAILING, 1)})
    done = matrix.run("--jobs=3", "--tree-sitter", "--linux")
    assert done.returncode == 1, done.stdout + done.stderr
    assert done.stdout == matrix.expected(ALL) + matrix.timing() + matrix.tables(ALL)


def test_a_parallel_run_exits_0_when_no_environment_fails(matrix):
    done = matrix.run("--jobs=3", "--tree-sitter", "--linux")
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stderr == ""  # MX-4 (f), review r-10: no note of bash's (a setpgid race) reaches it from a job
    assert done.stdout == matrix.expected(ALL) + matrix.timing() + matrix.tables(ALL)


def test_a_parallel_run_without_options_runs_the_six_versions(matrix):
    matrix.set_outputs(MIXED)
    done = matrix.run("--jobs=6")
    assert done.stdout == matrix.expected(HOSTS[:6]) + matrix.timing("py3.12") + matrix.tables(HOSTS[:6]), done.stdout + done.stderr
    assert sorted(c for c in matrix.calls() if c.startswith("run ")) == sorted(f"run {n}" for n in HOSTS[:6])
    assert done.returncode == 1


@pytest.mark.parametrize("arg", ["--jobs=0", "--jobs=x", "--jobs", "--jobs=", "--jobs=-1", "--jobs=2x", "--jobs=1.5"])
def test_a_value_that_is_not_a_positive_whole_number_is_refused(matrix, arg):
    done = matrix.run(arg, "--tree-sitter")
    assert done.returncode == 2, done.stdout + done.stderr
    assert arg in done.stderr
    assert done.stdout == ""
    assert matrix.calls() == []
    assert not matrix.work.exists()


@pytest.mark.parametrize("jobs", [2, 3])
def test_at_most_n_environments_run_at_once(matrix, jobs):
    matrix.set_delays({name: 0.4 for name in ALL})
    done = matrix.run(f"--jobs={jobs}", "--tree-sitter", "--linux")
    assert done.returncode == 0, done.stdout + done.stderr
    running = peak = 0
    for event in matrix.events():
        running += 1 if event.startswith("+ ") else -1
        peak = max(peak, running)
    assert peak == jobs, matrix.events()
    assert sorted(e[2:] for e in matrix.events() if e.startswith("- ")) == sorted(
        ALL + ("timing",) + tuple(f"timing-{n}" for n in CONTAINERS))


def test_an_environment_that_cannot_be_set_up_fails_with_a_block_that_says_so(matrix):
    done = matrix.run("--jobs=9", "--tree-sitter", "--linux", fail_venv=["py3.11"])
    log = matrix.log("py3.11")
    assert done.returncode == 1, done.stdout + done.stderr
    assert done.stdout == (matrix.expected(["py3.10"])
                           + f"py3.11     the environment could not be set up: see {log}\n"
                           + matrix.expected(ALL[2:]) + matrix.timing() + matrix.tables(ALL, unread=["py3.11"]))
    assert "error: no interpreter found for py3.11" in log.read_text(encoding="utf-8")
    assert "run py3.11" not in matrix.calls()


def test_a_container_that_cannot_start_fails_with_a_block_that_says_so(matrix):
    done = matrix.run("--jobs=9", "--tree-sitter", "--linux", fail_start=["linux3.10"])
    log = matrix.log("linux3.10")
    assert done.returncode == 1, done.stdout + done.stderr
    assert done.stdout == (matrix.expected(HOSTS)
                           + f"linux3.10  the container could not start (exit status 125): see {log}\n"
                           + matrix.expected(["linux3.15", TS_CONTAINER]) + matrix.timing()
                           + matrix.tables(ALL, unread=["linux3.10"]))
    assert "Error: linux3.10: image not known" in log.read_text(encoding="utf-8")


def test_without_a_container_engine_the_containers_fail_and_the_rest_finish(matrix):
    standins = matrix.base / "bin-no-engine"
    standins.mkdir()
    shutil.copy2(matrix.base / "bin" / "uv", standins / "uv")
    path = os.pathsep.join([str(standins), "/usr/bin", "/bin"])
    if shutil.which("podman", path=path) or shutil.which("docker", path=path):
        pytest.skip("a container engine is installed in /usr/bin or /bin")
    done = matrix.run("--jobs=9", "--tree-sitter", "--linux", path=path)
    assert done.returncode == 1, done.stdout + done.stderr
    assert done.stdout == matrix.expected(HOSTS) + "".join(
        f"{name:<10} no container engine found (podman or docker): see {matrix.log(name)}\n"
        for name in CONTAINERS + (TS_CONTAINER,)
    ) + matrix.timing(line="FAIL 3 tests alone in ts3.12 (1 of 3 runs), not run in linux3.10 and linux3.15: no "
                           "container engine found (podman or docker)") + matrix.tables(
        ALL, unread=CONTAINERS + (TS_CONTAINER,))  # MX-4 (h): the whole list runs there


def test_the_usage_names_the_option():
    head = SCRIPT.read_text(encoding="utf-8").split("set -euo pipefail")[0]
    assert re.search(r"^#   scripts/test-matrix\.sh --jobs=N +# .*at the same time", head, re.MULTILINE), head


def test_the_testing_guide_names_the_option():
    text = (SCRIPT.parent.parent / "docs" / "TESTING.md").read_text(encoding="utf-8")
    section = text[text.index("## Multi-version matrix"):text.index("## Repositories with several languages")]
    assert "scripts/test-matrix.sh --tree-sitter --linux --jobs=10" in section
    assert "`--jobs=N` runs up to N environments at the same time" in section
    assert "a value of `--jobs` that is not a positive whole number, makes the script exit with status 2" in section
    assert ("An environment that ends without an exit status (its job killed from outside, for example) counts as "
            "failed, and its block says so.") in section
