"""The last commit, or the revision of check --base, holds a whole merge conflict (ledger row N-459, step 5; the designer's
letter of 2026-12-28, section 3, "d, split"): outside Python the scan reads the imports of both sides, so both count as old, and
the resolution can close a cycle that no whole commit held. A cycle through the marked file that main holds for old has one line
and one record at pre-commit and in the hook, and is refused at check --base; one that main refuses stays refused, as one of
which it cannot be determined whether it is new. A cycle with no such file is judged as ever. Before a write:
tests/test_old_side_conflict_write.py. The inputs have the numbers of the row's table (conflict_texts.case)."""
import contextlib
import json
import os
import random
import subprocess
from pathlib import Path

import pytest

import headrace
from conflict_texts import CPP, JAVASCRIPT, LANGUAGES, case, closing, conflict, middle, opening
from cycle_commits import git, git_env, run  # noqa: F401  (git_env: a fixture)
from headrace import Headrace, cli_cycles
from headrace.cli_cycles import base_findings, commit_findings, place_unread
from headrace.cli_git_revision import Change, Diff
from headrace.hooks import GitHooks
from headrace.source_decoding import whole_conflict
from old_side_unread import BASE, CANNOT, CLOSES, COUNTED, STAGED, commit, cycles, judged, no_word, project, put, refused, since
from test_new_cycle_oracle import named_cycle
from test_old_side_conflict_write import GAP, HALF_COMMENTED
from test_old_side_unread_layers import IN_DOUBT, INTO, NOT_UTF_8, RULES, _bad
from unread_changed_files import exempt

pytestmark = pytest.mark.usefixtures("git_env")
both = pytest.mark.parametrize("road", (STAGED, BASE))
JS, js = "javascript", JAVASCRIPT.file
FOUR = (JS, "typescript", "go", "cpp")
AT_ERROR = "dependency_cycles:\n  severity: error\n"
# a, in conflict round its imports, b (ours) and c (theirs); both import a, so that the three are one group as they are read
MARKED = JAVASCRIPT.round_imports(["b"], ["c"])
ONE_GROUP = {**JAVASCRIPT.beside(b=["a"], c=["a"], d=[], e=[]), "src/a.js": MARKED, "README.md": "one\n"}


def _over(tmp_path, language, number, rules="", more=None):
    """An input over committed marks: HEAD holds the file in conflict, and its resolution is staged"""
    files, rel, text, _, _ = case(language, number)
    return project(tmp_path, {**files, **(more or {})}, change={rel: text}, rules=rules, language=LANGUAGES[language].language)


def _silent(outcome):
    code, out = outcome
    assert no_word(out) and code == 0, out


def _named(outcome, *circle):
    """Refused for one cycle that is certainly new, by its name"""
    code, out = outcome
    told = [line for line in out.splitlines() if CLOSES.search(line)]
    assert len(told) == 1 and " -> ".join(circle + circle[:1]) in told[0] and code == 1, out
    return out


# ---------- pins: what does not change ----------

def test_the_merge_commit_with_the_marks_in_comments_is_compared_with_the_last_commit(tmp_path, monkeypatch, capsys):
    """Input 8 (1, 6 and 7 stand in tests/test_old_side_conflict_write.py): "At the merge commit nothing changes under (d)" """
    _, rel, text, _, _ = case(JS, "8")
    repo = project(tmp_path, JAVASCRIPT.beside(a=["b"], b=["a"], c=["a"]), change={rel: text}, language=JS)
    _named(judged(monkeypatch, capsys, repo, STAGED), "src/a.js", "src/c.js")


TWO_MORE = {**JAVASCRIPT.beside(b=["a"], x=["a"], y=["a"]), "src/a.js": JAVASCRIPT.round_body("b")}
EACH_OTHER = {"src/x.js": js("x", "a", "y"), "src/y.js": js("y", "a", "x")}


@both
def test_a_new_cycle_of_two_files_that_reach_the_marked_one_is_named(tmp_path, monkeypatch, capsys, road):
    out = _named(judged(monkeypatch, capsys, project(tmp_path, TWO_MORE, change=EACH_OTHER, language=JS), road), "src/x.js", "src/y.js")
    assert CANNOT + "src/x.js" not in out, out  # nothing of it is left open


@both
def test_a_new_cycle_beside_an_old_one_with_the_marked_file_is_named(tmp_path, monkeypatch, capsys, road):
    """The new group holds the marked file; no text of it can have given y an import"""
    files = {**JAVASCRIPT.beside(x=["a"], y=[]), "src/a.js": JAVASCRIPT.round_body("x")}
    repo = project(tmp_path, files, change={"src/x.js": js("x", "a", "y"), "src/y.js": js("y", "x")}, language=JS)
    assert CANNOT not in _named(judged(monkeypatch, capsys, repo, road), "src/x.js", "src/y.js")


@both
@pytest.mark.parametrize("number", ["2", "2t"])
@pytest.mark.parametrize("language", FOUR)
def test_a_new_import_of_a_marked_neighbour_is_named(tmp_path, monkeypatch, capsys, language, number, road):
    place = LANGUAGES[language].place
    _named(judged(monkeypatch, capsys, _over(tmp_path, language, number), road), place("a"), place("b"))


@both
@pytest.mark.parametrize("language, number, named", [
    ("java 14", "1", False), ("java 14", "3", True), ("java 14", "4", False),
    ("java 15", "1", False), ("java 15", "3", True), ("java 15", "4", True)])
def test_open_n476_java_is_compared_as_ever(tmp_path, monkeypatch, capsys, language, number, named, road):
    """OPEN: N-476. The families of which it is not settled what an unread file may have imported keep main's answers"""
    code, out = judged(monkeypatch, capsys, _over(tmp_path, language, number, AT_ERROR), road)
    assert bool(CLOSES.search(out)) is named and CANNOT not in out and code == int(named), out


@both
@pytest.mark.parametrize("key", ["commits", "enabled"])
def test_switched_off_it_has_no_word(tmp_path, monkeypatch, capsys, key, road):
    _silent(judged(monkeypatch, capsys, _over(tmp_path, JS, "1", f"dependency_cycles:\n  {key}: false\n"), road))


@both
@pytest.mark.parametrize("number", ["3", "5"])
def test_a_python_import_that_the_marked_text_does_not_name_is_named(tmp_path, monkeypatch, capsys, number, road):
    code, out = judged(monkeypatch, capsys, _over(tmp_path, "python", number), road)
    assert CLOSES.search(out) and CANNOT not in out and code == 1, out


@both
@pytest.mark.parametrize("number", ["1", "4", "6", "7", "9", "10", "11", "12"])
def test_a_marked_python_file_that_does_not_parse_is_refused_as_unread(tmp_path, monkeypatch, capsys, number, road):
    """The designer's Q1 (b), "because there main refuses", with the reason of the parser"""
    _, _, _, marked, group = case("python", number)
    refused(judged(monkeypatch, capsys, _over(tmp_path, "python", number), road), marked, *group)


@both
def test_open_n293_a_python_neighbour_in_conflict_shows_no_cycle(tmp_path, monkeypatch, capsys, road):
    """OPEN: N-293. Input 2: the marked file is read on neither side"""
    _silent(judged(monkeypatch, capsys, _over(tmp_path, "python", "2"), road))


