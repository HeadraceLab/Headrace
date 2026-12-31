"""Remaining scanner issues (round-4 re-review FB-17, FB-18, FB-21, and round-3 leftovers).

- DepGraph.to_mermaid quotes and escapes node labels, so file names containing parentheses, brackets, pipes or quotes do not break Mermaid syntax;
- lines are counted by line breaks (\\n, \\r\\n, \\r); form feeds and the like are not line breaks, matching how ast numbers lines;
- type-only imports under if TYPE_CHECKING: are not counted as dependencies, so they do not create phantom dependency cycles;
- a directory scan that meets an unreadable subdirectory logs a warning (with only the relative path) instead of skipping it silently.
"""
import logging
import os
import re
import sys

import pytest

from headrace.dep_graph import DepGraph, build_dep_graph
from headrace.guard import Headrace
from headrace import scanner as scanner_module
from headrace.scanner import ProjectScanner, parse_python_source, walk_source_files
from headrace.scanning import ProjectScanning
from headrace.visualization import mermaid_id


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


# ---------- FB-17: escaping Mermaid labels ----------

FUNCTION = 'run["x"]'
SPECIAL_NAMES = ["src/[id].js", "src/copy (1).py", 'src/he said "hi".py', "src/a|b.py", "src/{x}.py", "src/plain.py"]


def test_mermaid_labels_are_quoted_and_escaped():
    graph = DepGraph()
    for name in SPECIAL_NAMES:
        graph.add_node(name, "module", name)
    graph.add_node("pkg.Worker (v2)", "class", "pkg/mod.py")
    graph.add_node(FUNCTION, "function", "pkg/mod.py")
    graph.add_edge("src/[id].js", "src/copy (1).py")
    text = graph.to_mermaid()
    assert f'{mermaid_id("src/[id].js")}["src/[id].js"]' in text
    assert f'{mermaid_id("src/copy (1).py")}["src/copy (1).py"]' in text
    assert f'{mermaid_id(SPECIAL_NAMES[2])}["src/he said #quot;hi#quot;.py"]' in text
    assert f'{mermaid_id("src/a|b.py")}["src/a|b.py"]' in text
    assert f'{mermaid_id("pkg.Worker (v2)")}{{"pkg.Worker (v2)"}}' in text
    assert f'{mermaid_id(FUNCTION)}("run[#quot;x#quot;]")' in text
    node_lines = [line.strip() for line in text.splitlines()
                  if line.startswith("    ") and not line.strip().startswith("%%") and "-->" not in line]
    shape = re.compile(r'^\w+(\["[^"]*"\]|\{"[^"]*"\}|\("[^"]*"\))$')
    assert node_lines and all(shape.match(line) for line in node_lines), node_lines


def test_project_graph_with_special_file_names_renders_quoted_labels(tmp_path):
    write(tmp_path / "pages" / "[id].js", "import x from './copy (1).js';\n")
    write(tmp_path / "pages" / "copy (1).js", "export default 1;\n")
    write(tmp_path / "package.json", "{}")
    text = build_dep_graph(str(tmp_path), language="javascript", gitignore=None).to_mermaid()
    assert '["pages/[id].js"]' in text and '["pages/copy (1).js"]' in text
    assert f'{mermaid_id("pages/[id].js")} --> {mermaid_id("pages/copy (1).js")}' in text


# ---------- FB-18: lines are counted by line breaks ----------

@pytest.mark.parametrize("content,expected", [
    ("", 0),
    ("x = 1", 1),
    ("x = 1\n", 1),
    ("x = 1\n\n", 2),
    ("a = 1\r\nb = 2\r\n", 2),
    ("a = 1\rb = 2\r", 2),
    ("a = 1\n\x0cb = 2\n", 2),
    ("a\x0b\x0c\x1c\x1d\x1e\x85  b\n", 1),
])
def test_count_lines_counts_only_line_breaks(content, expected):
    assert scanner_module.count_lines(content) == expected


