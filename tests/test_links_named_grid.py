"""The grid of the stream links-named (queue row AZ14-2; the designer's entry 2 B of 2026-12-04 and the lead's rulings
on milestone 0): every entry point that says what a check did not look at, by the state of a symbolic link.

The cells of a row the ruling does not change equal the projection recorded on main f65cd425 (links_grid_main.json,
written by tests/conformance/links_grid.py). The rows of CHANGED are this ruling: each link the scan did not enter, in
a directory the scan enters and under a name it does not skip, is counted under the kind `symlink` and named with where
it leads, in the same words by every entry point, unless the scan enters its target (the designer's reading 8 of
2026-12-05: a link to a directory of the project the scan enters is neither counted nor named, its files are checked
under their own path; one to a directory the scan does not enter, ignored, under a default exclusion or outside the
scope, is); the links of a check are those under its target and in the scope; the scan's warnings (scan_project, and
the log on standard error) name every counted link of the project."""
import json
import re
import sys

import pytest

from conformance.links_grid import ENTRIES, RECORD, STATES, cell

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links (POSIX)")

ENOENT, ELOOP = "No such file or directory", "Too many levels of symbolic links"
# The ruling (AZ14-2): the links each changed row names, as (path, where it leads as written, state[, reason])
CHANGED = {
    "a directory outside": [("ext", "../outside", "outside")],
    "a directory outside, absolute": [("ext", "<base>/outside", "outside")],
    "nowhere": [("gone", "nowhere", "nowhere", ENOENT)],
    "a loop": [("loop", "loop", "nowhere", ELOOP)],
    "a loop of two": [("a", "b", "nowhere", ELOOP), ("b", "a", "nowhere", ELOOP)],
    "two levels deep": [("pkg/sub/l", "../../../outside", "outside")],
    "the only sources": [("src", "../real", "outside")],
    "a file nowhere": [("d.py", "missing.py", "nowhere", ENOENT)],
    "inside the scope": [("app/l", "../../outside", "outside")],
    "below the target": [("app/l", "../../outside", "outside")],
    "beside the target": [("lib/l", "../../outside", "outside")],
    "inside, the target ignored": [("src", "gen/sub", "inside")],
    "inside, the target under a default exclusion": [("src", "node_modules/pkg", "inside")],
    "inside, the target outside the scope": [("app/l", "../lib", "inside")],
    "inside, a chain to an excluded target": [("a", "b", "inside"), ("b", "node_modules/pkg", "inside")],
    "the parent of the root": [("up", "..", "outside")],
}
# The designer's letter 8 (a) of 2026-12-22 (a source file the project does not hold is not read): the row of a file
# link whose target lies outside the project, whose only change is the scan's warning on standard error that names
# the link as not read, in the words of its record (repository_files.not_held_record)
NOT_READ = {"a file outside": "fo.py"}
_NOT_READ_WORDS = ("cannot read {}: a symbolic link that leads outside the project; its names, imports and bodies are "
                   "not in the scan's results and no check of another file reads it, so a duplicate body with it is "
                   "not found and a dependency cycle through its imports is not seen")
# report builds the scan's results twice, and each build says the record on standard error
# (project_map._say_edge_cuts says it with every build): the warning stands there twice. Two is the KNOWN FAULT of
# ledger row N-238 (a record said once for each build of the results; `headrace report` builds them twice), not the
# wanted behaviour: the pin turns to one when that row is mended (the record itself, in skips and skipped_checks,
# stands once; the `warning:` line of _NOT_READ_EDGES below comes by another road and stays)
_NOT_READ_SAID = {"cli.report.markdown": 2}
# report shows the cycles and suggestions, which read the edges, so it also says the record where they are seen, as the
# note of edges that may be cut (resolution.edge_cut_notes, cli_cycles.warn_cut_edges; the look's k2scan-4)
_NOT_READ_EDGES = ("cli.report.markdown",)
# The rows whose check is asked about a path that holds none of the project's links (they are named by the scan only)
NOT_UNDER_TARGET = {"beside the target": "app"}
# The rows of a link whose target the scan enters (reading 8): as main, neither counted nor named (an exempt target
# too: the walk enters it and its files are counted under exempt by their own path, the lead's ruling L-b); asked of the
# record, so that a row that would leave CHANGED by accident is seen
ENTERED = ("a directory inside", "named as the path", "inside, a chain of two", "the project root",
           "inside, the target exempt")


def _entry(link) -> dict:
    found = {"path": link[0], "target": link[1], "state": link[2]}
    return {**found, "reason": link[3]} if len(link) > 3 else found


def _named(link) -> str:
    path, target, state = link[:3]
    if state == "nowhere":
        return f"{path} (a symbolic link that leads nowhere ({link[3]}))"
    return f"{path} (leads outside the project: {target})" if state == "outside" else f"{path} (leads to {target})"


def _noun(links) -> str:
    noun = "directory symbolic link" if all(link[2] != "nowhere" for link in links) else "symbolic link"
    return noun if len(links) == 1 else noun + "s"


def line(links) -> str:
    """The one line of the ruling: "the scan did not enter 1 directory symbolic link: src (leads to real)" """
    return f"the scan did not enter {len(links)} {_noun(links)}: " + ", ".join(_named(link) for link in links)


