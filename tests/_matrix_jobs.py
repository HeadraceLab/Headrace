"""The stand-ins and the runner of the tests of scripts/test-matrix.sh --jobs=N (tests/test_matrix_jobs.py and
tests/test_matrix_jobs_interrupts.py): the outputs the stand-in suites print, the stand-in uv, interpreter and
container engine with the watcher they can leave behind, the Matrix that runs the script with them on PATH, the
process helpers, and the account a test keeps of a run that was held (held_account). The fixture `matrix` that starts
a Matrix, once per bash found, is in tests/conftest.py."""
import functools
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "test-matrix.sh"
HOSTS = ("py3.10", "py3.11", "py3.12", "py3.13", "py3.14", "py3.15", "ts3.12")
CONTAINERS = ("linux3.10", "linux3.15")  # the containers without the extra; the timed tests run alone in both
TS_CONTAINER = "linuxts3.12"  # with --tree-sitter --linux: the container with the tree-sitter extra
ALL = HOSTS + CONTAINERS + (TS_CONTAINER,)


def _bashes():
    found = []
    for candidate in (shutil.which("bash"), "/bin/bash"):
        if candidate and os.path.exists(candidate) and os.path.realpath(candidate) not in {os.path.realpath(b) for b in found}:
            found.append(candidate)
    return found

FAILING = ("....F..F\n"
           "=========================== short test summary info ============================\n"
           "FAILED tests/test_a.py::test_one - AssertionError: one\n"
           "FAILED tests/test_b.py::test_two - ValueError: two\n"
           "2 failed, 6 passed in 0.10s\n")
PASSING = "........\n8 passed in 0.10s\n"
TIMED_LIST = ("tests/test_t.py::test_linear", "tests/test_t.py::TestQuick::test_fast")
# The two listed functions alone: three items (test_linear has two parameters), with the conftest's result lines
ALONE_ITEMS = ("tests/test_t.py::test_linear[1024]", "tests/test_t.py::test_linear[4096]",
               "tests/test_t.py::TestQuick::test_fast")
PASSING_ALONE = "...\n" + "".join(f"timed-result\tpassed\t{item}\t\n" for item in ALONE_ITEMS) + "3 passed in 0.10s\n"
FAIL_ALONE = ("F..\ntimed-result\tfailed\ttests/test_t.py::test_linear[1024]\t\n"
              "timed-result\tpassed\ttests/test_t.py::test_linear[4096]\t\n"
              "timed-result\tpassed\ttests/test_t.py::TestQuick::test_fast\t\n"
              "FAILED tests/test_t.py::test_linear[1024] - AssertionError: slow\n1 failed, 2 passed in 0.10s\n")
MANY = ("E" * 23 + "\n=========================== short test summary info ============================\n"
        + "".join(f"ERROR tests/test_c.py::test_{i} - OSError\n" for i in range(23))
        + "23 errors in 0.20s\n")



def many_ids(count):
    """count node ids of about 110 characters, as the failing items of a large suite would print them"""
    return [f"tests/test_some_long_module_name_{i % 40:02d}.py::test_a_long_name_of_a_test_that_measures_time_and_"
            f"fails_{i:04d}[case-{i}]" for i in range(count)]


def failing_alone(ids, results=True):
    """A run alone in which every id fails: its result lines (unless results is false), then pytest's short summary"""
    lines = "".join(f"timed-result\tfailed\t{i}\t\n" for i in ids) if results else ""
    return ("F" * len(ids) + "\n" + lines
            + "=========================== short test summary info ============================\n"
            + "".join(f"FAILED {i} - AssertionError: slow\n" for i in ids) + f"{len(ids)} failed in 9.99s\n")

