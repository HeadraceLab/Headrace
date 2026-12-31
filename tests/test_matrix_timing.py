"""scripts/test-matrix.sh and the machine's load (MX-1, MX-2): a gate is red for the code, not for the load.

MX-1: every lane's pytest gets a temporary root of its own under the work directory, $WORK/tmp/<name>, with pytest's
`--basetemp` ($WORK/tmp/<name>/pytest) and TMPDIR ($WORK/tmp/<name>/tmp) in it, made before the suite and removed
when the lane ends, so that no two lanes (and no pregate beside them) share pytest's `pytest-of-<user>`; nothing of
it is left after the run. The containers are isolated already: each runs in a container of its own.

MX-2: the lanes leave out the tests of measured time (HEADRACE_NO_TIMED=1, read by tests/conftest.py); after every lane
has ended, the node ids `tests/_timed.py` lists run alone in ts3.12 (py3.12 without --tree-sitter), with a temporary
root of their own and HEADRACE_TIMED_RESULTS=1 (the conftest then prints a `timed-result` line per test); the failing
ones run again alone up to two more times. With --linux the whole list runs alone once more in both containers,
linux3.10 and linux3.15, the two at the same time after the run on the host, each with the same three tries (the
lead's ruling of 2026-12-03 01:25, queue row MX-4 (h); it supersedes the word filter of 2026-12-02 11:06 and the rule
of 12:38, under which only the tests skipped on the host ran once more, in linux3.15). A tenth line follows the nine
blocks: `timing     PASS <n> tests alone in ts3.12 (<k> of 3 runs)[, <m> alone in linux3.10 (<k> of 3 runs), <m>
alone in linux3.15 (<k> of 3 runs)]`, or FAIL with the first failing test of a part, the counts being items (each
parameter once, as a lane counts what it deselects: review N1 of 322d96bc); a timed test that fails three times
alone fails the run (exit status 1); a timed test that ran in none of the runs alone (skipped in each) is named on an
eleventh line, never counted silently.

The stand-ins are those of tests/test_matrix_jobs.py (tests/_matrix_jobs.py)."""
import os
import shutil

import pytest

from _matrix_jobs import SCRIPT, HOSTS, CONTAINERS, ALL, TS_CONTAINER, _bashes, FAILING, TIMED_LIST

pytestmark = pytest.mark.skipif(os.name != "posix" or not _bashes(), reason="the matrix script is a bash script")

ROOT = str(SCRIPT.parent.parent)
FAIL_ONE = ("F.\ntimed-result\tfailed\ttests/test_t.py::test_linear[4096]\t\n"
            "timed-result\tpassed\ttests/test_t.py::TestQuick::test_fast\t\n"
            "=========================== short test summary info ============================\n"
            "FAILED tests/test_t.py::test_linear[4096] - AssertionError: 0.9 < 8 * 0.1\n"
            "1 failed, 1 passed in 0.10s\n")
QUICK = "tests/test_t.py::TestQuick::test_fast"


def _skipping(reason):
    """A first run alone in which TestQuick::test_fast[a b] is skipped for reason"""
    return (f"s.\ntimed-result\tskipped\t{QUICK}[a b]\t{reason}\ntimed-result\tpassed\ttests/test_t.py::test_linear\t\n"
            "1 passed, 1 skipped in 0.10s\n")


def _ran(outcome):
    return f"{outcome[0]}\ntimed-result\t{outcome}\t{QUICK}[a b]\t\n1 {outcome} in 0.10s\n"
PASS_ONE = ".\n1 passed in 0.10s\n"
PASSING_TWO = ("..\ntimed-result\tpassed\ttests/test_t.py::test_linear\t\n"
               f"timed-result\tpassed\t{QUICK}\t\n2 passed in 0.10s\n")
NO_RUN = "ERROR: file or directory not found: tests/test_t.py\n\nno tests ran in 0.01s\n"


@pytest.mark.parametrize("args", [(), ("--jobs=9",)], ids=["serial", "jobs-9"])
def test_every_lane_gets_a_temporary_root_of_its_own_and_leaves_out_the_timed_tests(matrix, args):
    done = matrix.run(*args, "--tree-sitter", "--linux")
    assert done.returncode == 0, done.stdout + done.stderr
    lanes = matrix.lanes()
    assert sorted(lanes) == sorted(HOSTS)
    for name, (tmpdir, no_timed, basetemp, made) in lanes.items():
        assert (tmpdir, basetemp) == (f"{matrix.work}/tmp/{name}/tmp", f"{matrix.work}/tmp/{name}/pytest")
        assert made, name  # made before the suite starts
        assert no_timed == "1", name
    assert not (matrix.work / "tmp").exists()  # removed: nothing is left after the run
    assert sorted(p.name for p in matrix.work.iterdir() if p.name != "jobs") == sorted(HOSTS + ("logs",))


