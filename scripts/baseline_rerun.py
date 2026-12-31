#!/usr/bin/env python3
"""Run the full pytest suite once and write the baseline artifacts of a full rerun on a fresh machine.

Usage:
    python3 scripts/baseline_rerun.py [--repo DIR] [--work DIR] [--python PATH] [--venv DIR]
                                      [--report] [--force] [--runs N] [--reruns | --no-reruns]
                                      [--timeout SECONDS] [--matrix-logs DIR]
    python3 scripts/baseline_rerun.py --reuse-log FILE [--only TESTFILE] [--report]
    python3 scripts/baseline_rerun.py --dry-run [--work DIR] [--report]

The runner runs the whole suite once, the timing tests included, and writes its log and what it reads from the log:

- preflight: the repository, the interpreter and its dependencies, the free disk space and an
  existing log are checked before pytest starts, and a failed required check stops the run with one actionable line;
  battery power, a virtual machine, less than 8 GB of memory and a missing uv are reported and do not stop it. A work
  directory inside the repository, or one that cannot be written, is refused before the checks start;
- the run: the whole suite runs (the timing tests included) into full.log; the summary, the failures and the
  skips are parsed in Python, so CRLF logs and empty failure sets behave like LF logs and no failure set; failures.tsv,
  failed-nodes.txt, timed-nodes.txt and timed-failed.txt are written;
- the reruns: with --reruns (the default of a fresh run), every node id of timed-failed.txt runs --runs times (3 by
  default) in its own pytest process with a fresh --basetemp, and the verdict of its runs is drawn; a checkpoint
  under --work resumes an interrupted rerun, and --force starts it over;
- the report (--report) with the environment, the baseline numbers, the failures grouped by file, the timing
  failures and their verdicts, the conclusion and the not-verified list, plus baseline.json with the same numbers.

Everything is written under --work, which must be outside the repository. The runner's own exit status is 0 when the
artifacts were written, even when pytest failed, and 2 on an operational error. --reuse-log parses an existing log and
starts no pytest process. --only runs a subset for a quick check. --matrix-logs reads lane logs that
scripts/test-matrix.sh already wrote and adds them as a cross-check; it never starts the matrix. --dry-run builds a
small fixture project under --work, runs the same pipeline on it, repeats the parse on a CRLF copy and on a passing
log, and reports PASS or FAIL without touching the repository.
"""
import argparse
import ctypes
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

SUMMARY_WORDS = ("passed", "failed", "error", "errors", "skipped", "xfailed", "xpassed", "deselected")
COUNT = re.compile(r"(\d+) (" + "|".join(SUMMARY_WORDS) + r")\b")
DURATION = re.compile(r"\bin (\d+(?:\.\d+)?)s\b")
FAILURE = re.compile(r"^(FAILED|ERROR)\s+(.+?)(?: - (.*))?$")
PARAMETER = re.compile(r"\[[^\]]*\]$")
# pytest's -rs summary line: SKIPPED [<count>] <path>:<line>: <reason> (no space after the path's colon)
SKIPPED = re.compile(r"^SKIPPED \[(\d+)\] (.+?):(\d+): (.*)$")
# A failure whose message holds a measured time, a ratio or a bound is a witness of a timing assertion
TIMING_HINT = re.compile(r"\b\d+(?:\.\d+)?\s*(?:s|ms|seconds?|minutes?)\b|\bfastest\b|\bratio\b|\bat most\b"
                         r"|\b[Ee]lapsed\b")
ASSERTION_HINT = re.compile(r"\bassert\b|AssertionError", re.I)
# A comparison of fractional values: what a timing test asserts when its message carries no unit
FLOATS = re.compile(r"\b\d+\.\d+\b")
SECONDS = re.compile(r"\b\d+(?:\.\d+)?\s*(?:s|ms|seconds?)\b")
RATIO = re.compile(r"\b\d+(?:\.\d+)?\s*(?:x|times)\b")
NO_TESTS = "no tests ran"
DISK_MINIMUM = 3 * 1024 ** 3
MEMORY_MINIMUM = 8 * 1024 ** 3
# Windows stops at 260 characters; pytest adds its own directories below --basetemp, so stop well before it
PATH_LIMIT = 240
REPORT_SECTIONS = ("## Environment", "## Baseline (full run, timing tests included)",
                   "## Failures grouped by file", "## Timing failures (intersection with tests/_timed.py)",
                   "## Conclusion", "## Not verified")

FIXTURE_CONFIG = """[tool.pytest.ini_options]
testpaths = ["tests"]
"""

FIXTURE_TIMING = """print("tests/test_sample.py::test_plain")
print("tests/test_sample.py::test_param")
print("tests/test_sample.py::test_space")
"""

FIXTURE_TESTS = """import pytest


def test_plain():
    assert 1 == 2


@pytest.mark.parametrize("n", [1, 2])
def test_param(n):
    assert n == 99


@pytest.mark.parametrize("value", [pytest.param("no", id="a b")])
def test_space(value):
    assert value == "yes"


@pytest.fixture
def broken():
    raise RuntimeError("setup boom")


def test_setup(broken):
    pass


def test_pass():
    assert True
"""

# The facts of the interpreter that runs the suite: its versions of pytest and of every tree-sitter distribution
PROBE = """
import json
from importlib import metadata


def version(name):
    try:
        return metadata.version(name)
    except Exception:
        return None


grammars = {}
for dist in metadata.distributions():
    name = dist.metadata["Name"] or ""
    if name.lower() == "tree-sitter" or name.lower().startswith("tree-sitter-"):
        grammars[name] = dist.version
print(json.dumps({"pytest": version("pytest"), "grammars": grammars}))
"""


class RunnerError(Exception):
    """An operational error: the runner stops before writing a baseline that would be wrong or incomplete."""


@dataclass
class Failure:
    """One FAILED or ERROR line of the short summary."""

    outcome: str
    node_id: str
    message: str = ""


@dataclass
class Run:
    """One standalone rerun of one node id."""

    exit_code: int | None
    status: str
    log: str
    message: str = ""
    measurement: str = ""

    def as_dict(self) -> dict:
        return {"exit_code": self.exit_code, "status": self.status, "log": self.log, "message": self.message,
                "measurement": self.measurement}

    @classmethod
    def from_dict(cls, item: dict) -> "Run":
        return cls(item.get("exit_code"), item.get("status") or "unknown", item.get("log") or "",
                   item.get("message") or "", item.get("measurement") or "")


