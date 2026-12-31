"""A commit, and the changes since a revision, compared with an old side that holds a file the scan cannot read (ledger
row N-439). Asked of the OLD side, for each group of the new one: one group of it as it was read holds the group (old: no
word); else one group holds it once every import that the unread files may have had is added (it cannot be determined: an
error, whatever dependency_cycles.severity says; the designer's letter of 2026-12-27, section 1); else it is certainly
new, and the finding stands on, and names a cycle through, an import that the old side cannot have had."""
import json

import pytest

from cycle_commits import git, git_env, run  # noqa: F401  (git_env: a fixture)
from old_side_unread import (BASE, CANNOT, CLOSES, STAGED, commit, cycles, fn, is_new, is_undetermined, judged, no_word,
                             project, refused, since, words)
from unread_changed_files import ROADS, TRANSIENT, exempt, on, step_records, the_scan_refuses_the_mark  # noqa: F401

pytestmark = pytest.mark.usefixtures("git_env")
OLD_SIDE, OLD_SCAN = "old side of the commit-time cycle step", "old side of the cycle step"  # the rules of the two records
both = pytest.mark.parametrize("road", (STAGED, BASE))
A, B = fn("one", "b"), fn("two", "a")
BROKEN = fn("one", "b", broken=True)
OLD = {"a.py": BROKEN, "b.py": B}


# ---------- input 1: a repair ----------

@pytest.mark.parametrize("road", ROADS)
def test_a_repair_of_a_file_of_an_old_cycle_cannot_be_determined(tmp_path, monkeypatch, capsys, road):
    repo = project(tmp_path, {"a.py": A, "b.py": B}, OLD, change={"a.py": A})
    refused(on(road, monkeypatch, capsys, repo), "a.py", "a.py", "b.py")


def test_its_finding_stands_where_that_of_a_cycle_would(tmp_path, monkeypatch, capsys):
    code, found = since(monkeypatch, capsys, project(tmp_path, OLD, change={"a.py": A}))
    assert [(each["file"], each["severity"]) for each in cycles(found)] == [("a.py", "error")] and code == 1
    is_undetermined(cycles(found)[0]["message"], "a.py", "a.py", "b.py")


@pytest.mark.parametrize("road", ROADS)
def test_with_the_old_file_whole_there_is_no_word(tmp_path, monkeypatch, capsys, road):
    repo = project(tmp_path, {"a.py": A, "b.py": B}, change={"a.py": A + "# a comment\n"})
    code, out = on(road, monkeypatch, capsys, repo)
    assert no_word(out) and code == 0, out


# ---------- input 4: the unread file is not in the new cycle ----------

THROUGH_U = {"a.py": fn("one", "b"), "b.py": fn("two", "u"), "u.py": fn("three", "a", broken=True)}
FORMS = {"left alone": {"b.py": fn("two", "u", "a")}, "deleted": {"b.py": fn("two", "a"), "u.py": None},
         "repaired without its import": {"b.py": fn("two", "u", "a"), "u.py": fn("three")}}


@both
@pytest.mark.parametrize("form", FORMS)
def test_the_unread_file_need_not_lie_in_the_new_cycle(tmp_path, monkeypatch, capsys, form, road):
    refused(judged(monkeypatch, capsys, project(tmp_path, THROUGH_U, change=FORMS[form]), road), "u.py", "a.py", "b.py")


# ---------- input 5 (case E) and case D: the cycle named, and its place ----------

CASE_E = ({"a.py": BROKEN, "b.py": B, "c.py": fn("three")},
          {"a.py": A, "b.py": fn("two", "a", "c"), "c.py": fn("three", "b")})
CASE_D = ({"a.py": BROKEN, "b.py": fn("two")}, {"a.py": A, "b.py": B})


def test_a_new_cycle_beside_an_old_one_names_the_new_one(tmp_path, monkeypatch, capsys):
    code, found = since(monkeypatch, capsys, project(tmp_path, CASE_E[0], change=CASE_E[1]))
    assert len(cycles(found)) == 1 and code == 1
    is_new(cycles(found)[0], "b.py", 2, "b.py", "c.py")


def test_a_new_import_of_a_file_that_was_read_is_the_one_named(tmp_path, monkeypatch, capsys):
    code, found = since(monkeypatch, capsys, project(tmp_path, CASE_D[0], change=CASE_D[1]))
    assert len(cycles(found)) == 1 and code == 1
    is_new(cycles(found)[0], "b.py", 1, "b.py", "a.py")


