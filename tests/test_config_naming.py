"""AZL-21 (brief cfg of 2026-11-23, item 8): a naming style that is no style name (naming.files, classes, functions,
constants, macros, namespaces, enum_cases, variables) is reported by the loader, and the default of the key applies,
as for any other wrong value; in family rules the value of the shared rules applies. A value written as alternatives
keeps its usable parts, and rules check warns about the unusable one, as before."""
import pytest

from headrace.checkers.naming import STYLE_CHECKS

KNOWN = ", ".join(STYLE_CHECKS)


def _project(root, rules: str, files=None):
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    for rel, text in (files or {"app.py": "def run():\n    return 1\n"}).items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _findings(root):
    from headrace.cli_rules import lint_rules
    return [(f["level"], f["message"]) for f in lint_rules(root) if f["level"] in ("error", "warning")]


@pytest.mark.parametrize("value, words", [
    ("snakecase", f"'snakecase' is not a known style (known styles: {KNOWN})"),
    ("foo|bar", f"'foo|bar' is not a known style (known styles: {KNOWN})"),
    ("|", "'|' names no style"),
    ("", "'' names no style"),
])
def test_a_value_with_no_known_style_is_a_refusal_that_names_the_known_styles(tmp_path, value, words):
    """A refusal (design K1, line A1): its right value lists the styles the check knows"""
    from headrace.guard import Headrace
    root = _project(tmp_path, f"naming:\n  functions: '{value}'\n", {"app.py": "def BadName():\n    return 1\n"})
    found = _findings(root)
    assert len(found) == 1 and found[0][0] == "error" and "(naming.functions at line 2 is " in found[0][1] and \
        f"a right value is a style the check knows ({KNOWN})" in found[0][1], found
    guard = Headrace(str(root), language="python")
    assert "functions" not in guard.config["naming"] or guard.config["naming"]["functions"] == "snake_case"


def test_a_value_with_one_unknown_alternative_keeps_the_known_ones_and_warns(tmp_path):
    from headrace.guard import Headrace
    root = _project(tmp_path, "naming:\n  functions: camelCase|snakecase\n",
                    {"app.py": "def badName():\n    return 1\n\n\ndef bad_name():\n    return 2\n"})
    assert _findings(root) == [("warning", f"naming.functions: 'snakecase' is not a known style and constrains "
                                           f"nothing (known styles: {KNOWN})")]
    guard = Headrace(str(root), language="python")
    assert guard.config["naming"]["functions"] == "camelCase|snakecase"
    named = [v.message for v in guard.check_file("app.py").violations if v.type == "naming"]
    assert len(named) == 1 and "bad_name" in named[0]


def test_a_family_value_with_no_known_style_is_a_refusal(tmp_path):
    """A refusal (design K1, line A1), at the family's place"""
    root = _project(tmp_path, "naming:\n  functions: camelCase\nlanguages:\n  go:\n    naming:\n      functions: bogus\n",
                    {"app.py": "def badName():\n    return 1\n", "go.mod": "module x\n",
                     "main.go": "package main\n\nfunc bad_name() {}\n"})
    errors = [message for level, message in _findings(root) if level == "error"]
    assert len(errors) == 1 and "(languages.go.naming.functions at line 6 is 'bogus'; a right value is a style the " \
        f"check knows ({KNOWN}))" in errors[0], errors


@pytest.mark.parametrize("key", ["files", "classes", "functions", "constants", "macros", "namespaces", "enum_cases",
                                 "variables"])
def test_every_style_key_is_a_refusal(tmp_path, key):
    """The default style could let a name pass that the written one refuses: a refusal (design K1, line A1)"""
    from headrace.config import ConfigManager
    root = _project(tmp_path, f"naming:\n  {key}: NoSuchStyle\n")
    manager = ConfigManager(root)
    manager.config
    assert manager.loaded_from is None and manager.unreadable_from is not None