@pytest.mark.parametrize("args", [(), ("--jobs=9",)], ids=["serial", "jobs-9"])
def test_every_lane_root_is_gone_when_the_timed_tests_start(matrix, args):
    matrix.set_outputs({"py3.10": (FAILING, 1)})
    done = matrix.run(*args, "--tree-sitter")
    assert done.returncode == 1
    seen = (matrix.base / "timing.seen").read_text(encoding="utf-8").split()
    assert seen == ["timing"]  # when the timed tests run, every lane's root is gone, a failed lane's too


def test_the_containers_are_isolated_already_and_leave_out_the_timed_tests(matrix):
    done = matrix.run("--jobs=9", "--tree-sitter", "--linux")
    assert done.returncode == 0, done.stdout + done.stderr
    for name in CONTAINERS:
        args = matrix.engine_args(name)
        assert args[:2] == ["run", "--rm"], args
        assert "-e" in args and args[args.index("HEADRACE_NO_TIMED=1") - 1] == "-e", args
        mounts = [args[i + 1] for i, arg in enumerate(args) if arg == "-v"]
        assert not [m for m in mounts if m.startswith(str(matrix.work))], mounts
    head = SCRIPT.read_text(encoding="utf-8")
    assert "the containers are isolated already" in head


@pytest.mark.parametrize("args", [(), ("--jobs=9",)], ids=["serial", "jobs-9"])
def test_the_timed_tests_run_alone_after_every_lane_has_ended(matrix, args):
    matrix.set_delays({name: 0.5 for name in ALL})
    done = matrix.run(*args, "--tree-sitter", "--linux")
    assert done.returncode == 0, done.stdout + done.stderr
    events = matrix.events()
    host = events.index("+ timing")
    assert events[host + 1] == "- timing", events  # alone: nothing else starts or ends while it runs
    assert sorted(e[2:] for e in events[:host] if e.startswith("- ")) == sorted(ALL)
    assert sorted(events[host + 2:]) == sorted(f"{sign} timing-{name}" for sign in "+-" for name in CONTAINERS)
    calls = matrix.timing_calls()
    assert calls[:2] == [f"list ts3.12 {ROOT}",
                         f"alone ts3.12 {matrix.work}/tmp/timing/tmp 1 -m pytest -q -p no:cacheprovider -rfEsx "
                         f"--basetemp={matrix.work}/tmp/timing/pytest {' '.join(TIMED_LIST)}"]
    assert sorted(calls[2:]) == [f"alone {name} {' '.join(TIMED_LIST)}" for name in CONTAINERS]
    assert done.stdout == matrix.expected(ALL) + matrix.timing() + matrix.tables(ALL)
    assert not (matrix.work / "tmp").exists()


def test_without_tree_sitter_the_timed_tests_run_alone_in_py3_12(matrix):
    done = matrix.run("--jobs=3")
    assert done.returncode == 0, done.stdout + done.stderr
    assert [c.split()[:2] for c in matrix.timing_calls()] == [["list", "py3.12"], ["alone", "py3.12"]]
    assert done.stdout == matrix.expected(HOSTS[:6]) + matrix.timing("py3.12") + matrix.tables(HOSTS[:6])


def test_a_matrix_started_inside_a_lane_still_runs_the_timed_tests_alone(matrix, monkeypatch):
    monkeypatch.setenv("HEADRACE_NO_TIMED", "1")
    done = matrix.run("--jobs=9", "--tree-sitter")
    assert done.returncode == 0, done.stdout + done.stderr
    assert [c.split()[0] for c in matrix.timing_calls()] == ["list", "alone"]


@pytest.mark.parametrize("args", [(), ("--jobs=9",)], ids=["serial", "jobs-9"])
def test_a_failing_timed_test_runs_again_alone_and_passes_at_the_second_run(matrix, args):
    matrix.set_timing([(FAIL_ONE, 1), (PASS_ONE, 0)])
    done = matrix.run(*args, "--tree-sitter")
    assert done.returncode == 0, done.stdout + done.stderr
    alone = [c for c in matrix.timing_calls() if c.startswith("alone ")]
    assert len(alone) == 2
    assert alone[1].endswith(f"--basetemp={matrix.work}/tmp/timing/pytest tests/test_t.py::test_linear"), alone
    assert done.stdout == (matrix.expected(HOSTS) + matrix.timing(line="PASS 2 tests alone in ts3.12 (2 of 3 runs)")
                           + matrix.tables(HOSTS))