APART = {"E": ({"app/a.py": fn("one", "lib.b", broken=True), "lib/b.py": fn("two", "app.a"), "lib/c.py": fn("three")},
               {"app/a.py": fn("one", "lib.b"), "lib/b.py": fn("two", "app.a", "lib.c"), "lib/c.py": fn("three", "lib.b")},
               (2, "lib/b.py", "lib/c.py")),
         "D": ({"app/a.py": fn("one", "lib.b", broken=True), "lib/b.py": fn("two")},
               {"app/a.py": fn("one", "lib.b"), "lib/b.py": fn("two", "app.a")}, (1, "lib/b.py", "app/a.py"))}


@pytest.mark.parametrize("target, due", [("app", 0), ("lib", 1), (".", 1)])
@pytest.mark.parametrize("case", APART)
@pytest.mark.parametrize("old", ["unread", "whole"])
def test_the_finding_stands_where_the_new_import_is(tmp_path, monkeypatch, capsys, old, case, target, due):
    """As it does where the old file could be read (whole)"""
    head, change, (line, *circle) = APART[case]
    if old == "whole":
        head = {**head, "app/a.py": fn("one", "lib.b")}
    code, found = since(monkeypatch, capsys, project(tmp_path, head, change=change), target)
    assert len(cycles(found)) == due and code == due, found["violations"]
    for each in cycles(found):
        is_new(each, "lib/b.py", line, *circle)


# ---------- cases C, F, G, H, I, J ----------

def test_a_cycle_with_a_file_that_was_not_there_is_new(tmp_path, monkeypatch, capsys):
    """Case C"""
    repo = project(tmp_path, {"a.py": fn("one", broken=True)}, change={"a.py": fn("one", "c"), "c.py": fn("three", "a")})
    code, found = since(monkeypatch, capsys, repo)
    assert len(cycles(found)) == 1 and code == 1
    is_new(cycles(found)[0], "a.py", 1, "a.py", "c.py")


def test_an_import_whose_name_the_old_text_does_not_hold_is_new(tmp_path, monkeypatch, capsys):
    """Case F"""
    old = fn("one", broken=True)
    assert "b" not in words(old)
    code, found = since(monkeypatch, capsys, project(tmp_path, {"a.py": old, "b.py": B}, change={"a.py": A}))
    assert len(cycles(found)) == 1 and code == 1
    is_new(cycles(found)[0], "a.py", 1, "a.py", "b.py")


def _through_legacy(tmp_path, old):
    head = {"legacy.py": old, "a.py": fn("one", "legacy", "b"), "b.py": fn("two", "legacy")}
    return project(tmp_path, head, change={"b.py": fn("two", "legacy", "a")})


def test_an_unread_file_that_names_neither_leaves_the_cycle_new(tmp_path, monkeypatch, capsys):
    """Case G"""
    old = fn("old", broken=True)
    assert not words(old) & {"a", "b"}
    code, found = since(monkeypatch, capsys, _through_legacy(tmp_path, old))
    assert len(cycles(found)) == 1 and code == 1
    is_new(cycles(found)[0], "b.py", 2, "b.py", "a.py")


@both
def test_an_unread_file_that_names_one_of_them_leaves_it_undetermined(tmp_path, monkeypatch, capsys, road):
    """Case G, with the word in the old text"""
    repo = _through_legacy(tmp_path, fn("old", broken=True, more="a = 1\n"))
    refused(judged(monkeypatch, capsys, repo, road), "legacy.py", "a.py", "b.py")


BESIDE = {"b.py": fn("two", "c", "a"), "c.py": fn("three", "b")}


@both
def test_an_old_group_that_the_repair_joins_is_undetermined_where_the_text_names_it(tmp_path, monkeypatch, capsys, road):
    """Case H, first half"""
    refused(judged(monkeypatch, capsys, project(tmp_path, {**BESIDE, "a.py": BROKEN}, change={"a.py": A}), road),
            "a.py", "a.py", "b.py", "c.py")


def test_and_new_where_it_does_not(tmp_path, monkeypatch, capsys):
    """Case H, second half"""
    old = fn("one", broken=True)
    assert not words(old) & {"b", "c"}
    code, found = since(monkeypatch, capsys, project(tmp_path, {**BESIDE, "a.py": old}, change={"a.py": A}))
    assert len(cycles(found)) == 1 and code == 1
    is_new(cycles(found)[0], "a.py", 1, "a.py", "b.py")


Z = {"z.py": fn("nine", broken=True)}


