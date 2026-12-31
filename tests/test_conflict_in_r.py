"""An R file that holds a whole conflict of an unfinished merge (ledger rows N-476 and N-459, the part for R). The scan reads it with
the imports of both sides, so that the resolution can close a cycle that neither side held. The designer's answer of 2026-12-28
("d, split") names the languages in which the scan reads the marked file as code; R is one of them. What a marked R file may have
imported, and which files may have led into it, is the rule of tests/test_old_side_unread_r.py.

"By path": files joined by source("a.R"). "By name": packages joined by pa::xA(). The inputs have the numbers of the row's table
(conflict_texts.case). The tests named "open" hold an answer that is NOT right, and say what is due."""
import contextlib
import os
import random
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple, Optional

import pytest

import headrace
import test_conflict_in_the_base
from conflict_texts import JAVASCRIPT, LANGUAGES, Texts, case, closing, conflict, middle, opening
from cycle_commits import git, git_env, run  # noqa: F401  (git_env: a fixture)
from headrace import Headrace
from headrace.language_table import FAMILY_ROW
from old_side_unread import (BASE, BOTH, CANNOT, CLOSES, COUNTED, NOT_TOLD, PLAIN, STAGED, TOOLS, cycles, judged, no_word, offer, passes, put, records,
                             since, written_with_the_record)
from old_side_unread import project as any_project
from unread_changed_files import exempt

pytestmark = pytest.mark.usefixtures("git_env")
both = pytest.mark.parametrize("road", (STAGED, BASE))
tools = pytest.mark.parametrize("tool", TOOLS)
writes = pytest.mark.parametrize("tool", ("check_new_code", "safe_write"))

# ---------- the texts ----------

BODY = "x{2} <- function() {{\n  {0}\n}}\n"
MANIFESTS = {f"p{name}/{file}": text for name in "abcxy" for file, text in (
    ("DESCRIPTION", f"Package: p{name}\nVersion: 1.0\n"), ("NAMESPACE", f"export(x{name.upper()})\n"))}
PATHS = Texts("r", "{}.R", 'source("{0}.R")\n', body=BODY)
NAMES = Texts("r", "p{0}/R/{0}.R", "use_{0} <- function() p{0}::x{1}()\n", body=BODY, build=MANIFESTS)
FORMS = {"by path": PATHS, "by name": NAMES}
forms = pytest.mark.parametrize("form", FORMS)
r, p = PATHS.file, NAMES.file
PA, PB, PC = map(NAMES.place, "abc")


def project(tmp_path, head, change=None, rules="", name="repo"):
    """A repository of R whose HEAD holds head, with change written over it and staged"""
    return any_project(tmp_path, head, change=change, rules=rules, language="r", name=name)


def src(*names):
    return "".join(f'source("{name}.R")\n' for name in names)


def notice(year, imports):
    """What stands between two marks of input 8: the marks stand in strings of several lines (R has no such comment), the imports in code"""
    return f' Copyright {year}"\n{imports}NOTES <- "\n Notes of {year}\n'


def strings(texts, content):
    return 'HEADER <- "\n' + content + '"\n' + texts.body(0)


def numbered(monkeypatch, form, number):
    """conflict_texts.case for R; input 8 is written here, since its helpers there make comments of JavaScript"""
    texts = FORMS[form]
    if number == "8":
        a, ours, theirs = texts.place("a"), notice(2025, texts.imports("b")), notice(2026, texts.imports("c"))
        return ({**texts.beside(b=["a"], c=["a"]), a: strings(texts, conflict(ours, theirs))}, a, strings(texts, theirs), a,
                (a, texts.place("c")))
    monkeypatch.setitem(LANGUAGES, form, texts)
    return case(form, number)


class Cell(NamedTuple):
    """head and change; the files in conflict, by their names in HEAD, and the files of the cycle; written: the file whose new text is
    offered before a write (None: the input is one of a commit alone)"""
    head: dict
    change: dict
    marked: tuple
    group: tuple
    written: Optional[str] = None


TWO = PATHS.beside(b=["a"], c=["a"])
MARKED = PATHS.round_imports(["b"], ["c"])
IN_CONFLICT = {**TWO, "a.R": MARKED}  # input 6, with theirs, c.R, still to be kept
KEEPS_C = {"a.R": r("a", "c")}
A, AB, AC = ("a.R",), ("a.R", "b.R"), ("a.R", "c.R")

# by name, HARMLESS: both sides held the cycle of pa and pb, and the marks stand round the body
OLD_BY_NAME = {**NAMES.beside(b=["a"]), PA: NAMES.round_body("b")}
KEEPS_B = {PA: p("a", "b", number=2)}
THREE_COLONS = {PB: p("b", "a").replace("pa::", "pa:::")}
PAB = ("pa/R/a.R",), ("pa/R/a.R", "pb/R/b.R")

DOCUMENT = {end: {"b.R": f'source("a.{end}")\n', "c.R": f'source("a.{end}")\n'} for end in ("Rmd", "qmd")}


def chunk(*names):
    return "```{r}\n" + src(*names) + "```\n"


def document(content):
    return "# Title\n\nSome text.\n\n" + content + "\nMore.\n"


UNREAD = "k <- function(df) {\n  df$\u00e5lder\n}\n".encode("latin-1")
LONG = "".join(f"gap{number} <- {number}\n" for number in range(12))
THE_CALL = 'source(\n  "b.R",\n  echo = TRUE\n)\n'
# a SOUND file that shows the three lines in two strings, with code between them
SOUND = 'ONE <- "\n' + opening() + '"\nshown <- 1\nTWO <- "\n' + middle() + closing() + '"\n'

