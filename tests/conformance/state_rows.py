"""The three further rows of guard 1's grid (the lead's open point 4 of 2026-12-01; readings 11 and 12 of
out/readings-for-the-next-round.md): each is a state or a shape laid over projects of conformance.states, its cells
derived from main's behaviour and the rulings, each item of what is wrong naming its row.

- `cwd-removed` (a surroundings row): the process's current directory is removed after the start; every entry point
  (the result table's, every MCP tool, the server's instructions, `rules check`, `trend`, `baseline`) answers with a
  sentence, never a traceback. Its paths are absolute, as a person in a removed directory must give them.
- `linked` (a shape): a symbolic link to each file of the project (every kind of file the state makes) and a hard
  link to a checked file; a directory check gives each file one entry under its own name, whatever link reached it,
  and keeps the entry and risk level of each file of the project without the links; a hard link stays an entry of
  its own (tail-5, the designer's reading 11).
- `unsearchable` (a state): `.headrace` cannot be searched (no search permission); the files of the rules it may hold
  are in the state "cannot be loaded" (invariant C of `three-files`, announced; reading 12): a command that judges
  gives the finding that names the directory, the server starts; a command that needs another file under it
  (`trend`) stops with one sentence on standard error that says so, nothing on standard output, exit 2."""
import sys
import pytest
import contextlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Callable, Dict, List, Tuple

from conformance import entry_calls, result_calls
from conformance.states import CALLED, build_state

CWD_PROJECTS = ("defaults", "rules")
TRACEBACK = "Traceback (most recent call last)"


def _entry_points(scope: str) -> List[str]:
    from headrace.core_result_fields import ENTRY_POINTS
    return [entry.name for entry in ENTRY_POINTS if entry.scope == scope]


def _tools() -> List[str]:
    from headrace.tools import get_all_tools
    return sorted(tool.get_name() for tool in get_all_tools())


COMMANDS = {"rules check": ("rules", "check"), "rules check --families": ("rules", "check", "--families"),
            "trend": ("trend", "{root}"), "baseline": ("baseline", "{root}")}


def cwd_entries() -> List[str]:
    """Every entry point of the row cwd-removed: the result table's (file and directory), each MCP tool, the
    instructions, the commands that give no check result"""
    return [f"file:{name}" for name in _entry_points("file")] + \
        [f"directory:{name}" for name in _entry_points("directory")] + \
        [f"tool:{name}" for name in _tools()] + ["instructions"] + [f"command:{name}" for name in COMMANDS] + ["server start"]


def unsearchable_entries() -> List[str]:
    """The commands of the row unsearchable: every command-line entry point of the result table, and the commands
    that give no check result"""
    return [f"file:{name}" for name in _entry_points("file") if name.startswith("cli.")] + \
        [f"directory:{name}" for name in _entry_points("directory") if name.startswith("cli.")] + \
        [f"command:{name}" for name in COMMANDS] + ["server start"]


def not_applicable(row: str) -> str:
    """Why a row cannot be made on this system ("" when it can)"""
    if row in ("unsearchable", "linked") and os.name == "nt":
        return "Windows: no search permission of a directory, no symbolic link without privilege"
    if row in ("unsearchable", "unlisted") and os.name == "nt":
        return "Windows: no search permission of a directory"
    if row in ("dead-link", "link-loop", "one-answer") and os.name == "nt":
        return "Windows: no symbolic link without privilege"
    if row in ("unsearchable", "unlisted", "one-answer") and hasattr(os, "geteuid") and os.geteuid() == 0:
        return "a root user searches every directory"
    return ""


@contextlib.contextmanager
def _removed(_root=None):
    """The current directory a fresh directory, removed at once; the earlier one back after (none when it was a
    removed one already: the outer context gives it back)"""
    try:
        saved = os.getcwd()
    except OSError:
        saved = None
    place = Path(tempfile.mkdtemp())
    os.chdir(place)
    place.rmdir()
    try:
        yield
    finally:
        if saved is not None:
            os.chdir(saved)


