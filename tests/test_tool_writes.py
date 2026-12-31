"""The writes mark of every MCP tool (G-22, first half): the column `writes` of the tool rows
(headrace.tools.argument_rows.TOOLS) is measured here, not chosen by hand.

Generated from the rows: every tool is called through the server path, on a fresh copy of each small project below,
with each of its calls (the required arguments alone, the conformance suite's usable value of every argument, each
choice of a choice argument and each value of a flag, beside the required ones), and the tree is snapshotted before
and after the call (every path and the digest of its content): the project, the directory around it and the cache key
directory (HEADRACE_KEY_DIR, fresh for each call). No change is `nothing`; changes only under `.headrace/cache/` or in the
key directory are `own cache`; any other change is `a file`. The tool's class is the widest over all its calls, and
the row's cell must equal it. The projects: the trial project of the conformance suite (Python), the same with the
default graph.json (.headrace/external-graph.json), and the plain and multi projects of tests/conformance/result_projects.py
(Python; Python, Go and R) with the trial project's files added, so that the usable values name files that exist.

What derives from the column is held here too: the annotations of tools/list (the committed answer), GUIDE's column
"Writes", and GUIDE's and AGENTS.md's sentences that name the tools whose job is to write files."""
import hashlib
import io
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import pytest

from conformance import result_projects
from conformance import tool_arguments as listed
from conformance.tools_list import FILE as TOOLS_LIST
from headrace import Headrace, mcp_server
from headrace.cache_keys import KEY_DIR_ENV
from headrace.tools import get_all_tools
from headrace.tools.argument_kinds import A_FILE, CHOICE, FLAG, NOTHING, NUMBER, OWN_CACHE, WRITES
from headrace.tools.argument_rows import BY_TOOL, TOOLS

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = {tool.get_name(): tool for tool in get_all_tools()}
PROJECTS = ("trial", "graph", "plain", "multi")
CACHE = "project/.headrace/cache/"
KEY = "key/"


# ---------- The projects and the calls ----------

def _write(root: Path, files: Dict[str, str]) -> None:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")


def _build(base: Path, name: str) -> Path:
    """The template of a project, under base/name/project"""
    root = base / name / "project"
    if name in ("plain", "multi"):
        result_projects.build(base / name, name).rename(root)
    _write(root, listed.PROJECT)
    if name == "graph":
        _write(root, {".headrace/external-graph.json": listed.PROJECT["g.json"]})
    return root


@pytest.fixture(scope="module")
def templates(tmp_path_factory) -> Dict[str, Path]:
    base = tmp_path_factory.mktemp("writes-templates")
    return {name: _build(base, name) for name in PROJECTS}


def calls(tool: str) -> List[Dict]:
    """The calls of a tool: the required arguments alone, every argument at its usable value, and each choice of a
    choice argument, each value of a flag and the minimum and the maximum of a number beside the required arguments
    (distinct calls only). Other values (another number, text, path or name than the usable one) are not measured"""
    rows = BY_TOOL[tool]
    required = {row.name: listed.good(tool, row.name) for row in rows if row.required}
    found = [required, {row.name: listed.good(tool, row.name) for row in rows}]
    for row in rows:
        values = row.choices if row.kind == CHOICE else (True, False) if row.kind == FLAG else ()
        if row.kind == NUMBER:
            values = tuple(row.schema[bound] for bound in ("minimum", "maximum") if bound in row.schema)
        found.extend({**required, row.name: value} for value in values)
    return [call for i, call in enumerate(found) if call not in found[:i]]


# ---------- Measuring ----------

