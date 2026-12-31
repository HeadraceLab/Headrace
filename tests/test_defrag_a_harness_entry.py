"""The precision of the identity harness's entry of design A's instructions line (tests/conformance/announced.json,
defrag-a-instructions-harness; the lead's ruling 5 (b) of 2026-12-13, the second look's M3): mcp.out holds the whole
instructions as one line, and the entry allows exactly the lines of the gate's baseline and of the head, each in full:
any other change of that line is stray. Read through conformance.announced.entry_or_skip (merge-to-main empties
announced.json, so on main the test skips)."""
import re

from conformance import announced

NAME = "defrag-a-instructions-harness"
OPEN_PATH = "[^)]*"


def _literal(pattern: str) -> str:
    """A line a full-line pattern of the entry matches: re.escape undone, the open project path (the only part left
    open: a path of a machine is no text of the repository) given as a path"""
    assert pattern.startswith("^") and pattern.endswith("$"), pattern
    assert pattern.count(OPEN_PATH) == 1, pattern[:120]
    return re.sub(r"\\(.)", r"\1", pattern[1:-1].replace(OPEN_PATH, "/a/project"))


def test_every_pattern_is_one_whole_line_of_the_instructions():
    entry = announced.entry_or_skip(NAME)
    for pattern in entry["added"] + entry["removed"]:
        line = _literal(pattern)
        assert re.fullmatch(pattern[1:-1], line) and '"instructions": "Headrace checks ' in line, pattern[:120]


def test_the_real_pairs_pass_and_any_other_change_of_the_line_is_stray():
    """A line of the head replacing a line of the baseline passes; the same line with one sentence changed (the pass
    rule's 60) is stray, as added and as removed"""
    entry = announced.entry_or_skip(NAME)
    before, after = _literal(entry["removed"][0]), _literal(entry["added"][0])
    assert announced.stray_lines(before + "\n", after + "\n", [entry]) == []
    assert "is below 60." in after
    assert announced.stray_lines(before + "\n", after.replace("is below 60.", "is below 90.", 1) + "\n", [entry]) != []
    assert announced.stray_lines(before.replace("is below 60.", "is below 90.", 1) + "\n", after + "\n", [entry]) != []
    assert entry["harness_outputs"] and all(item.endswith("/mcp.out") for item in entry["harness_outputs"])