def test_a_timed_test_that_fails_three_times_alone_fails_the_matrix(matrix):
    matrix.set_timing([(FAIL_ONE, 1)] * 3)
    done = matrix.run("--jobs=9", "--tree-sitter", "--linux")
    assert done.returncode == 1, done.stdout + done.stderr
    assert len([c for c in matrix.timing_calls() if c.startswith("alone ts3.12 ")]) == 3
    log = matrix.work / "logs" / "timing.3.log"
    assert done.stdout == matrix.expected(ALL) + matrix.timing(
        line="FAIL 2 tests alone in ts3.12 (3 of 3 runs failed: tests/test_t.py::test_linear[4096]), "
             "3 alone in linux3.10 (1 of 3 runs), 3 alone in linux3.15 (1 of 3 runs)") + f"  full output: {log}\n" + \
        matrix.tables(ALL)
    assert log.read_text(encoding="utf-8") == FAIL_ONE


def test_a_run_that_names_no_failing_test_runs_the_whole_list_again(matrix):
    matrix.set_timing([(NO_RUN, 4), (PASSING_TWO, 0)])
    done = matrix.run("--jobs=9", "--tree-sitter")
    assert done.returncode == 0, done.stdout + done.stderr
    alone = [c for c in matrix.timing_calls() if c.startswith("alone ")]
    assert [c.split("/pytest ")[1] for c in alone] == [" ".join(TIMED_LIST)] * 2
    assert PASSING_TWO in (matrix.work / "logs" / "timing.2.log").read_text(encoding="utf-8")
    assert done.stdout.endswith(matrix.timing(line="PASS 2 tests alone in ts3.12 (2 of 3 runs)") + matrix.tables(HOSTS))


def test_the_tenth_line_fails_the_run_when_the_environment_was_not_set_up(matrix):
    done = matrix.run("--jobs=9", "--tree-sitter", fail_venv=["ts3.12"])
    assert done.returncode == 1
    assert [c for c in matrix.timing_calls() if c.startswith("alone ")] == []
    assert done.stdout.endswith(matrix.timing(
        line="FAIL the environment ts3.12 was not set up, so the timed tests did not run")
        + "skips by reason: not read (the environment ts3.12 was not set up)\n")


def test_the_tenth_line_fails_the_run_when_the_list_cannot_be_made(matrix):
    matrix.set_timed(["Traceback (most recent call last):"], code=1)
    done = matrix.run("--jobs=9", "--tree-sitter")
    log = matrix.work / "logs" / "timing.list.log"
    assert done.returncode == 1
    assert [c for c in matrix.timing_calls() if c.startswith("alone ")] == []
    assert done.stdout.endswith(matrix.timing(
        line=f"FAIL the list of the timed tests could not be made (tests/_timed.py): see {log}") + matrix.tables(HOSTS))


def test_without_a_timed_test_the_tenth_line_says_so(matrix):
    matrix.set_timed([])
    done = matrix.run("--jobs=9", "--tree-sitter")
    assert done.returncode == 0, done.stdout + done.stderr
    assert [c.split()[0] for c in matrix.timing_calls()] == ["list"]
    assert done.stdout == (matrix.expected(HOSTS) + matrix.timing(line="PASS 0 tests alone in ts3.12, none to run")
                           + matrix.tables(HOSTS))


def test_the_testing_guide_says_the_new_shape():
    text = (SCRIPT.parent.parent / "docs" / "TESTING.md").read_text(encoding="utf-8")
    section = text[text.index("## Multi-version matrix"):text.index("## Repositories with several languages")]
    for words in ("`$WORK/tmp/<name>`", "`--basetemp`", "`HEADRACE_NO_TIMED=1`", "`tests/_timed.py`",
                  "`timing     PASS <n> tests alone in ts3.12 (<k> of 3 runs), <m> alone in linux3.10 (<k> of 3 runs), "
                  "<m> alone in linux3.15 (<k> of 3 runs)`",
                  "`  skipped in every alone run: <node id>, ...`", "a deselected test is not a skip",
                  "the containers are isolated already", "`HEADRACE_TIMED_RESULTS=1`",
                  "With `--linux`, the whole list runs alone once more, the same way, in both containers",
                  "the two at the same time",
                  "timed test that ran in none of the runs alone",
                  "`<n>` and `<m>` count items, each parameter of a test once, as a lane's `deselected` does",
                  "`<n>` is the number each lane prints as `<n> deselected`",
                  "Python 3.11, 3.13 and 3.14, and 3.12 without tree-sitter, run no test of measured time"):
        assert words in section, words
    assert "a reason that names Linux" not in section  # the lead's ruling of 12:38: every skip goes to linux3.15
    assert "the tests skipped in that run" not in section  # and of 2026-12-03 01:25: the whole list in both


