"""The notes headrace init prints around the framework layout templates live in cli_init_notes (split out of cli_init
for its size in step D3 of rules per language): init prints them as that module formats them."""
import sys

from headrace import cli, cli_init
from headrace.cli_init_notes import FRAMEWORK_NOTE, _framework_notes


def test_init_prints_the_framework_note_cli_init_notes_formats(tmp_path, monkeypatch, capsys):
    root = tmp_path / "p"
    root.mkdir()
    (root / "manage.py").write_text("import django\n", encoding="utf-8")
    (root / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    monkeypatch.setattr(cli_init, "_recorded_command", lambda name, windows: None)
    monkeypatch.setattr(cli_init, "_scripts_directory", lambda user: None)
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    note = FRAMEWORK_NOTE.format(framework="Django", marker="manage.py", template="django")
    assert _framework_notes(root, cli_init.shown_name) == [note]
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement"])
    assert cli.main() == 0
    assert note in capsys.readouterr().out.splitlines()
