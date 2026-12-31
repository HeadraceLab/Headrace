"""naming.override_bases: the methods of a class with a base the user lists are not name-checked (design A9 of
2026-11-13, option 1, rulings 1-14; A9.15 and A9.16 of the lead).

A Python method (a function defined directly in a class body) whose class has a base written on the class that
matches a pattern of naming.override_bases (by its written dotted name, its last segment, or the module path the
file's imports give it) takes its name from the base's API, so it is not checked; every other name keeps today's
behaviour, and without the key every result equals the one before.
"""
import pytest

from headrace.config_normalize import _ConfigNormalize
from headrace.cli_rules import lint_rules

from _naming_override_bases import _config_md


def _lint(tmp_path, text):
    (tmp_path / ".headrace").mkdir(exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")
    (tmp_path / "app.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    return [(f["level"], f["message"]) for f in lint_rules(tmp_path)]


# ---------- ruling 1: the value is normalized as naming.ignore is ----------

@pytest.mark.parametrize("value, kept, warnings", [
    ("Q[A-Z]*", "Q[A-Z]*", []),
    (["Q[A-Z]*", "twisted.*"], ["Q[A-Z]*", "twisted.*"], []),
    (["Q[A-Z]*", 3, None], ["Q[A-Z]*"], ["non-string items in naming.override_bases ignored"]),
    (7, None, ["naming.override_bases should be a string or a list of strings, ignored"]),
    ({"a": 1}, None, ["naming.override_bases should be a string or a list of strings, ignored"]),
])
def test_the_value_is_normalized_as_naming_ignore(value, kept, warnings):
    seen = []
    result = _ConfigNormalize._normalize_naming({"override_bases": value}, seen.append)
    assert result.get("override_bases") == kept
    assert ("override_bases" in result) is (kept is not None)
    assert seen == warnings


def test_null_counts_as_not_written():
    seen = []
    assert _ConfigNormalize._normalize_naming({"override_bases": None}, seen.append) == {}
    assert seen == []


def test_rules_check_reports_a_value_of_the_wrong_type(tmp_path):
    findings = _lint(tmp_path, "naming:\n  override_bases: 5\n")
    assert ("error", "rules file .headrace/rules.yaml: naming.override_bases should be a string or a list of strings, "
                     "ignored") in findings


# ---------- ruling 2: rules check knows the key ----------

def test_rules_check_knows_the_key(tmp_path):
    findings = _lint(tmp_path, "naming:\n  override_bases: ['Q[A-Z]*', 'twisted.*']\n")
    assert not [message for level, message in findings if level in ("warning", "error")]


# ---------- ruling 3: rules check lints the patterns ----------

@pytest.mark.parametrize("value, message", [
    ("''", "naming.override_bases has an empty pattern, which matches no base class"),
    ("['Q[A-Z]*', '  ']", "naming.override_bases has an empty pattern, which matches no base class"),
    ("['qt/QWidget']", "naming.override_bases pattern 'qt/QWidget' contains '/' and never matches a base class"),
    ("'a/*'", "naming.override_bases pattern 'a/*' contains '/' and never matches a base class"),
])
def test_rules_check_lints_the_patterns(tmp_path, value, message):
    findings = _lint(tmp_path, f"naming:\n  override_bases: {value}\n")
    assert [m for level, m in findings if level == "warning"] == [message]


# ---------- the check (rulings 5 to 10) ----------

def _names(code: str, bases=None, path: str = "pkg/widget.py", kind: str = "function") -> list:
    from headrace.checkers.naming import NamingChecker
    config = {} if bases is None else {"override_bases": bases}
    return sorted(v.message.split("'")[1] for v in NamingChecker(config, "python").check(code, path)
                  if v.type == "naming" and v.message.startswith(f"{kind} name"))


QT = ("from PyQt6.QtWidgets import QWidget\n\n\n"
      "class Widget(QWidget):\n"
      "    def paintEvent(self, event):\n        return None\n\n"
      "    def sizeHint(self):\n        return None\n")


def test_without_the_key_a_qt_override_is_reported():
    assert _names(QT) == ["paintEvent", "sizeHint"]


def test_a_matching_base_lets_the_methods_through():
    assert _names(QT, ["Q[A-Z]*"]) == []
    assert _names(QT, "Q[A-Z]*") == []


def test_a_pattern_that_matches_no_base_changes_nothing():
    assert _names(QT, ["twisted.*"]) == ["paintEvent", "sizeHint"]
    assert _names(QT, []) == ["paintEvent", "sizeHint"]


# ruling 5: only function findings change

def test_class_and_constant_names_stay_checked():
    code = ("from PyQt6.QtWidgets import QWidget\n\n"
            "bad_Constant: int = 3\n\n\n"
            "class bad_widget(QWidget):\n"
            "    def paintEvent(self, event):\n        return None\n")
    assert _names(code, ["Q[A-Z]*"]) == []
    assert _names(code, ["Q[A-Z]*"], kind="class") == ["bad_widget"]
    assert _names(code, ["Q[A-Z]*"], kind="constant") == _names(code, kind="constant") == ["bad_Constant"]


# ruling 6: only methods, as D6 defines them

def test_only_functions_directly_in_the_class_body_are_let_through():
    code = ("import sys\nfrom PyQt6.QtWidgets import QWidget\n\n\n"
            "def moduleLevel():\n    return None\n\n\n"
            "class Widget(QWidget):\n"
            "    def paintEvent(self, event):\n"
            "        def nestedHelper():\n            return None\n"
            "        return nestedHelper\n\n"
            "    if sys.platform == 'win32':\n"
            "        def nativeEvent(self, kind, message):\n            return None\n\n"
            "    try:\n"
            "        def tryEvent(self):\n            return None\n"
            "    except ImportError:\n"
            "        pass\n\n"
            "    async def asyncEvent(self):\n        return None\n")
    assert _names(code, ["Q[A-Z]*"]) == ["moduleLevel", "nativeEvent", "nestedHelper", "tryEvent"]


# ruling 7: the positional bases; Base[T] is Base; a call or another expression matches nothing

@pytest.mark.parametrize("bases, reported", [
    ("QWidget", []),
    ("QWidget, metaclass=Meta", []),
    ("object, metaclass=QMeta", ["paintEvent"]),
    ("QList[int]", []),
    ("QtWidgets.QWidget[int]", []),
    ("with_metaclass(Meta, QWidget)", ["paintEvent"]),
    ("make()", ["paintEvent"]),
    ("*Q_BASES", ["paintEvent"]),
])
def test_the_positional_bases_count(bases, reported):
    code = f"class Widget({bases}):\n    def paintEvent(self, event):\n        return None\n"
    assert _names(code, ["Q[A-Z]*"]) == reported


# ruling 8: the candidates of a base

@pytest.mark.parametrize("imports, base, pattern, reported", [
    # the written text and its last segment
    ("", "QtWidgets.QWidget", "QtWidgets.QWidget", []),
    ("", "QtWidgets.QWidget", "QWidget", []),
    ("", "QtWidgets.QWidget", "QtWidgets.*", []),
    ("", "a.b.Resource", "b.*", ["render_get"]),
    # from m import a -> m.a.b.C
    ("from twisted.web import resource\n", "resource.Resource", "twisted.web.resource.Resource", []),
    ("from twisted.web import resource\n", "resource.Resource", "twisted.*", []),
    # import x.y as a -> x.y.b.C
    ("import twisted.web.resource as r\n", "r.Resource", "twisted.web.resource.Resource", []),
    ("import twisted.web as w\n", "w.resource.Resource", "twisted.web.resource.Resource", []),
    # import a -> a.b.C (import a.b binds a)
    ("import twisted\n", "twisted.web.resource.Resource", "twisted.*", []),
    # import a.b binds a to a, not to a.b (rework R2-5): twisted.Foo is not twisted.web.Foo
    ("import twisted.web\n", "twisted.Foo", "twisted.web.*", ["render_get"]),
    ("import twisted.internet.protocol\n", "twisted.internet.protocol.Protocol", "twisted.*", []),
    # from m import C -> m.C
    ("from twisted.internet.protocol import Factory\n", "Factory", "twisted.*", []),
    ("from twisted.internet.protocol import Factory as F\n", "F", "twisted.internet.protocol.Factory", []),
    # a relative import gives no resolved form
    ("from .compat import Factory\n", "Factory", "*compat*", ["render_get"]),
    ("from . import resource\n", "resource.Resource", "*.resource.Resource", ["render_get"]),
    # the last binding in the file wins
    ("from twisted.web import resource\nfrom mylib import resource\n", "resource.Resource", "twisted.*",
     ["render_get"]),
    ("from mylib import resource\nfrom twisted.web import resource\n", "resource.Resource", "twisted.*", []),
    ("from twisted.web import resource\nfrom . import resource\n", "resource.Resource", "twisted.*", ["render_get"]),
    # a star import binds no name
    ("from twisted.web.resource import *\n", "Resource", "twisted.*", ["render_get"]),
    # an unbound first segment gives only the written text and the last segment
    ("", "Resource", "twisted.*", ["render_get"]),
])
def test_the_candidates_of_a_base(imports, base, pattern, reported):
    code = f"{imports}\n\nclass Page({base}):\n    def render_get(self, request):\n        return None\n"
    code = code.replace("def render_get", "def renderGet")
    assert _names(code, [pattern]) == [name.replace("render_get", "renderGet") for name in reported]


def test_an_import_inside_a_function_binds_the_name_too():
    code = ("def load():\n    from twisted.internet.protocol import Protocol\n    return Protocol\n\n\n"
            "class Echo(Protocol):\n    def dataReceived(self, data):\n        return None\n")
    assert _names(code, ["twisted.*"]) == []


# ruling 9: case-sensitive fnmatch; any pattern, any candidate, one base suffices

def test_the_match_is_case_sensitive():
    assert _names(QT, ["q[a-z]*"]) == ["paintEvent", "sizeHint"]
    assert _names(QT, ["QWIDGET"]) == ["paintEvent", "sizeHint"]


def test_one_matching_base_suffices():
    code = ("from PyQt6.QtCore import QObject\n\n\nclass Mixin:\n    pass\n\n\n"
            "class Worker(Mixin, QObject):\n    def timerEvent(self, event):\n        return None\n")
    assert _names(code, ["twisted.*", "Q[A-Z]*"]) == []
    assert _names(code, ["twisted.*"]) == ["timerEvent"]


# ruling 10: only the bases written on the class itself

def test_a_class_deriving_from_a_covered_class_is_not_covered():
    code = ("from PyQt6.QtWidgets import QWidget\n\n\n"
            "class Base(QWidget):\n    def paintEvent(self, event):\n        return None\n\n\n"
            "class Derived(Base):\n    def paintEvent(self, event):\n        return None\n")
    from headrace.checkers.naming import NamingChecker
    checker = NamingChecker({"override_bases": ["Q[A-Z]*"]}, "python")
    assert [v.line for v in checker.check(code, "pkg/widget.py") if v.type == "naming"] == [10]  # Derived's
    assert _names(code, ["Q[A-Z]*", "Base"]) == []


def test_the_hooks_d6_names_and_the_ignore_list_keep_their_behaviour():
    code = ("class Plain:\n"
            "    def handleError(self, record):\n        return None\n\n"
            "    def setUpThing(self):\n        return None\n\n"
            "    def otherName(self):\n        return None\n\n\n"
            "def handleError():\n    return None\n")
    assert _names(code, ["Q[A-Z]*"]) == _names(code) == ["handleError", "otherName"]
    from headrace.checkers.naming import NamingChecker
    checker = NamingChecker({"override_bases": ["Q[A-Z]*"], "ignore": ["otherName"]}, "python")
    assert [v.message.split("'")[1] for v in checker.check(code, "pkg/x.py") if v.type == "naming"] == ["handleError"]


# ---------- ruling 4: only Python files read the key; it carries over to them as naming.ignore does ----------

def test_the_key_carries_over_to_python_files_of_a_non_python_project(tmp_path):
    from headrace.core import CoreChecker
    config = {"naming": {"functions": "kebab-case", "ignore": ["legacy_*"], "override_bases": ["Q[A-Z]*"]}}
    naming = CoreChecker(tmp_path, "typescript", config, gitignore=None)._checkers_for("python")[0]
    assert naming.config.get("functions") != "kebab-case" and naming.ignore == ["legacy_*"]
    assert naming.override_bases == ["Q[A-Z]*"]
    assert [v for v in naming.check(QT, "tools/widget.py") if v.type == "naming"] == []


def test_a_python_file_of_a_typescript_project_end_to_end(tmp_path):
    from headrace import Headrace
    (tmp_path / "src").mkdir()
    for index in range(3):
        (tmp_path / "src" / f"part{index}.ts").write_text(f"export function part{index}(): number {{ return 1; }}\n",
                                                          encoding="utf-8")
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "widget.py").write_text(QT, encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("naming:\n  override_bases: ['Q[A-Z]*']\n", encoding="utf-8")

    def reported(guard):
        result = guard.check_file("tools/widget.py")
        return sorted(v.message for v in result.violations if v.type == "naming")

    guard = Headrace(str(tmp_path), language="typescript,python")
    assert guard.language == "typescript" and "python" in guard.languages
    assert reported(guard) == []
    (tmp_path / ".headrace" / "rules.yaml").write_text("naming:\n  ignore: ['x']\n", encoding="utf-8")
    assert len(reported(Headrace(str(tmp_path), language="typescript,python"))) == 2


def test_files_of_other_languages_do_not_read_the_key():
    from headrace.checkers.naming import NamingChecker
    code = ("open class Widget : QWidget() {\n    fun paint_event() {}\n}\n")
    checker = NamingChecker({"override_bases": ["Q[A-Z]*"]}, "kotlin")
    assert [v.message for v in checker.check(code, "src/Widget.kt") if v.type == "naming"] == [
        "function name 'paint_event' does not follow the naming convention"]


# ---------- ruling 12: no new result key, no skipped_checks entry, no MCP argument ----------

def test_the_results_keep_their_shape(tmp_path):
    from dataclasses import asdict
    from headrace import Headrace
    from headrace.tools import get_all_tools
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "widget.py").write_text(QT, encoding="utf-8")

    def result(rules: str) -> dict:
        (tmp_path / ".headrace").mkdir(exist_ok=True)
        (tmp_path / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
        found = asdict(Headrace(str(tmp_path)).check_file("pkg/widget.py"))
        found.pop("timestamp")
        return found

    without, with_key = result("naming:\n  ignore: ['x']\n"), result("naming:\n  override_bases: ['Q[A-Z]*']\n")
    assert set(with_key) == set(without) and with_key["skipped_checks"] == without["skipped_checks"]
    assert len(without["violations"]) == len(with_key["violations"]) + 2
    for tool in get_all_tools():
        assert "override_bases" not in str(tool.get_tool_schema())


# ---------- ruling 13: CONFIG.md, section 3 ----------

def test_config_md_has_the_fields_row():
    assert ("| `override_bases` | For Python, base classes whose subclasses override methods named by the base: fnmatch "
            "wildcards (case-sensitive), as a string or a list of strings | — |") in _config_md()


def test_config_md_has_the_comparison_bullet():
    assert ("A method of a class is not checked either when one of the class's bases matches a pattern of "
            "`naming.override_bases` (Python): by its name as written, its last segment, the module path the file's "
            "imports give it, or that path's last segment (`twisted.*` matches `Factory` imported from "
            "`twisted.internet.protocol`, and a base written `Base` after `from PyQt5.QtWidgets import QWidget as "
            "Base` is matched as `QWidget`). Only the bases "
            "written on the class count: a class that derives from a matching class through a class of the project "
            "needs that class listed too.") in _config_md()


def test_config_md_says_the_key_carries_over_and_is_linted():
    text = _config_md()
    assert ("use that language's defaults, and only `naming.ignore` and `naming.override_bases` carry over to them"
            in text)
    assert ("`headrace rules check` warns about a pattern of `naming.override_bases` that is empty or contains `/`, "
            "which never matches a base class") in text
    assert "`Q[A-Z]*` (`Q*` would also match names such as `Q` and `QuerySet`)" in text


# ---------- A9.16: explain_violation names the key for a function finding ----------

OVERRIDE_FIX = ("for a method whose name a base class's API fixes (an override of a Qt or Twisted method, for example), "
                "list the base class in naming.override_bases (Python; CONFIG.md, section 3)")


def test_explain_violation_names_the_key_for_a_function_name():
    from headrace.tools.explain_tools import ExplainViolationTool
    result = ExplainViolationTool().execute_tool(None, {
        "violation_type": "naming", "message": "function name 'paintEvent' does not follow the naming convention"})
    assert [fix for fix in result["fixes"] if "override_bases" in fix] == [OVERRIDE_FIX]


@pytest.mark.parametrize("message", ["class name 'bad_widget' does not follow the naming convention",
                                     "file name 'Bad.py' does not follow the naming convention", ""])
def test_explain_violation_keeps_the_other_naming_findings_as_they_were(message):
    from headrace.tools.explain_tools import ExplainViolationTool
    result = ExplainViolationTool().execute_tool(None, {"violation_type": "naming", "message": message})
    assert result["fixes"] == ExplainViolationTool.VIOLATION_EXPLANATIONS["naming"]["common_fixes"]
