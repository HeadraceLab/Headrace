"""The precision of the identity harness's entry of line R-A's instructions line (tests/conformance/announced.json,
ra2-values-quoted-harness; the lead's ruling 5 (b) of 2026-12-13): mcp.out holds the whole instructions as one line,
and the entry allows exactly the lines of the gate's baseline and of the head, each in full, the project directory
alone left open: bare before, quoted after. Any other change of that line is stray. The two lists pair by position.
Read through conformance.announced.entry_or_skip (merge-to-main empties announced.json, so on main the test skips)."""
import re

from conformance import announced

NAME = "ra2-values-quoted-harness"
BARE, QUOTED = "[^')][^)]*", "'[^)]*'"  # the project directory, the only part a pattern leaves open
HEAD = '    "instructions": "Headrace checks this project ('
PASS_RULE = "is below 60."


def _line(pattern: str, open_part: str, directory: str) -> str:
    """The line a full-line pattern of the entry matches: re.escape undone, the open project directory given"""
    assert pattern.startswith("^") and pattern.endswith("$") and pattern.count(open_part) == 1, pattern[:120]
    head, tail = (re.sub(r"\\(.)", r"\1", part) for part in pattern[1:-1].split(open_part))
    return head + directory + tail


def _pairs(entry):
    assert len(entry["removed"]) == len(entry["added"]) > 0
    return [(_line(old, BARE, "/a/project"), _line(new, QUOTED, "'/a/project'"))
            for old, new in zip(entry["removed"], entry["added"])]


def test_every_pattern_is_one_whole_line_of_the_instructions_with_the_directory_bare_before_and_quoted_after():
    entry = announced.entry_or_skip(NAME)
    for (before, after), old, new in zip(_pairs(entry), entry["removed"], entry["added"]):
        assert before.startswith(HEAD + "/a/project) ") and after.startswith(HEAD + "'/a/project') "), (before[:90], after[:90])
        assert re.fullmatch(old[1:-1], before) and re.fullmatch(new[1:-1], after)
        assert not re.search(old, before.replace("(/a/project)", "('/a/project')", 1)), "a removed line has a bare directory"
        assert not re.search(new, after.replace("('/a/project')", "(/a/project)", 1)), "an added line has a quoted directory"


def test_the_real_pairs_pass_and_any_other_change_of_the_line_is_stray():
    """A line of the head replacing its line of the baseline passes; the same line with one sentence changed (the pass
    rule's 60) is stray, as added and as removed"""
    entry = announced.entry_or_skip(NAME)
    for before, after in _pairs(entry):
        assert announced.stray_lines(before + "\n", after + "\n", [entry]) == []
        assert PASS_RULE in before and PASS_RULE in after
        assert announced.stray_lines(before + "\n", after.replace(PASS_RULE, "is below 90.", 1) + "\n", [entry]) != []
        assert announced.stray_lines(before.replace(PASS_RULE, "is below 90.", 1) + "\n", after + "\n", [entry]) != []


def test_the_entry_is_the_harness_reader_s_alone_and_names_mcp_out_of_every_project():
    """Every reference repository's instructions change (the project directory is quoted in each), so the entry names
    the output of all of them and no project by its name"""
    entry = announced.entry_or_skip(NAME)
    assert not entry.get("outputs")
    assert entry["harness_outputs"] == ["*/mcp.out"]
