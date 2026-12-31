"""check, report and rules check without any project marker.

When no directory from the target up has a marker (ROOT_MARKERS), a directory argument is its own project root, so a
run never reaches the sibling directories of the current directory and writes no cache there. A file argument inside
the current directory uses the current directory as the project root; outside it, the file's containing directory.
Standard error says in one line which directory became the root: "note: no project marker found; using the current
directory as the project root" when it is the current directory, otherwise "note: no project marker found; using <dir>
as the project root". rules check, which takes a directory argument, finds the root the same way and prints the same note. With a marker, nothing is
printed.
"""
import json
import sys
from pathlib import Path

import pytest

from headrace import cli
from headrace.cli_commands import _find_project_root, _has_family_marker, _has_strong_marker

NOTE = "note: no project marker found; using the current directory as the project root"


def _named(directory: Path) -> str:
    return f"note: no project marker found; using {directory.resolve()} as the project root"


def _has_marker_above(path: Path) -> bool:
    return any(_has_strong_marker(d) or _has_family_marker(d) for d in (Path(path).resolve(), *Path(path).resolve().parents))


@pytest.fixture
def plain(tmp_path):
    """A project without markers: plain/sub/mod.py"""
    root = tmp_path / "plain"
    (root / "sub").mkdir(parents=True)
    (root / "sub" / "mod.py").write_text("def fine():\n    return 1\n", encoding="utf-8")
    if _has_marker_above(root):
        pytest.skip("an ancestor of the temporary directory has a project marker")
    return root


def _cli(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr()


def test_directory_below_the_current_directory_is_its_own_root(plain, monkeypatch):
    monkeypatch.chdir(plain)
    assert _find_project_root(plain / "sub") == (plain / "sub").resolve()


def test_the_current_directory_as_argument_is_the_root(plain, monkeypatch):
    monkeypatch.chdir(plain)
    assert _find_project_root(plain) == plain.resolve()
    assert _find_project_root(Path(".")) == plain.resolve()


def test_file_below_the_current_directory_uses_the_current_directory(plain, monkeypatch):
    monkeypatch.chdir(plain)
    assert _find_project_root(plain / "sub" / "mod.py") == plain.resolve()


def test_target_outside_the_current_directory_keeps_its_own_directory(plain, tmp_path, monkeypatch):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    assert _find_project_root(plain / "sub") == (plain / "sub").resolve()
    assert _find_project_root(plain / "sub" / "mod.py") == (plain / "sub").resolve()


@pytest.mark.parametrize("command", ["check", "report"])
@pytest.mark.parametrize("target", [".", "sub/mod.py"])
def test_the_current_directory_note_goes_to_standard_error(plain, monkeypatch, capsys, command, target):
    _, out = _cli([command, target, "--format", "json"], monkeypatch, capsys, plain)
    assert NOTE in out.err.splitlines()
    assert NOTE not in out.out
    json.loads(out.out)


@pytest.mark.parametrize("command", ["check", "report"])
def test_a_directory_argument_names_itself_in_the_note(plain, monkeypatch, capsys, command):
    _, out = _cli([command, "sub", "--format", "json"], monkeypatch, capsys, plain)
    assert _named(plain / "sub") in out.err.splitlines()
    assert NOTE not in out.err
    json.loads(out.out)


def test_rules_check_prints_the_same_note(plain, monkeypatch, capsys):
    code, out = _cli(["rules", "check", "."], monkeypatch, capsys, plain)
    assert code == 0
    assert NOTE in out.err.splitlines()
    code, out = _cli(["rules", "check", "sub"], monkeypatch, capsys, plain)
    assert code == 0
    assert _named(plain / "sub") in out.err.splitlines()
    assert "note:" not in out.out


def test_directory_mode_paths_are_relative_to_the_directory(plain, monkeypatch, capsys):
    _, out = _cli(["check", "sub", "--format", "json"], monkeypatch, capsys, plain)
    assert [f["file"] for f in json.loads(out.out)["files"]] == ["mod.py"]


def test_the_cache_is_written_to_the_directory_argument(plain, monkeypatch, capsys):
    _cli(["check", "sub", "--format", "json"], monkeypatch, capsys, plain)
    assert (plain / "sub" / ".headrace" / "cache").is_dir()
    assert not (plain / ".headrace").exists()


def test_target_outside_the_current_directory_names_its_root(plain, tmp_path, monkeypatch, capsys):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    _, out = _cli(["check", str(plain / "sub"), "--format", "json"], monkeypatch, capsys, elsewhere)
    assert _named(plain / "sub") in out.err.splitlines()


@pytest.mark.parametrize("argv", [["check", "sub", "--format", "json"], ["rules", "check", "sub"]])
def test_no_note_with_a_marker(plain, monkeypatch, capsys, argv):
    (plain / "pyproject.toml").write_text("", encoding="utf-8")
    _, out = _cli(argv, monkeypatch, capsys, plain)
    assert "note: no project marker found" not in out.err
