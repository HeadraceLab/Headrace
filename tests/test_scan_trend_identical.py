"""The size trend keeps one snapshot for identical scans (wish W10, rulings B6-B9): a snapshot equal to the last one in
every field but the timestamp is not appended (the kept one keeps its time; the same-minute rule of the background
refresh stays), the report shows runs of such snapshots in an existing history as one (the first) and counts them so,
and scan_trend and trend_report gain last_change, the change of the counts between the last two snapshots
shown, which headrace trend prints in one line (its JSON stays a list).

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import json
import sys
from pathlib import Path

import pytest

from headrace import Headrace, trend
from headrace.cli import main
from headrace.tools import get_all_tools

from _scan_trend import HISTORY, _entry, project  # noqa: F401  (project is a fixture)

ROOT = Path(__file__).resolve().parents[1]


def _write_history(root: Path, snapshots) -> None:
    path = root / HISTORY
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(s) + "\n" for s in snapshots), encoding="utf-8")


def test_an_equal_snapshot_is_not_appended_and_the_first_keeps_its_time(tmp_path):
    """Mutant: the equality test left out (every snapshot appended)"""
    first = _entry(1, files=3)
    assert trend.append_snapshot(tmp_path, first) is True
    assert trend.append_snapshot(tmp_path, _entry(7, files=3)) is True
    assert trend.read_history(tmp_path) == [first]


@pytest.mark.parametrize("change", [{"files": 4}, {"languages": {"python": 3}}, {"largest_file": "b.py"},
                                    {"max_file_lines": 400}, {"max_function_lines": 40}, {"size_overrides": 1},
                                    {"left_out": {"total": 1, "by_kind": {"exempt": 1}}}])
def test_a_snapshot_that_differs_in_any_field_is_appended(tmp_path, change):
    """A difference in a count, the languages, the largest file, a limit, the overrides or the files left out keeps
    the new snapshot. Mutant: only the six counts compared"""
    first = _entry(1, files=3, languages={"python": 2}, largest_file="a.py")
    trend.append_snapshot(tmp_path, first)
    second = dict(_entry(2, files=3, languages={"python": 2}, largest_file="a.py"), **change)
    trend.append_snapshot(tmp_path, second)
    assert trend.read_history(tmp_path) == [first, second]


def test_no_two_adjacent_equal_snapshots_after_the_same_minute_replacement(tmp_path):
    """X, then A, then B equal to X in A's minute with merge_same_minute: A is replaced, and B, equal to X that is
    then last, is not appended; X keeps its time (rework RW4). Mutant: the comparison made before the replacement"""
    first = dict(trend.build_snapshot({"files": []}, now=1000.0), files=1)
    trend.append_snapshot(tmp_path, first)
    trend.append_snapshot(tmp_path, dict(trend.build_snapshot({"files": []}, now=2000.0), files=2))
    assert trend.append_snapshot(tmp_path, dict(trend.build_snapshot({"files": []}, now=2010.0), files=1),
                                 merge_same_minute=True) is True
    assert trend.read_history(tmp_path) == [first]
    assert len((tmp_path / HISTORY).read_text(encoding="utf-8").splitlines()) == 1


def test_the_same_minute_rule_stays(tmp_path):
    """With merge_same_minute an equal snapshot is not appended either, and the kept one keeps its time; a different
    one of the same minute replaces the last. Mutant: equal snapshots replace the last under merge_same_minute"""
    first = trend.build_snapshot({"files": []}, now=600.0)
    trend.append_snapshot(tmp_path, first)
    trend.append_snapshot(tmp_path, trend.build_snapshot({"files": []}, now=630.0), merge_same_minute=True)
    assert trend.read_history(tmp_path) == [first]
    other = dict(trend.build_snapshot({"files": []}, now=640.0), files=2)
    trend.append_snapshot(tmp_path, other, merge_same_minute=True)
    assert trend.read_history(tmp_path) == [other]


def test_a_path_utf_8_cannot_encode_is_compared_as_written(tmp_path):
    """The largest file written with ? in place of bytes that are not UTF-8 equals the same snapshot made again.
    Mutant: the new snapshot compared as it is"""
    snapshot = _entry(1, files=1, largest_file="src/caf\udce9.py")
    trend.append_snapshot(tmp_path, snapshot)
    trend.append_snapshot(tmp_path, dict(snapshot, timestamp=_entry(2)["timestamp"]))
    assert [s["largest_file"] for s in trend.read_history(tmp_path)] == ["src/caf?.py"]


def test_two_scans_of_an_unchanged_project_keep_one_snapshot(project):  # noqa: F811
    """Each process's first scan records; an unchanged project keeps one snapshot. Mutant: equality left out"""
    Headrace(str(project)).scan_project()
    Headrace(str(project)).scan_project()
    assert len(trend.read_history(project)) == 1


def test_the_report_shows_a_run_of_equal_snapshots_as_one(tmp_path):
    """A history written before keeps its runs; the report shows the first of each, total counts them so, and equal
    snapshots that are not adjacent stay apart. Mutant: the report reads the history as it is"""
    a1, a2, b, a3, a4 = (_entry(1, files=1), _entry(2, files=1), _entry(3, files=2), _entry(4, files=1),
                         _entry(5, files=1))
    _write_history(tmp_path, [a1, a2, b, a3, a4])
    report = trend.trend_report(tmp_path)
    assert report["snapshots"] == [a1, b, a3] and report["total"] == 3
    assert trend.trend_report(tmp_path, limit=2)["snapshots"] == [b, a3]


