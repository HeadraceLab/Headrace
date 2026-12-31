"""Tool arguments validated against inputSchema, isError on results, and per-tool schemas (review round 2, W2-2 / 3 / 6 / 12 / 13)."""
import json
import re
from unittest.mock import MagicMock

import pytest

from headrace import mcp_server
from headrace.guard import Headrace
from headrace.tools import base, get_all_tools
from headrace.tools.visualization_tools import BenchmarkTool, DependencyVisualizationTool


def _reject_constant(name):
    raise ValueError(name)


def tool_call(capsys, registry, name, arguments, guard=None):
    mcp_server._handle_tool_call(1, {"name": name, "arguments": arguments}, guard, registry)
    response = json.loads(capsys.readouterr().out.strip(), parse_constant=_reject_constant)
    result = response["result"]
    return result["isError"], json.loads(result["content"][0]["text"])


class Spy:
    """Forwards the schema and records whether execute was called"""

    def __init__(self, tool, result=None):
        self.tool = tool
        self.result = {"ok": True} if result is None else result
        self.calls = []

    def get_schema(self):
        return self.tool.get_schema()

    def execute(self, guard, args):
        self.calls.append(args)
        return self.result


def spies():
    return {t.get_name(): Spy(t) for t in get_all_tools()}


# -- W2-2: the validator itself --------------------------------------------------------------

def v(schema, args):
    return base.validate_arguments(schema, args)


OBJ = {"type": "object", "properties": {
    "s": {"type": "string"}, "i": {"type": "integer", "minimum": 1, "maximum": 100}, "n": {"type": "number"},
    "b": {"type": "boolean"}, "o": {"type": "object"}, "a": {"type": "array", "items": {"type": "string"}, "minItems": 1},
    "e": {"type": "string", "enum": ["get", "update"]}, "z": {"type": "null"}, "sn": {"type": ["string", "null"]},
}, "required": ["s"]}


@pytest.mark.parametrize("args", [
    {"s": ""}, {"s": "x", "i": 1}, {"s": "x", "i": 100}, {"s": "x", "i": 5.0}, {"s": "x", "n": 1.5}, {"s": "x", "n": -3},
    {"s": "x", "b": False}, {"s": "x", "o": {}}, {"s": "x", "a": ["p"]}, {"s": "x", "e": "update"}, {"s": "x", "z": None},
    {"s": "x", "sn": None}, {"s": "x", "sn": "y"}, {"s": "x", "unknown": [1]},
])
def test_valid_arguments_pass(args):
    assert v(OBJ, args) is None


@pytest.mark.parametrize("args,name", [
    ({}, "s"), ({"s": 7}, "s"), ({"s": None}, "s"), ({"s": ["x"]}, "s"),
    ({"s": "x", "i": True}, "i"), ({"s": "x", "i": 1.5}, "i"), ({"s": "x", "i": "5"}, "i"), ({"s": "x", "i": None}, "i"),
    ({"s": "x", "i": 0}, "i"), ({"s": "x", "i": 101}, "i"), ({"s": "x", "i": -1}, "i"),
    ({"s": "x", "n": True}, "n"), ({"s": "x", "n": "1"}, "n"),
    ({"s": "x", "b": "false"}, "b"), ({"s": "x", "b": 0}, "b"), ({"s": "x", "b": None}, "b"),
    ({"s": "x", "o": []}, "o"), ({"s": "x", "o": "x"}, "o"),
    ({"s": "x", "a": "p"}, "a"), ({"s": "x", "a": []}, "a"), ({"s": "x", "a": ["p", 3]}, "a[1]"),
    ({"s": "x", "e": "delete"}, "e"), ({"s": "x", "e": 1}, "e"),
    ({"s": "x", "z": 0}, "z"), ({"s": "x", "sn": 3}, "sn"),
])
def test_invalid_arguments_name_the_argument(args, name):
    problem = v(OBJ, args)
    assert problem and re.search(rf"\bargument:? {re.escape(name)}(?![\w\[])", problem), problem


