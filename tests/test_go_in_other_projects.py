""".go files in a project whose language is not Go (a Python or JS/TS project, detected or set): no Go check runs for
them, and the check result says so in skipped_checks instead of listing nothing, so the reader knows how to get the
file checked: --language go (when the language was set to another one, or a go.mod has no Go source file below it). A
Go project lists no such note, and neither does a project whose go.mod below a Python or JS/TS marker holds Go files:
Go is then one of its languages. The documents (docs/API.md, GUIDE.md, CONFIG.md, the CHANGELOG) quote the
sentence.
"""
import re
from pathlib import Path

import pytest

from headrace import Headrace

import _changelog

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")

GO_SOURCE = "package tool\n\nfunc Bad_Name() {}\n"


def note(language):
    return f"all checks (the project language is {language}; set --language go to check Go files)"


def _project(root: Path, marker: str, marker_text: str = "") -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / marker).write_text(marker_text, encoding="utf-8")
    (root / "tools").mkdir()
    (root / "tools" / "gen.go").write_text(GO_SOURCE, encoding="utf-8")
    return root


@pytest.mark.parametrize("marker, language", [("pyproject.toml", "python"), ("package.json", "javascript")])
def test_go_file_of_another_project_lists_the_note(tmp_path, marker, language):
    root = _project(tmp_path / "proj", marker)
    guard = Headrace(str(root))
    assert guard.language == language
    result = guard.check_file("tools/gen.go")
    assert result.go_ahead and result.violations == []
    assert result.skipped_checks == [note(language)]


def test_check_new_code_and_skipped_checks_list_the_note(tmp_path):
    root = _project(tmp_path / "proj", "pyproject.toml")
    guard = Headrace(str(root))
    assert guard.check_new_code("tools/new.go", GO_SOURCE).skipped_checks == [note("python")]
    assert guard.skipped_checks("tools/new.go", GO_SOURCE) == [note("python")]


def test_typescript_project_names_its_language(tmp_path):
    root = _project(tmp_path / "proj", "package.json")
    (root / "tsconfig.json").write_text("{}\n", encoding="utf-8")
    guard = Headrace(str(root))
    assert guard.language == "typescript"
    assert guard.check_file("tools/gen.go").skipped_checks == [note("typescript")]


def test_scope_and_exemptions_come_first(tmp_path):
    root = _project(tmp_path / "proj", "pyproject.toml")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(
        "exemptions:\n  - pattern: tools/gen.go\n    reason: generated\n", encoding="utf-8")
    assert Headrace(str(root)).check_file("tools/gen.go").skipped_checks == ["file exempt: generated"]


def test_go_project_lists_no_such_note(tmp_path):
    root = _project(tmp_path / "proj", "go.mod", "module example.com/x\n")
    result = Headrace(str(root)).check_file("tools/gen.go")
    assert not [n for n in result.skipped_checks if n.startswith("all checks")], result.skipped_checks


def test_a_project_with_a_go_mod_and_another_language_lists_the_same_note(tmp_path):
    """The advice fits a project that has a go.mod: the language was set to python, or the go.mod holds no Go source
    below it (here deploy/go.mod, while the Go file lies in tools/)"""
    root = _project(tmp_path / "proj", "go.mod", "module example.com/x\n")
    assert Headrace(str(root), language="python").check_file("tools/gen.go").skipped_checks == [note("python")]
    (root / "go.mod").rename(root / "pyproject.toml")
    (root / "pyproject.toml").write_text("[project]\nname = \"x\"\n", encoding="utf-8")
    (root / "deploy").mkdir()
    (root / "deploy" / "go.mod").write_text("module example.com/deploy\n", encoding="utf-8")
    guard = Headrace(str(root))
    assert (guard.language, guard.languages) == ("python", ("python",))
    assert guard.check_file("tools/gen.go").skipped_checks == [note("python")]


def test_a_go_mod_with_go_files_below_a_python_marker_makes_go_a_project_language(tmp_path):
    root = _project(tmp_path / "proj", "go.mod", "module example.com/x\n")
    (root / "pyproject.toml").write_text("[project]\nname = \"x\"\n", encoding="utf-8")
    guard = Headrace(str(root))
    assert (guard.language, guard.languages) == ("python", ("python", "go"))
    result = guard.check_file("tools/gen.go")
    assert not [n for n in result.skipped_checks if n.startswith("all checks")], result.skipped_checks
    assert [v.message for v in result.violations if v.type == "naming"]


def test_other_non_source_files_list_that_headrace_has_no_checks_for_them(tmp_path):
    """Decision D8 of 2026-11-12: a file no language reads says so, in place of an empty list"""
    root = _project(tmp_path / "proj", "pyproject.toml")
    (root / "tools" / "notes.txt").write_text("x\n", encoding="utf-8")
    assert Headrace(str(root)).check_file("tools/notes.txt").skipped_checks == [
        "all checks (Headrace has no checks for .txt files)"]


def _section(text, heading):
    start = text.index(heading)
    level = len(heading) - len(heading.lstrip("#"))
    following = re.search(r"^#{1,%d} " % level, text[start + len(heading):], re.M)
    return text[start:start + len(heading) + (following.start() if following else len(text))]


def test_api_quotes_the_note():
    block = _section(API, "### CheckResult")
    assert f'`{note("<language>")}`' in block


def test_readme_skipped_checks_row_quotes_the_note():
    row = next(line for line in README.splitlines() if line.startswith("| Skipped checks |"))
    assert f'`{note("<language>")}`' in row


def test_config_forbidden_patterns_section_quotes_the_note():
    block = _section(CONFIG, "## 11. Forbidden patterns (`forbidden_patterns`)")
    assert f'`{note("<language>")}`' in block


def test_changelog_quotes_the_note_for_every_other_project_language():
    unreleased = _changelog.since("internal 0.1.1")
    entry = next(line for line in unreleased.splitlines() if line.startswith("- Go files in other projects:"))
    assert f'`{note("<language>")}`' in entry
    # the project may well have a go.mod: the note covers every project language other than go
    assert "without `go.mod`" not in entry and "without go.mod" not in entry


def test_no_document_tells_the_reader_to_add_a_go_mod():
    for rel in ("README.md", "docs/GUIDE.md", "CONFIG.md", "docs/API.md", "docs/CHANGELOG.md"):
        assert "add a go.mod" not in (ROOT / rel).read_text(encoding="utf-8"), rel
