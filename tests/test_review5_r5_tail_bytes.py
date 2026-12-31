"""Review round 5, r5-tail B-3: CoreChecker exposes a public "check by byte content" entry point,
shared by check_file and the pre-commit staged-content check.

Previously cli_commands.check_staged_content duplicated the PEP 263 decoding logic of check_file and
called the private CoreChecker._check_source; once either side changed, the same bytes could get
different verdicts.
"""
import ast
import os
from pathlib import Path

import pytest

from headrace import cli_commands
from headrace.core import CoreChecker
from headrace.guard import Headrace

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"

CONTENTS = {
    "clean": ("src/pkg/mod.py", b"def good_name():\n    return 1\n"),
    "bad_names": ("src/pkg/mod.py", b"def BadName():\n    return 1\n"),
    "syntax": ("src/pkg/mod.py", b"def broken(:\n"),
    "bom": ("src/pkg/mod.py", b"\xef\xbb\xbfdef good_name():\n    return 1\n"),
    "latin1_cookie": ("src/pkg/mod.py", "# -*- coding: latin-1 -*-\nNAME = 'caf\xe9'\n".encode("latin-1")),
    "utf16_cookie": ("src/pkg/mod.py", b"# coding: utf-16\nx = 1\n"),
    "unknown_cookie": ("src/pkg/mod.py", b"# coding: no-such-codec\nx = 1\n"),
    "bad_utf8": ("src/pkg/mod.py", b"x = '\xff\xfe'\n"),
    "bom_and_cookie_conflict": ("src/pkg/mod.py", b"\xef\xbb\xbf# coding: latin-1\nx = 1\n"),
    "js_bom": ("src/web/app.js", b"\xef\xbb\xbffunction BadName() { return 1; }\n"),
    "js_bad_utf8": ("src/web/app.js", b"const x = '\xff';\n"),
    "markdown": ("docs/readme.md", b"# title\n\xff\n"),
    "pyi_stub": ("src/pkg/mod.pyi", b"def f() -> int: ...\n"),
}


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "src" / "pkg").mkdir(parents=True)
    (root / "src" / "web").mkdir(parents=True)
    (root / "docs").mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src" / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    return root


def _summary(result):
    return (result.file, result.go_ahead, result.risk_score, result.risk_level,
            [(v.type, v.severity, v.message, v.line) for v in result.violations])


@pytest.mark.parametrize("case", sorted(CONTENTS))
def test_check_bytes_agrees_with_check_file(project, case):
    rel, data = CONTENTS[case]
    (project / rel).write_bytes(data)
    from_bytes = Headrace(str(project)).check_bytes(rel, data)
    from_file = Headrace(str(project)).check_file(rel)
    assert _summary(from_bytes) == _summary(from_file)


@pytest.mark.parametrize("case", ["syntax", "unknown_cookie", "bad_utf8", "bom_and_cookie_conflict"])
def test_undecodable_or_broken_python_bytes_are_parse_errors(project, case):
    rel, data = CONTENTS[case]
    result = Headrace(str(project)).check_bytes(rel, data)
    assert result.go_ahead is False
    assert result.violations[0].type == "parse_error" and result.violations[0].severity == "error"


def test_core_checker_exposes_check_bytes(project):
    guard = Headrace(str(project))
    checker = CoreChecker(project, "python", guard.config, gitignore=None)
    result = checker.check_bytes("src/pkg/mod.py", b"def BadName():\n    return 1\n", {})
    assert result.file == "src/pkg/mod.py"
    assert any(v.type == "naming" for v in result.violations)


def test_check_file_goes_through_check_bytes(project, monkeypatch):
    """check_file only locates and reads the file and leaves the verdict to check_bytes (the two can no longer diverge)"""
    (project / "src" / "pkg" / "mod.py").write_bytes(b"x = 1\n")
    calls = []
    original = CoreChecker.check_bytes

    def spy(self, file_path, data, project_map):
        calls.append((file_path, data))
        return original(self, file_path, data, project_map)

    monkeypatch.setattr(CoreChecker, "check_bytes", spy)
    Headrace(str(project)).check_file("./src/pkg/mod.py")
    assert calls == [("src/pkg/mod.py", b"x = 1\n")]


def test_check_staged_content_delegates_to_check_bytes(project, monkeypatch):
    guard = Headrace(str(project))
    sentinel = object()
    seen = []

    def fake(file_path, data):
        seen.append((file_path, data))
        return sentinel

    monkeypatch.setattr(guard, "check_bytes", fake)
    assert cli_commands.check_staged_content(guard, "src/pkg/mod.py", b"x = 1\n") is sentinel
    assert seen == [("src/pkg/mod.py", b"x = 1\n")]


@pytest.mark.parametrize("bad_path", ["", ".", "..", "../outside.py", "a/../../outside.py", "/abs/mod.py"])
def test_invalid_paths_are_path_errors(project, bad_path):
    result = Headrace(str(project)).check_bytes(bad_path, b"x = 1\n")
    assert result.go_ahead is False and result.risk_score == 100
    assert [v.type for v in result.violations] == ["path"]


def test_path_is_used_literally_without_following_links(project):
    """The path of staged content is used literally: it is not resolved even when the same path in the working tree is a link pointing elsewhere"""
    (project / "src" / "web" / "target.js").write_text("const a = 1;\n", encoding="utf-8")
    try:
        os.symlink(str(project / "src" / "web" / "target.js"), str(project / "src" / "pkg" / "alias.py"))
    except (OSError, NotImplementedError):
        pytest.skip("symlinks cannot be created on this platform")
    result = Headrace(str(project)).check_bytes("src/pkg/alias.py", b"def BadName():\n    return 1\n")
    assert result.file == "src/pkg/alias.py"
    assert any(v.type == "naming" for v in result.violations)


def test_path_is_normalised_lexically(project):
    result = Headrace(str(project)).check_bytes(".\\src\\pkg\\mod.py", b"x = 1\n")
    assert result.file == "src/pkg/mod.py"


# -- CLI commands do not duplicate the decoding logic or access private attributes --------

# The command implementations: cli_commands.py and the modules split out of it
CLI_COMMAND_FILES = ("cli_commands.py", "project_roots.py", "cli_report.py", "cli_rules.py", "cli_init.py")


@pytest.mark.parametrize("name", CLI_COMMAND_FILES)
def test_cli_commands_has_no_private_attribute_access(name):
    tree = ast.parse((SRC / name).read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr.startswith("_") and not node.attr.startswith("__"):
            if not (isinstance(node.value, ast.Name) and node.value.id in ("self", "cls")):
                found.append(f"{node.lineno} .{node.attr}")
    assert found == []


@pytest.mark.parametrize("name", CLI_COMMAND_FILES)
def test_cli_commands_does_not_decode_python_itself(name):
    names = {node.id for node in ast.walk(ast.parse((SRC / name).read_text(encoding="utf-8")))
             if isinstance(node, ast.Name)}
    assert "decode_python_source" not in names