# Every stand-in: record the start, wait the delay named for this environment, record the end, print its output.
# Its pid is written (by a builtin, just before the wait) for the interrupt test, which sends SIGINT once every pid
# is there: sh takes an interrupt that lands while it waits for a command that then exits normally as handled by that
# command and goes on, so nothing but the wait may follow the pid; the trap ends it on SIGINT as a suite ends. An
# environment named in the linger file leaves a watcher behind in its process group (see WATCHER)
COMMON = """
trap 'exit 130' INT
echo "+ $name" >> "$EVENTS"
[ -n "$SIGNALS" ] && "$REAL_PYTHON" -c 'import signal, sys; print(sys.argv[1], signal.getsignal(signal.SIGINT) is signal.default_int_handler)' "$name" >> "$SIGNALS"
if grep -qx "$name" "$LINGER"; then "$REAL_PYTHON" "$WATCHER" "$LINGERS/$name" >/dev/null 2>&1 & fi
delay=$(sed -n "s/^$name //p" "$DELAYS")
[ -n "$PIDS" ] && echo $$ > "$PIDS/$name"
[ -n "$delay" ] && sleep "$delay"
echo "- $name" >> "$EVENTS"
cat "$OUTS/$name.out"
exit "$(cat "$OUTS/$name.code")"
"""
UV = """#!/bin/sh
# stand-in uv: "uv venv -q --allow-existing DIR -p VERSION" makes DIR/bin/python; "uv pip install -q -p PY ..." succeeds.
# A delay named uv-venv, uv-pip (an environment's own packages), uv-pip-coverage or uv-pip-lint makes that call wait,
# its pid written under the same name just before
step="uv-$1"
case "$*" in *coverage\\>=*) step=uv-pip-coverage ;; *ruff==*) step=uv-pip-lint ;; esac
delay=$(sed -n "s/^$step //p" "$DELAYS")
if [ -n "$delay" ]; then [ -n "$PIDS" ] && echo $$ > "$PIDS/$step"; sleep "$delay"; fi
if [ "$1" = venv ]; then
  name=$(basename "$4")
  echo "uv venv $name" >> "$CALLS"
  if grep -qx "$name" "$FAIL_VENV"; then echo "error: no interpreter found for $name" >&2; exit 2; fi
  mkdir -p "$4/bin"
  cp "$STANDIN_PYTHON" "$4/bin/python"
  chmod +x "$4/bin/python"
else
  echo "uv pip $(basename "$(dirname "$(dirname "$5")")")" >> "$CALLS"
fi
exit 0
"""
# The stand-in interpreter answers three calls: the list of the tests of measured time (tests/_timed.py: the list
# file and its status, after the delay named "list" when one is), the run of those tests alone (HEADRACE_NO_TIMED not 1: a line "alone <name> <TMPDIR>
# <HEADRACE_TIMED_RESULTS> <args>" in the timing record, the start and end in the events, between them the pid as
# "timing" and the delay named "timing", and the output of the try: timing<k>.out and .code), and an
# environment's suite in its lane (a line "<name> <TMPDIR> <HEADRACE_NO_TIMED> <basetemp> <made>" in the lanes record,
# "made" when the temporary directory existed when the suite started, then COMMON)
PYTHON = """#!/bin/sh
name=$(basename "$(dirname "$(dirname "$0")")")
case "$2" in
  */scripts/matrix_skips.py) exec "$REAL_PYTHON" "$@" ;;  # the tables at the end: the real script reads the logs
  */tests/_timed.py)
    delay=$(sed -n "s/^list //p" "$DELAYS")
    if [ -n "$delay" ]; then [ -n "$PIDS" ] && echo $$ > "$PIDS/list"; sleep "$delay"; fi
    echo "list $name $3" >> "$TIMING"; cat "$TIMED"; exit "$(cat "$TIMED.code")" ;;
esac
case "$*" in
  "-c import coverage") exit 0 ;;
  *"-m ruff "*|*"coverage run --append"*)
    case "$*" in *"-m ruff "*) step=ruff ;; *) step=covtimed ;; esac
    echo "+ $step" >> "$EVENTS"
    trap 'exit 130' INT
    delay=$(sed -n "s/^$step //p" "$DELAYS")
    [ -n "$PIDS" ] && echo $$ > "$PIDS/$step"
    [ -n "$delay" ] && sleep "$delay"
    echo "- $step" >> "$EVENTS"
    exit 0 ;;
  *"-m mypy "*) echo "Success: no issues found in 1 source file"; exit 0 ;;
  *"coverage json"*|*coverage_record.py*)
    delay=""
    case "$*" in *"coverage json"*) delay=$(sed -n "s/^covjson //p" "$DELAYS") ;; esac
    if [ -n "$delay" ]; then [ -n "$PIDS" ] && echo $$ > "$PIDS/covjson"; sleep "$delay"; fi
    echo "$*" >> "$TIMING.cover"; echo "lines 81.2 %, branches 70.4 %"; exit 0 ;;
esac
basetemp=""
for arg in "$@"; do case "$arg" in --basetemp=*) basetemp=${arg#--basetemp=} ;; esac; done
if [ "$HEADRACE_NO_TIMED" != 1 ]; then
  try=$(($(grep -c "^alone $name " "$TIMING") + 1))
  echo "alone $name $TMPDIR $HEADRACE_TIMED_RESULTS $*" >> "$TIMING"
  echo "+ timing" >> "$EVENTS"
  [ -d "$TMPDIR" ] && ls "$(dirname "$(dirname "$TMPDIR")")" > "$TIMING.seen"
  trap 'exit 130' INT
  delay=$(sed -n "s/^timing$try //p" "$DELAYS")
  [ -z "$delay" ] && delay=$(sed -n "s/^timing //p" "$DELAYS")
  [ -n "$PIDS" ] && echo $$ > "$PIDS/timing$try" && echo $$ > "$PIDS/timing"
  [ -n "$delay" ] && sleep "$delay"
  echo "- timing" >> "$EVENTS"
  cat "$OUTS/timing$try.out"
  exit "$(cat "$OUTS/timing$try.code")"
fi
echo "run $name" >> "$CALLS"
echo "$name $TMPDIR $HEADRACE_NO_TIMED $basetemp $([ -d "$TMPDIR" ] && echo made)" >> "$LANES"
""" + COMMON
# The stand-in container engine: a run with HEADRACE_TIMED_RESULTS=1 is a run of the timed tests alone in that
# container (MX-4 (h): the whole list, in linux3.10 and linux3.15 at the same time): a line "alone <name>
# <MATRIX_NODES>" in the timing record, its arguments in engines/<name>.alone<k>, the start and end in the events
# ("+ timing-<name>"), between them its pid as "timing-<name>.<k>" and the delay named "timing-<name>.<k>" or
# "timing-<name>", and the output of the try: timing-<name>.<k>.out and .code when set for that container, else
# linuxtiming<k>.out and .code; any other run is a lane (its arguments in engines/<name>, then COMMON), named
# linuxts<version> when it is given MATRIX_EXTRA (the tree-sitter container)
ENGINE = """#!/bin/sh
# stand-in container engine: "run --rm ... docker.io/library/python:V-slim bash -c SCRIPT"
alone=""; nodes=""; extra=""
for arg in "$@"; do
  case "$arg" in
    *python:*-slim) v=${arg##*python:}; name="linux${v%-slim}" ;;
    HEADRACE_TIMED_RESULTS=1) alone=1 ;;
    MATRIX_NODES=*) nodes=${arg#MATRIX_NODES=} ;;
    MATRIX_EXTRA=*) extra=1 ;;
  esac
done
[ -n "$extra" ] && name="linuxts${name#linux}"
if [ -n "$alone" ]; then
  try=$(($(grep -c "^alone $name " "$TIMING") + 1))
  echo "alone $name $nodes" >> "$TIMING"
  printf '%s\\n' "$@" > "$ENGINES/$name.alone$try"
  echo "+ timing-$name" >> "$EVENTS"
  trap 'exit 130' INT
  delay=$(sed -n "s/^timing-$name.$try //p" "$DELAYS")
  [ -z "$delay" ] && delay=$(sed -n "s/^timing-$name //p" "$DELAYS")
  [ -n "$PIDS" ] && echo $$ > "$PIDS/timing-$name.$try"
  [ -n "$delay" ] && sleep "$delay"
  echo "- timing-$name" >> "$EVENTS"
  out="$OUTS/timing-$name.$try"
  [ -f "$out.out" ] || out="$OUTS/linuxtiming$try"
  cat "$out.out"
  exit "$(cat "$out.code")"
fi
echo "run $name" >> "$CALLS"
printf '%s\\n' "$@" > "$ENGINES/$name"
if grep -qx "$name" "$FAIL_START"; then echo "Error: $name: image not known" >&2; exit 125; fi
""" + COMMON
# A process that outlives its stand-in in the job's process group, so that the group of a job that has ended still
# exists: it writes the name of every SIGINT and SIGUSR1 it receives to its record, in the order received, and ends
# on SIGUSR1; its pid goes to <record>.pid once both handlers are in place. With WATCHER_ON_INT=end it ends at a
# SIGINT too, a second later, as a suite that cleans up does, and writes ENDED to its record last
WATCHER = """import os, signal, sys, time
record = sys.argv[1]
def note(number, frame):
    with open(record, "a") as out:
        out.write(signal.Signals(number).name + "\\n")
    if number == signal.SIGUSR1:
        sys.exit(0)
    if os.environ.get("WATCHER_ON_INT") == "end":
        time.sleep(1)
        with open(record, "a") as out:
            out.write("ENDED\\n")
        sys.exit(0)
signal.signal(signal.SIGINT, note)
signal.signal(signal.SIGUSR1, note)
with open(record + ".tmp", "w") as out:
    out.write(str(os.getpid()))
os.rename(record + ".tmp", record + ".pid")
deadline = time.monotonic() + 60
while time.monotonic() < deadline:
    time.sleep(0.05)
"""


