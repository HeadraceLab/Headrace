"""size.overrides in the checks (design A6 rulings 6-8 and 19): the first entry whose pattern matches the checked
path gives the file its size settings, the top-level size with the entry's keys laid over it; a size violation
produced under an override names the pattern."""
import pytest

from headrace import Headrace
from headrace.checkers.size import SizeChecker
from _timing import fastest as _best

SUFFIX = "; set by size.overrides 'tests/**'"


def _lines(n):
    return "x = 1\n" * n


def _function(body_lines, name="f"):
    return f"def {name}():\n" + "    x = 1\n" * body_lines


def _sizes(violations):
    return [(v.message, v.severity) for v in violations if v.type == "size"]


# ---------- Ruling 19: SizeChecker on its own, and for_path ----------

TOP = {"max_file_lines": 10, "max_function_lines": 5, "max_class_methods": 2,
       "overrides": [{"pattern": "tests/**", "max_file_lines": 20}]}


def test_size_checker_on_its_own_ignores_overrides():
    assert _sizes(SizeChecker(dict(TOP)).check_file_lines(_lines(15), "tests/a.py")) == [
        ("file exceeds 10 lines (15 lines)", "warning")]


def test_for_path_without_a_match_is_the_checker_itself():
    checker = SizeChecker(dict(TOP))
    assert checker.for_path("src/a.py") == (checker, None)


def test_for_path_gives_the_file_its_settings_and_the_pattern():
    checker = SizeChecker(dict(TOP))
    sized, pattern = checker.for_path("tests/a.py")
    assert pattern == "tests/**"
    assert sized.thresholds() == {"max_file_lines": 20, "max_function_lines": 5, "max_class_methods": 2,
                                  "warn_file_lines": None, "warn_function_lines": None, "range_percent": 10}
    # Cached per entry
    assert checker.for_path("tests/b/c.py")[0] is sized


def test_for_path_without_overrides_or_with_an_empty_list():
    for config in ({}, {"overrides": []}, {"overrides": None}):
        checker = SizeChecker(config)
        assert checker.for_path("tests/a.py") == (checker, None)


# ---------- Ruling 6: the first matching entry ----------

def test_the_first_matching_entry_applies():
    checker = SizeChecker({"overrides": [{"pattern": "tests/unit/**", "max_file_lines": 700},
                                         {"pattern": "tests/**", "max_file_lines": 1000}]})
    assert checker.for_path("tests/unit/a.py")[0].max_file_lines == 700
    assert checker.for_path("tests/unit/a.py")[1] == "tests/unit/**"
    assert checker.for_path("tests/b.py")[0].max_file_lines == 1000


@pytest.mark.parametrize("pattern,path,matches", [
    ("**/__tests__/**", "packages/react/src/__tests__/a.js", True),
    ("**/*.test.ts", "src/x/a.test.ts", True),
    ("**/*_test.go", "pkg/a_test.go", True),
    ("tests", "tests/a/b.py", True),
    ("test_*.py", "tests/test_a.py", False),
    ("tests/**, docs/**", "tests/a.py", False),
])
def test_patterns_match_as_layer_and_exemption_patterns_do(pattern, path, matches):
    checker = SizeChecker({"overrides": [{"pattern": pattern, "max_file_lines": 1000}]})
    assert (checker.for_path(path)[1] == pattern) is matches


def test_entry_keys_are_laid_over_the_top_level_key_by_key():
    checker = SizeChecker({"max_file_lines": 300, "warn_file_lines": 250, "max_function_lines": 40,
                           "severity": {"file": "error"}, "container_severity": "warning",
                           "overrides": [{"pattern": "tests/**", "max_function_lines": 80, "severity": "info"}]})
    sized = checker.for_path("tests/a.py")[0]
    assert (sized.max_file_lines, sized.warn_file_lines, sized.max_function_lines) == (300, 250, 80)
    assert sized.severities == {"file": "info", "function": "info", "class": "info", "nesting": "info"}
    assert sized.container_severity == "warning"


