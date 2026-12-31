"""{dir} in test_presence.patterns (W15, rulings C5-C9 of 2026-11-20): the directory of the source file, relative to the
project root, in POSIX form, without a trailing slash, allowed only in a path pattern (one with a /). For a file in the
root the value is empty and the slash after it is dropped; the value is escaped for globs component by component; a
match must be another file than the source itself; the suggestion shows the directory filled in, wildcards kept."""
import logging
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers.coverage import TestCoverageChecker, patterns_problem


def _touch(root: Path, *paths: str) -> None:
    for rel in paths:
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("x = 1\n", encoding="utf-8")


def _check(root: Path, rel: str, patterns, language: str = "python"):
    return TestCoverageChecker(root, language, {"patterns": patterns}, gitignore=None).check(rel)


def _example(violation) -> str:
    return violation.suggestion.split("(for example ", 1)[1].split("), or ", 1)[0]


DJANGO = ["{dir}/tests/test_*.py"]


def test_a_django_app_is_tested_by_its_own_test_directory(tmp_path):
    """C9: shop/models.py is covered by shop/tests/test_item_behaviour.py, a test named after a behaviour"""
    _touch(tmp_path, "shop/models.py", "shop/tests/test_item_behaviour.py", "blog/models.py", "blog/tests/__init__.py")
    assert _check(tmp_path, "shop/models.py", DJANGO) == []


def test_an_app_without_a_test_file_in_its_own_test_directory_is_reported(tmp_path):
    """C9: blog/models.py with no test file in blog/tests/ is still reported, and shop/tests/ does not satisfy it"""
    _touch(tmp_path, "shop/models.py", "shop/tests/test_models.py", "blog/models.py", "blog/tests/__init__.py")
    [violation] = _check(tmp_path, "blog/models.py", DJANGO)
    assert violation.type == "test_presence"
    assert _example(violation) == "blog/tests/test_*.py"  # C8: the directory filled in, the wildcard kept


def test_the_react_convention_names_the_directory_and_the_stem(tmp_path):
    patterns = ["{dir}/__tests__/{stem}-test.js"]
    _touch(tmp_path, "packages/react/src/ReactHooks.js", "packages/react/src/__tests__/ReactHooks-test.js",
           "packages/dom/src/ReactHooks.js", "packages/dom/src/Other.js")
    assert _check(tmp_path, "packages/react/src/ReactHooks.js", patterns, "javascript") == []
    # The same-named test in another directory's __tests__ does not count
    [violation] = _check(tmp_path, "packages/dom/src/ReactHooks.js", patterns, "javascript")
    assert _example(violation) == "packages/dom/src/__tests__/ReactHooks-test.js"
    [violation] = _check(tmp_path, "packages/dom/src/Other.js", patterns, "javascript")
    assert _example(violation) == "packages/dom/src/__tests__/Other-test.js"


def test_for_a_root_file_the_slash_after_an_empty_directory_is_dropped(tmp_path):
    """C5: {dir}/tests/test_*.py reads tests/test_*.py for a file in the project root"""
    _touch(tmp_path, "manage.py", "tests/test_commands.py", "settings.py")
    assert _check(tmp_path, "manage.py", DJANGO) == []
    (tmp_path / "tests" / "test_commands.py").unlink()
    [violation] = _check(tmp_path, "settings.py", DJANGO)
    assert _example(violation) == "tests/test_*.py"


def test_a_directory_name_with_glob_characters_matches_only_itself(tmp_path):
    """C5: the value is escaped for globs component by component, so [x] is no character class matching x"""
    _touch(tmp_path, "[x]/models.py", "x/tests/test_models.py", "[x]/views.py")
    assert [v.type for v in _check(tmp_path, "[x]/models.py", DJANGO)] == ["test_presence"]
    _touch(tmp_path, "[x]/tests/test_models.py")
    assert _check(tmp_path, "[x]/models.py", DJANGO) == []
    [violation] = _check(tmp_path, "[x]/views.py", ["{dir}/specs/check_*.py"])
    assert _example(violation) == "[x]/specs/check_*.py"  # C8: the example is unescaped


