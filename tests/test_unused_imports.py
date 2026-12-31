"""unused_imports: an info-level unused_import violation for each name a Python import binds that the module never
references; unused_imports.enabled (default false: the check is opt-in) and unused_imports.severity configure the check
(section 12 of CONFIG.md)."""
import sys
import textwrap

import pytest

from headrace import Headrace

KIND = "unused_import"
ON = "unused_imports:\n  enabled: true\n"


def _project(tmp_path, rules=None):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    if rules is not None:
        (tmp_path / ".headrace").mkdir()
        (tmp_path / ".headrace" / "rules.yaml").write_text(textwrap.dedent(rules), encoding="utf-8")
    return Headrace(str(tmp_path))


def _unused(guard, code, path="pkg/mod.py"):
    result = guard.check_new_code(path, textwrap.dedent(code))
    return [v for v in result.violations if v.type == KIND]


def _messages(guard, code, path="pkg/mod.py"):
    return [v.message for v in _unused(guard, code, path)]


@pytest.fixture
def guard(tmp_path):
    return _project(tmp_path, ON)


# ---------- reported ----------

def test_unused_plain_import_is_reported(guard):
    [violation] = _unused(guard, "import os\n")
    assert violation.severity == "info"
    assert violation.message == "unused import 'os'"
    assert violation.suggestion == "remove it or use it"
    assert violation.line == 1
    assert violation.file == "pkg/mod.py"


def test_unused_from_import_names_the_module(guard):
    assert _messages(guard, "x = 1\nfrom os import path\n") == ["unused import 'path' from 'os'"]
    assert _unused(guard, "x = 1\nfrom os import path\n")[0].line == 2


def test_relative_from_import_names_the_relative_module(guard):
    assert _messages(guard, "from . import sibling\nfrom ..pkg.mod import thing\n") == [
        "unused import 'sibling' from '.'", "unused import 'thing' from '..pkg.mod'"]


def test_alias_is_the_name_that_must_be_used(guard):
    assert _messages(guard, "import numpy as np\nnumpy = 1\nprint(numpy)\n") == ["unused import 'np'"]
    assert _messages(guard, "from os import path as p\npath = 1\nprint(path)\n") == ["unused import 'p' from 'os'"]
    assert _messages(guard, "import numpy as np\nprint(np.zeros)\n") == []


def test_unused_dotted_import_is_reported_by_its_dotted_name(guard):
    assert _messages(guard, "import os.path\n") == ["unused import 'os.path'"]


def test_each_unused_name_of_one_statement_is_reported(guard):
    assert _messages(guard, "import os, sys\nfrom json import dumps, loads\nprint(sys, loads)\n") == [
        "unused import 'os'", "unused import 'dumps' from 'json'"]


def test_import_inside_a_function_is_checked_too(guard):
    assert _messages(guard, "def f():\n    import os\n    return 1\n") == ["unused import 'os'"]


def test_multi_line_import_reports_the_line_of_the_name(guard):
    code = """\
    from os import (
        path,
        sep,
    )
    print(sep)
    """
    [violation] = _unused(guard, code)
    assert violation.message == "unused import 'path' from 'os'"
    assert violation.line == 2


def test_string_annotation_is_a_reference(guard):
    assert _messages(guard, "from pathlib import Path\ndef f(p: 'Path') -> None:\n    return None\n") == []


def test_import_guarded_by_another_exception_is_still_checked(guard):
    code = """\
    try:
        import os
    except ValueError:
        pass
    """
    assert _messages(guard, code) == ["unused import 'os'"]


def test_assignment_to_the_name_is_not_a_reference(guard):
    assert _messages(guard, "import os\nos = None\n") == ["unused import 'os'"]


# ---------- references ----------

@pytest.mark.parametrize("code", [
    "import os\nprint(os.sep)\n",                                      # leftmost name of an attribute
    "import os\nx = os.path.join\n",                                   # attribute chain
    "import functools\n@functools.lru_cache\ndef f():\n    return 1\n",  # decorator
    "from typing import List\ndef f(x: List) -> None:\n    return None\n",  # annotation
    "from typing import List\nx: List = []\n",                         # variable annotation
    "import os\ndef f(sep=os.sep):\n    return sep\n",                 # default value
    "import os\nclass A(os.PathLike):\n    pass\n",                    # base class
    "import os\nprint(f'{os.sep}')\n",                                 # f-string expression
    "import os\nx = [os for _ in range(1)]\n",                         # comprehension
])
def test_names_referenced_anywhere_count_as_used(guard, code):
    assert _messages(guard, code) == []


def test_use_inside_a_nested_function_counts(guard):
    code = """\
    import os

    def outer():
        def inner():
            return os.sep
        return inner
    """
    assert _messages(guard, code) == []


def test_future_annotations_keep_annotations_as_references(guard):
    code = """\
    from __future__ import annotations
    from pathlib import Path

    def f(p: Path) -> Path:
        return p
    """
    assert _messages(guard, code) == []