@both
def test_layers_behind_an_unread_header_get_no_word_from_marks_elsewhere(tmp_path, monkeypatch, capsys, road):
    """The change moves nothing in the graph, so only a cycle of files through the marked file could have a word"""
    head = {**INTO, "two/util.hpp": _bad(IN_DOUBT[0]), "two/free.hpp": "#pragma once\n",
            "other/n.hpp": "#pragma once\n" + conflict("struct N { int a; };\n", "struct N { int b; };\n")}
    repo = project(tmp_path, head, change={"two/free.hpp": "#pragma once\n// a comment\n"}, rules=RULES, language="cpp")
    _silent(judged(monkeypatch, capsys, repo, road))


def test_a_base_without_marks_is_built_once(tmp_path, monkeypatch, capsys):
    from headrace.scan_cache import _ScanCache
    built, original = [], _ScanCache.map_of_infos
    monkeypatch.setattr(_ScanCache, "map_of_infos", lambda self, *args: built.append(1) or original(self, *args))
    repo = project(tmp_path, JAVASCRIPT.beside(a=["b"], b=["a"], c=["a"]), change={"src/a.js": js("a", "c")}, language=JS)
    _named(judged(monkeypatch, capsys, repo, STAGED), "src/a.js", "src/c.js")
    assert len(built) == 1


SHOWN = js("a", "b") + "export const shown = `\n" + conflict("a\n", "b\n") + "`;\n"
NO_WORD = {
    "in no cycle": ({**JAVASCRIPT.beside(b=[], c=[]), "src/a.js": MARKED}, {"src/a.js": js("a", "c")}),
    "deleted": (ONE_GROUP, {"src/a.js": None, "src/d.js": js("d", "e")}),
    "OPEN, a stated limit: marks of ten": ({**ONE_GROUP, "src/a.js": JAVASCRIPT.round_imports(["b"], ["c"], length=10)},
                                           {"src/a.js": js("a", "c")}),
    "shown in a literal": ({**ONE_GROUP, "src/a.js": SHOWN}, {"src/d.js": js("d", "e")}),
}


@both
@pytest.mark.parametrize("name", NO_WORD)
def test_marks_that_leave_nothing_open(tmp_path, monkeypatch, capsys, name, road):
    head, change = NO_WORD[name]
    _silent(judged(monkeypatch, capsys, project(tmp_path, head, change=change, language=JS), road))


@both
@pytest.mark.parametrize("texts", [JAVASCRIPT, CPP], ids=["javascript", "cpp"])
def test_a_cycle_that_the_other_files_held_without_the_marked_one_is_old(tmp_path, monkeypatch, capsys, texts, road):
    """b and c import each other whatever a held"""
    head = {**texts.beside(b=["a", "c"], c=["a", "b"]), texts.place("a"): texts.round_body("b", "c")}
    repo = project(tmp_path, head, change={texts.place("a"): texts.file("a", number=3)}, language=texts.language)
    _silent(judged(monkeypatch, capsys, repo, road))


@pytest.mark.parametrize("tracked", [True, False], ids=["changed on the disk", "not tracked"])
def test_a_build_file_of_the_disk_alone_is_no_change_of_the_commit(tmp_path, monkeypatch, capsys, tracked):
    head = {**ONE_GROUP, **({"package.json": "{}\n"} if tracked else {})}
    repo = put(project(tmp_path, head, change={"README.md": "two\n"}, language=JS), {"package.json": '{"name": "x"}\n'})
    _silent(judged(monkeypatch, capsys, repo, STAGED))


@both
def test_open_a_cycle_of_layers_by_the_marked_imports_is_judged_as_ever(tmp_path, monkeypatch, capsys, road):
    """OPEN: the layers go to the designer first. The files form no cycle"""
    head = {"one/a.js": conflict("import { y } from '../two/y.js';\n", "import { z } from '../two/z.js';\n") + "export const a = 1;\n",
            "two/y.js": "export const y = 1;\n", "two/z.js": "export const z = 1;\n", "one/q.js": "export const q = 1;\n",
            "two/w.js": "import { q } from '../one/q.js';\nexport const w = q;\n"}
    change = {"one/a.js": "import { z } from '../two/z.js';\nexport const a = 1;\n"}
    _silent(judged(monkeypatch, capsys, project(tmp_path, head, change=change, rules=RULES, language=JS), road))


# ---------- the split: a line at a commit, a refusal at check --base ----------

THIS, SINCE = "this commit", "the changes since HEAD"


def _reason(text, language=JS):
    return "a merge conflict stands in it, lines {} to {}".format(*whole_conflict(text, language))


def _sentence(change, group, marked, reason, where="HEAD"):
    """The whole sentence of a group behind files in conflict, by the names of the base"""
    return (f"it cannot be determined whether {', '.join(sorted(group))} already depended on each other in a circular dependency "
            f"before {change}: what {marked} held before {change} cannot be determined in {where} ({reason})")


def _way_out(state="the file holds no merge conflict", them="it", where="HEAD"):
    return (f"; if the circular dependency is old, compare with a revision in which {state}, or set dependency_cycles.commits: false "
            f"for as long as {where} holds {them}, else break the circular dependency{SOUND}")


# The three ways out of a sound file that is taken for one in conflict (the designer's letter of 2026-12-29, section 4, B4)
SOUND = ("; for a sound file that shows the lines of a merge conflict in its comments, change the comment (which helps once the "
         "revision compared with has the change), leave the file out with scope, or set dependency_cycles.commits: false")


COMMIT_ONCE = ("; if the circular dependency is old, commit once with dependency_cycles.commits: false, else break the circular "
               "dependency")


def _told(out):
    return [line for line in out.splitlines() if CANNOT in line]


def _has_the_line(outcome, sentence):
    """The commit passes, and its output holds the one line, whole, once"""
    code, out = outcome
    assert _told(out) == [f"Skipped: {sentence}{COUNTED}"] and not CLOSES.search(out) and code == 0, out


def _has_the_finding(outcome, sentence, file=None, line=None):
    """The JSON answer of check --base: one finding at error"""
    code, found = outcome
    assert [each["message"] for each in cycles(found)] == [sentence + _way_out()] and code == 1, found
    assert cycles(found)[0]["severity"] == "error", found
    assert file is None or (cycles(found)[0]["file"], cycles(found)[0]["line"]) == (file, line), found


def _splits(monkeypatch, capsys, repo, road, group, marked, reason, target="."):
    if road == STAGED:
        _has_the_line(judged(monkeypatch, capsys, repo, STAGED), _sentence(THIS, group, marked, reason))
    else:
        _has_the_finding(since(monkeypatch, capsys, repo, target), _sentence(SINCE, group, marked, reason))


def _input_splits(tmp_path, monkeypatch, capsys, language, number, road, **more):
    files, _, _, marked, group = case(language, number)
    _splits(monkeypatch, capsys, _over(tmp_path, language, number, **more), road, group, marked,
            _reason(files[marked], LANGUAGES[language].language))


