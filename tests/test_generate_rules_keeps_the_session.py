"""AZL-25: generate_rules leaves the rules of the session as they are.

The rules it returns are built from the naming and size rules in effect. They were the configuration manager's
own mappings, so what generate_rules wrote into its result (a template's naming styles, the proposed
naming.override_bases) stayed in the session: the later generate_rules of the same Headrace object or MCP session
returned it, and a check or rules_for first made after the call, for a file of another language than the
project's, followed it."""
import copy

import pytest

from headrace.guard import Headrace
from headrace.rule_ui import RuleUI
from headrace.tools.refactor_tools import GenerateRulesTool

RULES = "naming:\n  classes: PascalCase\nsize:\n  max_file_lines: 400\n"
TEMPLATES = [item.name for item in RuleUI.TEMPLATES]


def _project(root, rules=None, files=None):
    (root / "app").mkdir(parents=True)
    (root / "pyproject.toml").write_text("[project]\nname = 'x'\n", encoding="utf-8")
    for name, text in (files or {"app/core.py": "def add_two(a, b):\n    return a + b\n"}).items():
        (root / name).write_text(text, encoding="utf-8")
    if rules is not None:
        (root / ".headrace").mkdir()
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


def _unmarked(root, rules=None):
    """A directory without a marker or a source file (with the rules file, when given, naming no language): nothing
    decides the primary, so a language's standard template is written over the shared rules (the lead's ruling Q35 c)"""
    root.mkdir(parents=True)
    if rules is not None:
        (root / ".headrace").mkdir()
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


def _session_rules(guard):
    """The rules the session holds, as a check reads them: a deep copy of the manager's configuration"""
    return copy.deepcopy(guard._config_manager.config)


@pytest.mark.parametrize("rules", [None, RULES], ids=["no rules file", "a rules file"])
def test_a_template_s_naming_does_not_stay_for_the_next_call(tmp_path, rules):
    guard = Headrace(str(_unmarked(tmp_path / "p", rules)))
    first = guard.generate_rules()
    with_template = guard.generate_rules(template="javascript_standard")
    assert with_template["naming"]["functions"] == "camelCase"  # the template decides a key nothing else did
    assert guard.generate_rules() == first
    assert guard.generate_rules(layers_from="names") == guard.generate_rules(layers_from="names")
    assert Headrace(str(tmp_path / "p")).generate_rules() == first  # as a fresh object gives it


@pytest.mark.parametrize("template", TEMPLATES)
@pytest.mark.parametrize("rules", [None, RULES], ids=["no rules file", "a rules file"])
def test_no_template_changes_the_rules_the_session_holds(tmp_path, template, rules):
    """In the Python project a language's standard template of another family is refused (the ruling Q35), and the
    refusal leaves the session as it was too; in the unmarked directory every template is written"""
    from headrace.rule_ui import template_family
    for root in (_project(tmp_path / "p", rules), _unmarked(tmp_path / "u", rules)):
        guard = Headrace(str(root))
        before = _session_rules(guard)
        try:
            guard.generate_rules(template=template)
        except ValueError:
            assert root.name == "p" and template_family(template) not in (None, "python")
        assert _session_rules(guard) == before


def test_the_proposed_override_bases_do_not_stay_and_the_note_comes_each_time(tmp_path):
    files = {"app/window.py": "from PyQt6.QtWidgets import QWidget\n\n\nclass Window(QWidget):\n    pass\n"}
    guard = Headrace(str(_project(tmp_path / "p", files=files)))
    before = _session_rules(guard)
    first = guard.generate_rules()
    assert first["naming"]["override_bases"] == ["Q[A-Z]*"]
    assert any("override_bases" in note for note in first["notes"])
    assert "override_bases" not in guard._config_manager.get_naming_config()
    assert _session_rules(guard) == before
    assert guard.generate_rules() == first  # the second call proposes it again, with its note


def test_a_caller_that_edits_the_result_does_not_edit_the_session(tmp_path):
    guard = Headrace(str(_project(tmp_path / "p", RULES)))
    before = _session_rules(guard)
    rules = guard.generate_rules()
    rules["naming"]["classes"] = "snake_case"
    rules["size"]["max_file_lines"] = 1
    assert _session_rules(guard) == before
    assert guard.generate_rules()["size"]["max_file_lines"] == 400
    inferred = guard._config_manager.infer_naming()
    inferred["functions"] = "camelCase"
    assert _session_rules(guard) == before


def test_a_list_of_the_result_is_the_caller_s_own_too(tmp_path):
    guard = Headrace(str(_project(tmp_path / "p", "naming:\n  ignore: ['tmp_*']\n")))
    before = _session_rules(guard)
    rules = guard.generate_rules()
    assert rules["naming"]["ignore"] == ["tmp_*"]
    rules["naming"]["ignore"].append("x_*")
    assert _session_rules(guard) == before
    assert guard.generate_rules()["naming"]["ignore"] == ["tmp_*"]


def test_the_tool_of_one_session_answers_the_same_after_a_template(tmp_path):
    guard = Headrace(str(_project(tmp_path / "p")))
    tool = GenerateRulesTool()
    first = tool.execute(guard, {})
    tool.execute(guard, {"template": "python_standard"})
    assert tool.execute(guard, {}) == first
    assert tool.execute(guard, {"layers_from": "names"}) == GenerateRulesTool().execute(Headrace(str(tmp_path / "p")),
                                                                                         {"layers_from": "names"})


# -- what a leak reached: checks and rules_for made for the first time after the call (review of AZL-25) -------------

TS = ("export function make_thing(a: number): number { return a; }\n"
      "export function makeOther(a: number): number { return a; }\n")