def test_dotted_import_counts_as_used_when_its_first_name_is_used(guard):
    assert _messages(guard, "import os.path\nprint(os.getcwd())\n") == []


# ---------- not reported ----------

def test_imports_in_init_py_are_not_reported(guard):
    assert _messages(guard, "import os\nfrom json import dumps\n", path="pkg/__init__.py") == []


@pytest.mark.parametrize("all_value", ['["path", "sep"]', '("path", "sep")'])
def test_names_listed_in_all_are_not_reported(guard, all_value):
    assert _messages(guard, f"from os import path, sep, getcwd\n__all__ = {all_value}\n") == [
        "unused import 'getcwd' from 'os'"]


def test_names_added_to_all_are_not_reported(guard):
    code = "from os import path, sep\n__all__: list = []\n__all__ += ['path']\n__all__ = __all__ + ['sep']\n"
    assert _messages(guard, code) == []


def test_star_import_is_not_reported(guard):
    assert _messages(guard, "from os import *\n") == []


@pytest.mark.parametrize("code", ["import os as _\n", "import os as _os\n", "from os import path as _path\n"])
def test_alias_starting_with_an_underscore_is_not_reported(guard, code):
    assert _messages(guard, code) == []


def test_deleted_name_is_not_reported(guard):
    assert _messages(guard, "import os\ndel os\n") == []


@pytest.mark.parametrize("handler", ["ImportError", "ModuleNotFoundError", "(ImportError, AttributeError)",
                                     "builtins.ImportError"])
def test_imports_guarded_by_import_error_are_not_reported(guard, handler):
    code = f"""\
    try:
        import ujson as json
        from yaml import CSafeLoader
    except {handler}:
        import json
        CSafeLoader = None
    """
    assert _messages(guard, code) == []


def test_future_imports_are_not_reported(guard):
    assert _messages(guard, "from __future__ import annotations\n") == []


def test_javascript_imports_are_not_checked(guard):
    assert _unused(guard, "import fs from 'fs';\nexport const x = 1;\n", path="src/a.js") == []


# ---------- configuration ----------

def test_disabled_check_reports_nothing(tmp_path):
    guard = _project(tmp_path, "unused_imports:\n  enabled: false\n")
    assert _messages(guard, "import os\n") == []


@pytest.mark.parametrize("level", ["error", "warning", "info"])
def test_severity_sets_the_level(tmp_path, level):
    guard = _project(tmp_path, f"unused_imports:\n  enabled: true\n  severity: {level}\n")
    assert [v.severity for v in _unused(guard, "import os\n")] == [level]


def test_info_level_adds_five_points(guard):
    result = guard.check_new_code("pkg/mod.py", "import os\nimport sys\n")
    others = [v for v in result.violations if v.type != KIND]
    assert len(result.violations) - len(others) == 2
    from headrace.core import risk_score_of
    assert result.risk_score == risk_score_of(others) + 10


@pytest.mark.parametrize("rules, warning, severities", [
    ("unused_imports:\n  enabled: true\n  severity: loud\n", "unused_imports.severity should be error / warning / info",
     ["info"]),
    # The invalid value reverts to the default, which leaves the check off
    ("unused_imports:\n  enabled: maybe\n", "unused_imports.enabled should be true or false", []),
])
def test_invalid_value_is_a_refusal(tmp_path, caplog, rules, warning, severities):
    """A wrong level or switch could leave the check lower or off: a refusal (design K1, line A1); the defaults apply
    beside the rules file's error (the check off)"""
    with caplog.at_level("WARNING", logger="headrace"):
        guard = _project(tmp_path, rules)
        violations = _unused(guard, "import os\n")
    assert violations == []
    place = warning.split(" ", 1)[0]
    assert any("a mistake in it would loosen the gate" in r.getMessage() and f"({place} at line " in r.getMessage()
               for r in caplog.records), [r.getMessage() for r in caplog.records]


def test_section_that_is_not_a_mapping_is_a_refusal(tmp_path, caplog):
    with caplog.at_level("WARNING", logger="headrace"):
        guard = _project(tmp_path, "unused_imports: [1]\n")
        violations = _unused(guard, "import os\n")
    assert violations == []  # the defaults leave the check off
    assert any("a mistake in it would loosen the gate" in r.getMessage() and "(unused_imports at line 1 is " in
               r.getMessage() for r in caplog.records)  # a refusal (design K1, line A1)


def test_null_section_counts_as_omitted(tmp_path, caplog):
    with caplog.at_level("WARNING", logger="headrace"):
        guard = _project(tmp_path, "unused_imports:\n")
        violations = _unused(guard, "import os\n")
    assert violations == []  # the defaults leave the check off
    assert not [r for r in caplog.records if "unused_imports" in r.getMessage()]


def test_rules_check_knows_the_section(tmp_path, monkeypatch, capsys):
    from headrace.cli import main
    _project(tmp_path, "unused_imports:\n  enabled: true\n  severity: warning\n")
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", str(tmp_path)])
    code = main()
    out = capsys.readouterr().out
    assert "unused_imports" not in out, out
    assert code == 0, out