BESIDE_UNREAD = "T11, beside a file that cannot be read"
# main counts the cycle as old, since it reads the imports of both sides
SILENT = {
    "T3, harmless, export()": Cell(OLD_BY_NAME, KEEPS_B, *PAB, PA),
    "T3, harmless, exportPattern()": Cell(
        {rel: 'exportPattern("^[[:alpha:]]+")\n' if rel.endswith("NAMESPACE") else text for rel, text in OLD_BY_NAME.items()}, KEEPS_B, *PAB, PA),
    "T3, harmless, three colons": Cell({**OLD_BY_NAME, **THREE_COLONS, "pa/NAMESPACE": "export(other)\n"}, KEEPS_B, *PAB, PA),
    "T5, harmless, the path before the marks": Cell(
        {**PATHS.beside(b=["a"]), "a.R": 'source("b.R",\n' + conflict("  echo = TRUE\n", "  echo = FALSE\n") + ")\n"},
        {"a.R": 'source("b.R",\n  echo = TRUE\n)\n'}, A, AB, "a.R"),
    "T7, marks of three parts": Cell({**TWO, "a.R": conflict(src("b"), src("c"), parent="# none\n")}, {"a.R": src("c")}, A, AC, "a.R"),
    "T7, two marked files": Cell({"a.R": PATHS.round_body("c"), "c.R": src("a") + conflict("one <- 1\n", "one <- 2\n")},
                                 {"a.R": r("a", "c", number=2)}, AC, AC, "a.R"),
    **{f"T8, one chunk of a .{end}": Cell({**DOCUMENT[end], f"a.{end}": document("```{r}\n" + conflict(src("b"), src("c")) + "```\n")},
                                          {f"a.{end}": document(chunk("c"))}, (f"a.{end}",), (f"a.{end}", "c.R"), f"a.{end}")
       for end in DOCUMENT},
    "T9, round whole chunks": Cell({**DOCUMENT["Rmd"], "a.Rmd": document(conflict(chunk("b"), chunk("c")))},
                                   {"a.Rmd": document(chunk("c"))}, ("a.Rmd",), ("a.Rmd", "c.R"), "a.Rmd"),
    "T10, a neighbour": Cell(IN_CONFLICT, {"b.R": src("a", "c")}, A, ("a.R", "b.R", "c.R"), "b.R"),
    BESIDE_UNREAD: Cell({**IN_CONFLICT, "u.R": UNREAD, "d.R": src("u", "a")}, KEEPS_C, A, AC, "a.R"),
    "T12, the others alone": Cell(IN_CONFLICT, {"b.R": src("c"), "c.R": src("b")}, A, ("b.R", "c.R")),
    "T12, a deleted": Cell(IN_CONFLICT, {"b.R": src("c"), "c.R": src("b"), "a.R": None}, A, ("b.R", "c.R")),
    **{f"T12, by name{', a deleted' if gone else ''}": Cell(
        {**NAMES.beside(b=["a"], c=["a"]), PA: NAMES.round_imports(["b"], ["c"])}, {PB: p("b", "c"), PC: p("c", "b"), **gone}, (PA,), (PB, PC))
       for gone in ({}, {PA: None})},
    "T14, harmless, the export taken out": Cell(OLD_BY_NAME, {**KEEPS_B, **THREE_COLONS, "pa/NAMESPACE": "export(other)\n"}, *PAB),
    "T14, harmless, a comment in NAMESPACE": Cell(OLD_BY_NAME, {**KEEPS_B, "pa/NAMESPACE": "# c\nexport(xA)\n"}, *PAB),
    "T14, a DESCRIPTION added": Cell(IN_CONFLICT, {**KEEPS_C, "DESCRIPTION": "Package: q\nVersion: 1.0\n"}, A, AC),
    "T15, renamed": Cell({**TWO, "a.R": MARKED + LONG},
                         {"a.R": None, "k.R": r("a", "c") + LONG, "b.R": src("k"), "c.R": src("k")}, A, ("k.R", "c.R")),
    "T15, renamed, by name": Cell({**NAMES.beside(b=["a"], c=["a"]), PA: NAMES.round_imports(["b"], ["c"]) + LONG},
                                  {PA: None, "pa/R/k.R": p("a", "c") + LONG}, (PA,), ("pa/R/k.R", PC)),
    "T16, a comment elsewhere": Cell({**IN_CONFLICT, "d.R": "d <- 1\n"}, {"d.R": "d <- 1  # a comment\n"}, A, ("a.R", "b.R", "c.R")),
    "T20 (a), a sound file in an old cycle": Cell({"a.R": src("b") + SOUND, "b.R": src("a"), "d.R": "d <- 1\n"},
                                                  {"d.R": "d <- 1  # a comment\n"}, A, AB),
}
# main refuses the cycle by name
NAMED = {
    "T5, HARMLESS, the path between the marks": Cell(
        {**PATHS.beside(b=["a"]), "a.R": "source(\n" + conflict('  "b.R",\n  echo = TRUE\n', '  "b.R",\n  echo = FALSE\n') + ")\n"},
        {"a.R": THE_CALL}, A, AB, "a.R"),
    "T19, a neighbour": Cell({"a.R": PATHS.round_body("x"), "x.R": src("a"), "y.R": src("a")}, {"x.R": src("a", "y")}, A,
                             ("a.R", "x.R", "y.R"), "x.R"),
    "T20 (b), a sound file, the lines gone": Cell({"a.R": SOUND, "b.R": src("a")}, {"a.R": src("b") + "shown <- 1\n"}, A, AB, "a.R"),
    "T20 (b), a sound file, the lines kept": Cell({"a.R": SOUND, "b.R": src("a")}, {"a.R": src("b") + SOUND}, A, AB, "a.R"),
    # the old side with the marked file unread is built from the NAMESPACE of HEAD: by that of the disk, pb could not have led into pa
    "T14, a new import, the export taken out": Cell({**OLD_BY_NAME, PA: NAMES.round_body()},
                                                    {**KEEPS_B, **THREE_COLONS, "pa/NAMESPACE": "export(other)\n"}, *PAB),
}
# main refuses the cycle of x and y by name, inside a group that holds the marked file
BESIDE_XY = {"b.R": "b <- 1\n", "x.R": src("a"), "y.R": src("a")}
INNER = {
    "T13, a leaves b for x": Cell({**BESIDE_XY, "a.R": PATHS.round_body("b")}, {"a.R": r("a", "x"), "x.R": src("a", "y"), "y.R": src("a", "x")},
                                  A, ("a.R", "x.R", "y.R")),
    "T13, a not touched": Cell({**BESIDE_XY, "a.R": PATHS.round_body("x")}, {"x.R": src("a", "y"), "y.R": src("a", "x")}, A,
                               ("a.R", "x.R", "y.R")),
}
OLD, NEW = ("1", "4", "6", "7", "8", "9", "10", "11", "12"), ("3", "5")


