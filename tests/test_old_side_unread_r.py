"""R, where the old side holds a file that the scan cannot read (ledger row N-476, the part for R). a.R is saved in latin-1 with an
accent in a name of its code: R's reader refuses such bytes, so the scan holds no import of the file and no name that it defines.
An old cycle through it then looked new. An unread R file may have imported every file of R, and pkg::name of another file may
have led into it where it may have defined the name; source() goes by the path and hangs on no text.

The pins hold what stays: a cycle that the old side cannot have had is refused by name. The tests named "open" hold an answer
that is NOT right."""
import inspect
import itertools
import os
import random
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple, Optional

import pytest

import headrace
from headrace import repository_regex
from headrace.checkers.dependency import DependencyChecker
from headrace.core_cycles import CERTAINLY_NEW, OLD, UNDETERMINED, Added, OldSide
from headrace.cycle_search import strong_groups
from headrace.r_packages import RPackageIndex

from cycle_commits import git, git_env  # noqa: F401  (a fixture)
from old_side_unread import (BASE, CANNOT, CLOSES, NOT_TOLD, STAGED, TOOLS, cycles, is_undetermined, judged, no_word, offer, passes,
                             records, refused, refused_as_new, since, written_with_the_record)
from old_side_unread import project as python_project
from unread_changed_files import on
from test_r_packages import _fresh_regex_answers, _never_answers  # noqa: F401  (the first is a fixture of every test here)

pytestmark = pytest.mark.usefixtures("git_env")
both = pytest.mark.parametrize("road", (STAGED, BASE))
tools = pytest.mark.parametrize("tool", TOOLS)
writes = pytest.mark.parametrize("tool", ("check_new_code", "safe_write"))


def project(tmp_path, head, change=None, rules="", name="repo"):
    """A repository of R whose HEAD holds head, with change written over it and staged"""
    return python_project(tmp_path, {**RUN, **head}, change=change, rules=rules, language="r", name=name)


def fn(name, body="1"):
    """An R function; a body that is asked for a name that is not ASCII makes the file unread once it is saved in latin-1"""
    return f"{name} <- function(df) {{\n  {body}\n}}\n"


def src(*paths):
    return "".join(f'source("{each}")\n' for each in paths)


def latin(text):
    """The text as a file that R's reader refuses: its accent stands in a name of the code"""
    assert not text.isascii()
    return text.encode("latin-1")


RUN = {"run.R": fn("main")}
BAD = fn("k", "df$\u00e5lder")
F_USES_X = fn("f", "pb::x(df$\u00e5lder)")
LISTED = "export(f)\nexport(x)\n"


def packages(namespace=LISTED):
    """Two packages, pa and pb, each of which imports the other: pb/R/x.R uses pa::f"""
    return {"pa/DESCRIPTION": "Package: pa\nVersion: 1.0\nImports: pb\n", "pa/NAMESPACE": namespace,
            "pb/DESCRIPTION": "Package: pb\nVersion: 1.0\nImports: pa\n", "pb/NAMESPACE": LISTED,
            "pb/R/x.R": fn("x", "pa::f()"), "pa/R/k.R": "k <- 1\n"}


def told(out):
    """The lines of an output that speak of a cycle, whichever words they have"""
    return [line for line in out.splitlines() if CLOSES.search(line) or CANNOT in line]


def by_name(outcome, *files):
    """A commit is refused for one cycle, which is called new and named"""
    code, out = outcome
    assert len(told(out)) == 1 and CLOSES.search(told(out)[0]) and code == 1, out
    assert all(file in told(out)[0] for file in files), out


# ---------- pins: a cycle that the old side cannot have had ----------

BESIDE = {"u.R": latin(BAD), "x.R": src("y.R"), "y.R": "y <- 1\n"}


@both
def test_a_new_cycle_that_the_unread_file_does_not_touch(tmp_path, monkeypatch, capsys, road):
    by_name(judged(monkeypatch, capsys, project(tmp_path, BESIDE, {"y.R": src("x.R")}), road), "y.R -> x.R -> y.R")


@writes
def test_so_it_is_before_a_write(tmp_path, tool):
    refused_as_new(project(tmp_path, BESIDE), tool, "y.R", src("x.R"), 1, "y.R", "x.R")


@both
def test_a_new_cycle_with_a_file_that_was_not_there(tmp_path, monkeypatch, capsys, road):
    repo = project(tmp_path, {"a.R": latin(BAD), "b.R": src("a.R")}, {"a.R": src("c.R") + BAD, "c.R": src("a.R")})
    by_name(judged(monkeypatch, capsys, repo, road), "a.R", "c.R")


def into(more=None, namespace=LISTED):
    """(HEAD, the change): pa/R/m.R is unread in HEAD; repaired, it uses pb::x. pb/R/x.R wrote pa::f before, and gains a source() of
    pa/R/m.R: new, unless pa::f led to that file"""
    return ({**packages(namespace), "pa/R/m.R": latin(BAD), **(more or {})},
            {"pa/R/m.R": fn("g", "pb::x(df$\u00e5lder)"), "pb/R/x.R": fn("x", "pa::f()") + src("../../pa/R/m.R")})


NOT_INTO = {"an earlier file that was read defines the name": into({"pa/R/a.R": fn("f")}),
            "the name is not exported": into(namespace="export(x)\n"),
            "the unread file is left out of the package": into({"pa/.Rbuildignore": "^R/m\\.R$\n"})}


