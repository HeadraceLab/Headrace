"""The size trend, continued: the report, the scan hook that records a snapshot, the headrace trend command, the
scan_trend MCP tool and the documentation.

Split out of tests/test_scan_trend.py.
"""
import json
import logging
import os
import sys
from pathlib import Path

import pytest

import _changelog
from _size_limits import FUNCTION, limit
from headrace import Headrace
from headrace import trend
from headrace.cli import create_parser, main
from headrace.scanning import ProjectScanning
from headrace.tools import get_all_tools
from headrace.tools.base import validate_arguments

from _scan_trend import HISTORY, _write, _entry
from _scan_trend import project, log_records  # noqa: F401  (pytest fixtures)


# ---------- the report ----------

def test_a_largest_file_path_that_utf_8_cannot_encode_is_written_with_a_replacement(tmp_path):
    """A file name read from a POSIX directory may hold bytes that are not UTF-8 (os.fsdecode keeps them as lone
    surrogates); the snapshot is still written, with ? in their place, and the older snapshots are kept"""
    assert trend.append_snapshot(tmp_path, _entry(0, files=1))
    assert trend.append_snapshot(tmp_path, _entry(1, files=2, largest_file="src/caf\udce9.py", largest_file_lines=9))
    history = trend.read_history(tmp_path)
    assert [s["files"] for s in history] == [1, 2]
    assert history[-1]["largest_file"] == "src/caf?.py"
    (tmp_path / HISTORY).read_bytes().decode("utf-8")


def test_trend_report_shows_the_last_snapshots_and_the_change(tmp_path):
    for minute, (files, functions) in enumerate([(1, 1), (2, 5), (4, 9), (3, 12)]):
        trend.append_snapshot(tmp_path, _entry(minute, files=files, functions=functions, cycles=minute))
    report = trend.trend_report(tmp_path, limit=3)
    assert report["total"] == 4
    assert [s["files"] for s in report["snapshots"]] == [2, 4, 3]
    assert report["change"] == {"files": 1, "largest_file_lines": 0, "files_over_limit": 0, "functions": 7,
                                "functions_over_limit": 0, "cycles": 2}
    assert trend.trend_report(tmp_path)["snapshots"] == trend.read_history(tmp_path)
    assert trend.DEFAULT_LIMIT == 10


def test_trend_report_without_history(tmp_path):
    assert trend.trend_report(tmp_path) == {"snapshots": [], "snapshots_count": 0, "total": 0, "change": {}}


def test_format_trend_prints_a_table_and_the_change(tmp_path):
    trend.append_snapshot(tmp_path, _entry(1, files=2, functions=3, largest_file="src/a.py", largest_file_lines=40))
    trend.append_snapshot(tmp_path, _entry(2, files=5, functions=3, largest_file="src/b.py", largest_file_lines=90,
                                           cycles=1))
    text = trend.format_trend(trend.trend_report(tmp_path))
    lines = text.splitlines()
    assert lines[0].split() == ["Time", "Files", "Functions", "Files>limit", "Functions>limit", "Cycles",
                                "Largest", "file"]
    assert "1970-01-01T00:01:00Z" in lines[1] and "40 src/a.py" in lines[1]
    assert "1970-01-01T00:02:00Z" in lines[2] and "90 src/b.py" in lines[2]
    assert "Change over 2 snapshots: files +3, functions 0, files over limit 0, functions over limit 0, cycles +1, " \
           "largest file +50 lines" in text


def test_format_trend_without_history():
    text = trend.format_trend({"snapshots": [], "total": 0, "change": {}})
    assert text == ("No scan snapshots yet. Each full scan, such as headrace check ., records one in "
                    ".headrace/cache/history.jsonl.")


# ---------- the scan hook ----------

def test_full_scan_through_headrace_records_a_snapshot(project):  # noqa: F811  (the fixture)
    guard = Headrace(str(project))
    guard.scan_project()
    [snapshot] = trend.read_history(project)
    assert snapshot["files"] == 4 and snapshot["languages"] == {"javascript": 1, "python": 3}
    assert snapshot["largest_file"] == "big.py"
    assert snapshot["functions"] == 5 and snapshot["functions_over_limit"] == 1
    assert snapshot["files_over_limit"] == 0 and snapshot["cycles"] == 1
    # the primary family's built-in limits (design A: Python's, asked of the product)
    assert snapshot["max_file_lines"] == limit("python") and snapshot["max_function_lines"] == limit("python", FUNCTION)


def test_snapshot_uses_the_limits_of_the_rules_file(project):  # noqa: F811  (the fixture)
    _write(project, ".headrace/rules.yaml", "size:\n  max_file_lines: 10\n  max_function_lines: 3\n")
    Headrace(str(project)).scan_project()
    [snapshot] = trend.read_history(project)
    assert snapshot["max_file_lines"] == 10 and snapshot["max_function_lines"] == 3
    assert snapshot["files_over_limit"] == 1 and snapshot["functions_over_limit"] == 1