def _start_as_a_terminal_starts(sigint):
    """In the child before the script: SIGINT as the test asks (sigint; None: as inherited); SIGHUP at its default (why:
    tests/test_matrix_exit.py::test_the_script_starts_with_the_hangup_at_its_default_whatever_the_suite_inherited)"""
    signal.signal(signal.SIGHUP, signal.SIG_DFL)
    if sigint is not None:
        signal.signal(signal.SIGINT, sigint)


class Matrix:
    def __init__(self, base, bash):
        self.base, self.bash = base, bash
        self.script = SCRIPT  # a test may run a copy (a mutant of its own: tests/test_matrix_exit.py)
        self.work = base / "work"
        self.outs = base / "outs"
        self.outs.mkdir()
        bin_dir = base / "bin"
        bin_dir.mkdir()
        for name, text in (("uv", UV), ("podman", ENGINE), ("docker", ENGINE)):
            (bin_dir / name).write_text(text, encoding="utf-8")
            (bin_dir / name).chmod(0o755)
        (base / "python").write_text(PYTHON, encoding="utf-8")
        (base / "watcher.py").write_text(WATCHER, encoding="utf-8")
        (base / "lingers").mkdir()
        for name in ("calls", "events", "delays", "fail_venv", "fail_start"):
            (base / name).write_text("", encoding="utf-8")
        (base / "engines").mkdir()
        self.set_timed(TIMED_LIST)
        self.set_timing([(PASSING_ALONE, 0)] * 3)
        self.set_timing([(PASSING_ALONE, 0)] * 3, linux=True)
        self.path = f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"
        self.started = []  # the runs started in the background, ended by end_all() whatever the test did
        self.last_args = ()
        self.set_outputs({name: (PASSING, 0) for name in ALL})

    def set_outputs(self, outputs):
        for name, (text, code) in outputs.items():
            (self.outs / f"{name}.out").write_text(text, encoding="utf-8")
            (self.outs / f"{name}.code").write_text(str(code), encoding="utf-8")

    def set_timed(self, nodes, code=0):
        """What tests/_timed.py prints (one node id a line) and its exit status"""
        (self.base / "timed").write_text("".join(f"{node}\n" for node in nodes), encoding="utf-8")
        (self.base / "timed.code").write_text(str(code), encoding="utf-8")

    def set_timing(self, tries, linux=False):
        """The output and exit status of each run of the timed tests alone, in order: on the host, or with linux in
        both containers (linux True) or in the one named (linux "linux3.10" or "linux3.15")"""
        for number, (text, code) in enumerate(tries, start=1):
            stem = (f"timing-{linux}.{number}" if isinstance(linux, str) else f"linuxtiming{number}" if linux
                    else f"timing{number}")
            (self.outs / f"{stem}.out").write_text(text, encoding="utf-8")
            (self.outs / f"{stem}.code").write_text(str(code), encoding="utf-8")

    def set_delays(self, delays):
        (self.base / "delays").write_text("".join(f"{n} {d}\n" for n, d in delays.items()), encoding="utf-8")

    def run(self, *args, path=None, fail_venv=(), fail_start=(), sigint=None, popen=False, linger=(), env=None):
        self.last_args, extra = args, env
        (self.base / "fail_venv").write_text("".join(f"{n}\n" for n in fail_venv), encoding="utf-8")
        (self.base / "linger").write_text("".join(f"{n}\n" for n in linger), encoding="utf-8")
        (self.base / "fail_start").write_text("".join(f"{n}\n" for n in fail_start), encoding="utf-8")
        for name in ("calls", "events", "signals", "timing", "lanes"):
            (self.base / name).write_text("", encoding="utf-8")
        for record in (self.base / "engines").iterdir():
            record.unlink()
        pids = self.base / "pids"
        shutil.rmtree(pids, ignore_errors=True)
        pids.mkdir()
        if self.work.exists():
            shutil.rmtree(self.work)
        env = {**os.environ, "PATH": path or self.path, "HEADRACE_MATRIX_DIR": str(self.work),
               "STANDIN_PYTHON": str(self.base / "python"), "OUTS": str(self.outs),
               "CALLS": str(self.base / "calls"), "EVENTS": str(self.base / "events"),
               "DELAYS": str(self.base / "delays"), "FAIL_VENV": str(self.base / "fail_venv"),
               "FAIL_START": str(self.base / "fail_start"), "PIDS": str(pids), "SIGNALS": "",
               "REAL_PYTHON": sys.executable, "LINGER": str(self.base / "linger"),
               "LINGERS": str(self.base / "lingers"), "WATCHER": str(self.base / "watcher.py"),
               "TIMING": str(self.base / "timing"), "TIMED": str(self.base / "timed"),
               "LANES": str(self.base / "lanes"), "ENGINES": str(self.base / "engines")}
        env.pop("HEADRACE_MATRIX_KILL_AFTER", None)
        env.update(extra or {})
        if sigint is not None:
            env["SIGNALS"] = str(self.base / "signals")
        env.pop("HEADRACE_PRIVATE_TERMS", None)
        env.pop("HEADRACE_TEST_PARSE_ISOLATION", None)
        preexec = functools.partial(_start_as_a_terminal_starts, sigint)
        if popen:
            proc = subprocess.Popen([self.bash, str(self.script), *args], env=env, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True, preexec_fn=preexec, start_new_session=True)
            self.started.append(proc)
            return proc
        return subprocess.run([self.bash, str(self.script), *args], env=env, capture_output=True, text=True, timeout=120,
                              preexec_fn=preexec)

    def end_all(self):
        """End every background run and everything it started: the script was started in a session of its own, and
        every job, stand-in and child of theirs stays in that session (the jobs' own process groups included)"""
        while self.started:
            proc = self.started.pop()
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                members = _session_members(proc.pid)
                if not members:
                    break
                for pid in members:
                    try:
                        os.kill(pid, signal.SIGKILL)
                    except OSError:
                        pass
                if proc.poll() is None:
                    proc.kill()
                proc.poll()
                time.sleep(0.05)
            proc.communicate(timeout=10)

    def cover_calls(self):
        """The coverage json and record calls of the stand-in interpreter, in order"""
        record = self.base / "timing.cover"
        return record.read_text(encoding="utf-8").splitlines() if record.exists() else []

    def calls(self):
        return (self.base / "calls").read_text(encoding="utf-8").splitlines()

    def events(self):
        return (self.base / "events").read_text(encoding="utf-8").splitlines()

    def signals(self):
        return dict(line.split() for line in (self.base / "signals").read_text(encoding="utf-8").splitlines())

    def pids(self):
        found = {p.name: p.read_text(encoding="utf-8").strip() for p in (self.base / "pids").iterdir()}
        return {name: int(pid) for name, pid in found.items() if pid}  # a file being written is not there yet

    def timing_calls(self):
        """The lines of the timing record: "list <name> <root>", "alone <name> <TMPDIR> <results> <args>" and
        "alone linux3.15 <nodes>" """
        return (self.base / "timing").read_text(encoding="utf-8").splitlines()

    def lanes(self):
        """{name: (TMPDIR, HEADRACE_NO_TIMED, basetemp, whether TMPDIR existed at the start)} of the suites run in lanes"""
        found = {}
        for line in (self.base / "lanes").read_text(encoding="utf-8").splitlines():
            parts = line.split(" ")
            found[parts[0]] = (parts[1], parts[2], parts[3], parts[4] == "made")
        return found

    def engine_args(self, name):
        return (self.base / "engines" / name).read_text(encoding="utf-8").splitlines()

    def tables(self, names, unread=()):
        """The two tables the script prints last, for lanes whose logs hold no SKIPPED line (see tables())"""
        return tables(names, unread)

    def timing(self, env="ts3.12", line=None):
        """The timing line the script prints after the lanes' blocks (by default: the two listed tests passed alone at
        the first run, and with --linux in the last run in both containers too; the line counts their items, three,
        as a lane counts what it deselects: review N1 of 322d96bc)"""
        if line is None:
            line = f"PASS {len(ALONE_ITEMS)} tests alone in {env} (1 of 3 runs)"
            if "--linux" in self.last_args:
                line += "".join(f", {len(ALONE_ITEMS)} alone in {name} (1 of 3 runs)" for name in CONTAINERS)
        return f"{'timing':<10} {line}\n"

    def log(self, name):
        return self.work / "logs" / f"{name}.log"

    def block(self, name, text):
        """The block the script prints for an environment whose log holds text (see report() in the script)"""
        lines = text.splitlines()
        names = [line for line in lines if re.match(r"^(FAILED|ERROR) ", line)]
        out = [f"{name:<10} {lines[-1] if lines else ''}"]
        if names:
            out += [f"  {line}" for line in names[:20]]
            if len(names) > 20:
                out.append(f"  ... and {len(names) - 20} more")
            out.append(f"  full output: {self.log(name)}")
        return "".join(f"{line}\n" for line in out)

    def expected(self, names):
        return "".join(self.block(n, (self.outs / f"{n}.out").read_text(encoding="utf-8")) for n in names)