@dataclass
class Verdict:
    """The runs of one node id and their verdict."""

    node_id: str
    runs: list
    verdict: str
    detail: str = ""

    def as_dict(self) -> dict:
        return {"node_id": self.node_id, "verdict": self.verdict, "detail": self.detail,
                "runs": [run.as_dict() for run in self.runs]}


@dataclass
class Check:
    """One preflight check: required checks stop the run, the others are reported."""

    name: str
    ok: bool
    message: str
    required: bool = True


@dataclass
class Lane:
    """One environment of the multi-version matrix, read from its lane log."""

    name: str
    summary: str
    counts: dict
    failures: list
    log: str


@dataclass
class Artifacts:
    """The result of parsing one log and one timing list."""

    outcomes: list
    files: dict
    failed_nodes: list
    timed_nodes: list
    timed_failed: list
    timed_unmatched: list
    summary_line: str
    counts: dict
    duration: float | None


@dataclass
class Context:
    """What the report needs: the paths, the parsed artifacts, the verdicts and the cross-check lanes."""

    repo: Path
    work: Path
    log: Path
    python: str
    command: list
    pytest_exit: int | None
    subset: str | None
    artifacts: Artifacts
    verdicts: list = field(default_factory=list)
    matrix: dict = field(default_factory=dict)
    runs_per_test: int = 0
    checks: list = field(default_factory=list)


def _lines(path: Path) -> list:
    """The lines of a log or list, with CRLF and CR reduced to LF (splitlines drops the line ends)."""
    return path.read_text(encoding="utf-8", errors="replace").splitlines()


def _parse_failures(lines: list) -> list:
    """The FAILED and ERROR entries of the short summary, in the order the log holds them.

    The node id runs to the first ` - ` that starts the message, so a space inside a parameter is kept.
    """
    found = []
    for line in lines:
        match = FAILURE.match(line)
        if match is not None:
            found.append(Failure(match.group(1), match.group(2), (match.group(3) or "").strip()))
    return found


def _parse_summary(lines: list) -> tuple:
    """(the last summary line, its counts, its seconds) of a pytest log; empty when there is no summary line."""
    for line in reversed(lines):
        if DURATION.search(line) and COUNT.search(line):
            counts = {}
            for number, word in COUNT.findall(line):
                key = "errors" if word == "error" else word
                counts[key] = counts.get(key, 0) + int(number)
            duration = DURATION.search(line)
            return line.strip(), counts, float(duration.group(1))
    return "", {}, None


def _skip_summary(lines: list, limit: int = 10) -> list:
    """(count, reason) of the -rs summary, most skips first, then by reason; at most limit entries."""
    counts = {}
    for line in lines:
        match = SKIPPED.match(line)
        if match is None:
            continue
        reason = match.group(4).strip()
        counts[reason] = counts.get(reason, 0) + int(match.group(1))
    pairs = [(count, reason) for reason, count in counts.items()]
    return sorted(pairs, key=lambda item: (-item[0], item[1]))[:limit]


def _logs(work: Path) -> Path:
    """The logs directory of the run, made when missing."""
    path = work / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _file_of(node_id: str) -> str:
    """tests/test_x.py::test_y -> tests/test_x.py."""
    return node_id.split("::", 1)[0]


def _without_parameters(node_id: str) -> str:
    """tests/test_x.py::test_y[case] -> tests/test_x.py::test_y (the function-level id of the timing list)."""
    return PARAMETER.sub("", node_id)


def _write_lines(path: Path, lines: list) -> None:
    """Write one entry per line with LF, whatever the platform (Windows would otherwise write CRLF)."""
    path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8", newline="\n")


def _gib(size: int) -> str:
    return f"{size / 1024 ** 3:.1f} GiB"


def _safe_name(node_id: str, limit: int = 80) -> str:
    """A file name for a node id: no separator a file system could take, short enough for a Windows temp path."""
    text = re.sub(r"[^A-Za-z0-9_.-]", "_", node_id)
    if len(text) <= limit:
        return text
    return text[: limit - 9] + "-" + hashlib.sha1(node_id.encode("utf-8")).hexdigest()[:8]


def _venv_python(venv: Path, windows: bool | None = None) -> Path:
    """The interpreter of a virtual environment: Scripts/python.exe on Windows, bin/python elsewhere."""
    windows = os.name == "nt" if windows is None else windows
    return venv / ("Scripts/python.exe" if windows else "bin/python")


def _windows_path(path: Path) -> Path:
    """A path a Git Bash user typed (/tmp/x) as the Windows path it means; elsewhere the path as given."""
    text = str(path)
    if os.name != "nt" or not text.startswith("/"):
        return path
    try:
        done = subprocess.run(["cygpath", "-w", text], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return path
    converted = done.stdout.strip()
    return Path(converted) if done.returncode == 0 and converted else path


def _memory_bytes():
    if os.name == "nt":
        class MemoryStatus(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(MemoryStatus)
        try:
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.ullTotalPhys)
        except (AttributeError, OSError):
            return None
        return None
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (AttributeError, ValueError, OSError):
        return None


def _cpu_model() -> str:
    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
        except (ImportError, OSError):
            return platform.processor() or "unknown"
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        try:
            for line in cpuinfo.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
        except OSError:
            pass
    if platform.system() == "Darwin":
        try:
            done = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True,
                                  timeout=20)
        except (OSError, subprocess.SubprocessError):
            return platform.processor() or "unknown"
        if done.returncode == 0 and done.stdout.strip():
            return done.stdout.strip()
    return platform.processor() or "unknown"


def _on_battery():
    """True on battery, False on mains power, None when the platform gives no easy answer."""
    if os.name == "nt":
        class PowerStatus(ctypes.Structure):
            _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte),
                        ("BatteryLifePercent", ctypes.c_byte), ("Reserved1", ctypes.c_byte),
                        ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]

        status = PowerStatus()
        try:
            if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
                if status.ACLineStatus == 0:
                    return True
                if status.ACLineStatus == 1:
                    return False
        except (AttributeError, OSError):
            return None
        return None
    supply = Path("/sys/class/power_supply")
    if supply.is_dir():
        answer = None
        for entry in sorted(supply.glob("BAT*")):
            try:
                state = (entry / "status").read_text(encoding="utf-8", errors="replace").strip()
            except OSError:
                continue
            if state == "Discharging":
                return True
            if state:
                answer = False
        return answer
    return None