def written(cells):
    return [name for name, cell in cells.items() if cell.written]


def told(out):
    """The lines of an output that speak of a cycle, whichever words they have"""
    return [line for line in out.splitlines() if CLOSES.search(line) or CANNOT in line]


def silent(outcome):
    code, out = outcome
    assert no_word(out) and code == 0, out


def named(outcome, *circle):
    """A commit is refused for one cycle, which is called new and named"""
    code, out = outcome
    assert len(told(out)) == 1 and CLOSES.search(told(out)[0]) and code == 1, out
    assert " -> ".join(circle + circle[:1]) in told(out)[0], out


CHANGE = {STAGED: "this commit", BASE: "the changes since HEAD"}


def left_open(line, change, marked, group, why, where="HEAD"):
    """Whether a line of an output holds the whole sentence of a group behind files in conflict in the base, and names no cycle as new"""
    before = f"it cannot be determined whether {', '.join(sorted(group))} already depended on each other in a circular dependency before {change}: "
    held = (f"what {', '.join(marked)} held before {change} cannot be determined in {where} "
            f"({'the first: ' if len(marked) > 1 else ''}{why})")
    return before in line and held in line.split(before, 1)[1] and not CLOSES.search(line)


def splits(outcome, road, marked, group, why):
    """One line and exit code 0 at pre-commit, one finding and exit code 1 at check --base"""
    code, out = outcome
    assert len(told(out)) == 1 and left_open(told(out)[0], CHANGE[road], marked, group, why), out
    assert told(out)[0].endswith(COUNTED) is (road == STAGED) and code == (road == BASE), out


def still_refused(outcome, road, marked, group, why):
    """One finding at both, as one of which it cannot be determined whether it is new"""
    code, out = outcome
    assert len(told(out)) == 1 and left_open(told(out)[0], CHANGE[road], marked, group, why) and COUNTED not in out and code == 1, out


def written_with_no_word(root, tool, rel, text):
    found = offer(root, tool, rel, text)
    assert passes(tool, found) and no_word(found), found
    return found


def reason(text):
    """What a line says of a file in conflict: the lines of its marks (each text of these tests holds one whole conflict first)"""
    lines = text.split("\n")
    first, last = (next(at for at, line in enumerate(lines, 1) if line.startswith(mark)) for mark in (opening()[:8], closing()[:8]))
    return f"a merge conflict stands in it, lines {first} to {last}"


def recorded(root, tool, rel, text, marked, group, form=NOT_TOLD):
    """The write takes place with one record of the cycle of group, which names the files in conflict and where the first one's stands"""
    why = reason((root / marked[0]).read_text(encoding="utf-8"))
    found = written_with_the_record(root, tool, rel, text, marked, *group, form=form)
    assert why in records(found)[0]["note"], records(found)
    return found


def refused_by_name(root, tool, rel, text):
    """The write is refused for one cycle that is called new, and nothing is written"""
    held = (root / rel).read_bytes()
    found = offer(root, tool, rel, text)
    assert not passes(tool, found) and records(found) == [] and len(cycles(found)) == 1, found
    assert CLOSES.search(cycles(found)[0]["message"]) and (root / rel).read_bytes() == held, found


# ---------- at a commit, over marks in HEAD ----------

@both
@forms
@pytest.mark.parametrize("number", OLD)
def test_a_resolution_over_committed_marks(tmp_path, monkeypatch, capsys, form, number, road):
    """T1. Input 9 is harmless"""
    files, rel, text, marked, group = numbered(monkeypatch, form, number)
    splits(judged(monkeypatch, capsys, project(tmp_path, files, {rel: text}), road), road, (marked,), group, reason(files[marked]))


@both
@pytest.mark.parametrize("name", SILENT)
def test_a_cycle_through_the_marked_file_splits(tmp_path, monkeypatch, capsys, name, road):
    """T3 and T14 are harmless, and never called new. T20 (a) is a sound file: A STATED LIMIT"""
    cell = SILENT[name]
    splits(judged(monkeypatch, capsys, project(tmp_path, cell.head, cell.change), road), road, cell.marked, cell.group,
           reason(cell.head[cell.marked[0]]))


@both
@forms
@pytest.mark.parametrize("number", NEW)
def test_an_import_that_no_side_shows_stays_refused(tmp_path, monkeypatch, capsys, form, number, road):
    """T4: "inputs 3 and 5, which main refuses there by name, stay refused as undetermined" """
    files, rel, text, marked, group = numbered(monkeypatch, form, number)
    still_refused(judged(monkeypatch, capsys, project(tmp_path, files, {rel: text}), road), road, (marked,), group, reason(files[marked]))


