"""How scripts/test-matrix.sh ends when it does not reach its summary (queue row MX-4 (b) to (e); review R2-M1 and
R2-L1 to R2-L3 of f0ab1ba9, classes C and H).

(b) One EXIT trap: when the script ends before its summary (errexit, an interrupt), it says so on standard error
with its status, `test-matrix.sh ended before its summary (status <n>)`, passes the interrupt on to every job still
running, and removes its temporary roots ($WORK/tmp); `interrupt` only sets the status. The test runs the script with
the repair of (a) taken out (a copy with `head -n 1` again, the review's death of status 141) and with many failing
items, enough for a pipe buffer of 64 KB as well.
(c) A hangup (SIGHUP, a closed terminal) ends the run as an interrupt does, a serial run's suite with it.
(d) A signal sent to the script's pid alone (`kill <pid>`) ends the run within about two seconds, whatever the job in
progress: the script waits for a job through a waiter that ends by itself every two seconds.
(e) An interrupt in the first milliseconds of a job (while the job starts) is kept and handled once the job is known:
it never waits for the job's end and never leaves the job running.

The hangup and the second interrupt measure the seconds from the signal to the end of the run, so they are tests of
measured time (tests/_timed.py): the matrix leaves them out of its lanes and runs them alone after them (queue row
matrix-exit-tests-under-load). The red HUP items of the macOS lanes of gates 27 and 28 and of gate 29's run alone
(only the hangup items and the `-hup` items, runs that never ended, while the INT and TERM items passed) were not a
slow end nor a race: the suite ran with SIGHUP ignored, which bash hands on to the script as a signal it can neither
trap nor reset, so the script ignored the hangup (reproduced alone; queue row matrix-hup-race-under-load). The toy
starts the script with SIGHUP at its default (tests/_matrix_jobs.py), in both of its starts, and
test_the_script_starts_with_the_hangup_at_its_default_whatever_the_suite_inherited holds it.

The race of (e) waits for the run's end with a bound by the clock and was held twice in a Linux lane of a merge gate
without a cause (queue row interrupt-while-a-job-starts-held-once): it runs alone after the lanes, by name
(tests/_timed.py, ALONE_BY_NAME), and a race that is held keeps the account of what was there for its failure's
message (tests/_matrix_jobs.py, held_account).

The toy is tests/_matrix_jobs.py's."""
import os
import random
import re
import signal
import subprocess
import time

import pytest

from _matrix_jobs import SCRIPT, HOSTS, _bashes, _session_members, failing_alone, many_ids, processes
from _matrix_jobs import held_account, moment, waiting_for_a_job

pytestmark = pytest.mark.skipif(os.name != "posix" or not _bashes(), reason="the matrix script is a bash script")

ENDED = "test-matrix.sh ended before its summary (status {})\n"


def _without_the_repair_of_the_tenth_line(matrix):
    """The script as a copy whose FAIL line takes the first failing test with `head -n 1` again (the defect of (a)),
    in a repository of its own under the test's directory"""
    text = SCRIPT.read_text(encoding="utf-8")
    broken = text.replace("""'^(failed|error)$' | sed -n 1p)\"""", """'^(failed|error)$' | head -n 1)\"""")
    assert broken != text
    copy = matrix.base / "repo" / "scripts" / "test-matrix.sh"
    copy.parent.mkdir(parents=True)
    (matrix.base / "repo" / "tests").mkdir()
    copy.write_text(broken, encoding="utf-8")
    matrix.script = copy


@pytest.mark.parametrize("args", [(), ("--jobs=9",)], ids=["serial", "jobs-9"])
def test_a_run_that_dies_before_its_summary_says_so_and_leaves_nothing(matrix, args):
    _without_the_repair_of_the_tenth_line(matrix)
    ids = many_ids(2000)  # 230 KB of ids: more than a pipe buffer on macOS (16 KB) and on Linux (64 KB)
    matrix.set_timed(sorted({i.split("[")[0] for i in ids}))
    matrix.set_timing([(failing_alone(ids), 1)] * 3)
    proc = matrix.run(*args, "--tree-sitter", popen=True)
    out, err = proc.communicate(timeout=120)
    assert (proc.returncode, err) == (141, ENDED.format(141)), out[-2000:] + err
    assert out == matrix.expected(HOSTS)  # the lanes' blocks, and no tenth line
    assert not (matrix.work / "tmp").exists()
    assert _session_members(proc.pid) == []


def _wait_for(condition, seconds, message):
    """Until condition() holds, for seconds at most; it is asked once a turn (a state that holds for a moment only,
    such as a waiter that runs, is not asked again after it was seen)"""
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            pytest.fail(message())
        time.sleep(0.05)


