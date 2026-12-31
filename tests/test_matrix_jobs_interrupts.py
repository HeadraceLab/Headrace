"""scripts/test-matrix.sh --jobs=N and interrupts: the suites of a parallel run receive SIGINT as in a serial run;
an interrupt ends a parallel run and its running environments, leaves alone a job that has ended and waits
for its turn; a job killed before it writes its status fails with a block that says so.

Split out of tests/test_matrix_jobs.py (its docstring describes the stand-ins, which are in tests/_matrix_jobs.py);
each case runs with the bash found on PATH and with /bin/bash, and the file is skipped where there is no bash."""
import os
import re
import signal
import subprocess
import time

import pytest

from _matrix_jobs import ALL, _bashes, MIXED, waiting_for_a_job, waiters, _session_members, FAIL_ALONE, PASSING_ALONE
from _matrix_jobs import SCRIPT

pytestmark = pytest.mark.skipif(os.name != "posix" or not _bashes(), reason="the matrix script is a bash script")


@pytest.mark.parametrize("start", [signal.SIG_DFL, signal.SIG_IGN], ids=["sigint-default", "sigint-ignored"])
def test_the_suites_of_a_parallel_run_receive_sigint_as_in_a_serial_run(matrix, start):
    """bash ignores SIGINT in a background job when job control is off; a suite started that way would not see an
    interrupt (and a test that sends one to itself or to a child it starts would behave differently)"""
    seen = []
    for args in ((), ("--jobs=9",)):
        done = matrix.run(*args, "--tree-sitter", "--linux", sigint=start)
        assert done.returncode == 0, done.stdout + done.stderr
        seen.append(matrix.signals())
    expected = "True" if start == signal.SIG_DFL else "False"
    assert seen[0] == {name: expected for name in ALL}
    assert seen[1] == seen[0]


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def test_an_interrupt_ends_a_parallel_run_and_its_running_environments(matrix):
    matrix.set_delays({name: 30 for name in ALL})
    proc = matrix.run("--jobs=10", "--tree-sitter", "--linux", sigint=signal.SIG_DFL, popen=True)
    try:
        deadline = time.monotonic() + 20
        while len(matrix.pids()) < len(ALL) and time.monotonic() < deadline:
            time.sleep(0.1)
        assert len(matrix.pids()) == len(ALL), matrix.events()
        started = time.monotonic()
        os.killpg(proc.pid, signal.SIGINT)  # what an interrupt from the terminal does
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            pytest.fail(f"the run did not end after SIGINT: events {matrix.events()}, pids {matrix.pids()}, "
                        f"alive {[n for n, pid in matrix.pids().items() if _alive(pid)]}")
        assert time.monotonic() - started < 10
        assert proc.returncode == 130
        assert not [e for e in matrix.events() if e.startswith("- ")], matrix.events()
        assert matrix.timing_calls() == []  # the timed tests do not run after an interrupt
        assert not (matrix.work / "tmp").exists()  # and the lanes' temporary roots are removed
        deadline = time.monotonic() + 5
        while any(_alive(pid) for pid in matrix.pids().values()) and time.monotonic() < deadline:
            time.sleep(0.1)
        assert not [name for name, pid in matrix.pids().items() if _alive(pid)]
    finally:
        matrix.end_all()  # also when an assertion failed or a wait timed out (the fixture does it again, harmlessly)