@both
@pytest.mark.parametrize("language, number", [
    *((language, number) for language in FOUR for number in ("4", "6", "8", "9", "11")), ("python", "8"),
    *(("go", number) for number in ("1", "7", "12")), *(("cpp", number) for number in ("1", "7", "10", "12"))])
def test_a_resolution_over_committed_marks(tmp_path, monkeypatch, capsys, language, number, road):
    _input_splits(tmp_path, monkeypatch, capsys, language, number, road)


def _findings(repo, road):
    """Every finding of a cycle on a road, [(file, line, severity, message)], as the commands place them"""
    guard = Headrace(str(repo))
    found = commit_findings(guard, repo, True) if road == STAGED else base_findings(
        guard, repo, "HEAD", git(repo, "rev-parse", "HEAD").strip())
    place_unread(guard, found)
    return [(each.file, each.line, each.severity, each.message) for own in found.values() for each in own]


def _still_refused(monkeypatch, capsys, repo, road, group, marked, reason, place, more=()):
    """Refused as undetermined, on main's file and line; more: the findings beside it"""
    sentence = _sentence(THIS if road == STAGED else SINCE, group, marked, reason) + (COMMIT_ONCE if road == STAGED else _way_out())
    found = _findings(repo, road)
    assert [each for each in found if CANNOT in each[3]] == [(*place, "error", sentence)] and len(found) == 1 + len(more), found
    named = [each for each in found if CANNOT not in each[3]]
    assert all(each[:3] == (*its[:2], "error") and its[2] in each[3] for each, its in zip(named, more)), found
    code, out = judged(monkeypatch, capsys, repo, road)
    assert len(_told(out)) == 1 and sentence in _told(out)[0] and COUNTED not in out and code == 1, out
    assert len([line for line in out.splitlines() if CLOSES.search(line)]) == len(more), out


@both
@pytest.mark.parametrize("number, target", [("3", "c"), ("5", "b")])
@pytest.mark.parametrize("language", FOUR)
def test_a_cycle_that_main_refuses_stays_refused(tmp_path, monkeypatch, capsys, language, number, target, road):
    """"inputs 3 and 5, which main refuses there by name, stay refused as undetermined" """
    texts = LANGUAGES[language]
    files, rel, text, marked, group = case(language, number)
    line = text.split("\n").index(texts.imports(target).rstrip("\n")) + 1
    _still_refused(monkeypatch, capsys, _over(tmp_path, language, number), road, group, marked,
                   _reason(files[marked], texts.language), (rel, line))


END = "export const xa = 0;\n"
STAYS = {  # the marked text, the text staged, the line of the import that closes the cycle, its file
    "X1c, an import that the merge took out": (GAP + JAVASCRIPT.round_body(), js("a", "b", number=2), 1, "b"),
    "X2a, HARMLESS: both parents held the cycle, and main reads the import of neither": (
        "import {\n" + conflict("  p,\n", "  r,\n") + "} from './b.js';\n" + END, "import {\n  p,\n} from './b.js';\n" + END, 1, "b"),
    "X2b, marks round the last line of an import": (
        "import {\n  p,\n" + conflict("} from './b.js';\n", "} from './c.js';\n") + END, "import {\n  p,\n} from './b.js';\n" + END, 1, "b"),
    "X3c, an import that stands nowhere": (
        conflict("import './z.js';\n", "import './y.js';\n") + END, "import './z.js';\n" + js("a", "b"), 2, "b"),
    "X5, an import that both sides had commented out": (HALF_COMMENTED, js("a", "c", number=1), 1, "c"),
}


@both
@pytest.mark.parametrize("name", STAYS)
def test_so_do_five_further_forms(tmp_path, monkeypatch, capsys, name, road):
    """X2a is refused wrongly, as on main: an accepted cost"""
    marked, text, line, other = STAYS[name]
    repo = project(tmp_path, {**JAVASCRIPT.beside(b=["a"], c=["a"]), "src/a.js": marked}, change={"src/a.js": text}, language=JS)
    _still_refused(monkeypatch, capsys, repo, road, ("src/a.js", f"src/{other}.js"), "src/a.js", _reason(marked), ("src/a.js", line))


@both
def test_a_new_cycle_without_marks_inside_the_group_is_named_beside_it(tmp_path, monkeypatch, capsys, road):
    """As before a write: "a cycle with no file in conflict judged as today" """
    change = {"src/a.js": js("a", "x"), "src/x.js": js("x", "y", "a"), "src/y.js": js("y", "x")}
    repo = project(tmp_path, TWO_MORE, change=change, language=JS)
    _still_refused(monkeypatch, capsys, repo, road, ("src/a.js", "src/x.js", "src/y.js"), "src/a.js", _reason(TWO_MORE["src/a.js"]),
                   ("src/a.js", 1), [("src/x.js", 1, "src/x.js -> src/y.js -> src/x.js")])


@both
def test_the_line_stands_beside_the_finding_of_another_cycle(tmp_path, monkeypatch, capsys, road):
    repo = project(tmp_path, TWO_MORE, change=EACH_OTHER, language=JS)
    code, out = judged(monkeypatch, capsys, repo, road)
    sentence = _sentence(THIS if road == STAGED else SINCE, ("src/a.js", "src/b.js"), "src/a.js", _reason(TWO_MORE["src/a.js"]))
    assert len(_told(out)) == 1 and sentence + (COUNTED if road == STAGED else _way_out()) in _told(out)[0] and code == 1, out


# ---------- the finding of check --base ----------

@pytest.mark.parametrize("rules", ["", "dependency_cycles:\n  severity: warning\n"], ids=["default", "severity: warning"])
@pytest.mark.parametrize("change, group, line", [
    ({"src/a.js": js("a", "c")}, ("src/a.js", "src/c.js"), 1), ({"src/d.js": js("d", "e")}, ("src/a.js", "src/b.js", "src/c.js"), 2)],
    ids=["on a changed file", "on an unchanged file of the group"])
def test_its_place_and_its_level(tmp_path, monkeypatch, capsys, change, group, line, rules):
    repo = project(tmp_path, ONE_GROUP, change=change, rules=rules, language=JS)
    _has_the_finding(since(monkeypatch, capsys, repo), _sentence(SINCE, group, "src/a.js", _reason(MARKED)), "src/a.js", line)


def test_the_words_for_two_marked_files(tmp_path, monkeypatch, capsys):
    held = JAVASCRIPT.whole(JAVASCRIPT.imports("a"), conflict(JAVASCRIPT.body(1, "c"), JAVASCRIPT.body(2, "c")))
    repo = project(tmp_path, {**ONE_GROUP, "src/c.js": held}, change={"src/a.js": js("a", "c")}, language=JS)
    group, two, reason = ("src/a.js", "src/c.js"), "src/a.js, src/c.js", "the first: " + _reason(MARKED)
    _has_the_line(judged(monkeypatch, capsys, repo, STAGED), _sentence(THIS, group, two, reason))
    code, found = since(monkeypatch, capsys, repo)
    assert [each["message"] for each in cycles(found)] == [
        _sentence(SINCE, group, two, reason) + _way_out("the files hold no merge conflict", "them")] and code == 1, found