def test_an_unread_file_that_nothing_reaches_leaves_the_cycle_new(tmp_path, monkeypatch, capsys):
    """Case I"""
    repo = project(tmp_path, {**Z, "a.py": A, "b.py": fn("two")}, change={"b.py": B})
    code, found = since(monkeypatch, capsys, repo)
    assert len(cycles(found)) == 1 and code == 1
    is_new(cycles(found)[0], "b.py", 1, "b.py", "a.py")


@both
def test_an_old_cycle_that_was_read_has_no_word(tmp_path, monkeypatch, capsys, road):
    """Case J"""
    head = {**Z, "a.py": A, "b.py": fn("two", "c"), "c.py": fn("three", "a")}
    code, out = judged(monkeypatch, capsys, project(tmp_path, head, change={"b.py": fn("two", "c", "a")}), road)
    assert no_word(out) and code == 0, out


# ---------- a new cycle in two commits ----------

TWO_STEPS = {"a.py": fn("one", "c", broken=True)}


@both
def test_open_n293_the_first_of_two_commits_passes_with_no_word(tmp_path, monkeypatch, capsys, road):
    """OPEN, NOT RIGHT: N-293. The file that the commit adds closes a cycle with the unread a.py, and nothing says so"""
    code, out = judged(monkeypatch, capsys, project(tmp_path, TWO_STEPS, change={"c.py": fn("three", "a")}), road)
    assert no_word(out) and code == 0, out


@both
def test_the_second_of_the_two_commits_is_refused(tmp_path, monkeypatch, capsys, road):
    repo = project(tmp_path, TWO_STEPS, {"c.py": fn("three", "a")}, change={"a.py": fn("one", "c")})
    refused(judged(monkeypatch, capsys, repo, road), "a.py", "a.py", "c.py")


# ---------- both outcomes in one change ----------

PAIRS = ({**OLD, "x.py": fn("ten", "y"), "y.py": fn("eleven")}, {"a.py": A, "y.py": fn("eleven", "x")})


@pytest.mark.parametrize("rules, level", [("", "error"), ("dependency_cycles:\n  severity: warning\n", "warning")])
def test_each_group_has_its_own_answer(tmp_path, monkeypatch, capsys, rules, level):
    code, found = since(monkeypatch, capsys, project(tmp_path, PAIRS[0], change=PAIRS[1], rules=rules))
    said = {each["file"]: each for each in cycles(found)}
    assert set(said) == {"a.py", "y.py"} and len(cycles(found)) == 2 and code == 1, found["violations"]
    is_new(said["y.py"], "y.py", 1, "y.py", "x.py", level=level)
    is_undetermined(said["a.py"]["message"], "a.py", "a.py", "b.py")
    assert said["a.py"]["severity"] == "error"


# ---------- the level, and the way out ----------

LEVELS = {f"{level}, {where}": (level, text) for level in ("warning", "info") for where, text in (
    ("the shared rules", f"dependency_cycles:\n  severity: {level}\n"),
    ("the family's rules", f"languages:\n  python:\n    dependency_cycles:\n      severity: {level}\n"))}


@pytest.mark.parametrize("rules", LEVELS)
def test_the_level_of_what_cannot_be_determined_is_error(tmp_path, monkeypatch, capsys, rules):
    code, found = since(monkeypatch, capsys, project(tmp_path, OLD, change={"a.py": A}, rules=LEVELS[rules][1]))
    assert [(each["file"], each["severity"]) for each in cycles(found)] == [("a.py", "error")] and code == 1
    is_undetermined(cycles(found)[0]["message"], "a.py", "a.py", "b.py")


@pytest.mark.parametrize("rules", LEVELS)
def test_a_cycle_that_is_new_keeps_the_level_of_the_project(tmp_path, monkeypatch, capsys, rules):
    level, text = LEVELS[rules]
    repo = project(tmp_path, {"a.py": fn("one", broken=True)}, rules=text,
                   change={"a.py": fn("one", "c"), "c.py": fn("three", "a")})
    code, found = since(monkeypatch, capsys, repo)
    assert [(each["file"], each["severity"]) for each in cycles(found)] == [("a.py", level)] and code == 0
    assert CLOSES.search(cycles(found)[0]["message"])


@both
def test_the_way_out_switches_it_off(tmp_path, monkeypatch, capsys, road):
    repo = project(tmp_path, OLD, change={"a.py": A}, rules="dependency_cycles:\n  commits: false\n")
    code, out = judged(monkeypatch, capsys, repo, road)
    assert no_word(out) and code == 0, out


