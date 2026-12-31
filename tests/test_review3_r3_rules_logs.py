"""Round-3 leftover fix R3R-4: logs in scanning.py no longer embed the raw exception (an OSError string contains the absolute path);
they now use the project-relative path plus strerror (other exceptions record only the type name)."""
import errno
import logging

import pytest

from headrace.incremental import IncrementalScanner
from headrace.parallel import OptimizedCache
from headrace.scanning import ProjectScanning


@pytest.fixture
def project(tmp_path):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "a.py").write_text("def a():\n    return 1\n", encoding="utf-8")
    return tmp_path


def _messages(caplog, level=logging.WARNING):
    return [r.getMessage() for r in caplog.records if r.levelno >= level]


def _assert_no_absolute_path(message, root):
    for shown in {str(root), str(root.resolve())}:
        assert shown not in message, message


def _raise(error):
    def fail(*args, **kwargs):
        raise error
    return fail


def test_incremental_cache_write_failure_logs_a_relative_path_and_strerror(project, monkeypatch, caplog):
    secret = project.resolve() / ".headrace" / "cache" / ".tmp-scan_cache.json.123"
    monkeypatch.setattr(IncrementalScanner, "_save_cache",
                        _raise(PermissionError(errno.EACCES, "Permission denied", str(secret))))
    with caplog.at_level("WARNING", logger="headrace"):
        ProjectScanning(project, "python", gitignore=None).scan()
    messages = [m for m in _messages(caplog) if "failed to write the incremental cache" in m]
    assert messages, _messages(caplog)
    for message in messages:
        assert ".headrace/cache/scan_cache.json" in message
        assert "Permission denied" in message
        _assert_no_absolute_path(message, project)


def test_incremental_cache_write_failure_with_another_error_logs_only_its_type(project, monkeypatch, caplog):
    monkeypatch.setattr(IncrementalScanner, "_save_cache",
                        _raise(RuntimeError(f"error while writing {project.resolve()}/.headrace/cache")))
    with caplog.at_level("WARNING", logger="headrace"):
        ProjectScanning(project, "python", gitignore=None).scan()
    messages = [m for m in _messages(caplog) if "failed to write the incremental cache" in m]
    assert messages and all("RuntimeError" in m for m in messages)
    for message in messages:
        _assert_no_absolute_path(message, project)


def test_parallel_cache_read_failure_logs_a_relative_path_and_strerror(project, monkeypatch, caplog):
    secret = project.resolve() / ".headrace" / "cache" / "files" / "abc.json"
    monkeypatch.setattr(OptimizedCache, "get", _raise(OSError(errno.EIO, "Input/output error", str(secret))))
    with caplog.at_level("DEBUG", logger="headrace"):
        result = ProjectScanning(project, "python", gitignore=None).scan_parallel()
    assert [f["path"] for f in result["files"]] == ["pkg/a.py"]
    messages = [m for m in _messages(caplog, logging.DEBUG) if "failed to read the parallel scan cache" in m]
    assert messages, _messages(caplog, logging.DEBUG)
    for message in messages:
        assert "pkg/a.py" in message and "Input/output error" in message
        _assert_no_absolute_path(message, project)
