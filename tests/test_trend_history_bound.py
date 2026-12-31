"""The size trend's history keeps to the bound its own reader sets (ledger row N-299). The read refuses a history
larger than FILE_KINDS["history"].cap; the write counted snapshots and not bytes, so it could write a history the next
read refused, and the snapshot after that was written over it: up to 200 snapshots were lost with one scan.

What is held here: no write passes the bound, and what is dropped for it is the oldest, whole snapshots alone (a
snapshot is a contract a program reads: "bounding it cuts the data the program came for", the designer's letter 7 of
2026-12-24); the answer says so ("a budget reached ... must be named in the result", 2026-12-12); a snapshot that alone
passes the bound changes nothing, and the scan's answer says it; a history that is over the bound already, written by an
earlier version, is kept beside the new one, never written over, and a kept one is never replaced.

Two tests use the real bound (4 MiB), the others a small one, set where the reader takes it."""
import errno
import json
import os
import sys
import threading
from pathlib import Path

import pytest

from _cut_edges import cli, guard, many_files, tool, write
from _scan_trend import HISTORY, _entry, log_records  # noqa: F401  (log_records: a fixture)
from headrace import trend
from headrace.unsearchable import CannotTell

OLDER = HISTORY.with_name("history.older.jsonl")
CAP = 4_194_304
SMALL = 5000


def _line(snapshot):
    return (json.dumps(snapshot, ensure_ascii=False) + "\n").encode("utf-8", errors="replace")


def _cut(minute, count, name="module"):
    """A snapshot of a scan whose glob search was cut for count files with long paths (over 24 KB for 450)"""
    paths = [f"src/{name}_{index:04d}/a_directory_of_the_project/file.rs" for index in range(count)]
    return _entry(minute, files=minute, edges_cut={"files": paths, "records": []})


def _put(root, snapshots, at=HISTORY):
    path = root / at
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"".join(_line(snapshot) for snapshot in snapshots))
    return path


def _filled(root, make, cap):
    """The history of root filled with make(0), make(1), ... until one more would pass cap; the snapshots"""
    held, size = [], 0
    while size + len(_line(make(len(held)))) <= cap:
        held.append(make(len(held)))
        size += len(_line(held[-1]))
    _put(root, held)
    return held


@pytest.fixture
def small(monkeypatch):
    """The bound of the reader, small: the write has to ask the same place"""
    monkeypatch.setitem(trend.FILE_KINDS, "history", trend.FILE_KINDS["history"]._replace(cap=SMALL))
    return SMALL


# ---------- the write ----------

def _holds(root, given, cap):
    """The history of root is at most cap bytes, and holds the newest of given, whole, in their order"""
    assert (root / HISTORY).stat().st_size <= cap
    held = trend.read_history(root)
    assert held and held == given[-len(held):]
    return len(held)


def test_a_history_of_many_cut_files_is_never_written_over(tmp_path):
    """450 files with long paths, about 25 KB a snapshot, at the real bound. Mutant: the write counts snapshots alone"""
    given = _filled(tmp_path, lambda minute: _cut(minute, 450), CAP)
    assert 100 < len(given) < trend.HISTORY_LIMIT
    for _ in range(3):
        given.append(_cut(len(given), 450))
        assert trend.append_snapshot(tmp_path, given[-1]) is True
        assert _holds(tmp_path, given, CAP) > 100


def test_a_history_of_many_cut_use_trees_is_never_written_over(tmp_path):
    """The ledger's shape, a snapshot of a real scan: 260 files with a cut use tree each, at the real bound"""
    root = write(tmp_path / "p", many_files(260))
    guard(root).scan_project()
    real = trend.read_history(root)[-1]
    assert len(real["edges_cut"]["records"]) == 260
    given = _filled(root, lambda minute: dict(real, files=minute), CAP)
    assert 100 < len(given) < trend.HISTORY_LIMIT
    for _ in range(3):
        given.append(dict(real, files=len(given)))
        assert trend.append_snapshot(root, given[-1]) is True
        assert _holds(root, given, CAP) > 100


