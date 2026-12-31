"""The designer's answers to Q6 of 2026-11-24 (rows a to f), held for every row of the table of tool arguments
(headrace.tools.argument_rows), as the lead ruled them on 2026-11-25 (design-tools-by-kind):

- row a: an unusable path is answered by the kind of the tool: a verdict tool (check_new_code, check_file,
  pre_flight_check, enforcement_check, safe_write) in its own result, a data tool with a tool error; a language name
  (check_naming.file_path) is never refused;
- rows d and e: in a direct call (Tool.execute, not through the server), every tool validates its arguments as the
  server does and answers a wrong one with the server's sentence, in the tool's own failure form; a number outside its
  bounds is refused everywhere, never brought within them."""
import sys
import json

import pytest

from conformance import tool_arguments as listed
from conformance.tool_calls import TOOLS, call
from headrace import Headrace
from headrace.tools.argument_resolver import refusal
from headrace.tools.argument_rows import BY_TOOL, ROWS

# The four tools whose file_path is handed to the check as written
CHECK_TOOLS = ("check_new_code", "pre_flight_check", "check_naming", "enforcement_check")


@pytest.fixture(scope="module")
def trial(tmp_path_factory):
    """The trial project of the conformance list and a file outside it (absolute path)"""
    base = tmp_path_factory.mktemp("one-answer")
    for rel, text in listed.PROJECT.items():
        path = base / "project" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    outside = base / "outside" / "x.py"
    outside.parent.mkdir()
    outside.write_text("x = 1\n", encoding="utf-8")
    return Headrace(str(base / "project")), str(outside)


def _required(tool: str, but: str = "") -> dict:
    return {row.name: listed.good(tool, row.name) for row in BY_TOOL[tool] if row.required and row.name != but}


def _served(guard, tool: str, args: dict) -> dict:
    response = call(guard, tool, args)[0]
    return {"isError": response["result"]["isError"], "answer": json.loads(response["result"]["content"][0]["text"])}


# ---------- Row a: what is handed to the check ----------

_CHECKS = {"check_new_code": ("headrace.guard_checks._HeadraceChecks", "check_new_code", 0),
           "pre_flight_check": ("headrace.guard_checks._HeadraceChecks", "check_new_code", 0),
           "check_naming": ("headrace.guard_checks._HeadraceChecks", "check_naming", 1),
           "enforcement_check": ("headrace.enforcement.EnforcementLayer", "check_before_write", 0)}


@pytest.mark.parametrize("tool", CHECK_TOOLS)
@pytest.mark.parametrize("value", ("./src/app/../app/a.py", "src\\app\\a.py", "./src/"))
def test_a_usable_path_and_a_directory_are_handed_to_the_check_as_given(tool, value, trial, monkeypatch):
    """The check reads the path itself: the tool hands it on as written; a directory keeps the check's path
    violation (row f: left as it is)"""
    import importlib
    where, method, position = _CHECKS[tool]
    module, owner = where.rsplit(".", 1)
    cls = getattr(importlib.import_module(module), owner)
    original, seen = getattr(cls, method), []

    def recorded(self, *args):
        seen.append(args[position])
        return original(self, *args)
    monkeypatch.setattr(cls, method, recorded)
    found = _served(trial[0], tool, {**_required(tool), "file_path": value})
    assert seen and set(seen) == {value} and found["isError"] is False, (seen, found)
    if value.endswith("/") and tool != "check_naming":
        assert [(v["type"], v["message"]) for v in found["answer"]["violations"]] == [
            ("path", "path is a directory, not a file: src")]


# ---------- Row a by kind: the further unusable paths (review finding F4 of the stopped branch) ----------

_FURTHER = (" ", "..", "../", "src/link_out/x.py", "src/link_out", "src/loop.py", listed.OVER_LONG_PATH)
# The three in-band tools of main, whose answer stays (check_naming's path is a language name now)
IN_BAND = ("check_new_code", "pre_flight_check", "enforcement_check")


@pytest.fixture(scope="module")
def linked(tmp_path_factory):
    """The trial project with a symlink to a directory outside it and a symlink loop"""
    if sys.platform == "win32":
        pytest.skip("symbolic links")
    import os
    base = tmp_path_factory.mktemp("linked")
    for rel, text in listed.PROJECT.items():
        (base / "project" / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / "project" / rel).write_text(text, encoding="utf-8")
    (base / "outside").mkdir()
    (base / "outside" / "x.py").write_text("x = 1\n", encoding="utf-8")
    os.symlink(base / "outside", base / "project" / "src" / "link_out")
    os.symlink(base / "project" / "src" / "loop.py", base / "project" / "src" / "loop.py")
    return Headrace(str(base / "project"))