def test_the_words_for_a_marked_header_beside_an_unread_one(tmp_path, monkeypatch, capsys):
    head = {**CPP.beside(b=["a", "u"]), "src/a.hpp": CPP.round_body("b"), "src/u.hpp": _bad("struct U {};\n")}
    repo = project(tmp_path, head, change={"src/a.hpp": CPP.file("a", "b", number=3)}, language="cpp")

    def sentence(change):
        whole = _sentence(change, ("src/a.hpp", "src/b.hpp"), "src/a.hpp", _reason(head["src/a.hpp"], "cpp"))
        return whole.replace(": what ", f": src/u.hpp could not be read as it was in HEAD ({NOT_UTF_8}), and what ")
    _has_the_line(judged(monkeypatch, capsys, repo, STAGED), sentence(THIS))
    code, found = since(monkeypatch, capsys, repo)
    assert [each["message"] for each in cycles(found)] == [
        sentence(SINCE) + _way_out("the files can be read and hold no merge conflict", "them")] and code == 1, found


def test_the_sentence_names_another_revision(tmp_path, monkeypatch, capsys):
    repo = _over(tmp_path, JS, "6")
    git(repo, "tag", "v1")
    code, found = since(monkeypatch, capsys, repo, base="v1")
    assert [each["message"] for each in cycles(found)] == [_sentence(
        "the changes since v1", ("src/a.js", "src/c.js"), "src/a.js", _reason(MARKED), "v1") + _way_out(where="v1")] and code == 1, found


def test_what_the_outputs_hold(tmp_path, monkeypatch, capsys):
    repo = _over(tmp_path, JS, "6")
    message = _sentence(SINCE, ("src/a.js", "src/c.js"), "src/a.js", _reason(MARKED)) + _way_out()
    _, found = since(monkeypatch, capsys, repo)
    assert "is no finding once its files can be read there and hold no merge conflict; " in cycles(found)[0]["suggestion"], found
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", "sarif")
    [result] = [each for each in json.loads(out)["runs"][0]["results"] if each["ruleId"] == "dependency_cycle"]
    assert result["level"] == "error" and message in result["message"]["text"] and code == 1, result
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", "markdown")
    assert message in out and code == 1, out


def test_the_record_of_a_commit(tmp_path):
    """Its files are those of the group and the marked one"""
    repo = project(tmp_path, ONE_GROUP, change={"src/b.js": js("b", "c"), "src/c.js": js("c", "b")}, language=JS)
    guard = Headrace(str(repo))
    found = commit_findings(guard, repo, True)
    place_unread(guard, found)
    [record] = found.cuts
    assert dict(found) == {} and (record.cause, record.rule, record.checks, record.files) == (
        "error", "old side of the commit-time cycle step", ("dependency_cycle",), ("src/a.js", "src/b.js", "src/c.js")), record


# ---------- the roads to the comparison ----------

@both
def test_a_marked_file_that_the_change_renames(tmp_path, monkeypatch, capsys, road):
    """The sentence names it as the base does, and the group by the names of now"""
    marked = MARKED + "".join(f"export const k{n} = {n};\n" for n in range(30))
    whole = JAVASCRIPT.imports("c") + marked.split("other\n", 1)[1]
    change = {"src/a.js": None, "src/k.js": whole, "src/b.js": js("b"), "src/c.js": js("c", "k")}
    repo = project(tmp_path, {**ONE_GROUP, "src/a.js": marked}, change=change, language=JS)
    assert "R" in git(repo, "diff", "--cached", "--name-status", "-M")
    _splits(monkeypatch, capsys, repo, road, ("src/c.js", "src/k.js"), "src/a.js", _reason(marked))


@both
@pytest.mark.parametrize("beside", [{"package.json": '{"name": "x"}\n'}, {".gitignore": ".headrace/cache/\n*.log\n"}], ids=str)
def test_a_build_file_changed_beside_the_resolution(tmp_path, monkeypatch, capsys, beside, road):
    """The base side is then read from an extraction"""
    files, rel, text, marked, group = case(JS, "6")
    repo = project(tmp_path, {**files, "package.json": "{}\n"}, change={rel: text, **beside}, language=JS)
    _splits(monkeypatch, capsys, repo, road, group, marked, _reason(files[marked]))


NONE_TAKES_IT = "; no finding is made of it, since no changed file can take one"


@both
def test_with_every_file_exempt_there_is_the_line(tmp_path, monkeypatch, capsys, road):
    code, out = judged(monkeypatch, capsys, _over(tmp_path, JS, "6", exempt("src/**")), road)
    sentence = _sentence(THIS if road == STAGED else SINCE, ("src/a.js", "src/c.js"), "src/a.js", _reason(MARKED))
    assert len(_told(out)) == 1 and _told(out)[0].endswith(sentence + (COUNTED if road == STAGED else NONE_TAKES_IT)) and code == 0, out


def test_the_installed_hook_lets_the_commit_through_with_the_line(tmp_path):
    repo = _over(tmp_path, JS, "6")
    assert GitHooks(str(repo)).install(["pre-commit"])["success"]
    env = dict(os.environ, PYTHONPATH=str(Path(headrace.__file__).resolve().parents[1]))  # the hook imports the checker
    done = subprocess.run(["git", "-C", str(repo), "commit", "-m", "the change"], env=env, capture_output=True, text=True, timeout=120)
    sentence = _sentence(THIS, ("src/a.js", "src/c.js"), "src/a.js", _reason(MARKED))
    assert [line for line in (done.stdout + done.stderr).splitlines() if CANNOT in line] == [f"Skipped: {sentence}{COUNTED}"], done
    assert done.returncode == 0, done


def test_so_does_pre_commit_without_staged(tmp_path, monkeypatch, capsys):
    repo = _over(tmp_path, JS, "6")
    git(repo, "reset", "-q")
    _has_the_line(run(monkeypatch, capsys, repo, "pre-commit"),
                  _sentence(THIS, ("src/a.js", "src/c.js"), "src/a.js", _reason(MARKED)))


@both
@pytest.mark.parametrize("held", ["as it was", "resolved", "deleted"])
@pytest.mark.parametrize("language", FOUR)
def test_a_cycle_of_the_other_files_that_the_base_holds_in_one_group_with_the_marked(tmp_path, monkeypatch, capsys, language, held, road):
    """Such a cycle can be old by the imports of both sides alone: no side of a held the import of b in c, or of c in b"""
    texts = LANGUAGES[language]
    a, b, c = map(texts.place, "abc")
    marked = texts.round_imports(["b"], ["c"])
    change = {b: texts.file("b", "c"), c: texts.file("c", "b"), **({} if held == "as it was" else
                                                                    {a: texts.file("a") if held == "resolved" else None})}
    repo = project(tmp_path, {**texts.beside(b=["a"], c=["a"]), a: marked}, change=change, language=texts.language)
    _splits(monkeypatch, capsys, repo, road, (b, c), a, _reason(marked, texts.language))


@both
@pytest.mark.parametrize("rules, place", [("dependency_cycles:\n  severity: warning\n", ("src/a.js", 2)), (exempt("src/a.js"), ("src/d.js", 0))],
                         ids=["severity: warning", "the written file exempt"])