@contextlib.contextmanager
def _inside_replaced(replacement):
    """entry_calls.inside (and the name result_calls took of it) replaced while the row's calls run"""
    saved = entry_calls.inside, result_calls.inside
    entry_calls.inside = result_calls.inside = replacement
    try:
        yield
    finally:
        entry_calls.inside, result_calls.inside = saved


_TOOL_FILE = {"file_path": "src/case.py", "source": "src/case.py", "target": "src/fine.py"}


def _tool_arguments(name: str) -> Dict:
    """The required arguments of the tool name: the project's files for a path, else conformance.tool_arguments'"""
    from conformance.tool_arguments import good
    from headrace.tools import get_all_tools
    required = {tool.get_name(): tool.get_schema()["inputSchema"].get("required", []) for tool in get_all_tools()}
    own = {"safe_write": {"file_path": "src/new_value.py"}}.get(name, {})
    return {key: own.get(key, _TOOL_FILE.get(key, good(name, key))) for key in required[name]}


def _cli_argv(entry: str, root: Path) -> Tuple[str, ...]:
    """The command line of a command-line entry point of the result table, its path absolute"""
    scope, name = entry.split(":", 1)
    if name.startswith("cli.pre-commit"):
        return ("pre-commit", "--staged") if name == "cli.pre-commit" else ("pre-commit",)
    _, command, fmt = name.split(".")
    return (command, str(root / "src/case.py") if scope == "file" else str(root), "--format", fmt)


def _call(entry: str, root: Path) -> Callable:
    """A call of entry in root giving (standard output or the answer, what the side recorded)"""
    scope, name = entry.split(":", 1) if ":" in entry else (entry, "")
    if scope in ("file", "directory") and name.startswith("cli."):
        return lambda: entry_calls.cli(root, *_cli_argv(entry, root))
    if scope == "file":
        call = result_calls.ONE_FILE[name]
        return lambda: call(root, str(root / "src/case.py"), (root / "src/case.py").read_text(encoding="utf-8"))
    if scope == "directory":
        return lambda: result_calls.DIRECTORY[name](root)
    if scope == "tool":
        return lambda: entry_calls._request(root, "tools/call", {"name": name, "arguments": _tool_arguments(name)})
    if scope == "command":
        return lambda: entry_calls.cli(root, *(part.format(root=root) for part in COMMANDS[name]))
    if scope == "server start":
        return lambda: _server_start(root)
    return lambda: entry_calls.instructions(root)


def _server_start(root: Path) -> Tuple[int, str]:
    """The MCP server's start (mcp_server.create_guard_from_env, as main makes it): HEADRACE_PROJECT the project while
    the current directory can be found, unset while it cannot; a refusal ends the start with its sentence on
    standard error and exit 2, as mcp_server.main does"""
    from headrace import mcp_server
    saved = os.environ.pop("HEADRACE_PROJECT", None)
    try:
        os.getcwd()
        os.environ["HEADRACE_PROJECT"] = str(root)
    except OSError:
        pass
    try:
        entry_calls.quiet(mcp_server.create_guard_from_env)
        return 0, "started"
    except mcp_server.ProjectPathError as error:
        entry_calls._record("stderr", f"{error}\n")
        entry_calls._record("exit", 2)
        return 2, ""
    finally:
        os.environ.pop("HEADRACE_PROJECT", None)
        if saved is not None:
            os.environ["HEADRACE_PROJECT"] = saved


def _staged(root: Path) -> None:
    """root a repository with src/case.py staged empty and holding its content in the working tree (so that both
    forms of pre-commit have a file to check, as conformance.result_calls stages it)"""
    code = (root / "src/case.py").read_text(encoding="utf-8")
    (root / "src/case.py").write_text("", encoding="utf-8")
    entry_calls.git_staged(root, ".headrace", "src/case.py")
    (root / "src/case.py").write_text(code, encoding="utf-8")


def _answer(call: Callable) -> Dict:
    """What a person or an agent is given: {"text": every output as text, "exit": [codes], "raised": the exception}"""
    try:
        result, side = entry_calls.recorded(call)
    except Exception as error:  # an exception the entry point lets out is a traceback for its caller
        return {"text": "", "stderr": "", "exit": [], "raised": f"{type(error).__name__}: {error}"}
    out = result[1] if isinstance(result, tuple) else result if isinstance(result, str) else \
        json.dumps(result, ensure_ascii=False)
    return {"text": out, "stderr": side["stderr"], "exit": side["exit"], "raised": ""}


