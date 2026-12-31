"""The test-file check's lookups against main, cell by cell (the stream test-file-salvage, 2026-12-05):
tests/conformance/lookup_grid.py runs every state of every place the lookups look into (directories and the candidate
test file itself, in all eleven families), through every entry point (the bytes paths included), under no key, a list
and append at both severities and through a baseline; main's answers are recorded in
tests/conformance/lookup_grid_main.json.gz (on 1ed8b067). Main's answer stays main's: a cell of the tree must answer as main
does, except in the cells EXCEPTIONS lists, each with the repair that changes it; a cell that differs from main and is
in no exception fails, and an exception (each of its targets) that no cell needs fails too.

The verdict of an answer (verdict()): raised (an internal error out of the API or an MCP tool), stopped (the command
line stopped with exit 2 and an error line), path (the error-level path finding), missing ("no test file ... was
found"), or none (no finding of the test-file check). An answer blocks (blocks()) when it keeps the file out.
Without the variable FULL_GRID_ENV the test runs the grid's core (lookup_grid.in_core, in two processes), in every
environment, not reported as skipped; with it set to 1, the whole grid: the gate sets it in one lane (ts3.12;
docs/TESTING.md). Where the file system tells cases apart, lookup_grid.read derives the expected answer of a test file
in another case (the record is made on macOS).
Mutants: REPORTS/test-file-salvage-mutants/."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [pytest.mark.skipif(sys.platform == "win32", reason="symbolic links and modes (POSIX)"),
              pytest.mark.skipif(getattr(os, "geteuid", lambda: 1)() == 0, reason="root lists and searches every directory")]

HERE = Path(__file__).resolve().parent
RECORD = HERE / "conformance" / "lookup_grid_main.json.gz"
TOOL = HERE / "conformance" / "lookup_grid.py"
FULL_GRID_ENV = "HEADRACE_TEST_FULL_LOOKUP_GRID"
FULL = os.environ.get(FULL_GRID_ENV) == "1"
ANY = None
SAME, BLOCKS, TIGHTER = "main's gate", "blocks", "tighter"
# the tree's verdict of an MCP check_project answer that keeps a file out with no finding in it (the tool's answer
# names the files, not their findings)
NAMES_THE_FILE = "names the file"
# A row's trees: the tree's verdict is main's, cell by cell (NAMES_THE_FILE standing for main's none on MCP
# check_project), so the row changes the gate and never the test-file check's verdict
MAINS_VERDICT = "main's verdict"

# (the repair, targets, states, configs, entries (a prefix of the entry), main's verdicts, the tree's verdicts, the
# gate: SAME (main's), BLOCKS (the tree's answer blocks, as main's internal error did) or TIGHTER (at error level
# blocks where main let the file through, or with a baseline that knows the finding main's gate; at the default
# severity main's gate)) - ONE table of every way the tree may differ from main; none is looser than main
# The rows each of whose (target, state) pairs a differing cell must need, so that the row cannot quietly cover more
# than the cells it was written for (the lead's word of 2026-12-17 on repair 3); a row named here by its first words
PAIRS_NEEDED = ("repair 3 ",)
EXCEPTIONS = [
    ("repair K2 C08-9 (2026-12-20): a test file that is a symbolic link leading nowhere or in a loop names no test file "
     "in the walk of test files, as the same-directory lookup reads it (main counted R's file as tested)",
     ("entry in R tests/testthat", "entry beside header", "entry in index"), ("entry link to nowhere", "entry link loop"),
     ANY, ANY, {"none"}, {"missing", NAMES_THE_FILE}, TIGHTER),
    ("repair K2 N-99 (the designer's answer of 2026-12-21, section 4): a test file that is itself a symbolic link whose "
     "target lies outside the project keeps main's path finding, verdict, exit code and go_ahead; only its message gains "
     "the reason after main's sentence (\"(a symbolic link whose target lies outside the project)\")",
     ("entry beside", "entry beside header", "entry in R tests/testthat", "entry in index"), ("entry link to file",),
     ANY, ANY, {"none"}, {"none"}, SAME),  # verdict(): the test-file check's own verdict, none in both; the gate is main's
    ("repair 1: a test file that .gitignore names is no test at the probes by name (beside the source, beside a C++ "
     "header, R's default names and prefix pairing; main counted it, its pattern lookup and the index did not); for "
     "R also a test file in a directory .gitignore names (the look's MEDIUM-1)",
     ("entry beside", "entry in R tests/testthat", "entry beside header"),
     ("entry gitignored", "entry in gitignored directory"), ANY, ANY,
     {"none"}, {"missing", NAMES_THE_FILE}, TIGHTER),
    ("repair 2: R's lookups where a test directory or a parent of it cannot be searched, or where the candidate is a "
     "link into such a directory, ended every entry point with an internal error on main; main's error-level path "
     "finding now, which blocks as the error did (MCP check_project's answer names the files, not their findings)",
     ("R tests/testthat", "R tests", "R tests as parent", "R inst/tinytest", "R inst as parent",
      "entry in R tests/testthat"),
     ("dir r", "dir none", "link to dir r", "link to dir none", "entry link into mode-0 dir",
      "entry link into 0o644 dir"), ANY, ANY, {"raised", "stopped"}, {"path", "none", NAMES_THE_FILE}, BLOCKS),
    ("repair 3 (line R-C, the lead's ruling 1 as corrected on 2026-12-12, on CONFIG.md's `file` row (\"is not a "
     "regular file\", error, 100 points) and README.md's rows of the `file` finding): a named pipe or a socket at the "
     "test file's place is a source entry the walk lists, and a refused source file takes the `file` error at 100 in a "
     "check of its directory as in a check of the file (main passed the directory and named the entry nowhere); the "
     "test-file check's own verdict is main's",
     ("entry beside", "entry in index", "entry in R tests/testthat", "entry beside header"),
     ("entry fifo", "entry socket"), ANY, ("check .", "MCP check_project .", "report"),
     {"missing", "none"}, MAINS_VERDICT, BLOCKS),
]


def verdict(answer: dict) -> str:
    text = json.dumps(answer)
    if "raised" in answer:
        return "raised"
    if answer.get("exit") == 2 and answer.get("errors"):
        return "stopped"
    if "cannot access the path, so the corresponding test file cannot be checked" in text:
        return "path"
    return "missing" if "no test file" in text else "none"


def gate(answer: dict) -> tuple:
    return tuple((key, answer.get(key)) for key in ("exit", "go_ahead", "passed", "blocked", "written")
                 if key in answer) + (("error", "error" in answer or "errors" in answer),
                                      ("does not pass", "does not pass" in json.dumps(answer)))


def blocks(answer: dict) -> bool:
    """Whether an answer keeps the file out: exit 1, go_ahead or passed false, blocked, not written, an error, or a
    report that says a file does not pass"""
    return answer.get("exit") == 1 or answer.get("go_ahead") is False or answer.get("passed") is False or \
        bool(answer.get("blocked")) or answer.get("written") is False or "error" in answer or \
        "does not pass" in json.dumps(answer)


def _verdict(entry: str, answer: dict) -> str:
    """verdict(), with NAMES_THE_FILE for an MCP check_project answer that keeps the file out with no finding"""
    found = verdict(answer)
    if found == "none" and entry.startswith("MCP check_project") and answer.get("go_ahead") is False:
        return NAMES_THE_FILE
    return found


def _verdict_kept(entry: str, main: dict, tree: dict, trees) -> bool:
    """Whether the tree's verdict is one the row allows: one of trees, or for MAINS_VERDICT main's own"""
    if trees != MAINS_VERDICT:
        return _verdict(entry, tree) in trees
    return _verdict(entry, tree) == verdict(main) or (verdict(main), _verdict(entry, tree)) == ("none", NAMES_THE_FILE)


def _exception(key: str, main: dict, tree: dict):
    target, state, config, entry = key.split(" | ")
    for index, (_, targets, states, configs, entries, mains, trees, rule) in enumerate(EXCEPTIONS):
        if target in targets and (states is ANY or state in states) and (configs is ANY or config in configs) and \
                (entries is ANY or entry.startswith(entries)) and verdict(main) in mains and \
                _verdict_kept(entry, main, tree, trees):
            if rule == TIGHTER:  # at error level the file does not pass; at the default severity main's gate
                if ", error, baseline" in config and gate(main) == gate(tree):
                    return index  # the baseline written before the state knows the finding: main's gate
                rule = BLOCKS if ", error" in config else SAME
            if rule == SAME and gate(main) != gate(tree) or rule == BLOCKS and not blocks(tree):
                continue
            return index
    return None


def _record(path, cases_apart: bool = False) -> dict:
    if str(HERE / "conformance") not in sys.path:
        sys.path.insert(0, str(HERE / "conformance"))
    import lookup_grid
    return lookup_grid.read(path, cases_apart)


@pytest.fixture(scope="module")
def grids(tmp_path_factory):
    out = tmp_path_factory.mktemp("lookup-grid") / "tree.json"
    subprocess.run([sys.executable, "-I", str(TOOL), "--src", str(HERE.parent / "src"), "--scratch",
                    str(out.parent / "s"), "--out", str(out), "--commit", "tree", "--workers", "2",
                    *([] if FULL else ["--core"])], check=True, capture_output=True)
    tree = _record(out)
    import lookup_grid
    cases_apart = lookup_grid.cases_told_apart(str(out.parent))
    return {key: answer for key, answer in _record(RECORD, cases_apart).items()
            if FULL or lookup_grid_in_core(key)}, tree


def lookup_grid_in_core(key: str) -> bool:
    import lookup_grid
    target, _, config, _ = key.split(" | ")
    return lookup_grid.in_core(target, config)


def test_the_record_is_mains():
    if str(HERE / "conformance") not in sys.path:
        sys.path.insert(0, str(HERE / "conformance"))
    import lookup_grid
    assert lookup_grid.recorded_on(RECORD) == "1ed8b067"


def test_every_cell_answers_as_main_but_where_a_repair_changes_it(grids):
    main, tree = grids
    assert sorted(main) == sorted(tree), "the grid's cells are not the record's: record it again"
    unruled, used = [], set()
    for key, answer in sorted(main.items()):
        if tree[key] == answer:
            continue
        index = _exception(key, answer, tree[key])
        if index is None:
            unruled.append(f"{key}\n  main: {json.dumps(answer)[:400]}\n  tree: {json.dumps(tree[key])[:400]}")
        else:
            used.add((index, key.split(" | ")[0]))
    assert unruled == [], f"{len(unruled)} cells differ from main under no repair:\n" + "\n".join(unruled[:20])
    run = {key.split(" | ")[0] for key in main}
    named = {(index, target) for index, row in enumerate(EXCEPTIONS) for target in row[1] if target in run}
    assert sorted(named - used) == [], "an exception's target no cell needs"
    states = {tuple(key.split(" | ")[:2]) for key in main}
    pairs_used = {(_exception(key, answer, tree[key]),) + tuple(key.split(" | ")[:2]) for key, answer in main.items()
                  if tree[key] != answer}
    pairs = {(index, target, state) for index, row in enumerate(EXCEPTIONS) if row[0].startswith(PAIRS_NEEDED)
             for target in row[1] for state in row[2] if (target, state) in states}
    assert sorted(pairs - pairs_used) == [], "an exception's target and state no cell needs"


def test_the_targets_are_the_places_the_lookups_look_into():
    if str(HERE / "conformance") not in sys.path:
        sys.path.insert(0, str(HERE / "conformance"))
    import posixpath
    import lookup_grid
    from headrace.checkers.coverage_r import R_PREFIX_TEST_DIRS
    from headrace.language_table import ROWS, R_TEST_NAMES
    looked = {posixpath.dirname(name) for name in R_TEST_NAMES} | set(R_PREFIX_TEST_DIRS)
    assert looked <= {spec[1] for name, spec in lookup_grid.TARGETS.items() if name.startswith("R ")}
    families = {spec[0] for name, spec in lookup_grid.TARGETS.items() if name.endswith(" own") or name == "own"}
    assert {row.name for row in ROWS if row.test_patterns} <= families | {"r"}


def test_where_the_file_system_tells_cases_apart_a_test_file_in_another_case_answers_as_absent(tmp_path):
    """The record is main's on macOS, where a probe by name finds a test file written in another case; a file system
    that tells cases apart (the Linux lanes) does not find it, so there the expected answer of a cell whose test file
    exists only in another case is the recorded answer of the same cell with the file absent (the lead's ruling of
    2026-12-06 on the look's HIGH-1: derived, no skip and no second list)"""
    if str(HERE / "conformance") not in sys.path:
        sys.path.insert(0, str(HERE / "conformance"))
    import lookup_grid
    keys = {state: f"entry beside | {state} | no key, error | hook" for state in ("entry absent", "entry other case")}
    record = {"recorded_on": "x", "answers": [{"exit": 1}, {"exit": 0}],
              "cells": {keys["entry absent"]: 0, keys["entry other case"]: 1}}
    path = tmp_path / "record.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    assert lookup_grid.read(path, cases_apart=False)[keys["entry other case"]] == {"exit": 0}
    assert lookup_grid.read(path, cases_apart=True)[keys["entry other case"]] == {"exit": 1}
    probe = tmp_path / "probe"
    probe.mkdir()
    assert lookup_grid.cases_told_apart(str(probe)) == (not os.path.exists(str(tmp_path / "RECORD.JSON")))


def test_the_row_of_repair_3_takes_no_cell_whose_test_file_verdict_changed():
    """Repair 3 changes the gate of its cells (the pipe's own `file` error), never the test-file check's verdict: a cell
    whose verdict moves (main missing, the tree none) is under no repair; MCP check_project's answer that keeps a file
    out with no finding in it stands for main's none (the second look's L0)"""
    key = "entry beside | entry fifo | no key, default | "
    missing = {"exit": 0, "findings": [["pkg/b.py", "test_presence", "info", "no test file named after this file"]]}
    blocked_missing = {"exit": 1, "findings": missing["findings"]}
    blocked_none = {"exit": 1, "findings": []}
    assert _exception(key + "check .", missing, blocked_missing) is not None
    assert _exception(key + "check .", missing, blocked_none) is None
    assert _exception(key + "MCP check_project .", {"findings": [], "go_ahead": True},
                      {"findings": [], "go_ahead": False}) is not None
    assert _exception(key + "MCP check_project .", {"findings": [["pkg/b.py", "no test file"]], "go_ahead": True},
                      {"findings": [], "go_ahead": False}) is None
