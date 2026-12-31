"""The documents' sentences on the tools' result schemas, the switch, openWorldHint and check_project's detail (step 9
of the design of the tools' result schemas; the lead's rulings H-A to H-D): each clause is a row of CLAUSES, the file
that holds it, its words, and the run that holds it true. A document that says more than the program does fails here,
and so does a clause rewritten without its row. No document names a host (ruling H-C)."""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS = ("README.md", "docs/GUIDE.md", "CONFIG.md", "docs/API.md", "docs/CHANGELOG.md", "docs/COMPATIBILITY.md",
             "docs/CONTRIBUTING.md")


def _registry():
    from headrace.tools import get_all_tools
    return {tool.get_name(): tool for tool in get_all_tools()}


def _names(words):
    return set(re.findall(r"`([a-z_]+)`", words))


def _the_eight(words):
    from headrace.tools.argument_resolver import checking_tools
    assert _names(words) == set(checking_tools())


def _the_six(words):
    from headrace.tools.argument_rows import TOOLS
    assert _names(words) == {tool.name for tool in TOOLS if tool.may_start_a_program()} | (
        {"openWorldHint"} & _names(words))


def _after_input_schema(_):
    from headrace.mcp_answer import listed
    for entry in listed(_registry(), "2025-06-18"):
        if "outputSchema" in entry:
            keys = list(entry)
            assert keys.index("outputSchema") == keys.index("inputSchema") + 1


def _data_beside_text(_):
    from headrace.mcp_answer import tool_result
    found = tool_result("check_file", {"file": "a.py", "go_ahead": True}, False, "2025-06-18")
    assert list(found) == ["content", "isError", "structuredContent"] and len(found["content"]) == 1
    assert found["structuredContent"] == json.loads(found["content"][0]["text"])


def _error_text_only(_):
    from headrace.mcp_answer import tool_result
    for version in ("2025-06-18", None):
        assert list(tool_result("check_file", {"error": "x"}, True, version)) == ["content", "isError"]


def _older_neither(_):
    from headrace.mcp_answer import listed, tool_result
    for version in ("2025-03-26", "2024-11-05"):
        assert not any("outputSchema" in entry for entry in listed(_registry(), version))
        assert "structuredContent" not in tool_result("check_file", {"file": "a.py"}, False, version)


def _switch_off(_):
    import os
    from headrace.mcp_answer import listed, tool_result
    for value in ("0", "false", "no", "off", "OFF"):
        os.environ["HEADRACE_STRUCTURED_RESULTS"] = value
        try:
            assert not any("outputSchema" in entry for entry in listed(_registry(), "2025-06-18"))
            assert "structuredContent" not in tool_result("check_file", {"file": "a.py"}, False, "2025-06-18")
        finally:
            del os.environ["HEADRACE_STRUCTURED_RESULTS"]


def _switch_words(_):
    from headrace.mcp_switches import OFF_WORDS, ON_WORDS
    assert (ON_WORDS, OFF_WORDS) == (("1", "true", "yes", "on"), ("0", "false", "no", "off"))


def _closed_world(_):
    from headrace.tools.argument_rows import TOOLS
    assert not any(tool.annotations()["openWorldHint"] for tool in TOOLS)


def _sizes(words):
    from conformance.tools_list import FILE
    after = int(re.findall(r"to ([\d,]+) bytes", words)[0].replace(",", ""))
    assert len(FILE.read_bytes()) == after


def _no_enum(_):
    from headrace.mcp_answer import output_schema
    from headrace.tools.argument_resolver import checking_tools
    text = json.dumps([output_schema(tool) for tool in checking_tools()])
    assert '"enum"' not in text and '"additionalProperties": false' not in text


def _detail(_):
    from conformance.entry_calls import tool
    from conformance.result_projects import build
    import tempfile
    with tempfile.TemporaryDirectory() as base:
        root = build(Path(base) / "plain", "plain")
        assert tool(root, "check_project", {})["detail"] == "summary"
        full = tool(root, "check_project", {"detail": "full"})
        assert full["detail"] == "full" and list(full)[-1] == "detail"
        assert tool(root, "check_project", {"path": "../outside", "detail": "summary"})["detail"] == "full"


_EIGHT = ("`check_new_code`, `check_file`, `check_project`, `pre_flight_check`, `check_naming`, `check_dependency`, "
          "`enforcement_check` and `safe_write`")