def _ended_cleanly(matrix, proc, seconds):
    """The run ended within seconds (a deadline: a job held to its end would take its 30 s) with status 130, and left
    no process in its session and no temporary root"""
    try:
        proc.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        pytest.fail(f"the run did not end within {seconds} s: events {matrix.events()}")
    assert proc.returncode == 130
    assert not (matrix.work / "tmp").exists()
    _wait_for(lambda: _session_members(proc.pid) == [], 2, lambda: f"left: {_session_members(proc.pid)}")


@pytest.mark.parametrize("popen", [False, True], ids=["foreground", "background"])
def test_the_script_starts_with_the_hangup_at_its_default_whatever_the_suite_inherited(matrix, popen):
    """The hangup tests send SIGHUP to a script started as a terminal starts it. A process that bash starts with a
    signal ignored can neither trap nor reset that signal, so a suite run with SIGHUP ignored (a matrix started under
    nohup or by a launcher that ignores it: gate 29's run alone of the timed tests, and the macOS lanes of gates 27 and
    28, where the four HUP items never ended while the INT and TERM items passed) handed the ignored HUP on to the
    script and the run ignored the hangup. The harness starts the script with SIGHUP at its default, in both of its
    starts: `run` and the background start (popen) that the four HUP items use"""
    probe = matrix.base / "probe.sh"
    probe.write_text('exec "$REAL_PYTHON" -c "import signal; print(signal.getsignal(signal.SIGHUP).name)"\n',
                     encoding="utf-8")  # what the script's own commands inherit (bash's `trap -p` hides it)
    matrix.script = probe
    before = signal.signal(signal.SIGHUP, signal.SIG_IGN)
    try:
        done = matrix.run(popen=popen)
    finally:
        signal.signal(signal.SIGHUP, before)
    if popen:
        out, err = done.communicate(timeout=20)
        done = subprocess.CompletedProcess(done.args, done.returncode, out, err)
    assert (done.returncode, done.stdout, done.stderr) == (0, "SIG_DFL\n", "")


@pytest.mark.parametrize("args", [(), ("--jobs=9",)], ids=["serial", "jobs-9"])
def test_a_hangup_ends_the_run_and_its_suites(matrix, args):
    """(c), review R2-L1: a closed terminal sends SIGHUP to the foreground process group, the script's; the suites run
    in groups of their own, so the script passes it on as an interrupt (main ended a serial run's suite with the
    script, and the parallel path left its jobs running on main already)"""
    matrix.set_delays({"py3.10": 30})
    proc = matrix.run(*args, "--tree-sitter", sigint=signal.SIG_DFL, popen=True)
    try:
        _wait_for(lambda: "py3.10" in matrix.pids() and (args or waiting_for_a_job(proc.pid)), 20, matrix.events)
        started = time.monotonic()
        os.killpg(proc.pid, signal.SIGHUP)
        _ended_cleanly(matrix, proc, 20)  # the deadline; the bound is measured: a test of measured time, run alone
        seconds = time.monotonic() - started
        assert seconds < 10, f"the run ended {seconds:.1f} s after the hangup (at most 10 s): events {matrix.events()}"
        assert "- py3.10" not in matrix.events()
    finally:
        matrix.end_all()


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT], ids=["sigterm", "sigint"])
@pytest.mark.parametrize("phase, args", [("py3.10", ()), ("timing", ()), ("timing", ("--jobs=9",))],
                         ids=["serial-lane", "run-alone-serial", "run-alone-jobs-9"])
def test_a_signal_to_the_script_alone_ends_the_run_within_seconds(matrix, sig, phase, args):
    """(d), review R2-L2: `kill <pid>` reaches the script alone, not the job it waits for; bash runs a trap only when
    its foreground command has ended, so the script waits through a waiter that ends by itself every two seconds"""
    matrix.set_delays({phase: 30})
    proc = matrix.run(*args, "--tree-sitter", sigint=signal.SIG_DFL, popen=True)
    try:
        _wait_for(lambda: phase in matrix.pids() and waiting_for_a_job(proc.pid), 20, matrix.events)
        os.kill(proc.pid, sig)
        _ended_cleanly(matrix, proc, 10)
        assert f"- {phase}" not in matrix.events()
        assert len([c for c in matrix.timing_calls() if c.startswith("alone ")]) == (phase == "timing")
    finally:
        matrix.end_all()


RACES = 150  # interrupts per path; the review held 57 of 150 for the job's length and left 3 of 120 running
HELD = ("held for the job", "", "")


