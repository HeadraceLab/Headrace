"""The lead's invariant for R19 (M1 of the review of answers-small, 2026-11-30): init's test-files proposal takes out
only the files that nothing but a test directory below `include` makes test files (public headers); for every other
file the proposal is main's. "Main's" is the proposal with the R19 rule switched off, computed on the same project,
not a frozen list: every scanned file the rule does not take out is named by an entry exactly when main names it, a
file it takes out is named by none, and no entry is a test directory below `include`. The projects: the reviewer's
two (a test by its name inside include/gtest), tests/include/gtest/ and a googletest vendored under a test directory
(the outermost test directory decides), and `Include` written in another case (compared as the C++ rule compares
the test directory's name: lower-cased)."""
import pytest

from headrace import Headrace, config_proposal_marks
from headrace.checkers.path_globs import glob_match
from proposal_projects import FAMILIES, write

from proposal_projects import BIG as _BIG  # noqa: E402  (design A)
BIG = FAMILIES["cpp"].write(_BIG)
SMALL = "int small = 1;\n"


def _project(root, files):
    write(root, "CMakeLists.txt", "cmake_minimum_required(VERSION 3.10)\n")
    write(root, "src/core.cc", SMALL)
    for rel, text in files.items():
        write(root, rel, text)
    return root


def _proposal(root):
    """the test-files entries and the scanned files"""
    guard = Headrace(str(root))
    items = [item for item in guard.generate_rules().get("proposals", []) if item["proposal"] == "test_files_size"]
    patterns = [entry["pattern"] for item in items for entry in item["entries"]]
    return patterns, config_proposal_marks.project_marks(guard).files


def _named(patterns, path):
    return any(glob_match(pattern, path) for pattern in patterns)


def _main_proposal(root, monkeypatch):
    with monkeypatch.context() as patched:
        patched.setattr(config_proposal_marks, "public_header", lambda path, language: False)
        patched.setattr(config_proposal_marks, "below_public_headers", lambda directory, language: False,
                        raising=False)
        return _proposal(root)


def _taken_out(path):
    return config_proposal_marks.public_header(path, "cpp" if path.endswith((".h", ".cc", ".hpp")) else None)


def _holds_the_invariant(root, monkeypatch):
    main, _ = _main_proposal(root, monkeypatch)
    head, files = _proposal(root)
    differ = [path for path in files if not _taken_out(path) and _named(head, path) != _named(main, path)]
    named_out = [path for path in files if _taken_out(path) and _named(head, path)]
    include_dirs = [pattern for pattern in head if pattern.endswith("/**")
                    and config_proposal_marks.below_public_headers(pattern[:-3], "cpp")]
    assert (differ, named_out, include_dirs) == ([], [], []), (main, head)
    return main, head


REVIEWER_1 = {"include/gtest/gtest.h": BIG, "include/gtest/internal/port.h": BIG, "include/gtest/a_unittest.cc": BIG,
              "lib/Include/gtest/z.h": BIG, "lib/Include/test/y.h": BIG, "tests/include/helper.h": BIG,
              "tests/t_test.cc": BIG, "src/include/x/api.h": BIG, "src/b_unittest.cc": BIG}
REVIEWER_2 = {"include/gtest/a_unittest.cc": BIG, **{f"src/m{n}/b{n}_unittest.cc": BIG for n in range(1, 13)}}
NESTED = {"tests/include/gtest/x.h": BIG, "tests/t_test.cc": BIG,
          "test/googletest/googletest/include/gtest/gtest.h": BIG, "test/googletest/googletest/src/gtest.cc": BIG}
GOOGLETEST = {"googletest/include/gtest/gtest.h": BIG, "googletest/include/gtest/gtest-spi.h": SMALL,
              "googletest/test/gtest_unittest.cc": BIG}
# M1b of the second look: more test-named headers with findings below one include/<test dir> than single entries
TWELVE_HEADERS = {**{f"include/gtest/h{n}-test.h": BIG for n in range(1, 13)}, "include/gtest/plain.h": BIG,
                  "src/k-test.cc": BIG}


@pytest.mark.parametrize("files", [REVIEWER_1, REVIEWER_2, NESTED, GOOGLETEST, TWELVE_HEADERS],
                         ids=["reviewer-1", "reviewer-2", "nested-under-tests", "googletest", "twelve-headers"])
def test_the_proposal_is_main_s_but_for_the_public_headers(tmp_path, monkeypatch, files):
    _holds_the_invariant(_project(tmp_path / "p", files), monkeypatch)


def test_a_test_named_file_inside_include_gtest_keeps_its_name_form(tmp_path, monkeypatch):
    """the reviewer's second project: main writes include/gtest/** and **/*_unittest.cc; the head writes the name form
    alone, which still names include/gtest/a_unittest.cc, and no single file"""
    main, head = _holds_the_invariant(_project(tmp_path / "p", REVIEWER_2), monkeypatch)
    assert main == ["include/gtest/**", "**/*_unittest.cc"] and head == ["**/*_unittest.cc"], (main, head)