def test_it_is_an_error_whatever_the_rules_say_of_a_cycle_that_is_found(tmp_path, monkeypatch, capsys, rules, place, road):
    """Input 3. Told to the designer: by the placement of a group that cannot be determined, the change passes on main with a
    warning, or with no word"""
    files, rel, text, marked, group = case(JS, "3")
    change = {rel: text, "src/d.js": js("d") + "// a comment\n"}
    repo = project(tmp_path, {**files, "src/d.js": js("d")}, change=change, rules=rules, language=JS)
    _still_refused(monkeypatch, capsys, repo, road, group, marked, _reason(files[marked]), place)


@both
@pytest.mark.parametrize("change", [{"src/n.js": js("n")}, {"src/e.js": None}, {"package.json": "{}\n"}, {".gitignore": ".headrace/cache/\n*.log\n"}],
                         ids=["a new file", "a file deleted", "a build file", "a .gitignore"])
def test_a_change_of_the_files_beside_the_group(tmp_path, monkeypatch, capsys, change, road):
    """A commit that only deletes files is compared too (ledger row N-290); pre-commit reads no .gitignore"""
    repo = project(tmp_path, ONE_GROUP, change=change, language=JS)
    if road == STAGED and ".gitignore" in change:
        return _silent(judged(monkeypatch, capsys, repo, road))
    _splits(monkeypatch, capsys, repo, road, ("src/a.js", "src/b.js", "src/c.js"), "src/a.js", _reason(MARKED))


def _alias(target):
    """A tsconfig.json by which @one names src/<target>.ts"""
    return {"tsconfig.json": json.dumps({"compilerOptions": {"baseUrl": ".", "paths": {"@one": [f"src/{target}"]}}})}


@both
@pytest.mark.parametrize("held", ["as it is read", "by no import that is read"])
def test_the_marked_base_is_read_by_its_own_build_files(tmp_path, monkeypatch, capsys, held, road):
    """The change also moves what @one names. Read by the build files of the disk, the base would hold the first cycle without the
    marked file (no word), and could not have held the second, whatever the marked file held (refused by its name)"""
    ts = LANGUAGES["typescript"]
    by_alias = "import { it } from '@one';\n"
    if held == "as it is read":
        marked = ts.round_imports(["b"], ["c"])
        head = {**ts.beside(c=["a", "b"], d=[]), "src/a.ts": marked, "src/b.ts": by_alias + ts.file("b", "a"), **_alias("d")}
        repo = project(tmp_path, head, change={"src/a.ts": ts.file("a"), **_alias("c")}, language="typescript")
        return _splits(monkeypatch, capsys, repo, road, ("src/b.ts", "src/c.ts"), "src/a.ts", _reason(marked, "typescript"))
    marked = ts.round_body()
    head = {**ts.beside(d=[]), "src/a.ts": marked, "src/b.ts": by_alias + ts.file("b"), **_alias("a")}
    change = {"src/a.ts": ts.file("a", "b", number=3), "src/b.ts": ts.file("b", "a"), **_alias("d")}
    repo = project(tmp_path, head, change=change, language="typescript")
    _still_refused(monkeypatch, capsys, repo, road, ("src/a.ts", "src/b.ts"), "src/a.ts", _reason(marked, "typescript"), ("src/a.ts", 1))


# ---------- a change that moves nothing in the graph as it is read ----------

@both
@pytest.mark.parametrize("number", ["1", "7", "10", "12"])
@pytest.mark.parametrize("language", [JS, "typescript"])
def test_a_resolution_with_the_imports_that_were_read(tmp_path, monkeypatch, capsys, language, number, road):
    """The marks stood round the body, or the text of both sides has the imports of the resolution"""
    _input_splits(tmp_path, monkeypatch, capsys, language, number, road)


@both
@pytest.mark.parametrize("rel", ["src/d.js", "src/c.js"], ids=["outside the group", "in the group"])
def test_a_comment_in_another_file(tmp_path, monkeypatch, capsys, rel, road):
    repo = project(tmp_path, ONE_GROUP, change={rel: ONE_GROUP[rel] + "// a comment\n"}, language=JS)
    _splits(monkeypatch, capsys, repo, road, ("src/a.js", "src/b.js", "src/c.js"), "src/a.js", _reason(MARKED))


@both
def test_another_line_of_the_marked_file_with_the_marks_left(tmp_path, monkeypatch, capsys, road):
    """Both commands refuse the marks of the changed file (tests/test_conflict_at_a_commit.py, tests/test_conflict_at_check_base.py),
    and the line, or the finding, of the cycle stands beside that"""
    repo = project(tmp_path, ONE_GROUP, change={"src/a.js": MARKED + "// a comment\n"}, language=JS)
    code, out = judged(monkeypatch, capsys, repo, road)
    sentence = _sentence(THIS if road == STAGED else SINCE, ("src/a.js", "src/b.js", "src/c.js"), "src/a.js", _reason(MARKED))
    assert len(_told(out)) == 1 and sentence + (COUNTED if road == STAGED else _way_out()) in _told(out)[0] and code == 1, out
    assert "a whole merge conflict stands in the file" in out, out


BESIDE = {**ONE_GROUP, "lib/z.js": "export const z = 1;\n"}


@pytest.mark.parametrize("target, change, file", [
    ("src/d.js", {"src/d.js": ONE_GROUP["src/d.js"] + "// a comment\n"}, "src/d.js"),
    ("lib", {"lib/z.js": "export const z = 2;\n"}, "lib/z.js")], ids=["a file", "a directory"])
def test_a_changed_file_under_the_path_takes_the_finding(tmp_path, monkeypatch, capsys, target, change, file):
    repo = project(tmp_path, BESIDE, change=change, language=JS)
    _has_the_finding(since(monkeypatch, capsys, repo, target), _sentence(
        SINCE, ("src/a.js", "src/b.js", "src/c.js"), "src/a.js", _reason(MARKED)), file, 0)


def test_with_no_changed_file_under_the_path_there_is_the_line(tmp_path, monkeypatch, capsys):
    """The designer's T3"""
    repo = project(tmp_path, BESIDE, change={"src/d.js": ONE_GROUP["src/d.js"] + "// a comment\n"}, language=JS)
    code, found = since(monkeypatch, capsys, repo, "lib")
    said = [each["note"] for each in found["skips"] if CANNOT in each["note"]]
    assert said == [_sentence(SINCE, ("src/a.js", "src/b.js", "src/c.js"), "src/a.js", _reason(MARKED))
                    + "; no finding is made of it, since no changed file under lib can take one"], found
    assert cycles(found) == [] and code == 0, found


def test_a_base_two_commits_back_that_holds_the_marks(tmp_path, monkeypatch, capsys):
    """HEAD is whole, so the hook has no word"""
    files = {**JAVASCRIPT.beside(b=["a"], c=["a"]), "src/a.js": JAVASCRIPT.round_body("b", "c")}
    whole = {"src/a.js": js("a", "b", "c", number=2)}
    repo = project(tmp_path, files, whole, change={"src/b.js": js("b", "a") + "// a comment\n"}, language=JS)
    _silent(judged(monkeypatch, capsys, repo, STAGED))
    code, found = since(monkeypatch, capsys, repo, base="HEAD~1")
    assert [each["message"] for each in cycles(found)] == [_sentence(
        "the changes since HEAD~1", ("src/a.js", "src/b.js", "src/c.js"), "src/a.js", _reason(files["src/a.js"]), "HEAD~1")
        + _way_out(where="HEAD~1")] and code == 1, found