@both
@pytest.mark.parametrize("name", NAMED)
def test_what_main_refuses_stays_refused(tmp_path, monkeypatch, capsys, name, road):
    """T5 is refused wrongly, as on main: an accepted cost"""
    cell = NAMED[name]
    still_refused(judged(monkeypatch, capsys, project(tmp_path, cell.head, cell.change), road), road, cell.marked, cell.group,
                  reason(cell.head[cell.marked[0]]))


@both
@pytest.mark.parametrize("name", INNER)
def test_a_new_cycle_inside_a_group_with_the_marked_file(tmp_path, monkeypatch, capsys, name, road):
    """T13, two findings: that of x and y by name, and that of the larger group, undetermined"""
    cell = INNER[name]
    code, out = judged(monkeypatch, capsys, project(tmp_path, cell.head, cell.change), road)
    [new] = [line for line in told(out) if CLOSES.search(line)]
    [left] = [line for line in told(out) if CANNOT in line]
    assert "x.R -> y.R -> x.R" in new and COUNTED not in out and code == 1, out
    assert left_open(left, CHANGE[road], cell.marked, cell.group, reason(cell.head["a.R"])), out


# ---------- before a write, the marks on the disk: written with the line ----------

@writes
@forms
@pytest.mark.parametrize("number", OLD + NEW)
def test_a_resolution_is_written_with_the_record(tmp_path, monkeypatch, form, number, tool):
    """T1 and T4. Inputs 3 and 5, whose import no side shows, are THE ACCEPTED COST (the designer's letter of 2026-12-28, section 3): main
    refused them. Input 9 is harmless"""
    files, rel, text, marked, group = numbered(monkeypatch, form, number)
    recorded(project(tmp_path, files), tool, rel, text, (marked,), group)


@writes
@pytest.mark.parametrize("name", written({**SILENT, **NAMED}))
def test_a_write_has_the_record(tmp_path, name, tool):
    """T3 and T5 are harmless, and never called new. T19 and T20 (b), which main refused, are an ACCEPTED COST"""
    cell = {**SILENT, **NAMED}[name]
    recorded(project(tmp_path, cell.head), tool, cell.written, cell.change[cell.written], cell.marked, cell.group,
             form=BOTH if name == BESIDE_UNREAD else NOT_TOLD)


WHAT_IT_HELD = "what a.R held before this change cannot be determined (a merge conflict stands in it, lines 1 to 5); no finding is made of it"


def test_the_whole_record(tmp_path):
    """Input 6 in the words of every language; and T11: a second old file, which cannot be read and lies in no cycle, is named too, since it may
    have imported every file"""
    for name, head, before in (("alone", IN_CONFLICT, ""), ("beside", SILENT[BESIDE_UNREAD].head, "u.R could not be read as it was before this")):
        [record] = records(offer(project(tmp_path, head, name=name), "check_new_code", "a.R", KEEPS_C["a.R"]))
        assert record["note"].startswith("it cannot be determined whether a.R, c.R already depended on each other in a circular dependency "
                                         "before this change: " + (before or WHAT_IT_HELD)), record
        assert record["note"].endswith((", and " if before else ": ") + WHAT_IT_HELD), record


@tools
def test_so_it_is_on_every_road_of_a_write(tmp_path, tool):
    """T7: input 6"""
    recorded(project(tmp_path, IN_CONFLICT), tool, "a.R", KEEPS_C["a.R"], A, AC)


STILL_OPEN = "\n" + conflict("one <- 1\n", "one <- 2\n")


@writes
def test_a_text_with_a_second_conflict_still_open(tmp_path, tool):
    """T7: one record of the cycle, and beside it the one that names the open lines"""
    root = project(tmp_path, {**TWO, "a.R": MARKED + STILL_OPEN})
    found = recorded(root, tool, "a.R", src("c") + STILL_OPEN, A, AC)
    assert [each["rule"] for each in found["skips"] if "still holds a merge conflict" in each["note"]] == ["open merge conflict in the text"]


# ---------- a real merge, the hook, the level, an exemption, a narrower path ----------

GAP = "".join(f"g{number} <- {number}\n" for number in range(6))
ALPHA, BETA, GAMMA = (f"analysis/{name}.R" for name in ("alpha", "beta", "gamma"))
THEIRS = f'source("{GAMMA}")\n' + GAP


def merged(tmp_path):
    """What a real git merge leaves: alpha in conflict round source(beta), ours, and source(gamma), theirs; gamma sources alpha"""
    root = project(tmp_path, {ALPHA: "x <- 0\n" + GAP, BETA: "b <- 1\n", GAMMA: "g <- 1\n"})
    git(root, "branch", "-m", "ours")
    git(root, "checkout", "-q", "-b", "other")
    git(put(root, {ALPHA: THEIRS}), "commit", "-q", "-a", "-m", "theirs")
    git(root, "checkout", "-q", "ours")
    git(put(root, {ALPHA: f'source("{BETA}")\n' + GAP, GAMMA: f'source("{ALPHA}")\n'}), "commit", "-q", "-a", "-m", "ours")
    assert subprocess.run(["git", "-C", str(root), "merge", "other"], capture_output=True).returncode == 1
    return root


def resolved(tmp_path):
    """The merge committed with its marks, and theirs staged over it"""
    root = merged(tmp_path)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "the marks")
    git(put(root, {ALPHA: THEIRS}), "add", "-A")
    return root


@both
def test_a_real_merge_committed_with_its_marks(tmp_path, monkeypatch, capsys, road):
    """T2"""
    root = resolved(tmp_path)
    splits(judged(monkeypatch, capsys, root, road), road, (ALPHA,), (ALPHA, GAMMA), reason(git(root, "show", f"HEAD:{ALPHA}")))