def _interrupted(matrix, proc, bound, seen=True):
    """The interrupt from the terminal, then the wait for the run's end, bound seconds at most. The outcome: (the
    status, "left a process" or "", "left $WORK/tmp" or ""), or HELD when the run had not ended at the bound; and
    with HELD the account of what was there (held_account of tests/_matrix_jobs.py: the queue row
    interrupt-while-a-job-starts-held-once, its fourth item), else "". The verdict is the expiry of the wait; the
    clock readings in the account are for the reader, and nothing is subtracted from them here"""
    sent = moment()
    os.killpg(proc.pid, signal.SIGINT)
    try:
        proc.wait(timeout=bound)
    except subprocess.TimeoutExpired:
        return HELD, held_account(matrix, proc, bound, sent, seen)
    left = _session_members(proc.pid)
    if left:
        time.sleep(0.5)
        left = _session_members(proc.pid)
    return (proc.returncode, "left a process" if left else "",
            "left $WORK/tmp" if (matrix.work / "tmp").exists() else ""), ""


def _all_ended(outcomes, accounts, races):
    """The verdict of the races: each ended with 130 and left nothing. The failure's message is the count of each
    outcome, then the account of every race that was held"""
    assert outcomes == {(130, "", ""): races}, "\n".join([str(outcomes), *accounts])


# Run alone, by name (tests/_timed.py, ALONE_BY_NAME; the lead's ruling of 2026-12-19 on the designer's answer 10 of
# 2026-12-10, condition 3: a second failure without a cause means "the test is repaired or quarantined before the next
# merge"). The item [/usr/bin/bash-jobs-9] was "held for the job" in one race of 150 twice, each time in a Linux lane
# of a whole merge gate: linuxts3.12 of gate 30 (2026-12-09) and linux3.10 of the gate of 2026-12-19; the cause is not
# known (queue row interrupt-while-a-job-starts-held-once). The test waits for a child with a bound by the clock and
# counts the expiry as its failure, which a lane that shares the machine with nine others can stretch, so it leaves
# the lanes and runs alone after them with the tests of measured time, in every environment of the runs alone: it is
# not skipped and not expected to fail. What the run does in those 8 s was measured on 2026-12-20 (2,354 races in
# python:3.10-slim containers, 1,134 on macOS, alone and under load): 0.2 to 0.7 s after the interrupt the run has
# ended in four races of five in a quiet container, in about half of them under load and in a third on macOS (under
# load; not measured alone there); in the others it ends 2.2 to 2.7 s after it, because one to five jobs had lost the
# first interrupt the script passed on (a job whose child was between its fork and its exec, the window the script's
# header names) and its second, two seconds later, ended them. None took longer. So a held race needs three more
# interrupts lost, or seconds lost elsewhere, and the account it keeps says which
@pytest.mark.parametrize("args", [(), ("--jobs=9",)], ids=["serial", "jobs-9"])
def test_an_interrupt_while_a_job_starts_ends_the_run_at_once(matrix, args):
    """(e), review R2-L3: an interrupt that lands in the first milliseconds of a job (0 to 4 ms after py3.10's root
    is made: in a serial run just before its job starts, in a parallel run while the script starts the next jobs) is
    kept while the job starts and handled once the job's pid is known: the run ends with 130 within the bound (a held
    run would wait for the job's 30 s) and leaves no process and no temporary root. Each case runs RACES times; a
    race that is held keeps its account for the failure's message"""
    trigger = "tmp/py3.10/tmp"
    matrix.set_delays({name: 30 for name in ("py3.10", "py3.11", "py3.12", "py3.13", "py3.14", "py3.15", "ts3.12")})
    random.seed(20261203)
    outcomes, accounts = {}, []
    for _ in range(RACES):
        proc = matrix.run(*args, "--tree-sitter", sigint=signal.SIG_DFL, popen=True)
        mark = matrix.work / trigger
        deadline = time.monotonic() + 20
        while not mark.exists() and proc.poll() is None and time.monotonic() < deadline:
            pass
        seen = mark.exists()
        time.sleep(random.uniform(0, 0.004))
        outcome, account = _interrupted(matrix, proc, 8, seen)
        outcomes[outcome] = outcomes.get(outcome, 0) + 1
        accounts += [account] if account else []
        matrix.end_all()
        if sum(n for kind, n in outcomes.items() if kind != (130, "", "")) >= 3:
            break  # three are enough to show the defect, and each held run waits out its deadline
    _all_ended(outcomes, accounts, RACES)