@both
@pytest.mark.usefixtures("the_scan_refuses_the_mark")
def test_a_reading_that_can_succeed_the_next_time_says_so_first(tmp_path, monkeypatch, capsys, road):
    repo = project(tmp_path, {"a.py": A + TRANSIENT, "b.py": B}, change={"a.py": A})
    code, out = judged(monkeypatch, capsys, repo, road)
    refused((code, out), "a.py", "a.py", "b.py")
    said = next(line for line in out.splitlines() if CANNOT in line)
    again = "run the commit again" if road == STAGED else "run the check again"
    assert again in said and said.index(again) < said.index("dependency_cycles.commits"), said


# ---------- when it is said again ----------

def _repaired_and_committed(tmp_path):
    repo = project(tmp_path, OLD, change={"a.py": A})
    commit(repo)
    return repo


@both
def test_after_the_commit_there_is_no_word(tmp_path, monkeypatch, capsys, road):
    repo = _repaired_and_committed(tmp_path)
    (repo / "a.py").write_text(A + "# a comment\n", encoding="utf-8")
    git(repo, "add", "-A")
    code, out = judged(monkeypatch, capsys, repo, road)
    assert no_word(out) and code == 0, out


def test_against_the_older_revision_it_is_said_again(tmp_path, monkeypatch, capsys):
    code, found = since(monkeypatch, capsys, _repaired_and_committed(tmp_path), base="HEAD~1")
    assert [(each["file"], each["severity"]) for each in cycles(found)] == [("a.py", "error")] and code == 1
    message = cycles(found)[0]["message"]
    is_undetermined(message, "a.py", "a.py", "b.py")
    assert "HEAD~1" in message, message


# ---------- a rename that git pairs ----------

@both
def test_a_repaired_file_that_moves_is_asked_under_its_old_name(tmp_path, monkeypatch, capsys, road):
    more = "".join(f"LINE_{number} = {number}\n" for number in range(30))
    repo = project(tmp_path, {"a.py": fn("one", "b", broken=True, more=more), "b.py": B},
                   change={"a.py": None, "d.py": fn("one", "b", more=more), "b.py": fn("two", "d")})
    assert git(repo, "diff", "--cached", "--name-status", "-M", "HEAD").count("R") == 1
    refused(judged(monkeypatch, capsys, repo, road), "a.py", "d.py", "b.py")


# ---------- two unread files ----------

BOTH_UNREAD = {"a.py": BROKEN, "b.py": fn("two", "a", broken=True)}


@both
def test_two_unread_files_repaired_in_one_commit(tmp_path, monkeypatch, capsys, road):
    refused(judged(monkeypatch, capsys, project(tmp_path, BOTH_UNREAD, change={"a.py": A, "b.py": B}), road),
            ("a.py", "b.py"), "a.py", "b.py")


@both
def test_the_first_of_the_two_repaired_alone_has_no_word(tmp_path, monkeypatch, capsys, road):
    """The other file still gives no import, so the new side has no cycle"""
    code, out = judged(monkeypatch, capsys, project(tmp_path, BOTH_UNREAD, change={"a.py": A}), road)
    assert no_word(out) and code == 0, out


@both
def test_the_second_repaired_in_the_next_commit(tmp_path, monkeypatch, capsys, road):
    refused(judged(monkeypatch, capsys, project(tmp_path, BOTH_UNREAD, {"a.py": A}, change={"b.py": B}), road),
            "b.py", "a.py", "b.py")


# ---------- the roads to the old side ----------

@both
def test_an_old_side_read_from_an_extraction(tmp_path, monkeypatch, capsys, road):
    """A .gitignore that the commit changes"""
    repo = project(tmp_path, OLD, change={"a.py": A, ".gitignore": ".headrace/cache/\n*.log\n"})
    refused(judged(monkeypatch, capsys, repo, road), "a.py", "a.py", "b.py")


def test_an_unread_file_that_another_process_scanned(tmp_path, monkeypatch, capsys):
    """u.py is taken from the scan cache that an earlier process wrote"""
    import os
    import subprocess
    import sys
    from pathlib import Path

    import headrace
    repo = project(tmp_path, THROUGH_U)
    for name in ("a.py", "b.py", "u.py"):
        os.utime(repo / name, (1_600_000_000, 1_600_000_000))
    env = dict(os.environ, PYTHONPATH=str(Path(headrace.__file__).resolve().parents[1]))
    subprocess.run([sys.executable, "-m", "headrace", "check", "."], cwd=repo, env=env, capture_output=True, timeout=120)
    assert any((repo / ".headrace" / "cache").rglob("*")), "the first process wrote no cache"
    (repo / "b.py").write_text(FORMS["left alone"]["b.py"], encoding="utf-8")
    git(repo, "add", "-A")
    done = subprocess.run([sys.executable, "-m", "headrace", "check", ".", "--base", "HEAD"], cwd=repo, env=env,
                          capture_output=True, encoding="utf-8", timeout=120)
    refused((done.returncode, done.stdout), "u.py", "a.py", "b.py")