@writes
def test_the_resolution_of_a_real_merge_before_a_write(tmp_path, tool):
    """T2"""
    recorded(merged(tmp_path), tool, ALPHA, THEIRS, (ALPHA,), (ALPHA, GAMMA))


def committed_through_the_hook(root):
    """(the exit code, the output) of git commit with the hook installed"""
    env = dict(os.environ, PYTHONPATH=str(Path(headrace.__file__).resolve().parents[1]), PYTHONIOENCODING="utf-8")
    made = subprocess.run([sys.executable, "-m", "headrace.cli", "hooks", "install", "--path", str(root)], cwd=root, env=env,
                          capture_output=True, timeout=120)
    assert made.returncode == 0, made
    asked = subprocess.run(["git", "commit", "-q", "-m", "the resolution"], cwd=root, env=env, capture_output=True, timeout=120)
    return asked.returncode, (asked.stdout + asked.stderr).decode("utf-8")


def test_the_installed_hook_and_the_check_after_it(tmp_path, monkeypatch, capsys):
    """T2: the commit is made with the line, and check --base HEAD~1 refuses it"""
    root = resolved(tmp_path)
    why = reason(git(root, "show", f"HEAD:{ALPHA}"))
    splits(committed_through_the_hook(root), STAGED, (ALPHA,), (ALPHA, GAMMA), why)
    code, out = run(monkeypatch, capsys, root, "check", ".", "--base", "HEAD~1")
    assert len(told(out)) == 1 and left_open(told(out)[0], "the changes since HEAD~1", (ALPHA,), (ALPHA, GAMMA), why, "HEAD~1") and code == 1, out


WARNING = "dependency_cycles:\n  severity: warning\n"


@both
@pytest.mark.parametrize("number, judge", [("6", splits), ("3", still_refused)], ids=["6", "3"])
def test_with_severity_warning_a_commit_has_the_same_answers(tmp_path, monkeypatch, capsys, number, judge, road):
    """T17. Input 3 passed with a warning: a pass that became a refusal, told to the designer"""
    files, rel, text, marked, group = numbered(monkeypatch, "by path", number)
    judge(judged(monkeypatch, capsys, project(tmp_path, files, {rel: text}, WARNING), road), road, (marked,), group, reason(files[marked]))


@writes
@pytest.mark.parametrize("number", ["6", "3"])
def test_with_severity_warning_a_write_has_the_record_and_no_finding(tmp_path, monkeypatch, number, tool):
    """T17"""
    files, rel, text, marked, group = numbered(monkeypatch, "by path", number)
    recorded(project(tmp_path, files, rules=WARNING), tool, rel, text, (marked,), group)


@both
def test_with_every_file_exempt_a_commit_has_the_line(tmp_path, monkeypatch, capsys, road):
    """T18"""
    code, out = judged(monkeypatch, capsys, project(tmp_path, IN_CONFLICT, KEEPS_C, exempt("**")), road)
    assert len(told(out)) == 1 and left_open(told(out)[0], CHANGE[road], A, AC, reason(MARKED)) and code == 0, out
    assert told(out)[0].endswith(COUNTED if road == STAGED else "; no finding is made of it, since no changed file can take one"), out


@writes
def test_with_every_file_exempt_a_write_has_no_word(tmp_path, tool):
    """T18, the half that stays"""
    written_with_no_word(project(tmp_path, IN_CONFLICT, rules=exempt("**")), tool, "a.R", KEEPS_C["a.R"])


@writes
def test_a_write_that_changes_no_import_beside_a_cycle_with_the_marks(tmp_path, tool):
    """The write halves of T16 and T20 (a): the text offered closes nothing"""
    for number, name in enumerate(("T16, a comment elsewhere", "T20 (a), a sound file in an old cycle")):
        [(rel, text)] = SILENT[name].change.items()
        written_with_no_word(project(tmp_path, SILENT[name].head, name=f"repo{number}"), tool, rel, text)


NARROW = ({"app/a.R": 'source("lib/z.R")\n' + conflict("one <- 1\n", "one <- 2\n"), "lib/z.R": 'source("app/a.R")\n',
           "lib/y.R": 'source("app/a.R")\n'},
          {"lib/z.R": 'source("app/a.R")\nsource("lib/y.R")\n', "app/w.R": "w <- 1\n"})


@pytest.mark.parametrize("target, file", [("app", "app/w.R"), ("lib", "lib/z.R"), (".", "lib/z.R")])
def test_a_narrower_path(tmp_path, monkeypatch, capsys, target, file):
    """T21. At app a pass that became a refusal, on the changed file under the path, which is none of the cycle"""
    code, found = since(monkeypatch, capsys, project(tmp_path, *NARROW), target)
    assert [(each["file"], each["severity"]) for each in cycles(found)] == [(file, "error")] and code == 1, found
    assert left_open(cycles(found)[0]["message"], CHANGE[BASE], ("app/a.R",), ("app/a.R", "lib/y.R", "lib/z.R"), reason(NARROW[0]["app/a.R"])), found


# ---------- pins: refused by name ----------

@both
@forms
@pytest.mark.parametrize("number", ["2", "2t"])
def test_a_new_import_of_a_marked_neighbour_is_named(tmp_path, monkeypatch, capsys, form, number, road):
    """Q1. So the texts of both forms are imports that the scan resolves"""
    files, rel, text, _, group = numbered(monkeypatch, form, number)
    named(judged(monkeypatch, capsys, project(tmp_path, files, {rel: text}), road), *group)


@writes
@forms
@pytest.mark.parametrize("number", ["2", "2t"])
def test_so_it_is_before_a_write(tmp_path, monkeypatch, form, number, tool):
    files, rel, text, _, _ = numbered(monkeypatch, form, number)
    refused_by_name(project(tmp_path, files), tool, rel, text)