def test_a_held_race_keeps_what_a_reader_needs(matrix):
    """The queue row's fourth item: a race that is held says what was there, so that the next one explains itself.
    Made certain: every stand-in ignores the interrupt and the script's bound is 10 s, so the run is held at 1 s and
    ends by itself after its SIGKILL (no bound of this test is one that load can break: the run cannot end before
    the script's 10 s, and the pictures are taken in its first four). The account names whether the test had seen
    what it waited for, the clock readings around the wait, and twice, at the bound and two seconds later, the
    processes of the run's session (the script, the seven stand-ins and what they wait for; on Linux with their state
    and signals, here the interrupt the stand-ins ignore), the jobs' pid files, the events, the script's temporary
    roots (passing-on among them: the script is in its EXIT trap) and job statuses, the last line of a lane's log
    and, where the machine tells them, its load and pressure; then how the run ended, with what it wrote. The races'
    verdict puts the account into the failure's message, after the counts"""
    try:
        proc, names = _stuck_run(matrix, "jobs-9", 10)
        pids = matrix.pids()
        with (matrix.work / "logs" / "py3.10.log").open("a", encoding="utf-8") as log:
            log.write("a line of the lane\n")
        waits, wait = [], proc.wait
        proc.wait = lambda timeout=None: waits.append(timeout) or wait(timeout=timeout)  # the waits, as asked
        outcome, account = _interrupted(matrix, proc, 1)
        assert outcome == HELD and waits[:1] == [1]  # held at the caller's bound, whatever the script's
        lines = account.splitlines()
        first = f"a race held: the run {proc.pid} had not ended 1 s after the interrupt (py3.10's root "
        assert lines[:1] == [first + "seen)"]
        assert held_account(matrix, proc, 1, moment(), False).splitlines()[:1] == [first + "NOT seen within 20 s)"]
        clock = r"monotonic [0-9]+\.[0-9]{3} s, wall clock [0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}"
        moments = [line for line in lines if re.fullmatch(rf"  [a-z0-9, ]+ at {clock}:?", line)]
        assert [re.sub(rf",? at {clock}", "", line) for line in moments] == [
            "  the interrupt was sent", "  the bound passed", "  two seconds later:",
            "  the run ended with status 130"], account
        later = lines.index(moments[2])
        for picture in (lines[:later], lines[later:]):
            said = "  the jobs' pid files: " + " ".join(f"{name}={pids[name]}" for name in sorted(pids))
            assert said in picture, account
            rows = {int(line.split()[0]): line for line in picture if re.match(r"    [0-9]+ [0-9]+ [0-9]+ ", line)}
            table = picture[picture.index(next(line for line in picture if line.startswith("  the processes of"))) + 1:
                            picture.index(said)]
            assert table == list(rows.values()), account  # a process a line, whatever its command holds
            assert f"{matrix.bash} {SCRIPT}" in rows.get(proc.pid, ""), account
            assert sorted(name for name in HOSTS if f"{name}/bin/python" in rows.get(pids[name], "")) == sorted(HOSTS), account
            assert sum("sleep 30" in row for row in rows.values()) >= len(HOSTS), account
            if os.path.isdir("/proc/self"):  # what /proc says of the script and the stand-ins (a process that
                # ended while it was read has a row without it): a state and five masks; the stand-ins ignore SIGINT
                ignored = {pid: re.search(r" [A-Z] SigPnd=\w+ ShdPnd=\w+ SigBlk=\w+ SigIgn=(\w+) SigCgt=\w+ ", row)
                           for pid, row in rows.items() if pid in {proc.pid, *pids.values()}}
                assert all(ignored.values()), account
                assert all(int(ignored[pids[name]].group(1), 16) & 1 << signal.SIGINT - 1 for name in HOSTS), account
                assert not int(ignored[proc.pid].group(1), 16) & 1 << signal.SIGINT - 1, account
            if os.path.isdir("/proc/pressure"):
                told = [line for line in picture if line.startswith("  the machine: load ")]
                assert len(told) == 1 and all(f"; {kind} pressure " in told[0] for kind in ("cpu", "io", "memory"))
            assert any(line.startswith("  the events: ") and "+ py3.10" in line for line in picture), account
            assert any(line.startswith("  $WORK/tmp: ") and "passing-on" in line.split() for line in picture), account
            assert "  $WORK/jobs: " in picture, account
            assert "  the last line of logs/py3.10.log: a line of the lane" in picture, account
        end = lines.index(moments[3])
        assert lines[end + 1:end + 4] == ["  its standard error:",
                                          "    " + KILLED_AFTER.format(10, names).rstrip("\n"),
                                          "    " + ENDED.format(130).rstrip("\n")], account
        with pytest.raises(AssertionError) as failure:
            _all_ended({(130, "", ""): 149, outcome: 1}, [account], 150)
        said = str(failure.value).splitlines()  # pytest indents the lines of a message after its first
        assert said[0] == str({(130, "", ""): 149, HELD: 1})
        assert [line.strip() for line in said[1:len(lines) + 1]] == [line.strip() for line in lines]
    finally:
        matrix.end_all()


