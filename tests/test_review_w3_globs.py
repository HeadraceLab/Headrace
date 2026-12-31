"""Review round 2, W3-3 / W3-13 / W3-15: glob semantics of layer patterns and ignore_patterns."""
import logging
import sys
from pathlib import Path

import pytest

from headrace.checkers.dependency import DependencyChecker
from headrace.core import CoreChecker


def _layers(pattern):
    return [
        {"name": "views", "pattern": pattern, "forbidden_dependencies": ["repositories"]},
        {"name": "repositories", "pattern": "src/repositories/**", "forbidden_dependencies": []},
    ]


@pytest.mark.parametrize("pattern, path, expected", [
    ("**/views/**", "src/views/a.py", "views"),
    ("**/views/**", "src/app/views/a.py", "views"),
    ("**/views/**", "views/a.py", "views"),
    ("**/views/**", "src/viewsets/a.py", "unknown"),
    ("src/*/views/**", "src/app/views/a.py", "views"),
    ("src/*/views/**", "src/views/a.py", "unknown"),
    ("src/*/views/**", "src/a/b/views/x.py", "unknown"),
    ("src/views/*.py", "src/views/a.py", "views"),
    ("src/views/*.py", "src/views/sub/a.py", "unknown"),
    ("src/views/*.py", "src/views/a.js", "unknown"),
    ("src/views/?.py", "src/views/a.py", "views"),
    ("src/views/?.py", "src/views/ab.py", "unknown"),
    ("src/views", "src/views/a.py", "views"),
    ("src/views", "src/views/deep/er/a.py", "views"),
    ("src/views", "src/viewsets/x.py", "unknown"),
    ("src/views/", "src/views/a.py", "views"),
    ("./src/views/**", "src/views/a.py", "views"),
    ("src/views/**", "src/viewsets/x.py", "unknown"),
    ("src/views/**", "src/views/a.py", "views"),
    ("src/views/**", "src/views/x/y/z.py", "views"),
])
def test_layer_pattern_is_a_glob(pattern, path, expected):
    checker = DependencyChecker(_layers(pattern), "python")
    assert checker._get_layer(path) == expected


@pytest.mark.parametrize("pattern", ["**/views/**", "src/*/views/**", "src/views/*.py"])
def test_glob_layers_produce_violations(pattern):
    checker = DependencyChecker(_layers(pattern), "python")
    path = "src/app/views/a.py" if "*/views" in pattern else "src/views/a.py"
    violations = checker.check(path, "from src.repositories.x import Y\n", {})
    assert [v.type for v in violations] == ["dependency"]


def test_comma_separated_patterns_still_supported():
    checker = DependencyChecker([{"name": "ui", "pattern": "src/views/**, src/pages/**",
                                  "forbidden_dependencies": []}], "python")
    assert checker._get_layer("src/views/a.py") == "ui"
    assert checker._get_layer("src/pages/b.py") == "ui"
    assert checker._get_layer("src/other/c.py") == "unknown"


def test_windows_style_paths_classify(tmp_path):
    """Backslashes separate a path only where the platform says so (C07-6, K2 line 2): on Windows a path written with
    them is in its layer; on macOS and Linux a backslash is part of a name, so no layer's glob matches it"""
    checker = DependencyChecker(_layers("src/views/**"), "python")
    expected = "views" if sys.platform == "win32" else "unknown"
    assert checker._get_layer("src\\views\\a.py") == expected
    assert checker._get_layer(".\\src\\views\\a.py") == expected
    assert checker._get_layer("./src/views/a.py") == "views"


def test_unmatched_layers_lists_layers_without_files():
    checker = DependencyChecker(_layers("src/views/**"), "python")
    project_map = {"files": [{"path": "src/views/a.py"}, {"path": "src/other.py"}]}
    assert checker.unmatched_layers(project_map) == ["repositories"]


def test_guard_warns_once_about_unmatched_configured_layer(tmp_path, caplog):
    from headrace import Headrace
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(
        "layers:\n  - name: ui\n    pattern: \"frontend/**\"\n    forbidden_dependencies: []\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    guard = Headrace(str(tmp_path))
    with caplog.at_level(logging.WARNING, logger="headrace"):
        guard.check_file("app.py")
        guard.check_file("app.py")
    warnings = [r for r in caplog.records if "ui" in r.getMessage() and r.levelno == logging.WARNING]
    assert len(warnings) == 1, [r.getMessage() for r in caplog.records]


def test_guard_looks_for_unmatched_layers_again_when_the_scan_results_change(tmp_path, caplog):
    """The unmatched layers are worked out once per scan results, so a layer whose last file is removed is
    reported on the next check"""
    from headrace import Headrace
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(
        "layers:\n  - name: ui\n    pattern: \"frontend/**\"\n    forbidden_dependencies: []\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (tmp_path / "frontend").mkdir()
    (tmp_path / "frontend" / "view.py").write_text("def show():\n    return 1\n", encoding="utf-8")
    guard = Headrace(str(tmp_path))
    with caplog.at_level(logging.WARNING, logger="headrace"):
        guard.check_file("app.py")
        assert not [r for r in caplog.records if "the pattern of layer 'ui'" in r.getMessage()]
        (tmp_path / "frontend" / "view.py").unlink()
        guard.check_file("app.py")
    assert [r for r in caplog.records if "the pattern of layer 'ui'" in r.getMessage()]


# ---------- W3-15 ignore_patterns ----------

def _core(patterns):
    return CoreChecker(Path("."), "python", {"layers": []}, ignore_patterns=patterns, gitignore=None)


@pytest.mark.parametrize("patterns, path, expected", [
    (["migrations/*"], "migrations/0001_initial.py", True),
    (["migrations/*"], "app/migrations/0001_initial.py", False),
    (["**/migrations/*"], "app/migrations/0001_initial.py", True),
    (["*/generated/*"], "app/generated/x.py", True),
    (["*/generated/*"], "app/x/generated/x.py", False),
    (["*_pb2.py"], "proto/deep/api_pb2.py", True),
    (["*_pb2.py"], "proto/deep/api.py", False),
    (["vendor"], "vendor/lib/a.py", True),
    (["vendor"], "src/vendor/lib/a.py", False),
    (["**/vendor/**"], "src/vendor/lib/a.py", True),
])
def test_ignore_patterns_match_relative_path(patterns, path, expected):
    assert _core(patterns)._should_ignore(path) is expected


def test_ignore_patterns_accept_windows_paths():
    assert _core(["**/migrations/*"])._should_ignore("app\\migrations\\0001_initial.py") is True


def test_ignored_file_is_not_checked(tmp_path):
    checker = CoreChecker(tmp_path, "python", {"layers": []}, ignore_patterns=["**/migrations/*"], gitignore=None)
    result = checker.check_new_code("app/migrations/0001_initial.py", "def BadName(:\n", {"files": []})
    assert result.go_ahead is True and result.violations == []


def test_default_rules_do_not_warn_about_unmatched_layers(tmp_path, caplog):
    from headrace import Headrace
    (tmp_path / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        Headrace(str(tmp_path)).check_file("app.py")
    assert not [r for r in caplog.records if "the pattern of layer" in r.getMessage()]