def _session_members(sid):
    """The live processes of session sid (zombies, which are only waiting to be reaped, left out)"""
    if os.path.isdir("/proc/self"):
        pids = [int(p) for p in os.listdir("/proc") if p.isdigit()]
    else:
        pids = [int(p) for p in subprocess.run(["ps", "-A", "-o", "pid="], capture_output=True, text=True,
                                               check=True).stdout.split()]
    members = []
    for pid in pids:
        try:
            if os.getsid(pid) == sid and not _zombie(pid):
                members.append(pid)
        except OSError:
            pass
    return members


def waiting_for_a_job(pid):
    """Whether the script pid waits for a lane, container or run alone of its own (its waiter, a child `sh -c ...
    waiter <job>`, runs): the state in which an interrupt from the terminal must end the run. A signal that lands on
    bash between two of its own commands is held until its next foreground command ends (the bash of macOS and of
    Linux alike), so the interrupt tests send theirs once the script waits"""
    if os.path.isdir("/proc/self"):
        found = []
        for entry in os.listdir("/proc"):
            if not entry.isdigit():
                continue
            try:
                with open(f"/proc/{entry}/stat", encoding="utf-8") as stat:
                    ppid = int(stat.read().rsplit(")", 1)[1].split()[1])
                with open(f"/proc/{entry}/cmdline", "rb") as cmdline:
                    command = cmdline.read().replace(b"\0", b" ").decode("utf-8", "replace")
            except OSError:
                continue
            if ppid == pid:
                found.append(command)
    else:
        rows = subprocess.run(["ps", "-A", "-o", "ppid=,command="], capture_output=True, text=True).stdout.splitlines()
        found = [row.split(None, 1)[1] for row in rows if len(row.split(None, 1)) == 2 and row.split()[0] == str(pid)]
    return any(" waiter " in f" {command} " for command in found)


