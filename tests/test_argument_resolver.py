"""The one resolver of tool arguments and the derived input schemas (headrace.tools.argument_resolver, stage S3)"""
import ast
import json
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.tools import get_all_tools
from headrace.tools import argument_resolver as resolver
from headrace.tools.argument_resolver import ProjectFile, Unusable, input_schema, resolve

TOOLS = {tool.get_name(): tool for tool in get_all_tools()}


@pytest.fixture
def guard(tmp_path):
    root = tmp_path / "project"
    for rel, text in {"pyproject.toml": "", "src/a.py": "x = 1\n", "src/notes.txt": "n\n", "g.json": "{}\n"}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return Headrace(str(root))


def test_every_tool_s_schema_is_derived_from_its_rows():
    for name, tool in TOOLS.items():
        assert json.dumps(tool.get_schema()["inputSchema"]) == json.dumps(input_schema(name)), name


def test_required_is_written_when_an_argument_is_required_or_the_tool_row_says_so():
    assert input_schema("check_file")["required"] == ["file_path"]
    assert input_schema("scan_project")["required"] == []
    assert "required" not in input_schema("visualize_cycles")
    assert list(input_schema("graph_json_cycles")) == ["type", "additionalProperties", "properties"]


def test_a_default_is_taken_for_an_absent_argument_and_an_absent_one_without_default_is_absent(guard):
    arguments = resolve("scan_project", guard, {})
    assert arguments["detail"] == "summary" and arguments["path"] == "."
    arguments = resolver.Arguments("check_new_code", guard, {"code": "x", "file_path": resolver._ABSENT})
    with pytest.raises(KeyError, match="file_path"):
        arguments["file_path"]
    assert "file_path" not in arguments and arguments.get("file_path") is None
    assert resolve("check_file", guard, {"file_path": "src/a.py"})["known"] is False


def test_a_call_is_validated_as_the_server_validates_it(guard):
    """A-6d: a required argument left out, a value of the wrong type, a value outside the choices or the bounds and an
    unknown argument are refused before any value is read, with the server's sentence in the tool's failure form"""
    for tool, args, problem in (
            ("check_new_code", {"code": "x"}, "missing required argument: file_path"),
            ("enforcement_check", {"file_path": "a.py", "content": None},
             "argument content should be a string, got null"),
            ("check_dependency", {"source": "src/a.py", "target": None}, "argument target should be a string, got null"),
            ("enforcement_config", {"action": "update"}, "argument action must be one of: 'get'"),
            ("scan_trend", {"limit": 0}, "argument limit must not be less than 1"),
            ("scan_project", {"zz": 1}, "unknown argument: zz (scan_project takes: detail, path)")):
        with pytest.raises(Unusable) as raised:
            resolve(tool, guard, args)
        assert raised.value.answer == {"error": "invalid arguments: " + problem}, tool
    with pytest.raises(Unusable) as raised:
        resolve("safe_write", guard, {"file_path": 3, "content": ""})
    assert raised.value.answer["error"] == "invalid arguments: argument file_path should be a string, got an integer"
    assert (raised.value.answer["success"], raised.value.answer["action"]) == (False, "rejected")


def test_a_number_is_an_int_and_one_outside_its_bounds_is_refused(guard):
    assert resolve("scan_trend", guard, {"limit": 3.0})["limit"] == 3
    assert resolve("benchmark", guard, {"iterations": 100})["iterations"] == 100
    for tool, name, value in (("benchmark", "iterations", 500), ("benchmark", "iterations", 0),
                              ("graph_json_visualize", "max_nodes", 5000), ("scan_trend", "limit", 201)):
        with pytest.raises(Unusable):
            resolve(tool, guard, {name: value})


def test_a_path_is_confined_by_its_kind(guard):
    """One reading for every path row (Q6 row c): a backslash is a separator; a data tool's path is confined, a
    verdict tool's is handed to its check as given; blanks are no value where a path has a default (row b)"""
    root = Path(guard.project_path).resolve()
    assert resolve("check_file", guard, {"file_path": "./src\\a.py"})["file_path"] == "./src\\a.py"
    assert resolve("check_dependency", guard, {"source": "src\\a.py", "target": "os"})["source"] == "src/a.py"
    found = resolve("graph_json_cycles", guard, {})["graph_json_path"]
    assert found == ProjectFile(root / ".headrace" / "external-graph.json", ".headrace/external-graph.json")
    assert resolve("graph_json_cycles", guard, {"graph_json_path": "sub\\g.json"})["graph_json_path"] == ProjectFile(
        root / "sub" / "g.json", "sub/g.json")
    for blank in ("", " ", "\t"):
        assert resolve("sync_import", guard, {"graph_json_path": blank})["graph_json_path"] is None
        assert resolve("graph_json_cycles", guard, {"graph_json_path": blank})["graph_json_path"] == found
        assert resolve("scan_project", guard, {"path": blank})["path"] == "."
    assert resolve("scan_project", guard, {"path": "src\\a.py"})["path"] == "src/a.py"