def test_nested_objects_and_additional_properties():
    schema = {"type": "object", "additionalProperties": False, "properties": {
        "config": {"type": "object", "required": ["rules"], "properties": {"rules": {"type": "array"}}}}}
    assert v(schema, {"config": {"rules": []}}) is None
    assert "config.rules" in v(schema, {"config": {}})
    assert "config.rules" in v(schema, {"config": {"rules": 5}})
    assert "extra" in v(schema, {"extra": 1})


def test_unusable_schema_is_not_enforced():
    assert v(None, {"x": 1}) is None
    assert v(MagicMock(), {"x": 1}) is None
    assert v({"type": "object", "properties": {"x": {"type": "no-such-type"}}}, {"x": 1}) is None


# -- W2-2: the server validates before running a tool ---------------------------------------------------

@pytest.mark.parametrize("name,arguments,argument", [
    ("enforcement_check", {}, "file_path"),
    ("check_dependency", {}, "source"),
    ("explain_violation", {}, "violation_type"),
    ("explain_violation", {"violation_type": 7, "message": "m"}, "violation_type"),
    ("benchmark", {"iterations": True}, "iterations"),
    ("visualize_dependencies", {"title": [1]}, "title"),
    ("sync_auto", {"force": "false"}, "force"),
    ("check_naming", {"code": "x = 1\n", "file_path": None}, "file_path"),
    ("graph_json_visualize", {"max_nodes": "5"}, "max_nodes"),
    ("graph_json_visualize", {"show_edge_types": 0}, "show_edge_types"),
    ("graph_json_cycles", {"relations": "imports"}, "relations"),
    ("graph_json_cycles", {"relations": []}, "relations"),
    ("enforcement_config", {"action": "drop"}, "action"),
])
def test_invalid_arguments_are_tool_errors_and_tool_is_not_run(capsys, name, arguments, argument):
    registry = spies()
    is_error, payload = tool_call(capsys, registry, name, arguments)
    assert is_error is True
    assert argument in payload["error"]
    assert registry[name].calls == []


def _wrong_values(prop):
    wrong = {"string": [7, True, None, [1], {"a": 1}], "integer": ["5", 1.5, True, None, [1]],
             "boolean": ["false", 0, None, [1]], "object": ["x", 1, None, [1]], "array": ["x", 1, None, {"a": 1}]}
    return wrong.get(prop.get("type"), [])


def test_every_declared_property_rejects_wrong_types(capsys):
    registry = spies()
    checked = 0
    for name, spy in registry.items():
        schema = spy.get_schema()["inputSchema"]
        for prop_name, prop in schema.get("properties", {}).items():
            for wrong in _wrong_values(prop):
                is_error, payload = tool_call(capsys, registry, name, {prop_name: wrong})
                assert is_error and prop_name in payload["error"], (name, prop_name, wrong)
                checked += 1
        if schema.get("required"):
            assert tool_call(capsys, registry, name, {})[0] is True, name
        assert spy.calls == [], name
    assert checked > 50


def test_valid_arguments_reach_the_tool(capsys, tmp_path):
    guard = Headrace(str(tmp_path))
    registry = {t.get_name(): t for t in get_all_tools()}
    is_error, payload = tool_call(capsys, registry, "explain_violation",
                                  {"violation_type": "naming", "message": "m"}, guard)
    assert is_error is False and payload["type"] == "naming"
    is_error, payload = tool_call(capsys, registry, "check_naming", {"code": "def BadName():\n    pass\n"}, guard)
    assert is_error is False and payload["violations_count"] >= 1


# -- W2-3: benchmark iterations are capped ---------------------------------------------------

def test_benchmark_schema_bounds():
    prop = BenchmarkTool().get_schema()["inputSchema"]["properties"]["iterations"]
    assert (prop["type"], prop["minimum"], prop["maximum"], prop["default"]) == ("integer", 1, 100, 5)


