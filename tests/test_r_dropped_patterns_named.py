"""A dropped pattern of an R manifest is named in the result of a check, on every road (the designer, 2026-12-12: "a
pattern dropped, a budget reached or a file not used must be **named in the result**, never dropped in silence"; the
first look at line rd3, F4, and the lead's order w72, point 10): the R package model hands ONE note for each manifest
to the collector in hand (line rc's road, result_notes), with the count of its patterns not used and the first of
them, each pattern cut and written through the road's one exit.

The patterns here are refused at the reading (they do not compile, or name an unknown POSIX class): nothing slow runs.
"""
import json
from pathlib import Path

import pytest

from headrace.visible import FIRST_NAMED

LONG = "(" + "x" * 200  # does not compile; its text is cut in the note
BAD_LINES = ["(", "^[a", LONG] + [f"[z{index}" for index in range(9)]  # twelve lines that do not compile
IGNORE_NOTE = f".Rbuildignore: {len(BAD_LINES)} patterns are not used: the pattern '(' is not a regular expression " \
              "Headrace can read; the pattern '^[a' is not a regular expression Headrace can read; the pattern '"
NAMESPACE_NOTE = ("NAMESPACE: 1 pattern is not used: the exportPattern '[[:nope:]]' is not a regular expression "
                  "Headrace can read")


def _package(tmp_path: Path) -> Path:
    root = tmp_path / "rpkg"
    (root / "R").mkdir(parents=True)
    (root / "DESCRIPTION").write_text("Package: demo\nVersion: 0.1\n", encoding="utf-8")
    (root / "NAMESPACE").write_text('export(f)\nexportPattern("[[:nope:]]")\n', encoding="utf-8")
    (root / ".Rbuildignore").write_text("\n".join(BAD_LINES + ["^data-raw$"]) + "\n", encoding="utf-8")
    (root / "R" / "f.R").write_text("f <- function(x) {\n  x + 1\n}\n", encoding="utf-8")
    return root


def _roads(root: Path):
    """{road: the text of its answer} for each road a check of the package takes"""
    from headrace import Headrace
    from conformance.entry_calls import cli, tool
    found = {"api check_file": "\n".join(Headrace(str(root)).check_file(str(root / "R" / "f.R")).skipped_checks)}
    for argv in (("check", "R/f.R"), ("check", "."), ("check", "--format", "json", "."),
                 ("report", "--format", "json", ".")):
        found["cli " + " ".join(argv)] = cli(root, *argv)[1]
    for name, arguments in (("check_file", {"file_path": "R/f.R"}),
                            ("pre_flight_check", {"file_path": "R/f.R", "code": "g <- function() 1\n"}),
                            ("check_new_code", {"file_path": "R/g.R", "code": "g <- function() 1\n"}),
                            ("check_naming", {"file_path": "R/f.R", "code": "g <- function() 1\n"}),
                            ("check_project", {})):
        found["mcp " + name] = json.dumps(tool(root, name, arguments), ensure_ascii=False)
    return found


@pytest.fixture(scope="module")
def roads(tmp_path_factory):
    return _roads(_package(tmp_path_factory.mktemp("r-dropped")))


def _results(text):
    """The notes of every result an answer holds: each list under a key skipped_checks of a JSON answer (a directory's
    own result and each file's, a report's items), or the lines of a text answer as one result"""
    try:
        answer = json.loads(text)
    except ValueError:
        return [text.splitlines()]
    found = []

    def walk(value):
        if isinstance(value, dict):
            for key, inner in value.items():
                if key == "skipped_checks" and isinstance(inner, list):
                    found.append(inner)
                else:
                    walk(inner)
        elif isinstance(value, list):
            for inner in value:
                walk(inner)
    walk(answer)
    return found


@pytest.mark.parametrize("road", ["api check_file", "cli check R/f.R", "cli check .", "cli check --format json .",
                                  "cli report --format json .", "mcp check_file", "mcp pre_flight_check",
                                  "mcp check_new_code", "mcp check_naming", "mcp check_project"])