def _path_findings(answer: dict) -> list:
    return [(v["type"], v["message"]) for v in answer.get("violations") or []]


@pytest.mark.skipif(__import__("os").name == "nt", reason="symlinks")
@pytest.mark.parametrize("tool", IN_BAND)
@pytest.mark.parametrize("value", _FURTHER, ids=lambda value: repr(value[:20]))
def test_the_in_band_tools_keep_their_answer_for_the_further_unusable_paths(tool, value, linked):
    """A verdict tool answers in its result: one error-level path violation, risk 100, isError false"""
    found = _served(linked, tool, {**_required(tool), "file_path": value})
    assert found["isError"] is False and found["answer"]["risk_score"] == 100, found
    assert [kind for kind, _ in _path_findings(found["answer"])] == ["path"], found


@pytest.mark.skipif(__import__("os").name == "nt", reason="symlinks")
@pytest.mark.parametrize("value", _FURTHER + ("../outside/x.py", "src/a\x00b.py", "src/" + "x" * 300 + ".py", ""),
                         ids=lambda value: repr(value[:20]))
def test_check_file_answers_an_unusable_path_with_the_result_the_api_gives(value, linked):
    """Q6 row a: check_file is a verdict tool; it answers in its result what Headrace.check_file answers (risk 100,
    isError false, the path or file violation of the API), through the server and in a direct call"""
    expected = [(v.type, v.message) for v in linked.check_file(value).violations]
    found = _served(linked, "check_file", {"file_path": value})
    assert found["isError"] is False and found["answer"]["go_ahead"] is False, found
    assert found["answer"]["risk_score"] == 100 and _path_findings(found["answer"]) == expected, found
    direct = TOOLS["check_file"].execute(linked, {"file_path": value})
    assert direct["risk_score"] == 100 and _path_findings(direct) == expected, direct


def test_check_file_reads_a_backslash_as_a_separator(trial):
    """Q6 row c reaches the tool arguments only (ruling 4): src\\app\\a.py names src/app/a.py"""
    found = _served(trial[0], "check_file", {"file_path": "src\\app\\a.py"})
    assert found["isError"] is False and found["answer"]["file"] == "src/app/a.py", found


@pytest.mark.parametrize("tool", ("scan_project", "suggest_refactoring", "visualize_dependencies", "dependency_report"))
@pytest.mark.parametrize("blank", ("", " ", "\t"))
def test_an_empty_or_blank_directory_means_the_whole_project(tool, blank, trial):
    """Q6 row b: an empty string, and a string of blanks, is the default "." of the four directory arguments"""
    assert _served(trial[0], tool, {"path": blank}) == _served(trial[0], tool, {})


_DATA_FILES = (("graph_json_visualize", "graph_json_path"), ("graph_json_cycles", "graph_json_path"),
               ("graph_json_edge_types", "graph_json_path"), ("sync_import", "graph_json_path"),
               ("sync_export", "output_path"))


@pytest.mark.parametrize("tool,name", _DATA_FILES)
@pytest.mark.parametrize("blank", ("", " ", "\t"))
def test_an_empty_or_blank_data_file_is_its_default(tool, name, blank, tmp_path):
    """Q6 row b: an empty string, and a string of blanks, is the default of the five data-file arguments"""
    answers = []
    for folder, args in (("a", {name: blank}), ("b", {})):
        guard = _project(tmp_path / folder)
        answers.append(json.dumps(_served(guard, tool, args)).replace(str(tmp_path / folder), "<p>"))
    assert answers[0] == answers[1]


def _project(root):
    for rel, text in listed.PROJECT.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return Headrace(str(root))


@pytest.mark.parametrize("tool,name", _DATA_FILES)
def test_a_backslash_in_a_data_file_is_a_separator(tool, name, tmp_path):
    """Q6 row c: sub\\g.json names sub/g.json, as every path argument reads it"""
    answers = []
    for folder, value in (("a", "sub\\g.json"), ("b", "sub/g.json")):
        guard = _project(tmp_path / folder)
        (tmp_path / folder / "sub").mkdir()
        (tmp_path / folder / "sub" / "g.json").write_text(listed.PROJECT["g.json"], encoding="utf-8")
        if tool == "sync_export":
            value = value.replace("sub", ".headrace")
        answers.append(json.dumps(_served(guard, tool, {name: value})).replace(str(tmp_path / folder), "<p>"))
    assert answers[0] == answers[1] and '"isError": false' in answers[0], answers


@pytest.mark.parametrize("value,error", [("src", "path is a directory, not a file: src"),
                                         ("src/app/a.py/x.py",
                                          "invalid path: parent path src/app/a.py is a file, not a directory")])