@pytest.mark.parametrize("args", [(), ("--jobs=1",)], ids=["default", "jobs-1"])
def test_an_interrupt_ends_a_serial_run_before_the_next_environment_and_the_timed_tests(matrix, args):
    """Review L2 of 322d96bc (the F29 class): a serial run stops at an interrupt as a parallel one does: no later
    environment starts, the timed tests do not run alone, the temporary roots are removed, and the status is 130"""
    matrix.set_delays({name: 30 for name in ALL})
    proc = matrix.run(*args, "--tree-sitter", "--linux", sigint=signal.SIG_DFL, popen=True)
    try:
        _wait_for(lambda: "py3.10" in matrix.pids() and waiting_for_a_job(proc.pid), 20, matrix.events)
        os.killpg(proc.pid, signal.SIGINT)  # what an interrupt from the terminal does
        proc.wait(timeout=15)
        assert proc.returncode == 130
        assert [e for e in matrix.events() if e.startswith("+ ")] == ["+ py3.10"], matrix.events()
        assert matrix.timing_calls() == []
        assert not (matrix.work / "tmp").exists()
    finally:
        matrix.end_all()


@pytest.mark.parametrize("args", [(), ("--jobs=9",)], ids=["serial", "jobs-9"])
def test_an_interrupt_during_the_run_alone_ends_it_and_the_run(matrix, args):
    """The F29 class (an interrupt ends everything the script started), at the run alone: the interrupt reaches the
    timed tests' run and the script ends at once with 130, without a second try and with the roots removed. A
    foreground command that catches SIGINT and exits does not make bash run its trap reliably (the serial case of
    review L2 failed 1 time in about 15 in linux3.10 of the pregate and on macOS): every long command runs as a job
    the script waits for through a waiter, which an interrupt ends (sent once the script waits: waiting_for_a_job)"""
    matrix.set_delays({"timing": 30})
    proc = matrix.run(*args, "--tree-sitter", sigint=signal.SIG_DFL, popen=True)
    try:
        _wait_for(lambda: "timing" in matrix.pids() and waiting_for_a_job(proc.pid), 20, matrix.events)
        os.killpg(proc.pid, signal.SIGINT)  # what an interrupt from the terminal does
        proc.wait(timeout=15)
        assert proc.returncode == 130
        assert len([c for c in matrix.timing_calls() if c.startswith("alone ")]) == 1, matrix.timing_calls()
        assert not (matrix.work / "tmp").exists()
        assert not _alive(matrix.pids()["timing"])
    finally:
        matrix.end_all()


def _wait_for(condition, seconds, message):
    """Until condition() holds, for seconds at most; it is asked once a turn (a state that holds for a moment only,
    such as a waiter that runs, is not asked again after it was seen)"""
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            pytest.fail(message())
        time.sleep(0.05)


def test_an_interrupt_leaves_alone_a_job_that_has_ended_and_waits_for_its_turn(matrix):
    """py3.11 has ended (its status is written) while py3.10, before it in the order, still runs; the interrupt is
    passed on to the running jobs only. The group of an ended job is normally gone (its id free for reuse); here a
    watcher left behind by py3.11's stand-in keeps that group alive, so a signal sent to it would be recorded"""
    matrix.set_delays({name: 30 for name in ALL if name != "py3.11"})
    proc = matrix.run("--jobs=9", "--tree-sitter", "--linux", sigint=signal.SIG_DFL, popen=True, linger=["py3.11"])
    record = matrix.base / "lingers" / "py3.11"
    pid_file = record.with_name("py3.11.pid")
    _wait_for(lambda: len(matrix.pids()) == len(ALL) and pid_file.exists()
              and (matrix.work / "jobs" / "py3.11").exists(), 20, matrix.events)
    assert "- py3.11" in matrix.events() and "- py3.10" not in matrix.events()
    os.killpg(proc.pid, signal.SIGINT)
    proc.wait(timeout=15)
    assert proc.returncode == 130
    # a SIGINT sent by the script came before its exit, so before this SIGUSR1, and is handled first (lower number)
    os.kill(int(pid_file.read_text(encoding="utf-8")), signal.SIGUSR1)
    _wait_for(lambda: record.exists() and "SIGUSR1" in record.read_text(encoding="utf-8"), 10, lambda: "no SIGUSR1")
    assert record.read_text(encoding="utf-8").split() == ["SIGUSR1"]


