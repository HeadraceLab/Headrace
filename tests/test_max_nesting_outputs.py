"""What the outputs show of size.max_nesting (the designer's answer 24; design design-nesting-and-detection section 1,
"What the outputs show", tests 1, 12 and 13; rulings N6 and section 6): without the key no depth is computed and no
output names nesting; with it, thresholds.max_nesting where a limit is in effect (with its sources and by_family), the
text line, rules check --families, the instructions' deviations, explain_violation, generate_rules, the language
table's check "nesting depth"."""
import json
import sys

import pytest

from _size_limits import CLASS, FUNCTION, limit
from headrace import Headrace, cli
from headrace.checkers import duplication

DEEP_PY = ("def deep(x):\n    if x:\n        for i in x:\n            while i:\n                if i:\n"
           "                    return i\n    return 0\n")
DEEP_GO = "package p\n\nfunc f() {\n\tif a {\n\t\tfor b {\n\t\t\tif c {\n\t\t\t\tg()\n\t\t\t}\n\t\t}\n\t}\n}\n"


def _project(tmp_path, rules, files=None):
    (tmp_path / ".headrace").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text("layers: []\nlanguage: [python, go, r]\n" + rules,
                                                     encoding="utf-8")
    for name, text in (files or {"a.py": DEEP_PY, "a.go": DEEP_GO}).items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


def _run(monkeypatch, capsys, root, *argv):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


# ---------- test 1: without the key ----------

def test_without_the_key_no_depth_is_asked_and_no_output_names_nesting(tmp_path, monkeypatch, capsys):
    asked = []
    real = duplication.measured_function_report

    def spy(rel, code, language, nesting=False):
        asked.append(nesting)
        return real(rel, code, language, nesting)

    import headrace.core_skips as core_skips
    monkeypatch.setattr(core_skips, "measured_function_report", spy)
    root = _project(tmp_path, "")
    for argv in (("check", ".", "--format", "json"), ("check", "a.py"), ("check", "a.go", "--format", "json")):
        assert "nesting" not in _run(monkeypatch, capsys, root, *argv)[1].lower()
    assert asked and not any(asked)
    assert "max_nesting" not in Headrace(str(root)).thresholds


def test_without_the_key_python_s_walk_is_not_called(tmp_path, monkeypatch):
    from headrace.checkers import nesting
    called = []
    real = nesting.python_nesting_depth
    monkeypatch.setattr(nesting, "python_nesting_depth", lambda node: called.append(node) or real(node))
    Headrace(str(_project(tmp_path / "off", ""))).check_file("a.py")
    assert called == []
    Headrace(str(_project(tmp_path / "on", "size:\n  max_nesting: 4\n"))).check_file("a.py")
    assert len(called) == 1


def test_with_the_key_the_depth_is_asked_for_the_files_it_applies_to(tmp_path, monkeypatch):
    asked = {}
    real = duplication.measured_function_report

    def spy(rel, code, language, nesting=False):
        asked[rel] = nesting
        return real(rel, code, language, nesting)

    import headrace.core_skips as core_skips
    monkeypatch.setattr(core_skips, "measured_function_report", spy)
    root = _project(tmp_path, "languages:\n  go:\n    size: {max_nesting: 2}\n",
                    {"a.go": DEEP_GO, "R/a.R": "f <- function(x) {\n  x\n}\n"})
    guard = Headrace(str(root))
    guard.check_file("a.go"), guard.check_file("R/a.R")
    assert asked == {"a.go": True, "R/a.R": False}


# ---------- test 12: thresholds ----------

def test_thresholds_hold_the_limit_only_where_one_is_in_effect(tmp_path):
    root = _project(tmp_path, "languages:\n  go:\n    size: {max_nesting: 3}\n")
    guard = Headrace(str(root))
    assert "max_nesting" not in guard.check_file("a.py").thresholds
    go = guard.check_file("a.go").thresholds
    assert go["max_nesting"] == 3 and go["sources"]["max_nesting"] == ".headrace/rules.yaml: languages.go"
    assert list(go)[:4] == ["max_file_lines", "max_function_lines", "max_class_methods", "max_nesting"]
    by_family = guard.directory_thresholds()
    assert "max_nesting" not in by_family and by_family["by_family"]["go"]["max_nesting"] == 3