@both
@pytest.mark.parametrize("change", [{"README.md": "two\n"}, {}], ids=["README.md alone", "nothing"])
def test_a_change_of_no_file_that_the_scan_reads_has_no_word(tmp_path, monkeypatch, capsys, change, road):
    """The restraint of the designer's letter of 2026-12-26 (Y5): "the restraint that keeps this from being a failure on every
    commit" """
    _silent(judged(monkeypatch, capsys, project(tmp_path, ONE_GROUP, change=change, language=JS), road))


HIDDEN = (".storybook/main.js", ".github/scripts/x.js", "src/.hid/x.js")
SKIPPED = ("node_modules/p/x.js", "dist/x.js", "build/x.js", "vendor/x.js", "coverage/x.js", "src/x.min.js", "src/x.css")


@both
@pytest.mark.parametrize("change", ["export const z = 2;\n", None], ids=["changed", "deleted"])
@pytest.mark.parametrize("rel", HIDDEN)
def test_nor_has_one_of_a_source_file_in_a_hidden_directory(tmp_path, monkeypatch, capsys, rel, change, road):
    """The exception of the test above, which the designer accepted on 2026-12-29 (Q1): the scan enters no directory whose name
    begins with a dot"""
    repo = project(tmp_path, {**ONE_GROUP, rel: "export const z = 1;\n"}, change={rel: change}, language=JS)
    assert rel not in Headrace(str(repo)).project_map["files"]
    _silent(judged(monkeypatch, capsys, repo, road))


@both
@pytest.mark.parametrize("rel", SKIPPED)
def test_nor_of_another_file_that_the_scan_skips(tmp_path, monkeypatch, capsys, rel, road):
    repo = project(tmp_path, {**ONE_GROUP, rel: "a {}\n" if rel.endswith("css") else "export const z = 1;\n"},
                   change={rel: "b {}\n" if rel.endswith("css") else "export const z = 2;\n"}, language=JS)
    _silent(judged(monkeypatch, capsys, repo, road))


@both
@pytest.mark.parametrize("change", [
    {".storybook/main.js": "export const z = 2;\n", "src/d.js": ONE_GROUP["src/d.js"] + "// a comment\n"},
    {"src/d.js": None, ".storybook/d.js": ONE_GROUP["src/d.js"]}, {".storybook/main.js": None, "src/main.js": "export const z = 1;\n"},
    {".hidden.js": "export const h = 2;\n"}],
    ids=["a file that the scan reads beside it", "a file moved into it", "a file moved out of it", "a file whose own name is hidden"])
def test_a_change_of_a_file_that_the_scan_reads_has_the_word_all_the_same(tmp_path, monkeypatch, capsys, change, road):
    files = {**ONE_GROUP, ".storybook/main.js": "export const z = 1;\n", ".hidden.js": "export const h = 1;\n"}
    repo = project(tmp_path, files, change=change, language=JS)
    _splits(monkeypatch, capsys, repo, road, ("src/a.js", "src/b.js", "src/c.js"), "src/a.js", _reason(MARKED))


# ---------- which change each command sees, and which base (told to the designer on 2026-12-29, F21 to F25, of the marks in a
# changed file, and accepted by him; here of the marks in the base) ----------

WHOLE_GROUP = ("src/a.js", "src/b.js", "src/c.js")
COMMENT = {"src/d.js": ONE_GROUP["src/d.js"] + "// a comment\n"}


@pytest.mark.parametrize("staged, disk, speaks", [
    ({}, COMMENT, BASE), (COMMENT, {"src/d.js": ONE_GROUP["src/d.js"]}, STAGED), ({}, {"src/n.js": js("n")}, BASE), ({}, {"notes.txt": "one\n"}, None)],
    ids=["changed on the disk alone", "staged, and no longer on the disk", "an untracked file", "an untracked file that the scan does not read"])
def test_each_command_judges_the_change_that_it_compares(tmp_path, monkeypatch, capsys, staged, disk, speaks):
    repo = put(project(tmp_path, ONE_GROUP, change=staged, language=JS), disk)
    for road in (STAGED, BASE):
        if road == speaks:
            _splits(monkeypatch, capsys, repo, road, WHOLE_GROUP, "src/a.js", _reason(MARKED))
        else:
            _silent(judged(monkeypatch, capsys, repo, road))


def test_a_marked_file_that_gitignore_names_is_seen_by_the_commit_alone(tmp_path, monkeypatch, capsys):
    """A stated limit: `check` reads no file that a .gitignore names, though git tracks it, so it compares none"""
    repo = project(tmp_path, ONE_GROUP, {".gitignore": ".headrace/cache/\nsrc/a.js\n"}, change=COMMENT, language=JS)
    _splits(monkeypatch, capsys, repo, STAGED, WHOLE_GROUP, "src/a.js", _reason(MARKED))
    _silent(judged(monkeypatch, capsys, repo, BASE))


# What CONFIG.md says of each case in which check --base ends with 0 while the base holds the marks and the marked file lies in a
# cycle, in its order, and the test that holds the behaviour
ENDS_WITH_0 = [
    ("where no changed file under the path can take the finding (the line then stands)",
     test_with_no_changed_file_under_the_path_there_is_the_line),
    ("where nothing changed, or only files that the scan does not read (a `README.md`, or a source file in a hidden directory such as "
     "`.storybook/`) and that are no build file and, for `check`, no `.gitignore`",
     test_a_change_of_no_file_that_the_scan_reads_has_no_word),
    ("where git tracks the file in conflict and a `.gitignore` names it", test_a_marked_file_that_gitignore_names_is_seen_by_the_commit_alone),
    ("where the marks keep a Python file from being read and it is still in conflict after the change",
     test_open_n293_a_python_neighbour_in_conflict_shows_no_cycle)]


def test_config_names_the_exceptions_and_the_boundaries_in_one_place():
    """The designer's letter of 2026-12-29, sections 3 (Q1) and 4 (B6): the exception of Q1 stands beside T3, and the boundaries of
    "never 0" in one place, so that they do not read later as holes that nobody recorded"""
    config = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    _, _, passage = config.partition("*Where `check --base <ref>` ends with 0 all the same*")
    passage = passage.partition(" One change can so pass the hook")[0]
    places = [passage.find(words) for words, _ in ENDS_WITH_0]
    assert -1 not in places and places == sorted(places), places
    assert all(config.count(words) == 1 for words, _ in ENDS_WITH_0)


HEADERS = {"CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\nproject(demo)\n",
           "src/x.hpp": '#pragma once\n#include "a.hpp"\nstruct X {};\n',
           "lib/a.hpp": '#pragma once\n#include "../src/x.hpp"\nstruct LA {};\n'}
PLAIN_CODE, TEST_CODE = "struct A {};\n", "#include <gtest/gtest.h>\nTEST(A, B) { EXPECT_EQ(1, 1); }\n"