def run_cwd_removed(base: Path, name: str) -> Dict[str, Dict]:
    """entry -> the answer of each entry point of the project name with the current directory removed"""
    found = {}
    for entry in cwd_entries():
        root = build_state(base / entry.replace(":", "_").replace(".", "_"), name)
        if entry.startswith("file:cli.pre-commit"):
            _staged(root)
        with _inside_replaced(_removed), _removed():
            found[entry] = _answer(_call(entry, root))
    return found


def run_unsearchable(base: Path, name: str) -> Dict[str, Dict]:
    """entry -> the answer of each command of the project name while .headrace cannot be searched"""
    found = {}
    for entry in unsearchable_entries():
        root = build_state(base / entry.replace(":", "_").replace(".", "_"), name)
        _staged(root)
        held = root / ".headrace"
        held.chmod(0o600)
        try:
            found[entry] = {**_answer(_call(entry, root)), "said": _said(root)}
        finally:  # the permission back, so that pytest can remove the directory
            held.chmod(0o755)
    return found


def run_unlisted(base: Path, name: str) -> Dict[str, Dict]:
    """entry -> the answer of each command of the project name while .headrace can be searched and not listed"""
    found = {}
    for entry in unsearchable_entries():
        root = build_state(base / entry.replace(":", "_").replace(".", "_"), name)
        _staged(root)
        held = root / ".headrace"
        held.chmod(0o111)
        try:
            found[entry] = {**_answer(_call(entry, root)), "said": _unlisted_said(root)}
        finally:
            held.chmod(0o755)
    return found


def run_dead_link(base: Path, name: str, loop: bool = False) -> Dict[str, Dict]:
    """entry -> the answer of each command of the project name while .headrace is a symbolic link that leads nowhere
    (loop: one to itself): whether the files of the rules are there cannot be told (the lead's ruling of 06:10)"""
    if sys.platform == "win32":
        pytest.skip("no symbolic link without privilege on Windows")
    found = {}
    for entry in unsearchable_entries():
        root = build_state(base / entry.replace(":", "_").replace(".", "_"), name)
        _staged(root)
        held = root / ".headrace"
        held.rename(root / "headrace-moved")
        os.symlink(".headrace" if loop else "nowhere", held)
        found[entry] = {**_answer(_call(entry, root)), "said": "the directory .headrace "}
    return found


def run_link_loop(base: Path, name: str) -> Dict[str, Dict]:
    return run_dead_link(base, name, loop=True)


def dead_link(entry: str, answer: Dict) -> List[str]:
    """Rows dead-link and link-loop (the siblings of unsearchable): a command that judges gives the finding on every
    file naming the directory, and does not pass; rules check and baseline exit 1; the server starts; trend, whose
    history's presence cannot be told, stops with one sentence that names the directory, exit 2 (IT-1: "no
    snapshots" is said only of a history that can be read)"""
    if entry in NEEDS_ANOTHER_FILE:
        return [line.replace("row unsearchable", "row dead-link") for line in _one_sentence(answer, ending=False)]
    return [line.replace("row unlisted", "row dead-link") for line in unlisted(entry, {**answer, "said": answer["said"]})]


def _unlisted_said(root: Path) -> str:
    """The reason for .headrace that cannot be listed, as a literal (the second look's N1: not the program's own words)"""
    import errno
    return f"the directory .headrace cannot be listed ({os.strerror(errno.EACCES)})"


def _said(root: Path) -> str:
    """The end of the program's sentence for a file under the unsearchable .headrace (headrace.unsearchable)"""
    import errno
    from headrace.unsearchable import unsearchable_sentence
    error = PermissionError(errno.EACCES, os.strerror(errno.EACCES), str(root / ".headrace" / "x"))
    return unsearchable_sentence(error, root).split(" cannot be read", 1)[1]