# ---------- the outputs ----------

@pytest.mark.parametrize("form", ["text", "json", "sarif", "markdown"])
def test_every_output_says_it(tmp_path, monkeypatch, capsys, form):
    repo = project(tmp_path, OLD, change={"a.py": A})
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", form)
    assert CANNOT in out and "could not be read as it was" in out and not CLOSES.search(out), out
    assert code == 1, out
    if form == "sarif":
        said = [each for each in json.loads(out)["runs"][0]["results"] if CANNOT in each["message"]["text"]]
        assert [each["level"] for each in said] == ["error"]


# ---------- the files of the group cannot take the finding ----------

IN_LIB = ({"lib/a.py": fn("one", "lib.b", broken=True), "lib/b.py": fn("two", "lib.a"), "app/x.py": fn("ten")},
          {"lib/a.py": fn("one", "lib.b")})
OTHER = {"app/x.py": fn("ten", more="# a comment\n")}


@pytest.mark.parametrize("rules, target", [(exempt("lib/**"), "."), (exempt("lib/**"), "app"), ("", "app")],
                         ids=["exempt, the project", "exempt, app", "outside the path"])
def test_another_changed_file_under_the_path_takes_it(tmp_path, monkeypatch, capsys, rules, target):
    """The designer's order for an absent judge (his F1 (a) of 2026-12-26), applied to the old side of a file"""
    repo = project(tmp_path, IN_LIB[0], change={**IN_LIB[1], **OTHER}, rules=rules)
    code, found = since(monkeypatch, capsys, repo, target)
    assert [(each["file"], each["severity"]) for each in cycles(found)] == [("app/x.py", "error")] and code == 1, found
    is_undetermined(cycles(found)[0]["message"], "lib/a.py", "lib/a.py", "lib/b.py")


def test_so_it_does_at_a_commit(tmp_path, monkeypatch, capsys):
    repo = project(tmp_path, IN_LIB[0], change={**IN_LIB[1], **OTHER}, rules=exempt("lib/**"))
    refused(judged(monkeypatch, capsys, repo, STAGED), "lib/a.py", "lib/a.py", "lib/b.py")


@pytest.mark.parametrize("rules, target", [(exempt("lib/**"), "."), (exempt("lib/**"), "app"), ("", "app")],
                         ids=["exempt, the project", "exempt, app", "outside the path"])
def test_where_no_changed_file_can_there_is_a_line_and_a_record(tmp_path, monkeypatch, capsys, rules, target):
    code, found = since(monkeypatch, capsys, project(tmp_path, IN_LIB[0], change=IN_LIB[1], rules=rules), target)
    assert cycles(found) == [] and code == 0, found
    said = {each["note"] for each in found["skips"] if CANNOT in each["note"]}
    assert len(said) == 1, found["skips"]
    is_undetermined(said.pop(), "lib/a.py", "lib/a.py", "lib/b.py", way_out="")


def test_so_there_is_at_a_commit(tmp_path, monkeypatch, capsys):
    repo = project(tmp_path, IN_LIB[0], change=IN_LIB[1], rules=exempt("lib/**"))
    code, out = judged(monkeypatch, capsys, repo, STAGED)
    assert CANNOT in out and not CLOSES.search(out) and code == 0, out


@both
def test_a_family_whose_commits_are_not_checked_has_no_word(tmp_path, monkeypatch, capsys, road):
    """commits: false is the way out itself, though a changed file of another family is checked"""
    repo = project(tmp_path, {**OLD, "x.js": "export const x = 1;\n"}, language="[python, javascript]",
                   change={"a.py": A, "x.js": "export const x = 2;\n"},
                   rules="languages:\n  python:\n    dependency_cycles:\n      commits: false\n")
    code, out = judged(monkeypatch, capsys, repo, road)
    assert no_word(out) and code == 0, out


def test_the_line_of_a_changed_file_unread_on_both_sides_stands_beside_it(tmp_path, monkeypatch, capsys):
    """lib/u.py is unread before and after: its new content has a line of its own, and the record of the group that
    cannot be determined does not count as that line"""
    head = {"lib/a.py": fn("one", "lib.b"), "lib/b.py": fn("two", "lib.u"), "app/x.py": fn("ten"),
            "lib/u.py": fn("three", "lib.a", broken=True)}
    repo = project(tmp_path, head, change={"lib/b.py": fn("two", "lib.u", "lib.a"),
                                           "lib/u.py": fn("three", "lib.a", broken=True, more="# a comment\n")})
    code, found = since(monkeypatch, capsys, repo, "app")
    assert cycles(found) == [] and code == 0, found
    notes = {each["note"] for each in found["skips"]}
    assert sum("did not run for lib/u.py" in note for note in notes) == 1 and step_records(found), notes
    said = [note for note in notes if CANNOT in note]
    assert len(said) == 1, notes
    is_undetermined(said[0], "lib/u.py", "lib/a.py", "lib/b.py", way_out="")


