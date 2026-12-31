"""A probe of a path (does it exist, is it a file, a directory, a symbolic link) gives one answer on every interpreter
version. pathlib's own Path.exists, is_file, is_dir and is_symlink raise PermissionError for a path inside a directory
that cannot be searched on Python 3.10 to 3.13 and return False on 3.14 and later; Headrace probes through
headrace.safe_io (path_exists, path_is_file, path_is_dir, path_is_symlink), which has the reading of 3.10 to 3.13 on
every version: only a path that is absent (ENOENT, ENOTDIR, EBADF, ELOOP, and the Windows errors 21, 123 and 1921) or
cannot be encoded counts as False, and any other failure is raised."""
import errno
import os
import re
import sys
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.safe_io import path_exists, path_is_dir, path_is_file, path_is_symlink

POSIX_MODES = pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes: a file or directory locked by its mode")

PROBES = [path_exists, path_is_file, path_is_dir, path_is_symlink]
SRC = Path(__file__).resolve().parent.parent / "src" / "headrace"


@pytest.fixture
def locked(tmp_path):
    """A directory of mode 000 holding a file; readable again after the test. Skipped where a mode does not keep this
    user out (an administrator account, a file system without modes)"""
    directory = tmp_path / "locked"
    directory.mkdir()
    (directory / "a.py").write_text("x = 1\n", encoding="utf-8")
    os.chmod(directory, 0)
    try:
        if os.access(directory, os.X_OK):
            pytest.skip("a directory of mode 000 can still be searched by this user")
        yield directory
    finally:
        os.chmod(directory, 0o700)


@POSIX_MODES
@pytest.mark.parametrize("probe", PROBES, ids=lambda probe: probe.__name__)
def test_a_path_in_a_directory_that_cannot_be_searched_raises(locked, probe):
    with pytest.raises(PermissionError) as raised:
        probe(locked / "a.py")
    assert raised.value.errno == errno.EACCES


@pytest.mark.parametrize("probe", PROBES, ids=lambda probe: probe.__name__)
def test_an_absent_path_is_false(tmp_path, probe):
    (tmp_path / "f").write_text("", encoding="utf-8")
    assert probe(tmp_path / "missing") is False                # ENOENT
    assert probe(tmp_path / "f" / "below") is False            # ENOTDIR
    assert probe(str(tmp_path / "missing")) is False
    assert probe(tmp_path / "nul\0name") is False              # cannot be encoded


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_what_each_probe_says_of_a_file_a_directory_and_links(tmp_path):
    (tmp_path / "f").write_text("", encoding="utf-8")
    (tmp_path / "d").mkdir()
    rows = {"f": (True, True, False, False), "d": (True, False, True, False)}
    if hasattr(os, "symlink") and sys.platform != "win32":
        os.symlink(tmp_path / "f", tmp_path / "to_f")
        os.symlink(tmp_path / "missing", tmp_path / "dangling")
        os.symlink(tmp_path / "loop", tmp_path / "loop")      # ELOOP
        rows.update({"to_f": (True, True, False, True), "dangling": (False, False, False, True),
                     "loop": (False, False, False, True)})
    for name, expected in rows.items():
        assert tuple(probe(tmp_path / name) for probe in PROBES) == expected, name


def test_the_probes_agree_with_pathlib_where_pathlib_does_not_raise(tmp_path):
    (tmp_path / "f").write_text("", encoding="utf-8")
    (tmp_path / "d").mkdir()
    for path in (tmp_path / "f", tmp_path / "d", tmp_path / "missing", tmp_path / "f" / "x"):
        assert (path_exists(path), path_is_file(path), path_is_dir(path), path_is_symlink(path)) == (
            path.exists(), path.is_file(), path.is_dir(), path.is_symlink())


@POSIX_MODES
def test_check_file_of_a_file_in_a_directory_that_cannot_be_searched_reports_the_access(tmp_path, locked):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    result = Headrace(str(tmp_path)).check_file("locked/a.py")
    assert [(v.type, v.message) for v in result.violations] == [
        ("file", "locked/a.py cannot be read: the directory locked cannot be searched (Permission denied)")]
    assert result.go_ahead is False


@POSIX_MODES
def test_a_guard_at_a_directory_that_cannot_be_searched_is_refused(locked):
    """IT-2: refused with the state's sentence (main raised the system's PermissionError from the first read)"""
    from headrace.unsearchable import CannotTell
    with pytest.raises(CannotTell, match=r"cannot access path: .* \(the directory \S+ cannot be listed \("):
        Headrace(str(locked))


# The probe methods of pathlib are called nowhere in the package; os.DirEntry's methods (on the entries of
# os.scandir, named entry) keep their own reading and are allowed
_PATHLIB_PROBE = re.compile(r"(?:(\w+)|[)\]])\.(exists|is_file|is_dir|is_symlink)\(")


def test_the_package_does_not_call_the_probes_of_pathlib():
    calls = []
    for path in sorted(SRC.rglob("*.py")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            code = line.split("#", 1)[0]
            for match in _PATHLIB_PROBE.finditer(code):
                if match.group(1) != "entry" and not code[:match.start(2)].rstrip(".").endswith("os.path"):
                    calls.append(f"{path.relative_to(SRC)}:{number}: {line.strip()}")
    assert calls == []