def _virtual_machine():
    """A short note on whether this host is a virtual machine, or None when it cannot be told cheaply."""
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        try:
            text = cpuinfo.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
        if re.search(r"^flags\s*:.*\bhypervisor\b", text, re.M):
            return "yes (the hypervisor CPU flag is set)"
        return "not detected (no hypervisor CPU flag)"
    lowered = platform.platform().lower()
    for marker in ("virtualbox", "vmware", "kvm", "hyper-v", "qemu", "xen"):
        if marker in lowered:
            return f"yes (the platform name holds {marker})"
    return None


def _system_facts() -> dict:
    memory = _memory_bytes()
    return {
        "platform": platform.platform(),
        "cpu": _cpu_model(),
        "cores": os.cpu_count(),
        "memory_gib": round(memory / 1024 ** 3, 1) if memory else None,
        "virtual_machine": _virtual_machine(),
        "on_battery": _on_battery(),
    }


def _interpreter_facts(python: str) -> dict:
    """The -VV line of the chosen interpreter, its pytest version and its tree-sitter distributions."""
    facts = {"version": None, "pytest": None, "grammars": {}}
    try:
        done = subprocess.run([python, "-VV"], capture_output=True, text=True, timeout=120)
        text = (done.stdout + done.stderr).strip()
        facts["version"] = text.splitlines()[0] if text else None
    except (OSError, subprocess.SubprocessError, IndexError):
        pass
    try:
        done = subprocess.run([python, "-c", PROBE], capture_output=True, text=True, timeout=180)
        payload = json.loads(done.stdout.strip() or "{}")
        facts["pytest"] = payload.get("pytest")
        facts["grammars"] = payload.get("grammars") or {}
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return facts


def _git_facts(repo: Path) -> dict:
    facts = {"commit": None, "clean": None}
    try:
        done = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True,
                              timeout=60)
        if done.returncode != 0:
            return facts
        facts["commit"] = done.stdout.strip() or None
        status = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True,
                                timeout=60)
        if status.returncode == 0:
            facts["clean"] = "yes" if not status.stdout.strip() else "no"
    except (OSError, subprocess.SubprocessError):
        return facts
    return facts


def _imports(python: str, module: str) -> tuple:
    """(whether the interpreter imports the module, the last line of its error)."""
    try:
        done = subprocess.run([python, "-c", f"import {module}"], capture_output=True, text=True, timeout=180)
    except (OSError, subprocess.SubprocessError) as error:
        return False, f"cannot run {python}: {type(error).__name__}"
    if done.returncode == 0:
        return True, ""
    text = (done.stderr.strip() or done.stdout.strip()).splitlines()
    return False, text[-1] if text else f"import {module} failed"


def _preflight(repo: Path, work: Path, python: str, log: Path, force: bool = False, reuse_log=None,
               will_run: bool = True) -> list:
    """The checks before the run and the reruns: required ones stop the run, the others are reported."""
    checks = []

    def add(name, ok, message, required=True):
        checks.append(Check(name, ok, message, required))

    missing = [name for name in ("pyproject.toml", "tests/_timed.py") if not (repo / name).is_file()]
    add("repository", not missing,
        f"{repo} holds no {', '.join(missing)}; --repo must name the Headrace repository root" if missing
        else f"{repo} holds pyproject.toml and tests/_timed.py")

    external = os.environ.get("HEADRACE_EXTERNAL_COMMANDS")
    add("external commands", external is None,
        "HEADRACE_EXTERNAL_COMMANDS is set and pytest refuses to start with it: unset it" if external is not None
        else "HEADRACE_EXTERNAL_COMMANDS is not set")

    try:
        free = shutil.disk_usage(work).free
        add("free disk space", free >= DISK_MINIMUM,
            f"{_gib(free)} free in {work}; the run needs at least {_gib(DISK_MINIMUM)}")
    except OSError as error:
        add("free disk space", False,
            f"cannot read the free space of {work}: {error.strerror or type(error).__name__}")

    if reuse_log is None:
        exists = log.exists()
        add("existing log", not exists or force,
            f"{log} exists; pass --force to overwrite it or --reuse-log to parse it" if exists and not force
            else (f"{log} exists and --force was given, so it is overwritten" if exists else f"no log at {log}"))

    if will_run:
        for module, hint in (("pytest", "install the test extra: uv pip install -e '.[test]'"),
                             ("tree_sitter", "install the tree-sitter extra: uv pip install -e '.[tree-sitter]', "
                                             "or the tree-sitter tests skip and the baseline does not run "
                                             "them")):
            ok, detail = _imports(python, module)
            add(f"{module} importable", ok,
                f"{python} cannot import {module} ({detail}); {hint}" if not ok else f"{module} imports in {python}")

    uv = shutil.which("uv")
    add("uv", uv is not None,
        "uv was not found; the environment setup needs it to install 3.12 and the extras"
        if uv is None else f"uv found at {uv}", required=False)

    on_battery = _on_battery()
    if on_battery is not None:
        add("power", not on_battery,
            "the machine runs on battery; connect mains power and use the high-performance plan for trustworthy "
            "timing" if on_battery else "the machine runs on mains power", required=False)
    memory = _memory_bytes()
    if memory is not None:
        add("memory", memory >= MEMORY_MINIMUM,
            f"{_gib(memory)} of memory; {_gib(MEMORY_MINIMUM)} is the sensible minimum for a credible run"
            if memory < MEMORY_MINIMUM else f"{_gib(memory)} of memory", required=False)
    virtual = _virtual_machine()
    if virtual is not None:
        add("virtual machine", not virtual.startswith("yes"),
            f"this host looks like a virtual machine ({virtual}); its timings are only indicative"
            if virtual.startswith("yes") else virtual, required=False)
    if os.environ.get("HEADRACE_NO_TIMED"):
        add("timing tests", False, "HEADRACE_NO_TIMED is set in this shell; the runner unsets it for the child pytest, "
                                   "so the timing tests do run", required=False)
    return checks


def _child_env(work: Path) -> dict:
    """The environment of a child pytest: the variables that would change what is measured are removed."""
    env = os.environ.copy()
    for name in ("HEADRACE_NO_TIMED", "HEADRACE_TIMED_RESULTS", "HEADRACE_EXTERNAL_COMMANDS"):
        env.pop(name, None)
    for name in ("TMPDIR", "TEMP", "TMP"):
        env[name] = str((work / "tmp").resolve())
    return env


def _pytest_command(work: Path, python: str, subset: str | None = None) -> list:
    """The full-suite command, or the same command over a subset."""
    command = [python, "-m", "pytest", "-q", "-rfEs", "--tb=short", "-p", "no:cacheprovider",
               f"--basetemp={(work / 'pytest').resolve()}"]
    if subset:
        command.append(subset)
    return command