_SIX = "`check_new_code`, `check_file`, `check_project`, `pre_flight_check`, `enforcement_check` and `safe_write`"
CLAUSES = [
    ("docs/GUIDE.md", f"The tools that check, {_EIGHT}, declare the schema of their result", _the_eight),
    ("docs/GUIDE.md", "as `outputSchema`, after `inputSchema`", _after_input_schema),
    ("docs/GUIDE.md", "carries, after `content` and `isError`, the same object as `structuredContent`: the JSON of its "
                  "text, which stays the one content block", _data_beside_text),
    ("docs/GUIDE.md", "An answer with `isError` true carries the text alone, outside the schema", _error_text_only),
    ("docs/GUIDE.md", "A session of `2025-03-26` or `2024-11-05` is sent neither field", _older_neither),
    ("docs/GUIDE.md", "`HEADRACE_STRUCTURED_RESULTS` set to `0`, `false`, `no` or `off` turns both fields off for every "
                  "session", _switch_off),
    ("docs/GUIDE.md", "the server sends no `outputSchema` in `tools/list` and no `structuredContent` in an answer, in any "
                  "protocol version", _switch_off),
    ("docs/GUIDE.md", "`1`, `true`, `yes`, or `on` keep them, and any other value is warned of once and keeps them",
     _switch_words),
    ("docs/GUIDE.md", f"true only for {_SIX}, which may start the program", _the_six),
    ("docs/GUIDE.md", "and only while `HEADRACE_EXTERNAL_COMMANDS` enables a project", _closed_world),
    ("docs/GUIDE.md", f"the MCP tools that may start the program ({_SIX}) declare `openWorldHint` true", _the_six),
    ("docs/GUIDE.md", "and ends with `detail` (`full`). Every answer says its form in `detail`", _detail),
    ("CONFIG.md", f"the tools that may start the program ({_SIX}) declare `openWorldHint` true", _the_six),
    ("docs/API.md", f"The tools that check ({_EIGHT}: `tools.argument_resolver.checking_tools()`", _the_eight),
    ("docs/API.md", "each tool's `outputSchema` after its `inputSchema`", _after_input_schema),
    ("docs/API.md", "`structuredContent`, `json.loads` of that very text", _data_beside_text),
    ("docs/API.md", "An answer with `isError` true has no `structuredContent` key", _error_text_only),
    ("docs/API.md", "`outputSchema` and `structuredContent` to a session of `2025-06-18`", _older_neither),
    ("docs/API.md", "while `HEADRACE_STRUCTURED_RESULTS` is not turned off", _switch_off),
    ("docs/API.md", f"a second opinion, {_SIX} (`Tool.may_start_a_program()`", _the_six),
    ("docs/API.md", "`openWorldHint` is false for every tool but", _closed_world),
    ("docs/API.md", "with `detail` `full` and without `omitted`", _detail),
    ("docs/COMPATIBILITY.md", "each tool that checks declares `outputSchema`, generated from the result table",
     _after_input_schema),
    ("docs/COMPATIBILITY.md", "an answer that is no error carries the same object as `structuredContent` beside the "
                              "text", _data_beside_text),
    ("docs/COMPATIBILITY.md", "an answer with `isError` true carries the text only", _error_text_only),
    ("docs/COMPATIBILITY.md", "A session of `2025-03-26` or `2024-11-05` is sent neither field", _older_neither),
    ("docs/COMPATIBILITY.md", "with `HEADRACE_STRUCTURED_RESULTS` turned off no session is", _switch_off),
    ("docs/CHANGELOG.md", f"The MCP tools that check, {_EIGHT}, declare the schema of their result", _the_eight),
    ("docs/CHANGELOG.md", "after `content` and `isError`, the same object as the text, which stays one content block",
     _data_beside_text),
    ("docs/CHANGELOG.md", "An answer with `isError` true carries no `structuredContent`", _error_text_only),
    ("docs/CHANGELOG.md", "A host of `2025-03-26` or `2024-11-05` is sent neither field", _older_neither),
    ("docs/CHANGELOG.md", "with no `enum` and no `additionalProperties: false`", _no_enum),
    # the size of today: the last change that grew it (the condition in safe_write's description, 2026-12-27, after the
    # count and the bound of the notes, the designer's answer 21
    # (a) of 2026-12-22, after check_project's notes_at_top_count, his answer 20 (c), which came after the second
    # opinion's command, program and enabled_by in the result schema, design K9 line A)
    ("docs/CHANGELOG.md", "`tools/list` grows from 53,239 to 53,378 bytes", _sizes),
    ("docs/CHANGELOG.md", "set to `0`, `false`, `no` or `off`, the MCP server sends neither `outputSchema` nor "
                          "`structuredContent` to any session", _switch_off),
    ("docs/CHANGELOG.md", f"except for {_SIX} in a server whose `HEADRACE_EXTERNAL_COMMANDS` enables a project", _the_six),
    ("docs/CHANGELOG.md", "`false` (the tool reaches the project's files and this machine)", _closed_world),
    ("docs/CHANGELOG.md", "and `full`, its last key, in the full form", _detail),
]


def _text(name):
    return " ".join((ROOT / name).read_text(encoding="utf-8").split())


@pytest.mark.parametrize("name, words, check", CLAUSES, ids=[f"{row[0]}: {row[1][:50]}" for row in CLAUSES])
def test_each_clause_is_in_its_document_and_true_of_a_run(name, words, check):
    assert words in _text(name)
    check(words)


def test_no_document_names_a_host():
    """H-C: what a host does is not written down by its name (those rot); what the program does is"""
    hosts = re.compile(r"\b(Codex|OpenCode|Claude Code)\b[^.]*\b(structuredContent|openWorldHint|refuses|text only)",
                       re.IGNORECASE)
    assert [name for name in DOCUMENTS if hosts.search(_text(name))] == []