@both
@pytest.mark.parametrize("why", NOT_INTO)
def test_a_name_that_cannot_have_led_into_the_unread_file(tmp_path, monkeypatch, capsys, why, road):
    by_name(judged(monkeypatch, capsys, project(tmp_path, *NOT_INTO[why]), road), "pa/R/m.R", "pb/R/x.R")


@both
def test_a_file_of_the_package_itself_links_no_file_by_its_name(tmp_path, monkeypatch, capsys, road):
    head = {**packages(), "pb/R/x.R": "x <- 1\n", "pa/R/k.R": fn("k", "pa::f()"), "pa/R/m.R": latin(BAD)}
    change = {"pa/R/m.R": src("pa/R/k.R") + BAD, "pa/R/k.R": fn("k", "pa::f()") + src("pa/R/m.R")}
    by_name(judged(monkeypatch, capsys, project(tmp_path, head, change), road), "pa/R/m.R", "pa/R/k.R")


@both
def test_a_pattern_of_head_that_does_not_match_the_name(tmp_path, monkeypatch, capsys, road):
    """The change exports f, and repairs the file that defines it"""
    head = {**packages('exportPattern("^x")\n'), "pa/R/a.R": latin(F_USES_X)}
    repo = project(tmp_path, head, {"pa/R/a.R": F_USES_X, "pa/NAMESPACE": "export(f)\n"})
    by_name(judged(monkeypatch, capsys, repo, road), "pa/R/a.R", "pb/R/x.R")


# ---------- pins: the old file read, the switch, a file in conflict ----------

PATTERN = 'exportPattern("^[[:alpha:]]+")\n'
REPAIRED = {"source()": ({"b.R": src("a.R")}, "a.R", src("b.R") + BAD),
            "a listed export": (packages(), "pa/R/a.R", F_USES_X),
            "an export by a pattern": (packages(PATTERN), "pa/R/a.R", F_USES_X)}


@both
@pytest.mark.parametrize("by", REPAIRED)
def test_with_the_old_file_read_there_is_no_word(tmp_path, monkeypatch, capsys, by, road):
    others, rel, text = REPAIRED[by]
    code, out = judged(monkeypatch, capsys, project(tmp_path, {**others, rel: text}, {rel: text + "# a comment\n"}), road)
    assert no_word(out) and code == 0, out


@both
def test_with_the_check_of_commits_off_there_is_no_finding(tmp_path, monkeypatch, capsys, road):
    others, rel, text = REPAIRED["source()"]
    repo = project(tmp_path, {**others, rel: latin(text)}, {rel: text}, "dependency_cycles:\n  commits: false\n")
    code, out = judged(monkeypatch, capsys, repo, road)
    assert told(out) == [] and code == 0, out


HELD = "what a.R held before this change cannot be determined (a merge conflict stands in it, lines 1 to 5)"
MARKS = "<<<<<<< HEAD\n" + src("b.R") + "=======\n" + src("c.R") + ">>>>>>> other\n"


@tools
def test_a_file_in_conflict_before_a_write_counts_as_unread(tmp_path, tool):
    """The rule of ledger row N-459 (tests/test_conflict_in_r.py). The cycle offered is one that neither side of the conflict shows, and main
    refused it: the accepted cost of the designer's letter of 2026-12-28, section 3"""
    root = project(tmp_path, {"a.R": MARKS, "b.R": src("a.R"), "c.R": "c1 <- 1\n", "d.R": src("a.R")})
    found = written_with_the_record(root, tool, "a.R", src("d.R"), "a.R", "a.R", "d.R", form=NOT_TOLD)
    assert HELD in records(found)[0]["note"], records(found)


# ---------- pins: two cycles, a forbidden import, the layers ----------

TWO = {"a.R": latin(src("b.R") + BAD), "b.R": src("a.R"), "x.R": src("y.R"), "y.R": "y <- 1\n"}


def test_a_new_cycle_beside_an_old_one_that_is_repaired(tmp_path, monkeypatch, capsys):
    code, found = since(monkeypatch, capsys, project(tmp_path, TWO, {"a.R": src("b.R") + BAD, "y.R": src("x.R")}))
    assert len(cycles(found)) == 2 and code == 1, found
    [new] = [each for each in cycles(found) if each["file"] == "y.R"]
    assert CLOSES.search(new["message"]) and "y.R -> x.R -> y.R" in new["message"]


def test_so_it_is_for_the_staged_files(tmp_path, monkeypatch, capsys):
    repo = project(tmp_path, TWO, {"a.R": src("b.R") + BAD, "y.R": src("x.R")})
    code, out = judged(monkeypatch, capsys, repo, STAGED)
    assert len(told(out)) == 2 and code == 1, out
    assert len([line for line in told(out) if CLOSES.search(line) and "y.R -> x.R -> y.R" in line]) == 1, out


@writes
def test_a_write_that_closes_a_new_cycle_while_the_old_one_stays_unread(tmp_path, tool):
    refused_as_new(project(tmp_path, TWO), tool, "y.R", src("x.R"), 1, "y.R", "x.R")


FORBIDDEN = """layers:
  - name: one
    pattern: 'one/**'
    forbidden_dependencies: [two]
  - name: two
    pattern: 'two/**'
"""
UPWARD = {"one/a.R": latin(BAD), "two/b.R": src("one/a.R")}


@both
def test_a_repair_with_a_forbidden_import_is_refused_for_it(tmp_path, monkeypatch, capsys, road):
    repo = project(tmp_path, UPWARD, {"one/a.R": src("two/b.R") + BAD}, FORBIDDEN)
    code, out = judged(monkeypatch, capsys, repo, road)
    assert "dependency from the 'one' layer on the 'two' layer is forbidden" in out and code == 1, out


