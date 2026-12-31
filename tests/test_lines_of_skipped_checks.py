"""The list of Headrace.skipped_checks is the check's own: for every input of tests/_lines_of_skipped_checks.py, for the code
about to be written and for the file on disk, the lines and the records of the two are the same, whole and in order (the
designer's answer I2 (a) of 2026-12-25: "The measured inputs of the table are the acceptance test.").

Which check: for code about to be written, check_new_code; for the file on disk, check_file. But where the file is not
saved as a write would save it (its bytes are not the UTF-8 bytes of its text: table.saved_otherwise), the list asked
on that disk is compared with check_new_code of the same text there. The list is the check's answer for code about to
be written, and for such a file the check of the file on disk answers another question: it reads bytes that no write
would put there. No line and no record is taken out of the list before it is compared.

Before, the list was worked out on a road of its own; of the 215 inputs of that day the line looked for differed on
92. One difference is left, by design, and has its text here: the list starts no program of a second opinion, so where
a check would start one it says that whether it answers is not known (NOT_STARTED)."""
import ast
import json
import os
import sys
import threading
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

import pytest

import _lines_of_skipped_checks as table
from headrace import budgets
from headrace.repository_files import FILE_KINDS

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"
# The inputs whose program only a check starts, and the line the list has in the place of the check's (section 18 of CONFIG.md)
NOT_STARTED = ("opinion without a program", "opinion without an answer")
NOT_STARTED_REASON = "(only a check of this code starts its command; whether it answers is not known here)"
LINKED = sorted(name for name, (_, item) in table.INPUTS.items() if item.link)


@pytest.mark.parametrize("name", sorted(set(table.INPUTS) - set(LINKED)))
def test_each_road_gives_the_lines_the_table_says(tmp_path, monkeypatch, name):
    row, item = table.INPUTS[name]

    def consent(root):
        if item.stand == "consent":
            from _second_opinion_provider import consent as consent_of
            from headrace.core_second_opinion_host import ENV
            monkeypatch.setenv(ENV, consent_of(root))
    _measured_as_the_table_says(row, item, tmp_path, monkeypatch, consent)


@pytest.mark.skipif(os.name == "nt", reason="symbolic links need a privilege on Windows")
@pytest.mark.parametrize("name", LINKED)
def test_each_road_gives_the_lines_the_table_says_of_a_link(tmp_path, monkeypatch, name):
    row, item = table.INPUTS[name]

    def link(root):
        (root.parent / f"outside.{item.link}").write_text("x = 1\n", encoding="utf-8")
        (root / "core").mkdir()
        (root / "core" / f"away.{item.link}").symlink_to(root.parent / f"outside.{item.link}")
    _measured_as_the_table_says(row, item, tmp_path, monkeypatch, link)


def _measured_as_the_table_says(row, item, place, monkeypatch, prepare):
    """The list's lines and records are the check's, whole and in order, in both states (which check: the module's
    docstring); the input's own line stands in check_new_code and in check_file as the cells of its row say; and the
    places of the code the input is named for (table.PRODUCERS) were called, which does not say that the call that
    hands the line on was made. A place whose reason is a text is not asked"""
    if item.stand and item.stand != "consent":
        table.STAND_INS[item.stand](monkeypatch)
    with _called() as called:
        found = table.answers(item, place, prepare)
    for state, answer in zip(("new", "disk"), found):
        check, records = answer.as_written or (answer.check, answer.records)
        if item.name in NOT_STARTED:
            [own] = [line for line in check if item.said in line]
            check = [own[:own.index("(")] + NOT_STARTED_REASON if line == own else line for line in check]
        assert answer.listed == check, state
        assert answer.list_records == records, state
    assert table.cells(item, found) == row.cells, (table.cells(item, found), found)
    named = {place for place, (_, given) in table.PRODUCERS.items() if isinstance(given, tuple) and item.name in given}
    assert named <= called, named - called


@contextmanager
def _called():
    """{(module, function)} of the package called in the block, in any thread"""
    called, package = set(), str(SRC) + os.sep

    def note(frame, event, _):
        if event == "call" and frame.f_code.co_filename.startswith(package):
            called.add((frame.f_code.co_filename[len(package):].replace(os.sep, "/"), frame.f_code.co_name))
    threading.setprofile(note)
    sys.setprofile(note)
    try:
        yield called
    finally:
        sys.setprofile(None)
        threading.setprofile(None)


def test_the_inputs_are_the_ones_measured_before():
    """None is taken out, nor exchanged for another: tests/_measured_inputs.json names the 210 of the table the designer named
    as the acceptance test and the five measured after it. An input measured later joins the names: the two of the note
    of a step of the dangerous calls not run did, with the place that hands that note on"""
    names = json.loads((Path(__file__).parent / "_measured_inputs.json").read_text(encoding="utf-8"))
    assert len(names) == len(set(names)) >= 215
    assert sorted(table.INPUTS) == names


def test_the_bytes_say_which_check_a_file_s_list_is_compared_with():
    """Among the texts that declare latin-1 both roads have an input: what decides is how the file is saved"""
    declaring = [item for _, item in table.INPUTS.values() if "coding: latin-1" in item.code]
    assert {table.saved_otherwise(item) for item in declaring} == {True, False}


