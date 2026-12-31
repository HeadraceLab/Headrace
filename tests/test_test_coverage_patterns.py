"""test_presence.patterns: the project's own test naming conventions.

Each pattern is a template with the placeholders {stem} (file name without extension), {name} (file name with
extension), {ext} (extension without the dot), and {dir} (the source file's directory, in a path pattern only; see
tests/test_coverage_dir_placeholder.py), plus fnmatch wildcards. A pattern containing "/" is matched against the
project-relative POSIX path of every file in the project (path glob: "*" stays within one component, "**" spans
components); a pattern without "/" is matched against file names in the source file's directory and in test directories.
When patterns is configured it replaces the language defaults. An invalid value drops the key with a warning."""
import logging

import pytest

from headrace import Headrace
from headrace.checkers.coverage import TestCoverageChecker


def _touch(root, *paths):
    for rel in paths:
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("x = 1\n", encoding="utf-8")


def _check(root, rel, patterns, language="javascript"):
    return TestCoverageChecker(root, language, {"patterns": patterns}, gitignore=None).check(rel)


# ---------- Path patterns (containing "/") ----------

def test_grader_scripts_test_a_js_server(tmp_path):
    _touch(tmp_path, "server.js", "lib/other.js", "tests/grade_server_autostart.py", "tests/grade_server_subcommand.py")
    patterns = ["tests/grade_{stem}_*.py"]
    assert _check(tmp_path, "server.js", patterns) == []
    [violation] = _check(tmp_path, "lib/other.js", patterns)
    assert violation.type == "test_presence"
    assert "tests/grade_other_*.py" in violation.suggestion


def test_pattern_without_placeholder_matches_any_file(tmp_path):
    _touch(tmp_path, "server.js", "app.js", "tests/browser_login_check.js")
    patterns = ["tests/browser_*_check.js"]
    assert _check(tmp_path, "server.js", patterns) == []
    assert _check(tmp_path, "app.js", patterns) == []


def test_path_pattern_is_anchored_at_the_project_root(tmp_path):
    _touch(tmp_path, "server.js", "sub/tests/grade_server_a.py")
    assert len(_check(tmp_path, "server.js", ["tests/grade_{stem}_*.py"])) == 1
    assert _check(tmp_path, "server.js", ["**/tests/grade_{stem}_*.py"]) == []


def test_star_stays_within_one_component_and_double_star_spans(tmp_path):
    _touch(tmp_path, "server.js", "tests/grade_server_x/deep.py", "tests/a/b/check_server.py")
    assert len(_check(tmp_path, "server.js", ["tests/grade_{stem}_*.py"])) == 1
    assert _check(tmp_path, "server.js", ["tests/**/check_{stem}.py"]) == []


def test_double_star_matches_zero_components(tmp_path):
    _touch(tmp_path, "server.js", "tests/check_server.py")
    assert _check(tmp_path, "server.js", ["tests/**/check_{stem}.py"]) == []
    _touch(tmp_path, "app.js", "suites/app")
    assert _check(tmp_path, "app.js", ["suites/{stem}/**"]) == []


def test_leading_double_star_finds_a_file_at_any_depth(tmp_path):
    _touch(tmp_path, "server.js", "a/b/c/grade_server.py", "a/b/c/grade_other.py")
    assert _check(tmp_path, "server.js", ["**/grade_{stem}.py"]) == []
    assert len(_check(tmp_path, "server.js", ["**/grade_{stem}.js"])) == 1


def test_name_and_ext_placeholders(tmp_path):
    _touch(tmp_path, "src/a.ts", "src/b.ts", "tests/snap/a.ts.snap", "tests/b.check.js")
    assert _check(tmp_path, "src/a.ts", ["tests/snap/{name}.snap"]) == []
    assert len(_check(tmp_path, "src/b.ts", ["tests/{stem}.check.{ext}"])) == 1
    _touch(tmp_path, "tests/b.check.ts")
    assert _check(tmp_path, "src/b.ts", ["tests/{stem}.check.{ext}"]) == []


def test_path_pattern_matches_files_outside_test_directories(tmp_path):
    _touch(tmp_path, "pkg/mod.py", "checks/mod_check.py")
    assert _check(tmp_path, "pkg/mod.py", ["checks/{stem}_check.py"], language="python") == []