@both
@pytest.mark.parametrize("held, named", [(PLAIN_CODE, True), (TEST_CODE, False), (conflict(PLAIN_CODE, TEST_CODE), False)],
                         ids=["ours", "theirs", "the marks of both"])
def test_open_a_header_whose_marks_decide_whether_it_is_test_code(tmp_path, monkeypatch, capsys, held, named, road):
    """A stated limit: read as test code, the marked header takes no include, so the base holds the cycle of the other header of its
    name; over one side of the conflict the same change is refused by name, over the other it is not"""
    repo = project(tmp_path, {**HEADERS, "src/a.hpp": "#pragma once\n" + held}, change={
        "src/a.hpp": None, "src/x.hpp": HEADERS["src/x.hpp"] + "// a comment\n"}, language="cpp")
    outcome = judged(monkeypatch, capsys, repo, road)
    if named:
        _named(outcome, "src/x.hpp", "lib/a.hpp")
    else:
        _silent(outcome)


@pytest.mark.parametrize("document, start, clause", [
    ("docs/CHANGELOG.md", "What moves from a refusal by name to a refusal as undetermined, at every one of these commands",
     "on another changed file where the files of the group are exempt or lie outside the path checked"),
    ("CONFIG.md", "*Limits there*: a `check` without `--base` compares nothing", "a C++ header whose marks decide whether it is test code")],
    ids=["the place of the finding", "the header"])
def test_the_documents_name_what_the_first_reader_found_unsaid(document, start, clause):
    """The behaviour: test_a_changed_file_under_the_path_takes_the_finding (its directory), and the test above"""
    text = (Path(__file__).resolve().parents[1] / document).read_text(encoding="utf-8")
    assert text.count(start) == 1 and clause in text.partition(start)[2].partition("\n")[0]


@both
def test_a_scope_that_leaves_the_marked_file_out_leaves_no_word(tmp_path, monkeypatch, capsys, road):
    repo = project(tmp_path, ONE_GROUP, change=COMMENT, rules='scope:\n  - "src/**"\n  - "!src/a.js"\n', language=JS)
    _silent(judged(monkeypatch, capsys, repo, road))


# Sound: the three lines stand in two comments, with code between them, and the cycle with b is old
SHOWN = "/*\n" + opening() + " */\n" + JAVASCRIPT.imports("b") + "/*\n" + middle() + closing() + " */\n" + JAVASCRIPT.body(1, "b")
SOUND_CYCLE = {**ONE_GROUP, "src/a.js": SHOWN, "src/c.js": js("c")}
PLAIN = SHOWN.replace(opening(), " * ours\n").replace(middle(), " * or\n").replace(closing(), " * theirs\n")


@both
@pytest.mark.parametrize("rules", ["", 'enforcement:\n  ignore_patterns: ["src/a.js"]\n', exempt("src/a.js")],
                         ids=["default", "ignore_patterns", "an exemption"])
def test_a_sound_file_that_shows_the_lines_is_taken_for_one_in_conflict(tmp_path, monkeypatch, capsys, rules, road):
    """A stated limit (told to the designer on 2026-12-29, B4, and accepted by him): neither setting ends the refusal, and its
    message names the ways out (_way_out)"""
    repo = project(tmp_path, SOUND_CYCLE, change=COMMENT, rules=rules, language=JS)
    _splits(monkeypatch, capsys, repo, road, ("src/a.js", "src/b.js"), "src/a.js", _reason(SHOWN))


@both
@pytest.mark.parametrize("rules", ['scope:\n  - "src/**"\n  - "!src/a.js"\n', "dependency_cycles:\n  commits: false\n"],
                         ids=["scope", "commits: false"])
def test_two_ways_out_for_a_sound_file_help_at_once(tmp_path, monkeypatch, capsys, rules, road):
    _silent(judged(monkeypatch, capsys, project(tmp_path, SOUND_CYCLE, change=COMMENT, rules=rules, language=JS), road))


@both
def test_the_changed_comment_helps_once_the_revision_has_it(tmp_path, monkeypatch, capsys, road):
    repo = project(tmp_path, SOUND_CYCLE, change={"src/a.js": PLAIN}, language=JS)
    _splits(monkeypatch, capsys, repo, road, ("src/a.js", "src/b.js"), "src/a.js", _reason(SHOWN))
    commit(repo)
    git(put(repo, COMMENT), "add", "-A")
    _silent(judged(monkeypatch, capsys, repo, road))


@both
@pytest.mark.parametrize("how", ["renamed", "its mode"])
def test_a_file_whose_text_stays_is_a_change(tmp_path, monkeypatch, capsys, how, road):
    repo = project(tmp_path, ONE_GROUP, language=JS)
    if how == "renamed":
        git(repo, "mv", "src/d.js", "src/k.js")
    else:
        git(repo, "update-index", "--chmod=+x", "src/d.js")
        (repo / "src/d.js").chmod(0o755)
    _splits(monkeypatch, capsys, repo, road, WHOLE_GROUP, "src/a.js", _reason(MARKED))


@pytest.mark.parametrize("base, speaks", [("ahead", True), ("fork", False)], ids=["the branch that has them", "the merge base"])
def test_marks_that_came_to_the_other_branch_alone(tmp_path, monkeypatch, capsys, base, speaks):
    """--base <branch> compares with that branch as it is now; the change, whose own files held no marks, is refused for them"""
    repo = project(tmp_path, {**ONE_GROUP, "src/a.js": js("a", "b")}, language=JS)
    git(repo, "tag", "fork")
    commit(put(repo, {"src/a.js": MARKED}))
    git(repo, "tag", "ahead")
    git(repo, "checkout", "-q", "fork")
    commit(put(repo, COMMENT))
    code, found = since(monkeypatch, capsys, repo, base=base)
    due = [_sentence("the changes since ahead", ("src/a.js", "src/b.js"), "src/a.js", _reason(MARKED), "ahead") + _way_out(where="ahead")]
    assert [each["message"] for each in cycles(found)] == (due if speaks else []) and code == int(speaks), found


def test_a_baseline_does_not_take_it_and_a_check_without_a_base_is_silent(tmp_path, monkeypatch, capsys):
    repo = project(tmp_path, ONE_GROUP, change=COMMENT, language=JS)
    assert run(monkeypatch, capsys, repo, "baseline")[0] == 0
    _splits(monkeypatch, capsys, repo, BASE, WHOLE_GROUP, "src/a.js", _reason(MARKED))
    _silent(run(monkeypatch, capsys, repo, "check", "."))


# ---------- projects made by a seed: no refusal is lost, none is added where no file is marked, and the fault is seen ----------

NAMES = "abcdef"


def _several(rng, name, share):
    return [each for each in NAMES if each != name and rng.random() < share]