# ---------- the order in which the changed files under the path are asked (the lead's answers on part one, section 3) ----------

NOTE = "# a comment\n"


def _stands_on(monkeypatch, capsys, repo, target, file, unread, *files):
    code, found = since(monkeypatch, capsys, repo, target)
    assert [(each["file"], each["severity"]) for each in cycles(found)] == [(file, "error")] and code == 1, found
    is_undetermined(cycles(found)[0]["message"], unread, *files)


def test_first_it_stands_on_the_unread_file_that_the_sentence_names(tmp_path, monkeypatch, capsys):
    """The two files of the group are exempt; lib/u.py is not in it. The designer's F1 (a): the unread file first"""
    head = {"lib/a.py": fn("one", "lib.b"), "lib/b.py": fn("two", "lib.u"), "lib/u.py": fn("three", "lib.a", broken=True),
            "app/x.py": fn("ten")}
    repo = project(tmp_path, head, rules=exempt("lib/a.py", "lib/b.py"),
                   change={"lib/b.py": fn("two", "lib.u", "lib.a"), "lib/u.py": fn("three"), "app/x.py": fn("ten", more=NOTE)})
    _stands_on(monkeypatch, capsys, repo, ".", "lib/u.py", "lib/u.py", "lib/a.py", "lib/b.py")


def test_so_it_does_under_its_new_name(tmp_path, monkeypatch, capsys):
    more = "".join(f"LINE_{number} = {number}\n" for number in range(30))
    head = {"lib/a.py": fn("one", "lib.b"), "lib/b.py": fn("two", "lib.u"), "app/x.py": fn("ten"),
            "lib/u.py": fn("three", "lib.a", broken=True, more=more)}
    repo = project(tmp_path, head, rules=exempt("lib/a.py", "lib/b.py"),
                   change={"lib/b.py": fn("two", "lib.v", "lib.a"), "lib/u.py": None, "lib/v.py": fn("three", more=more),
                           "app/x.py": fn("ten", more=NOTE)})
    assert git(repo, "diff", "--cached", "--name-status", "-M", "HEAD").count("R") == 1
    _stands_on(monkeypatch, capsys, repo, ".", "lib/v.py", "lib/u.py", "lib/a.py", "lib/b.py")


def test_then_on_a_changed_file_of_the_group(tmp_path, monkeypatch, capsys):
    """By main's rule it stands on lib/a.py, outside the path; app/aa.py comes first in path order and is not in the group"""
    head = {"lib/a.py": fn("one", "app.m", broken=True), "app/m.py": fn("two", "lib.a"), "app/aa.py": fn("ten")}
    repo = project(tmp_path, head, change={"lib/a.py": fn("one", "app.m"), "app/m.py": fn("two", "lib.a", more=NOTE),
                                           "app/aa.py": fn("ten", more=NOTE)})
    _stands_on(monkeypatch, capsys, repo, "app", "app/m.py", "lib/a.py", "lib/a.py", "app/m.py")


def test_then_on_the_first_of_the_others(tmp_path, monkeypatch, capsys):
    repo = project(tmp_path, {**IN_LIB[0], "app/w.py": fn("nine")}, rules=exempt("lib/**"),
                   change={**IN_LIB[1], **OTHER, "app/w.py": fn("nine", more=NOTE)})
    _stands_on(monkeypatch, capsys, repo, "app", "app/w.py", "lib/a.py", "lib/a.py", "lib/b.py")


# ---------- imports of other files that an unread one may have moved, and those across two families ----------

GTEST = "#pragma once\n#include <gtest/gtest.h>\nstruct Helper"
CMAKE = {"CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\nproject(demo)\n"}


def _a_header_that_is_test_code(tmp_path, bad):
    """Code that is no test passes over a/util.hpp, since it includes a test framework; unread, that is not known"""
    head = {**CMAKE, "a/util.hpp": GTEST.encode() + bad + b" {};\n", "b/util.hpp": '#pragma once\n#include "x.hpp"\n',
            "app/x.hpp": '#pragma once\n#include "util.hpp"\n'}
    return project(tmp_path, head, change={"a/util.hpp": GTEST + " {};\n// a comment\n"}, language="cpp")