def test_the_passing_on_ends_with_the_script(matrix):
    """The EXIT trap passes the interrupt on again every two seconds through a process of its own; when the script is
    killed while it waits for a job that does not end at SIGINT, that process ends too and does not go on alone"""
    standin = matrix.base / "python"
    standin.write_text(standin.read_text(encoding="utf-8").replace("trap 'exit 130' INT", "trap '' INT"),
                       encoding="utf-8")
    matrix.set_delays({"py3.10": 30})
    proc = matrix.run("--tree-sitter", sigint=signal.SIG_DFL, popen=True)
    try:
        _wait_for(lambda: "py3.10" in matrix.pids() and waiting_for_a_job(proc.pid), 20, matrix.events)
        os.killpg(proc.pid, signal.SIGINT)
        _wait_for(lambda: (matrix.work / "tmp" / "passing-on").exists(), 10, lambda: "the interrupt is not passed on")
        os.kill(proc.pid, signal.SIGKILL)
        proc.wait(timeout=10)

        def scripts_left():  # the script's own processes (its process group; the job has a group of its own)
            members = set(_session_members(proc.pid))
            return [(pid, command) for pid, _, group, command in processes()
                    if pid in members and group == proc.pid and str(matrix.script) in command]
        _wait_for(lambda: scripts_left() == [], 3, lambda: f"left: {scripts_left()}")
    finally:
        matrix.end_all()


def test_an_interrupt_kept_while_a_job_starts_ends_that_job(matrix):
    """(e), the keeping itself, made certain: a copy of the script that waits a second between starting a job and
    recording its pid (the window is otherwise microseconds); an interrupt in that second is kept, and once the job
    is known it is ended with the run, never left running"""
    text = SCRIPT.read_text(encoding="utf-8")
    widened = text.replace("  STARTED_PID=$!\n", "  STARTED_PID=$!\n  sleep 1  # the test's wider window\n", 1)
    assert widened != text
    copy = matrix.base / "repo" / "scripts" / "test-matrix.sh"
    copy.parent.mkdir(parents=True)
    (matrix.base / "repo" / "tests").mkdir()
    copy.write_text(widened, encoding="utf-8")
    matrix.script = copy
    matrix.set_delays({"py3.10": 30})
    proc = matrix.run("--tree-sitter", sigint=signal.SIG_DFL, popen=True)
    try:
        _wait_for(lambda: "py3.10" in matrix.pids(), 20, matrix.events)  # the job runs; the script is in its second
        os.killpg(proc.pid, signal.SIGINT)
        _ended_cleanly(matrix, proc, 10)
        assert "- py3.10" not in matrix.events()
    finally:
        matrix.end_all()


# MX-4 round 2, ruling 1 (review M-1 of dd22a8a8, class C): the line before the summary goes to the run's own
# standard error whatever is redirected when the interrupt is handled (a serial lane's log, the coverage run of the
# timed tests' log), once, and into no log: (arguments, the stand-in that waits)
LINE_CASES = {
    "serial-lane": ((), "py3.10"),
    "jobs-lane": (("--jobs=9",), "py3.10"),
    "coverage-timed-serial": (("--coverage",), "covtimed"),
    "coverage-timed-jobs": (("--coverage", "--jobs=9"), "covtimed"),
}


@pytest.mark.parametrize("case", sorted(LINE_CASES))
def test_the_line_before_the_summary_reaches_standard_error_and_no_log(matrix, case):
    args, waits = LINE_CASES[case]
    matrix.set_delays({waits: 30})
    proc = matrix.run("--tree-sitter", *args, sigint=signal.SIG_DFL, popen=True)
    try:
        _wait_for(lambda: waits in matrix.pids() and waiting_for_a_job(proc.pid), 20, matrix.events)
        os.killpg(proc.pid, signal.SIGINT)  # what an interrupt from the terminal does
        out, err = proc.communicate(timeout=10)
        assert (proc.returncode, err) == (130, ENDED.format(130)), err
        logs = {p.name: p.read_text(encoding="utf-8", errors="replace")
                for p in (matrix.work / "logs").iterdir() if p.is_file()}
        assert [name for name, text in logs.items() if "ended before its summary" in text] == []
    finally:
        matrix.end_all()


