"""What the documents say of the size check's 500 lines a file, held to the repository (the designer's Phase 1 of
2026-12-05, stream hygiene-1b): 500 lines is a warning, a signal to look at a file, not an order to split it.

The ledger of line counts that made changes move code out of a file because of its count is withdrawn, and the
CHANGELOG says so and why."""
from pathlib import Path

import _changelog
from _size_limits import limit
from headrace.config_enforcement import DEFAULT_GO_AHEAD_THRESHOLD
from headrace.core_score import SEVERITY_SCORES

ROOT = Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / "docs" / "CHANGELOG.md"
LEDGER = "tests/test_size_headroom.py"

WITHDRAWN = (f"`{LEDGER}`, which held every file of `src/headrace` above 480 lines to a ceiling that could only shrink, "
             "is withdrawn: a ledger of line counts made a change move code out of a file because of its count, not "
             "because the code had a responsibility of its own.")


def _unreleased() -> str:
    return _changelog.section("internal 0.1.3")


def test_the_changelog_says_the_ledger_of_line_counts_is_withdrawn_and_why():
    assert WITHDRAWN in _unreleased()


def test_the_ledger_is_gone():
    assert not (ROOT / LEDGER).exists()


def test_no_document_or_test_names_the_ledger_but_the_sentence_that_withdraws_it():
    """README, docs/ and the Python files of src/, tests/ and scripts/: the ledger's name stands in the CHANGELOG's
    sentence and in this file alone"""
    files = [ROOT / "README.md", *sorted((ROOT / "docs").rglob("*.md")),
             *(path for part in ("src", "tests", "scripts") for path in sorted((ROOT / part).rglob("*.py")))]
    naming = []
    for path in files:
        if path == Path(__file__).resolve():
            continue
        text = path.read_text(encoding="utf-8")
        if path == CHANGELOG:
            text = text.replace(WITHDRAWN, "")
        if "test_size_headroom" in text:
            naming.append(path.relative_to(ROOT).as_posix())
    assert naming == []


# ---------- GUIDE: what 500 lines is, and what the self-check covers (point 1 of hygiene-1b) ----------

README = ROOT / "docs/GUIDE.md"
# design A: each language's own file limit, named by the section that lists them
WHAT_500_IS = ("A file over its language's file limit (CONFIG.md, section 4, the built-in limits by language) is a "
               "warning by default (`size.severity`), worth 10 points of the 60 at which a file fails: a signal to look "
               "at the file, not an order to split it")
SELF_CHECK_COVERS = (
    "Headrace checks itself: `headrace check .` on this repository has no error and passes, and gives no finding, "
    "other than a finding of the three size limits or of their early signals, that the table of pinned findings, "
    "`tests/_self_check_pins.py`, does not hold (the table holds none). That check reads "
    "the Python files of the repository's own code (the scope below) with the checks the built-in defaults run but "
    "the test-file check, which the repository's rules file switches off for its own code (below); the "
    "forbidden patterns and unused imports, off by default, do not run, and the duplicate name check compares the "
    "public top-level functions of files that are not test files (methods, nested functions, names with a leading "
    "underscore and `test_*` functions take no part), while the duplicate body check compares the bodies of the "
    "functions of at least 8 lines and 40 tokens, methods, private and nested functions included, of the files that "
    "take part in it: not test files, generated files, or the files below a top-level directory such as `examples/` "
    "(the example script among them). A count over its size limit is an info within the range above the limit, "
    f"worth {SEVERITY_SCORES['info']} points, and beyond it a warning by default, worth {SEVERITY_SCORES['warning']} "
    f"points of the {DEFAULT_GO_AHEAD_THRESHOLD} at which a file fails: {limit('python'):,} lines a Python file is a "
    "signal to look at the file, not an order to split it.")  # design A: Python's built-in file limit, the points and
# the threshold asked of the product


def _readme() -> str:
    return " ".join(README.read_text(encoding="utf-8").split())