def test_the_testing_guide_names_only_what_a_reader_can_run():
    """MX-4 (i), review N2: a plain run of the suite was named as `pregate.sh`'s lanes, a script the repository does
    not hold (the team's own gate tool)"""
    text = (SCRIPT.parent.parent / "docs" / "TESTING.md").read_text(encoding="utf-8")
    assert "pregate.sh" not in text
    assert 'a plain run of the suite (`pytest`, as under "Everyday runs")' in text


@pytest.mark.parametrize("args", [(), ("--jobs=9",)], ids=["serial", "jobs-9"])
def test_the_whole_list_runs_alone_in_both_containers_at_the_same_time(matrix, args):
    """MX-4 (h): after the run on the host, the whole list once more alone in linux3.10 and in linux3.15, the two
    containers at the same time (each starts before the other ends), with HEADRACE_TIMED_RESULTS=1 and not the lanes'
    HEADRACE_NO_TIMED=1"""
    matrix.set_delays({f"timing-{name}": 1 for name in CONTAINERS})
    done = matrix.run(*args, "--tree-sitter", "--linux")
    assert done.returncode == 0, done.stdout + done.stderr
    assert sorted(c for c in matrix.timing_calls() if c.startswith("alone linux")) == [
        f"alone {name} {' '.join(TIMED_LIST)}" for name in CONTAINERS]
    for name in CONTAINERS:
        args_seen = (matrix.base / "engines" / f"{name}.alone1").read_text(encoding="utf-8").splitlines()
        assert args_seen[:2] == ["run", "--rm"] and "HEADRACE_NO_TIMED=1" not in args_seen
        assert args_seen[args_seen.index("HEADRACE_TIMED_RESULTS=1") - 1] == "-e"
        assert f"docker.io/library/python:{name[5:]}-slim" in args_seen
    events = matrix.events()
    starts = [events.index(f"+ timing-{name}") for name in CONTAINERS]
    ends = [events.index(f"- timing-{name}") for name in CONTAINERS]
    assert min(starts) > events.index("- timing") and max(starts) < min(ends), events
    assert done.stdout == matrix.expected(ALL) + matrix.timing(
        line="PASS 3 tests alone in ts3.12 (1 of 3 runs), 3 alone in linux3.10 (1 of 3 runs), "
             "3 alone in linux3.15 (1 of 3 runs)") + matrix.tables(ALL)


def test_a_container_runs_its_failing_timed_test_again_alone(matrix):
    failing = _ran("failed").replace("1 failed", "FAILED " + QUICK + "[a b] - AssertionError\n1 failed")
    matrix.set_timing([(failing, 1), (_ran("passed"), 0)], linux="linux3.15")
    done = matrix.run("--jobs=9", "--tree-sitter", "--linux")
    assert done.returncode == 0, done.stdout + done.stderr
    assert [c for c in matrix.timing_calls() if c.startswith("alone linux3.15")] == [
        f"alone linux3.15 {' '.join(TIMED_LIST)}", f"alone linux3.15 {QUICK}"]
    assert done.stdout == matrix.expected(ALL) + matrix.timing(
        line="PASS 3 tests alone in ts3.12 (1 of 3 runs), 3 alone in linux3.10 (1 of 3 runs), "
             "1 alone in linux3.15 (2 of 3 runs)") + matrix.tables(ALL)  # the items its result lines name


@pytest.mark.parametrize("args", [(), ("--jobs=9",)], ids=["serial", "jobs-9"])
def test_a_linux_timed_test_that_fails_three_times_alone_fails_the_matrix(matrix, args):
    failing = _ran("failed").replace("1 failed", "FAILED " + QUICK + "[a b] - AssertionError\n1 failed")
    matrix.set_timing([(failing, 1)] * 3, linux="linux3.10")
    done = matrix.run(*args, "--tree-sitter", "--linux")
    log = matrix.work / "logs" / "timing-linux3.10.3.log"
    assert done.returncode == 1
    assert [c for c in matrix.timing_calls() if c.startswith("alone linux3.10")] == [
        f"alone linux3.10 {' '.join(TIMED_LIST)}"] + [f"alone linux3.10 {QUICK}"] * 2
    assert [c for c in matrix.timing_calls() if c.startswith("alone linux3.15")] == [
        f"alone linux3.15 {' '.join(TIMED_LIST)}"]
    assert done.stdout == matrix.expected(ALL) + matrix.timing(
        line=f"FAIL 3 tests alone in ts3.12 (1 of 3 runs), 1 alone in linux3.10 (3 of 3 runs failed: {QUICK}[a b]), "
             "3 alone in linux3.15 (1 of 3 runs)") + f"  full output: {log}\n" + matrix.tables(ALL)