def test_a_row_is_one_kind_and_one_set_of_cells():
    keys = [(row.kind, row.cells) for row in table.ROWS]
    assert len(keys) == len(set(keys)) and all(cells in ("yes yes", "yes no", "no yes", "no no") for _, cells in keys)


# ---------- the table is whole, as far as the code can be asked ----------

def test_every_kind_of_file_named_in_a_result_has_its_input():
    named = {name for name, kind in FILE_KINDS.items() if kind.named}
    assert {name for name in named if f"{name} not read" not in table.INPUTS} == set()


def test_every_budget_has_its_input_or_its_reason():
    assert set(table.BUDGET_ROWS) == {row.name for row in budgets.TABLE}
    asked = {name: said for name, said in table.BUDGET_ROWS.items() if not said.startswith(("no line", table.MANIFEST))}
    assert {name for name, said in asked.items() if said.rpartition(": ")[2] not in table.INPUTS} == set()


# What hands a cut or a line on, by the name it is called by, and the lists the lines of a file are gathered in
SAYS = {"cut", "say_cut", "say_over_budget", "say_unlexed", "hand", "note_in_hand", "say", "symbols_of_another_file",
        "add_not_read_notes"}
LISTS = {"skipped", "notes", "skipped_checks", "found_notes"}


def _name(node):
    """The name a node is called or reached by; of a subscript, its constant key (answer["skipped_checks"])"""
    if isinstance(node, ast.Subscript):
        return getattr(node.slice, "value", "") if isinstance(node.slice, ast.Constant) else _name(node.value)
    return getattr(node, "id", getattr(node, "attr", ""))


def _bound_again(node) -> bool:
    """A list of notes bound again to more than itself (skipped = skipped + [note], notes = [note, *notes]), or filled by a
    slice (notes[:0] = [note])"""
    if any(isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Slice) and _name(target.value) in LISTS
           for target in node.targets):
        return True
    targets = [inner for target in node.targets for inner in (target.elts if isinstance(target, ast.Tuple) else [target])]
    names = {_name(target) for target in targets} & LISTS
    return bool(names) and isinstance(node.value, (ast.BinOp, ast.List, ast.Tuple)) and any(
        _name(inner) in names for inner in ast.walk(node.value) if isinstance(inner, (ast.Name, ast.Attribute)))


def _produces(node, module="") -> bool:
    if isinstance(node, ast.AnnAssign) and node.value is not None:
        return _bound_again(ast.Assign(targets=[node.target], value=node.value))
    if isinstance(node, ast.Assign):
        return _bound_again(node)
    if isinstance(node, ast.AugAssign):
        return _name(node.target) in LISTS
    if not isinstance(node, ast.Call):
        return False
    if module == "checkers/regex_probe.py" and isinstance(node.func, ast.Attribute) and node.func.attr == "cut" \
            and _name(node.func.value) in ("record", "self"):
        return False  # the probe's own record of a regular expression, no line of a check
    adds = isinstance(node.func, ast.Attribute) and node.func.attr in ("append", "extend", "insert")
    return _name(node.func) in SAYS or (adds and _name(node.func.value) in LISTS)


@pytest.mark.parametrize("text, counts", [
    ("skipped = skipped + [note]", True), ("notes[:0] = [note]", True), ("notes = [note, *notes]", True),
    ("answer['skipped_checks'].append(note)", True), ("skipped += [note]", True), ("cut(record)", True),
    ("skipped: List[str] = skipped + [note]", True), ("skipped, more = skipped + [note], 1", True),
    ("notes = []", False), ("notes = lines + [note]", False), ("held['other'].append(note)", False)])
def test_each_way_to_add_a_line_is_seen(text, counts):
    assert any(_produces(node) for node in ast.walk(ast.parse(text))) is counts


def _producers():
    """{(module, function): how many calls there hand a line or a cut on}"""
    found = Counter()

    def walk(node, module, function):
        for child in ast.iter_child_nodes(node):
            inner = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else function
            if _produces(child, module):
                found[module, inner] += 1
            walk(child, module, inner)
    for path in sorted(SRC.rglob("*.py")):
        walk(ast.parse(path.read_text(encoding="utf-8")), path.relative_to(SRC).as_posix(), "")
    return found


def test_every_place_that_hands_a_line_on_is_named_with_its_input():
    """That an input passes through the places it is named for, the measure asks. What escapes: a line made in a
    function that returns it (unclosed_notes, _unchecked_note, not_made_notes, and the list make_result is called with);
    one more line, or one more reason, through a call already counted (a sentence of a second opinion's REASONS); a list or
    a callable of another name; a list bound again by a call (notes = list(chain(notes, [note]))); and a new way for a check to end early, which adds no call at all"""
    assert _producers() == {place: count for place, (count, _) in table.PRODUCERS.items()}
    named = {name for _, given in table.PRODUCERS.values() if isinstance(given, tuple) for name in given}
    assert named <= set(table.INPUTS), named - set(table.INPUTS)
