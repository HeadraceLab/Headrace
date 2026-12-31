"""The stand-in provider of the second-opinion tests: a small Python script the test writes into its own temporary
directory and names in the rules as an argument list that starts with the test's own interpreter. It answers the same
every time: what it does is read from a behaviour file beside it.

Safety of the machine: a stand-in that must hit a limit is bounded by itself, so that a bug in the limit cannot hurt
the machine or leave a process behind. The sleeper sleeps at most SLEEP_CAP seconds, the allocator stops at
ALLOCATE_CAP_MB, the printer after PRINT_CAP_MB, and a child it starts sleeps at most SLEEP_CAP seconds. No stand-in
uses the network or starts any program but this interpreter.
"""
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

SLEEP_CAP = 30
ALLOCATE_CAP_MB = 256
PRINT_CAP_MB = 8

# The script: it appends one line per start to starts.jsonl (its arguments, its working directory, its process id and
# the request it read), then does what behaviour.json beside it says
SCRIPT = r'''
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
raw = sys.stdin.buffer.read()
try:
    request = json.loads(raw.decode("utf-8"))
except ValueError:
    request = None
with open(os.path.join(here, "behaviour.json"), encoding="utf-8") as handle:
    behaviour = json.load(handle)
record = {"argv": sys.argv[1:], "cwd": os.getcwd(), "pid": os.getpid(), "request": request, "bytes": len(raw),
          "seen": {name: os.environ.get(name) for name in behaviour.get("report_env", [])}}
if behaviour.get("child"):  # a process of its own, which a kill of the provider must end too (bounded by itself)
    import subprocess
    ignore = "import signal; signal.signal(signal.SIGTERM, signal.SIG_IGN); " if behaviour.get("ignore_term") else ""
    child = subprocess.Popen([sys.executable, "-I", "-c", ignore + "import time; time.sleep(%d)" % SLEEP_CAP])
    record["child"] = child.pid
with open(os.path.join(here, "starts.jsonl"), "a", encoding="utf-8") as handle:
    handle.write(json.dumps(record) + "\n")
if behaviour.get("ignore_term"):  # a terminating signal is ignored: only a kill ends it
    import signal
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
kind = behaviour.get("kind", "answer")
if kind == "sleep":
    time.sleep(min(float(behaviour.get("seconds", SLEEP_CAP)), SLEEP_CAP))
elif kind == "allocate":
    held = []
    while len(held) < ALLOCATE_CAP_MB:
        held.append(bytearray(os.urandom(1024)) * 1024)  # one megabyte of touched memory
        time.sleep(0.005)
    time.sleep(min(float(behaviour.get("seconds", 5)), SLEEP_CAP))
elif kind == "print":
    chunk = b"x" * 65536
    for _ in range(PRINT_CAP_MB * 16):
        sys.stdout.buffer.write(chunk)
        sys.stdout.buffer.flush()
    sys.exit(0)
if "raw_hex" in behaviour:
    sys.stdout.buffer.write(bytes.fromhex(behaviour["raw_hex"]))
elif "answer" in behaviour:
    answer = behaviour["answer"]
    by_file = behaviour.get("by_file") or {}
    if request is not None and request.get("file") in by_file:
        answer = by_file[request["file"]]
    sys.stdout.write(answer if isinstance(answer, str) else json.dumps(answer))
if behaviour.get("stderr"):
    sys.stderr.write(behaviour["stderr"])
sys.stdout.flush()
sys.exit(int(behaviour.get("exit", 0)))
'''.replace("SLEEP_CAP", str(SLEEP_CAP)).replace("ALLOCATE_CAP_MB", str(ALLOCATE_CAP_MB)).replace(
    "PRINT_CAP_MB", str(PRINT_CAP_MB))

NOTHING = {"format": 1, "findings": []}


class Provider:
    """A stand-in provider in its own directory: command is the argument list for the rules"""

    def __init__(self, directory: Path, *arguments: str):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.script = self.directory / "provider.py"
        self.script.write_text(SCRIPT, encoding="utf-8")
        self.command: List[str] = [sys.executable, "-I", str(self.script), *arguments]
        self.behave(answer=NOTHING)

    def behave(self, **behaviour: Any) -> "Provider":
        """What every later start does: kind (answer, sleep, allocate, print), answer (an object or a text), by_file
        (project-relative path -> answer), raw_hex (bytes), exit, seconds, child, stderr, report_env, ignore_term"""
        (self.directory / "behaviour.json").write_text(json.dumps(behaviour), encoding="utf-8")
        return self

    def findings(self, *findings: Dict) -> "Provider":
        return self.behave(answer={"format": 1, "findings": list(findings)})

    @property
    def starts(self) -> List[Dict]:
        """One record per start so far, in order"""
        log = self.directory / "starts.jsonl"
        if not log.exists():
            return []
        return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]


def consent(root, command: Optional[List[str]] = None) -> str:
    """The item of HEADRACE_EXTERNAL_COMMANDS that consents to the command the rules of root name (command: that
    argument list; None: the one .headrace/rules.yaml under root names), as headrace rules check prints it (design K9,
    line A: <directory>=sha256:<hex>, a bare directory enabling nothing)"""
    from headrace.core_second_opinion_host import consent_item, program_identity
    if command is None:
        import yaml
        rules = yaml.safe_load((Path(root) / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
        command = rules["second_opinion"]["command"]
    return consent_item(root, program_identity(root, command))


def digest(root, command: Optional[List[str]] = None) -> str:
    """The identity of the command the rules of root name, sha256:<hex>, as the option --external-commands and the
    argument external_commands take it (question 10 (a) of 2026-12-22; consent says how command is found)"""
    return consent(root, command).rsplit("=", 1)[1]


def consenting(root, command: Optional[List[str]] = None):
    """Headrace for root, consenting by the argument of the API to the command its rules name"""
    from headrace import Headrace
    return Headrace(str(root), external_commands=digest(root, command))


def without_ran(field: Dict) -> Dict:
    """A result's field second_opinion without the keys that name what ran (command, program, enabled_by: design K9,
    line A, held by tests/test_k9_consent_names_the_command.py), for a test of the other keys"""
    return {key: value for key, value in field.items() if key not in ("command", "program", "enabled_by")}


def alive(pid: Optional[int]) -> bool:
    """Whether a process of that id exists and is no zombie of this process (which is reaped here)"""
    if not pid:
        return False
    try:
        reaped, _ = os.waitpid(pid, os.WNOHANG)
        if reaped == pid:
            return False
    except ChildProcessError:
        pass  # not a child of this process: ask the system below
    except OSError:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def gone(pid: Optional[int], within: float = 5.0) -> bool:
    """Whether the process of that id is gone within the time (a killed process takes a moment to leave)"""
    deadline = time.monotonic() + within
    while alive(pid):
        if time.monotonic() > deadline:
            return False
        time.sleep(0.02)
    return True


def end(pid: Optional[int]) -> None:
    """End a process a failed test left behind, by its own id"""
    import signal
    if alive(pid):
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