@pytest.mark.parametrize("over", [0, 1])
def test_the_bound_is_the_readers_to_the_byte(tmp_path, small, over):
    """A history of exactly the bound is kept whole; one byte more drops one snapshot. Mutants: < for <=; the line
    break not counted"""
    given = [_entry(minute, files=minute, largest_file="a") for minute in range(1, 6)]
    room = small - sum(len(_line(snapshot)) for snapshot in given)
    given[2]["largest_file"] += "x" * (room + over)
    _put(tmp_path, given[:-1])
    assert trend.append_snapshot(tmp_path, given[-1]) is True
    assert _holds(tmp_path, given, small) == 5 - over


def test_the_bound_counts_bytes_and_not_characters(tmp_path, small):
    """Names with letters of two and three bytes. Mutant: the length of the text"""
    given = []
    for minute in range(1, 30):
        given.append(_entry(minute, files=minute, largest_file="\u00e9\u4e2d" * 60))
        assert trend.append_snapshot(tmp_path, given[-1]) is True
        _holds(tmp_path, given, small)
    assert len(trend.read_history(tmp_path)) < len(given)


def test_several_old_snapshots_go_for_one_large_one(tmp_path, small):
    """The project grew: one large snapshot takes the place of as many old ones as it needs. Mutant: one is dropped"""
    given = _filled(tmp_path, lambda minute: _entry(minute, files=minute), small)
    before = len(given)
    given.append(_entry(500, files=500, largest_file="x" * 2000))
    assert trend.append_snapshot(tmp_path, given[-1]) is True
    assert 1 < _holds(tmp_path, given, small) < before - 1


def test_a_small_history_is_written_as_before(tmp_path):
    """Guard (green before the build): the bytes of a history within both limits, a run of 200 the most"""
    given = [_entry(minute, files=minute, largest_file="caf\u00e9.py") for minute in range(1, 203)]
    _put(tmp_path, given[:200])
    for snapshot in given[200:]:
        assert trend.append_snapshot(tmp_path, snapshot) is True
    assert (tmp_path / HISTORY).read_bytes() == b"".join(_line(snapshot) for snapshot in given[-200:])
    assert not (tmp_path / OLDER).exists()


# ---------- the answer ----------

def _bounded(root):
    path = root / HISTORY
    held = len(path.read_bytes().splitlines())
    return (f".headrace/cache/history.jsonl holds {held} snapshot{'' if held == 1 else 's'} in {path.stat().st_size} bytes; "
            f"one more as large as its largest does not fit in the {SMALL} bytes that are read: the oldest are dropped where a "
            "new snapshot does not fit, before there are 200")


def test_the_answer_says_that_the_bound_keeps_the_history_short(tmp_path, small):
    """Beside snapshots_count, in the report, the MCP tool and the text of headrace trend. Mutants: the key left out of
    the text; the sentence given always"""
    given = _filled(tmp_path, lambda minute: _entry(minute, files=minute), small)
    trend.append_snapshot(tmp_path, _entry(400, files=400))
    report = trend.trend_report(tmp_path)
    held = report["snapshots_count"]
    assert held <= len(given) and report["snapshots_bounded"] == _bounded(tmp_path)
    assert list(report)[:4] == ["snapshots", "snapshots_count", "snapshots_bounded", "total"]
    assert _bounded(tmp_path) in trend.format_trend(report).splitlines()
    assert tool(guard(tmp_path), "scan_trend")["snapshots_bounded"] == _bounded(tmp_path)


def test_the_answer_says_it_after_a_large_snapshot_was_dropped_for_a_small_one(tmp_path, small):
    """The room left is measured by the largest snapshot the history holds. Mutant: by the last one"""
    large = [_entry(minute, files=minute, largest_file="x" * 1200) for minute in range(1, 4)]
    _put(tmp_path, large)
    assert trend.append_snapshot(tmp_path, _entry(9, files=9, largest_file="x" * 1100)) is True
    assert trend.append_snapshot(tmp_path, _entry(10, files=10)) is True
    assert trend.trend_report(tmp_path)["snapshots_bounded"] == _bounded(tmp_path)


def test_the_answer_is_true_of_a_history_that_dropped_nothing(tmp_path, small):
    """One snapshot of a little over half the bound: nothing was dropped, and the file is not full (look n299a-6)"""
    trend.append_snapshot(tmp_path, _entry(1, files=1, largest_file="x" * 2600))
    assert trend.trend_report(tmp_path)["snapshots_bounded"] == _bounded(tmp_path)