def test_periodic_full_rescan_appends_another_snapshot(project):  # noqa: F811  (the fixture)
    """When the project has changed; an unchanged project keeps its one snapshot (wish W10, ruling B6)"""
    guard = Headrace(str(project))
    guard.scan_project()
    guard._scanner._last_scan_time = 0  # the revalidation interval has passed
    guard.scan_project()
    assert len(trend.read_history(project)) == 1
    _write(project, "c.py", "def third():\n    return 3\n")
    guard._scanner._last_scan_time = 0
    guard.scan_project()
    assert [s["files"] for s in trend.read_history(project)] == [4, 5]


def test_incremental_refresh_without_auto_sensing_appends_nothing(project):  # noqa: F811  (the fixture)
    guard = Headrace(str(project))
    guard.scan_project()
    _write(project, "c.py", "def extra():\n    return 3\n")
    guard.scan_project()
    assert len(trend.read_history(project)) == 1


def test_project_scanning_on_its_own_records_nothing(project):  # noqa: F811  (the fixture)
    ProjectScanning(project, "python", gitignore=None).project_map
    assert not (project / HISTORY).exists()


def test_failing_recorder_does_not_affect_the_scan(project, log_records):  # noqa: F811  (the fixture)
    scanning = ProjectScanning(project, "python", gitignore=None)

    def broken(project_map):
        raise RuntimeError("boom")

    scanning.trend_recorder = broken
    assert len(scanning.project_map["files"]) == 4
    assert any(r.levelno == logging.WARNING and "trend snapshot" in r.getMessage() for r in log_records)


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks")
def test_unwritable_history_does_not_affect_the_scan(project, tmp_path, log_records):  # noqa: F811  (the fixture)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (project / ".headrace").mkdir()
    os.symlink(elsewhere, project / ".headrace" / "cache")
    assert len(Headrace(str(project)).scan_project()["files"]) == 4
    assert not (elsewhere / "history.jsonl").exists()


def test_auto_sensing_refresh_appends_and_merges_within_a_minute(project, monkeypatch):  # noqa: F811  (the fixture)
    clock = [6000.0]
    monkeypatch.setattr(trend, "_now", lambda: clock[0])
    guard = Headrace(str(project))
    guard.scan_project()
    _write(project, "c.py", "def extra():\n    return 3\n")
    clock[0] = 6030.0
    assert guard.post_call_sensing_and_sync()["changes_detected"] is True
    [snapshot] = trend.read_history(project)
    assert snapshot["files"] == 5 and snapshot["timestamp"] == "1970-01-01T01:40:30Z"
    _write(project, "d.py", "def more():\n    return 4\n")
    clock[0] = 6075.0
    guard.post_call_sensing_and_sync()
    assert [s["files"] for s in trend.read_history(project)] == [5, 6]


def test_auto_sensing_without_changes_appends_nothing(project):  # noqa: F811  (the fixture)
    guard = Headrace(str(project))
    guard.scan_project()
    assert guard.post_call_sensing_and_sync()["changes_detected"] is False
    assert len(trend.read_history(project)) == 1


# ---------- headrace trend ----------

