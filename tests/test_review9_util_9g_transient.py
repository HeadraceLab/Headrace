"""Round 9, 9g r9/util: the "cannot create the parse thread" MemoryError also carries transient=True.

On 3.10, when creating the large-stack parse thread fails (address space or process/thread limits), source longer
than DIRECT_PARSE_MAX_CHARS raises MemoryError "cannot create the parse thread". That depends on machine state rather than on the
file itself, so like "the parse thread exited unexpectedly" it is a non-deterministic verdict (convention C9-1), and the scan path must not
write it to the persistent cache. "source exceeds 4 MB" is still a deterministic verdict without transient.
The scan-path tests check that the scanner handles transient per C9-1 (no persistent cache writes).
"""
import os
import threading
import time
from pathlib import Path

import pytest

from headrace import parse_isolation, utils

# Longer than DIRECT_PARSE_MAX_CHARS (64 KB): without a parse thread it cannot be parsed directly on the current thread
LARGE = "x = 1\n" * (utils.DIRECT_PARSE_MAX_CHARS // 6 + 10)


@pytest.fixture
def fresh_channel(monkeypatch):
    """Takes the large-stack thread path; each test recreates the parse thread"""
    monkeypatch.setattr(utils, "_NEEDS_BIG_STACK", True)
    monkeypatch.setattr(utils, "_parse_state", None)


def _thread_start_fails(monkeypatch):
    """Creating the parse thread fails (threading raises RuntimeError when thread count or address space is limited)"""
    def start(self):
        raise RuntimeError("can't start new thread")
    monkeypatch.setattr(threading.Thread, "start", start)


# ---------- parse_python_ast ----------

def test_thread_creation_failure_is_transient(fresh_channel, monkeypatch):
    with pytest.MonkeyPatch.context() as inner:
        _thread_start_fails(inner)
        with pytest.raises(MemoryError, match="cannot create the parse thread") as info:
            utils.parse_python_ast(LARGE, "m.py")
    assert info.value.transient is True
    # once a thread can be created, parsing works normally
    tree = utils.parse_python_ast(LARGE, "m.py")
    assert len(tree.body) == utils.DIRECT_PARSE_MAX_CHARS // 6 + 10 and utils._parse_state.worker.is_alive()


def test_size_limit_error_stays_settled(fresh_channel, monkeypatch):
    """Control: "source exceeds 4 MB" is a deterministic verdict without transient"""
    monkeypatch.setattr(utils, "SAFE_PARSE_MAX_CHARS", 100)
    with pytest.raises(MemoryError, match="source exceeds") as info:
        utils.parse_python_ast(LARGE, "m.py")
    assert getattr(info.value, "transient", False) is False


# ---------- Scan path: results of a failed thread creation are not persisted; the next scan works once a thread is available ----------

BIG_PY = "".join(f"def f{i}():\n    return {i}\n" for i in range(utils.DIRECT_PARSE_MAX_CHARS // 24 + 10))
SMALL_PY = "def small():\n    return 1\n"


def _write_old(path: Path, text: str):
    """Sets the mtime an hour back: files modified too recently are never cached, which would hide the problem"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    old = time.time() - 3600
    os.utime(path, (old, old))


class _ParseSpy:
    """Counts how many times each file is actually parsed (wraps the real parse_python_ast)"""

    def __init__(self, monkeypatch):
        self.calls = []
        real = utils.parse_python_ast

        def spy(source, filename="<unknown>"):
            self.calls.append(filename)
            return real(source, filename)
        monkeypatch.setattr(utils, "parse_python_ast", spy)

    def parsed(self, name: str) -> int:
        return sum(1 for f in self.calls if str(f).replace(os.sep, "/").endswith(name))


def test_thread_creation_failure_result_is_not_persisted(tmp_path, fresh_channel, monkeypatch):
    from headrace.scanning import ProjectScanning
    monkeypatch.setenv(parse_isolation.MODE_ENV, "off")
    root = tmp_path / "proj"
    _write_old(root / "pyproject.toml", "")
    _write_old(root / "pkg" / "big.py", BIG_PY)
    _write_old(root / "pkg" / "small.py", SMALL_PY)
    assert len(BIG_PY) > utils.DIRECT_PARSE_MAX_CHARS
    with pytest.MonkeyPatch.context() as inner:
        _thread_start_fails(inner)
        first = {f["path"]: f.get("parse_error") for f in ProjectScanning(root, "python", gitignore=None).scan(incremental=True)["files"]}
    assert "cannot create the parse thread" in first["pkg/big.py"] and first["pkg/small.py"] is None

    spy = _ParseSpy(monkeypatch)
    second = ProjectScanning(root, "python", gitignore=None).scan(incremental=True)     # a new scanner: can rely only on the on-disk incremental cache
    assert spy.parsed("pkg/big.py") == 1 and spy.parsed("pkg/small.py") == 0
    assert all(f.get("parse_error") is None for f in second["files"])
    assert second["functions"]["f0"]["file"] == "pkg/big.py" and second["functions"]["small"]["file"] == "pkg/small.py"