PYQT = "from PyQt6.QtWidgets import QWidget\n\n\nclass Window(QWidget):\n    def paintEvent(self, e):\n        pass\n"


def _js_project(root, files=None):
    (root / "src").mkdir(parents=True)
    (root / "package.json").write_text('{"name": "x"}\n', encoding="utf-8")
    (root / "src" / "main.js").write_text("export function fooBar() { return 1; }\n", encoding="utf-8")
    for name, text in (files or {}).items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


def _found(result):
    violations = result.violations if hasattr(result, "violations") else result
    return sorted((str(v.type), v.message) for v in violations)


CHECKS = {
    "check_new_code": lambda guard, path, code: _found(guard.check_new_code(path, code)),
    "check_file": lambda guard, path, code: _found(guard.check_file(path)),
    "check_naming": lambda guard, path, code: _found(guard.check_naming(code, path)),
    "rules_for": lambda guard, path, code: copy.deepcopy(guard.rules_for(path).rules.get("naming")),
}


@pytest.mark.parametrize("check", sorted(CHECKS))
@pytest.mark.parametrize("template", ["strict", "javascript_standard", None])
def test_a_check_first_made_after_the_call_is_the_check_of_a_fresh_session(tmp_path, check, template):
    """A TypeScript file in a JavaScript project: its checker and its rules are built at the first check (the project's
    own standard template: python_standard is refused here since the ruling Q35)"""
    root = _js_project(tmp_path / "p", {"src/util/helper.ts": TS})
    expected = CHECKS[check](Headrace(str(root)), "src/util/helper.ts", TS)
    guard = Headrace(str(root))
    guard.generate_rules(template=template)
    assert CHECKS[check](guard, "src/util/helper.ts", TS) == expected


@pytest.mark.parametrize("check", ["check_new_code", "check_file", "check_naming"])
def test_a_proposed_override_bases_does_not_reach_a_later_check(tmp_path, check):
    """A PyQt file in a JavaScript project: generate_rules proposes override_bases, and the session's checks still
    name-check the methods of a Qt subclass, since the rules in effect do not hold the pattern"""
    root = _js_project(tmp_path / "p", {"tools/window.py": PYQT})
    expected = CHECKS[check](Headrace(str(root)), "tools/window.py", PYQT)
    assert any("paintEvent" in message for _, message in expected)
    guard = Headrace(str(root))
    assert guard.generate_rules()["naming"]["override_bases"] == ["Q[A-Z]*"]
    assert CHECKS[check](guard, "tools/window.py", PYQT) == expected


def test_rules_for_language_is_that_of_a_fresh_session_after_a_template(tmp_path):
    root = _unmarked(tmp_path / "p")
    expected = copy.deepcopy(Headrace(str(root)).rules_for_language("python"))
    guard = Headrace(str(root))
    guard.generate_rules(template="javascript_standard")
    assert guard.rules_for_language("python") == expected


def test_a_nested_value_of_the_size_rules_is_the_caller_s_own(tmp_path):
    rules = "size:\n  max_file_lines: 400\n  overrides:\n    - pattern: 'gen/**'\n      max_file_lines: 900\n"
    guard = Headrace(str(_project(tmp_path / "p", rules)))
    before = _session_rules(guard)
    result = guard.generate_rules()
    assert result["size"]["overrides"][0]["max_file_lines"] == 900
    result["size"]["overrides"][0]["max_file_lines"] = 1
    result["size"]["overrides"].append({"pattern": "x/**", "max_file_lines": 2})
    assert _session_rules(guard) == before
    assert guard.generate_rules()["size"]["overrides"] == [{"pattern": "gen/**", "max_file_lines": 900}]


CPP = {"CMakeLists.txt": "cmake_minimum_required(VERSION 3.20)\nproject(lib CXX)\nadd_library(lib src/calc.cpp)\n",
       "src/calc.cpp": "int add_two(int a, int b) {\n    return a + b;\n}\n"}
R_FILES = {"DESCRIPTION": "Package: x\nVersion: 0.1.0\n", "R/calc.R": "add_two <- function(a, b) {\n  a + b\n}\n"}
SEVERAL = {"pyproject.toml": "[project]\nname = 'x'\n", "app/core.py": "def add_two(a, b):\n    return a + b\n",
           "lib/CMakeLists.txt": CPP["CMakeLists.txt"], "lib/src/calc.cpp": CPP["src/calc.cpp"],
           "web/package.json": '{"name": "w"}\n', "web/src/main.js": "export function fooBar() { return 1; }\n"}
PROJECTS = {"cpp": CPP, "r": R_FILES, "several families": SEVERAL}
OTHER_RULES = "naming:\n  ignore: ['tmp_*']\n  functions: snake_case\n"


def _files_project(root, files, rules=None):
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    if rules is not None:
        (root / ".headrace").mkdir(exist_ok=True)
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


@pytest.mark.parametrize("kind", sorted(PROJECTS))
@pytest.mark.parametrize("rules", [None, OTHER_RULES], ids=["no rules file", "a rules file"])
def test_the_session_of_a_project_of_another_language_keeps_its_rules(tmp_path, kind, rules):
    """C++ and R infer styles of their own and several families go through the family rules: the same holds there"""
    root = _files_project(tmp_path / "p", PROJECTS[kind], rules)
    guard = Headrace(str(root))
    before = _session_rules(guard)
    first = guard.generate_rules()
    for template in TEMPLATES:
        try:
            guard.generate_rules(template=template)
        except ValueError:  # a language's template whose family is none of the project's (several families)
            pass
        assert _session_rules(guard) == before, template
    again = guard.generate_rules()
    if "ignore" in again["naming"]:
        again["naming"]["ignore"].append("y_*")
    assert _session_rules(guard) == before
    assert guard.generate_rules() == first
