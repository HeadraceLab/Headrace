"""K6 line A, row C06-6 (design-k6-bounded-notes-20261222.v2, section 2.3; test 4; the lead's ruling, point 4): headrace
trend's table keeps its columns at widths a cell within its bound gives, so that one outsized cell of the history file
no longer pads every row. The time column's bound is the length of Headrace's own timestamp (20), a longer time shown
through visible.cut_shown; a count is never cut: a count column is as wide as its widest count of at most 19 digits, and
a wider count is shown whole in its own row, which alone loses the alignment; the largest file is shown through
cut_shown at visible.SHOWN_LINE_CHARS. The cut-cycles note names five times and counts the rest; the notes the snapshots
recorded are shown five in the text, each cut to SHOWN_LINE_CHARS, then one line for the rest, and the MCP scan_trend
keeps each of them, cut to that width. An honest history gives today's text byte for byte."""
import json

from headrace import trend

from _scan_trend import HISTORY, _entry

_TODAY_ROW_WIDTH = 120  # a row of an honest history is far shorter than this


def _history(root, snapshots):
    path = root / HISTORY
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(item) + "\n" for item in snapshots), encoding="utf-8")


def _rows(count, **fields):
    return [_entry(minute, files=minute + 1, **fields) for minute in range(count)]


def _text(root, limit=200):
    return trend.format_trend(trend.trend_report(root, limit=limit))


def test_one_outsized_time_does_not_pad_every_row(tmp_path):
    texts = {}
    for count in (100, 200):
        rows = _rows(count)
        rows[0]["timestamp"] = "T" * 100_000
        root = tmp_path / str(count)
        _history(root, rows)
        texts[count] = _text(root)
    assert len(texts[200]) - len(texts[100]) < 100 * _TODAY_ROW_WIDTH  # grows with the rows, not with their width
    assert len(texts[200]) < 200 * _TODAY_ROW_WIDTH
    first_row = texts[100].splitlines()[1]
    assert first_row.startswith("T" * 17 + "...  ")


def test_a_count_of_forty_digits_is_shown_whole_and_pads_no_other_row(tmp_path):
    honest = _rows(5)
    _history(tmp_path / "honest", honest)
    wide = _rows(5)
    wide[2]["files"] = 10 ** 39
    _history(tmp_path / "wide", wide)
    honest_lines = _text(tmp_path / "honest").splitlines()
    wide_lines = _text(tmp_path / "wide").splitlines()
    assert str(10 ** 39) in wide_lines[3]
    for index in (0, 1, 2, 4, 5):  # the header and every other row keep their widths
        assert wide_lines[index] == honest_lines[index]


def test_thirty_cut_times_name_five_and_count_twenty_five(tmp_path):
    _history(tmp_path, _rows(30, not_checked=["edges cut"]))
    note = trend.trend_report(tmp_path, limit=30)["notes"][0]
    times = [trend._timestamp(minute * 60.0) for minute in range(30)]
    assert note.startswith(f"The cycles of 30 snapshots ({', '.join(times[:5])}, and 25 more) were counted")


def test_five_cut_times_are_all_named_as_today(tmp_path):
    _history(tmp_path, _rows(5, not_checked=["edges cut"]))
    note = trend.trend_report(tmp_path)["notes"][0]
    times = [trend._timestamp(minute * 60.0) for minute in range(5)]
    assert note.startswith(f"The cycles of 5 snapshots ({', '.join(times)}) were counted")


def test_twelve_recorded_notes_show_five_and_one_line_for_the_rest(tmp_path):
    rows = _rows(12)
    for index, row in enumerate(rows):
        row["not_checked"] = [f"note {index}"]
    _history(tmp_path, rows)
    lines = _text(tmp_path).splitlines()
    start = next(index for index, line in enumerate(lines) if line.startswith("The cycles of 12 snapshots"))
    assert lines[start + 1:start + 6] == [f"note {index}" for index in range(5)]
    assert lines[start + 6] == ("and 7 more notes recorded by the snapshots: headrace trend --format json gives each "
                                "snapshot whole")
    assert trend.trend_report(tmp_path, limit=12)["notes"][1:] == [f"note {index}" for index in range(12)]


def test_a_recorded_note_wider_than_the_line_width_is_cut_in_the_text_and_in_the_report(tmp_path):
    _history(tmp_path, _rows(2, not_checked=["n" * 10_000]))
    report = trend.trend_report(tmp_path)
    assert report["notes"][1] == "n" * 397 + "..."
    assert "n" * 397 + "..." in _text(tmp_path).splitlines()


def test_a_long_largest_file_is_cut_to_the_line_width(tmp_path):
    _history(tmp_path, _rows(2, largest_file="d/" * 5000 + "a.py", largest_file_lines=7))
    last = _text(tmp_path).splitlines()[2]
    assert last.endswith("7 " + "d/" * 197 + "d" + "...")  # 400 characters of the cell, the dots included


def test_an_honest_history_gives_today_s_text_byte_for_byte(tmp_path):
    rows = _rows(3, largest_file="src/app.py", largest_file_lines=420)
    rows[1]["not_checked"] = ["edges cut"]
    _history(tmp_path, rows)
    times = [trend._timestamp(minute * 60.0) for minute in range(3)]
    header = (f"{'Time':<20}  {'Files':<5}  {'Functions':<9}  {'Files>limit':<11}  {'Functions>limit':<15}  "
              f"{'Cycles':<6}  Largest file")
    assert _text(tmp_path).splitlines()[:4] == [header] + [
        f"{times[index]}  {str(index + 1):<5}  {'0':<9}  {'0':<11}  {'0':<15}  {'0':<6}  420 src/app.py"
        for index in range(3)]
    notes = trend.trend_report(tmp_path)["notes"]
    assert notes[0].startswith(f"The cycles of 1 snapshot ({times[1]}) were counted") and notes[1:] == ["edges cut"]