def test_skipped_directories_are_not_searched(tmp_path):
    _touch(tmp_path, "server.js", "node_modules/tests/grade_server_a.py")
    assert len(_check(tmp_path, "server.js", ["**/grade_{stem}_*.py"])) == 1


# ---------- Name patterns (without "/") ----------

def test_name_pattern_found_in_a_test_directory_at_any_depth(tmp_path):
    _touch(tmp_path, "lib/util.js", "tests/unit/deep/util_check.js")
    assert _check(tmp_path, "lib/util.js", ["{stem}_check.js"]) == []


def test_name_pattern_found_in_the_same_directory(tmp_path):
    _touch(tmp_path, "lib/util.js", "lib/util.check.js")
    assert _check(tmp_path, "lib/util.js", ["{stem}.check.js"]) == []


def test_directory_with_a_matching_name_does_not_count(tmp_path):
    _touch(tmp_path, "lib/util.js")
    (tmp_path / "lib" / "util_check.js").mkdir()
    assert len(_check(tmp_path, "lib/util.js", ["{stem}_check.js"])) == 1


def test_name_pattern_elsewhere_does_not_count(tmp_path):
    _touch(tmp_path, "lib/util.js", "docs/util_check.js")
    assert len(_check(tmp_path, "lib/util.js", ["{stem}_check.js"])) == 1


def test_name_pattern_wildcards(tmp_path):
    _touch(tmp_path, "lib/util.js", "tests/util.behaviour.spec.mjs")
    assert _check(tmp_path, "lib/util.js", ["{stem}.*.spec.*"]) == []


def test_source_file_is_not_its_own_test(tmp_path):
    _touch(tmp_path, "lib/util.js")
    assert len(_check(tmp_path, "lib/util.js", ["{stem}.*"])) == 1
    assert len(_check(tmp_path, "lib/util.js", ["lib/{name}"])) == 1


def test_glob_characters_in_the_file_name_are_literal(tmp_path):
    _touch(tmp_path, "pages/[id].js", "pages/i.test.js", "tests/d.test.js")
    assert len(_check(tmp_path, "pages/[id].js", ["{stem}.test.js"])) == 1
    assert len(_check(tmp_path, "pages/[id].js", ["tests/{stem}.test.js"])) == 1
    _touch(tmp_path, "pages/[id].test.js", "tests/[id].spec.js")
    assert _check(tmp_path, "pages/[id].js", ["{stem}.test.js"]) == []
    assert _check(tmp_path, "pages/[id].js", ["tests/{stem}.spec.js"]) == []


# ---------- Replacing the defaults ----------

def test_configured_patterns_replace_the_language_defaults(tmp_path):
    _touch(tmp_path, "lib/util.js", "lib/util.test.js")
    assert TestCoverageChecker(tmp_path, "javascript", gitignore=None).check("lib/util.js") == []
    assert len(_check(tmp_path, "lib/util.js", ["tests/grade_{stem}_*.py"])) == 1
    assert _check(tmp_path, "lib/util.js", ["tests/grade_{stem}_*.py", "{stem}.test.{ext}"]) == []


def test_files_that_need_no_test_stay_exempt(tmp_path):
    _touch(tmp_path, "pkg/__init__.py", "types.d.ts", "README.md", "tests/test_x.py")
    assert _check(tmp_path, "pkg/__init__.py", ["nothing_{stem}.py"], language="python") == []
    assert _check(tmp_path, "types.d.ts", ["nothing_{stem}.ts"]) == []
    assert _check(tmp_path, "README.md", ["nothing_{stem}.md"]) == []
    assert _check(tmp_path, "tests/test_x.py", ["nothing_{stem}.py"], language="python") == []


def test_suggestion_names_the_first_pattern_filled_in(tmp_path):
    _touch(tmp_path, "lib/util.js")
    [violation] = _check(tmp_path, "lib/util.js", ["{stem}_check.js", "tests/grade_{stem}_*.py"])
    assert "util_check.js" in violation.suggestion


def test_refresh_sees_tests_added_later(tmp_path):
    _touch(tmp_path, "server.js")
    checker = TestCoverageChecker(tmp_path, "javascript", {"patterns": ["tests/grade_{stem}_*.py", "{stem}_check.js"]}, gitignore=None)
    assert len(checker.check("server.js")) == 1
    _touch(tmp_path, "tests/grade_server_a.py")
    checker.refresh()
    assert checker.check("server.js") == []


