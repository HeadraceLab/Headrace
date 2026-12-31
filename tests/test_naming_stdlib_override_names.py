"""Standard-library override names with a fixed spelling are not name-checked in a method (ruling D6 of 2026-11-12).

The camelCase method names that logging, unittest and xml.sax fix and that subclasses override (handleError,
runTest, startElement, ...) are let through for a METHOD, a function defined directly in a class body, whatever the
class's bases; a module-level function (or a function nested in a function) of the same name is still checked. The
hook names of before keep their behaviour exactly (verify-A V10: let through anywhere), Python test_* functions stay
checked, and a camelCase name the ruling does not list (addCleanup) stays reported.
"""
from pathlib import Path

import pytest

from headrace.checkers.naming import NamingChecker

ROOT = Path(__file__).resolve().parents[1]

OVERRIDE_NAMES = [
    # logging
    "handleError", "createLock", "formatTime", "formatException", "formatStack", "formatMessage", "usesTime",
    "shouldRollover", "doRollover",
    # unittest
    "runTest", "shortDescription", "countTestCases", "defaultTestResult",
    # xml.sax
    "startDocument", "endDocument", "startElement", "endElement", "startElementNS", "endElementNS",
    "ignorableWhitespace", "processingInstruction", "skippedEntity", "setDocumentLocator", "startPrefixMapping",
    "endPrefixMapping", "fatalError",
]
# The hook names of before (verify-A V10's regression list): not reported, in a class or at module level
OLD_HOOKS = ["setUp", "tearDown", "setUpClass", "tearDownModule", "setUpTestData", "asyncSetUp", "asyncTearDown",
             "setup_method", "teardown_class", "visit_Name", "depart_paragraph", "do_GET", "do_POST", "setUpFoo",
             "tearDownBar"]


def _reported(code: str) -> list:
    return sorted(v.message.split("'")[1] for v in NamingChecker({}, "python").check(code, "pkg/hooks.py")
                  if v.type == "naming")


@pytest.mark.parametrize("base", ["logging.Handler", "", "object"])
@pytest.mark.parametrize("name", OVERRIDE_NAMES)
def test_an_override_name_is_let_through_in_a_method(name, base):
    code = f"import logging\n\n\nclass Thing({base}):\n    def {name}(self, *args):\n        return None\n"
    assert _reported(code) == []


@pytest.mark.parametrize("name", OVERRIDE_NAMES)
def test_an_async_method_and_a_static_method_are_methods(name):
    code = (f"class Thing:\n    async def {name}(self):\n        return None\n\n\n"
            f"class Other:\n    @staticmethod\n    def {name}():\n        return None\n")
    assert _reported(code) == []


@pytest.mark.parametrize("name", OVERRIDE_NAMES)
def test_a_module_level_function_of_the_same_name_is_checked(name):
    assert _reported(f"def {name}(record):\n    return None\n") == [name]


@pytest.mark.parametrize("name", ["handleError", "startElement", "runTest"])
def test_a_function_nested_in_a_method_or_a_function_is_checked(name):
    code = (f"class Thing:\n    def run(self):\n        def {name}():\n            return None\n        return {name}\n\n\n"
            f"def outer():\n    def {name}():\n        return None\n    return {name}\n")
    assert _reported(code) == [name, name]


@pytest.mark.parametrize("name", OLD_HOOKS)
def test_the_old_hook_names_keep_their_behaviour(name):
    code = f"class Thing:\n    def {name}(self):\n        return None\n\n\ndef {name}():\n    return None\n"
    assert _reported(code) == []


def test_test_functions_and_unlisted_names_stay_checked():
    code = ("import unittest\n\n\nclass T(unittest.TestCase):\n"
            "    def test_projectDirPath_is_kept(self):\n        return None\n\n"
            "    def addCleanup(self, fn):\n        return None\n\n"
            "    def handleError(self, record):\n        return None\n\n\n"
            "def test_projectDirPath_is_kept():\n    return None\n")
    assert _reported(code) == ["addCleanup", "test_projectDirPath_is_kept", "test_projectDirPath_is_kept"]


def test_the_ignore_list_still_applies_to_a_module_level_function():
    checker = NamingChecker({"ignore": ["handleError"]}, "python")
    assert [v for v in checker.check("def handleError():\n    return None\n", "pkg/hooks.py")
            if v.type == "naming"] == []


def test_config_md_lists_the_override_names():
    text = " ".join((ROOT / "CONFIG.md").read_text(encoding="utf-8").split())
    assert ("A method (a function defined directly in a class body) is not checked either when it has a name that "
            "the standard library spells in camelCase for subclasses to override: logging's `handleError`, "
            "`createLock`, `formatTime`, `formatException`, `formatStack`, `formatMessage`, `usesTime`, "
            "`shouldRollover`, `doRollover`; unittest's `runTest`, `shortDescription`, `countTestCases`, "
            "`defaultTestResult`; xml.sax's `startDocument`, `endDocument`, `startElement`, `endElement`, "
            "`startElementNS`, `endElementNS`, `ignorableWhitespace`, `processingInstruction`, `skippedEntity`, "
            "`setDocumentLocator`, `startPrefixMapping`, `endPrefixMapping`, `fatalError`. Any other function "
            "with one of these names is checked.") in text