def test_every_entry_point_reports_the_limit(tmp_path, monkeypatch, capsys):
    from headrace.tools.check_tools import CheckFileTool, CheckNewCodeTool, PreFlightCheckTool
    root = _project(tmp_path, "size:\n  max_nesting: 4\n")
    guard = Headrace(str(root))
    found = [guard.check_file("a.py").thresholds, guard.check_new_code("a.py", DEEP_PY).thresholds]
    for tool in (CheckFileTool(), CheckNewCodeTool(), PreFlightCheckTool()):
        arguments = {"file_path": "a.py"} if isinstance(tool, CheckFileTool) else {"file_path": "a.py", "code": DEEP_PY}
        found.append(tool.execute_tool(guard, arguments)["thresholds"])
    found.append(json.loads(_run(monkeypatch, capsys, root, "check", "a.py", "--format", "json")[1])["thresholds"])
    assert [item["max_nesting"] for item in found] == [4] * len(found)


def test_a_shared_limit_is_in_the_project_thresholds(tmp_path):
    root = _project(tmp_path, "size:\n  max_nesting: 4\n")
    assert Headrace(str(root)).thresholds["max_nesting"] == 4


def test_the_text_line_names_the_limit(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path, "size:\n  max_nesting: 4\n")
    out = _run(monkeypatch, capsys, root, "check", "a.py")[1]
    assert (f"Thresholds: file {limit('python')} lines, function {limit('python', FUNCTION)} lines, class "
            f"{limit('python', CLASS)} methods, nesting 4 levels, range 10 % (") in out


def test_rules_check_families_shows_the_key_for_each_family(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path, "languages:\n  go:\n    size: {max_nesting: 3}\n")
    out = _run(monkeypatch, capsys, root, "rules", "check", "--families")[1]
    assert "info: go: size.max_nesting = 3 (.headrace/rules.yaml: languages.go; the family's own value governs)" in out
    assert "info: python: size.max_nesting = not set (built-in defaults; reach all" in out


def test_the_instructions_name_the_key_and_an_entry(tmp_path):
    from headrace.mcp_server import server_instructions
    root = _project(tmp_path, "size:\n  max_nesting: 4\noverrides:\n  - {pattern: 'a.go', max_nesting: 6}\n")
    text = server_instructions(Headrace(str(root)))
    assert "Changed from the built-in defaults: size.max_nesting 4" in text
    assert "'a.go' (6 levels of nesting per function)" in text
    assert "nesting" not in server_instructions(Headrace(str(_project(tmp_path / "off", ""))))


def test_deviations_list_the_key_when_set(tmp_path):
    from headrace.config_deviations import deviations_key
    root = _project(tmp_path, "size:\n  max_nesting: 4\n")
    found = deviations_key(Headrace(str(root)))
    assert json.dumps(found).count("size.max_nesting") == 1, found
    assert "max_nesting" not in json.dumps(deviations_key(Headrace(str(_project(tmp_path / "off", "")))))


def test_explain_violation_of_size_names_the_limit_and_its_fix():
    from headrace.core_findings_texts import EXPLANATIONS
    size = EXPLANATIONS["size"]
    assert "size.max_nesting, when set, limits" in size["description"]
    assert any("deeper than size.max_nesting" in fix for fix in size["common_fixes"])


def test_generate_rules_keeps_a_value_in_effect(tmp_path):
    root = _project(tmp_path, "size:\n  max_nesting: 4\n")
    assert Headrace(str(root)).generate_rules()["size"]["max_nesting"] == 4
    assert "max_nesting" not in (Headrace(str(_project(tmp_path / "off", ""))).generate_rules().get("size") or {})


# ---------- test 13: the language table ----------

def test_the_language_table_has_the_check_nesting_depth():
    from headrace.language_checks import AST, CELLS, OWN, TREE_SITTER, checks_not_made
    from headrace.languages import LANGUAGE_NAMES
    for language in LANGUAGE_NAMES:
        cell = CELLS[(language, "nesting depth")]
        expected = {"python": AST, "r": OWN}.get(language, TREE_SITTER)
        assert cell.engine == expected and "nesting depth" not in checks_not_made(language)
    assert "braces only" in CELLS[("r", "nesting depth")].remark


@pytest.mark.parametrize("document", ["docs/GUIDE.md", "CONFIG.md"])
def test_the_documents_name_the_check(document):
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / document).read_text(encoding="utf-8")
    assert "nesting depth" in text and ("size.max_nesting" in text or "`max_nesting`" in text)
