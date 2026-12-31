""".java and .kt files outside JVM projects, and JVM files in the pre-commit hook and directory mode.

A .java or .kt file in a project whose language is not java or kotlin gets no check, and the result says so in
skipped_checks: "all checks (the project language is <language>; set --language java to check Java and Kotlin
files)", as a .go file outside a Go project names --language go (the outside-project notes are per family). The
pre-commit hook and directory mode pick up .java and .kt files in JVM projects through is_code_file, and leave .kts
build scripts out.
"""
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.core import (CSHARP_FILE_OUTSIDE_CSHARP_PROJECT, FILE_OUTSIDE_PROJECT_NOTES, GO_FILE_OUTSIDE_GO_PROJECT,
                         SWIFT_FILE_OUTSIDE_SWIFT_PROJECT, CPP_FILE_OUTSIDE_CPP_PROJECT,
                         R_FILE_OUTSIDE_R_PROJECT,
                         JVM_FILE_OUTSIDE_JVM_PROJECT, PHP_FILE_OUTSIDE_PHP_PROJECT, RUST_FILE_OUTSIDE_RUST_PROJECT)

KT = "package tools\n\nfun Bad_Name() {}\n"
JAVA = "package tools;\n\nclass bad_name {}\n"


def note(language):
    return f"all checks (the project language is {language}; set --language java to check Java and Kotlin files)"


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def test_the_notes_are_per_family():
    assert FILE_OUTSIDE_PROJECT_NOTES == {"go": GO_FILE_OUTSIDE_GO_PROJECT, "jvm": JVM_FILE_OUTSIDE_JVM_PROJECT,
                                          "rust": RUST_FILE_OUTSIDE_RUST_PROJECT, "php": PHP_FILE_OUTSIDE_PHP_PROJECT,
                                          "csharp": CSHARP_FILE_OUTSIDE_CSHARP_PROJECT,
                                          "swift": SWIFT_FILE_OUTSIDE_SWIFT_PROJECT,
                                          "cpp": CPP_FILE_OUTSIDE_CPP_PROJECT, "r": R_FILE_OUTSIDE_R_PROJECT}
    assert JVM_FILE_OUTSIDE_JVM_PROJECT.format(language="python") == note("python")


def test_a_family_note_needs_no_extension_table_of_its_own(tmp_path, monkeypatch):
    """The extensions a note covers come from languages.EXTENSION_MAP through language_family: a note added for a
    family is emitted for the files of every language of that family, with no second table to keep in step"""
    from headrace import core, languages
    monkeypatch.setitem(languages.EXTENSION_MAP, "zlang", {".zz"})
    monkeypatch.setitem(core.FILE_OUTSIDE_PROJECT_NOTES, "zlang", "all checks (zlang files; project {language})")
    assert not hasattr(core, "_FAMILY_SUFFIXES")
    guard = Headrace(str(_write(tmp_path, {"pyproject.toml": "", "lib/a.zz": "x\n"})))
    assert guard.check_new_code("lib/a.zz", "x\n").skipped_checks == ["all checks (zlang files; project python)"]
    assert guard.check_new_code("lib/a.txt", "x\n").skipped_checks == ["all checks (Headrace has no checks for .txt files)"]


@pytest.mark.parametrize("marker, language", [("pyproject.toml", "python"), ("package.json", "javascript"),
                                              ("go.mod", "go")])
@pytest.mark.parametrize("rel, code", [("tools/Gen.java", JAVA), ("tools/Gen.kt", KT)])
def test_a_jvm_file_of_another_project_lists_the_note(tmp_path, marker, language, rel, code):
    root = _write(tmp_path, {marker: "module example.com/x\n" if marker == "go.mod" else "", rel: code})
    guard = Headrace(str(root))
    assert guard.language == language
    result = guard.check_file(rel)
    assert result.go_ahead and result.violations == []
    assert result.skipped_checks == [note(language)]
    assert guard.check_new_code(rel, code).skipped_checks == [note(language)]
    assert guard.skipped_checks(rel, code) == [note(language)]


def test_typescript_project_names_its_language(tmp_path):
    root = _write(tmp_path, {"package.json": "{}", "tsconfig.json": "{}", "tools/Gen.kt": KT})
    assert Headrace(str(root)).check_file("tools/Gen.kt").skipped_checks == [note("typescript")]


@pytest.mark.parametrize("project", ["java", "kotlin"])
def test_a_jvm_project_lists_no_such_note(tmp_path, project):
    root = _write(tmp_path, {"tools/Gen.kt": KT, "tools/Gen.java": JAVA})
    guard = Headrace(str(root), language=project)
    for rel in ("tools/Gen.kt", "tools/Gen.java"):
        assert not [n for n in guard.check_file(rel).skipped_checks if n.startswith("all checks")]


def test_a_go_file_in_a_jvm_project_lists_the_go_note(tmp_path):
    root = _write(tmp_path, {"pom.xml": "", "tools/gen.go": "package tools\n"})
    assert Headrace(str(root)).check_file("tools/gen.go").skipped_checks == [
        GO_FILE_OUTSIDE_GO_PROJECT.format(language="java")]


def test_kotlin_scripts_and_other_files_list_no_family_note(tmp_path):
    """No JVM note: they list that Headrace has no checks for their extension (decision D8 of 2026-11-12)"""
    kts, txt = "all checks (Headrace has no checks for .kts files)", "all checks (Headrace has no checks for .txt files)"
    root = _write(tmp_path, {"pyproject.toml": "", "build.gradle.kts": "plugins { java }\n", "notes.txt": "x\n"})
    guard = Headrace(str(root))
    assert guard.check_file("build.gradle.kts").skipped_checks == [kts]
    assert guard.check_file("notes.txt").skipped_checks == [txt]
    root = _write(tmp_path / "jvm", {"settings.gradle.kts": "", "build.gradle.kts": "plugins { java }\n"})
    assert Headrace(str(root)).check_file("build.gradle.kts").skipped_checks == [kts]


# ---------- pre-commit and directory mode ----------

@pytest.fixture
def git_env(tmp_path, monkeypatch):
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}.items():
        monkeypatch.setenv(key, value)


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True)


def test_pre_commit_checks_staged_java_and_kotlin_files(tmp_path, git_env, monkeypatch, capsys):
    repo = _write(tmp_path / "repo", {"pom.xml": "", "src/main/java/a/bad_name.java": JAVA,
                                     "src/main/kotlin/a/Tool.kt": KT, "build.gradle.kts": "fun Bad_Script() {}\n"})
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    monkeypatch.chdir(repo)
    monkeypatch.setattr(sys, "argv", ["headrace", "pre-commit", "--staged"])
    cli.main()
    out = capsys.readouterr().out
    assert "src/main/java/a/bad_name.java" in out and "class name 'bad_name'" in out
    assert "src/main/kotlin/a/Tool.kt" in out and "function name 'Bad_Name'" in out
    assert "build.gradle.kts" not in out and "Bad_Script" not in out


def test_directory_mode_checks_java_and_kotlin_files(tmp_path, monkeypatch, capsys):
    repo = _write(tmp_path / "repo", {".git/HEAD": "", "build.gradle.kts": "", "src/main/java/a/bad_name.java": JAVA,
                                     "src/main/kotlin/a/Tool.kt": KT})
    monkeypatch.chdir(repo)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "src", "--format", "json"])
    cli.main()
    out = capsys.readouterr().out
    assert "src/main/java/a/bad_name.java" in out and "src/main/kotlin/a/Tool.kt" in out
