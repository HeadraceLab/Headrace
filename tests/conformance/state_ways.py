"""The row one-answer of guard 1's grid (the lead's ruling (c) of 2026-12-03 on IT-1: one state, one answer): a
directory whose contents cannot be told is one state however it came about, at mode 0 (no search, no listing), a
symbolic link that leads nowhere, or a link loop. Each entry point is run with `.headrace` in each of the three ways, and
its three answers must be equal in verdict, exit code and the state's sentence; only the words in parentheses (the
system's, such as "Permission denied" or "Too many levels of symbolic links") may differ, and the state named by the
one function of headrace.unsearchable (the directory <dir> cannot be searched, is a symbolic link that leads nowhere, or
cannot be listed). The entry points: the command-line ones of the result table, the grid's commands, the commands of
the readers of IT-1's report (sync, hooks, visualize from graph.json, init, benchmark) and every MCP tool, with the
instructions and the server's start."""
import json
import os
import re
import sys
from pathlib import Path
from typing import Dict, List

import pytest

from conformance import state_reach, state_rows
from conformance.state_reached import reaching
from conformance.states import build_state

WAYS = ("mode 0", "a link that leads nowhere", "a link loop")
COMMANDS = {"sync status": ("sync", "status", "--path", "{root}"), "sync import": ("sync", "import", "--path", "{root}"),
            "sync export": ("sync", "export", "--path", "{root}"), "hooks status": ("hooks", "status", "--path", "{root}"),
            "visualize": ("visualize", "{root}"), "visualize graph-json": ("visualize", "{root}", "--source", "graph-json"),
            "init": ("init", "{root}"), "benchmark": ("benchmark", "{root}", "--iterations", "1")}


# The writes of a new name through a directory in the three ways (the lead's round 3, item 2, where rulings (b) and
# (c) meet): the designer's text on safe_write reads "a name not yet there; links resolved", so a directory link that
# leads nowhere is not a cannot-tell for a write: the write is judged and made by the resolved path, while mode 0 and a
# loop refuse it alike. The cells hold that, never left silently different
WRITES = ("safe_write", "check_new_code", "pre_flight_check", "enforcement_check")
RESOLVED_WRITES = state_reach.WRITE_REASONS[state_reach.RESOLVED]
WRITTEN = "pkg/new_value.py"


def ways_entries() -> List[str]:
    return state_rows.unsearchable_entries() + [f"command:{name}" for name in COMMANDS] + \
        [f"tool:{name}" for name in state_rows._tools()] + ["instructions"] + [f"write:{name}" for name in WRITES] + \
        list(REACH) + list(WALKS) + list(TARGETS)


# The cases of IT-2 (conformance.state_reach): every entry point with each directory it reads, beyond .headrace
REACH = {case.cell: case for case in state_reach.CASES}
WALKS = {"walk:" + case.cell[6:]: case for case in state_reach.WALK}
TARGETS = {"target:" + case.cell[6:]: case for case in state_reach.TARGET}
LINKS = ("a live link", WAYS[1], WAYS[2])  # the walk's three kinds of directory link (the lead's ruling on IT-2)


def _held(root: Path, way: str, name: str = ".headrace"):
    """the directory name in the way; returns what gives the permission back (pytest removes the directory after)"""
    if sys.platform == "win32":
        pytest.skip("no symbolic link without privilege, no search permission on Windows")
    held = root / name
    held.mkdir(exist_ok=True)
    if way == WAYS[0]:
        held.chmod(0)
        return lambda: held.chmod(0o755)
    held.rename(root / f"{name}-moved")
    os.symlink(name if way == WAYS[2] else "nowhere", held)
    return lambda: None


def _call(entry: str, root: Path):
    if entry.startswith("write:"):
        arguments = {**state_rows._tool_arguments(entry[6:]), "file_path": WRITTEN}
        return lambda: state_rows.entry_calls._request(root, "tools/call", {"name": entry[6:], "arguments": arguments})
    if entry.startswith("command:") and entry[8:] in COMMANDS:
        return lambda: state_rows.entry_calls.cli(root, *(part.format(root=root) for part in COMMANDS[entry[8:]]))
    return state_rows._call(entry, root)


def hold(root: Path, directory: str, way: str):
    """the directory (relative to root, "" root itself) put in the way; returns what gives the permission back"""
    if sys.platform == "win32":
        pytest.skip("no symbolic link without privilege, no search permission on Windows")
    held = root / directory if directory else root
    held.mkdir(parents=True, exist_ok=True)
    if way == WAYS[0]:
        held.chmod(0)
        return lambda: held.chmod(0o755)
    held.rename(held.with_name(held.name + "-moved"))
    os.symlink({WAYS[2]: held.name, LINKS[0]: held.name + "-moved"}.get(way, "nowhere"), held)
    return lambda: None