def test_a_job_killed_before_it_writes_its_status_fails_with_a_block_that_says_so(matrix):
    """py3.11's job (its subshell, the stand-in and the stand-in's sleep) is killed from outside: no status is ever
    written; the run still ends by itself, and the other environments' blocks are whole"""
    matrix.set_outputs(MIXED)
    matrix.set_delays({"py3.11": 30})
    proc = matrix.run("--jobs=9", "--tree-sitter", "--linux", popen=True)
    _wait_for(lambda: "py3.11" in matrix.pids(), 20, matrix.events)
    os.killpg(os.getpgid(matrix.pids()["py3.11"]), signal.SIGKILL)
    out, err = proc.communicate(timeout=20)
    log = matrix.log("py3.11")
    assert out == (matrix.expected(["py3.10"]) + f"py3.11     py3.11 ended without an exit status: see {log}\n"
                   + matrix.expected(ALL[2:]) + matrix.timing() + matrix.tables(ALL, unread=["py3.11"])), out + err
    assert proc.returncode == 1
    assert "- py3.11" not in matrix.events()


# MX-4 (f), review R2-L4 of f0ab1ba9: the six kinds of job the script waits for, each interrupted while it runs:
# (kind, arguments, the stand-in that waits (its pid file and delay), the earlier tries that fail, what must not follow)
KINDS = {
    "serial-lane": ((), "py3.10", None, "+ py3.11"),
    "serial-container": (("--linux",), "linux3.10", None, "+ linux3.15"),
    "lint": (("--lint",), "ruff", None, "+ py3.13"),
    "alone-try-1": ((), "timing1", 0, None),
    "alone-try-2": ((), "timing2", 1, None),
    "alone-try-3": ((), "timing3", 2, None),
    "linux-alone-try-1": (("--linux",), "timing-linux3.15.1", None, None),
    "linux-alone-try-2": (("--linux",), "timing-linux3.10.2", None, None),
    "coverage-timed": (("--coverage",), "covtimed", None, "covjson"),
}


@pytest.mark.parametrize("kind", sorted(KINDS))
def test_an_interrupt_ends_every_kind_of_job_at_once(matrix, kind):
    """Each kind of job fg_job or start_job runs (a serial lane, a serial container, the lint job, each try of the
    run alone on the host, the runs alone in the containers, the coverage lane's timed run) ends at an interrupt from
    the terminal, and the run with it: 130 at once, nothing of the run left, no later step"""
    args, waits, failing, after = KINDS[kind]
    matrix.set_delays({waits: 30})
    if failing:
        matrix.set_timing([(FAIL_ALONE, 1)] * failing + [(PASSING_ALONE, 0)] * (3 - failing))
    if waits == "timing-linux3.10.2":
        matrix.set_timing([(FAIL_ALONE, 1), (PASSING_ALONE, 0)], linux="linux3.10")
    proc = matrix.run("--tree-sitter", *args, sigint=signal.SIG_DFL, popen=True)
    try:
        _wait_for(lambda: waits in matrix.pids() and waiting_for_a_job(proc.pid), 20, matrix.events)
        os.killpg(proc.pid, signal.SIGINT)  # what an interrupt from the terminal does
        proc.wait(timeout=10)
        assert proc.returncode == 130
        assert not _alive(matrix.pids()[waits])
        assert not (matrix.work / "tmp").exists()
        _wait_for(lambda: _session_members(proc.pid) == [], 2, lambda: f"left: {_session_members(proc.pid)}")
        if after:
            assert after not in matrix.events() + matrix.cover_calls(), matrix.events()
        if kind.startswith("alone-try-"):
            assert len([c for c in matrix.timing_calls() if c.startswith("alone ts3.12 ")]) == failing + 1
    finally:
        matrix.end_all()