@pytest.mark.parametrize("iterations", [0, -1, 101, 20000])
def test_benchmark_out_of_range_is_rejected_before_running(capsys, iterations):
    guard = MagicMock()
    is_error, payload = tool_call(capsys, {"benchmark": BenchmarkTool()}, "benchmark", {"iterations": iterations}, guard)
    assert is_error is True and "iterations" in payload["error"]
    guard.benchmark.assert_not_called()


@pytest.mark.parametrize("given,used", [(10 ** 6, None), (0, None), (-5, None), (7, 7), (None, 5)])
def test_benchmark_takes_a_count_within_its_bounds_and_refuses_another(given, used):
    # A-6e of 2026-11-24: a count outside 1 to 100 is refused in a direct call as through the server, never brought
    # within the bounds
    guard = MagicMock()
    guard.benchmark.return_value = MagicMock(results=[], summary=lambda: "")
    found = BenchmarkTool().execute(guard, {} if given is None else {"iterations": given})
    if used is None:
        assert found["error"].startswith("invalid arguments: argument iterations must not be ")
        guard.benchmark.assert_not_called()
    else:
        guard.benchmark.assert_called_once_with(iterations=used)


# -- W2-6: title sanitization (entry points other than visualization.py) --------------------------------------

def test_dependency_title_is_sanitised_before_reaching_the_diagram(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    result = DependencyVisualizationTool().execute(Headrace(str(tmp_path)), {"title": "t\n    Z-->Q\r\u2028" + "x" * 1000})
    passed = result["title"]
    assert "\n" not in passed and "\r" not in passed and " " not in passed
    assert len(passed) <= 200 and passed.startswith("t ")
    assert result["mermaid"].splitlines()[2] == f"    %% {passed}"


# -- W2-13: unimplemented parameters stay out of the schema ---------------------------------------------

def test_visualize_dependencies_does_not_declare_show_layers():
    props = DependencyVisualizationTool().get_schema()["inputSchema"]["properties"]
    assert "show_layers" not in props and set(props) == {"title", "path", "max_nodes"}


def test_graph_json_visualize_max_nodes_bounds():
    registry = {t.get_name(): t for t in get_all_tools()}
    prop = registry["graph_json_visualize"].get_schema()["inputSchema"]["properties"]["max_nodes"]
    assert prop["minimum"] == 1 and prop["maximum"] >= 50


# -- W2-12: error detection on tool results (contract C5) ---------------------------------------------

@pytest.mark.parametrize("result,expected", [
    ({"error": "x"}, True),
    ({"error": None}, True),
    ({"success": False, "message": "x"}, True),
    ({"success": False, "action": "rejected"}, True),
    ({"success": False, "action": "blocked", "message": "x"}, False),
    ({"success": True}, False),
    ({"success": 0}, False),
    ({"passed": False}, False),
    ([], False),
    ("text", False),
    (None, False),
])
def test_error_contract(capsys, result, expected):
    assert base.is_error_result(result) is expected
    registry = {"t": Spy(get_all_tools()[0], result)}
    registry["t"].result = result
    assert tool_call(capsys, registry, "t", {})[0] is expected


def test_failed_sync_import_and_export_are_tool_errors(capsys, tmp_path):
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "outdir").mkdir()
    guard = Headrace(str(tmp_path))
    registry = {t.get_name(): t for t in get_all_tools()}
    is_error, payload = tool_call(capsys, registry, "sync_import", {"graph_json_path": "missing.json"}, guard)
    assert is_error is True and payload["success"] is False
    is_error, payload = tool_call(capsys, registry, "sync_export", {"output_path": "outdir"}, guard)
    assert is_error is True and payload["success"] is False


def test_rejected_safe_write_is_a_tool_error(capsys, tmp_path):
    guard = Headrace(str(tmp_path))
    registry = {t.get_name(): t for t in get_all_tools()}
    is_error, payload = tool_call(capsys, registry, "safe_write", {"file_path": "../outside.py", "content": "x = 1\n"},
                                  guard)
    assert is_error is True and payload["success"] is False
    assert not (tmp_path.parent / "outside.py").exists()