def _run(monkeypatch, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    return main()


def test_parser_accepts_trend_with_its_options():
    args = create_parser().parse_args(["trend"])
    assert args.command == "trend" and args.path == "." and args.format == "text" and args.limit == 10
    args = create_parser().parse_args(["trend", "some/dir", "--format", "json", "--limit", "3"])
    assert args.path == "some/dir" and args.format == "json" and args.limit == 3


@pytest.mark.parametrize("value", ["0", "201", "x", "-1"])
def test_trend_limit_out_of_range_is_a_usage_error(monkeypatch, value, capsys):
    assert _run(monkeypatch, "trend", "--limit", value) == 2


def test_trend_command_prints_the_table(project, monkeypatch, capsys):  # noqa: F811  (the fixture)
    Headrace(str(project)).scan_project()
    capsys.readouterr()
    assert _run(monkeypatch, "trend", str(project)) == 0
    out = capsys.readouterr().out
    assert out.startswith("Time") and "big.py" in out and "Change over 1 snapshot:" in out


def test_trend_command_json_is_the_list_of_snapshots(project, monkeypatch, capsys):  # noqa: F811  (the fixture)
    for minute in range(4):
        trend.append_snapshot(project, _entry(minute, files=minute))
    assert _run(monkeypatch, "trend", str(project), "--format", "json", "--limit", "2") == 0
    data = json.loads(capsys.readouterr().out)
    assert data == trend.read_history(project)[-2:]


def test_trend_command_reads_only(project, monkeypatch, capsys):  # noqa: F811  (the fixture)
    assert _run(monkeypatch, "trend", str(project)) == 0
    assert "No scan snapshots yet." in capsys.readouterr().out
    assert not (project / ".headrace").exists()


def test_trend_command_uses_the_project_root(project, monkeypatch, capsys):  # noqa: F811  (the fixture)
    trend.append_snapshot(project, _entry(1, files=42))
    (project / "web").mkdir(exist_ok=True)
    assert _run(monkeypatch, "trend", str(project / "web"), "--format", "json") == 0
    assert [s["files"] for s in json.loads(capsys.readouterr().out)] == [42]


def test_trend_command_rejects_a_missing_path(tmp_path, monkeypatch, capsys):
    assert _run(monkeypatch, "trend", str(tmp_path / "missing")) == 2


# ---------- the MCP tool ----------

def test_scan_trend_tool_returns_the_report(project):  # noqa: F811  (the fixture)
    tool = {t.get_name(): t for t in get_all_tools()}["scan_trend"]
    guard = Headrace(str(project))
    for minute in range(12):
        trend.append_snapshot(project, _entry(minute, files=minute))
    assert tool.execute(guard, {}) == trend.trend_report(project)
    assert tool.execute(guard, {"limit": 2}) == trend.trend_report(project, limit=2)
    assert len(tool.execute(guard, {})["snapshots"]) == 10


def test_scan_trend_tool_schema_bounds_the_limit():
    tool = {t.get_name(): t for t in get_all_tools()}["scan_trend"]
    schema = tool.get_schema()["inputSchema"]
    assert validate_arguments(schema, {"limit": 200}) is None
    assert validate_arguments(schema, {}) is None
    for bad in (0, 201, "3", True):
        assert validate_arguments(schema, {"limit": bad})



@pytest.mark.parametrize("limit", [5.0, 5])
def test_scan_trend_call_with_a_whole_number_float_limit(project, monkeypatch, capsys, limit):  # noqa: F811  (the fixture)
    """JSON has one number type, so a client may send limit as 5.0; it is the integer 5, as the schema accepts it"""
    from headrace import mcp_server
    monkeypatch.setattr(mcp_server, "_schedule_post_call_sensing", lambda guard: None)
    for minute in range(12):
        trend.append_snapshot(project, _entry(minute, files=minute))
    registry = {t.get_name(): t for t in get_all_tools()}
    mcp_server._handle_tool_call(7, {"name": "scan_trend", "arguments": {"limit": limit}}, Headrace(str(project)),
                                 registry)
    result = json.loads(capsys.readouterr().out.strip())["result"]
    assert result["isError"] is False
    report = json.loads(result["content"][0]["text"])
    assert [s["files"] for s in report["snapshots"]] == [7, 8, 9, 10, 11]


# ---------- the documentation ----------

DOCS_ROOT = Path(__file__).resolve().parent.parent
OWN_LINES = "functions whose own lines exceed `max_function_lines`"
PER_NAME = "per file, each function name counts once"
EVERY_DEFINITION = ("every definition counts, as the function length check reports it, a name a file defines more "
                    "than once included")


@pytest.mark.parametrize("rel", ["docs/GUIDE.md", "docs/API.md"])
def test_docs_describe_functions_over_limit_by_their_own_lines(rel):
    """functions_over_limit counts every definition by its own lines, as the function length check reports every
    definition: the docs say so rather than equating the two"""
    text = (DOCS_ROOT / rel).read_text(encoding="utf-8")
    assert OWN_LINES in text
    assert EVERY_DEFINITION in text
    assert PER_NAME not in text
    assert "as the function length check judges them" not in text
    assert "functions longer than `max_function_lines`" not in text


def test_docs_describe_function_definition_lines():
    """The scan entry field behind the count is documented where the other entry fields are: the structure block and
    the function_lines paragraph of docs/API.md name it, the helper paragraph names function_definitions_by_file, and
    the container paragraph of CONFIG.md lists it among what the scan results record"""
    api = (DOCS_ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    block = api[api.index("Structure of the scan results:"):]
    block = block[:block.index("```", block.index("```python") + 9)]
    assert '"function_definition_lines": {"name": [12, 9]},' in block
    assert "# present only when the file has more than one measured definition of a name" in block
    paragraph = next(line for line in api.splitlines() if line.startswith("In `function_lines`, 0 means"))
    for phrase in ("`function_lines`, `nested_functions`, and `own_function_lines` keep the longest definition; "
                   "`function_definition_lines` records each one",
                   "present only for a file that defines a name more than once",
                   "the lines each definition is judged by", "in source order", "counts every one of them"):
        assert phrase in paragraph, phrase
    helpers = next(line for line in api.splitlines() if line.startswith("`warnings` holds the warnings"))
    assert "`scanner.function_definitions_by_file(project_map)`" in helpers and "`(path, name, judged lines)`" in helpers
    config = (DOCS_ROOT / "CONFIG.md").read_text(encoding="utf-8")
    containers = next(line for line in config.splitlines() if line.startswith("- **Container and leaf functions**"))
    assert "`function_definition_lines`" in containers and "defines a name more than once" in containers


def test_changelog_states_that_every_definition_counts():
    changed = _changelog.subsection("internal 0.1.2", "Changed")
    entry = next(line for line in changed.splitlines() if line.startswith("- Size trend"))
    assert "`functions_over_limit`" in entry and EVERY_DEFINITION in entry, entry


def test_api_states_how_append_snapshot_writes_a_path_utf_8_cannot_encode():
    text = (DOCS_ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    entry = next(line for line in text.splitlines() if line.startswith("- `append_snapshot`"))
    assert "a character of a path that UTF-8 cannot encode is written as `?`" in entry, entry