@tools
def test_so_it_is_on_every_road_of_a_write(tmp_path, tool):
    found = offer(project(tmp_path, UPWARD, rules=FORBIDDEN), tool, "one/a.R", src("two/b.R") + BAD)
    assert not passes(tool, found) and "dependency" in {each["type"] for each in found["violations"]}, found


# pa/R/a.R lies outside the scope and defines f: the layers know it, the graph of the files does not
SCOPED = """scope: ['pa/R/m.R', 'pa/R/k.R', 'pb/**']
dependency_cycles:
  layers: true
layers:
  - name: one
    pattern: 'pa/R/[mk].R'
  - name: two
    pattern: 'pb/**'
  - name: three
    pattern: 'pa/R/a.R'
"""
OUTSIDE = {**packages(), "pa/R/a.R": fn("f"), "pa/R/m.R": latin(BAD), "pa/R/k.R": fn("k", "pb::x()")}
SOURCES_M = {"pb/R/x.R": fn("x", "pa::f()") + src("../../pa/R/m.R")}


@both
def test_a_new_cycle_of_layers_where_a_file_outside_the_scope_defines_the_name(tmp_path, monkeypatch, capsys, road):
    by_name(judged(monkeypatch, capsys, project(tmp_path, OUTSIDE, SOURCES_M, SCOPED), road), "between layers", "two -> one -> two")


@writes
def test_so_it_is_named_before_a_write(tmp_path, tool):
    [(rel, text)] = SOURCES_M.items()
    found = offer(project(tmp_path, OUTSIDE, rules=SCOPED), tool, rel, text)
    assert not passes(tool, found) and records(found) == [], found
    [finding] = cycles(found)
    assert CLOSES.search(finding["message"]) and "two -> one -> two" in finding["message"], finding


# ---------- open: answers that are not right ----------

LATER = {**packages(), "pa/DESCRIPTION": "Package: pa\nVersion: 1.0\nImports: pb\nCollate: v.R a.R\n", "pa/R/v.R": fn("f", "pb::x()"),
         "pa/R/a.R": latin(fn("f", "df$\u00e5lder"))}
TAKEN_OUT = {"pa/R/a.R": fn("g", "df$\u00e5lder")}


@both
def test_open_a_name_that_the_unread_file_took_from_a_later_one(tmp_path, monkeypatch, capsys, road):
    """OPEN, NOT RIGHT: ledger row N-476, its second half for R; it waits for the designer. R loads a.R last, so pa::f was that of a.R;
    the change takes f out of it, so pb/R/x.R now reaches pa/R/v.R: the cycle of the two is new. Due: a word that says so, or that it
    cannot be determined"""
    code, out = judged(monkeypatch, capsys, project(tmp_path, LATER, TAKEN_OUT), road)
    assert no_word(out) and code == 0, out


@writes
def test_open_so_it_is_before_a_write(tmp_path, tool):
    """OPEN, NOT RIGHT: as the test above"""
    [(rel, text)] = TAKEN_OUT.items()
    found = offer(project(tmp_path, LATER), tool, rel, text)
    assert passes(tool, found) and no_word(found), found


IN_CONFLICT = {"a.R": MARKS, "b.R": src("a.R"), "c.R": src("a.R")}


@writes
def test_the_resolution_of_a_conflict_closes_a_new_cycle_and_has_the_record(tmp_path, tool):
    """HEAD holds the import of b.R alone, the disk a merge conflict; the text offered keeps the other side"""
    root = project(tmp_path, {**IN_CONFLICT, "a.R": src("b.R")}, {"a.R": MARKS})
    found = written_with_the_record(root, tool, "a.R", src("c.R"), "a.R", "a.R", "c.R", form=NOT_TOLD)
    assert HELD in records(found)[0]["note"], records(found)


@both
def test_a_commit_that_closes_it_over_a_head_that_holds_the_marks_has_a_word(tmp_path, monkeypatch, capsys, road):
    """The designer's "d, split": a line at pre-commit, a refusal at check --base"""
    code, out = judged(monkeypatch, capsys, project(tmp_path, IN_CONFLICT, {"a.R": src("c.R")}), road)
    assert len(told(out)) == 1 and CANNOT + "a.R, c.R" in told(out)[0] and not CLOSES.search(out) and code == (road == BASE), out


# ---------- which files may have led into an unread one by a name (RPackageIndex.may_have_led_into) ----------

X, U = "pb/R/x.R", "pa/R/m.R"


def index(files, exports=("f",), patterns=(), matched=(), ignored=()):
    """An index of the packages pa and pb made by hand: files, {path: the names it defines}; exports, patterns and matched (what the
    model holds as exported by a pattern), of pa; ignored, the files left out of the package"""
    def record(name, **more):
        return {"kind": "package", "name": name, "exports": [], "export_patterns": [], "pattern_exports": [], "declared": [],
                "build_ignored": [], "manifests": [], **more}
    model = {"subprojects": {"pa": record("pa", exports=list(exports), export_patterns=list(patterns), pattern_exports=list(matched),
                                          build_ignored=list(ignored)), "pb": record("pb")}, "workdirs": []}
    return RPackageIndex(model, [{"path": rel, "top_level_functions": list(names)} for rel, names in files.items()])


def led(made, *imports, by=X, unread=(U,)):
    return {rel: sorted(those) for rel, those in made.may_have_led_into(unread, {by: list(imports)}).items()}


