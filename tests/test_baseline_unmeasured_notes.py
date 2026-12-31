"""`headrace baseline` (create and --force) prints the notes of what could not be measured in the files it checked, as
`pre-commit` prints them (print_skipped of directory_skips with unmeasured), before its closing lines: the message and
the lines that follow it (queue row AZL-20, ruling U4). `--update` says what it said; without such a note the output
is what it was. The command has the text form alone.

The JS files lie over a size limit of 10 bytes (HEADRACE_TREE_SITTER_MAX_KB=0.01), so that every environment has a file
whose functions it does not measure: without the tree-sitter extra the notes name the extra, with it the limit. Each
docstring names the mutant run against the implementation (killed, then restored byte for byte)."""
import sys
from pathlib import Path

import pytest

from headrace import cli, tree_sitter_parser

ADD = "function add(a, b) {\n  return a + b;\n}\nmodule.exports = { add };\n"
SUB = "function sub(a, b) {\n  return a - b;\n}\nmodule.exports = { sub };\n"
INSTALL = ("install the tree-sitter extra: '/path/to/headrace[tree-sitter]' with pip install, pipx install --force or uv "
           "tool install")
TOO_LARGE = "file larger than HEADRACE_TREE_SITTER_MAX_KB"


@pytest.fixture
def notes(monkeypatch) -> list:
    """The two lines of the JS files of a test, whose functions this environment does not measure"""
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "0.01")
    parser = tree_sitter_parser.get_tree_sitter_parser()
    reason = TOO_LARGE if parser.is_available() and parser.supports_file("a.js") else INSTALL
    return [f"Skipped: {check} for JavaScript/TypeScript ({reason})" for check in ("function length", "duplicate bodies")]


def _project(tmp_path, files: dict) -> Path:
    root = tmp_path / "proj"
    for rel, text in {"package.json": "{}\n", **files}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _run(monkeypatch, capsys, root: Path, *argv):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "baseline", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def test_create_prints_the_notes_before_its_message(tmp_path, monkeypatch, capsys, notes):
    """Two JS files: each note once, then the message. The layer notes check lists (no layer configured) are not
    printed. Mutant: the notes not printed"""
    root = _project(tmp_path, {"src/app.js": ADD, "src/more.js": SUB})
    code, out = _run(monkeypatch, capsys, root)
    assert code == 0
    assert out.startswith("\n" + "\n".join(notes) + "\n\ncreated .headrace/baseline.json: ")
    assert out.count("\n") == len(notes) + 3


def test_force_prints_them_too_and_update_does_not(tmp_path, monkeypatch, capsys, notes):
    """--force over the baseline: the notes and then "replaced ..."; --update: its message alone, as before. Mutants:
    the notes printed for a first baseline alone; printed by --update as well"""
    root = _project(tmp_path, {"src/app.js": ADD})
    _run(monkeypatch, capsys, root)
    code, out = _run(monkeypatch, capsys, root, "--force")
    assert code == 0
    assert out.startswith("\n" + "\n".join(notes) + "\n\nreplaced .headrace/baseline.json: ")
    code, out = _run(monkeypatch, capsys, root, "--update")
    assert code == 0 and "Skipped:" not in out and out.startswith("updated .headrace/baseline.json: ")


def test_the_notes_stand_before_the_message_and_the_lines_after_it(tmp_path, monkeypatch, capsys, notes):
    """With a file that does not parse, the message is followed by its line about the parse error; the notes stand
    before both. Mutant: the notes printed after the message"""
    root = _project(tmp_path, {"src/app.js": ADD, "src/bad.py": "def f(:\n"})
    _, out = _run(monkeypatch, capsys, root)
    lines = out.splitlines()
    said = [*notes, "Skipped: all checks that need the code's syntax (not made for 1 file with a parse_error: src/bad.py)"]
    assert lines[:len(said) + 2] == ["", *said, ""]
    assert lines[len(said) + 2].startswith("created .headrace/baseline.json: ")
    assert lines[-1].startswith("left out 1 parse error (src/bad.py)")


def test_without_a_note_the_output_is_the_message(tmp_path, monkeypatch, capsys):
    """A Python project, every function measured: the output is the message alone. Mutant: an empty line printed
    without a note"""
    root = _project(tmp_path, {"src/app.py": "def add(a, b):\n    return a + b\n"})
    code, out = _run(monkeypatch, capsys, root)
    assert code == 0 and out.startswith("created .headrace/baseline.json: ") and out.count("\n") == 1