def _internal(answer: Dict) -> str:
    """The words of an error the program did not name (headrace.unsearchable.error_words' "internal error (<type>)", or
    a tool's {"error": "<Type>: ..."} that the server makes of an exception), "" when there are none"""
    from headrace.unsearchable import error_words
    said = error_words(OSError()).split("(")[0] + "("  # "internal error ("
    for where in ("text", "stderr"):
        if said in answer[where]:
            return answer[where][answer[where].index(said):].splitlines()[0][:80]
    try:
        error = json.loads(json.loads(answer["text"])["result"]["content"][0]["text"]).get("error", "")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        return ""
    return error[:80] if re.match(r"[A-Z][A-Za-z]*(Error|Exception): ", str(error)) else ""


def cwd_removed(answer: Dict) -> List[str]:
    """Row cwd-removed: an answer that is a sentence: nothing raised, no traceback printed, something said; where the
    entry point cannot answer, its sentence names the state (never "internal error"), and a command stops with exit 2
    (the lead's ruling of 2026-12-01 on G-4)"""
    row = "row cwd-removed (a sentence, never a traceback)"
    if answer["raised"]:
        return [f"{row}: raised {answer['raised']}"]
    wrong = [f"{row}: a traceback on {where}" for where in ("text", "stderr") if TRACEBACK in answer[where]]
    if not (answer["text"].strip() or answer["stderr"].strip()):
        wrong.append(f"{row}: nothing said")
    internal = _internal(answer)
    if internal:
        wrong.append(f"{row}: an internal error, not the state's sentence: {internal!r}")
    stops = [line for line in answer["stderr"].splitlines() if line.startswith("error: ")]
    if stops and answer["exit"] != [2]:
        wrong.append(f"{row}: stopped with exit {answer['exit']}, not 2")
    words = _state_words()
    wrong += [f"{row}: stopped without {words!r}: {line[:80]!r}" for line in stops if words not in line]
    return wrong


def _state_words() -> str:
    """The words that name the state, from the program's own sentence (headrace.unsearchable.current_directory, the MCP
    server's start), such as 'the current directory'"""
    from headrace.unsearchable import current_directory
    with _removed():
        try:
            current_directory(RuntimeError)
        except RuntimeError as refusal:
            return str(refusal).split(" cannot be found")[0]
    raise AssertionError("the current directory was found although it was removed")


# The commands of the row unsearchable that need a file under .headrace other than the files of the rules (the scan
# history): they still stop with the unsearchable sentence and exit 2 (tail-5); every other one reads the files of the
# rules as files that cannot be loaded (invariant C of stream three-files, announced: the designer's reading 12)
NEEDS_ANOTHER_FILE = ("command:trend",)


def unsearchable(entry: str, answer: Dict) -> List[str]:
    """Row unsearchable: the files .headrace may hold cannot be loaded. A command that judges gives the rules_file
    finding, whose reason names the directory, and does not pass (check and pre-commit exit 1, report 0 as for every
    cause); rules check and baseline exit 1 with the reason; the MCP server starts. A command that needs another file
    under .headrace (NEEDS_ANOTHER_FILE) stops with one sentence on standard error and exit 2"""
    if entry in NEEDS_ANOTHER_FILE:
        return _one_sentence(answer)
    row = "row unsearchable (cannot be loaded)"
    if answer["raised"]:
        return [f"{row}: raised {answer['raised']}"]
    if entry == "server start":
        return [] if (answer["text"], answer["exit"]) == ("started", []) else [f"{row}: the server did not start"]
    owed = [0] if ":cli.report." in entry else [1]
    wrong = [] if answer["exit"] == owed else [f"{row}: exit {answer['exit']}, not {owed}"]
    internal = _internal(answer)
    if internal:
        wrong.append(f"{row}: an internal error: {internal!r}")
    reason = answer["said"].split(": ", 1)[-1]  # "the directory .headrace cannot be searched (<reason>)"
    if reason not in answer["text"] + answer["stderr"]:
        wrong.append(f"{row}: the reason {reason!r} is not said")
    return wrong


