"""The sixth table (headrace.core_person_outputs, the designer's Q13; step 7 of the design of the result of a check),
held by the four tests the note on the table names, generated from its rows: (1) every mandatory cell of every row is
shown, or shown with a filter the design or a ruling allows for the mandatory set and a document states; (2) each cell
that shows a field is produced on the conformance projects where the field is present (conformance.person_outputs
computes its words from the reference result); (3) each filter names a document sentence that exists; (4) a field of
the result table without a cell in every row fails."""
from pathlib import Path

import pytest

from conformance.person_outputs import CONTAINERS, FILTERS as PREDICATES, PROBES, REPORT_FILTERS, Input, staged_notes
from conformance.result_projects import CHECKED, DIRECTORY_ONLY, NOT_CHECKED, run_all
from conformance.results import MERGED_NOTES, REFERENCE, shown, shown_notes
from headrace.core_person_outputs import (CELLS, COLUMNS, FILTERED, FILTERS, LACKING, MANDATORY, NOT_SHOWN, OWN_VALUES,
                                        ROWS, SHOWN, SPEC)
from headrace.core_result_fields import DIRECTORY, FIELDS, FILE, entry_points

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    return run_all(tmp_path_factory)


# ---------- (4) and the shape of the table ----------

def test_the_rows_are_the_ten_outputs_for_a_person():
    expected = [(scope, entry) for scope in (FILE, DIRECTORY) for entry in entry_points(scope, structured=False)]
    assert list(ROWS) == expected and len(ROWS) == 10


def test_every_field_of_the_result_table_has_a_cell_in_every_row():
    """(4): the columns are read from the result table itself, so a field added there without its cells fails"""
    lacking = [(field.path, row) for field in FIELDS for row in ROWS if row not in CELLS.get(field.path, {})]
    assert lacking == []


def test_every_column_states_each_row_once_and_no_column_is_unknown():
    twice = [(column.path, row) for column in SPEC for row in ROWS
             if sum(row in rows for rows, _ in column.cells) != 1]
    assert twice == [] and sorted(column.path for column in SPEC) == sorted(COLUMNS)
    assert set(COLUMNS) == {field.path for field in FIELDS} | set(OWN_VALUES)


def test_a_one_file_report_s_circular_dependencies_line_has_no_column():
    """Answer 9 B: the line is dropped, so the table holds no value of one file's cycles"""
    assert not [column for column in COLUMNS if "cycle" in column and column != "total_cycles"]
    assert {cell.kind for row, cell in CELLS["total_cycles"].items() if row[0] == FILE} == {NOT_SHOWN}


def test_every_filter_of_the_table_has_its_predicate_in_the_test_support():
    from conformance.person_outputs import UNREAD_FILTERS
    assert UNREAD_FILTERS == []


def test_every_cell_is_of_one_kind_and_says_what_it_needs():
    wrong = [(column, row) for column, cells in CELLS.items() for row, cell in cells.items()
             if cell.kind not in (SHOWN, NOT_SHOWN, FILTERED) or (cell.kind != NOT_SHOWN and not cell.place)
             or ((cell.kind == FILTERED) != bool(cell.filter)) or (cell.filter and cell.filter not in FILTERS)]
    assert wrong == []


def test_the_result_table_states_no_difference_of_an_output_for_a_person():
    """The cells of the result table's group "outputs for a person" moved here (step 7)"""
    from headrace.core_result_facts import DEPRECATED_CELLS, DIFFERS, LEAVES_OUT
    person = set(ROWS)
    assert [key for facts in (LEAVES_OUT, DIFFERS, DEPRECATED_CELLS) for key in facts if key in person] == []


# ---------- (1) the mandatory set ----------

# _mandatory_cells derives its strict expected failures from LACKING of src/headrace/core_person_outputs.py; an entry is
# added only by the lead, with a reason, seen by an independent look (L2), and is written there.
def _mandatory_cells():
    cases = []
    for column, rows in MANDATORY.items():
        for scope, entry in rows:
            reason = LACKING.get((scope, entry, column))
            marks = [pytest.mark.xfail(strict=True, reason=f"held for the lead: {reason}")] if reason else []
            cases.append(pytest.param(column, scope, entry, id=f"{column}-{entry}-{scope}", marks=marks))
    return cases


@pytest.mark.parametrize("column,scope,entry", _mandatory_cells())
def test_every_mandatory_cell_is_shown_or_filtered_with_its_document(column, scope, entry):
    cell = CELLS[column][(scope, entry)]
    if cell.kind == FILTERED:
        stated = FILTERS[cell.filter]
        assert stated.mandatory and stated.document and stated.sentence, (cell.filter, stated)
    else:
        assert cell.kind == SHOWN


def test_the_mandatory_set_is_the_designs():
    assert set(MANDATORY) == {"file", "go_ahead", "risk_score", "violations[].message", "thresholds.source",
                              "thresholds.sources", "thresholds.override", "thresholds.by_family", "skipped_checks",
                              "block_reason", "violations[].rule_id", "violations[].rule_source"}  # answer 2, S3
    assert all(set(MANDATORY[column]) == set(ROWS) for column in ("file", "go_ahead", "risk_score",
                                                                    "violations[].message", "thresholds.source",
                                                                    "skipped_checks"))


# ---------- (3) the filters' documents ----------

@pytest.mark.parametrize("key", sorted({cell.filter for cells in CELLS.values() for cell in cells.values()
                                        if cell.filter}))
def test_every_filter_names_a_document_sentence_that_exists(key):
    stated = FILTERS[key]
    users = [(column, row) for column, cells in CELLS.items() for row, cell in cells.items() if cell.filter == key]
    if not stated.document:  # a filter no document states only on a cell held for the lead
        assert all((row[0], row[1], column) in LACKING for column, row in users), users
        return
    text = " ".join((ROOT / stated.document).read_text(encoding="utf-8").split())
    assert stated.sentence in text, (key, stated.document)