def test_the_list_of_headrace_trend_says_it_on_standard_error(tmp_path, small, monkeypatch, capsys):
    """headrace trend --format json stays a list; what it cannot carry goes to standard error, and nothing where there is
    nothing to say (the lead's ruling on look n299a-4)"""
    root = write(tmp_path / "p", many_files(0))
    trend.append_snapshot(root, _entry(1, files=1))
    code, out, err = cli(root, monkeypatch, capsys, "trend", "--format", "json")
    assert (code, len(json.loads(out)), err) == (0, 1, "")
    _filled(root, lambda minute: _entry(minute, files=minute), small)
    _put(root, [_entry(minute, files=minute) for minute in range(100)], OLDER)
    code, out, err = cli(root, monkeypatch, capsys, "trend", "--limit", "200", "--format", "json")
    assert code == 0 and len(json.loads(out)) == trend.trend_report(root)["snapshots_count"]
    assert err.splitlines() == [f"note: {_bounded(root)}", f"note: {_kept()}"]


def test_a_history_with_room_says_nothing_of_the_bound(tmp_path, small):
    """Guard: no sentence in an empty history, nor in one with room"""
    assert "snapshots_bounded" not in trend.trend_report(tmp_path)
    _put(tmp_path, [_entry(minute, files=minute) for minute in range(1, 4)])
    report = trend.trend_report(tmp_path)
    assert "snapshots_bounded" not in report and "bound" not in trend.format_trend(report)


def test_a_history_of_200_says_nothing_of_the_bound(tmp_path, monkeypatch):
    """Guard: 200 snapshots are the count's limit, however near the bytes are. Mutant: the count not asked"""
    path = _put(tmp_path, [_entry(minute, files=minute) for minute in range(200)])
    monkeypatch.setitem(trend.FILE_KINDS, "history",
                        trend.FILE_KINDS["history"]._replace(cap=path.stat().st_size))
    report = trend.trend_report(tmp_path)
    assert report["snapshots_count"] == 200 and "snapshots_bounded" not in report


# ---------- one snapshot larger than the bound ----------

def _alone(size):
    return (f"the size trend did not record this scan: its snapshot takes {size} bytes, more than the {SMALL} that "
            ".headrace/cache/history.jsonl may hold, so the history stays as it was")


def test_a_snapshot_larger_than_the_bound_changes_nothing(tmp_path, small, log_records):  # noqa: F811
    """The old history stands byte for byte, also where the snapshot would replace the last of its minute. Mutants: an
    empty history written; the last one of the minute dropped"""
    path = _put(tmp_path, [_entry(1, files=1), _entry(2, files=2)])
    before = path.read_bytes()
    large = _entry(2, files=3, largest_file="x" * SMALL)
    for merge in (False, True):
        assert trend.append_snapshot(tmp_path, large, merge_same_minute=merge) is False
        assert path.read_bytes() == before
    assert _alone(len(_line(large))) in [record.getMessage() for record in log_records]


def _tiny(monkeypatch):
    monkeypatch.setitem(trend.FILE_KINDS, "history", trend.FILE_KINDS["history"]._replace(cap=60))


def _said(warnings):
    return [line for line in warnings if line.startswith("the size trend did not record this scan: its snapshot takes ")]


def test_the_scans_answer_says_that_the_trend_did_not_record_it(tmp_path, monkeypatch):
    """In the warnings of the scan results and of the MCP tool, once. Mutant: the word in the log alone"""
    root = write(tmp_path / "p", many_files(0))
    _tiny(monkeypatch)
    found = guard(root)
    found.scan_project()
    assert len(_said(found.project_map["warnings"])) == 1
    for detail in ("summary", "full"):
        assert len(_said(tool(found, "scan_project", detail=detail)["warnings"])) == 1
    assert not (root / HISTORY).exists()


def test_the_dependency_report_and_the_command_line_say_it(tmp_path, monkeypatch, capsys, log_records):  # noqa: F811
    """The MCP tool dependency_report in its warnings; the commands report and check, whose answers have no list of the
    scan's warnings, through the log alone, which goes to standard error"""
    root = write(tmp_path / "p", many_files(0))
    _tiny(monkeypatch)
    assert len(_said(tool(guard(root), "dependency_report")["warnings"])) == 1
    for command in (("report",), ("report", "--format", "json"), ("check", ".")):
        log_records.clear()
        assert "the size trend did not record" not in cli(root, monkeypatch, capsys, *command)[1]
        assert len(_said([record.getMessage() for record in log_records])) == 1


