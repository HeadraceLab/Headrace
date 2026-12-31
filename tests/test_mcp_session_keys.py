"""The keys the server adds to an answer after the serialiser (step 6 of the design of the tools' result schemas, lack
6, finding 3): rules_file_note, notes and project_path are rows of one table at the MCP layer (mcp_answer.SESSION_KEYS:
the key, its kind, the tools that can carry it, derived), each spelled by one constant, and an optional property of
the schema of every tool that checks and can carry it. Each key gets a call that makes it, held to R1 and R3 of the
grid (tests/test_tool_result_schema_grid.py): the rules file changed in a session, a nested checkout, a rules file that
cannot be loaded."""
import ast
import json
from pathlib import Path

import pytest

from headrace.core_result_kinds import KINDS
from headrace.json_schema_subset import errors
from headrace.mcp_answer import output_schema
from headrace.tools.argument_resolver import checking_tools

SRC = Path(__file__).resolve().parent.parent / "src" / "headrace"
SPELLERS = ("mcp_sections.py", "mcp_roots.py", "mcp_notes.py", "mcp_retry.py", "mcp_server.py")


def test_the_session_keys_are_one_table_of_kinds():
    from headrace.mcp_answer import SESSION_KEYS
    assert [row.key for row in SESSION_KEYS] == ["rules_file_note", "notes", "project_path"]
    assert all(row.kind in KINDS for row in SESSION_KEYS)


def test_each_key_is_spelled_by_one_constant():
    """The modules that add a key take its name from the table (mcp_sections.NOTE_KEY and mcp_roots.RULES_NOTE_KEY were
    two spellings of one key, and mcp_retry wrote notes as a literal). Mutant: a literal key again"""
    from headrace import mcp_notes, mcp_roots, mcp_sections
    from headrace.mcp_answer import NOTES, PROJECT_PATH, RULES_NOTE, SESSION_KEYS
    for module, name in ((mcp_sections, "NOTE_KEY"), (mcp_roots, "RULES_NOTE_KEY"), (mcp_roots, "ROOT_KEY"),
                         (mcp_notes, "NOTES_KEY")):  # the spellings of before, two of them of one key
        assert not hasattr(module, name), name
    assert (RULES_NOTE, NOTES, PROJECT_PATH) == ("rules_file_note", "notes", "project_path")
    keys = {row.key for row in SESSION_KEYS}
    for name in SPELLERS:
        constants = {node.value for node in ast.walk(ast.parse((SRC / name).read_text(encoding="utf-8")))
                     if isinstance(node, ast.Constant) and isinstance(node.value, str)}
        assert sorted(constants & keys) == [], name


def test_every_tool_that_checks_and_can_carry_a_key_declares_it_optional():
    from headrace.mcp_answer import SESSION_KEYS, carriers
    for row in SESSION_KEYS:
        for tool in checking_tools():
            schema = output_schema(tool)
            assert (row.key in schema["properties"]) == (tool in carriers(row.key)), (row.key, tool)
            assert row.key not in schema["required"]


def test_who_carries_a_key_is_stated_once_in_its_row():
    """The review's L-1: the row's column holds the set carriers reads, not a sentence beside an if per key. Mutant:
    carriers computes a key's set apart from its row"""
    from headrace.mcp_answer import SESSION_KEYS, carriers
    for row in SESSION_KEYS:
        assert isinstance(row.carried_by, frozenset) and carriers(row.key) is row.carried_by, row.key


def test_the_carriers_are_derived():
    """rules_file_note: the noted tools and those a nested checkout answers; notes: every tool (a file the session
    loads again is said in the next answer of any tool); project_path: the tools a nested checkout answers"""
    from headrace.mcp_answer import carriers
    from headrace.mcp_answer import NOTED_TOOLS
    from headrace.mcp_roots import PATH_ARGUMENTS
    from headrace.tools.argument_rows import TOOLS
    assert carriers("rules_file_note") == NOTED_TOOLS | set(PATH_ARGUMENTS)
    assert carriers("notes") == {tool.name for tool in TOOLS}
    assert carriers("project_path") == set(PATH_ARGUMENTS)


# ---------- The three calls that make the keys ----------

def _strict(output, schema):
    """R1 and R3: the answer validates, and every key outside a mapping keyed by data is declared"""
    from test_tool_result_schema_grid import _undeclared
    found = set()
    _undeclared(output, schema, "", found)
    return errors(output, schema) + sorted(found)


def _enveloped(result, schema):
    """The answer's problems as a whole result of tools/call: R1 and R3 of its text, one content block (H-B), and the
    data the parsed text (R4) where it is no error"""
    text = result["content"][0]["text"]
    found = _strict(json.loads(text), schema)
    if [block["type"] for block in result["content"]] != ["text"]:
        found.append("more than one content block")
    if not result["isError"] and result.get("structuredContent") != json.loads(text):
        found.append("structuredContent is not the parsed text")
    return found


def _carrying(key):
    """The tools that check and can carry the session key: each gets a call that makes it (the review's L-2: a typed
    list missed check_project)"""
    from headrace.mcp_answer import carriers
    return sorted(carriers(key) & set(checking_tools()))


def test_the_note_of_a_rules_file_changed_in_a_session(tmp_path, capsys):
    from test_rules_file_note import CHECKING_CALLS, REGISTRY, _edit, _session
    from headrace import mcp_server
    assert sorted(CHECKING_CALLS) == _carrying("rules_file_note")
    root, guard = _session(tmp_path)
    _edit(root)
    for name, args in CHECKING_CALLS.items():
        mcp_server.handle_request({"jsonrpc": "2.0", "id": 7, "method": "tools/call",
                                   "params": {"name": name, "arguments": args}}, guard, REGISTRY)
        result = json.loads(capsys.readouterr().out.strip())["result"]
        assert "rules_file_note" in json.loads(result["content"][0]["text"]), name
        assert _enveloped(result, output_schema(name)) == [], name


@pytest.mark.parametrize("tool", _carrying("project_path"))
def test_the_root_a_nested_checkout_answers_with(tool, tmp_path, monkeypatch):
    from _mcp_client import close_all
    from _nested_session import Session, arguments
    from _nested_tree import KINDS as NESTED, VIEW, build
    outer = build(tmp_path / "tree")
    client = Session("env", outer, monkeypatch, tmp_path / "start")
    try:
        result = client.result(tool, arguments(tool, f"{NESTED['wt_plain']}/{VIEW}"))
    finally:
        client.close()
        close_all()
    assert "project_path" in json.loads(result["content"][0]["text"])
    assert _enveloped(result, output_schema(tool)) == []


def test_every_tool_that_checks_and_can_carry_a_key_has_its_call():
    """The class of the review's L-2: the tools each call is made for are the carriers that check, never a typed
    list; check_project among them"""
    assert "check_project" in _carrying("rules_file_note") and "check_project" in _carrying("project_path")


@pytest.mark.parametrize("tool", ["check_naming", "check_dependency"])
def test_the_notes_of_a_rules_file_that_cannot_be_loaded(tool, tmp_path_factory):
    from conformance.states import run_states
    run = run_states(tmp_path_factory, ["unloadable"])["unloadable"]
    answers = [output for (entry, _), output in run["file"].items() if entry == f"mcp.{tool}"]
    assert answers and any("notes" in answer for answer in answers)
    assert [problem for answer in answers for problem in _strict(answer, output_schema(tool))] == []