F = "package:pa::f"
NAMED = {
    # the unread file lies under the R/ of the package that is named, and is part of it; the importer is no code of that package
    "a listed name": (index({U: ()}), X, U, True),
    "by a loose script": (index({U: ()}), "main.R", U, True),
    "by a test of the package itself": (index({U: ()}), "pa/tests/t.R", U, True),
    "by code of the package itself": (index({U: ()}), "pa/R/k.R", U, False),
    "outside the R/": (index({"pa/tests/m.R": ()}), X, "pa/tests/m.R", False),
    "in the other package": (index({"pb/R/m.R": ()}), "main.R", "pb/R/m.R", False),
    "in no package": (index({"m.R": ()}), X, "m.R", False),
    "left out of the package": (index({U: ()}, ignored=(U,)), X, U, False),
    "a file that is not of R": (index({}), X, "pa/R/m.py", False),
    # which file defines the name
    "an earlier file that was read": (index({U: (), "pa/R/a.R": ("f",)}), X, U, False),
    "a later one": (index({U: (), "pa/R/z.R": ("f",)}), X, U, True),
    "an earlier one of another name": (index({U: (), "pa/R/a.R": ("g",)}), X, U, True),
    "an earlier one that is left out": (index({U: (), "pa/R/a.R": ("f",)}, ignored=("pa/R/a.R",)), X, U, True),
    # the export
    "not exported": (index({U: ()}, exports=()), X, U, False),
    "a pattern that matches": (index({U: ()}, (), ["^[[:alpha:]]+"]), X, U, True),
    "a pattern that matches without regard to case": (index({U: ()}, (), ["^F"]), X, U, True),
    "a pattern that does not match": (index({U: ()}, (), ["^zz"]), X, U, False),
    "one of two patterns": (index({U: ()}, (), ["^zz", "^f"]), X, U, True),
    "a pattern that is no regular expression": (index({U: ()}, (), ["^[f"]), X, U, True),
    "a pattern of a class that R does not know": (index({U: ()}, (), ["[[:nope:]]"]), X, U, True),
    "a later file, a pattern that matched its name": (index({U: (), "pa/R/z.R": ("f",)}, (), ["^f"], ["f"]), X, U, True),
    "a later file, a pattern that gave the model none": (index({U: (), "pa/R/z.R": ("f",)}, (), ["^[f"]), X, U, False),
}


@pytest.mark.parametrize("name", NAMED)
def test_a_name_may_have_led_into_the_unread_file(name):
    made, importer, rel, due = NAMED[name]
    assert led(made, F, by=importer, unread=(rel,)) == ({rel: [importer]} if due else {})


@pytest.mark.parametrize("written, due", [("package:pa:::f", True), ("package:pa:::other", True), ("package:pa::other", False),
                                          ("package:pa", False), ("package:pc::f", False), ("source:pa/R/m.R", False),
                                          ("source:?", False), ("package:pa::", False)])
def test_what_is_written_decides(written, due):
    """Three colons need no export; a library() names no member, and source() goes by the path"""
    assert led(index({U: ()}), written) == ({U: [X]} if due else {})


def test_several_unread_files_and_importers():
    """pa/R/m.R comes after pa/R/k.R, which was read and defines the name; the two before it may each have defined it"""
    made = index({"pa/R/a.R": (), "pa/R/b.R": (), "pa/R/k.R": ("f",), U: ()})
    found = made.may_have_led_into(["pa/R/a.R", "pa/R/b.R", U], {X: [F, "package:pa:::f"], "main.R": [F], "run.R": []})
    assert found == {"pa/R/a.R": {X, "main.R"}, "pa/R/b.R": {X, "main.R"}}


def test_a_name_that_the_index_knows_of_an_unread_file_is_not_one_that_was_read():
    """With a scope the layers ask an index of the disk of now, where the unread files of the old side may be readable: what pa/R/a.R
    defines now says nothing of what it defined"""
    made = index({"pa/R/a.R": ("f",), U: ()})
    assert led(made, F, unread=("pa/R/a.R", U)) == {"pa/R/a.R": [X], U: [X]} and led(made, F) == {}


def _children(monkeypatch):
    """The questions that go to the limited child, each a list of (regex, flags, the names)"""
    asked, original = [], repository_regex._in_child
    monkeypatch.setattr(repository_regex, "_in_child", lambda sent, groups: asked.append(
        [(regex, flags, list(groups[group])) for regex, flags, group in sent]) or original(sent, groups))
    return asked


@pytest.mark.parametrize("made, imports, unread", [
    (index({U: ()}, ["f"], ["^f"]), [F], [U]), (index({U: ()}, (), ["^f"]), ["package:pa:::f"], [U]),
    (index({U: (), "pa/R/a.R": ("f",)}, (), ["^f"], ["f"]), [F], [U]), (index({U: (), "pa/R/z.R": ("f",)}, (), ["^f"], ["f"]), [F], [U]),
    (index({U: ()}, (), ["^f"]), [F], []), (index({U: ()}, (), ["^f"]), [F], ["u.py"]), (index({U: ()}, (), ["^f"]), [], [U])],
    ids=["listed", "three colons", "an earlier file", "a later file", "nothing unread", "no unread file of R", "no name asked"])
def test_no_child_is_started_where_no_name_is_open(monkeypatch, made, imports, unread):
    asked = _children(monkeypatch)
    made.may_have_led_into(unread, {X: imports})
    assert asked == []


def test_every_open_name_is_asked_in_one_child(monkeypatch):
    asked = _children(monkeypatch)
    found = index({U: ()}, ["f"], ["^g", "^h"]).may_have_led_into([U], {X: [F, "package:pa::g"], "main.R": ["package:pa::h", "package:pa::i"]})
    assert found == {U: {X, "main.R"}}
    assert asked == [[("^g", re.IGNORECASE, ["g", "h", "i"]), ("^h", re.IGNORECASE, ["g", "h", "i"])]]