def processes():
    """[(pid, parent pid, process group, command)] of every process: from /proc where it exists (a slim Linux image
    has no ps), else from ps"""
    if os.path.isdir("/proc/self"):
        found = []
        for entry in os.listdir("/proc"):
            if not entry.isdigit():
                continue
            try:
                with open(f"/proc/{entry}/stat", encoding="utf-8") as stat:
                    fields = stat.read().rsplit(")", 1)[1].split()
                with open(f"/proc/{entry}/cmdline", "rb") as cmdline:
                    command = cmdline.read().replace(b"\0", b" ").decode("utf-8", "replace").strip()
            except OSError:
                continue
            found.append((int(entry), int(fields[1]), int(fields[2]), command))
        return found
    rows = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,pgid=,command="], capture_output=True, text=True).stdout
    return [(int(r.split()[0]), int(r.split()[1]), int(r.split()[2]), r.split(None, 3)[3])
            for r in rows.splitlines() if len(r.split()) > 3]


def waiters(pid):
    """The pids of the script pid's waiters (children whose command holds the word waiter)"""
    return [child for child, parent, _, command in processes() if parent == pid and " waiter " in f" {command} "]


def _zombie(pid):
    if os.path.isdir("/proc/self"):
        with open(f"/proc/{pid}/stat", encoding="utf-8") as stat:
            return stat.read().rsplit(")", 1)[1].split()[0] == "Z"
    state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout
    return state.strip().startswith("Z")


