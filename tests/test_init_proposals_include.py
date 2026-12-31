"""init proposes no entry for a directory under include/ (the designer's note on reading 19 of 2026-11-30): in a C++
project, a directory with a path element named `include` holds public headers, so the test-files proposal names none
of its files, by the directory or one by one (naming the directory's headers one by one instead, as the cover rule
otherwise would, made seven entries of one on googletest), and counts none of them, although the mark that makes a
directory named gtest (or test, ...) hold test files in a check stays as it is. The rule: a path element named
`include` above the directory whose name makes the mark, for the C++ family (json's tests/abi/include/... lies
inside its test directory and stays); a project of another family is unchanged."""
from headrace import Headrace
from headrace.checkers.base import is_test_path
from headrace.checkers.path_globs import glob_match
from proposal_projects import FAMILIES, write

import _changelog

from proposal_projects import BIG  # noqa: E402  (past every family's range, design A)


def _patterns(root, proposal="test_files_size"):
    answer = Headrace(str(root)).generate_rules()
    items = [item for item in answer.get("proposals", []) if item["proposal"] == proposal]
    return [entry["pattern"] for item in items for entry in item["entries"]]


def _include_directories(patterns):
    """the entries with a path element named include, of a directory (<dir>/**) or of a file"""
    return [pattern for pattern in patterns if "include" in pattern.split("/")[:-1]]


def _named(patterns, path):
    return any(glob_match(pattern, path) for pattern in patterns)


def _cpp(root):
    write(root, "CMakeLists.txt", "cmake_minimum_required(VERSION 3.10)\n")
    write(root, "src/core.cc", "int core = 1;\n")
    write(root, "lib/test/big_suite.cc", FAMILIES["cpp"].write(BIG))
    return root


def test_no_entry_names_a_gtest_directory_under_include(tmp_path):
    """googletest's own layout: googletest/include/gtest/ holds the library's public headers"""
    root = _cpp(tmp_path / "p")
    write(root, "googletest/include/gtest/gtest.h", FAMILIES["cpp"].write(BIG))
    write(root, "googletest/include/gtest/gtest-spi.h", "int spi = 1;\n")
    patterns = _patterns(root)
    assert not _include_directories(patterns) and "**/gtest/**" not in patterns, patterns
    assert _named(patterns, "lib/test/big_suite.cc"), patterns


def test_an_include_element_anywhere_above_or_at_the_directory(tmp_path):
    root = _cpp(tmp_path / "p")
    write(root, "include/tests/big.h", FAMILIES["cpp"].write(BIG))
    write(root, "pkg/include/detail/unittest/big.h", FAMILIES["cpp"].write(BIG))
    patterns = _patterns(root)
    assert not _include_directories(patterns), patterns


def test_the_gtest_mark_itself_stays(tmp_path):
    assert is_test_path("googletest/include/gtest/gtest.h")
    assert is_test_path("include/gtest/internal/gtest-port.h")


def test_a_project_of_another_family_keeps_its_entry(tmp_path):
    root = tmp_path / "p"
    write(root, "pyproject.toml", "[project]\nname = 'shop'\n")
    write(root, "shop/core.py", "VALUE = 1\n")
    write(root, "pkg/include/tests/check_core.py", FAMILIES["python"].write(BIG))
    assert _patterns(root) == ["pkg/include/tests/**"]


def test_an_include_inside_the_test_directory_is_a_test_file(tmp_path):
    """json's layout: tests/abi/include/nlohmann/ is test support inside tests/, and tests/** stays one entry"""
    root = _cpp(tmp_path / "p")
    write(root, "tests/src/unit.cc", FAMILIES["cpp"].write(BIG))
    write(root, "tests/abi/include/nlohmann/json_v3.hpp", "int v3 = 1;\n")
    patterns = _patterns(root)
    assert "tests/**" in patterns, patterns


def test_a_directory_named_like_include_is_not_include(tmp_path):
    """only an element named exactly include: single_include, includes and Include do not count"""
    root = _cpp(tmp_path / "p")
    write(root, "single_include/tests/big.h", FAMILIES["cpp"].write(BIG))
    write(root, "includes/test/big.h", FAMILIES["cpp"].write(BIG))
    patterns = _patterns(root)
    assert _named(patterns, "single_include/tests/big.h") and _named(patterns, "includes/test/big.h"), patterns
    assert not _include_directories(patterns), patterns


def test_the_headers_are_not_counted_and_a_first_check_still_reports_them(tmp_path):
    """the proposal's note counts the test files without the public headers, and the header's size finding is not
    turned into info by any entry"""
    import json
    from conformance.entry_calls import cli
    root = _cpp(tmp_path / "p")
    write(root, "googletest/include/gtest/gtest.h", FAMILIES["cpp"].write(BIG))
    answer = Headrace(str(root)).generate_rules()
    item = next(item for item in answer["proposals"] if item["proposal"] == "test_files_size")
    assert (item["files"], item["findings"]) == (1, 1), item  # lib/test alone; main: (2, 2)
    cli(root, "init", "--force", ".")
    found = json.loads(cli(root, "check", "googletest/include/gtest/gtest.h", "--format", "json")[1])
    assert [v["severity"] for v in found["violations"] if v["type"] == "size"] == ["warning"], found


def test_config_md_and_the_changelog_say_it():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    config = " ".join((root / "CONFIG.md").read_text(encoding="utf-8").split())
    assert "a file there that only the directory makes a test file (`gtest.h`) is a public header, named by no entry and " \
        "not counted" in config and "a file there that is a test by its own name is still named: by its name form " \
        "(`a_unittest.cc`)" in config
    changed = _changelog.since("internal 0.1.2", "Changed")
    assert "- `headrace init` (and `generate_rules`) proposes no entry for test files below a C++ directory named " \
        "`include`" in changed
