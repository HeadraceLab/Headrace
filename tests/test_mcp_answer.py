"""The one exit of a tool's answer (step 7 of the design of the tools' result schemas, finding 5) and the two fields it
switches on (step 8): the envelope of an answer is made in one place, mcp_answer.tool_result, for the tool's answer and
for the answer of a closed root alike, and the entries of tools/list by mcp_answer.listed, both reading one table of
protocol fields with one gate of two conditions: the session's version knows the field, and the field's switch is on.

- outputSchema (rules R6, R7): in tools/list for exactly the tools with a result row, after inputSchema, to a session
  of 2025-06-18 (and a call without a session, read as the newest); an older session gets today's entries.
- structuredContent (R4, R5): in an answer that is no error of such a tool, after content and isError, the JSON of
  the very text sent; an error answer has no such key, and its text is today's.
- HEADRACE_STRUCTURED_RESULTS (the lead's ruling H-A): off, every version gets today's bytes; on is the default."""
import ast
import json
from pathlib import Path

import pytest

SERVER = Path(__file__).resolve().parent.parent / "src" / "headrace" / "mcp_server.py"


def test_dumps_json_is_one_function_importable_from_the_server():
    """docs/API.md names mcp_server.dumps_json"""
    from headrace import mcp_answer, mcp_server
    assert mcp_server.dumps_json is mcp_answer.dumps_json
    assert mcp_answer.dumps_json({"x": float("nan")}) == '{"x": null}'


class _Odd:
    def __str__(self):
        return "odd"


@pytest.mark.parametrize("result, is_error", [
    ({"go_ahead": True, "summary": "✅ low risk", "n": 1}, False),
    ({"error": "invalid arguments: x"}, True),
    ({"value": float("inf"), "items": [1.5, float("nan")]}, False),
    ({"object": _Odd()}, False),
])
def test_an_answer_s_envelope_is_today_s(result, is_error):
    """The text is the answer serialised with indent 2, as it is (no ASCII escapes), a value JSON has not as its str"""
    from headrace.mcp_answer import _finite, tool_result
    text = json.dumps(_finite(result), indent=2, ensure_ascii=False, default=str, allow_nan=False)
    assert tool_result("t", result, is_error) == {"content": [{"type": "text", "text": text}], "isError": is_error}


def test_an_answer_that_cannot_be_serialised_is_a_tool_error():
    from headrace.mcp_answer import tool_result
    found = tool_result("t", {(1, 2): "a key of no JSON"}, False)
    assert found == {"content": [{"type": "text", "text": '{"error": "tool result cannot be serialized: TypeError"}'}],
                     "isError": True}


def test_the_server_makes_no_envelope_of_its_own():
    """Every content/isError mapping is made by mcp_answer.tool_result (the tool's answer and a closed root's).
    Mutant: the closed root's answer written in the server again"""
    tree = ast.parse(SERVER.read_text(encoding="utf-8"))
    keys = {key.value for node in ast.walk(tree) if isinstance(node, ast.Dict)
            for key in node.keys if isinstance(key, ast.Constant)}
    assert not {"isError", "content"} & keys


NEWEST, OLDER = ("2025-06-18", None), ("2025-03-26", "2024-11-05")
SWITCH = "HEADRACE_STRUCTURED_RESULTS"


def _registry():
    from headrace.tools import get_all_tools
    return {tool.get_name(): tool for tool in get_all_tools()}


def _today(registry):
    """tools/list as it was before step 8: each tool's own entry"""
    return [{"name": name, **tool.get_schema()} for name, tool in registry.items()]


@pytest.mark.parametrize("version", NEWEST)
def test_the_newest_listing_gives_the_schema_after_the_input_schema_for_exactly_the_tools_that_check(version):
    """R7 and the order of the specification's keys. Mutants: one tool left out; the field ungated"""
    from headrace.mcp_answer import listed, output_schema
    from headrace.tools.argument_resolver import checking_tools
    registry = _registry()
    found = listed(registry, version)
    declaring = [entry["name"] for entry in found if "outputSchema" in entry]
    assert sorted(declaring) == sorted(checking_tools()) and len(declaring) == 8
    for entry, today in zip(found, _today(registry)):
        if entry["name"] in checking_tools():
            keys = list(today)
            assert list(entry) == keys[:keys.index("inputSchema") + 1] + ["outputSchema"] + keys[
                keys.index("inputSchema") + 1:]
            assert entry["outputSchema"] == output_schema(entry["name"])
        else:
            assert entry == today


@pytest.mark.parametrize("version", OLDER)
def test_an_older_session_gets_the_newest_listing_less_the_schemas(version):
    """R6: today's entries, byte for byte. Mutant: the field ungated"""
    from headrace.mcp_answer import listed
    registry = _registry()
    newest = [{key: value for key, value in entry.items() if key != "outputSchema"} for entry in listed(registry, None)]
    assert listed(registry, version) == newest == _today(registry)
    assert json.dumps(listed(registry, version)) == json.dumps(_today(registry))