def test_every_test_named_header_is_named_whatever_their_count(tmp_path, monkeypatch):
    """M1b: twelve headers that are tests by their own names below include/gtest, more than the ten single entries a
    proposal writes, are all named, plain.h (a test by the directory alone) by no entry"""
    main, head = _holds_the_invariant(_project(tmp_path / "p", TWELVE_HEADERS), monkeypatch)
    assert all(_named(head, f"include/gtest/h{n}-test.h") for n in range(1, 13)), head
    assert not _named(head, "include/gtest/plain.h") and _named(head, "src/k-test.cc"), head


def test_ten_test_named_headers_keep_their_single_entries(tmp_path, monkeypatch):
    """the header forms are written only where single entries do not name every such header: with ten, each has its
    own entry, as googletest's gtest-param-test.h has"""
    files = {**{f"include/gtest/h{n}-test.h": BIG for n in range(1, 11)}, "include/gtest/plain.h": BIG}
    main, head = _holds_the_invariant(_project(tmp_path / "p", files), monkeypatch)
    assert sorted(head) == sorted(f"include/gtest/h{n}-test.h" for n in range(1, 11)), head


def test_the_header_form_names_nothing_outside_the_test_directory_below_include(tmp_path, monkeypatch):
    """a test-named header elsewhere keeps the single entry main gives it: the form is confined to include/gtest"""
    files = {**TWELVE_HEADERS, "src/other/o-test.h": BIG}
    main, head = _holds_the_invariant(_project(tmp_path / "p", files), monkeypatch)
    assert "src/other/o-test.h" in main and "src/other/o-test.h" in head, (main, head)
    assert "include/gtest/**/*-test.h" in head, head


def test_the_outermost_test_directory_decides(tmp_path, monkeypatch):
    """include inside a test directory is part of the tests, at any depth below it"""
    assert not config_proposal_marks.below_public_headers("tests/include/gtest", "cpp")
    assert not config_proposal_marks.below_public_headers("test/googletest/googletest/include/gtest", "cpp")
    assert config_proposal_marks.below_public_headers("googletest/include/gtest/internal", "cpp")
    main, head = _holds_the_invariant(_project(tmp_path / "p", NESTED), monkeypatch)
    assert _named(head, "tests/include/gtest/x.h") and _named(head, "test/googletest/googletest/include/gtest/gtest.h")


def test_include_is_compared_as_the_test_directory_s_name_is(tmp_path):
    """the C++ rule lower-cases a directory's name (GTest marks as gtest does), and include is read the same way"""
    from headrace.checkers.base import is_test_path
    assert is_test_path("lib/Include/GTest/z.h")
    assert config_proposal_marks.below_public_headers("lib/Include/GTest", "cpp")
    assert config_proposal_marks.public_header("lib/INCLUDE/gtest/z.h", "cpp")


# ---------- I2 of the second look: the two sentences say how such a file is named ----------

def _flat(text):
    return " ".join(text.split())


CONFIG_NAMED = ("a file there that is a test by its own name is still named: by its name form (`a_unittest.cc`), by a "
                "single entry (`gtest-param-test.h`), or, when single entries do not name every test file with a "
                "finding, by a name form below its test directory (`include/gtest/**/*-test.h`)")
CHANGELOG_NAMED = ("while a file there that is a test by its own name (`a_unittest.cc`, `gtest-param-test.h`) is still "
                   "named: by its name form, by a single entry, or, when single entries do not name every test file "
                   "with a finding, by a name form below its test directory (`include/gtest/**/*-test.h`)")


def test_i2_the_documents_say_how_a_test_named_file_below_include_is_named(tmp_path):
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    config = _flat((root / "CONFIG.md").read_text(encoding="utf-8"))
    changelog = _flat((root / "docs" / "CHANGELOG.md").read_text(encoding="utf-8"))
    assert CONFIG_NAMED in config and "keeps the proposal it has without this rule, by its name form" not in config
    assert "do not name every such file with a finding" not in config + changelog
    assert CHANGELOG_NAMED in changelog and "keeps the entry it has without this rule" not in changelog
    patterns, _ = _proposal(_project(tmp_path / "p", TWELVE_HEADERS))
    assert "include/gtest/**/*-test.h" in patterns, patterns


def test_l3_the_form_is_written_when_any_test_file_with_a_finding_is_left_unnamed(tmp_path, monkeypatch):
    """the review's shape e: three headers that single entries would name, and twelve other test files with findings;
    the trigger is any test file left unnamed, as the documents now say"""
    files = {**{f"include/gtest/h{n}-test.h": BIG for n in range(1, 4)},
             **{f"src/x{n}/test_{n}.h": BIG for n in range(1, 13)}}
    main, head = _holds_the_invariant(_project(tmp_path / "p", files), monkeypatch)
    assert "include/gtest/**/*-test.h" in head, head