@both
def test_a_new_cycle_of_two_files_that_reach_the_marked_one_is_named(tmp_path, monkeypatch, capsys, road):
    """Q2. From the step over committed marks on, the line of the cycle of a and b stands beside it"""
    head = {**BESIDE_XY, "b.R": src("a"), "a.R": PATHS.round_body("b")}
    code, out = judged(monkeypatch, capsys, project(tmp_path, head, {"x.R": src("a", "y"), "y.R": src("a", "x")}), road)
    assert len([line for line in told(out) if CLOSES.search(line) and "x.R -> y.R -> x.R" in line]) == 1 and code == 1, out
    assert not [line for line in told(out) if CANNOT in line and "x.R" in line], out


SHOWN = 'SHOWN <- "\n' + conflict("one\n", "two\n") + '"\n'
PROSE = conflict("One.\n", "Two.\n")
BY_NAME = {
    "Q3, the merge commit": Cell({**TWO, "a.R": r("a", "b")}, KEEPS_C, (), AC, "a.R"),
    "Q7, one string that shows the lines": Cell({**TWO, "a.R": SHOWN + src("b")}, {"a.R": SHOWN + src("c")}, (), AC, "a.R"),
    "Q8, marks round prose": Cell({**DOCUMENT["Rmd"], "a.Rmd": document(PROSE + chunk("b"))}, {"a.Rmd": document("Two.\n" + chunk("c"))}, (),
                                  ("a.Rmd", "c.R"), "a.Rmd"),
    "Q14, a neighbour that the marked file did not lead back to": Cell(
        {"a.R": PATHS.round_body("x"), "x.R": "x <- 1\n", "y.R": src("a")}, {"x.R": src("y")}, A, ("a.R", "x.R", "y.R"), "x.R"),
}


@both
@pytest.mark.parametrize("name", BY_NAME)
def test_a_cycle_that_is_certainly_new(tmp_path, monkeypatch, capsys, name, road):
    cell = BY_NAME[name]
    named(judged(monkeypatch, capsys, project(tmp_path, cell.head, cell.change), road))


@writes
@pytest.mark.parametrize("name", BY_NAME)
def test_a_write_that_closes_a_new_cycle_is_refused(tmp_path, name, tool):
    cell = BY_NAME[name]
    refused_by_name(project(tmp_path, cell.head), tool, cell.written, cell.change[cell.written])


@both
def test_a_change_that_brings_the_marks(tmp_path, monkeypatch, capsys, road):
    """Q4: over a whole HEAD that sources b.R. pre-commit refuses the marks beside it (tests/test_conflict_at_a_commit.py)"""
    named(judged(monkeypatch, capsys, project(tmp_path, {**TWO, "a.R": src("b")}, {"a.R": MARKED}), road), "a.R", "c.R")


MIXED = {**JAVASCRIPT.beside(b=["a"], c=["a"]), "src/a.js": JAVASCRIPT.round_imports(["b"], ["c"]), "x.R": src("y"), "y.R": "y <- 1\n"}


@both
def test_a_new_cycle_of_r_beside_a_marked_javascript_file(tmp_path, monkeypatch, capsys, road):
    """Q13. What JavaScript's own cycle answers is not asked here"""
    repo = any_project(tmp_path, MIXED, change={"y.R": src("x")}, language="[javascript, r]")
    code, out = judged(monkeypatch, capsys, repo, road)
    assert len([line for line in told(out) if CLOSES.search(line) and "y.R -> x.R -> y.R" in line]) == 1 and code == 1, out


@writes
def test_so_it_is_named_before_a_write(tmp_path, tool):
    found = offer(any_project(tmp_path, MIXED, language="[javascript, r]"), tool, "y.R", src("x"))
    assert not passes(tool, found) and len(cycles(found)) == 1 and "y.R -> x.R -> y.R" in cycles(found)[0]["message"], found
    assert all("x.R" not in each["note"] for each in records(found)), found


# ---------- pins: no word ----------

LAYERS = "dependency_cycles:\n  layers: true\nlayers:\n" + "".join(f"  - name: {name}\n    pattern: '{name}/**'\n" for name in ("one", "two"))
NO_WORD = {
    "Q5, the others held the cycle alone": (Cell({"b.R": src("a", "c"), "c.R": src("a", "b"), "a.R": MARKED}, {"a.R": r("a")}, A, ()), ""),
    "Q8, the old cycle kept": (Cell({**DOCUMENT["Rmd"], "a.Rmd": document(PROSE + chunk("b"))}, {"a.Rmd": document("Two.\n" + chunk("b"))},
                                    (), ()), ""),
    "Q9, OPEN, a stated limit: marks of ten": (Cell({**TWO, "a.R": conflict(src("b"), src("c"), length=10)}, {"a.R": src("c")}, A, ()), ""),
    "Q10, README.md alone": (Cell({**IN_CONFLICT, "README.md": "one\n"}, {"README.md": "two\n"}, A, ()), ""),
    "Q10, nothing": (Cell(IN_CONFLICT, {}, A, ()), ""),
    "Q11, commits: false": (Cell(IN_CONFLICT, KEEPS_C, A, ()), "dependency_cycles:\n  commits: false\n"),
    "Q11, enabled: false": (Cell(IN_CONFLICT, KEEPS_C, A, ()), "dependency_cycles:\n  enabled: false\n"),
    # OPEN: built with the step for cycles between layers, which the designer answered on 2026-12-29 (Part D of the second file)
    "Q12, OPEN, layers": (Cell({"one/a.R": conflict("x <- 1\n", 'source("two/b.R")\n'), "one/e.R": "e <- 1\n", "two/b.R": "b <- 1\n",
                                "two/c.R": 'source("one/e.R")\n'}, {"one/a.R": 'source("two/b.R")\n'}, A, ()), LAYERS),
}