def test_the_readme_says_what_500_lines_is_where_it_tells_how_a_file_grows():
    assert WHAT_500_IS in _readme()
    assert "stays within 500 lines" not in _readme()


def test_the_readme_says_what_the_self_check_covers():
    assert SELF_CHECK_COVERS in _readme()


def test_a_file_over_its_limit_is_a_warning_of_10_points_and_a_file_fails_at_60(tmp_path):
    """Above the range of Python's file limit (design A: asked of the product), a warning of 10 points"""
    from headrace import Headrace
    from headrace.config_enforcement import DEFAULT_GO_AHEAD_THRESHOLD
    from _size_limits import over
    (tmp_path / "big.py").write_text("x = 1\n" * over("python"), encoding="utf-8")
    result = Headrace(str(tmp_path), language="python").check_file("big.py")
    size = [violation for violation in result.violations if violation.type == "size"]
    assert [violation.severity for violation in size] == ["warning"]
    assert result.score_points.get("size") == 10 and result.go_ahead
    assert DEFAULT_GO_AHEAD_THRESHOLD == 60


def test_forbidden_patterns_and_unused_imports_are_off_by_default():
    from headrace.config_keys import row
    assert row("forbidden_patterns.dangerous_calls").default is False
    assert row("unused_imports.enabled").default is False


def test_the_duplicate_name_check_compares_public_top_level_functions_of_files_that_are_not_tests(tmp_path):
    from headrace import Headrace
    code = ("def shared():\n    pass\n\n\ndef _private():\n    pass\n\n\ndef test_same():\n    pass\n\n\n"
            "def outer():\n    def inner():\n        pass\n    return inner\n\n\n"
            "class Box:\n    def method(self):\n        pass\n")
    for name in ("alpha.py", "beta.py"):
        (tmp_path / name).write_text(code.replace("outer", f"outer_{name[0]}").replace("Box", f"Box{name[0]}"),
                                     encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_gamma.py").write_text("def helper_in_tests():\n    pass\n", encoding="utf-8")
    (tmp_path / "delta.py").write_text("def helper_in_tests():\n    pass\n", encoding="utf-8")
    guard = Headrace(str(tmp_path), language="python")
    messages = [violation.message for violation in guard.check_file("alpha.py").violations
                if violation.type == "duplication"]
    assert len(messages) == 1 and "'shared'" in messages[0], messages
    assert [violation for violation in guard.check_file("delta.py").violations if violation.type == "duplication"] == []


def test_the_duplicate_body_check_takes_methods_private_and_nested_functions_but_not_a_copy_below_examples(tmp_path):
    from headrace import Headrace
    from headrace.config_keys import row
    assert (row("duplication.content.min_lines").default, row("duplication.content.min_tokens").default,
            row("duplication.content.include_tests").default) == (8, 40, False)
    body = "".join(f"        total = total + value * {n} - other // {n + 1}\n" for n in range(8))
    code = (f"class Box:\n    def _load(self, value, other):\n        total = 0\n{body}        return total\n\n\n"
            f"def outer(value, other):\n    def _inner():\n        total = 0\n{body.replace('        ', '        ')}"
            "        return total\n    return _inner\n")
    for name in ("alpha.py", "beta.py"):
        (tmp_path / name).write_text(code.replace("Box", f"Box{name[0]}").replace("outer", f"outer_{name[0]}"),
                                     encoding="utf-8")
    (tmp_path / "examples").mkdir()
    (tmp_path / "examples" / "demo.py").write_text(code.replace("Box", "BoxE").replace("outer", "outer_e"),
                                                   encoding="utf-8")
    found = [violation.message for violation in Headrace(str(tmp_path), language="python").check_file("alpha.py").violations
             if violation.type == "duplicate_content"]
    assert any("_load" in message for message in found) and any("_inner" in message for message in found), found
    # a copy below examples/ takes no part (content_hash.NO_PART_DIRECTORIES); that test files take no part is held
    # by tests/test_content_duplication.py::test_test_functions_of_a_source_file_do_not_pair_with_each_other_by_default
    assert not any("examples/" in message for message in found), found