def _two_families(tmp_path, bad):
    """A JavaScript import of an exact file name reaches a file of another family"""
    head = {"src/a.js": b"import './b.php';\nexport const one" + bad + b" = 1;\n", "src/b.php": "<?php\ninclude './a.js';\n"}
    return project(tmp_path, head, change={"src/a.js": "import './b.php';\nexport const one = 1;\n// a comment\n"},
                   language="[javascript, php]")


MOVED = {"C++": (_a_header_that_is_test_code, "a/util.hpp", ("app/x.hpp", "b/util.hpp")),
         "JavaScript and PHP": (_two_families, "src/a.js", ("src/a.js", "src/b.php"))}


@both
@pytest.mark.parametrize("case", MOVED)
def test_an_import_that_the_unread_file_alone_does_not_make(tmp_path, monkeypatch, capsys, case, road):
    made, unread, files = MOVED[case]
    refused(judged(monkeypatch, capsys, made(tmp_path, b"\xff"), road), unread, *files)


@pytest.mark.parametrize("case", MOVED)
def test_and_with_it_whole_there_is_no_word(tmp_path, monkeypatch, capsys, case):
    code, out = judged(monkeypatch, capsys, MOVED[case][0](tmp_path, b""), STAGED)
    assert no_word(out) and code == 0, out


# ---------- the record at a commit ----------

def _the_record(monkeypatch, capsys, repo, target="."):
    code, found = since(monkeypatch, capsys, repo, target)
    said = [each for each in found["skips"] if CANNOT in each["note"]]
    assert code == 0 and cycles(found) == [] and len({each["note"] for each in said}) == 1, found
    return said[0]


def test_the_record_holds_every_file_that_the_sentence_names_in_part(tmp_path, monkeypatch, capsys):
    """A ring of nine files, of which the sentence shows the first; it stands on files that are exempt from this check"""
    names = [f"a_long_name_{number}" for number in range(9)]
    ring = {f"lib/{name}.py": fn(name, f"lib.{names[(number + 1) % 9]}") for number, name in enumerate(names)}
    first = f"lib/{names[0]}.py"
    repo = project(tmp_path, {**ring, first: fn(names[0], f"lib.{names[1]}", broken=True)}, change={first: ring[first]},
                   rules=exempt("lib/**"))
    record = _the_record(monkeypatch, capsys, repo)
    assert (record["cause"], record["rule"], record["checks"]) == ("error", OLD_SIDE, ["dependency_cycle"])
    assert record["files"] == sorted(ring) and names[8] not in record["note"]
    assert record["note"].endswith("; no finding is made of it, since no changed file can take one"), record["note"]


def test_the_record_names_the_path_checked(tmp_path, monkeypatch, capsys):
    record = _the_record(monkeypatch, capsys, project(tmp_path, IN_LIB[0], change=IN_LIB[1]), "app")
    assert record["note"].endswith("; no finding is made of it, since no changed file under app can take one"), record["note"]


@pytest.mark.parametrize("target", ["lib/a.py", "app/x.py"], ids=["changed and exempt", "not changed"])
def test_the_record_names_the_one_file_checked(tmp_path, monkeypatch, capsys, target):
    """No file lies "under" a file, and one that did not change could take a finding if it had: the sentence is true of both"""
    record = _the_record(monkeypatch, capsys, project(tmp_path, IN_LIB[0], change=IN_LIB[1], rules=exempt("lib/**")), target)
    assert record["note"].endswith(f"; no finding is made of it, since {target} is no changed file that can take one"), record["note"]


def test_an_exemption_covers_none_of_the_records_that_are_no_cut():
    """What exempt_cut answers for a file exempt from the cycle check: the records of a commit pass it, and that of an entry
    of import_roots or installed_names, which speaks for many files (row C07-5; the lead's word of 2026-12-29)"""
    from headrace.config_exemptions import exempt_cut
    from headrace.result_notes import COMMIT_STEP, STATED_RULES, Cut
    covered = {rule: exempt_cut({"dependency_cycle": "a reason"}, Cut("error", rule, "words", checks=("dependency_cycle",)))
               for rule in (COMMIT_STEP, OLD_SIDE, OLD_SCAN, "scan entry", *STATED_RULES)}
    assert covered == {COMMIT_STEP: False, OLD_SIDE: False, OLD_SCAN: True, "scan entry": True,
                       "import_roots": False, "installed_names": False}


# ---------- the sentences, whole ----------

