"""The second opinion's outcomes as states of guard 1's grid (queue row SO-G, class C): the project states in which a
second opinion is named and enabled and gives no answer, each with a stand-in of its own, required and not required.

The grid held the second opinion in one state ("opinion": required, nothing enabled) and none of its outcomes, so no
answer of an entry point to an outcome was held, and a change of one had nothing to be announced against. Each
outcome here is a state "opinion-<outcome>" (required: true, which closes the gate) and
"opinion-<outcome>-not-required" (required: false: the file is decided by Headrace's own checks, and the outcome is a
note every answer about the file carries).

The stand-in is the one of the second-opinion tests (tests/_second_opinion_provider.py): a small Python script the
project's copy writes beside it (never inside the project, so the project's files are the grid's), named as an
argument list that starts with this interpreter (-I -S: no site, a start of a few milliseconds), what it does read
from a behaviour file. The safety rules of that stand-in hold: it sleeps at most SLEEP_CAP seconds, a child it starts
is ended with it at the time limit (Headrace ends the tree; the test module ends every process a start recorded, by its
own id), nothing is written outside the test's temporary directory, and the host's consent is the variable
HEADRACE_EXTERNAL_COMMANDS naming each copy of the project (enable), with the time limit HEADRACE_SECOND_OPINION_TIMEOUT
of the state; the test modules put the variables back when they end (host_fixture).

The outcomes, by the reasons of core_second_opinion_reasons (their words are the program's, never typed here):
- timed-out: the stand-in starts a child and sleeps; the time limit (0.3 seconds) ends it as a tree; after three limit
  failures in a row the breaker leaves the command alone (DISABLED);
- no-json: it prints nothing and exits 0;
- failed: it prints nothing and exits 3;
- not-found: the command names tools/missing-opinion, which is not there;
- not-executable: the command names tools/review.bat, a text file (POSIX: not a program this host can start; Windows:
  a batch file is refused, BATCH_REFUSED); both are NOT_EXECUTABLE;
- other-project: the host enables another directory (HEADRACE_EXTERNAL_COMMANDS names a directory beside the project,
  with this command's identity): not enabled for this project;

Over the budget (OVER_BUDGET; queue BG-1, the lead's ruling of 2026-12-04), a state of its own, OVER_BUDGET_STATE:
the budget is one of seconds per call (HEADRACE_SECOND_OPINION_BUDGET; core_second_opinion_host.over_budget), so the
state is reached by the entry points that ask more than once per call, the directory ones (DIRECTORY_ENTRY_POINTS),
each run on a fresh host (the host remembers answers for REMEMBER_SECONDS, so without a reset each directory entry
point would spend its budget on other files); for the one-file entry points it cannot occur (CANNOT_OCCUR). The
stand-in sleeps OVER_BUDGET_SLEEP seconds and answers; the budget lets OVER_BUDGET_FILES - 2 files go unasked.
tests/test_state_over_budget.py holds it; tests/test_second_opinion_budget_per_call.py holds the budget call by call.
"""
import os
import sys
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Tuple

STAND_IN_TIMEOUT = "0.3"  # the time limit of the sleeper's state; every other state keeps the default (10 seconds)


class Outcome(NamedTuple):
    behaviour: Optional[Dict]  # what the stand-in does (None: the command names no stand-in)
    reasons: Tuple[str, ...]  # the reasons (core_second_opinion_reasons) whose words say the outcome
    command: Tuple[str, ...] = ()  # the command, where it names no stand-in
    timeout: Optional[str] = None
    elsewhere: bool = False  # the host enables a directory beside the project, not the project


def outcomes() -> Dict[str, Outcome]:
    from headrace.core_second_opinion_reasons import (DISABLED, FAILED, NO_JSON, NOT_ENABLED, NOT_EXECUTABLE,
                                                    NOT_FOUND, TIMED_OUT)
    return {"timed-out": Outcome({"kind": "sleep", "seconds": 5, "child": True}, (TIMED_OUT, DISABLED),
                                 timeout=STAND_IN_TIMEOUT),
            "no-json": Outcome({"answer": ""}, (NO_JSON,)),
            "failed": Outcome({"answer": "", "exit": 3}, (FAILED,)),
            "not-found": Outcome(None, (NOT_FOUND,), command=("tools/missing-opinion",)),
            "not-executable": Outcome(None, (NOT_EXECUTABLE,), command=("tools/review.bat",)),
            "other-project": Outcome({"answer": ""}, (NOT_ENABLED,), elsewhere=True)}


NAMES = ("timed-out", "no-json", "failed", "not-found", "not-executable", "other-project")
NOT_REQUIRED = "-not-required"
STATE_NAMES = tuple(f"opinion-{name}{suffix}" for name in NAMES for suffix in ("", NOT_REQUIRED))


def outcome_of(state: str) -> Tuple[str, bool]:
    """(the outcome, required) of a state of this module"""
    name = state[len("opinion-"):]
    return (name[:-len(NOT_REQUIRED)], False) if name.endswith(NOT_REQUIRED) else (name, True)