def test_a_pattern_without_an_answer_counts_as_matching(monkeypatch):
    """The child says nothing within its limit, and the pattern is not run in this process"""
    _never_answers(monkeypatch)
    assert led(index({U: ()}, (), ["^zz"]), F) == {U: [X]}


# ---------- the rule held against every content that the unread files can have had ----------

PLACES = ("pa/R/a.R", "pa/R/m.R", "pa/R/z.R", "pb/R/b.R", "pb/R/y.R", "main.R", "rep.Rmd")
NAMES = ("f", "g")
MATCHES = {"^[[:alpha:]]+": ("f", "g"), "^f": ("f",), "^G": ("g",), "^zz": ()}  # what main exports by each pattern
PROJECTS, SEEDS = 150, 8


class RandomProject:
    """Three to five files of two packages, a script and a document, one or two of them unread; what each file that was read
    defines and imports, and what the two NAMESPACE files export"""

    def __init__(self, rng):
        self.files = sorted(rng.sample(PLACES, rng.randint(3, 5)))
        self.unread = sorted(rng.sample(self.files, rng.choice((1, 1, 2))))
        self.exports = {each: [name for name in NAMES if rng.random() < .3] for each in ("pa", "pb")}
        self.patterns = {each: [one for one in MATCHES if rng.random() < .3] for each in ("pa", "pb")}
        self.ignored = [rel for rel in self.files if "/" in rel and rng.random() < .1]
        read = [rel for rel in self.files if rel not in self.unread]
        self.defines = {rel: {name for name in NAMES if rng.random() < .45} for rel in read}
        self.imports = {rel: rng.sample(self._references(rel), rng.randint(0, 2)) for rel in read}

    def _references(self, rel):
        return [f"source:{other}" for other in self.files if other != rel] + [
            f"package:{package}{colons}{name}" for package in ("pa", "pb") for colons in ("::", ":::") for name in NAMES]

    def index(self, more=None):
        """The product's index of the project, where the unread files define the names of more"""
        defines = {**self.defines, **(more or {})}
        subprojects = {}
        for package in ("pa", "pb"):
            here = {name for rel, names in defines.items() if rel.startswith(package + "/R/") and rel not in self.ignored for name in names}
            matched = {name for one in self.patterns[package] for name in MATCHES[one]} & here
            subprojects[package] = {"kind": "package", "name": package, "exports": self.exports[package], "declared": [], "manifests": [],
                                    "build_ignored": [rel for rel in self.ignored if rel.startswith(package)],
                                    "export_patterns": self.patterns[package], "pattern_exports": sorted(matched)}
        return RPackageIndex({"subprojects": subprojects, "workdirs": []}, [
            {"path": rel, "top_level_functions": sorted(defines.get(rel, ()))} for rel in self.files])

    def edges(self, index):
        return {(source, target) for source, those in self.imports.items() for each in those for target in index.targets(each, source)}

    def every_old_side(self):
        """The groups of the old side for every content of the unread files: the names each defines, and the files it imports"""
        some = [names for size in range(len(NAMES) + 1) for names in itertools.combinations(NAMES, size)]
        out = []
        for rel in self.unread:
            others = [other for other in self.files if other != rel]
            out.append([[(rel, target) for target in targets] for size in range(len(others) + 1)
                        for targets in itertools.combinations(others, size)])
        found = set()
        for names in itertools.product(some, repeat=len(self.unread)):
            edges = self.edges(self.index(dict(zip(self.unread, names))))
            for own in itertools.product(*out):
                found.add(frozenset(map(frozenset, strong_groups(edges.union(*own))[1])))
        return found

    def old_side(self):
        """(the groups of the graph as it was read, the product's judge over it, with R's rule for what the unread files may have imported, and for
        what may have led into them)"""
        read = self.index()
        edges = self.edges(read)

        def may_import():
            own = [Added(frozenset((rel,)), frozenset(self.files), rel) for rel in self.unread]
            return own + [Added(frozenset(those), frozenset((rel,)), rel)
                          for rel, those in read.may_have_led_into(self.unread, self.imports).items()]
        groups = strong_groups(edges)[1]
        return groups, OldSide(edges, groups, may_import, {})


@pytest.mark.parametrize("seed", range(SEEDS))
def test_the_rule_is_that_of_trying_every_content(seed):
    """Of each set of files as a group of the new side: (i) one that main's test calls new is never called old; (ii) one that some
    content of the unread files makes old is never certainly new; (iii) none is undetermined that no content makes old"""
    rng, met = random.Random(f"n476-{seed}"), dict.fromkeys((OLD, UNDETERMINED, CERTAINLY_NEW), 0)
    for _ in range(PROJECTS):
        made = RandomProject(rng)
        (read, side), worlds = made.old_side(), made.every_old_side()
        for size in range(2, len(made.files) + 1):
            for group in map(frozenset, itertools.combinations(made.files, size)):
                outcome, told = side.judged(group).outcome, (vars(made), sorted(group))
                new = not any(group <= held for held in read)
                may_be_old = any(group <= held for world in worlds for held in world)
                assert not (new and outcome == OLD), ("(i)", outcome, told)
                assert not (may_be_old and outcome == CERTAINLY_NEW), ("(ii)", outcome, told)
                assert not (outcome == UNDETERMINED and not may_be_old), ("(iii)", outcome, told)
                met[outcome] += 1
    assert min(met.values()) >= 1 and met[UNDETERMINED] >= 100, met