@both
@pytest.mark.parametrize("name", NO_WORD)
def test_no_word_at_a_commit(tmp_path, monkeypatch, capsys, name, road):
    cell, rules = NO_WORD[name]
    silent(judged(monkeypatch, capsys, project(tmp_path, cell.head, cell.change, rules), road))


@writes
@pytest.mark.parametrize("name", [name for name in NO_WORD if not name.startswith(("Q10", "Q11, commits"))])
def test_no_word_before_a_write(tmp_path, name, tool):
    cell, rules = NO_WORD[name]
    [(rel, text)] = cell.change.items()
    written_with_no_word(project(tmp_path, cell.head, rules=rules), tool, rel, text)


@writes
def test_with_commits_false_a_write_has_the_record(tmp_path, tool):
    """Q11: the key is that of a commit, as in the other languages"""
    root = project(tmp_path, IN_CONFLICT, rules="dependency_cycles:\n  commits: false\n")
    recorded(root, tool, "a.R", KEEPS_C["a.R"], A, AC)


# ---------- open, and not mended by the rule for marks ----------

def fn(name, body="1"):
    return f"{name} <- function(df) {{\n  {body}\n}}\n"


TWO_PACKAGES = {"pa/DESCRIPTION": "Package: pa\nVersion: 1.0\nImports: pb\n", "pa/NAMESPACE": "export(f)\n",
                "pb/DESCRIPTION": "Package: pb\nVersion: 1.0\nImports: pa\n", "pb/NAMESPACE": "export(x)\n"}


def o4(a, w):
    """pa/R/a.R and pa/R/v.R both define f, and R's index takes the first; v.R uses pb::x, x.R uses pa::f"""
    return {**TWO_PACKAGES, "pa/R/v.R": fn("f", "pb::x()"), "pb/R/x.R": fn("x", "pa::f()"), "pa/R/a.R": fn("f") + a, "w.R": w}


def o6(a):
    """pa/R/a.R defines f and g; v.R defines f too, and x.R g; s.R asks for g and t.R for f"""
    return {"pa/DESCRIPTION": "Package: pa\nVersion: 1.0\n", "pa/NAMESPACE": "export(f)\nexport(g)\n", "pa/R/a.R": fn("f") + fn("g") + a,
            "pa/R/v.R": fn("f") + src("s"), "pa/R/x.R": fn("g") + src("t"), "s.R": fn("s", "pa::g()"), "t.R": fn("t", "pa::f()")}


TO_W, TO_V, TO_X = src("w"), src("pa/R/v"), src("pa/R/x")
TAKES_F_OUT, O6_CHANGE = {"pa/R/a.R": "k <- 1\n", "w.R": "w <- 2\n"}, {"pa/R/a.R": "k <- 1\n"}
WHOLE = {"O4, ours": (o4(TO_W, "w <- 1\n"), TAKES_F_OUT), "O4, theirs": (o4("z <- 1\n", TO_V), TAKES_F_OUT),
         "O6, ours": (o6(TO_V), O6_CHANGE), "O6, theirs": (o6(TO_X), O6_CHANGE)}
DEFINED_TWICE = {"O4, two files in conflict": (o4(conflict(TO_W, "z <- 1\n"), conflict("w <- 1\n", TO_V)), TAKES_F_OUT),
                 "O6, one file in conflict": (o6(conflict(TO_V, TO_X)), O6_CHANGE)}


@both
@pytest.mark.parametrize("name", WHOLE)
def test_a_name_defined_twice_over_a_whole_side_is_named(tmp_path, monkeypatch, capsys, name, road):
    """The control of the two below: over each whole side the cycle is new"""
    named(judged(monkeypatch, capsys, project(tmp_path, *WHOLE[name]), road))


@both
@pytest.mark.parametrize("name", DEFINED_TWICE)
def test_open_n476_a_name_defined_twice_at_a_commit(tmp_path, monkeypatch, capsys, name, road):
    """OPEN, NOT RIGHT: ledger row N-476. The cycle is new, over either side of the conflict; with the marked file unread the names lead to
    the later files, so that it looks old. Due: a word. It comes with R's second half, which the designer answered on 2026-12-29 (E1 (a))"""
    silent(judged(monkeypatch, capsys, project(tmp_path, *DEFINED_TWICE[name]), road))


@writes
@pytest.mark.parametrize("name", DEFINED_TWICE)
def test_open_n476_a_name_defined_twice_before_a_write(tmp_path, name, tool):
    """OPEN, NOT RIGHT: no file of the cycle is in conflict, and the old side is the one that was read, with the imports of both sides: the
    silence of the test below. R's second half does not end it"""
    head, change = DEFINED_TWICE[name]
    written_with_no_word(project(tmp_path, head), tool, "pa/R/a.R", change["pa/R/a.R"])


@writes
def test_open_n459_a_cycle_of_the_others_that_only_the_marked_file_held(tmp_path, tool):
    """OPEN, NOT RIGHT (O5), in every language: a.R, marked round b.R and c.R, is the one way from b.R back to c.R; b.R now sources c.R alone.
    No side held a cycle of the two. Due: a word"""
    written_with_no_word(project(tmp_path, {"b.R": src("a"), "c.R": src("b"), "a.R": MARKED}), tool, "b.R", src("c"))


# ---------- projects made by a seed ----------
# The questions of tests/test_conflict_in_the_base.py asked of R, and one more of a write. No name is defined twice: that is open (above)