def words(state: str) -> Tuple[str, ...]:
    """The words that say the state's outcome: of each of its reasons, the longest piece of the sentence without a
    value of its own"""
    import re
    from headrace.core_second_opinion_reasons import REASONS
    return tuple(max(re.split(r"\{[^}]*\}", REASONS[reason]), key=len).strip(" ':")
                 for reason in outcomes()[outcome_of(state)[0]].reasons)


# Every stand-in directory made in this process, so that the test module ends what each start left (by its own id)
MADE: List[Path] = []
VARIABLES = ("HEADRACE_EXTERNAL_COMMANDS", "HEADRACE_SECOND_OPINION_TIMEOUT", "HEADRACE_SECOND_OPINION_BUDGET")

OVER_BUDGET_STATE = "opinion-over-budget"
OVER_BUDGET_SLEEP = 0.3  # each asking; the budget is spent after the second (2 x 0.3 >= 0.5)
OVER_BUDGET = "0.5"
OVER_BUDGET_FILES = tuple(f"src/budget_{n}.py" for n in range(5))
# The entry points that ask once per call, where the state cannot occur, and why (the lead's ruling of 2026-12-04)
CANNOT_OCCUR = ("an entry point that asks once per call spends nothing before its first asking "
                "(core_second_opinion_host.over_budget: spent_seconds() >= budget_seconds(); call() opens one budget "
                "per tool call, command-line invocation or public API method; safe_write carries its pre-write outcome "
                "into the recheck)")
ONE_FILE_ENTRY_POINTS = ("api.check_file", "mcp.check_file", "mcp.pre_flight_check", "mcp.safe_write", "cli.check")
DIRECTORY_ENTRY_POINTS = ("cli.check <dir>", "cli.check <dir> --format json", "cli.check <dir> --format markdown",
                          "cli.report", "mcp.check_project", "cli.pre-commit --staged")


def over_budget_project(base: Path):
    """(the project of OVER_BUDGET_STATE under base, its stand-in): OVER_BUDGET_FILES under src/, a second opinion that
    is not required, the host's consent and budget set (host_fixture puts them back)"""
    import yaml
    from _second_opinion_provider import NOTHING, Provider
    root = base / "plain"
    for rel in OVER_BUDGET_FILES + ("pyproject.toml",):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("" if rel.endswith(".toml") else f"def {Path(rel).stem}():\n    return 1\n",
                                encoding="utf-8")
    provider = Provider(base / "stand-in")
    provider.behave(kind="sleep", seconds=OVER_BUDGET_SLEEP, answer=NOTHING)
    MADE.append(provider.directory)
    (root / ".headrace").mkdir(exist_ok=True)
    rules = {"second_opinion": {"command": [sys.executable, "-I", "-S", str(provider.script)], "name": "reviewer"}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    enable(root, rules["second_opinion"]["command"])
    os.environ.pop(VARIABLES[1], None)
    os.environ[VARIABLES[2]] = OVER_BUDGET
    return root, provider


def opinion_rules(state: str, root: Path) -> Dict:
    """The second_opinion section of the state's project at root; its stand-in written beside root, the host's
    variables set for it"""
    from _second_opinion_provider import Provider
    name, required = outcome_of(state)
    outcome = outcomes()[name]
    command = list(outcome.command)
    if outcome.behaviour is not None:
        provider = Provider(root.parent / "stand-in")
        provider.behave(**outcome.behaviour)
        MADE.append(provider.directory)
        command = [sys.executable, "-I", "-S", str(provider.script)]
    if command[0].endswith(".bat"):  # a text file, not a program (the project's tools/ holds tools/build.py)
        (root / command[0]).write_text("@echo off\n", encoding="utf-8")
    enable(root.parent / "elsewhere" if outcome.elsewhere else root, command, root)
    if outcome.timeout is None:
        os.environ.pop(VARIABLES[1], None)
    else:
        os.environ[VARIABLES[1]] = outcome.timeout
    return {"command": command, "name": "reviewer", "required": required}


def enable(directory: Path, command: List[str], project: Optional[Path] = None) -> None:
    """The host's consent to the command for one more directory (HEADRACE_EXTERNAL_COMMANDS, items separated as a
    search path; each <directory>=sha256:<hex>, the identity of the command in project, by default the directory:
    design K9, line A)"""
    from headrace.core_second_opinion_host import program_identity
    directory.mkdir(parents=True, exist_ok=True)
    digest = program_identity(project or directory, command).digest
    held = os.environ.get(VARIABLES[0], "")
    os.environ[VARIABLES[0]] = os.pathsep.join(([held] if held else []) + [f"{directory.resolve()}={digest}"])


def started(made=None):
    """The process ids every stand-in start recorded (the stand-in's own and its child's)"""
    import json
    for directory in MADE if made is None else made:
        log = directory / "starts.jsonl"
        for line in log.read_text(encoding="utf-8").splitlines() if log.exists() else ():
            record = json.loads(line)
            yield from (pid for pid in (record.get("pid"), record.get("child")) if pid)


def host_fixture():
    """A test module's fixture (module scope, autouse): the host's variables as they were before the module, and no
    process of a stand-in left behind (each ended by its own id)"""
    import pytest

    @pytest.fixture(scope="module", autouse=True)
    def _host():
        saved = {name: os.environ.get(name) for name in VARIABLES}
        yield
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        from _second_opinion_provider import end
        for pid in started():
            end(pid)
    return _host