@pytest.mark.parametrize("value", ["0", "false", "no", "off", " OFF "])
@pytest.mark.parametrize("version", NEWEST + OLDER)
def test_the_switch_off_gives_today_s_bytes_in_every_version(value, version, monkeypatch):
    """H-A: one variable turns both fields off for the server process. Mutant: the switch not read"""
    from headrace.mcp_answer import listed, tool_result
    monkeypatch.setenv(SWITCH, value)
    registry = _registry()
    assert json.dumps(listed(registry, version)) == json.dumps(_today(registry))
    assert list(tool_result("check_file", {"file": "a.py", "go_ahead": True}, False, version)) == ["content", "isError"]


@pytest.mark.parametrize("value", [None, "", "1", "true", "yes", "on", "maybe"])
def test_the_switch_is_on_by_default_and_by_its_on_words(value, monkeypatch):
    from headrace import mcp_switches
    from headrace.mcp_answer import listed, tool_result
    mcp_switches.forget_said()
    monkeypatch.delenv(SWITCH, raising=False)
    if value is not None:
        monkeypatch.setenv(SWITCH, value)
    assert any("outputSchema" in entry for entry in listed(_registry(), "2025-06-18"))
    assert "structuredContent" in tool_result("check_file", {"file": "a.py"}, False, "2025-06-18")
    mcp_switches.forget_said()


@pytest.mark.parametrize("version", NEWEST)
def test_an_answer_of_a_tool_that_checks_carries_the_parsed_text_as_data(version):
    """R4 and P1: after content and isError, json.loads of the very text sent (a value JSON has not is its str there
    too, NaN is null), and one content block. Mutant: the raw result as data"""
    from headrace.mcp_answer import tool_result
    result = {"file": "a.py", "go_ahead": True, "summary": "✅ low risk", "odd": _Odd(), "risk": float("nan")}
    found = tool_result("check_file", result, False, version)
    assert list(found) == ["content", "isError", "structuredContent"] and len(found["content"]) == 1
    assert found["structuredContent"] == json.loads(found["content"][0]["text"])
    from headrace.mcp_answer import _finite  # P2: the text is today's, byte for byte
    assert found["content"][0]["text"] == json.dumps(_finite(result), indent=2, ensure_ascii=False, default=str)
    assert found["structuredContent"]["odd"] == "odd" and found["structuredContent"]["risk"] is None


@pytest.mark.parametrize("version", NEWEST + OLDER)
def test_an_error_answer_has_no_structured_content_key_at_all(version):
    """R5 and P3 (ruling L1 as checked by the lead: a client validates whatever is present): absent, not null, not an
    empty object; the text is today's. Mutant: attached"""
    from headrace.mcp_answer import tool_result
    found = tool_result("check_file", {"error": "invalid arguments: x"}, True, version)
    assert found == {"content": [{"type": "text", "text": '{\n  "error": "invalid arguments: x"\n}'}], "isError": True}
    assert list(tool_result("check_file", {(1, 2): "no JSON"}, False, version)) == ["content", "isError"]


@pytest.mark.parametrize("version", OLDER)
def test_an_older_session_gets_answers_of_exactly_content_and_is_error(version):
    from headrace.mcp_answer import tool_result
    assert list(tool_result("check_file", {"file": "a.py"}, False, version)) == ["content", "isError"]


def test_a_tool_that_does_not_check_has_no_data():
    from headrace.mcp_answer import tool_result
    assert list(tool_result("scan_project", {"files": 1}, False, "2025-06-18")) == ["content", "isError"]


def test_one_gate_with_two_conditions():
    """The table of protocol fields: annotations to every version; outputSchema and structuredContent from 2025-06-18,
    each turned off by the one switch"""
    from headrace.mcp_answer import PROTOCOL_FIELDS, STRUCTURED_RESULTS
    assert {name: (row.first, row.switch) for name, row in PROTOCOL_FIELDS.items()} == {
        "annotations": (None, None), "outputSchema": ("2025-06-18", STRUCTURED_RESULTS),
        "structuredContent": ("2025-06-18", STRUCTURED_RESULTS)}
    assert STRUCTURED_RESULTS == SWITCH


def test_a_field_is_given_only_to_a_session_whose_version_knows_it(monkeypatch):
    """The table of protocol fields gates by version (as the progress message is gated): a field whose first version
    is later than the session's is left out of each entry. annotations is entered as known to every version"""
    from headrace import mcp_answer
    registry = _registry()
    monkeypatch.setitem(mcp_answer.PROTOCOL_FIELDS, "annotations", mcp_answer.ProtocolField("2025-03-26"))
    assert all("annotations" not in entry for entry in mcp_answer.listed(registry, "2024-11-05"))
    assert any("annotations" in entry for entry in mcp_answer.listed(registry, "2025-03-26"))
    assert any("annotations" in entry for entry in mcp_answer.listed(registry, None))