# ---------- (2) each cell that shows a field is produced ----------

def _inputs(runs, scope: str, entry: str):
    """(output, reference, report's answer, the references of the files staged with it) of every conformance input of
    the row: each variant's directory, or every file the one-file entry points ran for (pre-commit stages each in the
    repository where the files before it are staged)"""
    for variant, found in runs.items():
        if scope == DIRECTORY:
            directory = found["directory"]
            yield directory[entry], directory[REFERENCE[DIRECTORY]], directory["cli.report.json"], []
        elif variant not in DIRECTORY_ONLY:
            staged = []
            for rel in CHECKED + NOT_CHECKED:
                staged.append(found["file"][(REFERENCE[FILE], rel)])
                yield found["file"][(entry, rel)], staged[-1], found["file"][("cli.report.json", rel)], list(staged)


def _as_shown(reference: dict, scope: str, entry: str, staged) -> dict:
    """The reference with the entry point's stated filters by kind applied: its findings, and its notes (pre-commit:
    those of the files staged with it, merged)"""
    notes = (staged_notes(staged) if entry in MERGED_NOTES else
             shown_notes(entry, reference.get("skipped_checks") or [], scope, reference.get("file", "")))
    return {**reference, "violations": shown(entry, reference.get("violations") or [], scope),
            "skipped_checks": notes}


# The cells that no conformance input exercises, with why (each shows a field the projects do not hold, or holds a
# filter no input meets): stated, so that a probe that never runs cannot pass unseen
UNEXERCISED = {
    "skips": "no conformance project holds a cut (tests/test_skips_in_every_output.py holds it)",
    **{path: ("no conformance project holds a directory a file switched off "
              "(tests/test_check_dot_names_switched_off_directories.py)")
       for path in ("directories_not_entered", "directories_not_entered[].path", "directories_not_entered[].by",
                    "directories_not_entered[].rule", "directories_not_entered[].note")},
    "skips[].note": "as skips",
    **{f"second_opinion.{name}": ("no conformance project runs a program (NOT_PRODUCED in tests/test_conformance_"
                                  "results.py); tests/test_k9_consent_names_the_command.py holds the line in every "
                                  "output") for name in ("command", "program", "enabled_by")},
    "analysis_mode": ("exercised without the tree-sitter extra only (the multi variant's Go file reads `own`); with the "
                      "extra no conformance file of a language with a grammar reads `own`"),
    "files[].analysis_mode": "as analysis_mode", "analysis_modes": "as analysis_mode",
    "thresholds.warn_file_lines": "no conformance project sets a warning limit",
    "thresholds.warn_function_lines": "no conformance project sets a warning limit",
    "unmeasured_functions": "tree-sitter measures every function where it is installed (NOT_PRODUCED)",
    **{f"unmeasured_functions.{name}": "as unmeasured_functions" for name in ("total", "files", "by_language")},
    "base": "no conformance project is a repository with a revision (tests/test_cli_base.py holds base)",
    "base.revision": "as base", "base.files": "as base",
    "links_not_entered": ("no conformance project holds a symbolic link (NOT_PRODUCED); the grid of entry point by link "
                          "state holds the line in every output, tests/test_links_named_grid.py"),
    **{f"links_not_entered[].{name}": "as links_not_entered" for name in ("path", "target", "state", "reason")},
}
_PRE_COMMIT = ("cli.pre-commit", "cli.pre-commit.worktree")
UNEXERCISED_CELLS = {
    **{("summary", entry, FILE): "no conformance project stages a file under a directory the scan skips"
       for entry in _PRE_COMMIT},
    **{("thresholds.by_family", entry, FILE): "pre-commit's reference is one file's result, which has no by_family"
       for entry in _PRE_COMMIT},
    **{("suggestions", "cli.report.html", scope): "no conformance project has a circular dependency"
       for scope in (FILE, DIRECTORY)},
    **{("summary", entry, DIRECTORY): "no conformance directory is one no check ran for" for entry in (
        "cli.check.text", "cli.check.markdown", "cli.report.markdown", "cli.report.html")},
    ("block_reason", "cli.check.markdown", FILE): "no conformance variant refuses a file no check ran for (a rule at "
                                                  "threshold 0): the state grid's threshold-0 cells hold it (G-1), and "
                                                  "tests/test_state_said_opinion_words.py",
}


def _shown_cells():
    return [pytest.param(column, scope, entry, id=f"{column}-{entry}-{scope}")
            for column, cells in CELLS.items() for (scope, entry), cell in cells.items()
            if cell.kind != NOT_SHOWN and column not in CONTAINERS]


@pytest.mark.parametrize("column,scope,entry", _shown_cells())
def test_every_cell_that_shows_a_field_is_produced(column, scope, entry, runs):
    cell, probe = CELLS[column][(scope, entry)], PROBES[column]
    ran, missed = 0, []
    for output, reference, report, staged in _inputs(runs, scope, entry):
        reference = _as_shown(reference, scope, entry, staged)
        if cell.filter in PREDICATES:
            reference = PREDICATES[cell.filter](reference, report)
            if reference is None:
                continue
        report = REPORT_FILTERS[cell.filter](report) if cell.filter in REPORT_FILTERS else report
        found = probe(Input(output, reference, report, entry))
        if found is not None:
            ran += 1
            missed += [] if found else [reference.get("file")]
    assert missed == []
    if ran == 0:
        assert column in UNEXERCISED or (column, entry, scope) in UNEXERCISED_CELLS, "no input exercises the cell"