# ---------- it cannot be determined: at a commit and before a write ----------

class Cell(NamedTuple):
    """head and change; the unread files, and the files of the cycle, as the sentence names them; written: the file whose new text is
    offered before a write (None: the input is one of a commit alone)"""
    head: dict
    change: dict
    unread: tuple
    files: tuple
    written: Optional[str] = None


def by_a_name(namespace=LISTED, reference="pa::f()", more=None):
    """pa/R/a.R, unread in HEAD, defines f and uses pb::x; pb/R/x.R uses f of pa: an old cycle"""
    return Cell({**packages(namespace), "pb/R/x.R": fn("x", reference), "pa/R/a.R": latin(F_USES_X), **(more or {})},
                {"pa/R/a.R": F_USES_X}, ("pa/R/a.R",), ("pa/R/a.R", "pb/R/x.R"), "pa/R/a.R")


LONG = "".join(f"# line {number} of a comment that git pairs the two names by\n" for number in range(6))
CHUNK = "```{r}\n" + src("a.R") + "k <- df$\u00e5lder\n```\n"
OLD_CYCLE = {"a.R": latin(src("b.R") + BAD), "b.R": src("a.R")}
AB = ("a.R",), ("a.R", "b.R")
CELLS = {
    "source()": Cell(OLD_CYCLE, {"a.R": src("b.R") + BAD}, *AB, "a.R"),
    "a listed export": by_a_name(),
    "three colons": by_a_name("export(x)\n", "pa:::f()"),
    "a later file defines the name too": by_a_name(more={"pa/R/z.R": fn("f")}),
    "an export by a pattern": by_a_name(PATTERN),
    "an export by a pattern of the other case": by_a_name('export(x)\nexportPattern("^F")\n'),
    "a document": Cell({"rep.Rmd": latin(CHUNK), "a.R": src("rep.Rmd")}, {"rep.Rmd": CHUNK}, ("rep.Rmd",), ("a.R", "rep.Rmd"), "rep.Rmd"),
    "a file that did not change": Cell({"alpha.R": latin(src("gamma.R") + BAD), "beta.R": src("alpha.R"), "gamma.R": src("beta.R")},
                                       {"beta.R": src("alpha.R", "gamma.R")}, ("alpha.R",), ("beta.R", "gamma.R"), "beta.R"),
    "renamed and repaired": Cell({"a.R": latin(src("b.R") + BAD + LONG), "b.R": src("a.R")},
                                 {"a.R": None, "c.R": src("b.R") + BAD + LONG, "b.R": src("c.R")}, ("a.R",), ("b.R", "c.R")),
    "deleted": Cell({"a.R": src("b.R"), "b.R": src("u.R"), "u.R": latin(src("a.R") + BAD)}, {"u.R": None, "b.R": src("a.R")},
                    ("u.R",), ("a.R", "b.R")),
    "a second unread file outside the cycle": Cell({**OLD_CYCLE, "w.R": latin(BAD)}, {"a.R": src("b.R") + BAD}, ("a.R", "w.R"), AB[1], "a.R"),
    "a source() of a directory": Cell(
        {"lib/a.R": latin(src("main.R") + BAD), "main.R": 'for (f in list.files("lib", full.names = TRUE)) source(f)\n'},
        {"lib/a.R": src("main.R") + BAD}, ("lib/a.R",), ("lib/a.R", "main.R"), "lib/a.R"),
    # what the rule costs: these cycles are new, and the old side may have held them
    "a new cycle through the repaired file": Cell({"a.R": latin(BAD), "b.R": src("a.R")}, {"a.R": src("b.R") + BAD}, *AB, "a.R"),
    "a new cycle whose files reach the unread one": Cell({"u.R": latin(BAD), "x.R": src("y.R"), "y.R": src("u.R")},
                                                         {"y.R": src("u.R", "x.R")}, ("u.R",), ("x.R", "y.R"), "y.R"),
    "a pattern that is no regular expression": Cell(
        {**packages('exportPattern("^[f")\n'), "pb/R/x.R": "x <- 1\n", "pa/R/a.R": latin(BAD), "x.R": src("y.R"), "y.R": fn("y", "pa::f()")},
        {"y.R": fn("y", "pa::f()") + src("x.R")}, ("pa/R/a.R",), ("x.R", "y.R"), "y.R"),
    # no file of the cycle changed: pa exports f now, and pb/R/x.R reaches the unread file by a source()
    "the NAMESPACE alone changed": Cell(
        {**packages("export(k)\n"), "pa/R/v.R": fn("f", "pb::x()"), "u.R": latin(BAD), "pb/R/x.R": fn("x", "pa::f()") + src("../../u.R")},
        {"pa/NAMESPACE": "export(f)\nexport(k)\n"}, ("u.R",), ("pa/R/v.R", "pb/R/x.R")),
}
WRITTEN = [name for name, cell in CELLS.items() if cell.written]


@both
@pytest.mark.parametrize("name", CELLS)
def test_a_commit_is_refused_with_the_true_sentence(tmp_path, monkeypatch, capsys, name, road):
    cell = CELLS[name]
    refused(judged(monkeypatch, capsys, project(tmp_path, cell.head, cell.change), road), cell.unread, *cell.files)


@writes
@pytest.mark.parametrize("name", WRITTEN)
def test_a_write_takes_place_with_the_record(tmp_path, name, tool):
    cell = CELLS[name]
    written_with_the_record(project(tmp_path, cell.head), tool, cell.written, cell.change[cell.written], cell.unread, *cell.files)