def _run_reach(base: Path, name: str, entry: str) -> Dict[str, Dict]:
    """way -> the answer of a case of state_reach with its directory in that way (a tool's guard built before, as a
    session's is)"""
    from headrace import Headrace
    case = REACH.get(entry) or WALKS.get(entry) or TARGETS[entry]
    found = {}
    for number, way in enumerate(WAYS + ((LINKS[0],) if entry in WALKS else ())):
        root = build_state(base / f"{number}_{re.sub(r'[^A-Za-z0-9]', '_', entry)[-80:]}", name)
        state_rows._staged(root)
        state_reach.prepare(root, case.prepare)
        guard = Headrace(str(root)) if isinstance(case.call, dict) else None
        call = state_reach.call_of(case, root)
        if guard is not None:
            call = _with_guard(case, root, guard)
        back = hold(root, case.directory, way)
        try:
            with reaching(entry, way):
                found[way] = {**state_rows._answer(call), "root": str(root)}
        finally:
            back()
    return found


def _with_guard(case, root: Path, guard):
    arguments = {**state_rows._tool_arguments(case.entry[5:]), **case.call}
    return lambda: state_rows.entry_calls._request(root, "tools/call", {"name": case.entry[5:], "arguments": arguments},
                                                   guard)


def run_one_answer(base: Path, name: str) -> Dict[str, Dict[str, Dict]]:
    """entry -> way -> the answer of the entry point in the project name with .headrace in that way"""
    found: Dict[str, Dict[str, Dict]] = {}
    for entry in ways_entries():
        if entry in REACH or entry in WALKS or entry in TARGETS:
            found[entry] = _run_reach(base, name, entry)
            continue
        for number, way in enumerate(WAYS):
            root = build_state(base / f"{number}_{re.sub(r'[^A-Za-z0-9]', '_', entry)}", name)
            state_rows._staged(root)
            back = _held(root, way, "pkg" if entry.startswith("write:") else ".headrace")
            try:
                with reaching(entry, way):
                    found.setdefault(entry, {})[way] = {**state_rows._answer(_call(entry, root)), "root": str(root)}
            finally:
                back()
    return found


# The state as the one function names it (headrace.unsearchable): the three ways' sentences are one state
_STATE = re.compile(r"(?:the directory )?[^\s(]\S* (?:cannot be searched|is a symbolic link that leads nowhere|cannot be listed) "
                    r"\((?:[^()]|\([^()]*\))*\)")
_WORDS = re.compile(r"\((?:[^()]|\([^()]*\))*\)")


def _plain(text: str, root: str) -> str:
    """text with the project's path, the state and every word in parentheses made one"""
    text = text.replace(root, "<root>").replace(os.path.realpath(root), "<root>")
    return _WORDS.sub("(...)", _STATE.sub("<the state>", text))


def _tool_answer(answer: Dict):
    try:
        return json.loads(json.loads(answer["text"])["result"]["content"][0]["text"])
    except (ValueError, KeyError, IndexError, TypeError):
        return None


def told(answer: Dict) -> Dict:
    """What one answer tells, for the comparison: its exit codes, its verdict, and its sentences that stop or fail
    (an `error:` line, a line of the result that starts with ❌, a tool's error), each made plain (_plain)"""
    root, tool = answer["root"], _tool_answer(answer)
    verdict = None
    if isinstance(tool, dict):
        verdict = "error" if "error" in tool else tool.get("action", tool.get("go_ahead", tool.get("success")))
    lines = [line for line in answer["stderr"].splitlines() if line.startswith("error: ")]
    lines += [line for line in answer["text"].splitlines() if line.lstrip().startswith("❌")] if tool is None else []
    if isinstance(tool, dict) and isinstance(tool.get("error"), str):
        lines.append(tool["error"])
    return {"exit": answer["exit"], "raised": bool(answer["raised"]), "verdict": verdict,
            "sentences": [_plain(line, root) for line in lines]}