@pytest.mark.parametrize("name, says", [
    ("dependency_report", True), ("analyze_architecture", True), ("check_project", False),
    ("visualize_dependencies", False), ("visualize_cycles", False), ("suggest_refactoring", False)])
def test_the_tools_that_can_make_the_first_scan_are_as_the_table_says(tmp_path, monkeypatch, log_records,  # noqa: F811
                                                                     name, says):
    """The table of docs/API.md, "Size trend": in warnings or by the log alone, as every warning of the scan (check
    n299a-x1; the wider gap has a ledger row of its own)"""
    _tiny(monkeypatch)
    answer = tool(guard(write(tmp_path / "p", many_files(0))), name)
    assert ("the size trend did not record this scan" in json.dumps(answer, default=str)) is says
    assert len(_said([record.getMessage() for record in log_records])) == 1
    api = (Path(__file__).resolve().parents[1] / "docs" / "API.md").read_text(encoding="utf-8")
    row = next(line for line in api.splitlines() if line.startswith("|") and f"`{name}`" in line and "the log" in line)
    assert ("first in `warnings`" in row) is says


def test_the_word_stands_first_so_that_no_bound_cuts_it(tmp_path, monkeypatch):
    """An MCP answer lists the first 20 warnings (look n299a-7). Mutant: the word appended last"""
    found = guard(write(tmp_path / "p", many_files(0)))
    found.scan_project()
    found.project_map["warnings"].extend(f"a warning of the scan, number {index}" for index in range(25))
    _tiny(monkeypatch)
    assert found._record_trend(found.project_map) is False
    assert len(_said(found.project_map["warnings"][:1])) == 1
    assert len(_said(tool(found, "scan_project", detail="full")["warnings"])) == 1


def test_the_background_refresh_says_it_too(tmp_path, monkeypatch):
    """The second caller (guard_sync): its scan results carry the word. Mutant: the word in the full scan alone"""
    root = write(tmp_path / "p", many_files(0))
    found = guard(root)
    found.scan_project()
    assert _said(found.project_map["warnings"]) == []
    _tiny(monkeypatch)
    write(root, {"src/new.rs": "pub fn f() {}\n"})
    assert found.post_call_sensing_and_sync()["changes_detected"] is True
    assert len(_said(found.project_map["warnings"])) == 1


# ---------- a history over the bound already ----------

def _kept():
    return (".headrace/cache/history.older.jsonl is not read: Headrace keeps under that name an earlier history larger than the "
            f"bound of {SMALL} bytes, whose snapshots are not counted here; it does not need the file")


def test_a_history_over_the_bound_is_kept_beside_the_new_one(tmp_path, small, log_records):  # noqa: F811
    """Written by an earlier version. Mutant: the new history written over it"""
    before = _put(tmp_path, [_entry(minute, files=minute) for minute in range(100)]).read_bytes()
    assert len(before) > SMALL
    assert trend.append_snapshot(tmp_path, _entry(200, files=7)) is True
    assert (tmp_path / OLDER).read_bytes() == before
    assert [snapshot["files"] for snapshot in trend.read_history(tmp_path)] == [7]
    report = trend.trend_report(tmp_path)
    assert report["older_history"] == _kept() and _kept() in trend.format_trend(report).splitlines()
    assert any("history.older.jsonl" in record.getMessage() for record in log_records)


def test_no_word_of_an_older_history_where_there_is_none(tmp_path, small):
    """Guard. Mutant: the word given always"""
    trend.append_snapshot(tmp_path, _entry(1))
    report = trend.trend_report(tmp_path)
    assert "older_history" not in report and "older" not in trend.format_trend(report)


def test_a_history_over_the_bound_stays_where_the_new_snapshot_does_not_fit(tmp_path, small):
    """Nothing is written, so nothing is moved. Mutant: the move made before the size is asked"""
    before = _put(tmp_path, [_entry(minute, files=minute) for minute in range(100)]).read_bytes()
    assert trend.append_snapshot(tmp_path, _entry(200, largest_file="x" * SMALL)) is False
    assert (tmp_path / HISTORY).read_bytes() == before and not (tmp_path / OLDER).exists()