SYNTAX = "SyntaxError: "
OLD_AT_A_COMMIT = ("; if the circular dependency is old, commit once with dependency_cycles.commits: false, else break the "
                   "circular dependency")


def test_the_sentence_of_a_commit(tmp_path, monkeypatch, capsys):
    _, out = judged(monkeypatch, capsys, project(tmp_path, OLD, change={"a.py": A}), STAGED)
    said = next(line for line in out.splitlines() if CANNOT in line)
    assert said.strip().startswith("- it cannot be determined whether a.py, b.py already depended on each other in a circular "
                                   f"dependency before this commit: a.py could not be read as it was in HEAD ({SYNTAX}"), said
    assert ")" + OLD_AT_A_COMMIT in said, said


def test_the_sentence_of_the_changes_since_a_revision(tmp_path, monkeypatch, capsys):
    found = cycles(since(monkeypatch, capsys, project(tmp_path, OLD, change={"a.py": A}))[1])[0]
    assert found["message"].startswith(
        "it cannot be determined whether a.py, b.py already depended on each other in a circular dependency before the changes "
        f"since HEAD: a.py could not be read as it was in HEAD ({SYNTAX}"), found
    assert found["message"].endswith(
        "); if the circular dependency is old, compare with a revision in which the file can be read, or set "
        "dependency_cycles.commits: false for as long as HEAD holds it, else break the circular dependency"), found
    assert found["suggestion"] == (
        "a circular dependency that the revision compared with already has is no finding once its files can be read there; "
        "switch the check of commits off with dependency_cycles.commits: false for as long as the message says, or break the "
        "circular dependency (explain_violation dependency_cycle)")


def test_the_sentence_of_several_unread_files(tmp_path, monkeypatch, capsys):
    message = cycles(since(monkeypatch, capsys, project(tmp_path, BOTH_UNREAD, change={"a.py": A, "b.py": B}))[1])[0]["message"]
    assert f": a.py, b.py could not be read as they were in HEAD (the first: {SYNTAX}" in message, message
    assert ("compare with a revision in which the files can be read, or set dependency_cycles.commits: false for as long as HEAD "
            "holds them, else") in message, message


# ---------- the result made for the record alone, and the line of the finding ----------

UNREAD_FIRST = {"lib/b.py": fn("two", "lib.c"), "lib/c.py": fn("three", "lib.a"), "lib/a.py": fn("one", "lib.b", broken=True), "app/x.py": fn("ten")}


@pytest.mark.parametrize("change", [
    {"lib/a.py": None, "lib/c.py": fn("three", "lib.b")},
    {"lib/a.py": None, "lib/z.py": fn("one", "lib.b"), "lib/c.py": fn("three", "lib.z")}], ids=["deleted", "renamed"])
def test_the_result_for_the_record_stands_on_a_file_of_the_new_side(tmp_path, monkeypatch, capsys, change):
    """lib/a.py comes first among the files of the record, and is there no more"""
    repo = project(tmp_path, UNREAD_FIRST, change=change)
    code, found = since(monkeypatch, capsys, repo, "app")
    held = [each for each in found["files"] if any(CANNOT in record["note"] for record in each["skips"])]
    assert [each["file"] for each in held] == ["lib/b.py"] and code == 0, found
    record = next(record for record in held[0]["skips"] if CANNOT in record["note"])
    assert record["files"][0] == "lib/a.py" and not (repo / "lib/a.py").exists()


def _placed_lines(repo, road):
    """[(file, line, message)] of the findings of a commit, by the function that both commands ask"""
    from headrace import Headrace
    from headrace.cli_cycles import base_findings, commit_findings, place_unread
    guard = Headrace(str(repo))
    found = commit_findings(guard, repo, True) if road == STAGED else base_findings(
        guard, repo, "HEAD", git(repo, "rev-parse", "HEAD").strip())
    place_unread(guard, found)
    return [(each.file, each.line, each.message) for held in found.values() for each in held]


@both
def test_the_finding_has_the_line_that_a_new_cycle_would_have_there_and_none_elsewhere(tmp_path, road):
    """On the file of main's rule: the import there that the old side as it was read lacks, be it old or new"""
    [(file, line, message)] = _placed_lines(project(tmp_path, OLD, change={"a.py": "# a comment\n" + A}), road)
    assert (file, line) == ("a.py", 2) and CANNOT in message
    repo = project(tmp_path, IN_LIB[0], change={**IN_LIB[1], **OTHER}, rules=exempt("lib/**"), name="elsewhere")
    [(file, line, message)] = _placed_lines(repo, road)
    assert (file, line) == ("app/x.py", 0) and CANNOT in message