# Ruling 2 (review M-2 of dd22a8a8, class C): a job that does not end at SIGINT. The script passes the interrupt on
# every two seconds; after HEADRACE_MATRIX_KILL_AFTER seconds (20 by default) it ends the jobs' process groups with
# SIGKILL and names them on standard error; a second INT, TERM or HUP ends that wait at once. Nothing is left, the EXIT
# trap's work happens once, and the status is 130
KILLED_AFTER = "test-matrix.sh: SIGKILL to what still ran {} s after the interrupt: {}\n"
KILLED_AGAIN = "test-matrix.sh: SIGKILL to what still ran at a second interrupt: {}\n"
# (arguments, the stand-ins that wait 30 s and ignore SIGINT, the names the SIGKILL line gives them: the names the
# summary prints, in both paths (round 3, review L-4 of f81ea721))
STUCK = {"serial": ((), HOSTS, "py3.10"), "jobs-9": (("--jobs=9",), HOSTS, " ".join(HOSTS)),
         "serial-container": (("--linux",), ("linux3.10",), "linux3.10"),
         "serial-alone": ((), ("timing",), "timing (ts3.12)")}


def _ignoring_the_interrupt(matrix, path):
    """Every stand-in (suite, container, run alone) ignores SIGINT (its sleep inherits that), as a container whose
    process 1 does not pass it on would; the stand-ins of the path wait 30 s, and the test waits until all of them
    that run at once run (in a serial run the first)"""
    for standin in (matrix.base / "python", matrix.base / "bin" / "podman", matrix.base / "bin" / "docker"):
        standin.write_text(standin.read_text(encoding="utf-8").replace("trap 'exit 130' INT", "trap '' INT"),
                           encoding="utf-8")
    args, waits, _ = STUCK[path]
    matrix.set_delays({name: 30 for name in waits})
    return waits if "--jobs=9" in args else waits[:1]


def _all_ran_and_ended(matrix, proc, err, killed, waits=HOSTS):
    """Status 130, standard error the SIGKILL line (if any) and the line, no stuck stand-in (waits) that ran to its
    end, no temporary root and no process left"""
    assert (proc.returncode, err) == (130, killed + ENDED.format(130)), err
    assert not [e for e in matrix.events() if e in {f"- {name}" for name in waits}], matrix.events()
    assert not (matrix.work / "tmp").exists()
    _wait_for(lambda: _session_members(proc.pid) == [], 2, lambda: f"left: {_session_members(proc.pid)}")


@pytest.mark.parametrize("path", sorted(STUCK))
def test_a_job_that_ignores_the_interrupt_is_ended_with_sigkill_after_the_bound(matrix, path):
    args, stuck, names = STUCK[path]
    waits = _ignoring_the_interrupt(matrix, path)
    proc = matrix.run("--tree-sitter", *args, sigint=signal.SIG_DFL, popen=True,
                      env={"HEADRACE_MATRIX_KILL_AFTER": "2"})
    try:
        _wait_for(lambda: set(waits) <= set(matrix.pids()) and waiting_for_a_job(proc.pid), 20, matrix.events)
        os.killpg(proc.pid, signal.SIGINT)
        out, err = proc.communicate(timeout=15)
        _all_ran_and_ended(matrix, proc, err, KILLED_AFTER.format(2, names), stuck)
    finally:
        matrix.end_all()


SECOND = {"int-group": (signal.SIGINT, True), "int": (signal.SIGINT, False), "term": (signal.SIGTERM, False),
          "hup": (signal.SIGHUP, False)}


@pytest.mark.parametrize("second", sorted(SECOND))
@pytest.mark.parametrize("path", ["jobs-9", "serial"])
def test_a_second_interrupt_ends_the_wait_for_a_job_that_ignores_the_first(matrix, path, second):
    """The second signal (Ctrl-C again, or INT, TERM or HUP to the script alone) while the EXIT trap waits: the
    groups are killed at once, and the trap's work still happens, once (review r-11: a second interrupt that cut the
    trap left the jobs running and the roots in place)"""
    args, _, names = STUCK[path]
    sig, group = SECOND[second]
    waits = _ignoring_the_interrupt(matrix, path)
    proc = matrix.run("--tree-sitter", *args, sigint=signal.SIG_DFL, popen=True,
                      env={"HEADRACE_MATRIX_KILL_AFTER": "60"})
    try:
        _wait_for(lambda: set(waits) <= set(matrix.pids()) and waiting_for_a_job(proc.pid), 20, matrix.events)
        os.killpg(proc.pid, signal.SIGINT)
        _wait_for(lambda: (matrix.work / "tmp" / "passing-on").exists(), 10, lambda: "the interrupt is not passed on")
        started = time.monotonic()
        if group:
            os.killpg(proc.pid, sig)
        else:
            os.kill(proc.pid, sig)
        out, err = proc.communicate(timeout=20)  # the deadline; the bound is measured: a test of measured time
        seconds = time.monotonic() - started
        assert seconds < 8, f"the run ended {seconds:.1f} s after the second signal (at most 8 s): {err}"
        _all_ran_and_ended(matrix, proc, err, KILLED_AGAIN.format(names))
    finally:
        matrix.end_all()


