"""`CannotTell` where the cause is a permission is also a `PermissionError` (the designer's correction to reading 6 of
2026-12-04): a caller that wrote `except PermissionError` around a call of the Python API is still served when the
project, or a directory of it the call reads, cannot be listed or searched. For each public entry point that can raise
`CannotTell`, a directory at mode 0 is caught by `except PermissionError`, the exception is a `CannotTell` with the
state's words as before; a symbolic link that leads nowhere or in a loop stays a `CannotTell` alone (nothing to keep)."""
import os
import sys

import pytest

from headrace import Headrace
from headrace.enforcement import EnforcementLayer, get_enforcement, safe_write_file
from headrace.hooks import GitHooks
from headrace.scanner import ProjectScanner
from headrace.scanning import ProjectScanning
from headrace.trend import trend_report
from headrace.unsearchable import CannotTell

pytestmark = pytest.mark.skipif(sys.platform == "win32" or getattr(os, "geteuid", lambda: 1)() == 0,
                                reason="a mode that keeps the owner out and symbolic links (POSIX, not root)")


def _project(root):
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "a.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    return root


# entry point -> (the call, the place made unreadable: "" the project itself, else a directory of it)
ENTRIES = {
    "Headrace(...)": (lambda root: Headrace(str(root)), ""),
    "ProjectScanner(...)": (lambda root: ProjectScanner(root, gitignore=None), ""),
    "ProjectScanning(...)": (lambda root: ProjectScanning(root, gitignore=None), ""),
    "EnforcementLayer(...)": (lambda root: EnforcementLayer(str(root)), ""),
    "get_enforcement(...)": (lambda root: get_enforcement(str(root)), ""),
    "safe_write_file(...)": (lambda root: safe_write_file("b.py", "x = 1\n", str(root)), ""),
    "trend_report(...)": (lambda root: trend_report(str(root)), ""),
    "trend_report(...) of a .headrace that cannot be searched": (lambda root: trend_report(str(root)), ".headrace"),
    "Headrace.unread_files(path)": (lambda root: Headrace(str(root)).unread_files("pkg"), "pkg"),
    "Headrace.dependency_diagram(title, path)": (lambda root: Headrace(str(root)).dependency_diagram("t", "pkg"), "pkg"),
    "Headrace.get_sync_status()": (lambda root: Headrace(str(root)).get_sync_status(), ".headrace"),
    "GitHooks.status() of a .git that cannot be searched": (lambda root: GitHooks(str(root)).status(), ".git"),
}


def _closed(tmp_path, place):
    root = _project(tmp_path / "closed")
    if place == ".git":
        import subprocess
        subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
    target = root / place if place else root
    target.chmod(0)
    return root, target


@pytest.mark.parametrize("entry", ENTRIES)
def test_except_permission_error_catches_a_directory_at_mode_0(tmp_path, entry):
    call, place = ENTRIES[entry]
    root, target = _closed(tmp_path, place)
    cwd = os.getcwd()
    try:
        os.chdir(tmp_path)
        with pytest.raises(PermissionError) as caught:
            call(root)
    finally:
        os.chdir(cwd)
        target.chmod(0o755)
    assert isinstance(caught.value, CannotTell), type(caught.value).__mro__
    assert "Permission denied" in str(caught.value) and not str(caught.value).startswith("[Errno"), str(caught.value)


@pytest.mark.parametrize("way", ("a link that leads nowhere", "a link loop"))
def test_a_link_that_cannot_be_followed_stays_a_cannot_tell_alone(tmp_path, way):
    root = tmp_path / "linked"
    if way == "a link loop":
        os.symlink("linked", root)
    else:
        os.symlink("nowhere", root)
    with pytest.raises(CannotTell) as caught:
        Headrace(str(root))
    assert not isinstance(caught.value, PermissionError)


CLAUSE = ("where the cause is a permission (a directory that cannot be listed or searched) it is also a "
          "`PermissionError`, so `except PermissionError` catches it")


def test_every_sentence_of_api_md_on_cannot_tell_says_which_exception_a_caller_can_catch():
    """Each line of docs/API.md that names CannotTell says the clause the runs above hold"""
    import pathlib
    text = (pathlib.Path(__file__).resolve().parent.parent / "docs" / "API.md").read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if "CannotTell" in line]
    assert lines and [line[:80] for line in lines if CLAUSE not in line] == []


# entry point -> the call, for a directory on the project's way that is a link which cannot be followed (the review's
# L1 of readings-13: the link is on the way, not the project path itself)
ON_THE_WAY = {
    "trend_report(...) of a .headrace that leads nowhere": (lambda root: trend_report(str(root)), ".headrace"),
    "Headrace.unread_files(path) of a pkg that leads nowhere": (lambda root: Headrace(str(root)).unread_files("pkg"), "pkg"),
}


@pytest.mark.parametrize("entry", ON_THE_WAY)
def test_a_link_on_the_way_that_leads_nowhere_stays_a_cannot_tell_alone(tmp_path, entry):
    call, place = ON_THE_WAY[entry]
    root = tmp_path / "project"
    (root / "src").mkdir(parents=True)
    (root / "src" / "b.py").write_text("x = 1\n", encoding="utf-8")
    os.symlink("nowhere", root / place)
    cwd = os.getcwd()
    try:
        os.chdir(tmp_path)
        with pytest.raises(CannotTell) as caught:
            call(root)
    finally:
        os.chdir(cwd)
    assert not isinstance(caught.value, PermissionError), type(caught.value).__mro__
    assert "leads nowhere" in str(caught.value), str(caught.value)


def test_a_history_file_that_cannot_be_read_is_a_permission_error(tmp_path):
    """The review's L2 of readings-13: the history file itself at mode 0 (its directory searchable), so the look finds
    it there and the read is refused: trend_report raises a CannotTell that is a PermissionError"""
    from headrace.trend import HISTORY_FILE
    root = _project(tmp_path / "history")
    history = root / HISTORY_FILE
    history.parent.mkdir(parents=True, exist_ok=True)
    history.write_text("", encoding="utf-8")
    history.chmod(0)
    cwd = os.getcwd()
    try:
        os.chdir(tmp_path)
        with pytest.raises(PermissionError) as caught:
            trend_report(str(root))
    finally:
        os.chdir(cwd)
        history.chmod(0o644)
    assert isinstance(caught.value, CannotTell), type(caught.value).__mro__