def test_a_severity_mapping_of_an_entry_replaces_the_top_level_one_whole():
    checker = SizeChecker({"severity": "error", "overrides": [{"pattern": "t/**", "severity": {"function": "info"}}]})
    assert checker.for_path("t/a.py")[0].severities == {"file": "warning", "function": "info", "class": "warning",
                                                                 "nesting": "warning"}


def test_an_inherited_soft_threshold_not_below_the_entry_limit_does_not_apply():
    checker = SizeChecker({"warn_file_lines": 400, "overrides": [{"pattern": "t/**", "max_file_lines": 300}]})
    assert checker.for_path("t/a.py")[0].warn_file_lines is None


def test_keys_an_entry_does_not_read_are_not_laid_over():
    checker = SizeChecker({"overrides": [{"pattern": "t/**", "reason": "r", "max_file_line": 3}]})
    assert checker.for_path("t/a.py")[0].thresholds() == SizeChecker({}).thresholds()


# ---------- Ruling 8: the messages name the pattern ----------

def test_every_size_message_under_an_override_names_the_pattern():
    checker = SizeChecker({"overrides": [{"pattern": "tests/**", "max_file_lines": 10, "warn_file_lines": 8,
                                          "max_function_lines": 5, "warn_function_lines": 3,
                                          "max_class_methods": 1}]})
    sized = checker.for_path("tests/a.py")[0]
    assert _sizes(sized.check_file_lines(_lines(12), "tests/a.py")) == [  # above the range (11)
        ("file exceeds 10 lines (12 lines)" + SUFFIX, "warning")]
    assert _sizes(sized.check_file_lines(_lines(11), "tests/a.py")) == [  # within it
        ("file exceeds 10 lines (11 lines)" + SUFFIX, "info")]
    assert _sizes(sized.check_file_lines(_lines(9), "tests/a.py")) == [
        ("file exceeds 8 lines (9 lines); the limit is 10" + SUFFIX, "info")]
    assert _sizes(sized.check_function_lengths([("f", 1, 7)], "tests/a.py")) == [
        ("function 'f' exceeds 5 lines (7 lines)" + SUFFIX, "warning")]
    assert _sizes(sized.check_function_lengths([("f", 1, 4)], "tests/a.py")) == [
        ("function 'f' exceeds 3 lines (4 lines); the limit is 5" + SUFFIX, "info")]
    assert _sizes(sized.check_function_lengths([("f", 1, 20, 2, 7)], "tests/a.py")) == [
        ("function 'f' has 7 lines of its own (20 lines in all, 2 nested functions) and exceeds 5 lines" + SUFFIX,
         "warning"),
        ("container function 'f' spans 20 lines and defines 2 nested functions" + SUFFIX, "info")]
    code = "class A:\n    def a(self):\n        pass\n    def b(self):\n        pass\n"
    assert _sizes(sized.check(code, file_path="tests/a.py")) == [
        ("class 'A' exceeds 1 method (2 methods)" + SUFFIX, "warning")]


def test_messages_without_an_override_are_unchanged():
    checker = SizeChecker({"max_file_lines": 10, "overrides": [{"pattern": "tests/**", "max_file_lines": 20}]})
    assert _sizes(checker.for_path("src/a.py")[0].check_file_lines(_lines(12), "src/a.py")) == [
        ("file exceeds 10 lines (12 lines)", "warning")]


# ---------- Rework R2-4: the pattern is named only when the entry sets what the message is about ----------

R24_TOP = {"max_file_lines": 10, "warn_file_lines": 8, "max_function_lines": 5, "warn_function_lines": 3,
           "max_class_methods": 1}
R24_CLASS = "class A:\n    def a(self):\n        pass\n    def b(self):\n        pass\n"