def _counts(recorded: dict, links) -> dict:
    kinds = {**recorded["by_kind"], **({"symlink": len(links)} if links else {})}
    return {"by_kind": dict(sorted(kinds.items(), key=lambda item: (-item[1], item[0]))),
            "total": recorded["total"] + len(links)}


_NOT_CHECKED = re.compile(r"(\d+) files? not checked \(([^)]*)\)")


def _with_files(match, links) -> str:
    """A recorded count of the files not checked ("1 file not checked (outside the scope 1)") with the links added, in
    the order of the counts ("1 file and 1 symbolic link not checked (outside the scope 1, symlink 1)")"""
    kinds = [(kind.rsplit(" ", 1)[0], int(kind.rsplit(" ", 1)[1])) for kind in match.group(2).split(", ")]
    kinds = sorted(kinds + [("symlink", len(links))], key=lambda item: (-item[1], item[0]))
    files, noun = int(match.group(1)), "symbolic link" if len(links) == 1 else "symbolic links"
    return (f"{files} {'file' if files == 1 else 'files'} and {len(links)} {noun} not checked ("
            + ", ".join(f"{kind} {count}" for kind, count in kinds) + ")")


def _count_line(recorded, links):
    """The text's count line of what was not checked (a report's Markdown has none: its verdict counts)"""
    if not links:
        return recorded
    if recorded is not None:
        return _NOT_CHECKED.sub(lambda match: _with_files(match, links), recorded)
    noun = "symbolic link" if len(links) == 1 else "symbolic links"
    return f"{len(links)} {noun} not checked (symlink {len(links)})"


def _verdict(recorded: str, links, nothing: bool, checked: int) -> str:
    """The verdict with the links: under which nothing was checked, the line after its reason; else the files that
    pass counted apart from what was not checked, as a file no check ran for is ("1 checked file passes; 1 symbolic
    link not checked (symlink 1)")"""
    if not links:
        return recorded
    if nothing:
        return recorded + f", {line(links)}"
    if _NOT_CHECKED.search(recorded):
        return _NOT_CHECKED.sub(lambda match: _with_files(match, links), recorded)
    passing = "1 checked file passes" if checked == 1 else f"all {checked} checked files pass"
    return re.sub(r"all \d+ files pass|1 file passes|all files pass", f"{passing}; {_count_line(None, links)}", recorded)


def expected(state: str, entry: str, recorded: dict, nothing: bool, checked: int):
    """The cell of a changed row: the recorded projection with the ruling's change"""
    every = CHANGED[state]
    links = [] if state in NOT_UNDER_TARGET else every
    found = dict(recorded)
    if entry == "mcp.scan_project":
        return {"warnings": recorded["warnings"] + [line(every)]}
    if "stderr" in recorded:
        found["stderr"] = sorted(recorded["stderr"] + [f"[headrace] WARNING: {line(every)}"])
    if entry == "cli.baseline":
        return found
    if "verdict" in recorded:  # a text for a person
        return {**found, "verdict": _verdict(recorded["verdict"], links, nothing, checked),
                "count": recorded["count"] if entry == "cli.report.markdown" else _count_line(recorded["count"], links),
                "links": [line(links)] if links else []}
    found.update(files_not_checked=_counts(recorded["files_not_checked"], links),
                 summary=_verdict(recorded["summary"], links, nothing, checked),
                 links_not_entered=[_entry(link) for link in links] or None)
    if entry == "cli.check.sarif":
        found["notes"] = [line([link]) for link in links]
    return found


def _recorded():
    return json.loads(RECORD.read_text(encoding="utf-8"))


def test_the_record_covers_the_grid():
    recorded = _recorded()
    assert set(recorded) == set(STATES) and all(set(row) == set(ENTRIES) for row in recorded.values())
    assert set(CHANGED) <= set(STATES) and not set(CHANGED) & set(ENTERED) and set(ENTERED) <= set(STATES)
    assert set(NOT_READ) <= set(STATES) and not set(NOT_READ) & set(CHANGED)


@pytest.mark.parametrize("entry", sorted(ENTRIES))
@pytest.mark.parametrize("state", sorted(STATES))
def test_every_entry_point_says_the_same_links(tmp_path, state, entry):
    recorded = _recorded()[state][entry]
    found = cell(tmp_path / "cell", state, entry)
    if state in NOT_READ:
        words = _NOT_READ_WORDS.format(NOT_READ[state])
        if "stderr" in recorded:
            recorded = {**recorded, "stderr": recorded["stderr"] + [f"[headrace] WARNING: {words}"]
                        * _NOT_READ_SAID.get(entry, 1) + ([f"warning: {words}"] if entry in _NOT_READ_EDGES else [])}
        if entry == "cli.check.sarif":  # the record's notification, as every record of a cut has one
            recorded = {**recorded, "notes": recorded["notes"] + [words]}
    if "stderr" in found:
        found["stderr"] = sorted(found["stderr"])
        recorded = {**recorded, "stderr": sorted(recorded["stderr"])}
    if state not in CHANGED:
        assert found == recorded
        return
    checked = len(_recorded()[state]["cli.check.json"]["checked"])
    assert found == expected(state, entry, recorded, not checked, checked)