def test_a_data_tool_s_project_file_is_no_directory_and_lies_under_none(guard):
    """Q6 row f: check_dependency.source refuses a directory and a path under a file; target keeps taking them"""
    for value, error in (("src", "path is a directory, not a file: src"), ("src/", "path is a directory, not a file: src"),
                         ("src/a.py/x.py", "invalid path: parent path src/a.py is a file, not a directory")):
        with pytest.raises(Unusable) as raised:
            resolve("check_dependency", guard, {"source": value, "target": "os"})["source"]
        assert raised.value.answer == {"error": error}, value
    arguments = resolve("check_dependency", guard, {"source": "src/a.py", "target": "src"})
    assert arguments.confined("target", "src/") == "src" and arguments.confined("target", "src/a.py/x.py") == "src/a.py/x.py"


@pytest.mark.parametrize("tool, name, value, error", [
    ("check_dependency", "source", "../x.py", {"error": "path is outside the project directory: ../x.py"}),
    ("check_dependency", "source", "a\x00b", {"error": "invalid path: lstat: embedded null character in path"}),
    ("check_dependency", "source", "", {"error": "path is empty"}),
    ("check_dependency", "source", " ", {"error": "path is empty"}),
    ("scan_project", "path", "nosuch", {"error": "path does not exist in the project: nosuch"}),
    ("suggest_refactoring", "path", "src/notes.txt", {"error": "path is not covered by the scan: src/notes.txt"}),
    ("sync_import", "graph_json_path", "../g.json", {
        "success": False, "error": "path is outside the project directory: ../g.json",
        "message": "path is outside the project directory: ../g.json", "nodes_synced": 0, "edges_synced": 0,
        "has_data": False}),
    ("sync_export", "output_path", "out.json", {
        "success": False, "error": "export location must be under .headrace/: out.json",
        "message": "export location must be under .headrace/: out.json", "nodes_synced": 0, "edges_synced": 0}),
])
def test_an_unusable_path_is_refused_in_the_tool_s_failure_form(guard, tool, name, value, error):
    with pytest.raises(Unusable) as raised:
        resolve(tool, guard, {name: value, **({"target": "os"} if tool == "check_dependency" else {})})[name]
    if "\x00" in value:  # the interpreter's words of the reason differ between versions
        assert raised.value.answer["error"].startswith("invalid path: ") and set(raised.value.answer) == set(error)
    else:
        assert raised.value.answer == error


def test_a_path_the_check_answers_is_handed_on_as_given(guard):
    assert resolve("check_new_code", guard, {"file_path": "../x.py", "code": ""})["file_path"] == "../x.py"
    assert resolve("check_file", guard, {"file_path": "../x.py"})["file_path"] == "../x.py"
    assert resolve("check_naming", guard, {"code": "", "file_path": "../x.py"})["file_path"] == "../x.py"
    assert resolve("safe_write", guard, {"file_path": "../x.py", "content": ""})["file_path"] == "../x.py"


def test_a_name_or_path_is_text_with_its_nul_cell_and_confined_on_demand(guard):
    arguments = resolve("check_dependency", guard, {"source": "src/a.py", "target": ""})
    assert arguments["target"] == ""
    with pytest.raises(Unusable) as raised:
        resolve("check_dependency", guard, {"source": "src/a.py", "target": "a\x00"})["target"]
    assert raised.value.answer == {"error": "target contains a NUL character"}
    assert arguments.confined("target", "src\\a.py") == "src/a.py"
    with pytest.raises(Unusable):
        arguments.confined("target", "../b.py")
    assert resolver.relative_path(guard, "../b.py") == (None, "path is outside the project directory: ../b.py")


def test_every_tool_takes_its_arguments_through_the_resolver():
    for name, tool in TOOLS.items():
        assert getattr(type(tool).execute_tool, "__wrapped__", None) is not None, name


def test_the_server_s_argument_error_is_the_resolver_s_sentence():
    assert resolver.argument_error("x") == {"error": "invalid arguments: x"}
    from headrace import mcp_server
    assert "argument_error(problem)" in Path(mcp_server.__file__).read_text(encoding="utf-8")


def test_takes_arguments_answers_an_unusable_value_with_its_refusal(guard):
    assert TOOLS["check_dependency"].execute_tool(guard, {"source": "../x.py", "target": "os"}) == {
        "error": "path is outside the project directory: ../x.py"}
    assert TOOLS["check_file"].execute_tool.__name__ == "execute_tool"


def test_the_sentences_and_the_path_resolution_of_the_tools_are_the_resolver_s():
    """No tool module but the resolver resolves a path in the project or writes the sentence of an unusable value: the
    tools hold no path handling and no error sentence of their own"""
    functions = {"resolve_in_project", "to_project_relpath", "covered_project_relpath", "existing_project_relpath",
                 "listed_slashes", "normalize_path", "error_reason", "validate_arguments"}
    sentences = ("invalid arguments", "invalid path", "path is outside", "must be a string", "must be strings",
                 "unknown action", "export location", "contains a NUL")
    folder = Path(resolver.__file__).parent
    for path in sorted(folder.glob("*.py")):
        if path.name in ("argument_resolver.py", "argument_kinds.py", "argument_rows.py", "base.py"):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        called = {node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                  for node in ast.walk(tree) if isinstance(node, ast.Call)}
        assert not called & functions, (path.name, called & functions)
        texts = [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)]
        assert not [text for text in texts if text.startswith(sentences)], path.name
