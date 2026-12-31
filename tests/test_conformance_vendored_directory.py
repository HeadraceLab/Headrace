"""The vendored directories, a stated cell of the language list (tests/conformance/languages.py,
VENDORED_DIRECTORY_CELLS; the designer's answer of 2026-11-29 on third_party, option A): a first directory named as
source_walk.CPP_VENDORED_DIRS names is vendored for C++ only. There its files keep file length and their place in the
graph and skip naming, duplicates, the test-file check and the dangerous calls; in every other language such a
directory is ordinary source and its files are checked as any other. The cell of each language says which, with the
reason, and each is held to the program here, so the rule cannot spread or shrink without the entry.
"""
from pathlib import Path

import pytest

from conformance import languages as listed
from conformance.language_note_projects import sample_project, write
from headrace import Headrace
from headrace.languages import LANGUAGE_NAMES
from headrace.source_walk import CPP_VENDORED_DIRS

NAMING = next(check for check in listed.CHECKS if check.name == "naming")
TEST_FILE = next(check for check in listed.CHECKS if check.name == "test-file check")


def _checked_under(base: Path, language: str, directory: str):
    """The check result of a copy of the language sample's subject (a file whose names break the language's styles
    and that has no test file) under <directory>/dep/ at the project root"""
    root, subject = sample_project(base, language)
    rel = f"{directory}/dep/{Path(subject).name}"
    write(root, {rel: (root / subject).read_text(encoding="utf-8")})
    guard = Headrace(str(root))
    guard.scan_project()
    return guard.check_file(rel)


def test_every_language_has_its_cell_and_cpp_alone_is_vendored():
    cells = listed.VENDORED_DIRECTORY_CELLS
    assert tuple(cells) == LANGUAGE_NAMES
    assert [language for language, cell in cells.items() if cell == listed.VENDORED] == ["cpp"]
    assert {cell for language, cell in cells.items() if language != "cpp"} == {listed.VENDORED_CPP_ONLY}
    # the reason is stated, in the designer's terms: no file leaves a result silently, and scope cannot bring one back
    assert "no line that says so" in listed.VENDORED_CPP_ONLY and "scope" in listed.VENDORED_CPP_ONLY


@pytest.mark.parametrize("language", LANGUAGE_NAMES)
def test_a_first_directory_named_third_party_is_what_the_cell_says(tmp_path, language):
    result = _checked_under(tmp_path / "p", language, "third_party")
    named = any(NAMING.found(violation) for violation in result.violations)
    tested = any(TEST_FILE.found(violation) for violation in result.violations)
    if listed.VENDORED_DIRECTORY_CELLS[language] == listed.VENDORED:
        assert not named and not tested, [violation.message for violation in result.violations]
    else:  # ordinary source: its names are checked (the test-file check has rules of its own per language)
        assert named, [violation.message for violation in result.violations]


# The names of the rule, as the README's C++ paragraph gives them; vendor at the project root is not scanned at all, in
# any language (source_walk), so it is no case of this rule
NAMES = ("third_party", "third-party", "thirdparty", "external", "extern", "deps", "subprojects")


def test_the_names_are_the_program_s():
    assert set(NAMES) | {"vendor"} == set(CPP_VENDORED_DIRS)


@pytest.mark.parametrize("directory", NAMES)
def test_each_directory_name_of_the_rule_is_vendored_for_cpp(tmp_path, directory):
    result = _checked_under(tmp_path / "p", "cpp", directory)
    assert not any(NAMING.found(violation) or TEST_FILE.found(violation) for violation in result.violations)


def test_the_same_cpp_file_in_an_ordinary_directory_is_checked(tmp_path):
    result = _checked_under(tmp_path / "p", "cpp", "library")
    assert any(NAMING.found(violation) for violation in result.violations)
    assert any(TEST_FILE.found(violation) for violation in result.violations)


@pytest.mark.parametrize("language", ["go", "python"])
def test_the_other_directory_names_are_ordinary_source_elsewhere(tmp_path, language):
    for directory in ("external", "deps", "thirdparty"):
        result = _checked_under(tmp_path / directory, language, directory)
        assert any(NAMING.found(violation) for violation in result.violations), directory
