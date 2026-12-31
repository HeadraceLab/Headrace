"""The envelope of every answer of every MCP tool that declares a result schema, in every conformance variant
(run_all) and every project of the state grid (run_states), as the server sends it (step 8 of the design of the tools'
result schemas; the lead's ruling H-B; the session keys' calls are held the same way in tests/test_mcp_session_keys.py):

- an answer that carries structuredContent has exactly one content block, its text, and the data is json.loads of
  that text (R4, P1): one host gives the model the data alone, so nothing may reach the model by the text, or by a
  further block, that the data does not hold;
- an answer that is no error carries structuredContent after content and isError (a call without a session is read
  as the newest version);
- an error answer (isError true) carries content and isError only (R5, P3)."""
import json

import pytest

from conformance.result_projects import run_all
from conformance.states import run_states
from headrace.mcp_answer import output_schema
from headrace.tools.argument_resolver import checking_tools

MCP = "mcp."


@pytest.fixture(scope="module")
def envelopes(tmp_path_factory):
    """tool -> [(cell, result)] of every tools/call answer the grid's calls of an mcp.* entry point made"""
    found = {}
    runs = {**run_all(tmp_path_factory), **{f"state:{name}": run for name, run in run_states(tmp_path_factory).items()}}
    for project, run in runs.items():
        cells = [((entry, rel), made) for (entry, rel), made in run["envelope"]["file"].items()]
        cells += [((entry, ""), made) for entry, made in run["envelope"]["directory"].items()]
        for (entry, rel), made in cells:
            if entry.startswith(MCP):
                for result in made:
                    found.setdefault(entry[len(MCP):].split(".")[0], []).append((f"{project}|{entry}|{rel}", result))
    return found


TOOLS = sorted(checking_tools())


def test_every_tool_that_declares_a_schema_is_met(envelopes):
    assert sorted(envelopes) == TOOLS and all(output_schema(tool) for tool in TOOLS)


@pytest.mark.parametrize("tool", TOOLS)
def test_an_answer_with_data_has_exactly_one_content_block(tool, envelopes):
    """H-B. Mutant: a second content block"""
    wrong = [cell for cell, result in envelopes[tool]
             if "structuredContent" in result and [block["type"] for block in result["content"]] != ["text"]]
    assert wrong[:20] == []


@pytest.mark.parametrize("tool", TOOLS)
def test_the_data_of_an_answer_that_is_no_error_is_its_parsed_text(tool, envelopes):
    """R4, P1. Mutant: the raw result as data"""
    wrong = [cell for cell, result in envelopes[tool] if not result["isError"] and (
        list(result) != ["content", "isError", "structuredContent"]
        or result["structuredContent"] != json.loads(result["content"][0]["text"]))]
    assert wrong[:20] == []


@pytest.mark.parametrize("tool", TOOLS)
def test_an_error_answer_has_content_and_is_error_only(tool, envelopes):
    """R5, P3. Mutant: attached"""
    wrong = [cell for cell, result in envelopes[tool] if result["isError"] and list(result) != ["content", "isError"]]
    assert wrong[:20] == []


def test_the_grid_meets_error_answers_too(envelopes):
    """Not vacuous: the grid's refused writes are error answers of a tool that declares a schema"""
    assert any(result["isError"] for _, result in envelopes["safe_write"])


@pytest.mark.parametrize("value, data", [(None, True), ("1", True), ("on", True), ("maybe", True), ("0", False),
                                         ("false", False), ("no", False), ("off", False)])
def test_a_cell_of_the_grid_per_value_of_the_switch(value, data, tmp_path, monkeypatch):
    """H-A: each value of HEADRACE_STRUCTURED_RESULTS, through the server's request handler, on a project of the grid"""
    from conformance.entry_calls import _request
    from conformance.result_projects import build
    from headrace import mcp_switches
    mcp_switches.forget_said()
    monkeypatch.delenv("HEADRACE_STRUCTURED_RESULTS", raising=False)
    if value is not None:
        monkeypatch.setenv("HEADRACE_STRUCTURED_RESULTS", value)
    root = build(tmp_path / "plain", "plain")
    listing = _request(root, "tools/list", {})["result"]["tools"]
    assert sorted(entry["name"] for entry in listing if "outputSchema" in entry) == (TOOLS if data else [])
    result = _request(root, "tools/call", {"name": "check_file", "arguments": {"file_path": "src/fine.py"}})["result"]
    assert ("structuredContent" in result) is data
    assert list(result)[:2] == ["content", "isError"]
    mcp_switches.forget_said()