NOT_READ = f".headrace/cache/history.jsonl exceeds {SMALL} bytes and is not read; "
KEPT_ALREADY = ("a file has the name .headrace/cache/history.older.jsonl already, under which Headrace keeps an earlier "
                "history, so nothing more is recorded while both are there")
WILL_BE_KEPT = ("the next scan that records a snapshot and can give this history the name "
                ".headrace/cache/history.older.jsonl keeps it there and starts a new one; a scan that cannot records nothing "
                "and gives the reason among its warnings or in the log")
NO_HISTORY = ("something that is no regular file has the name .headrace/cache/history.older.jsonl, under which it would be "
              "kept, so nothing more is recorded while both are there")


def _large(root, files):
    return _put(root, [_entry(minute, files=files) for minute in range(100)]).read_bytes()


def test_a_kept_history_is_never_replaced(tmp_path, small, log_records):  # noqa: F811
    """A second history over the bound, which only an earlier version can write: both stand, the scan is not recorded,
    and the trend says why (the lead's ruling on look n299a-2). Mutant: the kept one replaced"""
    first = _large(tmp_path, 1)
    assert trend.append_snapshot(tmp_path, _entry(200, files=7)) is True
    second = _large(tmp_path, 2)
    recorded = trend.record_snapshot(tmp_path, _entry(300, files=8))
    assert (tmp_path / OLDER).read_bytes() == first and (tmp_path / HISTORY).read_bytes() == second
    sentence = "the size trend did not record this scan: " + NOT_READ + KEPT_ALREADY
    assert tuple(recorded) == (False, sentence)
    assert sentence in [record.getMessage() for record in log_records]
    with pytest.raises(CannotTell) as told:
        trend.trend_report(tmp_path)
    assert str(told.value) == NOT_READ + KEPT_ALREADY
    assert sorted(path.name for path in (tmp_path / HISTORY).parent.iterdir()) == [
        ".gitignore", "history.jsonl", "history.older.jsonl"]


def test_the_scans_answer_says_that_the_kept_name_is_taken(tmp_path, small, monkeypatch, capsys):
    """In the scan's warnings, and in the answers of headrace trend and scan_trend"""
    root = write(tmp_path / "p", many_files(0))
    _large(root, 2)
    _put(root, [_entry(1, files=9)], OLDER)
    found = guard(root)
    sentence = "the size trend did not record this scan: " + NOT_READ + KEPT_ALREADY
    assert sentence in tool(found, "scan_project")["warnings"][:2]  # after the line on lengths not measured, if any
    assert found.project_map["warnings"][0] == sentence
    capsys.readouterr()  # the log of the scan
    assert cli(root, monkeypatch, capsys, "trend") == (2, "", f"error: {NOT_READ}{KEPT_ALREADY}\n")
    with pytest.raises(CannotTell, match="a file has the name"):
        tool(found, "scan_trend")


def test_two_processes_that_both_find_the_history_too_large_keep_it(tmp_path, small, monkeypatch):
    """The second one has read "too large" when the first sets the file aside and writes its new history: the large one
    stays whole, and the new one stands whole, with the second one's snapshot after it (look n299a-1). Mutant: the move
    replaces what stands at the name"""
    before = _large(tmp_path, 1)
    read, first = trend._history, []

    def interleaved(root):
        found = read(root)
        if not first:
            first.append(found)
            with monkeypatch.context() as other:
                other.setattr(trend, "_lock", threading.Lock())  # another process has a lock of its own
                assert trend.append_snapshot(tmp_path, _entry(200, files=7)) is True
        return found
    monkeypatch.setattr(trend, "_history", interleaved)
    assert trend.append_snapshot(tmp_path, _entry(201, files=8)) is True
    assert first[0].too_large and (tmp_path / OLDER).read_bytes() == before
    assert [snapshot["files"] for snapshot in read(tmp_path).history] == [7, 8]