def test_the_run_waits_for_what_a_job_group_still_runs_after_the_interrupt(matrix):
    """Review r-12: py3.10's stand-in ends at SIGINT at once, and a process it left in its group ends a second later,
    as a suite that cleans up does; the run ends after that process, not before it, and kills nothing"""
    matrix.set_delays({"py3.10": 30})
    proc = matrix.run("--tree-sitter", sigint=signal.SIG_DFL, popen=True, linger=["py3.10"],
                      env={"WATCHER_ON_INT": "end"})
    record = matrix.base / "lingers" / "py3.10"
    try:
        _wait_for(lambda: "py3.10" in matrix.pids() and record.with_name("py3.10.pid").exists()
                  and waiting_for_a_job(proc.pid), 20, matrix.events)
        os.killpg(proc.pid, signal.SIGINT)
        out, err = proc.communicate(timeout=10)
        assert (proc.returncode, err) == (130, ENDED.format(130)), err
        assert _session_members(proc.pid) == []
        assert record.read_text(encoding="utf-8").split() == ["SIGINT", "ENDED"]
    finally:
        matrix.end_all()


# Round 3, review M-3 of f81ea721: a second signal sent together with the first (recorded before the EXIT trap's wait
# first looks at the jobs) was lost: no bound, no SIGKILL, and a third signal ended the run with the jobs running.
# Two signals sent together may reach the script as one: two INTs (a standard signal is pending once), and an INT in
# the same instant as a TERM or HUP, whose trap the bash that macOS ships (/bin/bash) does not run in the wait builtin;
# then the bound (3 s here, the stand-ins wait 30 s) ends the run, never later. Each case runs TOGETHER_RUNS times
TOGETHER = {f"{name}-{where}": (sig, where) for name, sig in (("int", signal.SIGINT), ("term", signal.SIGTERM),
                                                               ("hup", signal.SIGHUP)) for where in ("group", "pid")}
TOGETHER_RUNS = 4


def _send(proc, sig, where):
    try:
        if where == "group":
            os.killpg(proc.pid, sig)
        else:
            os.kill(proc.pid, sig)
    except ProcessLookupError:
        pass  # the run has ended already


def _stuck_run(matrix, path, bound):
    args, _, names = STUCK[path]
    waits = _ignoring_the_interrupt(matrix, path)
    proc = matrix.run("--tree-sitter", *args, sigint=signal.SIG_DFL, popen=True,
                      env={"HEADRACE_MATRIX_KILL_AFTER": str(bound)})
    _wait_for(lambda: set(waits) <= set(matrix.pids()) and waiting_for_a_job(proc.pid), 20, matrix.events)
    return proc, names


# Quarantined (queue row second-interrupt-with-the-first-held-twice, the cause to be found by 2026-12-23): the
# designer's answer 10 of 2026-12-10, condition 3. The test failed twice without a cause, each time one run of the four
# of one item in one Linux lane of a merge gate: [/usr/bin/bash-serial-term-group] in gate 25's linux3.15 (2026-12-07),
# [/usr/bin/bash-serial-hup-group] in gate 32's linux3.10 (2026-12-10). Each time communicate had not returned 10 s
# after the two signals (a pipe of the run was still open), and the Popen of the failure shows returncode -6: the
# script's bash ended on signal 6 at some moment before Matrix.end_all, which sends only SIGKILL, looked at it. Why
# bash ended so is not known. It failed in no macOS lane; it is skipped there too, because his sentence is of the test
# ("the test is repaired or quarantined")
@pytest.mark.skip(reason="quarantined (queue row second-interrupt-with-the-first-held-twice): "
                         "the test failed twice without a cause")
@pytest.mark.parametrize("second", sorted(TOGETHER))
@pytest.mark.parametrize("path", ["jobs-9", "serial"])
def test_a_second_interrupt_sent_with_the_first_ends_the_run_at_once(matrix, path, second):
    sig, where = TOGETHER[second]
    for _ in range(TOGETHER_RUNS):
        try:
            proc, names = _stuck_run(matrix, path, 3)
            os.killpg(proc.pid, signal.SIGINT)
            _send(proc, sig, where)
            try:
                out, err = proc.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                pytest.fail(f"the run held after INT and {second} sent together")
            killed = [line for line in err.splitlines(keepends=True) if "SIGKILL" in line]
            allowed = {KILLED_AGAIN.format(names), KILLED_AFTER.format(3, names)}  # two, or one (above)
            if where == "group" and sig != signal.SIGINT:
                allowed.add("")  # the signal ended the stand-ins themselves
            assert "".join(killed) in allowed, err
            _all_ran_and_ended(matrix, proc, err, "".join(killed))
        finally:
            matrix.end_all()