@tools
def test_so_it_does_on_every_road_of_a_write(tmp_path, tool):
    written_with_the_record(project(tmp_path, OLD_CYCLE), tool, "a.R", src("b.R") + BAD, "a.R", "a.R", "b.R")


@pytest.mark.parametrize("road", ("tree", "hook"))
def test_a_commit_of_the_working_tree_and_the_check_of_the_hook(tmp_path, monkeypatch, capsys, road):
    refused(on(road, monkeypatch, capsys, project(tmp_path, OLD_CYCLE, {"a.R": src("b.R") + BAD})), "a.R", "a.R", "b.R")


def test_the_installed_hook_refuses_the_commit_and_says_so(tmp_path):
    """git itself runs the hook"""
    root = project(tmp_path, OLD_CYCLE, {"a.R": src("b.R") + BAD})
    env = dict(os.environ, PYTHONPATH=str(Path(headrace.__file__).resolve().parents[1]), PYTHONIOENCODING="utf-8")
    made = subprocess.run([sys.executable, "-m", "headrace.cli", "hooks", "install", "--path", str(root)], cwd=root, env=env, capture_output=True, timeout=120)
    assert made.returncode == 0, made
    before = git(root, "rev-parse", "HEAD")
    asked = subprocess.run(["git", "commit", "-q", "-m", "the repair"], cwd=root, env=env, capture_output=True, timeout=120)
    out = (asked.stdout + asked.stderr).decode("utf-8")
    assert git(root, "rev-parse", "HEAD") == before, out
    refused((asked.returncode, out), "a.R", "a.R", "b.R")


WARNING = "dependency_cycles:\n  severity: warning\n"


@both
def test_with_severity_warning_a_commit_is_refused_all_the_same(tmp_path, monkeypatch, capsys, road):
    refused(judged(monkeypatch, capsys, project(tmp_path, OLD_CYCLE, {"a.R": src("b.R") + BAD}, WARNING), road), "a.R", "a.R", "b.R")


def test_its_level_is_error(tmp_path, monkeypatch, capsys):
    code, found = since(monkeypatch, capsys, project(tmp_path, OLD_CYCLE, {"a.R": src("b.R") + BAD}, WARNING))
    assert [(each["file"], each["severity"]) for each in cycles(found)] == [("a.R", "error")] and code == 1, found
    is_undetermined(cycles(found)[0]["message"], "a.R", "a.R", "b.R")


@writes
def test_with_severity_warning_a_write_has_the_record_and_no_finding(tmp_path, tool):
    written_with_the_record(project(tmp_path, OLD_CYCLE, rules=WARNING), tool, "a.R", src("b.R") + BAD, "a.R", "a.R", "b.R")


def test_the_old_cycle_beside_the_new_one_has_the_true_sentence(tmp_path, monkeypatch, capsys):
    """test_a_new_cycle_beside_an_old_one_that_is_repaired, the other finding"""
    _, found = since(monkeypatch, capsys, project(tmp_path, TWO, {"a.R": src("b.R") + BAD, "y.R": src("x.R")}))
    [message] = [each["message"] for each in cycles(found) if each["file"] == "a.R"]
    is_undetermined(message, "a.R", "a.R", "b.R")


# ---------- the layers ----------

TWO_LAYERS = """dependency_cycles:
  layers: true
layers:
  - name: one
    pattern: 'pa/**'
  - name: two
    pattern: 'pb/**'
"""


def _of_files_and_of_layers(messages, files=("pa/R/a.R", "pb/R/x.R")):
    [of_files] = [each for each in messages if "between layers" not in each]
    [of_layers] = [each for each in messages if "between layers" in each]
    is_undetermined(of_files, "pa/R/a.R", *files, way_out="")
    is_undetermined(of_layers, "pa/R/a.R", "one", "two", way_out="")


def test_an_old_cycle_of_the_files_and_one_of_the_layers(tmp_path, monkeypatch, capsys):
    cell = CELLS["a listed export"]
    code, found = since(monkeypatch, capsys, project(tmp_path, cell.head, cell.change, TWO_LAYERS))
    assert {each["severity"] for each in cycles(found)} == {"error"} and code == 1, found
    _of_files_and_of_layers([each["message"] for each in cycles(found)])


def test_so_it_is_of_the_staged_files(tmp_path, monkeypatch, capsys):
    cell = CELLS["a listed export"]
    code, out = judged(monkeypatch, capsys, project(tmp_path, cell.head, cell.change, TWO_LAYERS), STAGED)
    assert code == 1, out
    _of_files_and_of_layers(told(out))


@writes
def test_a_write_with_layers_has_one_record_of_both(tmp_path, tool):
    cell = CELLS["a listed export"]
    found = offer(project(tmp_path, cell.head, rules=TWO_LAYERS), tool, cell.written, cell.change[cell.written])
    assert passes(tool, found) and cycles(found) == [] and len(records(found)) == 1, found
    note = records(found)[0]["note"]
    assert all(word in note for word in ("pa/R/a.R", "pb/R/x.R", "one", "two")) and not CLOSES.search(note), note


ACROSS = TWO_LAYERS.replace("pa/**", "one/**").replace("pb/**", "two/**")


def _python_beside(tmp_path, unread):
    """one/a.py imports two.b; an unread R file that nothing sources lies in one of the two layers"""
    return python_project(tmp_path, {"one/a.py": "import two.b\n", "one/d.py": "D = 1\n", "two/b.py": "B = 1\n", "two/c.py": "C = 1\n",
                                     unread: latin(BAD)}, rules=ACROSS, language="[python, r]")