def _run_pytest(repo: Path, work: Path, log: Path, python: str, subset: str | None = None) -> int:
    """Run the suite into log and return pytest's exit status; the child never sees the variables that would
    change what is measured or let external commands run."""
    _logs(work)
    (work / "tmp").mkdir(parents=True, exist_ok=True)
    command = _pytest_command(work, python, subset)
    with log.open("w", encoding="utf-8", newline="") as stream:
        return subprocess.run(command, cwd=repo, env=_child_env(work), stdout=stream,
                              stderr=subprocess.STDOUT).returncode


def _run_timing_list(repo: Path, work: Path, python: str) -> list:
    """Write timed-nodes.raw and timed-nodes.txt from tests/_timed.py and return the node ids."""
    logs = _logs(work)
    done = subprocess.run([python, "tests/_timed.py", str(repo)], cwd=repo, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    (logs / "timed-nodes.raw").write_text(done.stdout, encoding="utf-8", newline="")
    if done.returncode != 0:
        tail = done.stderr.strip().splitlines()[-3:]
        raise RunnerError(f"tests/_timed.py exited with {done.returncode}: " + " | ".join(tail))
    nodes = [line.strip() for line in done.stdout.splitlines() if line.strip()]
    _write_lines(logs / "timed-nodes.txt", nodes)
    return nodes


def _intersect(timed_nodes: list, failed_nodes: list) -> list:
    """The timing node ids the run failed, in the timing list's order (an empty result is valid)."""
    failed = set(failed_nodes)
    return [node_id for node_id in timed_nodes if node_id in failed]


def _kind(failure: Failure, timed_nodes: set) -> str:
    """The kind of one failure: a plain assertion, a timing assertion, another exception or a collection error."""
    message = failure.message or ""
    if failure.outcome == "ERROR":
        if "::" not in failure.node_id or re.search(r"collect|import|ModuleNotFound|SyntaxError", message, re.I):
            return "collection error"
        return "setup or teardown error"
    timed_assertion = _without_parameters(failure.node_id) in timed_nodes and FLOATS.search(message)
    if TIMING_HINT.search(message) or timed_assertion:
        return "timing assertion"
    if ASSERTION_HINT.search(message):
        return "assertion"
    if not message:
        return "unknown"
    return "exception" if re.search(r"Error|Exception", message) else "unknown"


def _unmatched(failures: list, timed_nodes: list) -> list:
    """The failures that look like timing failures but are not in tests/_timed.py's list, so they are not dropped."""
    timed = set(timed_nodes)
    return sorted({_without_parameters(failure.node_id) for failure in failures
                   if _kind(failure, timed) == "timing assertion"
                   and _without_parameters(failure.node_id) not in timed})


def _build(repo: Path, work: Path, log: Path, python: str) -> Artifacts:
    """Parse log, write failures.tsv, failed-nodes.txt, timed-nodes.txt and timed-failed.txt, and return them."""
    if not log.is_file():
        raise RunnerError(f"no log at {log}")
    logs = _logs(work)
    lines = _lines(log)
    outcomes = _parse_failures(lines)
    summary_line, counts, duration = _parse_summary(lines)
    if not summary_line:
        last = lines[-1].strip() if lines else "the log is empty"
        raise RunnerError(f"no pytest summary line in {log} (last line: {last}); "
                          "the run did not finish or pytest did not start")
    files = {}
    for failure in outcomes:
        name = _file_of(failure.node_id)
        files[name] = files.get(name, 0) + 1
    failed_nodes = sorted({_without_parameters(failure.node_id) for failure in outcomes})
    timed_nodes = _run_timing_list(repo, work, python)
    timed_failed = _intersect(timed_nodes, failed_nodes)
    _write_lines(logs / "failures.tsv", [f"{failure.outcome}\t{failure.node_id}" for failure in outcomes])
    _write_lines(logs / "failed-nodes.txt", failed_nodes)
    _write_lines(logs / "timed-failed.txt", timed_failed)
    return Artifacts(outcomes, files, failed_nodes, timed_nodes, timed_failed, _unmatched(outcomes, timed_nodes),
                     summary_line, counts, duration)


def _measurement(message: str) -> str:
    """The measured values a timing failure names, best effort: two times, or a ratio."""
    if not message:
        return ""
    seconds = [match.group(0) for match in SECONDS.finditer(message)]
    if seconds:
        return " vs ".join(seconds[:2])
    ratio = RATIO.search(message)
    return ratio.group(0) if ratio else ""


def _run_status(code, text: str, timed_out: bool = False) -> tuple:
    """(status, message, measurement) of one standalone run."""
    lines = text.splitlines()
    if timed_out:
        return "timeout", "stopped at the timeout of the runner", ""
    summary, counts, _ = _parse_summary(lines)
    failures = [failure for failure in _parse_failures(lines) if failure.outcome == "FAILED"]
    if code in (4, 5) and NO_TESTS in text:
        return "stale", "the node id was not collected (stale, renamed or malformed)", ""
    if code == 0 and not failures:
        if counts.get("skipped") and not counts.get("passed"):
            skips = _skip_summary(lines, 1)
            return "skipped", skips[0][1] if skips else "skipped", ""
        return "passed", "", ""
    if failures:
        return "failed", failures[0].message, _measurement(failures[0].message)
    return "failed", summary or f"pytest exited with {code}", ""


def _verdict(runs: list) -> str:
    """The verdict for the runs of one node id."""
    statuses = [run.status for run in runs]
    total = len(statuses)
    if not total:
        return "not run"
    passed = statuses.count("passed")
    failed = statuses.count("failed")
    skipped = statuses.count("skipped")
    stale = statuses.count("stale")
    timeouts = statuses.count("timeout")
    errors = total - passed - failed - skipped - stale - timeouts
    if stale == total:
        return "collection problem (stale or malformed id)"
    if timeouts == total:
        return "undecidable (timeout)"
    if passed == total:
        return "in-suite only"
    if failed == total:
        return "real failure (standalone)"
    if passed and failed:
        return "unstable (load or noise)"
    if skipped == total:
        return "skipped"
    if errors or stale:
        return "environment problem"
    return "mixed (see the runs)"


def _rerun_basetemp(work: Path, safe: str, number: int) -> Path:
    return (work / "pytest-timed" / f"{safe}-{number}").resolve()


def _rerun_test(repo: Path, work: Path, python: str, node_id: str, number: int, timeout: float) -> Run:
    """Run one node id once in its own pytest process, into its own log and its own --basetemp."""
    logs = _logs(work) / "timed"
    logs.mkdir(parents=True, exist_ok=True)
    safe = _safe_name(node_id)
    log = logs / f"{safe}-{number}.log"
    command = [python, "-m", "pytest", "-q", "-rs", "-rfE", "--tb=short", "-p", "no:cacheprovider",
               f"--basetemp={_rerun_basetemp(work, safe, number)}", node_id]
    timed_out = False
    with log.open("w", encoding="utf-8", newline="") as stream:
        try:
            done = subprocess.run(command, cwd=repo, env=_child_env(work), stdout=stream, stderr=subprocess.STDOUT,
                                  timeout=timeout or None)
            code = done.returncode
        except subprocess.TimeoutExpired:
            code, timed_out = None, True
    status, message, measurement = _run_status(code, log.read_text(encoding="utf-8", errors="replace"), timed_out)
    return Run(code, status, str(log), message, measurement)


def _progress_path(work: Path) -> Path:
    return _logs(work) / "reruns-progress.json"


def _load_progress(work: Path) -> dict:
    path = _progress_path(work)
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _save_progress(work: Path, progress: dict) -> None:
    _progress_path(work).write_text(json.dumps(progress, indent=2, sort_keys=True) + "\n", encoding="utf-8",
                                    newline="\n")


def _run_reruns(repo: Path, work: Path, python: str, node_ids: list, runs: int, timeout: float,
                resume: bool = True) -> list:
    """Run every node id runs times, continuing a checkpoint under work unless resume is off."""
    progress = _load_progress(work) if resume else {}
    verdicts = []
    for node_id in node_ids:
        runs_done = [Run.from_dict(item) for item in progress.get(node_id) or [] if isinstance(item, dict)]
        while len(runs_done) < runs:
            run = _rerun_test(repo, work, python, node_id, len(runs_done) + 1, timeout)
            runs_done.append(run)
            progress[node_id] = [entry.as_dict() for entry in runs_done]
            _save_progress(work, progress)
            print(f"rerun {node_id} run{len(runs_done)}: {run.status} (exit {run.exit_code})")
        verdicts.append(Verdict(node_id, runs_done, _verdict(runs_done), _detail(runs_done)))
    return verdicts


def _detail(runs: list) -> str:
    """The first failure message or skip reason of the runs, for the report."""
    for run in runs:
        if run.status in ("failed", "skipped", "stale", "timeout") and run.message:
            return run.message
    return ""


def _matrix_lanes(directory: Path) -> dict:
    """The lane logs scripts/test-matrix.sh already wrote, parsed into the shapes of the report."""
    if not directory.is_dir():
        raise RunnerError(f"{directory} is not a directory; --matrix-logs names the logs directory of the matrix")
    lanes = {}
    for path in sorted(directory.glob("*.log")):
        lines = _lines(path)
        summary, counts, _ = _parse_summary(lines)
        if not summary:
            continue
        lanes[path.stem] = Lane(path.stem, summary, counts, _parse_failures(lines), str(path))
    if not lanes:
        raise RunnerError(f"no pytest lane log in {directory}; --matrix-logs names the logs directory of the matrix")
    return lanes


def _path_warnings(work: Path, node_ids: list) -> list:
    """One warning when a rerun path could reach the Windows limit instead of a puzzling pytest error."""
    if os.name != "nt":
        return []
    base = str((work / "pytest-timed").resolve())
    longest = max((len(_safe_name(node_id)) for node_id in node_ids), default=0)
    length = len(base) + 1 + longest + 4
    if length <= PATH_LIMIT:
        return []
    return [f"a rerun path reaches {length} characters (Windows stops at 260): give a shorter --work, "
            f"for example on the system drive"]


def _report(ctx: Context) -> list:
    """The report, from the log and the artifacts alone (deterministic for the same inputs)."""
    facts = _system_facts()
    interpreter = _interpreter_facts(ctx.python)
    git = _git_facts(ctx.repo)
    artifacts = ctx.artifacts
    timed = set(artifacts.timed_nodes)
    lines = ["# Headrace full-suite baseline (new machine)", "",
             "> Written by `scripts/baseline_rerun.py`; every number comes from the log and the artifacts it read.", "",
             "## Environment", ""]
    memory = f"{facts['memory_gib']} GiB" if facts["memory_gib"] is not None else "unknown"
    lines.append(f"- OS / kernel: {facts['platform']}")
    lines.append(f"- CPU / cores / memory: {facts['cpu']}; {facts['cores'] or 'unknown'} logical cores; {memory}")
    lines.append(f"- Virtual machine or shared CPU: {facts['virtual_machine'] or 'not detected'}")
    lines.append(f"- Python: {interpreter['version'] or 'unknown'}")
    lines.append(f"- pytest: {interpreter['pytest'] or 'not installed'}")
    if interpreter["grammars"]:
        named = ", ".join(f"{name} {version}" for name, version in sorted(interpreter["grammars"].items()))
        lines.append(f"- tree-sitter: {len(interpreter['grammars'])} distributions: {named}")
    else:
        lines.append("- tree-sitter: not installed")
    if git["commit"]:
        lines.append(f"- Repository: commit {git['commit']}; working tree clean: {git['clean'] or 'unknown'}")
    else:
        lines.append("- Repository: not a git repository; working tree clean: unknown")
    if ctx.pytest_exit is None:
        lines.append(f"- Command: not run; the log at {ctx.log} was reused")
    else:
        lines.append("- Command: " + " ".join(ctx.command))
    duration = f"{artifacts.duration} s" if artifacts.duration is not None else "unknown"
    lines.append(f"- Total time / exit code: {duration} / exit "
                 f"{ctx.pytest_exit if ctx.pytest_exit is not None else 'not run'}")

    lines += ["", "## Baseline (full run, timing tests included)", "",
              f"- Last summary line: `{artifacts.summary_line}`",
              "- passed / failed / errors / skipped / xfailed / deselected: " + " / ".join(
                  str(artifacts.counts.get(name, 0))
                  for name in ("passed", "failed", "errors", "skipped", "xfailed", "deselected"))]
    if ctx.subset:
        lines.append(f"- Subset: only {ctx.subset} (this is not the full suite)")
    lines.append("- Main skip reasons (-rs summary):")
    skips = _skip_summary(_lines(ctx.log), 10)
    lines += [f"  - {count}: {reason}" for count, reason in skips] or ["  - none reported"]

    lines += ["", "## Failures grouped by file", "", "| File | Failures + errors | Node ids | Kind |", "|---|---|---|---|"]
    by_file = {}
    for failure in artifacts.outcomes:
        by_file.setdefault(_file_of(failure.node_id), []).append(failure)
    for name in sorted(by_file):
        failures = by_file[name]
        kinds = {}
        for failure in failures:
            kind = _kind(failure, timed)
            kinds[kind] = kinds.get(kind, 0) + 1
        kind_text = ", ".join(f"{kind} ({count})" if count > 1 else kind for kind, count in sorted(kinds.items()))
        lines.append(f"| {name} | {len(failures)} | " + ", ".join(sorted(f.node_id for f in failures))
                     + f" | {kind_text} |")
    if not by_file:
        lines.append("| none | 0 | | |")

    columns = max([len(verdict.runs) for verdict in ctx.verdicts] + [3])
    lines += ["", "## Timing failures (intersection with tests/_timed.py)", "",
              f"- Timing tests in the list: {len(artifacts.timed_nodes)}; failed in the full run: "
              f"{len(artifacts.timed_failed)}", "",
              "| Node id | Full-run result | " + " | ".join(f"run{n}" for n in range(1, columns + 1)) + " | Verdict |",
              "|---|" + "---|" * (columns + 2)]
    for node_id in artifacts.timed_failed:
        verdict = next((item for item in ctx.verdicts if item.node_id == node_id), None)
        if verdict is None:
            lines.append(f"| {node_id} | failed | " + " | ".join(["not run"] * columns)
                         + " | not classified (the reruns did not run) |")
            continue
        cells = [f"{run.status} (exit {run.exit_code})" if run.exit_code is not None else run.status
                 for run in verdict.runs]
        cells += ["-"] * (columns - len(cells))
        lines.append(f"| {node_id} | failed | " + " | ".join(cells) + f" | {verdict.verdict} |")
    if not artifacts.timed_failed:
        lines.append("| none | - | " + " | ".join(["-"] * columns) + " | - |")
    lines += ["", "- The node ids lost their parameters before the intersection, so a standalone run of one node id "
              "covers every parameter of that function, and its exit code is the verdict for all of them."]
    if ctx.verdicts:
        lines += ["", "### Measured values and messages", "", "| Node id | Run | Result | Measured or message |",
                  "|---|---|---|---|"]
        for verdict in ctx.verdicts:
            for number, run in enumerate(verdict.runs, 1):
                text = run.measurement or run.message or "-"
                lines.append(f"| {verdict.node_id} | {number} | {run.status} | {text.replace('|', '/')[:200]} |")
    if artifacts.timed_unmatched:
        lines += ["", "### Suspected timing failures outside the list", ""]
        lines += [f"- {node_id}: the failure names a measured time, but the node id is not in tests/_timed.py"
                  for node_id in artifacts.timed_unmatched]

    if ctx.matrix:
        lines += ["", "## Matrix cross-check (read from lane logs)", "",
                  "> Read from the lane logs named below; scripts/test-matrix.sh produced them. This is a cross-check "
                  "of the baseline above, not part of it.", "",
                  "| Lane | Summary | Failures + errors |", "|---|---|---|"]
        for name in sorted(ctx.matrix):
            lane = ctx.matrix[name]
            lines.append(f"| {name} | `{lane.summary}` | {len(lane.failures)} |")
        for name in sorted(ctx.matrix):
            lane = ctx.matrix[name]
            if lane.failures:
                lines += ["", f"### {name}", ""]
                lines += [f"- {failure.outcome} {failure.node_id} - {failure.message}".rstrip(" -")
                          for failure in lane.failures]

    lines += ["", "## Conclusion", ""]
    titles = (("real failure (standalone)", "Real failures (standalone, reproducible)"),
              ("in-suite only", "In-suite only (load or heap pressure)"),
              ("unstable (load or noise)", "Unstable / noise"),
              ("skipped", "Skipped"),
              ("collection problem (stale or malformed id)", "Collection problems"),
              ("undecidable (timeout)", "Undecidable (timeout)"),
              ("environment problem", "Environment problems"),
              ("mixed (see the runs)", "Mixed"))
    if not ctx.verdicts:
        lines.append("- The standalone reruns did not run for this report, so no timing failure is "
                     "classified; a fresh run does them by default, and --reuse-log adds them with --reruns.")
    else:
        for key, title in titles:
            found = [verdict.node_id for verdict in ctx.verdicts if verdict.verdict == key]
            if found:
                lines.append(f"- {title}: " + ", ".join(found))
        others = [verdict.node_id for verdict in ctx.verdicts if verdict.verdict not in [key for key, _ in titles]]
        if others:
            lines.append("- Other verdicts: " + ", ".join(others))
        lines.append(f"- Runs per node id: {ctx.runs_per_test}, each in its own pytest process.")
    non_timed = sorted({failure.node_id for failure in artifacts.outcomes
                        if _without_parameters(failure.node_id) not in timed})
    if non_timed:
        lines.append(f"- Failures outside the timing list: {len(non_timed)} in the full run; only timing failures "
                     "are rerun alone, and this runner did not rerun these.")

    lines += ["", "## Not verified", "",
              "- No source, test or configuration file of the repository was changed by this runner; it writes only "
              "under the work directory.",
              "- Whether the tree-sitter grammars cover every language the suite checks is not verified here; the skip "
              "reasons above are the only evidence of it.",
              "- The failure kinds are read from the short summary line of each failure; a failure whose message names "
              "neither an assertion nor a time is reported as unknown.",
              ("- Not run: the official multi-version matrix (scripts/test-matrix.sh); it is an optional cross-check."
               if not ctx.matrix else
               "- The matrix numbers come from lane logs that this runner only read, not from a run of its own."),
              ("- Not run: the standalone reruns." if not ctx.verdicts
               else f"- Reruns: {ctx.runs_per_test} runs per node id; more runs were not made.")]
    if ctx.subset:
        lines.append(f"- The run covered only {ctx.subset}, not the full suite.")
    return lines


def _write_report(ctx: Context) -> Path:
    path = _logs(ctx.work) / "report.md"
    path.write_text("\n".join(_report(ctx)) + "\n", encoding="utf-8", newline="\n")
    return path


def _write_json(ctx: Context) -> Path:
    logs = _logs(ctx.work)
    artifacts = ctx.artifacts
    timed = set(artifacts.timed_nodes)
    payload = {
        "schema": 2,
        "repo": str(ctx.repo),
        "work": str(ctx.work),
        "log": str(ctx.log),
        "python": ctx.python,
        "command": ctx.command if ctx.pytest_exit is not None else None,
        "pytest_exit": ctx.pytest_exit,
        "subset": ctx.subset,
        "summary_line": artifacts.summary_line,
        "counts": artifacts.counts,
        "duration_seconds": artifacts.duration,
        "outcomes": [{"outcome": failure.outcome, "node_id": failure.node_id, "message": failure.message,
                      "kind": _kind(failure, timed)} for failure in artifacts.outcomes],
        "files": artifacts.files,
        "failed_nodes": artifacts.failed_nodes,
        "timed_nodes": len(artifacts.timed_nodes),
        "timed_failed": artifacts.timed_failed,
        "timed_unmatched": artifacts.timed_unmatched,
        "runs_per_test": ctx.runs_per_test,
        "verdicts": [verdict.as_dict() for verdict in ctx.verdicts],
        "matrix": {name: {"summary": lane.summary, "counts": lane.counts, "log": lane.log,
                          "failures": [{"outcome": failure.outcome, "node_id": failure.node_id,
                                        "message": failure.message} for failure in lane.failures]}
                   for name, lane in sorted(ctx.matrix.items())},
        "checks": [{"name": check.name, "ok": check.ok, "required": check.required, "message": check.message}
                   for check in ctx.checks],
        "artifacts": {
            "log": str(ctx.log),
            "failures": str(logs / "failures.tsv"),
            "failed_nodes": str(logs / "failed-nodes.txt"),
            "timed_nodes": str(logs / "timed-nodes.txt"),
            "timed_failed": str(logs / "timed-failed.txt"),
            "report": str(logs / "report.md"),
        },
        "environment": dict(_system_facts(), interpreter=_interpreter_facts(ctx.python), git=_git_facts(ctx.repo)),
    }
    path = logs / "baseline.json"
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return path


def _ensure_outside(repo: Path, work: Path) -> None:
    if work == repo or work in repo.parents or repo in work.parents:
        raise RunnerError(f"--work {work} overlaps the repository {repo}; choose a directory outside it")


def _ensure_work(work: Path) -> None:
    """Make the work directory and prove it is writable, with one line instead of a traceback."""
    try:
        work.mkdir(parents=True, exist_ok=True)
        probe = work / ".write-probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as error:
        raise RunnerError(f"cannot use --work {work}: {error.strerror or type(error).__name__}")


def _fixture_repo(root: Path) -> Path:
    """Create the throwaway project used by --dry-run and return its root."""
    repo = root / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "pyproject.toml").write_text(FIXTURE_CONFIG, encoding="utf-8", newline="\n")
    (repo / "tests" / "_timed.py").write_text(FIXTURE_TIMING, encoding="utf-8", newline="\n")
    (repo / "tests" / "test_sample.py").write_text(FIXTURE_TESTS, encoding="utf-8", newline="\n")
    return repo