def test_check_dependency_refuses_a_directory_and_a_path_under_a_file_as_source(value, error, trial):
    """Q6 row f: a data tool's project file names a file; target, a name or a path, keeps taking both"""
    assert _served(trial[0], "check_dependency", {"source": value, "target": "os"}) == {
        "isError": True, "answer": {"error": error}}
    found = _served(trial[0], "check_dependency", {"source": "src/app/a.py", "target": value})
    assert found["isError"] is False and found["answer"]["target_layer"] == "unknown", found


# ---------- Rows d and e: a direct call answers as the server ----------

def _bad_calls():
    """(tool, arguments) for every case the server's validation refuses: each row's cases the schema rules out, and
    an unknown argument for each tool"""
    found = []
    for row in ROWS:
        for case in row.cases:
            if row.answer(case).form == listed.ARGUMENT_ERROR:
                args = {**_required(row.tool), row.name: listed.good(row.tool, row.name)}
                if case == listed.MISSING:
                    del args[row.name]
                else:
                    args[row.name] = listed.unusable(row, case, "/nowhere/x.py")
                found.append(pytest.param(row.tool, args, id=f"{row.key}-{case}"))
    for tool in listed.TOOL_NAMES:
        found.append(pytest.param(tool, {**_required(tool), "zz_unknown": 1}, id=f"{tool}-unknown"))
    # The values of A-6e the designer named, and a value of each other type
    for value in (0, -1, 1001, 1.5, True, None, "5"):
        found.append(pytest.param("scan_trend", {"limit": value}, id=f"scan_trend.limit={value!r}"))
    for tool, name, value in (("benchmark", "iterations", 0), ("benchmark", "iterations", 101),
                              ("graph_json_visualize", "max_nodes", 0), ("graph_json_visualize", "max_nodes", 1001),
                              ("check_dependency", "source", 3), ("safe_write", "file_path", 3),
                              ("sync_export", "output_path", 3), ("sync_import", "graph_json_path", 3),
                              ("enforcement_config", "action", "update"), ("generate_rules", "template", "zz")):
        found.append(pytest.param(tool, {**_required(tool, name), name: value}, id=f"{tool}.{name}={value!r}"))
    return found


@pytest.mark.parametrize("tool,args", _bad_calls())
def test_a_direct_call_with_a_wrong_argument_answers_as_the_server(tool, args, trial):
    served = _served(trial[0], tool, args)
    assert served["isError"] is True and served["answer"]["error"].startswith("invalid arguments: "), served
    direct = TOOLS[tool].execute(trial[0], dict(args))  # raises nothing
    assert direct == refusal(tool, served["answer"]["error"]), direct


def test_the_server_refuses_a_number_out_of_bounds_for_every_bounded_row(trial):
    """A-6e through the server: each number row states a lower bound, and a value beyond either bound is refused"""
    numbers = [row for row in ROWS if row.kind == listed.NUMBER]
    assert numbers and all(row.minimum is not None for row in numbers)
    for row in numbers:
        for bound, case in ((row.minimum, listed.BELOW), (row.maximum, listed.ABOVE)):
            if bound is None:
                continue
            value = bound - 1 if case == listed.BELOW else bound + 1
            found = _served(trial[0], row.tool, {**_required(row.tool), row.name: value})
            assert found["isError"] is True and "invalid arguments: " in found["answer"]["error"], (row.key, found)


def test_a_direct_call_within_the_bounds_gets_the_value_as_given(trial):
    """No number is brought within its bounds any more: the bound itself is taken"""
    found = TOOLS["benchmark"].execute(trial[0], {"iterations": 1})
    assert {r["iterations"] for r in found["results"]} == {1}


@pytest.mark.parametrize("tool", listed.TOOL_NAMES)
def test_a_mapping_that_is_no_dict_is_answered_as_before(tool, trial):
    """A mapping that is not a dict (review finding F1): the four tools that refuse arguments that are no object answer
    it with the server's argument error, as on main (the server refuses it as well); the others take the mapping, its
    content validated as the server validates a dict"""
    from types import MappingProxyType
    from headrace.tools.argument_rows import TOOL_BY_NAME
    found = TOOLS[tool].execute(trial[0], MappingProxyType(_required(tool)))
    if TOOL_BY_NAME[tool].refuses_no_mapping:
        assert found == {"error": "invalid arguments: argument arguments should be an object, got mappingproxy"}
    else:
        assert not str(found.get("error", "")).startswith("invalid arguments: "), found
        unknown = TOOLS[tool].execute(trial[0], MappingProxyType({**_required(tool), "zz_unknown": 1}))
        assert unknown["error"].startswith("invalid arguments: unknown argument: zz_unknown"), unknown