def test_a_waiter_ended_from_outside_ends_the_run(matrix):
    """fg_job's (await's) own call of interrupt: a waiter that ends by a signal sent to it alone (no signal reaches
    the script) means an interrupt as well; bash's trap is not what ends the run here"""
    matrix.set_delays({"py3.10": 30})
    proc = matrix.run("--tree-sitter", sigint=signal.SIG_DFL, popen=True)
    try:
        _wait_for(lambda: "py3.10" in matrix.pids() and waiting_for_a_job(proc.pid), 20, matrix.events)
        for pid in waiters(proc.pid):
            os.kill(pid, signal.SIGTERM)
        proc.wait(timeout=10)
        assert proc.returncode == 130
        assert "- py3.10" not in matrix.events()
        _wait_for(lambda: _session_members(proc.pid) == [], 2, lambda: f"left: {_session_members(proc.pid)}")
    finally:
        matrix.end_all()


# MX-4 round 2, ruling 3 (review L-1 of dd22a8a8, class B): the script's own long commands (a serial run's set-up of
# an environment and of coverage.py, the list of the timed tests, the coverage figures) run as jobs the trap can
# interrupt, so a signal sent to the script's pid alone ends the run at once, not when that command ends:
# (arguments, the stand-in step that waits)
OWN_STEPS = {
    "uv-venv": ((), "uv-venv"),
    "uv-pip": ((), "uv-pip"),
    "coverage-setup": (("--coverage",), "uv-pip-coverage"),
    "listing-serial": ((), "list"),
    "listing-jobs-9": (("--jobs=9",), "list"),
    "coverage-figures-serial": (("--coverage",), "covjson"),
    "coverage-figures-jobs-9": (("--coverage", "--jobs=9"), "covjson"),
}


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT], ids=["sigterm", "sigint"])
@pytest.mark.parametrize("step", sorted(OWN_STEPS))
def test_a_signal_to_the_script_alone_ends_its_own_long_commands_at_once(matrix, step, sig):
    args, waits = OWN_STEPS[step]
    matrix.set_delays({waits: 30})
    proc = matrix.run("--tree-sitter", *args, sigint=signal.SIG_DFL, popen=True)
    try:
        _wait_for(lambda: waits in matrix.pids(), 20, matrix.events)
        time.sleep(0.5)  # the script waits for the step
        os.kill(proc.pid, sig)
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pytest.fail(f"the run did not end within 10 s of the signal: it waits for {waits} to end")
        assert proc.returncode == 130
        assert not _alive(matrix.pids()[waits])
        assert not (matrix.work / "tmp").exists()
        _wait_for(lambda: _session_members(proc.pid) == [], 2, lambda: f"left: {_session_members(proc.pid)}")
    finally:
        matrix.end_all()


# The guard of the class: a long command of the script (uv, an environment's interpreter, the container engine) runs
# only through fg_job (start_job), or inside a function that only ever runs as a job's command
LONG = re.compile(r'(?:^|[\s;&|(!{])(uv|"\$engine"|"\$py"|"\$WORK/[^"\s]*/bin/python")(?=\s)')
DEF = re.compile(r"^(\s*)([A-Za-z_]\w*)\(\) \{")
COMMENT = re.compile(r"(?:^|\s)#.*$")
ARG = r"""(?:"[^"]*"|'[^']*'|[^\s"']+)"""  # one word of the shell: fg_job's label, start_job's name or label
QUOTED = re.compile(r""""[^"]*"|'[^']*'""")


def _functions(lines):
    """{name: (first line, last line)} of the script's functions: from `name() {` to the `}` at the same indentation"""
    found = {}
    for number, line in enumerate(lines):
        match = DEF.match(line)
        if match:
            end = next(n for n in range(number + 1, len(lines)) if lines[n].rstrip() == match.group(1) + "}")
            found[match.group(2)] = (number, end)
    return found