def one_answer(entry: str, answers: Dict[str, Dict]) -> List[str]:
    """Row one-answer: the three ways give one answer (told) at the entry point"""
    if entry.startswith("write:"):
        return written_by_resolved(entry, answers)
    if entry in WALKS:
        return walked(entry, answers)
    if entry in TARGETS:
        return target_named(answers)
    if entry in REACH and REACH[entry].kind == state_reach.RESOLVED:
        return written_through(entry, answers)
    if entry in READ_FOLLOWED:
        return read_followed(entry, answers)
    row = "row one-answer (one state, one answer)"
    first = told(answers[WAYS[0]])
    wrong = []
    for way in WAYS[1:]:
        other = told(answers[way])
        wrong += [f"{row}: {key} with {way} {other[key]!r}, with {WAYS[0]} {first[key]!r}"
                  for key in ("exit", "raised", "verdict", "sentences") if other[key] != first[key]]
    case = REACH.get(entry)
    if case is not None and case.kind in (state_reach.READ, state_reach.OWN):
        wrong += [f"{row}: {line}" for way in WAYS for line in stated(case, way, answers[way])]
    if case is not None and case.kind == state_reach.OWN:
        reason = state_reach.WRITE_REASONS[state_reach.OWN]
        wrong += [f"row one-answer ({reason}): with {way} the write is not refused" for way in WAYS
                  if not _refuses(answers[way])]
        if case.entry.startswith("cli:"):  # the lead's ruling on Headrace's own writers: exit 2 (round 2, L9)
            wrong += [f"row one-answer (Headrace's own writers stop with exit 2): with {way} exit {answers[way]['exit']}"
                      for way in WAYS if answers[way]["exit"] != [2]]
    return wrong


# The readers of the external graph ask of the place they read whether there is something to read (presence's second
# question, the lead's ruling of 2026-12-05 on IT-3's round 2): a link that leads nowhere and a loop are not there, so
# the two answer alike, as a place with nothing in it; mode 0 cannot be told, `cannot access path: <path> (<the
# state>)` with exit 2 on the command line and the tool's error in a session. Headrace's own places (sync status, sync
# export, sync auto's export) still name the link's state, asked the first question; the status asks them before the
# graph's place in both doors (IT-3's last look, M-1), so its three ways are one answer, held by the generic row
READ_FOLLOWED = {"command:sync import", "command:visualize graph-json", "tool:sync_auto",
                 "reach:tool:sync_auto|-|{}|@.headrace", "reach:cli:sync auto|-|sync auto|@.headrace",
                 "reach:cli:visualize|graph_json|visualize . --source graph-json --graph-json data/g.json|@data",
                 "reach:cli:visualize|graph_json|visualize . --type edge-types --graph-json data/g.json|@data"}


def read_followed(entry: str, answers: Dict[str, Dict]) -> List[str]:
    """A reader of the external graph (READ_FOLLOWED): the two links answer alike; mode 0 refuses with the sentence
    `cannot access path` (exit 2 on the command line)"""
    row = "row one-answer (a link that leads nowhere or a loop is not there for a reader of the external graph)"
    links = [told(answers[way]) for way in WAYS[1:]]
    wrong = [f"{row}: {key} with {WAYS[2]} {links[1][key]!r}, with {WAYS[1]} {links[0][key]!r}"
             for key in ("exit", "raised", "verdict", "sentences") if links[0][key] != links[1][key]]
    untold = told(answers[WAYS[0]])
    # a writer among them (sync auto's export) closed because the rules file whose directory cannot be told cannot be
    # loaded says that refusal (the ruling on k1a1-2: "cannot tell" is not "absent"; closed_by_rules)
    from conformance.state_readers import closed_by_rules
    if not any("cannot access path: " in sentence or closed_by_rules(sentence) for sentence in untold["sentences"]):
        wrong.append(f"{row}: with {WAYS[0]} no `cannot access path` sentence: {untold['sentences']!r}")
    if entry.startswith(("command:", "reach:cli:")) and untold["exit"] != [2]:
        wrong.append(f"{row}: with {WAYS[0]} exit {untold['exit']}, not 2")
    return wrong


def _outcome(answer: Dict):
    """(exit codes, verdict) of an answer: a tool's (told), or an API result's success / go_ahead / passed"""
    found = told(answer)
    verdict = found["verdict"]
    if verdict is None and answer["text"].startswith("{"):
        try:
            result = json.loads(answer["text"])
            verdict = next((result[key] for key in ("success", "go_ahead", "passed") if key in result), None)
        except ValueError:
            pass
    return found["exit"], "raised" if answer["raised"] else verdict


def _refuses(answer: Dict) -> bool:
    codes, verdict = _outcome(answer)
    return verdict in (False, "rejected", "error", "raised") or any(code != 0 for code in codes)


def written_through(entry: str, answers: Dict[str, Dict]) -> List[str]:
    """A write of kind RESOLVED (an agent's write of the project's files): mode 0 and a loop refuse alike (exit code,
    verdict, sentence); through a link that leads nowhere the new name is judged and written by its resolved path"""
    row = f"row one-answer ({state_reach.WRITE_REASONS[state_reach.RESOLVED]})"
    refused = [told(answers[way]) for way in (WAYS[0], WAYS[2])]
    wrong = [f"{row}: {key} with {WAYS[2]} {refused[1][key]!r}, with {WAYS[0]} {refused[0][key]!r}"
             for key in ("exit", "raised", "verdict", "sentences") if refused[0][key] != refused[1][key]]
    wrong += [f"{row}: with {way} the write is not refused" for way in (WAYS[0], WAYS[2]) if not _refuses(answers[way])]
    if _refuses(answers[WAYS[1]]):
        wrong.append(f"{row}: through {WAYS[1]} refused, not judged by the resolved path")
    return wrong