@pytest.mark.parametrize("path", ["jobs-9", "serial"])
def test_a_third_interrupt_after_two_together_leaves_nothing_running(matrix, path):
    """Review M-3: INT to the group and TERM to the pid together, then INT to the pid a second later (the bound is
    60 s, the stand-ins wait 30 s): the run ends, and no process of it is left"""
    for _ in range(3):
        try:
            proc, names = _stuck_run(matrix, path, 60)
            os.killpg(proc.pid, signal.SIGINT)
            _send(proc, signal.SIGTERM, "pid")
            time.sleep(1)
            _send(proc, signal.SIGINT, "pid")
            try:
                out, err = proc.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                pytest.fail("the run held after three interrupts")
            _all_ran_and_ended(matrix, proc, err, KILLED_AGAIN.format(names))
        finally:
            matrix.end_all()


def test_the_bound_is_counted_by_the_clock(matrix):
    """Review N-2 of f81ea721: a copy of the script whose wait loop takes a second a turn (in place of 0.2 s, as a
    loaded machine stretches it); a bound of 2 s still ends the run after about 2 s, not after ten turns"""
    text = SCRIPT.read_text(encoding="utf-8")
    slowed = re.sub(r"(\n    sleep )0\.2(.*\n  done\n  if \(\( alive == 1 \)\))", r"\g<1>1\2", text)
    assert slowed != text
    copy = matrix.base / "repo" / "scripts" / "test-matrix.sh"
    copy.parent.mkdir(parents=True)
    (matrix.base / "repo" / "tests").mkdir()
    copy.write_text(slowed, encoding="utf-8")
    matrix.script = copy
    try:
        proc, names = _stuck_run(matrix, "serial", 2)
        os.killpg(proc.pid, signal.SIGINT)
        try:
            out, err = proc.communicate(timeout=7)
        except subprocess.TimeoutExpired:
            pytest.fail("a bound of 2 s did not end the run within 7 s: it counts turns, not seconds")
        _all_ran_and_ended(matrix, proc, err, KILLED_AFTER.format(2, names))
    finally:
        matrix.end_all()


def test_the_quarantine_is_of_one_test_wherever_it_runs_and_names_its_queue_row():
    """The designer's answer 10 of 2026-12-10, condition 3 (a second failure without a cause: "the test is repaired or
    quarantined before the next merge"): the one test that failed twice is skipped, on every platform, with a reason
    that names the queue row holding the date for the cause; and nothing else of this file is skipped or expected to
    fail, by a mark on a test, by a mark on an item or by a call while a test runs (the file's own skip, where there
    is no bash, is the one other mark)"""
    with open(__file__, encoding="utf-8") as source:
        text = source.read()
    marks = {name: [mark for mark in getattr(value, "pytestmark", []) if mark.name in ("skip", "skipif", "xfail")]
             for name, value in globals().items() if name.startswith("test_")}
    marked = {name: found for name, found in marks.items() if found}
    assert list(marked) == ["test_a_second_interrupt_sent_with_the_first_ends_the_run_at_once"]
    (mark,) = marked["test_a_second_interrupt_sent_with_the_first_ends_the_run_at_once"]
    assert mark.name == "skip" and not mark.args
    assert "queue row second-interrupt-with-the-first-held-twice" in mark.kwargs["reason"]
    assert pytestmark.name == "skipif"
    assert len(re.findall(r"pytest\.mark\.(?:skip|skipif|xfail)\b", text)) == 2
    assert not re.search(r"pytest\.(?:skip|xfail|param|importorskip)\(", text)


def test_the_race_held_twice_runs_alone_by_name_and_is_not_skipped():
    """The same sentence of the designer, the second test it reached (2026-12-19), in the form the lead ruled: the
    race is not skipped (the test above holds that the one skip of this file is the other test's); it is listed with
    the tests the matrix leaves out of its lanes and runs alone, by its name in the one table of such tests, with the
    queue row that holds its cause"""
    from _timed import timed_node_ids
    node = "tests/test_matrix_exit.py::test_an_interrupt_while_a_job_starts_ends_the_run_at_once"
    assert node in timed_node_ids(SCRIPT.parent.parent, ["tests/test_matrix_exit.py"])
    from _timed import ALONE_BY_NAME
    assert ALONE_BY_NAME[node]["queue_row"] == "interrupt-while-a-job-starts-held-once"
