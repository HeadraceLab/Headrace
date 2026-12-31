"""The proposal of naming.override_bases keeps what it read per Python file by stamp (path, size, modification time in
nanoseconds) inside one process, bounded as the other per-file memos are: a second call opens no unchanged file, and a
changed file is read again (wishlist row F8; ruling T5 of 2026-11-15)"""
import builtins
import io
import os
from pathlib import Path

import pytest

from headrace import Headrace
from headrace import config_override_bases


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


FILES = {"app/main.py": "import os\n", "app/util.py": "X = 1\n", "app/qt/core.py": "from PyQt6.QtCore import *\n"}


@pytest.fixture
def opened(monkeypatch, tmp_path):
    """the project-relative paths of the .py files below tmp_path opened (open, io.open, os.open), in order"""
    seen = []
    real_open, real_io_open, real_os_open = builtins.open, io.open, os.open

    def note(file):
        try:
            path = Path(os.fspath(file)).resolve()
        except TypeError:
            return
        if path.suffix == ".py" and path.is_relative_to(tmp_path.resolve()):
            seen.append(path.relative_to(tmp_path.resolve()).as_posix())

    def counting_open(file, *args, **kwargs):
        note(file)
        return real_open(file, *args, **kwargs)

    def counting_io_open(file, *args, **kwargs):
        note(file)
        return real_io_open(file, *args, **kwargs)

    def counting_os_open(file, *args, **kwargs):  # the open of the one reader of repository files
        note(file)
        return real_os_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", counting_open)
    monkeypatch.setattr(io, "open", counting_io_open)
    monkeypatch.setattr(os, "open", counting_os_open)
    return seen


def _propose(root: Path, opened=None):
    """the proposal for root by a new Headrace; opened (the fixture's list) is cleared once the Headrace is made, so it
    holds the files the proposal opened"""
    manager = Headrace(str(root))._config_manager
    if opened is not None:
        opened.clear()
    naming = {}
    notes = config_override_bases.propose_override_bases(manager, naming)
    return naming.get("override_bases"), notes


def test_a_second_call_opens_no_unchanged_file(tmp_path, opened):
    root = _write(tmp_path, FILES)
    first = _propose(root, opened)
    assert first[0] == ["Q[A-Z]*"] and sorted(opened) == sorted(FILES)
    assert _propose(root, opened) == first
    assert opened == []


def test_a_changed_file_is_read_again(tmp_path, opened):
    root = _write(tmp_path, FILES)
    _propose(root)
    path = root / "app/util.py"
    before = path.stat()
    path.write_text("import twisted\n", encoding="utf-8")
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns + 1_000_000))
    bases, notes = _propose(root, opened)
    assert opened == ["app/util.py"]
    assert bases == ["Q[A-Z]*", "twisted.*"] and "because app/util.py imports twisted:" in notes[-1]


def test_a_file_of_the_same_size_with_a_new_time_is_read_again(tmp_path, opened):
    root = _write(tmp_path, FILES)
    _propose(root)
    path = root / "app/main.py"
    before = path.stat()
    path.write_text("import io\n", encoding="utf-8")  # the size of "import os\n"
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns + 1_000_000))
    _propose(root, opened)
    assert opened == ["app/main.py"]


def test_the_memo_is_bounded(tmp_path, monkeypatch):
    monkeypatch.setattr(config_override_bases, "_IMPORTS_LIMIT", 2)
    root = _write(tmp_path, FILES)
    _propose(root)
    assert len(config_override_bases._IMPORTS) <= 2