def test_each_component_of_a_nested_directory_is_escaped(tmp_path):
    _touch(tmp_path, "a[1]/b[2]/models.py", "a1/b2/tests/test_models.py")
    assert [v.type for v in _check(tmp_path, "a[1]/b[2]/models.py", DJANGO)] == ["test_presence"]
    _touch(tmp_path, "a[1]/b[2]/tests/test_models.py")
    assert _check(tmp_path, "a[1]/b[2]/models.py", DJANGO) == []


def test_the_source_file_itself_never_matches(tmp_path):
    """C7: a path pattern with {dir} that the source file itself matches needs another file"""
    _touch(tmp_path, "app/views.py")
    assert [v.type for v in _check(tmp_path, "app/views.py", ["{dir}/{stem}*.py"])] == ["test_presence"]
    _touch(tmp_path, "app/views_cases.py")
    assert _check(tmp_path, "app/views.py", ["{dir}/{stem}*.py"]) == []


# ---------- Validation (C6) ----------

def test_dir_is_valid_in_a_path_pattern():
    assert patterns_problem(["{dir}/tests/test_{stem}.py", "{stem}.test.{ext}"]) is None


@pytest.mark.parametrize("pattern", ["test_{dir}.py", "{dir}_test.py", "{stem}.{dir}"])
def test_dir_in_a_pattern_without_a_slash_is_a_problem(pattern):
    problem = patterns_problem([pattern])
    assert problem == (f"has a pattern with the placeholder {{dir}} but no / ({pattern!r}; {{dir}} needs a path "
                       "pattern, one with a /)")


def test_a_checker_with_dir_in_a_name_pattern_uses_the_defaults(tmp_path):
    _touch(tmp_path, "app/views.py", "tests/test_views.py")
    assert _check(tmp_path, "app/views.py", ["test_{dir}.py"]) == []


def test_the_unknown_placeholder_text_names_dir():
    problem = patterns_problem(["tests/test_{module}.py"])
    assert "the placeholders are {stem}, {name}, {ext}, {dir}" in problem


def test_loading_the_rules_warns_and_keeps_the_defaults(tmp_path, caplog):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text('test_presence:\n  patterns: ["test_{dir}.py"]\n',
                                                     encoding="utf-8")
    _touch(tmp_path, "app/views.py", "tests/test_views.py")
    with caplog.at_level(logging.WARNING):
        result = Headrace(str(tmp_path), language="python").check_file("app/views.py")
    assert [v for v in result.violations if v.type == "test_presence"] == []
    assert any("{dir} needs a path pattern" in record.getMessage() for record in caplog.records)


def test_the_rules_file_route_reports_and_passes_a_django_project(tmp_path):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text('test_presence:\n  patterns: ["{dir}/tests/test_*.py"]\n',
                                                     encoding="utf-8")
    _touch(tmp_path, "shop/models.py", "shop/tests/test_item_behaviour.py", "blog/models.py", "blog/tests/__init__.py")
    guard = Headrace(str(tmp_path), language="python")
    assert [v for v in guard.check_file("shop/models.py").violations if v.type == "test_presence"] == []
    [violation] = [v for v in guard.check_file("blog/models.py").violations if v.type == "test_presence"]
    assert _example(violation) == "blog/tests/test_*.py"


def test_rules_check_reports_dir_in_a_name_pattern_as_an_error(tmp_path, monkeypatch, capsys):
    import sys
    from headrace.cli import main
    (tmp_path / ".headrace").mkdir()
    _touch(tmp_path, "app/views.py")
    for patterns, code in (('["test_{dir}.py"]', 1), ('["{dir}/tests/test_*.py"]', 0)):
        (tmp_path / ".headrace" / "rules.yaml").write_text(f"test_presence:\n  patterns: {patterns}\n", encoding="utf-8")
        monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", str(tmp_path)])
        assert main() == code
        errors = [line for line in capsys.readouterr().out.splitlines() if line.startswith("error: ")]
        assert any("{dir} needs a path pattern" in line for line in errors) == (code == 1), errors
