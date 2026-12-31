"""unused_imports is opt-in (enabled defaults to false), treats a same-name alias as an explicit re-export, skips stub
files (.pyi), honours noqa comments (bare, or naming F401), and counts names inside string annotations as references."""
import textwrap

import pytest

from headrace import Headrace
from headrace.checkers.unused_imports import UnusedImportsChecker

KIND = "unused_import"


def _guard(tmp_path, rules="unused_imports:\n  enabled: true\n"):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    if rules is not None:
        (tmp_path / ".headrace").mkdir()
        (tmp_path / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return Headrace(str(tmp_path))


def _messages(guard, code, path="pkg/mod.py"):
    result = guard.check_new_code(path, textwrap.dedent(code))
    return [v.message for v in result.violations if v.type == KIND]


# ---------- opt-in ----------

@pytest.mark.parametrize("rules", [None, "size:\n  max_file_lines: 400\n", "unused_imports:\n  severity: warning\n"])
def test_the_check_is_off_unless_enabled(tmp_path, rules):
    assert _messages(_guard(tmp_path, rules), "import os\n") == []


def test_the_checker_is_off_by_default_in_the_python_api():
    assert UnusedImportsChecker().check("import os\n", "a.py") == []
    assert UnusedImportsChecker({}).check("import os\n", "a.py") == []
    assert [v.message for v in UnusedImportsChecker({"enabled": True}).check("import os\n", "a.py")] == [
        "unused import 'os'"]


# ---------- same-name aliases ----------

@pytest.mark.parametrize("code", [
    "import os as os\n",
    "from os import path as path\n",
    "from . import sibling as sibling\n",
    "from os import (\n    path as path,\n    sep as sep,\n)\n",
])
def test_same_name_alias_is_an_explicit_re_export(tmp_path, code):
    assert _messages(_guard(tmp_path), code) == []


@pytest.mark.parametrize("code, message", [
    ("import os.path as path\n", "unused import 'path'"),
    ("from os import path as p\n", "unused import 'p' from 'os'"),
    ("from os import path as path, sep\n", "unused import 'sep' from 'os'"),
])
def test_other_aliases_are_still_checked(tmp_path, code, message):
    assert _messages(_guard(tmp_path), code) == [message]


# ---------- stub files ----------

def test_stub_files_are_skipped(tmp_path):
    guard = _guard(tmp_path)
    assert _messages(guard, "import os\nfrom typing import List\n", path="pkg/mod.pyi") == []
    assert _messages(guard, "import os\n", path="pkg/mod.py") == ["unused import 'os'"]


# ---------- noqa ----------

@pytest.mark.parametrize("comment", ["# noqa", "# noqa: F401", "#noqa:F401", "# NOQA", "# noqa: E501, F401",
                                     "# noqa:F401,E402", "# type: ignore  # noqa"])
def test_noqa_on_the_line_keeps_it_quiet(tmp_path, comment):
    assert _messages(_guard(tmp_path), f"import os  {comment}\nimport sys\n") == ["unused import 'sys'"]


# noqa for other codes, and a comment that only mentions the word, leave the import checked
@pytest.mark.parametrize("comment", ["# noqa: E501", "# noqa:E402,W291", "# no qa", "# see noqa docs later"])
def test_other_comments_do_not_keep_it_quiet(tmp_path, comment):
    assert _messages(_guard(tmp_path), f"import os  {comment}\n") == ["unused import 'os'"]


def test_noqa_applies_to_the_line_of_the_name_in_a_multi_line_import(tmp_path):
    code = "from os import (\n    path,  # noqa: F401\n    sep,\n)\n"
    assert _messages(_guard(tmp_path), code) == ["unused import 'sep' from 'os'"]


def test_noqa_on_the_first_line_of_a_multi_line_import_covers_the_statement(tmp_path):
    code = "from os import (  # noqa: F401\n    path,\n    sep,\n)\n"
    assert _messages(_guard(tmp_path), code) == []


# ---------- string annotations ----------

@pytest.mark.parametrize("code", [
    "from pathlib import Path\ndef f(p: 'Path') -> None:\n    return None\n",
    "from pathlib import Path\ndef f() -> 'Path':\n    return None\n",
    "from pathlib import Path\nx: 'Path'\n",
    "from typing import List\nfrom pathlib import Path\nx: 'List[Path]' = []\n",
    "from typing import Optional\nfrom pathlib import Path\ndef f(p: Optional['Path']) -> None:\n    return None\n",
    "import pathlib\ndef f(p: 'pathlib.Path') -> None:\n    return None\n",
    "from pathlib import Path\nclass A:\n    def m(self, *args: 'Path', **kw: 'Path') -> None:\n        return None\n",
])
def test_names_in_string_annotations_count_as_references(tmp_path, code):
    assert _messages(_guard(tmp_path), code) == []


@pytest.mark.parametrize("code", [
    "from pathlib import Path\ndef f(p: 'not valid python (') -> None:\n    return None\n",
    "from pathlib import Path\ndef f(p: '') -> None:\n    return None\n",
    # A string that is not an annotation is text
    "from pathlib import Path\nx = 'Path'\n",
    "from pathlib import Path\ndef f(p='Path'):\n    return p\n",
])
def test_strings_that_are_not_annotations_or_do_not_parse_are_not_references(tmp_path, code):
    assert _messages(_guard(tmp_path), code) == ["unused import 'Path' from 'pathlib'"]