def unlisted(entry: str, answer: Dict) -> List[str]:
    """Row unlisted (the sibling of unsearchable, the lead's ruling 2): .headrace can be searched and not listed, so
    whether a family file is there cannot be told: a command that judges gives the finding on every file, its reason
    the directory that cannot be listed, and does not pass; rules check and baseline exit 1 with it; the server starts;
    trend, which reads its own file by name, answers as usual"""
    if entry in NEEDS_ANOTHER_FILE:
        row = "row unlisted (trend reads its file by name)"
        return [] if answer["exit"] == [0] and not answer["raised"] else [f"{row}: exit {answer['exit']}"]
    return [line.replace("row unsearchable (cannot be loaded)", "row unlisted (cannot be loaded)")
            for line in unsearchable(entry, {**answer, "said": ": " + answer["said"]})]


def _one_sentence(answer: Dict, ending: bool = True) -> List[str]:
    """The command stops with one sentence on standard error that names the state (ending with answer["said"], or
    holding it when not ending), exit 2; the sentence is the program's, not an internal error that carries it"""
    row = "row unsearchable (one sentence, exit 2)"
    if answer["raised"]:
        return [f"{row}: raised {answer['raised']}"]
    lines = [line for line in answer["stderr"].splitlines() if line.strip()]
    wrong = [] if answer["exit"] == [2] else [f"{row}: exit {answer['exit']}"]
    internal = _internal(answer)
    if internal:
        wrong.append(f"{row}: an internal error: {internal!r}")
    if answer["text"].strip():
        wrong.append(f"{row}: standard output {answer['text'].strip().splitlines()[0][:80]!r}")
    said = lines and (lines[0].endswith(answer["said"]) if ending else answer["said"] in lines[0])
    if len(lines) != 1 or not lines[0].startswith("error: ") or not said:
        wrong.append(f"{row}: standard error {lines!r}, expected one line {'ending' if ending else 'with'} "
                     f"{answer['said']!r}")
    return wrong


LINKED_OUTPUTS = ("cli.check.json", "cli.report.json", "mcp.check_project")
HARD = "src/zhard_fine.py"


def link_all(root: Path) -> None:
    """A symbolic link under src/ to each file of the project the grid calls (every kind the state makes), and a
    hard link to src/fine.py"""
    if sys.platform == "win32":
        pytest.skip("symbolic links")
    for number, rel in enumerate(rel for rel in CALLED if (root / rel).is_file()):
        link = root / "src" / f"zlink{number}_{Path(rel).name}"
        os.symlink(os.path.relpath(root / rel, link.parent), link)
    os.link(root / "src/fine.py", root / HARD)


def _entries(answer: Dict) -> List[Tuple[str, str]]:
    return [(item.get("file"), item.get("risk_level")) for item in answer.get("files") or []]


def run_linked(base: Path, name: str) -> Dict[str, Tuple[List, List, List[str]]]:
    """output -> (the entries of the project name without links, with them, the paths that are symbolic links)"""
    plain, linked = build_state(base / "plain", name), build_state(base / "linked", name)
    link_all(linked)
    links = sorted(path.relative_to(linked).as_posix() for path in (linked / "src").iterdir() if path.is_symlink())
    found = {}
    for output in LINKED_OUTPUTS:
        answers = [entry_calls.recorded(result_calls.DIRECTORY[output], root)[0] for root in (plain, linked)]
        found[output] = (_entries(answers[0]), _entries(answers[1]), links)
    return found


def one_entry(output: str, found: Tuple[List, List, List[str]]) -> List[str]:
    """Row linked: no entry is named by a symbolic link, no file has two entries, each entry of the project without
    the links is there with its risk level, and the hard link is an entry of its own"""
    row = "row linked (one entry per file)"
    plain, linked, links = found
    names = [rel for rel, _ in linked]
    wrong = [f"{row}: {output} lists the link {rel}" for rel in names if rel in links]
    wrong += [f"{row}: {output} lists {rel} {names.count(rel)} times" for rel in sorted(set(names))
              if names.count(rel) > 1]
    wrong += [f"{row}: {output} lost {rel} ({level}) of the project without links" for rel, level in plain
              if (rel, level) not in linked]
    if HARD not in names:
        wrong.append(f"{row}: {output} gives the hard link {HARD} no entry of its own")
    return wrong