def _r24_messages(entry):
    """The messages of each kind of size violation for tests/a.py under an entry (keys laid over R24_TOP), in the
    order: file limit, file soft, function limit, function soft, container own lines, container note, class"""
    sized = SizeChecker(dict(R24_TOP, overrides=[dict(entry, pattern="tests/**")])).for_path("tests/a.py")[0]
    limits = sized.thresholds()
    found = sized.check_file_lines(_lines(limits["max_file_lines"] + 1), "tests/a.py")
    found += sized.check_file_lines(_lines(limits["warn_file_lines"] + 1), "tests/a.py")
    found += sized.check_function_lengths([("f", 1, limits["max_function_lines"] + 2)], "tests/a.py")
    found += sized.check_function_lengths([("f", 1, limits["warn_function_lines"] + 1)], "tests/a.py")
    found += sized.check_function_lengths([("f", 1, 40, 2, limits["max_function_lines"] + 2)], "tests/a.py")
    found += sized.check(R24_CLASS, file_path="tests/a.py")
    return [v.message.endswith(SUFFIX) for v in found if v.type == "size"]


@pytest.mark.parametrize("entry, named", [
    ({}, [False] * 7),
    ({"reason": "generated"}, [False] * 7),
    ({"max_file_lines": 12}, [True, True, False, False, False, False, False]),
    ({"warn_file_lines": 9}, [False, True, False, False, False, False, False]),
    ({"max_function_lines": 6}, [False, False, True, True, True, True, False]),
    ({"warn_function_lines": 4}, [False, False, False, True, False, False, False]),
    ({"container_severity": "warning"}, [False, False, False, False, False, True, False]),
    ({"max_class_methods": 1}, [False, False, False, False, False, False, True]),
    ({"severity": "error"}, [True, False, True, False, True, False, True]),
    ({"severity": {"file": "error"}}, [True, False, True, False, True, False, True]),
])
def test_the_pattern_is_named_only_when_the_entry_sets_what_the_message_is_about(entry, named):
    assert _r24_messages(entry) == named


def test_an_entry_that_sets_nothing_still_takes_its_files(tmp_path):
    # an entry with its pattern and reason alone (a wrong severity, which set nothing here, is a refusal of the rules
    # file: design K1, line A1)
    rules = ("size:\n  max_file_lines: 30\n  max_function_lines: 10\n  overrides:\n"
             "    - pattern: 'src/**'\n      reason: sets no key\n")
    guard = _project(tmp_path, {"src/app/big.py": _lines(52) + _function(21)}, rules=rules)
    result = guard.check_file("src/app/big.py")
    assert sorted(m for m, _ in _sizes(result.violations)) == [
        "file exceeds 30 lines (74 lines)", "function 'f' exceeds 10 lines (22 lines)"]
    assert result.thresholds["override"] == "src/**"


# ---------- Rework R2-3: the patterns are compiled once, when the checker is made ----------

def test_the_patterns_are_compiled_when_the_rules_are_loaded(monkeypatch):
    import headrace.checkers.path_globs as path_globs
    checker = SizeChecker({"overrides": [{"pattern": f"nomatch{i}/**", "max_file_lines": 9} for i in range(3)]
                          + [{"pattern": "tests/**", "max_file_lines": 20}]})

    def refused(*_args, **_kwargs):
        raise AssertionError("a pattern compiled or matched through the shared cache after loading")
    monkeypatch.setattr(path_globs, "compile_glob", refused)
    monkeypatch.setattr(path_globs, "glob_match", refused)
    import headrace.checkers.size as size
    monkeypatch.setattr(size, "glob_match", refused, raising=False)
    assert checker.for_path("tests/a.py")[1] == "tests/**"
    assert checker.for_path("./tests//b.py")[1] == "tests/**"
    assert checker.for_path("src/a.py") == (checker, None)


def test_many_entries_cost_the_same_per_entry():
    """The house rule: for_path over the same paths with four times as many entries (4,000, beyond the 1,024 patterns
    of the shared glob cache, against 1,000) takes at most 8 times as long (fastest of five, floor 100 ms)"""
    paths = [f"src/pkg{i % 17}/module_{i}.py" for i in range(200)]

    def cost(entries):
        checker = SizeChecker({"overrides": [{"pattern": f"nomatch{i}/**", "max_file_lines": 9}
                                             for i in range(entries)]})
        return _best(lambda: [checker.for_path(path) for path in paths])
    small, large = cost(1000), cost(4000)
    assert large <= 8 * max(small, 0.1), (small, large)