@pytest.mark.parametrize("case, linux310, linux315, named", [
    ("skipped in all three", "skipped", "skipped", True),
    ("run in linux3.10 only", "passed", "skipped", False),
    ("failed in linux3.15 only", "skipped", "failed", False),
    ("no --linux", None, None, True),
])
def test_a_timed_test_that_ran_in_none_of_the_runs_alone_is_named_on_an_eleventh_line(
        matrix, case, linux310, linux315, named):
    """MX-4 (h): the eleventh line names a timed test that ran in none of the three runs alone (skipped on the host
    and, with --linux, in both containers); one that ran (passed or failed) anywhere is not named"""
    matrix.set_timing([(_skipping("needs Linux"), 0)])
    for name, outcome in (("linux3.10", linux310), ("linux3.15", linux315)):
        if outcome:
            matrix.set_timing([(_ran(outcome), int(outcome == "failed"))] * 3, linux=name)
    args = ("--jobs=9", "--tree-sitter") + (("--linux",) if linux310 else ())
    done = matrix.run(*args)
    eleventh = f"  skipped in every alone run: {QUICK}[a b]\n" if named else ""
    assert done.stdout.endswith(eleventh + matrix.tables(ALL if linux310 else HOSTS)) and (named or "skipped in every alone run" not in done.stdout), done.stdout
    assert done.returncode == int(linux315 == "failed"), done.stdout + done.stderr


@pytest.mark.parametrize("args", [(), ("--jobs=9",)], ids=["serial", "jobs-9"])
def test_the_tenth_line_counts_items_as_the_lanes_do(matrix, args):
    """Review N1 of 322d96bc: one unit on every line: <n> and <m> count the items that ran (each parameter once, the
    `timed-result` lines), as a lane's `deselected` counts them, not the functions listed"""
    first = (_skipping("needs Linux").replace("1 passed, 1 skipped", "2 passed, 1 skipped")
             .replace("timed-result\tpassed", "timed-result\tpassed\ttests/test_t.py::test_linear[1]\t\ntimed-result\tpassed", 1))
    matrix.set_timing([(first, 0)])
    linux = (f"ss\ntimed-result\tpassed\t{QUICK}[a b]\t\ntimed-result\tpassed\t{QUICK}[c]\t\n2 passed in 0.10s\n")
    matrix.set_timing([(linux, 0)], linux="linux3.10")
    done = matrix.run(*args, "--tree-sitter", "--linux")
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout == matrix.expected(ALL) + matrix.timing(
        line="PASS 3 tests alone in ts3.12 (1 of 3 runs), 2 alone in linux3.10 (1 of 3 runs), "
             "3 alone in linux3.15 (1 of 3 runs)") + matrix.tables(ALL)


@pytest.mark.parametrize("args", [(), ("--jobs=9",)], ids=["serial", "jobs-9"])
def test_without_a_container_engine_the_tenth_line_fails_for_linux(matrix, args):
    """A serial run without podman or docker ended under errexit with no line saying why (review R2-M1, question 2;
    old): now, as with --jobs, each container's block says so, and the tenth line fails for the two runs alone"""
    standins = matrix.base / "bin-no-engine"
    standins.mkdir()
    shutil.copy2(matrix.base / "bin" / "uv", standins / "uv")
    path = os.pathsep.join([str(standins), "/usr/bin", "/bin"])
    if shutil.which("podman", path=path) or shutil.which("docker", path=path):
        pytest.skip("a container engine is installed in /usr/bin or /bin")
    done = matrix.run(*args, "--tree-sitter", "--linux", path=path)
    assert (done.returncode, done.stderr) == (1, ""), done.stdout + done.stderr
    assert done.stdout == matrix.expected(HOSTS) + "".join(
        f"{name:<10} no container engine found (podman or docker): see {matrix.log(name)}\n"
        for name in CONTAINERS + (TS_CONTAINER,)
    ) + matrix.timing(line="FAIL 3 tests alone in ts3.12 (1 of 3 runs), not run in linux3.10 and linux3.15: no "
                           "container engine found (podman or docker)") + matrix.tables(
        ALL, unread=CONTAINERS + (TS_CONTAINER,))