def _generated(texts, rng):
    """({path: text} of the base, of the new side, the marked paths, the imports of each side that a person would read: with ours
    kept, with theirs, and of the new side, {path: paths})"""
    def text(name, imports, number=0):
        return texts.file(name, *imports, number=number)
    marked = rng.sample(NAMES, rng.choice((1, 1, 2)))
    ours, base = {name: _several(rng, name, .22) for name in NAMES}, {}
    pair = rng.sample([name for name in NAMES if name not in marked], 2) if rng.random() < .3 else []
    for name in pair:
        ours[name] = sorted({*ours[name], marked[0]} - set(pair))
    theirs = dict(ours)
    for name in NAMES:
        base[name] = text(name, ours[name])
        if name in marked:
            two = conflict(texts.body(1, name), texts.body(2, name))
            if pair or rng.random() < .6:
                ours[name], theirs[name] = ([each] for each in pair) if pair else (_several(rng, name, .3), _several(rng, name, .3))
                base[name] = texts.whole(conflict(texts.imports(*ours[name]), texts.imports(*theirs[name])), texts.body(0, name), name)
            else:
                base[name] = texts.whole(texts.imports(*ours[name]), two, name)
    now, new = dict(base), {name: sorted({*ours[name], *theirs[name]}) for name in NAMES}
    for name in pair or rng.sample(NAMES, rng.randint(0, 3)):
        how = rng.random()
        if pair:  # each reached the marked file, each of its sides one of them; now they import each other, and nothing else
            new[name] = [each for each in pair if each != name]
            now[name] = text(name, new[name], number=3)
        elif how < .1:
            del now[name], new[name]
        elif how < .3:  # a comment, the marks left where there are any
            now[name] += "// a comment\n"
        else:
            new[name] = rng.choice((ours[name], theirs[name], _several(rng, name, .3)))
            now[name] = text(name, new[name], number=3)
    place = texts.place
    return ({place(name): held for name, held in base.items()}, {place(name): held for name, held in now.items()},
            {place(name) for name in marked},
            *({place(name): {place(each) for each in names if each in side} for name, names in side.items()} for side in (ours, theirs, new)))


def _groups(imports):
    """The groups of files that reach each other, by a plain search"""
    def reached(start):
        found, ahead = set(), [start]
        while ahead:
            for each in imports[ahead.pop()] - found:
                found.add(each)
                ahead.append(each)
        return found
    reach = {rel: reached(rel) for rel in imports}
    return {frozenset(each for each in reach[rel] if rel in reach[each]) for rel in imports if rel in reach[rel]}


class _Given(cli_cycles._Sides):
    """The two sides from their per-file results, without git"""

    def __init__(self, guard, base, tree, side):
        self.guard, self.side, self.temp, self.revision, self.base = guard, side, None, "HEAD", "HEAD"
        self.scanning, self.scan, self.now = guard._scanner, guard.project_map, {}
        self.build_files = lambda rel: False
        self.untracked, self.tracked, self.work = frozenset(), frozenset(tree), Diff([])
        self.diff = Diff([Change("M" if rel in base and rel in tree else "D" if rel in base else "A", rel if rel in base else None,
                                 rel if rel in tree else None, None, None)
                          for rel in sorted({*base, *tree}) if base.get(rel) is not tree.get(rel)])
        self._given = base, tree

    def _tree(self):
        return self._given[1], None

    def _base_infos(self, tree, diff):
        return self._given[0]


def _road(guard, base, tree, side, said):
    """(the findings of the step, {(file, line, message)}, the number of its lines, the groups that it cannot tell) of one road"""
    sides = _Given(guard, base, tree, side)
    compared = sides.compared(said.closes.format(revision="HEAD"))
    named, undetermined = guard._checker.commit_cycles(*compared) if compared is not None else ([], [])
    by_file = {}
    for finding in named:
        by_file.setdefault(finding.file, []).append(finding)
    found = cli_cycles.CycleFindings(by_file, changed=sides.changed, said=said, undetermined=undetermined)
    cli_cycles.place_unread(guard, found)
    return {(each.file, each.line, each.message) for own in found.values() for each in own}, len(found.cuts), [
        group.members for group in undetermined]


def judge_a_generated_project(guard, texts, rng, main):
    """Judge one project on both roads, as built and (main) with the marks read as code, and hold the answers against each other and
    against the plain search. Gives (whether a group of the new side holds a marked file, whether one is certainly new: in no group
    with ours kept, and in none with theirs). Where nothing changed there is no word, so nothing is due of it there"""
    base, now, marked, ours, theirs, new = _generated(texts, rng)
    parse = guard._scanner.parsed
    infos = {rel: parse(rel, text.encode()) for rel, text in base.items()}
    tree = {rel: infos[rel] if text == base[rel] else parse(rel, text.encode()) for rel, text in now.items()}
    groups, state, as_read = _groups(new), (base, now), _groups({rel: ours[rel] | theirs[rel] for rel in base})
    held = [group for group in groups if group & marked]
    fault = [group for group in groups if base != now and not any(group <= old for old in _groups(ours) | _groups(theirs))]
    for side, said in ((cli_cycles.INDEX, cli_cycles.COMMIT_STEP_WORDS), (cli_cycles.TREE, cli_cycles.BASE_STEP_WORDS)):
        found, lines, open_groups = _road(guard, infos, tree, side, said)
        with main():
            before, _, _ = _road(guard, infos, tree, side, said)
        assert found or not before, (said.change, before, state)  # 1: what main refuses is refused
        for finding in (each for each in before if CLOSES.search(each[2])):  # 2: a cycle without a marked file is named word for word
            circle = {rel for edge in named_cycle(finding[2]) for rel in edge}
            assert next(group for group in groups if circle <= group) & marked or finding in found, (finding, found, state)
        named = [{rel for edge in named_cycle(finding[2]) for rel in edge} for finding in found if CLOSES.search(finding[2])]
        spoken = [group for group in groups if group in open_groups or any(circle <= group for circle in named)]
        assert all(group in spoken for group in fault), (fault, found, state)  # 5: the fault itself
        for group in open_groups:  # a group on which no marked file bears is never left open
            assert group & marked or any(group <= old and old & marked for old in as_read), (group, state)
        if side == cli_cycles.INDEX:  # 3: what main passes, passes at the hook
            assert before or not found, (found, state)
        elif base != now:  # 4: every group that holds a marked file, and every certainly new one, is refused
            assert all(group in spoken for group in held) and (found or not held + fault), (held, fault, state)
        assert base != now or not (found or lines), (found, state)
    return bool(held), bool(fault)


def guard_of(tmp_path, texts):
    """A guard over a project of the six files, whose texts the generated ones take the place of"""
    return Headrace(str(project(tmp_path, texts.beside(**{name: [] for name in NAMES}), language=texts.language, rules=AT_ERROR)))


@pytest.mark.parametrize("language, count", [(JS, 600), ("cpp", 200)])
def test_generated_projects(tmp_path, monkeypatch, language, count):
    """main: the marks read as code, which is what the product did before the split"""
    @contextlib.contextmanager
    def main():
        with monkeypatch.context() as patch:
            patch.setattr(cli_cycles, "old_side_infos", lambda infos: infos, raising=False)
            yield
    guard, rng = guard_of(tmp_path, LANGUAGES[language]), random.Random(f"committed marks, {language}")
    seen = [judge_a_generated_project(guard, LANGUAGES[language], rng, main) for _ in range(count)]
    assert sum(held for held, _ in seen) > count // 10 and sum(fault for _, fault in seen) > count // 20, seen