def test_an_entry_sets_the_level_of_the_container_note():
    checker = SizeChecker({"max_function_lines": 5, "container_severity": "info",
                           "overrides": [{"pattern": "tests/**", "container_severity": "error"}]})
    assert checker.for_path("tests/a.py")[0].container_severity == "error"
    assert _sizes(checker.for_path("tests/a.py")[0].check_function_lengths([("f", 1, 40, 2, 3)], "tests/a.py")) == [
        ("container function 'f' spans 40 lines and defines 2 nested functions" + SUFFIX, "error")]
    assert _sizes(checker.for_path("src/a.py")[0].check_function_lengths([("f", 1, 40, 2, 3)], "src/a.py")) == [
        ("container function 'f' spans 40 lines and defines 2 nested functions", "info")]


# ---------- Rulings 6 and 7: every entry point, every language ----------

RULES = ("size:\n  max_file_lines: 10\n  max_function_lines: 5\n  overrides:\n"
         "    - pattern: 'tests/**'\n      max_file_lines: 20\n      max_function_lines: 8\n")


def _project(tmp_path, files, rules=RULES, language="python"):
    (tmp_path / ".headrace").mkdir(exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    return Headrace(str(tmp_path), language=language)


def test_check_file_uses_the_settings_of_the_file(tmp_path):
    code = _function(6) + _lines(8)
    guard = _project(tmp_path, {"tests/test_a.py": code, "src/a.py": code})
    assert _sizes(guard.check_file("tests/test_a.py").violations) == []
    assert sorted(_sizes(guard.check_file("src/a.py").violations)) == [
        ("file exceeds 10 lines (15 lines)", "warning"), ("function 'f' exceeds 5 lines (7 lines)", "warning")]


def test_check_new_code_matches_the_path_given(tmp_path):
    guard = _project(tmp_path, {"src/a.py": "x = 1\n"})
    assert _sizes(guard.check_new_code("tests/new.py", _lines(25)).violations) == [
        ("file exceeds 20 lines (25 lines)" + SUFFIX, "warning")]
    assert _sizes(guard.check_new_code("./tests/new.py", _lines(15)).violations) == []
    assert _sizes(guard.check_new_code("src/new.py", _lines(15)).violations) == [
        ("file exceeds 10 lines (15 lines)", "warning")]


def test_the_python_parse_error_path_counts_against_the_file_settings(tmp_path):
    broken = "def f(:\n" + _lines(14)
    guard = _project(tmp_path, {"tests/test_a.py": broken, "src/a.py": broken})
    assert _sizes(guard.check_file("tests/test_a.py").violations) == []
    assert _sizes(guard.check_file("src/a.py").violations) == [("file exceeds 10 lines (15 lines)", "warning")]


def test_a_generated_file_gets_the_file_length_of_its_settings(tmp_path):
    code = "# Code generated by protoc. DO NOT EDIT.\n" + _lines(24)
    guard = _project(tmp_path, {"tests/gen_pb2.py": code})
    assert _sizes(guard.check_file("tests/gen_pb2.py").violations) == [
        ("file exceeds 20 lines (25 lines)" + SUFFIX, "warning")]


def test_the_settings_apply_in_every_language(tmp_path):
    code = "const x = 1;\n" * 15
    guard = _project(tmp_path, {"package.json": "{}\n", "tests/a.test.js": code, "src/a.js": code},
                     language="javascript")
    assert _sizes(guard.check_file("tests/a.test.js").violations) == []
    assert _sizes(guard.check_file("src/a.js").violations) == [("file exceeds 10 lines (15 lines)", "warning")]


def test_an_r_document_counts_its_r_chunks_against_its_settings(tmp_path):
    chunk = "```{r}\n" + "x <- 1\n" * 14 + "```\n"
    rules = ("size:\n  max_file_lines: 10\n  overrides:\n    - pattern: 'book/**'\n      max_file_lines: 12\n")
    guard = _project(tmp_path, {"book/a.Rmd": "Some prose.\n" * 40 + chunk}, rules=rules, language="r")
    assert _sizes(guard.check_file("book/a.Rmd").violations) == [
        ("file exceeds 12 lines (14 lines); set by size.overrides 'book/**'", "warning")]