def test_two_processes_that_both_gave_the_name_keep_the_history(tmp_path, small, monkeypatch):
    """Both have given the large history its second name when the first one writes: the later write wins, as on main, so
    one new snapshot is lost, and the large history stays whole. Mutant: the new history written into the old file"""
    before = _large(tmp_path, 1)
    write_text, calls = trend.safe_write_text, []

    def interleaved(*args):
        calls.append(args)
        if len(calls) == 1:
            with monkeypatch.context() as other:
                other.setattr(trend, "_lock", threading.Lock())  # another process has a lock of its own
                assert trend.append_snapshot(tmp_path, _entry(200, files=7)) is True
            assert [snapshot["files"] for snapshot in trend.read_history(tmp_path)] == [7]
        return write_text(*args)
    monkeypatch.setattr(trend, "safe_write_text", interleaved)
    assert trend.append_snapshot(tmp_path, _entry(201, files=8)) is True
    assert len(calls) == 2 and (tmp_path / OLDER).read_bytes() == before
    assert [snapshot["files"] for snapshot in trend.read_history(tmp_path)] == [8]


def test_a_history_kept_by_a_scan_that_then_stopped_is_taken_up(tmp_path, small):
    """The name is given before the new history is written: a process stopped between the two leaves one file under both
    names, which is no earlier history. The next scan writes the new one"""
    before = _large(tmp_path, 1)
    os.link(tmp_path / HISTORY, tmp_path / OLDER)
    with pytest.raises(CannotTell, match="the next scan that records a snapshot and can give"):
        trend.trend_report(tmp_path)
    assert trend.append_snapshot(tmp_path, _entry(200, files=7)) is True
    assert (tmp_path / OLDER).read_bytes() == before
    assert [snapshot["files"] for snapshot in trend.read_history(tmp_path)] == [7]


def test_a_history_that_cannot_be_given_a_second_name_stands(tmp_path, small, monkeypatch):
    """A file system without hard links: nothing is written over, and the sentence names both files (look n299a-8)"""
    before = _large(tmp_path, 1)

    def refused(*args, **kwargs):
        raise OSError(errno.ENOTSUP, "Operation not supported")
    monkeypatch.setattr(os, "link", refused)
    recorded = trend.record_snapshot(tmp_path, _entry(200, files=7))
    assert tuple(recorded) == (False, "the size trend did not record this scan: " + NOT_READ + "it cannot be kept as "
                               ".headrace/cache/history.older.jsonl (Operation not supported), so nothing more is recorded "
                               "while that is so")
    with pytest.raises(CannotTell) as told:  # the trend does not try the name: its words hold here too (look n299b-1)
        trend.trend_report(tmp_path)
    assert str(told.value) == NOT_READ + WILL_BE_KEPT
    assert (tmp_path / HISTORY).read_bytes() == before and not (tmp_path / OLDER).exists()


def test_before_the_first_scan_the_trend_says_what_the_scan_will_do(tmp_path, small):
    """Between the upgrade and the first scan (look n299a-5). Mutant: the bare refusal"""
    _large(tmp_path, 1)
    with pytest.raises(CannotTell) as told:
        trend.trend_report(tmp_path)
    assert str(told.value) == NOT_READ + WILL_BE_KEPT


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes")
def test_the_new_history_keeps_the_mode_of_the_old_one(tmp_path, small):
    """As main's write over it did (check n299a-x2). Mutant: the old file moved before the write"""
    _large(tmp_path, 1)
    (tmp_path / HISTORY).chmod(0o600)
    assert trend.append_snapshot(tmp_path, _entry(200, files=7)) is True
    assert [(tmp_path / name).stat().st_mode & 0o777 for name in (HISTORY, OLDER)] == [0o600, 0o600]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes")
