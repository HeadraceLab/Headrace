"""The precision of the identity harness's announcements of the counts the MCP answers gained (design K6, C2c and line
N; ledger row N-258; tests/conformance/announced.json). mcp.out holds each answer as indented JSON and a count stands
at one depth, so each pattern fixes the indent and every character of its line but the number, and the entry of the
line that moved to the front names the whole lines of its three copies: a count at another depth, another key, a
warning whose words change and a list that changes elsewhere are stray. The cut-outs are the real lines of copy shiny
as the harness holds them without tree-sitter, on main 60129f6f and on the join 243f85de (lead-12f584f7,
lead-243f85de). The entries are read through conformance.announced.entry_or_skip (merge-to-main empties
announced.json, so on main the tests skip)."""
from conformance import announced

NOTES, WARNINGS, FIRST, SNAPSHOTS = ("k6-c2c-notes-counted-harness", "k6-n-warnings-counted-harness",
                                     "k6-n-unmeasured-lengths-first-harness", "n258-snapshots-counted-harness")
MARK = ('        "DESCRIPTION: marks revdep as the output of an R tool, a directory the scan does not enter; no file '
        'under it is checked"')
LENGTHS = ('        "function lengths for JavaScript/TypeScript are not measured (install the tree-sitter extra: '
           "'/path/to/headrace[tree-sitter]' with pip install, pipx install --force or uv tool install); scan_project "
           'gives them as null"')
# An answer with a warning of the scan and the line about function lengths: the line moves to the front and the
# count follows the list
TWO_MAIN = '       "warnings": [\n' + MARK + ",\n" + LENGTHS + "\n       ]\n      },\n"
TWO_JOIN = '       "warnings": [\n' + LENGTHS + ",\n" + MARK + '\n       ],\n       "warnings_count": 2\n      },\n'
# An answer without a warning, the answer of scan_trend, and a check's answer
NONE_MAIN = '       "warnings": []\n      },\n'
NONE_JOIN = '       "warnings": [],\n       "warnings_count": 0\n      },\n'
TREND_MAIN = '         "timestamp": "<volatile>"\n        }\n       ],\n       "total": 1\n      },\n'
TREND_JOIN = ('         "timestamp": "<volatile>"\n        }\n       ],\n'
              '       "snapshots_count": 1,\n       "total": 1\n      },\n')
CHECK_MAIN = ('        "methods per class and unused imports: not made for this language"\n       ],\n'
              '       "skips": [],\n')
CHECK_JOIN = ('        "methods per class and unused imports: not made for this language"\n       ],\n'
              '       "skipped_checks_count": 2,\n       "skips": [],\n')


def _stray(names, before: str, after: str) -> list:
    return announced.stray_lines(before, after, [announced.entry_or_skip(name) for name in names])


def test_the_entries_allow_the_real_pairs():
    assert _stray((WARNINGS, FIRST), TWO_MAIN, TWO_JOIN) == []
    assert _stray((WARNINGS,), NONE_MAIN, NONE_JOIN) == []
    assert _stray((SNAPSHOTS,), TREND_MAIN, TREND_JOIN) == []
    assert _stray((NOTES,), CHECK_MAIN, CHECK_JOIN) == []


def test_each_entry_allows_its_own_lines_alone():
    """The count of one entry is stray under the others, and the count of the warnings does not allow the move"""
    assert _stray((WARNINGS, FIRST, SNAPSHOTS), CHECK_MAIN, CHECK_JOIN) == ['+       "skipped_checks_count": 2,']
    assert _stray((NOTES, WARNINGS, FIRST), TREND_MAIN, TREND_JOIN) == ['+       "snapshots_count": 1,']
    assert _stray((NOTES, FIRST, SNAPSHOTS), NONE_MAIN, NONE_JOIN) != []
    assert _stray((NOTES, WARNINGS, SNAPSHOTS), TWO_MAIN, TWO_JOIN) == [
        "-" + MARK + ",", "-" + LENGTHS, "+" + LENGTHS + ",", "+" + MARK]


def test_a_count_at_another_depth_or_of_another_form_is_stray():
    deeper = CHECK_JOIN.replace('       "skipped_checks_count"', '        "skipped_checks_count"', 1)
    assert deeper != CHECK_JOIN and _stray((NOTES,), CHECK_MAIN, deeper) != []
    assert _stray((NOTES,), CHECK_MAIN, CHECK_JOIN.replace('_count": 2,', '_count": "2",', 1)) != []
    assert _stray((NOTES,), CHECK_MAIN, CHECK_JOIN.replace('_count": 2,', '_count": 2', 1)) != []
    assert _stray((SNAPSHOTS,), TREND_MAIN, TREND_JOIN.replace('_count": 1,', '_count": null,', 1)) != []
    # a count of the warnings followed by another key is another change (the list cut, with warnings_omitted)
    assert _stray((WARNINGS,), NONE_MAIN, NONE_JOIN.replace('_count": 0', '_count": 0,', 1)) != []


def test_another_key_and_a_changed_total_are_stray():
    names = (NOTES, WARNINGS, FIRST, SNAPSHOTS)
    assert _stray(names, TREND_MAIN, TREND_JOIN.replace('"total": 1', '"total": 2', 1)) != []
    assert _stray(names, TREND_MAIN, TREND_JOIN.replace("snapshots_count", "snapshots_folded", 1)) != []
    assert _stray(names, NONE_MAIN, NONE_JOIN.replace("warnings_count", "warnings_omitted", 1)) != []


def test_a_warning_whose_words_change_is_stray():
    """The entry of the move names the whole lines: the scan's warning and the line about function lengths can change
    nothing but the comma at their end"""
    names = (NOTES, WARNINGS, FIRST, SNAPSHOTS)
    assert _stray(names, TWO_MAIN, TWO_JOIN.replace("revdep", "revdeps", 1)) != []
    assert _stray(names, TWO_MAIN, TWO_JOIN.replace("pipx install --force", "pipx install", 1)) != []
    assert _stray(names, TWO_MAIN, TWO_JOIN.replace("a directory the scan does not enter", "a directory", 1)) != []


def test_the_move_is_announced_for_its_three_copies_alone():
    first = announced.entry_or_skip(FIRST)
    assert first["harness_outputs"] == [f"py3.12/{copy}/mcp.out" for copy in ("composer", "laravel", "shiny")]
    assert announced.matching("py3.12/shiny/mcp.out", [first], announced.HARNESS) == [first]
    assert announced.matching("ts3.12/shiny/mcp.out", [first], announced.HARNESS) == []
    assert announced.matching("py3.12/dplyr/mcp.out", [first], announced.HARNESS) == []