def long_commands_outside_jobs(text):
    """The lines (1-based, with their text) that run a long command neither through fg_job nor inside a function that
    only runs as a job's command (every call of it is fg_job's or start_job's command, or inside such a function)"""
    lines = [COMMENT.sub("", line) for line in text.splitlines()]
    words = [QUOTED.sub("''", line) for line in lines]  # a function's name inside a quoted text is no call
    functions = _functions(lines)

    def inside(number):
        return [name for name, (first, last) in functions.items() if first < number <= last]

    jobs, changed = set(functions), True
    while changed:
        changed = False
        for name in sorted(jobs):
            call = re.compile(rf"(?<![\w$/{{.-]){name}(?![\w-])")
            start = re.compile(rf"(?:\bfg_job(?:\s+{ARG})?|\bstart_job\s+{ARG}(?:\s+{ARG})?)\s+{name}$")
            for number, line in enumerate(words):
                if DEF.match(line):
                    continue
                for match in call.finditer(line):
                    if not start.search(line[:match.end()]) and not set(inside(number)) & jobs:
                        jobs.discard(name)
                        changed = True
                        break
                if name not in jobs:
                    break
    found = []
    for number, line in enumerate(lines):
        match = LONG.search(line)  # the first is the command (an interpreter after uv is uv's argument)
        if match and not re.search(rf"\bfg_job\s+(?:{ARG}\s+)?$", line[:match.start(1)]) and not set(inside(number)) & jobs:
            found.append((number + 1, text.splitlines()[number].strip()))
    return found


@pytest.mark.parametrize("text, found", [
    ("f() {\n  uv venv x\n}\nf\n", [(2, "uv venv x")]),
    ("f() {\n  uv venv x\n}\nfg_job f\n", []),
    ("f() {\n  uv venv x\n}\ng() {\n  f a\n}\nstart_job \"$n\" g\n", []),
    ("f() {\n  uv venv x\n}\ng() {\n  f a\n}\nstart_job \"$n\" g\nf b\n", [(2, "uv venv x")]),
    ("fg_job uv pip install -p \"$WORK/a/bin/python\"\nif ! fg_job \"$WORK/a/bin/python\" -I x; then :; fi\n", []),
    ("fg_job \"$name\" uv venv x\nfg_job \"timing ($n)\" \"$WORK/a/bin/python\" -I x\n", []),
    ("x=$(uv pip list)\n  \"$py\" -m ruff  # uv here is a comment\n", [(1, "x=$(uv pip list)"),
                                                                          (2, '"$py" -m ruff  # uv here is a comment')]),
], ids=["called", "fg_job", "start_job", "called-too", "fg_job-lines", "fg_job-labels", "outside"])
def test_the_reader_of_the_long_commands_guard(text, found):
    assert long_commands_outside_jobs(text) == found


def test_every_long_command_of_the_script_runs_as_a_job_the_trap_can_interrupt():
    found = long_commands_outside_jobs(SCRIPT.read_text(encoding="utf-8"))
    assert found == [], "run these through fg_job (a foreground command holds a signal to the script's pid alone):\n" + \
        "\n".join(f"scripts/test-matrix.sh:{number}: {line}" for number, line in found)


@pytest.mark.parametrize("args", [(), ("--jobs=9",)], ids=["serial", "jobs-9"])
def test_standard_error_closes_with_the_script_though_a_lane_left_a_process(matrix, args):
    """Round 3, review L-6 of f81ea721: the script keeps its own standard error as descriptor 7 and closes it in every
    job; a process a lane leaves behind (py3.10's watcher, alive 60 s) must not hold the run's standard error open, or
    a reader of `2>&1 | cat` waits for that process. (The waiter and the resender close descriptor 7 too, but no test
    can see it: both hold the run's standard output as well, and both end by themselves within two seconds of the
    script.)"""
    proc = matrix.run("--tree-sitter", *args, popen=True, linger=["py3.10"])
    try:
        proc.wait(timeout=60)
        try:
            out, err = proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            pytest.fail("the script has ended, and its standard error is still open: a lane's process holds it")
        assert (proc.returncode, err) == (0, ""), err
    finally:
        matrix.end_all()
