"""The conformance table of the recognizers (tests/conformance/recognized_forms.py; design K13, the frame L0, and the
lead's ruling of 2026-12-22, points 4 and 9): every row's sentinel is recorded, or not, as the row says, on every road
that reads the row's kind (the scan, check_file and check_new_code: two roads, one answer), and every language of the
table of languages has a row of every kind, so that a new language or a new kind cannot come without its rows."""
from pathlib import Path

import pytest

from conformance import recognized_forms
from conformance.recognized_forms import KINDS, READS, ROADS, ROWS, missing_pairs

RUN = [row for row in ROWS if row.source is not None]


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _said(row, root: Path) -> dict:
    """road -> what the road says of the row's file, each road that reads the row's kind asked"""
    from headrace import Headrace
    guard = Headrace(str(_write(root, recognized_forms.project_files(row))))
    path = recognized_forms.PATHS[row.language]
    ask = {"scan": lambda: recognized_forms.scan_text(guard.project_map, path),
           "check_file": lambda: recognized_forms.check_text(guard.check_file(path)),
           "check_new_code": lambda: recognized_forms.check_text(guard.check_new_code(path, row.source))}
    return {road: ask[road]() for road in recognized_forms.roads(row)}


@pytest.mark.parametrize("row", RUN, ids=[f"{row.language}-{row.kind}-{row.name}" for row in RUN])
def test_the_sentinel_is_recorded_as_the_row_says_on_every_road_that_reads_its_kind(row, tmp_path):
    said = _said(row, tmp_path)
    seen = {road: "recorded" if row.sentinel in text else "not recorded" for road, text in said.items()}
    assert seen == dict.fromkeys(said, row.expected), f"{row.language} {row.kind} {row.name!r}: {row.note}"


def test_every_language_has_a_row_for_every_kind():
    assert missing_pairs(recognized_forms.languages(), ROWS) == []


def test_the_languages_are_those_of_the_table_of_languages(monkeypatch):
    """A language added to the table of languages without rows here is found missing"""
    from headrace import language_table
    assert recognized_forms.languages() == [row.name for row in language_table.ROWS]
    monkeypatch.setattr(language_table, "ROWS", language_table.ROWS + (language_table.ROWS[-1]._replace(name="newlang"),))
    assert missing_pairs(recognized_forms.languages(), ROWS) == [("newlang", kind) for kind in KINDS]


def test_each_family_file_holds_the_rows_of_its_own_languages_and_the_table_gathers_them_all():
    from headrace.language_table import FAMILY_ROWS
    gathered = []
    for family in FAMILY_ROWS:
        rows = recognized_forms.family_module(family.name).ROWS
        assert {row.language for row in rows} <= set(family.languages), family.name
        gathered += rows
    assert gathered == ROWS


def test_every_kind_is_read_on_its_roads_and_every_row_is_well_formed():
    """Each kind names the roads that read it, and a row's file is written where its language's files are found"""
    assert set(READS) == set(KINDS) and all(READS[kind] and set(READS[kind]) <= set(ROADS) for kind in KINDS)
    assert set(recognized_forms.PATHS) == set(recognized_forms.languages())
    for row in ROWS:
        assert row.kind in KINDS and row.note, row
        if row.source is not None:
            assert row.expected in ("recorded", "not recorded") and row.sentinel, row
            assert row.sentinel not in recognized_forms.PATHS[row.language], row
        assert recognized_forms.roads(row) and set(recognized_forms.roads(row)) <= set(ROADS), row
        assert not row.roads or "roads:" in row.note, row


def test_a_row_that_records_nothing_has_a_twin_that_records_its_sentinel():
    """A row that says "not recorded" is no silence: the same language has a recorded row of the same kind or of the
    same sentinel (a generated file's twin is the declaration it hides), so that a road that records nothing at all
    cannot pass the table"""
    recorded = {pair for row in RUN if row.expected == "recorded"
                for pair in ((row.language, row.kind), (row.language, row.sentinel))}
    assert [(row.language, row.kind, row.name) for row in RUN if row.expected == "not recorded"
            and (row.language, row.kind) not in recorded and (row.language, row.sentinel) not in recorded] == []


def test_every_known_exception_names_its_ledger_row():
    import re
    exceptions = [row for row in ROWS if "known exception" in row.note]
    assert exceptions
    assert [row for row in exceptions if not re.search(r"\b(?:N|C\d\d|\d\d)-\d+\b", row.note)] == []