def test_form_feeds_do_not_inflate_file_lines(tmp_path):
    # GNU-style paging: a form feed at the start of a line
    body = "".join(("\x0c" if i % 3 == 0 else "") + f"x{i} = {i}\n" for i in range(10))
    (tmp_path / "paged.py").write_bytes(body.encode("utf-8"))
    entry = ProjectScanner(tmp_path, "python", gitignore=None).scan()["files"][0]
    assert entry["lines"] == 10


def test_file_lines_agree_with_ast_line_numbers(tmp_path):
    source = "import os\n\x0c\ndef f():\n    return 1\n# line separator\u2028in a comment\nx = 2\n"
    write(tmp_path / "m.py", source)
    entry = ProjectScanner(tmp_path, "python", gitignore=None).scan()["files"][0]
    import ast
    last = max(node.end_lineno for node in ast.parse(source).body)
    assert entry["lines"] == last == 6


# ---------- FB-21: type-only imports are not counted as dependencies ----------

TYPED = '''\
from __future__ import annotations
import typing
from typing import TYPE_CHECKING

import json

if TYPE_CHECKING:
    from .cookies import RequestsCookieJar
    import pkg.heavy

if typing.TYPE_CHECKING:
    from . import models
else:
    from . import runtime_models

if not TYPE_CHECKING:
    import pkg.runtime_only
else:
    import pkg.type_only

def f(jar: RequestsCookieJar) -> None:
    from .lazy import helper
'''


def test_type_checking_imports_are_not_dependencies():
    _, _, imports, _, _ = parse_python_source(TYPED)
    assert imports == ["__future__", "typing", "typing", "json", ".runtime_models", "pkg.runtime_only", ".lazy"]


def test_type_only_mutual_import_is_not_a_cycle(tmp_path):
    """The requests layout: _types.py imports cookies.py only during type checking, and cookies.py imports _types.py at runtime"""
    write(tmp_path / "pyproject.toml", "")
    write(tmp_path / "pkg" / "__init__.py", "")
    write(tmp_path / "pkg" / "_types.py",
          "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n    from .cookies import Jar\n\n"
          "def is_prepared(x):\n    return True\n")
    write(tmp_path / "pkg" / "cookies.py", "from ._types import is_prepared\n\nclass Jar:\n    pass\n")
    assert Headrace(str(tmp_path)).get_dependency_report()["file_cycles"] == []
    assert build_dep_graph(str(tmp_path), gitignore=None).detect_cycles() == []


# ---------- Round-3 leftover: unreadable subdirectories ----------

needs_posix_permissions = pytest.mark.skipif(
    sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="requires POSIX directory permissions (root is not restricted by permissions)")


@pytest.fixture
def locked_project(tmp_path):
    write(tmp_path / "pyproject.toml", "")
    write(tmp_path / "pkg" / "ok.py", "def ok():\n    return 1\n")
    write(tmp_path / "pkg" / "locked" / "bad.py", "def bad():\n    return 1\n")
    locked = tmp_path / "pkg" / "locked"
    locked.chmod(0)
    yield tmp_path
    locked.chmod(0o755)


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


@needs_posix_permissions
def test_unreadable_directory_is_reported_not_silently_skipped(locked_project, caplog):
    unreadable = []
    with caplog.at_level("WARNING", logger="headrace"):
        assert walk_source_files(locked_project, (".py",), unreadable=unreadable, gitignore=None) == ["pkg/ok.py"]
    assert unreadable == ["pkg/locked"]
    messages = [m for m in _warnings(caplog) if "pkg/locked" in m]
    assert len(messages) == 1, _warnings(caplog)
    assert str(locked_project) not in messages[0] and str(locked_project.resolve()) not in messages[0]
    scanner = ProjectScanner(locked_project, "python", gitignore=None)
    assert [f["path"] for f in scanner.scan()["files"]] == ["pkg/ok.py"]
    assert scanner.unreadable_dirs == ["pkg/locked"]


@needs_posix_permissions
def test_unreadable_directory_warning_is_not_repeated_on_every_refresh(locked_project, caplog):
    scanning = ProjectScanning(locked_project, "python", gitignore=None)
    with caplog.at_level("WARNING", logger="headrace"):
        for _ in range(5):
            scanning.project_map
            scanning.has_changes()
    assert len([m for m in _warnings(caplog) if "pkg/locked" in m]) == 1