# The account of a run that was held: what a test keeps for its failure's message when a run it interrupted had not
# ended at its bound, so that the failure explains itself (queue row interrupt-while-a-job-starts-held-once, its
# fourth item: two such failures, of 2026-12-09 and 2026-12-19, left nothing but a count). The clock readings are for
# a reader: nothing is subtracted from them and no test judges them
def moment():
    """The two clocks now, as words: the monotonic clock in seconds and the wall clock to the millisecond"""
    monotonic = time.monotonic()
    wall = time.time()
    return (f"monotonic {monotonic:.3f} s, wall clock {time.strftime('%H:%M:%S', time.localtime(wall))}"
            f".{int(wall % 1 * 1000):03d}")


def _text(path):
    """What a file holds, or the reason it cannot be read, in angle brackets"""
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError as error:
        return f"<{error}>"


def _state(pid):
    """What /proc says of a process, where there is one: its state, then the signals it has pending (to the thread,
    to the process), blocked, ignored and caught, as the masks of /proc/<pid>/status without their leading zeros;
    else nothing"""
    fields = dict(line.split(":", 1) for line in _text(f"/proc/{pid}/status").splitlines() if ":" in line)
    if "State" not in fields:
        return ""
    masks = [f"{key}={fields.get(key, '?').strip().lstrip('0') or '0'}"
             for key in ("SigPnd", "ShdPnd", "SigBlk", "SigIgn", "SigCgt")]
    return " ".join([fields["State"].split()[0], *masks])


