""".rs files: the rust family, code in a Rust project, and the outside-project note elsewhere.

Rust is a family of its own with the one extension .rs. In a Rust project every .rs file is a source file checked as
rust; in a project of any other language a .rs file gets no check, and skipped_checks says so: "all checks (the
project language is <language>; set --language rust to check Rust files)".
"""
from pathlib import Path

import pytest

from headrace import Headrace, languages
from headrace.checkers.base import is_code_file, language_for_path
from headrace.core import FILE_OUTSIDE_PROJECT_NOTES, RUST_FILE_OUTSIDE_RUST_PROJECT

RS = "pub fn helper() {}\n"


def note(language):
    return f"all checks (the project language is {language}; set --language rust to check Rust files)"


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def test_rust_suffixes_and_family():
    assert languages.RUST_SUFFIXES == (".rs",)
    assert languages.EXTENSION_MAP["rust"] == {".rs"}
    assert languages.language_family("rust") == "rust"
    assert languages.family_suffixes("rust") == {".rs"}
    assert languages.family_language(".rs", "rust") == "rust"
    assert languages.family_language(".rs", "go") is None


def test_rs_files_are_code_in_a_rust_project_only():
    assert language_for_path("src/lib.rs", "rust") == "rust"
    assert is_code_file("src/lib.rs", "rust")
    for project in ("python", "go", "java", "javascript"):
        assert language_for_path("src/lib.rs", project) is None
        assert not is_code_file("src/lib.rs", project)


def test_the_rust_note():
    assert FILE_OUTSIDE_PROJECT_NOTES["rust"] == RUST_FILE_OUTSIDE_RUST_PROJECT
    assert RUST_FILE_OUTSIDE_RUST_PROJECT.format(language="python") == note("python")


@pytest.mark.parametrize("marker, language", [("pyproject.toml", "python"), ("package.json", "javascript"),
                                              ("go.mod", "go"), ("pom.xml", "java")])
def test_a_rust_file_of_another_project_lists_the_note(tmp_path, marker, language):
    root = _write(tmp_path, {marker: "module example.com/x\n" if marker == "go.mod" else "", "tools/gen.rs": RS})
    guard = Headrace(str(root))
    assert guard.language == language
    result = guard.check_file("tools/gen.rs")
    assert result.go_ahead and result.violations == []
    assert result.skipped_checks == [note(language)]
    assert guard.check_new_code("tools/gen.rs", RS).skipped_checks == [note(language)]
    assert guard.skipped_checks("tools/gen.rs", RS) == [note(language)]


def test_a_rust_project_lists_no_such_note(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": "[package]\nname = \"x\"\n", "src/lib.rs": RS})
    guard = Headrace(str(root), language="rust")
    assert not [n for n in guard.check_file("src/lib.rs").skipped_checks if n.startswith("all checks")]


def test_a_go_file_in_a_rust_project_lists_the_go_note(tmp_path):
    from headrace.core import GO_FILE_OUTSIDE_GO_PROJECT
    root = _write(tmp_path, {"Cargo.toml": "[package]\nname = \"x\"\n", "tools/gen.go": "package tools\n"})
    assert Headrace(str(root), language="rust").check_file("tools/gen.go").skipped_checks == [
        GO_FILE_OUTSIDE_GO_PROJECT.format(language="rust")]