def _dry_run(work: Path, report: bool, python: str) -> int:
    """Build a tiny project, run the pipeline on it, and check the LF, CRLF, passing and verdict cases."""
    root = work / "dry-run"
    if root.exists():
        shutil.rmtree(root)
    repo = _fixture_repo(root)
    run = root / "run"
    log = _logs(run) / "full.log"
    command = _pytest_command(run, python)
    code = _run_pytest(repo, run, log, python)
    artifacts = _build(repo, run, log, python)
    context = Context(repo, run, log, python, command, code, None, artifacts)

    expected = {("FAILED", "tests/test_sample.py::test_plain"),
                ("FAILED", "tests/test_sample.py::test_param[1]"),
                ("FAILED", "tests/test_sample.py::test_param[2]"),
                ("FAILED", "tests/test_sample.py::test_space[a b]"),
                ("ERROR", "tests/test_sample.py::test_setup")}
    expected_tsv = {f"{outcome}\t{node}" for outcome, node in expected}

    crlf_root = root / "crlf"
    crlf_log = _logs(crlf_root) / "full.log"
    text = log.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").replace("\n", "\r\n")
    crlf_log.write_text(text, encoding="utf-8", newline="")
    crlf = _build(repo, crlf_root, crlf_log, python)

    passing_root = root / "passing"
    passing_log = _logs(passing_root) / "full.log"
    passing_log.write_text("1 passed in 0.01s\n", encoding="utf-8", newline="\n")
    passing = _build(repo, passing_root, passing_log, python)

    _write_json(context)
    report_path = _write_report(context) if report else None
    artifacts_to_check = ["failures.tsv", "failed-nodes.txt", "timed-nodes.txt", "timed-failed.txt",
                          "baseline.json"]
    if report:
        artifacts_to_check.append("report.md")
    verdict_cases = [("real failure (standalone)", [Run(1, "failed", "x")]),
                     ("in-suite only", [Run(0, "passed", "x"), Run(0, "passed", "x")]),
                     ("unstable (load or noise)", [Run(1, "failed", "x"), Run(0, "passed", "x")]),
                     ("skipped", [Run(0, "skipped", "x")]),
                     ("collection problem (stale or malformed id)", [Run(4, "stale", "x")])]
    checks = [
        ("pytest exit is 1", code == 1),
        ("five summary outcomes", {(f.outcome, f.node_id) for f in artifacts.outcomes} == expected),
        ("one file holds five outcomes", artifacts.files == {"tests/test_sample.py": 5}),
        ("four function-level failures",
         artifacts.failed_nodes == ["tests/test_sample.py::test_param", "tests/test_sample.py::test_plain",
                                    "tests/test_sample.py::test_setup", "tests/test_sample.py::test_space"]),
        ("three timing matches", set(artifacts.timed_failed) == {"tests/test_sample.py::test_plain",
                                                                "tests/test_sample.py::test_param",
                                                                "tests/test_sample.py::test_space"}),
        ("counts parsed", artifacts.counts.get("failed") == 4 and artifacts.counts.get("errors") == 1
         and artifacts.counts.get("passed") == 1),
        ("failures.tsv holds the five lines",
         set((run / "logs" / "failures.tsv").read_text(encoding="utf-8").splitlines()) == expected_tsv),
        ("timing list written", (run / "logs" / "timed-nodes.txt").read_text(encoding="utf-8").splitlines()
         == ["tests/test_sample.py::test_plain", "tests/test_sample.py::test_param",
             "tests/test_sample.py::test_space"]),
        ("baseline.json written", (run / "logs" / "baseline.json").is_file()),
        ("artifacts hold no CR", all(b"\r" not in (run / "logs" / name).read_bytes()
                                     for name in artifacts_to_check)),
        ("passing failures.tsv is empty", (passing_root / "logs" / "failures.tsv").read_bytes() == b""),
        ("CRLF outcomes match LF", [(f.outcome, f.node_id) for f in crlf.outcomes]
         == [(f.outcome, f.node_id) for f in artifacts.outcomes]),
        ("CRLF failures.tsv matches LF", (crlf_root / "logs" / "failures.tsv").read_bytes()
         == (run / "logs" / "failures.tsv").read_bytes()),
        ("CRLF node lists match LF", crlf.failed_nodes == artifacts.failed_nodes),
        ("CRLF timing matches LF", crlf.timed_failed == artifacts.timed_failed),
        ("CRLF counts match LF", crlf.counts == artifacts.counts),
        ("passing log has no failures", passing.outcomes == [] and passing.failed_nodes == []
         and passing.timed_failed == [] and passing.counts.get("passed") == 1),
        ("verdict rules hold", all(_verdict(runs) == verdict for verdict, runs in verdict_cases)),
    ]
    if report:
        checks.append(("report written", report_path is not None and report_path.is_file()))
        sections = report_path.read_text(encoding="utf-8") if report_path else ""
        checks.append(("report holds every section", all(name in sections for name in REPORT_SECTIONS)))
    failed = [name for name, passed in checks if not passed]
    for name, passed in checks:
        print(f"{'PASS' if passed else 'FAIL'}: {name}")
    if failed:
        print(f"dry-run: FAIL ({len(failed)} of {len(checks)} checks)", file=sys.stderr)
        return 1
    print(f"dry-run: PASS ({len(checks)} checks; artifacts in {run / 'logs'})")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="the Headrace repository root (default: cwd)")
    parser.add_argument("--work", type=Path, default=Path(tempfile.gettempdir()) / "headrace-baseline",
                        help="the directory for logs and artifacts; must be outside the repository")
    parser.add_argument("--python", default=sys.executable,
                        help="the interpreter that runs pytest (default: the one running this script)")
    parser.add_argument("--venv", type=Path,
                        help="a virtual environment whose interpreter runs pytest (bin/python, or Scripts on Windows)")
    parser.add_argument("--reuse-log", type=Path, help="parse this pytest log instead of running the suite")
    parser.add_argument("--only", help="run only this test file instead of the whole suite")
    parser.add_argument("--report", action="store_true", help="write the report, report.md")
    parser.add_argument("--force", action="store_true",
                        help="overwrite an existing full.log and start the reruns over instead of resuming them")
    parser.add_argument("--runs", type=int, default=3, help="standalone runs per node id (default: 3)")
    parser.add_argument("--reruns", action="store_true", help="run the standalone reruns of a reused log")
    parser.add_argument("--no-reruns", action="store_true", help="skip the standalone reruns")
    parser.add_argument("--timeout", type=float, default=0, help="seconds per standalone run (default: none)")
    parser.add_argument("--matrix-logs", type=Path,
                        help="a directory of scripts/test-matrix.sh lane logs to report as a cross-check")
    parser.add_argument("--dry-run", action="store_true", help="run the fixture project and check the pipeline")
    args = parser.parse_args(argv)
    try:
        repo = _windows_path(args.repo).resolve()
        work = _windows_path(args.work).resolve()
        python = str(_venv_python(_windows_path(args.venv))) if args.venv else args.python
        if args.reuse_log is not None and args.only:
            raise RunnerError("--reuse-log parses an existing log, so it cannot be combined with --only")
        if args.runs < 1:
            raise RunnerError("--runs must be at least 1")
        _ensure_outside(repo, work)
        _ensure_work(work)
        if args.dry_run:
            return _dry_run(work, args.report, python)
        pytest_exit = None
        if args.reuse_log is not None:
            log = _windows_path(args.reuse_log).resolve()
        else:
            log = work / "logs" / "full.log"
            if log.exists() and not args.force:
                raise RunnerError(f"{log} exists; pass --force to overwrite it or --reuse-log to parse it")
            if args.only and not (repo / args.only).exists():
                raise RunnerError(f"--only {args.only} names no file of {repo}")
        will_run = args.reuse_log is None
        checks = _preflight(repo, work, python, log, force=args.force, reuse_log=args.reuse_log, will_run=will_run)
        for check in checks:
            if not check.ok:
                level = "FAIL" if check.required else "WARN"
                print(f"preflight {level}: {check.name}: {check.message}", file=sys.stderr)
        refused = [check for check in checks if check.required and not check.ok]
        if refused:
            print(f"baseline_rerun: {len(refused)} required preflight check(s) failed; nothing was run",
                  file=sys.stderr)
            return 2
        if will_run:
            pytest_exit = _run_pytest(repo, work, log, python, args.only)
            if pytest_exit not in (0, 1):
                raise RunnerError(f"pytest exited with {pytest_exit}; see {log}")
        artifacts = _build(repo, work, log, python)
        command = _pytest_command(work, python, args.only)
        context = Context(repo, work, log, python, command, pytest_exit, args.only, artifacts, checks=checks)
        rerun = args.reruns or (not args.no_reruns and not args.reuse_log)
        if rerun and artifacts.timed_failed:
            for warning in _path_warnings(work, artifacts.timed_failed):
                print(f"warning: {warning}", file=sys.stderr)
            context.runs_per_test = args.runs
            context.verdicts = _run_reruns(repo, work, python, artifacts.timed_failed, args.runs, args.timeout,
                                           resume=not args.force)
        if args.matrix_logs is not None:
            context.matrix = _matrix_lanes(_windows_path(args.matrix_logs).resolve())
        json_path = _write_json(context)
        if args.report:
            _write_report(context)
        print(f"repo: {repo}")
        print(f"pytest exit: {pytest_exit if pytest_exit is not None else 'not run (reused log)'}")
        print(f"summary: {artifacts.summary_line}")
        print(f"failures: {len(artifacts.outcomes)} in {len(artifacts.files)} files")
        print(f"timing: {len(artifacts.timed_nodes)} tests, {len(artifacts.timed_failed)} failed")
        for verdict in context.verdicts:
            print(f"verdict {verdict.node_id}: {verdict.verdict}")
        print(f"baseline: {json_path}")
        if args.report:
            print(f"report: {_logs(work) / 'report.md'}")
        return 0
    except RunnerError as error:
        print(f"baseline_rerun: {error}", file=sys.stderr)
        return 2
    except OSError as error:
        print(f"baseline_rerun: filesystem error on {error.filename or 'a requested path'}: "
              f"{type(error).__name__} (errno {error.errno})", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