@writes
def test_a_new_cycle_of_layers_by_a_file_of_another_language_is_written_with_the_record(tmp_path, tool):
    """What the rule costs with layers: two/u.R may have given its layer a dependency on every layer (limit (3) of CONFIG.md)"""
    written_with_the_record(_python_beside(tmp_path, "two/u.R"), tool, "two/c.py", "import one.d\n", "two/u.R", "one", "two")


@writes
def test_it_is_refused_by_name_where_the_unread_file_lies_in_the_other_layer(tmp_path, tool):
    found = offer(_python_beside(tmp_path, "one/u.R"), tool, "two/c.py", "import one.d\n")
    assert not passes(tool, found) and records(found) == [], found
    [finding] = cycles(found)
    assert CLOSES.search(finding["message"]) and "two -> one -> two" in finding["message"], finding


def test_the_index_of_the_layers_is_asked_of_scan_results_and_of_no_path(tmp_path, monkeypatch):
    """So the entry of DependencyChecker.package_index in tests/conformance/state_reach_inventory.py (NOT_PATHS) stays true"""
    given, original = [], DependencyChecker.package_index

    def package_index(self, *args, **kwargs):
        given.append((args, kwargs))
        return original(self, *args, **kwargs)
    monkeypatch.setattr(DependencyChecker, "package_index", package_index)
    cell = CELLS["a listed export"]
    offer(project(tmp_path, cell.head, rules=TWO_LAYERS), "check_new_code", cell.written, cell.change[cell.written])
    assert list(inspect.signature(original).parameters) == ["self", "project_map"]
    assert given and all(not kwargs and len(args) == 1 and isinstance(args[0], dict) and "files" in args[0] for args, kwargs in given)


# ---------- a path that is checked alone ----------

IN_LIB = ({"lib/a.R": latin(src("../app/x.R") + BAD), "app/x.R": src("../lib/a.R"), "app/z.R": "z <- 1\n"},
          {"lib/a.R": src("../app/x.R") + BAD})


def test_the_unread_file_outside_the_path(tmp_path, monkeypatch, capsys):
    """The one file that changed lies under lib: app has a line and its record"""
    repo = project(tmp_path, *IN_LIB)
    code, found = since(monkeypatch, capsys, repo, "app")
    assert cycles(found) == [] and code == 0, found
    [note] = {each["note"] for each in records(found)}
    is_undetermined(note, "lib/a.R", "app/x.R", "lib/a.R", way_out="")
    assert note.endswith("; no finding is made of it, since no changed file under app can take one"), note
    code, found = since(monkeypatch, capsys, repo, "lib")
    assert [each["file"] for each in cycles(found)] == ["lib/a.R"] and code == 1, found
    is_undetermined(cycles(found)[0]["message"], "lib/a.R", "app/x.R", "lib/a.R")


@pytest.mark.parametrize("beside", [{"app/x.R": src("../lib/a.R") + "x <- 1\n"}, {"app/z.R": "z <- 2\n"}], ids=["of the cycle", "of none"])
def test_a_changed_file_under_the_path_takes_the_finding(tmp_path, monkeypatch, capsys, beside):
    """A pass of before that is a refusal now, as in the four families (docs/CHANGELOG.md)"""
    code, found = since(monkeypatch, capsys, project(tmp_path, IN_LIB[0], {**IN_LIB[1], **beside}), "app")
    assert [(each["file"], each["severity"]) for each in cycles(found)] == [(rel, "error") for rel in beside] and code == 1, found
    is_undetermined(cycles(found)[0]["message"], "lib/a.R", "app/x.R", "lib/a.R")


EXEMPT = "exemptions:\n  - pattern: 'a.R'\n    reason: why\n    checks: [dependency_cycle]\n"


@both
def test_another_changed_file_takes_the_finding_of_an_exempt_one(tmp_path, monkeypatch, capsys, road):
    """A pass of before that is a refusal now, of a whole commit too: z.R is of no cycle (docs/CHANGELOG.md)"""
    head, repaired = {**OLD_CYCLE, "z.R": "z <- 1\n"}, {"a.R": src("b.R") + BAD}
    beside = project(tmp_path, head, {**repaired, "z.R": "z <- 2\n"}, EXEMPT)
    refused(judged(monkeypatch, capsys, beside, road), "a.R", "a.R", "b.R")
    _, found = since(monkeypatch, capsys, beside)
    assert [(each["file"], each["severity"]) for each in cycles(found)] == [("z.R", "error")], found
    code, out = judged(monkeypatch, capsys, project(tmp_path, head, repaired, EXEMPT, name="alone"), road)
    assert not CLOSES.search(out) and code == 0, out
    [line] = {each.strip() for each in told(out)}
    assert "no finding is made of it, since no changed file can take one" in line, out


@pytest.mark.parametrize("target, due", [("app", 0), ("lib", 1), (".", 1)])
def test_a_cycle_that_is_certainly_new_stands_on_the_file_with_the_new_import(tmp_path, monkeypatch, capsys, target, due):
    """app/a.R may have used lib/z.R before, and did: the import of lib/z.R is the new one"""
    head = {"app/a.R": latin(src("lib/z.R") + BAD), "lib/z.R": "z <- 1\n"}
    change = {"app/a.R": src("lib/z.R") + BAD, "lib/z.R": src("lib/c.R"), "lib/c.R": src("app/a.R")}
    code, found = since(monkeypatch, capsys, project(tmp_path, head, change), target)
    assert len(cycles(found)) == due and code == due, found
    for each in cycles(found):
        assert CLOSES.search(each["message"]) and each["file"].startswith("lib/") and records(found) == [], each