def _picture(matrix, proc):
    """The lines of what a run looks like now: the processes of its session, the jobs' pid files, the events, the
    script's temporary roots and job statuses, the last line of each log, and on Linux the machine's load and
    pressure"""
    members = set(_session_members(proc.pid))
    lines = ["  the processes of the run's session (pid, parent, group, what /proc says of its state and signals, "
             "command):"]
    # a process a line, its command whole: a stand-in's command starts with the path of its environment, which under
    # a long temporary directory is longer than any cut, and the environment's name is at its end
    lines += [f"    {pid} {parent} {group} {_state(pid)} {' '.join(command.split())}".rstrip()
              for pid, parent, group, command in sorted(processes()) if pid in members]
    pids = matrix.pids()
    lines.append("  the jobs' pid files: " + " ".join(f"{name}={pids[name]}" for name in sorted(pids)))
    lines.append("  the events: " + ", ".join(matrix.events()))
    for name in ("tmp", "jobs"):
        root = matrix.work / name
        found = sorted(path.relative_to(root).as_posix() for path in root.rglob("*")) if root.is_dir() else ["(none)"]
        lines.append(f"  $WORK/{name}: " + " ".join(found))
    logs = matrix.work / "logs"
    for log in sorted(logs.iterdir()) if logs.is_dir() else []:
        last = _text(log).splitlines()[-1:] if log.is_file() else []
        lines += [f"  the last line of logs/{log.name}: {last[0][:300]}"] if last else []
    if os.path.isdir("/proc/pressure"):
        lines.append("  the machine: load " + _text("/proc/loadavg").strip() + "".join(
            f"; {kind} pressure {_text(f'/proc/pressure/{kind}').splitlines()[0]}" for kind in ("cpu", "io", "memory")))
    return lines


