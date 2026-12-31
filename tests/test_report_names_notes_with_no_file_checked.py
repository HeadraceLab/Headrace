"""report names the notes of the project when it checks no file (line R-C; the lead's ruling D of 2026-12-18 on F1 of
the third look): the notes of the rules' settings not read and the notes of the files the readers refused reach the
report's skipped checks in the one place report builds its list, for a directory and for a single file, in each
format report writes (JSON, Markdown, HTML; report has no text format), as `check` names them (the designer, whole:
"The recurring condition is the one you already wrote into the list: a pattern dropped, a budget reached or a file not
used must be **named in the result**, never dropped in silence.")."""
import html
import json
import sys

import pytest

from headrace import Headrace, cli

RULES = "layers: []\ntest_coverage:\n  enabled: false\ntest_presence:\n  enabled: false\n"
RULES_NOTE = "test_coverage is not read: test_presence is used"
FILE_NOTE = "cannot read App.sln: not a regular file; its projects are not used to tell the project's languages"


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A project with no source file: a rules file with a section not read, and an App.sln that is a directory"""
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    (root / "App.sln").mkdir()
    (root / "notes.txt").write_text("not source\n", encoding="utf-8")
    monkeypatch.chdir(root)
    return root


def test_the_project_holds_a_rules_note_and_a_file_note(project):
    """The premise of the tests below: both kinds of note are the guard's"""
    notes = Headrace(str(project)).not_read_notes
    assert any(RULES_NOTE in note for note in notes), notes
    assert FILE_NOTE in notes, notes


@pytest.mark.parametrize("target", [".", "notes.txt"], ids=["directory", "single-file"])
@pytest.mark.parametrize("fmt", ["json", "markdown", "html"])
def test_report_with_no_file_checked_names_both_notes(project, monkeypatch, capsys, target, fmt):
    monkeypatch.setattr(sys, "argv", ["headrace", "report", target, "--format", fmt])
    cli.main()
    out = capsys.readouterr().out
    if fmt == "json":
        skipped = json.loads(out)["skipped_checks"]
        assert any(RULES_NOTE in note for note in skipped), skipped
        assert skipped.count(FILE_NOTE) == 1, skipped
    else:
        escape = html.escape if fmt == "html" else str
        assert escape(RULES_NOTE) in out, out
        assert out.count(escape(FILE_NOTE)) == 1, out