IN_PACKAGES = {"a": "pa/R/a.R", "b": "pa/R/b.R", "c": "pb/R/c.R", "d": "pb/R/d.R", "e": "e.R", "f": "f.R"}
LAYOUTS = {"by path": ({name: f"{name}.R" for name in "abcdef"}, {}),
           "by name, mixed with source()": (IN_PACKAGES, {
               "pa/DESCRIPTION": "Package: pa\nVersion: 1.0\n", "pa/NAMESPACE": "export(xA)\nexport(xB)\n",
               "pb/DESCRIPTION": "Package: pb\nVersion: 1.0\n", "pb/NAMESPACE": 'exportPattern("^x")\n'})}


def package(rel):
    return rel.split("/")[0] if "/" in rel else None


def generated(places, rng):
    """As test_conflict_in_the_base._generated gives it. Each file defines one name of its own; how one file asks for another (by
    source(), by pkg::name or by pkg:::name) is the same in every text of the project"""
    names = sorted(places)
    asked = {}
    for name, other in ((one, two) for one in names for two in names if one != two):
        by_name = package(places[other]) not in (None, package(places[name])) and rng.random() < .75
        asked[name, other] = (f"use_{name}_{other} <- function() {package(places[other])}{rng.choice(('::', ':::'))}x{other.upper()}()\n"
                              if by_name else f'source("{places[other]}")\n')

    def several(name, share):
        return [each for each in names if each != name and rng.random() < share]

    def lines(name, imports):
        return "".join(asked[name, each] for each in imports)

    def body(name, number):
        return f"x{name.upper()} <- function() {{\n  {number}\n}}\n"
    marked = rng.sample(names, rng.choice((1, 1, 2)))
    ours, base = {name: several(name, .22) for name in names}, {}
    pair = rng.sample([name for name in names if name not in marked], 2) if rng.random() < .3 else []
    for name in pair:
        ours[name] = sorted({*ours[name], marked[0]} - set(pair))
    theirs = dict(ours)
    for name in names:
        base[name] = lines(name, ours[name]) + body(name, 0)
        if name in marked and (pair or rng.random() < .6):
            ours[name], theirs[name] = ([each] for each in pair) if pair else (several(name, .3), several(name, .3))
            base[name] = conflict(lines(name, ours[name]), lines(name, theirs[name])) + body(name, 0)
        elif name in marked:
            base[name] = lines(name, ours[name]) + conflict(body(name, 1), body(name, 2))
    now, new = dict(base), {name: sorted({*ours[name], *theirs[name]}) for name in names}
    for name in pair or rng.sample(names, rng.randint(0, 4)):
        how = rng.random()
        if pair:  # each reached the marked file, each of its sides one of them; now they import each other, and nothing else
            new[name] = [each for each in pair if each != name]
        elif how < .1:
            del now[name], new[name]
            continue
        elif how < .3:  # a comment, the marks left where there are any
            now[name] += "# a comment\n"
            continue
        else:
            new[name] = rng.choice((ours[name], theirs[name], several(name, .3)))
        now[name] = lines(name, new[name]) + body(name, 3)
    return ({places[name]: held for name, held in base.items()}, {places[name]: held for name, held in now.items()},
            {places[name] for name in marked},
            *({places[name]: {places[each] for each in found if each in side} for name, found in side.items()} for side in (ours, theirs, new)))


@contextlib.contextmanager
def marks_as_code():
    """R as main has it: a marked file counts as the scan reads it, with the imports of both sides"""
    row = FAMILY_ROW["r"]
    FAMILY_ROW["r"] = row._replace(conflict_is_unread=False)
    try:
        yield
    finally:
        FAMILY_ROW["r"] = row


def judge_a_generated_write(root, base, now, marked):
    """The first changed file, offered over a disk that holds base. What main refuses by name is refused, or has the line, and has it only
    where the cycle holds a file marked on the disk; what main passes is not refused. Gives (refused by main, the line in its place)"""
    rel = next((rel for rel in sorted(now) if now[rel] != base[rel]), None)
    if rel is None:
        return False, False
    put(root, base)
    with marks_as_code():
        before = offer(root, "check_new_code", rel, now[rel])
    found = offer(root, "check_new_code", rel, now[rel])
    state = (rel, base, now[rel], before, found)
    groups = [set(re.search("whether (.*?) already ", each["note"]).group(1).split(", ")) for each in records(found)]
    assert records(before) == [] and all(group & marked for group in groups), state
    assert cycles(found) or groups or not cycles(before), state
    assert cycles(before) or not cycles(found), state
    return bool(cycles(before)), bool(cycles(before)) and not cycles(found)


def judge_generated_projects(tmp_path, monkeypatch, layout, seed, count):
    """For each project: (a cycle of the new side holds a marked file, one is certainly new, main refuses the write, the line in its place)"""
    places, build = LAYOUTS[layout]
    root = put(tmp_path / "generated", {**PLAIN, ".headrace/rules.yaml": "language: r\n", **build, **{rel: "k <- 1\n" for rel in places.values()}})
    guard, rng, seen, made = Headrace(str(root)), random.Random(seed), [], []

    def kept(places, rng):
        made.append(generated(places, rng))
        return made[-1]
    monkeypatch.setattr(test_conflict_in_the_base, "_generated", kept)
    for _ in range(count):
        commit = test_conflict_in_the_base.judge_a_generated_project(guard, places, rng, marks_as_code)
        seen.append((*commit, *judge_a_generated_write(root, *made.pop()[:3])))
    return seen


@pytest.mark.parametrize("layout", LAYOUTS)
def test_generated_projects_of_r(tmp_path, monkeypatch, layout):
    seen = judge_generated_projects(tmp_path, monkeypatch, layout, f"R, {layout}", 200)
    held, fault, refused, moved = map(sum, zip(*seen))
    assert held > 20 and fault > 10 and refused > moved > 0, (held, fault, refused, moved)