@pytest.mark.parametrize("stands", ["a read-only file", "a read-only history"])
def test_a_read_only_history_is_neither_replaced_nor_written_over(tmp_path, small, stands):
    before = _large(tmp_path, 1)
    path = tmp_path / HISTORY if stands == "a read-only history" else _put(tmp_path, [_entry(1, files=9)], OLDER)
    path.chmod(0o444)
    if os.access(path, os.W_OK):
        pytest.skip("the mode does not stop a write here")
    assert trend.append_snapshot(tmp_path, _entry(200, files=7)) is False
    with pytest.raises(CannotTell) as told:
        trend.trend_report(tmp_path)
    assert str(told.value) == NOT_READ + (WILL_BE_KEPT if stands == "a read-only history" else KEPT_ALREADY)
    assert (tmp_path / HISTORY).read_bytes() == before
    if stands == "a read-only file":
        assert (tmp_path / OLDER).read_bytes() == _line(_entry(1, files=9))
    else:
        assert not (tmp_path / OLDER).exists()


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks")
@pytest.mark.parametrize("stands", ["a directory", "a link", "a link that leads nowhere"])
def test_what_is_no_history_at_the_name_is_left_and_not_called_one(tmp_path, small, stands):
    """Neither replaced nor followed, and the words are true of it (look n299a-10)"""
    outside, root = tmp_path / "outside.jsonl", tmp_path / "p"
    outside.write_text("mine\n", encoding="utf-8")
    _put(root, [_entry(1, files=1)])
    if stands == "a directory":
        (root / OLDER).mkdir()
    else:
        os.symlink(outside if stands == "a link" else tmp_path / "nowhere", root / OLDER)
    assert "older_history" not in trend.trend_report(root)
    before = _large(root, 1)
    recorded = trend.record_snapshot(root, _entry(200, files=7))
    assert tuple(recorded) == (False, "the size trend did not record this scan: " + NOT_READ + NO_HISTORY)
    assert (root / HISTORY).read_bytes() == before and outside.read_text(encoding="utf-8") == "mine\n"
    assert (root / OLDER).is_dir() if stands == "a directory" else (root / OLDER).is_symlink()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes")
def test_a_read_only_history_beside_a_taken_name_has_words_that_agree(tmp_path, small):
    """Two causes at once: the scan names the first it meets, the trend the one it sees, and each is true while it
    lasts; neither says that moving the other file away is enough (check n299c-x3)"""
    _large(tmp_path, 1)
    _put(tmp_path, [_entry(1, files=9)], OLDER)
    (tmp_path / HISTORY).chmod(0o444)
    if os.access(tmp_path / HISTORY, os.W_OK):
        pytest.skip("the mode does not stop a write here")
    said = trend.record_snapshot(tmp_path, _entry(200, files=7)).not_recorded
    assert said == ("the size trend did not record this scan: " + NOT_READ + "it cannot be kept as "
                    ".headrace/cache/history.older.jsonl (file is read-only), so nothing more is recorded while that is so")
    with pytest.raises(CannotTell) as told:
        trend.trend_report(tmp_path)
    assert str(told.value) == NOT_READ + KEPT_ALREADY
    (tmp_path / OLDER).unlink()
    assert trend.append_snapshot(tmp_path, _entry(200, files=7)) is False


def test_the_conditions_are_told_in_one_place():
    """docs/API.md, "Size trend", alone says when a history is kept as history.older.jsonl and when it cannot be; every
    line of the GUIDE, COMPATIBILITY and the CHANGELOG that names the file points there (the lead's ruling after look n299c: told in several
    places, the same conditions drifted apart)"""
    root = Path(__file__).resolve().parents[1]
    lines = [(name, line) for name in ("docs/GUIDE.md", "docs/COMPATIBILITY.md", "docs/CHANGELOG.md")
             for line in (root / name).read_text(encoding="utf-8").splitlines() if "history.older.jsonl" in line]
    assert {name for name, _ in lines} == {"docs/GUIDE.md", "docs/COMPATIBILITY.md", "docs/CHANGELOG.md"}
    for name, line in lines:
        assert 'docs/API.md, "Size trend"' in line, name
        assert not [word for word in ("hard link", "read-only", "moved away", "in the log", "is recorded", "has that name",
                                 "is taken", "dropped first") if word in line], name
    section = (root / "docs" / "API.md").read_text(encoding="utf-8").split("\n## Size trend (", 1)[1].split("\n## ", 1)[0]
    for word in ("history.older.jsonl", "hard link", "read-only", "never replaced"):
        assert word in section


def test_read_history_answers_as_its_row_of_the_table_says(tmp_path, small, log_records):  # noqa: F811
    """An empty list, as of an absent history, with the reason in the log alone (check n299d-x1)"""
    _large(tmp_path, 1)
    assert trend.read_history(tmp_path) == []
    assert [record.getMessage() for record in log_records] == [NOT_READ + WILL_BE_KEPT]
    api = (Path(__file__).resolve().parents[1] / "docs" / "API.md").read_text(encoding="utf-8")
    assert "| `read_history` | nothing | nothing | an empty list, and the log | nothing |" in api.splitlines()