def test_each_manifest_s_dropped_patterns_are_named_once_on_every_road(roads, road):
    """One note for each manifest, whatever the number of its patterns not used, in each result that names it, and
    some result of the road names it. The exportPattern is not tried where the road's model holds no name a package
    defines (check_naming), so its manifest has no pattern dropped there. Mutants: no note; a note for each pattern"""
    results = _results(roads[road])
    for start, sentence in ((".Rbuildignore: ", IGNORE_NOTE), ("NAMESPACE: ", NAMESPACE_NOTE)):
        if road == "mcp check_naming" and start == "NAMESPACE: ":
            continue
        naming = [[note for note in notes if start in note and "not used" in note] for notes in results]
        assert any(naming), (road, start, roads[road][:3000])
        for named in naming:
            assert len(named) <= 1 and all(note.lstrip().startswith(sentence) or sentence in note for note in named), \
                (road, named)


def test_the_note_names_the_first_patterns_and_counts_the_rest(roads):
    """The note names FIRST_NAMED patterns and the number of the others, never all of a manifest that may hold
    32,768 lines. Mutant: every pattern named"""
    note = next(line for line in roads["api check_file"].splitlines() if line.startswith(".Rbuildignore: "))
    assert note.count("the pattern '") == FIRST_NAMED, note
    assert note.endswith(f"; and {len(BAD_LINES) - FIRST_NAMED} more"), note


def test_a_long_pattern_is_cut_in_the_note_and_in_the_log(roads, tmp_path, caplog):
    """The pattern's text is the repository's and may be 64 KB long: it is cut where the sentence is made, for the
    note and the log alike. Mutant: the whole pattern written"""
    import logging
    from headrace.r_manifests import PATTERN_SHOWN_CHARS, r_package_model
    note = next(line for line in roads["api check_file"].splitlines() if line.startswith(".Rbuildignore: "))
    assert LONG not in note and f"'{LONG[:PATTERN_SHOWN_CHARS - 3]}...'" in note, note
    root = _package(tmp_path)
    with caplog.at_level(logging.WARNING, logger="headrace"):
        r_package_model(root, [{"path": "R/f.R"}])
    logged = "\n".join(record.getMessage() for record in caplog.records)
    assert LONG not in logged and f"'{LONG[:PATTERN_SHOWN_CHARS - 3]}...'" in logged, logged


def test_a_pattern_of_exactly_the_shown_length_is_shown_whole():
    """The second look's l-09: only a pattern longer than PATTERN_SHOWN_CHARS is cut. Mutant: one of exactly that
    length cut"""
    from headrace.r_manifests import PATTERN_SHOWN_CHARS, _shown_pattern
    assert _shown_pattern("p" * PATTERN_SHOWN_CHARS) == "p" * PATTERN_SHOWN_CHARS
    assert _shown_pattern("p" * (PATTERN_SHOWN_CHARS + 1)) == "p" * (PATTERN_SHOWN_CHARS - 3) + "..."


def test_a_note_of_exactly_the_first_named_patterns_names_them_all_with_no_more():
    """The second look's l-10: "; and N more" only when more than FIRST_NAMED patterns are not used. Mutant: "; and 0
    more" after exactly FIRST_NAMED"""
    from headrace.r_manifests import _name_in_result
    from headrace.result_notes import check_in_hand, notes_in_hand
    clauses = [f"the pattern '({index}' is not a regular expression Headrace can read" for index in range(FIRST_NAMED)]
    with check_in_hand():
        _name_in_result({(".Rbuildignore", "ignore"): clauses})
        notes = list(notes_in_hand())
    assert notes == [f".Rbuildignore: {FIRST_NAMED} patterns are not used: {'; '.join(clauses)}"], notes


def test_outside_a_check_the_model_names_nothing_and_does_not_raise(tmp_path):
    """The model built outside any check (headrace init's inference, a direct caller) hands no note: nothing in hand
    carries it; the log still names it"""
    from headrace.r_manifests import r_package_model
    from headrace.result_notes import notes_in_hand
    r_package_model(_package(tmp_path), [{"path": "R/f.R"}])
    assert notes_in_hand() == ()