def held_account(matrix, proc, bound, sent, seen, more=40):
    """The account of the run proc, which had not ended bound seconds after the interrupt sent at the moment `sent`
    (seen: whether what the test waited for before the interrupt was there): the clocks at the interrupt and at the
    bound, the run's picture at the bound and two seconds later, then how the run ended by itself within `more`
    seconds (a run in its EXIT trap ends at the script's own bound, with a line that names what it killed; one that
    never saw the interrupt runs to its summary) with what it wrote, or its picture when it still runs"""
    lines = [f"a race held: the run {proc.pid} had not ended {bound} s after the interrupt (py3.10's root "
             f"{'seen' if seen else 'NOT seen within 20 s'})",
             f"  the interrupt was sent at {sent}", f"  the bound passed at {moment()}", *_picture(matrix, proc)]
    time.sleep(2)
    if proc.poll() is None:
        lines += [f"  two seconds later, at {moment()}:", *_picture(matrix, proc)]
    try:
        proc.wait(timeout=more)
    except subprocess.TimeoutExpired:
        return "\n".join([*lines, f"  the run still ran {more} s later, at {moment()}:", *_picture(matrix, proc)])
    lines.append(f"  the run ended with status {proc.returncode} at {moment()}")
    out, err = proc.communicate(timeout=10)
    for name, text in (("standard error", err), ("standard output", out)):
        lines += [f"  its {name}:", *(f"    {line}" for line in text.splitlines()[-40:])]
    return "\n".join(lines)


MIXED = {"py3.10": (FAILING, 1), "py3.11": (PASSING, 0), "py3.12": (PASSING, 0), "py3.13": (MANY, 1),
         "py3.14": (PASSING, 0), "py3.15": (PASSING, 0), "ts3.12": (PASSING, 0), "linux3.10": (FAILING, 1),
         "linux3.15": (PASSING, 0), TS_CONTAINER: (PASSING, 0)}


def tables(names, unread=()):
    """The two tables the script prints last (scripts/matrix_skips.py) for the lanes named, in order, when no lane's log
    holds a SKIPPED line; the lanes in unread have logs that end without pytest's summary line"""
    read = [name for name in names if name not in unread]
    out = [f"skips by reason: none in the {len(read)} {'lane' if len(read) == 1 else 'lanes'} read"]
    if unread:
        out.append(f"  not read: {', '.join(unread)} (the log ends without pytest's summary line)")
    out.append("tests run in no lane (skipped in every lane): "
               + ("not made, since not every lane was read" if unread else "none"))
    return "".join(f"{line}\n" for line in out)


def _serial_calls(names):
    calls = []
    for name in names:
        if name in HOSTS:
            calls += [f"uv venv {name}", f"uv pip {name}"]
        calls.append(f"run {name}")
    return calls
