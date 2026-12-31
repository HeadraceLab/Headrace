"""Review round 6, F6 / F7: error texts and logs contain no absolute paths.

F6: for an OSError raised by resolve_in_project, the check_file tool used to return f"invalid path: {e}", and
    the string form of an OSError includes the file name (possibly an absolute path); it now gives only
    the reason (utils.error_reason).
F7: when GraphJsonReader.load failed to read, the log used to contain the absolute path (and the
    absolute file name carried by the OSError); it now logs the project-relative path inside the
    project, and only the file name outside it.
"""
import errno
import json
import os

import pytest

from headrace import utils
from headrace.graph_json import GraphJsonReader
from headrace.guard import Headrace
from headrace.tools.check_tools import CheckFileTool

POSIX = os.name == "posix"


def _messages(caplog):
    return [r.getMessage() for r in caplog.records]


# ---------- F6 ----------

def test_check_file_os_error_has_no_absolute_path(tmp_path, monkeypatch):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    guard = Headrace(str(tmp_path), language="python")
    hidden = str(tmp_path.resolve() / "deep" / "secret" / "x.py")

    def denied(directory):
        raise PermissionError(errno.EACCES, "Permission denied", hidden)

    # a file-system error during resolution (e.g. stat denied while probing case sensitivity) is not turned into PathOutsideProject
    monkeypatch.setattr(utils, "_is_case_insensitive", denied)
    result = CheckFileTool().execute_tool(guard, {"file_path": "x.py"})
    # check_file, a verdict tool, answers in its result (Q6 row a): the path violation with the reason
    assert [(v["type"], v["message"]) for v in result["violations"]] == [("path", "invalid path: Permission denied")]
    assert str(tmp_path) not in json.dumps(result, ensure_ascii=False)


def test_check_file_value_error_keeps_its_reason(tmp_path):
    guard = Headrace(str(tmp_path), language="python")
    result = CheckFileTool().execute_tool(guard, {"file_path": "a\x00.py"})
    # check_file, a verdict tool, answers in its result (Q6 row a): the path violation with the reason
    messages = [v["message"] for v in result["violations"] if v["type"] == "path"]
    assert len(messages) == 1 and messages[0].startswith("invalid path: "), result
    assert "null" in messages[0] and str(tmp_path) not in json.dumps(result, ensure_ascii=False), result


# ---------- F7 ----------

def _reader_project(tmp_path):
    root = tmp_path / "proj"
    (root / "data").mkdir(parents=True)
    (root / ".headrace").mkdir(exist_ok=True)
    return root


@pytest.mark.parametrize("given", ["data/g.json", "absolute"])
def test_invalid_explicit_graph_logs_a_relative_path(tmp_path, caplog, given):
    root = _reader_project(tmp_path)
    (root / "data" / "g.json").write_text("{broken", encoding="utf-8")
    path = str(root / "data" / "g.json") if given == "absolute" else given
    with caplog.at_level("INFO", logger="headrace"):
        assert GraphJsonReader(str(root)).load(path) is False
    logged = [m for m in _messages(caplog) if "graph.json" in m]
    assert logged and all("data/g.json" in m for m in logged), logged
    assert not any(str(tmp_path) in m or str(tmp_path.resolve()) in m for m in _messages(caplog)), logged


def test_invalid_default_graph_logs_a_relative_path(tmp_path, caplog):
    root = _reader_project(tmp_path)
    (root / ".headrace" / "external-graph.json").write_text("[]", encoding="utf-8")
    with caplog.at_level("INFO", logger="headrace"):
        assert GraphJsonReader(str(root)).load() is False
    logged = [m for m in _messages(caplog) if "graph.json" in m]
    assert logged and all(".headrace/external-graph.json" in m for m in logged), logged
    assert not any(str(tmp_path) in m or str(tmp_path.resolve()) in m for m in _messages(caplog)), logged


def test_graph_outside_the_project_logs_only_the_file_name(tmp_path, caplog):
    root = _reader_project(tmp_path)
    outside = tmp_path / "elsewhere" / "nested"
    outside.mkdir(parents=True)
    (outside / "other.json").write_text("{broken", encoding="utf-8")
    with caplog.at_level("INFO", logger="headrace"):
        assert GraphJsonReader(str(root)).load(str(outside / "other.json")) is False
    logged = [m for m in _messages(caplog) if "other.json" in m]
    assert logged, _messages(caplog)
    assert not any("elsewhere" in m or str(tmp_path) in m for m in _messages(caplog)), _messages(caplog)


@pytest.mark.skipif(not POSIX or (hasattr(os, "geteuid") and os.geteuid() == 0), reason="needs POSIX permission bits and a non-root user")
def test_unreadable_explicit_graph_logs_no_absolute_path(tmp_path, caplog):
    root = _reader_project(tmp_path)
    target = root / "data" / "g.json"
    target.write_text("{}", encoding="utf-8")
    os.chmod(target, 0)
    try:
        reader = GraphJsonReader(str(root))
        with caplog.at_level("INFO", logger="headrace"):
            assert reader.load(str(target)) is False
    finally:
        os.chmod(target, 0o600)
    assert reader.last_error_kind == "invalid"
    logged = [m for m in _messages(caplog) if "g.json" in m]
    assert logged and all("data/g.json" in m for m in logged), logged
    assert not any(str(tmp_path) in m or str(tmp_path.resolve()) in m for m in _messages(caplog)), logged
