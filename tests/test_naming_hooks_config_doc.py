"""CONFIG.md section 3's bullet on the names Python frameworks fix, held against the naming check by probes.

The designer's answers 13 and 14 of 2026-12-10, row 3: the bullet said "Methods" for the hook names that the Python
naming check skips by name, while those names (`setUp...`, `tearDown...` and the rest of its first list) are skipped
for ANY function, a module-level one too; and its "and so on" after pytest's names reached `setup_module` and
`teardown_module`, which are checked. The bullet's first sentence now says "Functions ..., methods or not," and lists
pytest's names; its second sentence keeps the names skipped only for a method (a function defined directly in a class
body).

Each group the bullet names is probed with one name or more as a method and as a module-level function (and, for the
first list, as a function nested in a function), each under a style that rejects the name, so the probe sees the skip
and not a name that fits the style. No table of the checker is read or counted here: the names are the bullet's own.
"""
from pathlib import Path

import pytest

from headrace.checkers.naming import NamingChecker

ROOT = Path(__file__).resolve().parents[1]

SENTENCE = (
    "Functions that follow Python framework conventions, methods or not, are not checked: `setUp`, `tearDown`, and "
    "names starting with them; `setUpTestData`, `asyncSetUp`, `asyncTearDown`; pytest's `setup_method`, "
    "`teardown_method`, `setup_class`, `teardown_class`, `setup_function`, and `teardown_function`; `visit_*`, "
    "`depart_*`; and names such as `do_GET` that consist of `do_` followed by uppercase letters.")
METHOD_ONLY = "A method (a function defined directly in a class body) is not checked either when it has a name that"
OTHERS_CHECKED = "Any other function with one of these names is checked."

# The groups of the first sentence: skipped for any function
ANY_FUNCTION = {
    "setUp, tearDown and names starting with them": ["setUp", "tearDown", "setUpClass", "tearDownModule", "setUpFoo"],
    "setUpTestData, asyncSetUp, asyncTearDown": ["setUpTestData", "asyncSetUp", "asyncTearDown"],
    "pytest's names": ["setup_method", "teardown_method", "setup_class", "teardown_class", "setup_function",
                       "teardown_function"],
    "visit_*, depart_*": ["visit_Name", "depart_paragraph"],
    "do_ followed by uppercase letters": ["do_GET", "do_POST"],
}
# The groups of the second sentence: skipped for a method only (one name of each module the sentence names)
METHOD_ONLY_NAMES = {"logging": "handleError", "unittest": "runTest", "xml.sax": "startElement"}
STYLES = ("snake_case", "camelCase")


def _text() -> str:
    return " ".join((ROOT / "CONFIG.md").read_text(encoding="utf-8").split())


def _reported(style: str, code: str) -> list:
    return [v.message.split("'")[1] for v in NamingChecker({"functions": style}, "python").check(code, "pkg/hooks.py")
            if v.type == "naming"]


def _rejecting_styles(name: str) -> list:
    """The styles under which a function of this name with no exemption is reported (a control of each probe)."""
    styles = []
    for style in STYLES:
        checker = NamingChecker({"functions": style}, "python")
        if not checker._style_ok(checker.function_pattern, name):
            styles.append(style)
    return styles


def _as_method(name: str) -> str:
    return f"class Thing:\n    def {name}(self):\n        return None\n"


def _as_module_function(name: str) -> str:
    return f"def {name}():\n    return None\n"


def _as_nested_function(name: str) -> str:
    return f"def outer():\n    def {name}():\n        return None\n    return {name}\n"


def test_config_md_says_which_names_are_skipped_for_any_function_and_which_for_a_method():
    text = _text()
    assert SENTENCE in text
    assert text.index(SENTENCE) < text.index(METHOD_ONLY) < text.index(OTHERS_CHECKED)
    assert "Methods that follow Python framework conventions" not in text


@pytest.mark.parametrize("name", [n for names in ANY_FUNCTION.values() for n in names])
def test_a_name_of_the_first_sentence_is_not_checked_in_any_function(name):
    styles = _rejecting_styles(name)
    assert styles, f"{name} fits every style: the probe would not see the skip"
    for style in styles:
        assert _reported(style, _as_method(name)) == []
        assert _reported(style, _as_module_function(name)) == []
        assert _reported(style, _as_nested_function(name)) == []


@pytest.mark.parametrize("module,name", sorted(METHOD_ONLY_NAMES.items()))
def test_a_name_of_the_second_sentence_is_not_checked_in_a_method_and_checked_elsewhere(module, name):
    text = _text()
    second = text[text.index(METHOD_ONLY):text.index(OTHERS_CHECKED, text.index(METHOD_ONLY))]
    assert f"{module}'s `" in second and f"`{name}`" in second
    assert _reported("snake_case", _as_method(name)) == []
    assert _reported("snake_case", _as_module_function(name)) == [name]