_NAMES = r"(?:cannot be searched|is a symbolic link that leads nowhere|cannot be listed) \("


def stated(case, way: str, answer: Dict) -> List[str]:
    """What is wrong with one answer of a case whose entry needs its directory: an internal error, or no sentence of
    the one function (headrace.unsearchable) that names the directory's state"""
    internal = state_rows._internal(answer)
    if internal or (answer["raised"] and not case.entry.startswith("api:")):
        return [f"with {way}: an internal error {internal or answer['raised']!r}"]
    # the project itself is named as the person named it, or "." where a sentence names paths relative to it
    name = re.escape(case.directory) if case.directory else f"(?:{state_reach.PROJECT}|\\.)"
    text = "\n".join((answer["text"], answer["stderr"], answer["raised"])).replace("\\\"", '"')
    if re.search(rf"(?:the directory |^|[\s(\"'])(?:\S*/)?{name} {_NAMES}", text, re.M):
        return []
    said = (answer["stderr"].strip() or answer["raised"] or answer["text"].strip()).splitlines()
    return [f"with {way}: the state of {case.directory or state_reach.PROJECT} is not said "
            f"(exit {answer['exit']}): {_plain(said[0] if said else '', answer['root'])[:160]!r}"]


def walked(entry: str, answers: Dict[str, Dict]) -> List[str]:
    """The walk's cells (WALKS): at mode 0 the walk's warning names the directory; the three kinds of directory link
    answer alike, and the live link's files are not listed"""
    row = "row one-answer (the walk does not enter a directory link)"
    wrong = [] if "pkg" in answers[WAYS[0]]["stderr"] + answers[WAYS[0]]["text"] else \
        [f"{row}: with {WAYS[0]} the warning does not name pkg"]
    first = told(answers[LINKS[0]])
    for way in LINKS[1:]:
        other = told(answers[way])
        wrong += [f"{row}: {key} with {way} {other[key]!r}, with {LINKS[0]} {first[key]!r}"
                  for key in ("exit", "raised", "verdict", "sentences") if other[key] != first[key]]
    if re.search(r'"pkg/bad\.py"|\\"pkg/bad\.py\\"', answers[LINKS[0]]["text"]):
        wrong.append(f"{row}: the live link's file pkg/bad.py is listed")
    return wrong


def target_named(answers: Dict[str, Dict]) -> List[str]:
    """The cells of a link's target (TARGETS): in each of the three ways the link app/lib is named in the answer with
    its state, inside (its target a directory the walk cannot list) at mode 0, nowhere through a link that leads
    nowhere and a loop"""
    row = "row one-answer (a link is named whatever the state of its target)"
    wrong = []
    for way, state in zip(WAYS, ("inside", "nowhere", "nowhere")):
        try:
            links = json.loads(answers[way]["text"])["links_not_entered"]
        except (ValueError, KeyError, TypeError):
            links = None
        if not any(link.get("path") == "app/lib" and link.get("state") == state for link in links or ()):
            wrong.append(f"{row}: with {way} app/lib is not named as {state}: {links!r}")
    return wrong


def written_by_resolved(entry: str, answers: Dict[str, Dict]) -> List[str]:
    """The write cells (RESOLVED_WRITES): mode 0 and a loop refuse alike; through a link that leads nowhere the new
    name is judged and written by the resolved path, and the answer names that path"""
    row = f"row one-answer ({RESOLVED_WRITES})"
    refused = [told(answers[way]) for way in (WAYS[0], WAYS[2])]
    wrong = [] if refused[0]["verdict"] in (False, "rejected", "error") and refused[0]["verdict"] == refused[1]["verdict"] \
        else [f"{row}: mode 0 and a loop answer {refused[0]['verdict']!r} and {refused[1]['verdict']!r}"]
    resolved = told(answers[WAYS[1]])["verdict"]
    if resolved not in (True, "written"):
        wrong.append(f"{row}: through a link that leads nowhere {resolved!r}, not judged by the resolved path")
    if entry == "write:safe_write":
        root = Path(answers[WAYS[1]]["root"])
        message = (_tool_answer(answers[WAYS[1]]) or {}).get("message", "")
        if "nowhere/new_value.py" not in message or not (root / "nowhere" / "new_value.py").is_file():
            wrong.append(f"{row}: the answer {message!r} does not name the resolved path written")
    return wrong