def snapshot(base: Path) -> Dict[str, str]:
    """Every file under base (relative POSIX path) with the SHA-256 digest of its content"""
    found = {}
    for directory, _, names in os.walk(base):
        for name in names:
            path = Path(directory, name)
            found[path.relative_to(base).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return found


def classify(changed) -> str:
    """nothing, own cache or a file, from the changed paths (relative to the directory around the project)"""
    if not changed:
        return NOTHING
    if all(rel.startswith((CACHE, KEY)) for rel in changed):
        return OWN_CACHE
    return A_FILE


def _server_call(guard, tool: str, args: Dict) -> Dict:
    """The response the server writes for a tools/call of the tool"""
    written, saved = io.StringIO(), sys.stdout
    sys.stdout = written
    try:
        mcp_server._handle_tool_call(1, {"name": tool, "arguments": args}, guard, {tool: REGISTRY[tool]})
    finally:
        sys.stdout = saved
    return json.loads(written.getvalue())


# An exception the server answered as "<Type>: <message>" (a crash, which would otherwise read as a call that wrote
# nothing)
_CRASH = re.compile(r'"[A-Za-z_]+(?:Error|Exception): ')


def crashed(response: Dict) -> bool:
    """Whether the answer holds an exception's text"""
    return bool(_CRASH.search(response["result"]["content"][0]["text"]))


def answered(response: Dict) -> bool:
    """Whether the call was answered without error: isError false and no exception text"""
    return response["result"].get("isError") is False and not crashed(response)


def call_in(work: Path, tool: str, args: Dict, monkeypatch) -> Tuple[List[str], Dict, Dict[str, str]]:
    """One call on the project under work (the guard built before the first snapshot), with a cache key directory of
    its own (the key is kept per directory in the process): the changed paths, the response and the snapshot before"""
    monkeypatch.setenv(KEY_DIR_ENV, str(work / "key"))
    guard = Headrace(str(work / "project"))
    before = snapshot(work)
    response = _server_call(guard, tool, args)
    after = snapshot(work)
    assert "result" in response, (tool, args, response)
    return sorted(rel for rel in set(before) | set(after) if before.get(rel) != after.get(rel)), response, before


def measure_call(template: Path, work: Path, tool: str, args: Dict, monkeypatch) -> Tuple[str, List[str], bool]:
    """The class of one call on a fresh copy of the project in its own directory (work, new), the changed paths, and
    whether the call was answered without error"""
    shutil.copytree(template, work / "project")
    changed, response, _ = call_in(work, tool, args, monkeypatch)
    assert not crashed(response), (tool, args, response)
    return classify(changed), changed, answered(response)


def measure(tool: str, templates, work: Path, monkeypatch) -> Tuple[str, List]:
    """The widest class over every call of the tool in every project, with the evidence of each call; no call may be
    answered with an exception's text, and at least one must be answered without error"""
    evidence = []
    for project in PROJECTS:
        for args in calls(tool):
            found, changed, ok = measure_call(templates[project], work / str(len(evidence)), tool, args, monkeypatch)
            evidence.append((project, args, found, changed, ok))
    assert any(ok for *_, ok in evidence), (tool, "no call answered without error")
    widest = max((found for _, _, found, _, _ in evidence), key=WRITES.index)
    return widest, evidence


@pytest.mark.parametrize("tool", [tool.name for tool in TOOLS])
def test_the_writes_cell_of_each_tool_is_the_measured_class(tool, templates, tmp_path, monkeypatch):
    monkeypatch.delenv("HEADRACE_AUTO_SENSING", raising=False)
    widest, evidence = measure(tool, templates, tmp_path / "work", monkeypatch)
    widest_calls = [(project, args, changed) for project, args, found, changed, _ in evidence if found == widest]
    assert {"tool": tool, "writes": widest} == {"tool": tool, "writes": TOOLS[_index(tool)].writes}, widest_calls[:3]


def _index(tool: str) -> int:
    return [row.name for row in TOOLS].index(tool)


# ---------- The overwrite case of each tool that writes a file (destructiveHint) ----------
# Each `a file` tool replaces an existing target: (the call, the target, whether the target is first made by the same
# call, after which a source of the project changes so that the second call has something new to write)
OVERWRITES = {
    "safe_write": ({"file_path": "src/app/a.py", "content": "y = 2\n"}, "project/src/app/a.py", False),
    "sync_export": ({}, "project/.headrace/graph.json", True),
    "sync_auto": ({"force": True}, "project/.headrace/graph.json", True),
}


def test_the_overwrite_cases_are_those_of_the_tools_that_write_a_file():
    assert sorted(OVERWRITES) == sorted(tool.name for tool in TOOLS if tool.writes == A_FILE)


@pytest.mark.parametrize("tool", sorted(OVERWRITES))
def test_each_tool_that_writes_a_file_replaces_an_existing_target(tool, templates, tmp_path, monkeypatch):
    """The fact behind destructiveHint true (the MCP specification: false means only additive updates)"""
    monkeypatch.delenv("HEADRACE_AUTO_SENSING", raising=False)
    args, target, made_first = OVERWRITES[tool]
    shutil.copytree(templates["trial"], tmp_path / "project")
    if made_first:
        assert answered(call_in(tmp_path, tool, args, monkeypatch)[1])
        with open(tmp_path / "project" / "src" / "app" / "b.py", "a", encoding="utf-8") as source:
            source.write("\n\ndef other():\n    return 2\n")
    changed, response, before = call_in(tmp_path, tool, args, monkeypatch)
    assert answered(response), response
    assert target in before and target in changed, (changed, response)


def test_the_classes_are_the_three_and_every_row_states_one():
    assert WRITES == (NOTHING, OWN_CACHE, A_FILE)
    assert sorted(tool.name for tool in TOOLS if tool.writes not in WRITES) == []


def test_the_classification_itself():
    assert classify([]) == NOTHING
    assert classify([CACHE + "scan_cache.json", KEY + "cache-key"]) == OWN_CACHE
    assert classify([CACHE + "scan_cache.json", "project/.headrace/graph.json"]) == A_FILE
    assert classify(["outside.py"]) == A_FILE


# ---------- What derives from the column ----------

def annotations(writes: str) -> Dict:
    """readOnlyHint: the tool does not modify its environment; destructiveHint (the MCP specification's meaning:
    false, only additive updates): true for the tools that write a file, which replace an existing one; openWorldHint
    false, as in a process where external commands are not enabled (the tests' host: tests/test_tool_open_world.py)"""
    return {"readOnlyHint": writes == NOTHING, "destructiveHint": writes == A_FILE, "openWorldHint": False}


def test_the_committed_tools_list_carries_the_annotations_of_each_row():
    """The committed answer to tools/list (held to the program byte for byte by test_conformance_tool_defaults): each
    tool's annotations are readOnlyHint (true exactly for `nothing`) and destructiveHint (true exactly for `a file`),
    and openWorldHint, false where external commands are not enabled, and no other"""
    listed_tools = json.loads(TOOLS_LIST.read_text(encoding="utf-8"))["result"]["tools"]
    assert {tool["name"]: tool.get("annotations") for tool in listed_tools} == {
        tool.name: annotations(tool.writes) for tool in TOOLS}


def test_each_tool_s_schema_carries_the_annotations_of_its_row():
    assert {name: tool.get_schema().get("annotations") for name, tool in REGISTRY.items()} == {
        tool.name: annotations(tool.writes) for tool in TOOLS}


def _readme_writes() -> Dict[str, str]:
    text = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    section = text.split("### Tool list (", 1)[1].split("\n\n", 2)[1]
    found = {}
    for line in section.splitlines():
        match = re.match(r"\| `([a-z_]+)` \| .* \| ([a-z ]+) \|\s*$", line)
        if match:
            found[match[1]] = match[2]
    return found


def test_readme_s_column_writes_is_the_column_of_the_rows():
    text = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert "| Tool | Purpose and key points | Writes |" in text
    assert _readme_writes() == {tool.name: tool.writes for tool in TOOLS}


def _named_after(text: str, opening: str, closing: str) -> List[str]:
    """The tool names written between the opening words and the closing character"""
    return sorted(re.findall(r"`([a-z_]+)`", text.split(opening, 1)[1].split(closing, 1)[0]))


def test_the_sentences_that_name_the_writing_tools_name_the_rows_that_write_a_file():
    """GUIDE's and AGENTS.md's sentences on the files tool calls write name exactly the tools whose cell is a file"""
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    agents = (ROOT / "docs" / "AGENTS.md").read_text(encoding="utf-8")
    writing = sorted(tool.name for tool in TOOLS if tool.writes == A_FILE)
    assert _named_after(readme, "the tools whose job is to write files: ", ".") == writing
    assert _named_after(agents, "the tools whose job is to write files (", ")") == writing