def test_refresh_sees_name_pattern_tests_added_later(tmp_path):
    _touch(tmp_path, "server.js")
    checker = TestCoverageChecker(tmp_path, "javascript", {"patterns": ["{stem}_check.js"]}, gitignore=None)
    assert len(checker.check("server.js")) == 1
    _touch(tmp_path, "tests/server_check.js")
    checker.refresh()
    assert checker.check("server.js") == []


def test_stale_index_is_rebuilt_once_when_nothing_matches(tmp_path):
    _touch(tmp_path, "server.js")
    checker = TestCoverageChecker(tmp_path, "javascript", {"patterns": ["tests/grade_{stem}_*.py", "{stem}_check.js"]}, gitignore=None)
    assert len(checker.check("server.js")) == 1
    _touch(tmp_path, "tests/grade_server_a.py")
    assert len(checker.check("server.js")) == 1  # the index is fresh, so it is not rebuilt yet
    checker._index_time -= checker.INDEX_MAX_AGE + 1
    assert checker.check("server.js") == []


# ---------- Validation ----------

INVALID = [
    "tests/grade_*.py",          # a string, not a list
    [],                          # empty list
    [3],                         # non-string item
    ["{stem}.py", None],         # one bad item invalidates the key
    [""],                        # empty pattern
    ["{stem}.{bad}.py"],         # unknown placeholder
    ["{}.py"],                   # unnamed placeholder
    ["{0}.py"],                  # positional placeholder
    ["{stem!r}.py"],             # conversion
    ["{stem:>3}.py"],            # format spec
    ["{stem.py"],                # unmatched brace
    ["stem}.py"],                # unmatched brace
]


@pytest.mark.parametrize("value", INVALID)
def test_direct_construction_with_invalid_patterns_uses_the_defaults(tmp_path, value):
    _touch(tmp_path, "lib/util.js", "lib/util.test.js")
    assert TestCoverageChecker(tmp_path, "javascript", {"patterns": value}, gitignore=None).check("lib/util.js") == []


def test_literal_braces_are_written_doubled(tmp_path):
    _touch(tmp_path, "lib/util.js", "tests/{x}_util.js")
    assert _check(tmp_path, "lib/util.js", ["{{x}}_{stem}.js"]) == []


def _project(tmp_path, rules):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    _touch(tmp_path, "server.js", "lib/util.js", "lib/util.test.js", "tests/grade_server_autostart.py")
    return Headrace(str(tmp_path), language="javascript")


def _coverage(guard, rel):
    return [v for v in guard.check_file(rel).violations if v.type == "test_presence"]


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


def test_rules_file_patterns_reach_check_file(tmp_path):
    guard = _project(tmp_path, 'test_presence:\n  patterns: ["tests/grade_{stem}_*.py"]\n')
    assert guard.config["test_presence"]["patterns"] == ["tests/grade_{stem}_*.py"]
    assert _coverage(guard, "server.js") == []
    assert len(_coverage(guard, "lib/util.js")) == 1


@pytest.mark.parametrize("value", ['"tests/grade_*.py"', "[]", "[3]", '["{stem}.{bad}.py"]', '["{stem"]',
                                   "{a: 1}", '["ok_{stem}.py", ""]'])
def test_rules_file_invalid_patterns_are_a_refusal(tmp_path, caplog, value):
    """The built-in patterns could take a file for a test that the written ones would not: a refusal of the rules
    file (design K1, line A1); the built-in rules apply beside its error"""
    with caplog.at_level("WARNING", logger="headrace"):
        guard = _project(tmp_path, f"test_presence:\n  severity: warning\n  patterns: {value}\n")
    assert "test_presence" not in guard.config
    assert any("would loosen the gate" in m and "(test_presence.patterns at line 3 is " in m
               for m in _warnings(caplog)), _warnings(caplog)


def test_rules_file_null_patterns_count_as_not_written(tmp_path, caplog):
    with caplog.at_level("WARNING", logger="headrace"):
        guard = _project(tmp_path, "test_presence:\n  patterns:\n")
        util = _coverage(guard, "lib/util.js")
    assert "patterns" not in guard.config["test_presence"]
    assert util == []
    assert not any("test_presence" in m for m in _warnings(caplog)), _warnings(caplog)