def test_the_report_says_how_many_snapshots_the_file_holds_and_why_total_is_smaller(tmp_path):
    """The designer's answer of 2026-12-24: "put the fold and the file-count versus total difference in the tool's own
    answer", "so an agent reading total does not take it for the number of snapshots in the file". Mutants: the count
    taken after the fold; the sentence given always"""
    _write_history(tmp_path, [_entry(1, files=1), _entry(2, files=1), _entry(3, files=2)])
    report = trend.trend_report(tmp_path)
    assert (report["snapshots_count"], report["total"]) == (3, 2)
    assert report["snapshots_folded"] == (
        ".headrace/cache/history.jsonl holds 3 snapshots and total counts 2: each run of snapshots equal but for the time "
        "counts as one and is given as its first")
    assert list(report)[:4] == ["snapshots", "snapshots_count", "snapshots_folded", "total"]


def test_snapshots_the_limit_leaves_out_are_no_fold(tmp_path):
    """Without a fold the two counts are equal and no sentence stands, however few snapshots are returned. Mutant: the
    count compared with the snapshots returned"""
    _write_history(tmp_path, [_entry(minute, files=minute) for minute in range(1, 6)])
    report = trend.trend_report(tmp_path, limit=2)
    assert (len(report["snapshots"]), report["snapshots_count"], report["total"]) == (2, 5, 5)
    assert "snapshots_folded" not in report


def test_last_change(tmp_path):
    """The counts of the last snapshot shown minus those of the one before. Mutant: first to last"""
    for minute, (files, functions) in enumerate([(1, 1), (2, 5), (4, 9)]):
        trend.append_snapshot(tmp_path, _entry(minute, files=files, functions=functions, cycles=minute))
    report = trend.trend_report(tmp_path)
    assert report["last_change"] == {"files": 2, "largest_file_lines": 0, "files_over_limit": 0,
                                           "functions": 4, "functions_over_limit": 0, "cycles": 1}
    assert report["change"]["files"] == 3


def test_no_last_change_with_fewer_than_two_shown(tmp_path):
    """Mutant: an empty last_change always"""
    assert "last_change" not in trend.trend_report(tmp_path)
    trend.append_snapshot(tmp_path, _entry(1, files=1))
    trend.append_snapshot(tmp_path, _entry(2, files=2))
    assert "last_change" not in trend.trend_report(tmp_path, limit=1)
    assert "last_change" in trend.trend_report(tmp_path, limit=2)


def _run(monkeypatch, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    return main()


def test_headrace_trend_prints_one_line_for_it(tmp_path, monkeypatch, capsys):
    """With three snapshots shown, "Last change:" after the change over them (rework RW3). Mutant: the line left out"""
    trend.append_snapshot(tmp_path, _entry(0, files=7, functions=1))
    trend.append_snapshot(tmp_path, _entry(1, files=1, functions=3))
    trend.append_snapshot(tmp_path, _entry(2, files=3, functions=2))
    assert _run(monkeypatch, "trend", str(tmp_path)) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[-1] == ("Last change: files +2, functions -1, files over limit 0, "
                         "functions over limit 0, cycles 0, largest file 0 lines")
    assert lines[-2].startswith("Change over 3 snapshots: files -4, functions +1, ")


@pytest.mark.parametrize("count", [1, 2])
def test_headrace_trend_prints_no_such_line_for_fewer_than_three(tmp_path, monkeypatch, capsys, count):
    """With two snapshots shown the line would repeat the change over them (rework RW3), with one there is none; the
    report still carries last_change with two. Mutant: the line printed from two snapshots on"""
    for minute in range(count):
        trend.append_snapshot(tmp_path, _entry(minute, files=minute + 1))
    assert _run(monkeypatch, "trend", str(tmp_path)) == 0
    out = capsys.readouterr().out
    assert "Last change" not in out and "Change over" in out
    assert ("last_change" in trend.trend_report(tmp_path)) == (count == 2)


def test_the_old_wording_is_gone(tmp_path, monkeypatch, capsys):
    """Neither the key nor the line of before the rework. Mutant: the old key kept beside the new"""
    for minute in range(3):
        trend.append_snapshot(tmp_path, _entry(minute, files=minute + 1))
    assert "change_since_last" not in trend.trend_report(tmp_path)
    assert _run(monkeypatch, "trend", str(tmp_path)) == 0
    assert "Change since the last snapshot" not in capsys.readouterr().out


def test_the_json_of_headrace_trend_stays_a_list(tmp_path, monkeypatch, capsys):
    """Mutant: the report printed as JSON"""
    trend.append_snapshot(tmp_path, _entry(1, files=1))
    trend.append_snapshot(tmp_path, _entry(2, files=2))
    _run(monkeypatch, "trend", str(tmp_path), "--format", "json")
    assert [s["files"] for s in json.loads(capsys.readouterr().out)] == [1, 2]


def test_scan_trend_carries_last_change(project):  # noqa: F811
    """The MCP tool returns the report with the new key. Mutant: the tool drops it"""
    trend.append_snapshot(project, _entry(1, files=1))
    trend.append_snapshot(project, _entry(2, files=5))
    tool = {t.get_name(): t for t in get_all_tools()}["scan_trend"]
    assert tool.execute(Headrace(str(project)), {})["last_change"]["files"] == 4


def test_the_statements_carry_the_condition():
    """GUIDE.md, docs/API.md and the tool description say that an equal snapshot is not appended (ruling B9).
    Mutant: the GUIDE sentence of today"""
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    api = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    assert ("appends one snapshot to `.headrace/cache/history.jsonl` unless it equals the last one in every field but "
            "`timestamp`") in readme
    assert "unless it equals the last one in every field but `timestamp`" in api
    tool = {t.get_name(): t for t in get_all_tools()}["scan_trend"]
    assert "a scan whose snapshot equals the last one in every field but the time records none" in (
        tool.get_schema()["description"])
