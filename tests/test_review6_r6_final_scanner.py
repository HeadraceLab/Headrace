"""Review round 6, F2: TYPE_CHECKING spelled in fullwidth characters also excludes type-only imports.

Python normalizes identifiers with NFKC: the fullwidth spelling of TYPE_CHECKING (FULL below) is plain
TYPE_CHECKING in the syntax tree. For speed, parse_python_source skips if statements when the source
does not contain the ASCII text "TYPE_CHECKING", but non-ASCII sources must still be checked (the
not content.isascii() branch in check_ifs); this pins that branch down.
"""
import pytest

from headrace.scanner import ProjectScanner, parse_python_source

# CJK fixture: full-width forms (U+FF00 block) that NFKC normalizes to ASCII TYPE_CHECKING
FULL = "ＴＹＰＥ＿ＣＨＥＣＫＩＮＧ"  # all fullwidth, including the underscore
MIXED = "ＴＹＰＥ_ＣＨＥＣＫＩＮＧ"  # fullwidth letters, ASCII underscore

CASES = [
    (f"from typing import {FULL}\n\nif {FULL}:\n    import heavy\nimport light\n", ["typing", "light"]),
    (f"import typing\n\nif typing.{FULL}:\n    from .models import Model\nimport light\n", ["typing", "light"]),
    (f"from typing import {MIXED}\n\nif {MIXED}:\n    import heavy\n", ["typing"]),
    (f"from typing import {FULL}\n\nif not {FULL}:\n    import runtime_only\nelse:\n    import heavy\n",
     ["typing", "runtime_only"]),
    (f"from typing import {FULL}\n\n\ndef f():\n    if {FULL}:\n        import heavy\n    import light\n",
     ["typing", "light"]),
]


@pytest.mark.parametrize("source, expected", CASES)
def test_full_width_type_checking_imports_are_excluded(source, expected):
    assert "TYPE_CHECKING" not in source, "the case must not contain the ASCII spelling, so that the NFKC branch is reached"
    assert parse_python_source(source)[2] == expected


def test_full_width_type_checking_in_a_scanned_project(tmp_path):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    (tmp_path / "a.py").write_text(f"from typing import {FULL}\n\nif {FULL}:\n    import b\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("import a\n", encoding="utf-8")
    project_map = ProjectScanner(tmp_path, "python", gitignore=None).scan()
    assert project_map["imports"]["a.py"] == ["typing"], "type-only imports are not counted as dependencies, so no spurious a <-> b cycle appears"
    assert project_map["imports"]["b.py"] == ["a"]
