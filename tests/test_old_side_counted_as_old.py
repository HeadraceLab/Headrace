"""A cycle of layers that the old side holds only through an include of a C++ header that could not be read (ledger row N-439,
matter C; the designer's answer of 2026-12-28, section 5). Had that header been test code, the include would have passed it over,
so it cannot be determined whether the cycle is old. A commit and a write count it as old, with one line and one record;
check --base refuses it as undetermined. The first tests of it stand in test_old_side_unread_layers.py and
test_old_side_unread_layers_write.py."""
import pytest

from cycle_commits import git_env  # noqa: F401  (a fixture)
from old_side_unread import (BASE, CANNOT, CLOSES, COUNTED, NO_FINDING, STAGED, TOOLS, cycles, is_undetermined, no_word, offer,
                             passes, project, records, refused, says_it_once, since)
from test_old_side_unread_layers import GTEST, IN_DOUBT, INTO, NOT_UTF_8, RULES, _bad
from unread_changed_files import exempt, on

pytestmark = pytest.mark.usefixtures("git_env")
both = pytest.mark.parametrize("road", (STAGED, BASE))
UTIL = "two/util.hpp"
HEAD, CHANGE = {**INTO, UTIL: _bad(IN_DOUBT[0])}, {IN_DOUBT[1]: IN_DOUBT[2]}
HELD = "two/z.hpp"  # the file of the include that leads back
LINE = ("it cannot be determined whether the layers one, two already depended on each other in a circular dependency between layers "
        f"before {{change}}: two/util.hpp could not be read as it was in HEAD ({NOT_UTF_8})")


def _cpp(tmp_path, head, change=None, rules=RULES):
    return project(tmp_path, head, change=change, rules=rules, language="cpp")


def _lines(out):
    return [line for line in out.splitlines() if CANNOT in line]


def passes_with_the_line(outcome):
    """A commit passes, and its output holds the one line, whole, once"""
    code, out = outcome
    assert _lines(out) == ["Skipped: " + LINE.format(change="this commit") + COUNTED], out
    assert not CLOSES.search(out) and code == 0, out


def held_in_doubt(road, outcome, unread):
    """The layers one and two cannot be determined: check --base refuses, a commit passes with one line"""
    if road == BASE:
        refused(outcome, unread, "one", "two")
        return
    code, out = outcome
    assert len(_lines(out)) == 1 and _lines(out)[0].endswith(")" + COUNTED) and not CLOSES.search(out) and code == 0, out
    is_undetermined(_lines(out)[0], unread, "one", "two", way_out="")


def written_with_no_word(root, rel, text):
    found = offer(root, "check_new_code", rel, text)
    assert passes("check_new_code", found) and no_word(found) and records(found) == [], found


# ---------- check --base: the level, and the file of the finding ----------

def test_at_check_base_its_level_is_error_whatever_the_project_set(tmp_path, monkeypatch, capsys):
    rules = RULES.replace("  layers: true\n", "  layers: true\n  severity: warning\n")
    code, found = since(monkeypatch, capsys, _cpp(tmp_path, HEAD, CHANGE, rules))
    assert [(each["file"], each["severity"]) for each in cycles(found)] == [(UTIL, "error")] and code == 1, found
    assert cycles(found)[0]["message"] == LINE.format(change="the changes since HEAD") + (
        "; if the circular dependency is old, compare with a revision in which the file can be read, or set "
        "dependency_cycles.commits: false for as long as HEAD holds it, else break the circular dependency")


# ---------- a header that was ordinary code: the cycle is old in truth, and nothing can tell the two apart ----------

ORDINARY = {**INTO, UTIL: _bad("struct U {};\n")}


def test_an_old_cycle_behind_such_a_header_passes_a_commit_with_the_line(tmp_path, monkeypatch, capsys):
    passes_with_the_line(on(STAGED, monkeypatch, capsys, _cpp(tmp_path, ORDINARY, CHANGE)))


def test_an_old_cycle_behind_such_a_header_is_refused_at_check_base(tmp_path, monkeypatch, capsys):
    """The cost that the designer accepts"""
    refused(on(BASE, monkeypatch, capsys, _cpp(tmp_path, ORDINARY, CHANGE)), UTIL, "one", "two")


def test_an_old_cycle_behind_such_a_header_is_written_with_the_record(tmp_path):
    found = offer(_cpp(tmp_path, ORDINARY), "check_new_code", *IN_DOUBT[1:])
    assert passes("check_new_code", found), found
    says_it_once(found, UTIL, "one", "two", ending=COUNTED)


# ---------- a change elsewhere, which leaves the header unread ----------

ELSEWHERE = {"other/n.hpp": "struct N {};\n"}


def test_a_commit_elsewhere_has_the_line(tmp_path, monkeypatch, capsys):
    passes_with_the_line(on(STAGED, monkeypatch, capsys, _cpp(tmp_path, HEAD, ELSEWHERE)))


def test_changes_elsewhere_are_refused_at_check_base_on_a_file_of_the_layers(tmp_path, monkeypatch, capsys):
    """Where main's rule puts the finding of a cycle, though that file did not change (the designer's answer, section 6)"""
    code, found = since(monkeypatch, capsys, _cpp(tmp_path, HEAD, ELSEWHERE))
    assert [(each["file"], each["severity"]) for each in cycles(found)] == [("one/w.hpp", "error")] and code == 1, found
    is_undetermined(cycles(found)[0]["message"], UTIL, "one", "two")


# ---------- check <path> --base, the path without the layers ----------

APP = {"app/v.hpp": "struct V {};\n"}


def test_where_no_changed_file_under_the_path_takes_the_finding_there_is_a_record(tmp_path, monkeypatch, capsys):
    code, found = since(monkeypatch, capsys, _cpp(tmp_path, {**HEAD, **APP}, CHANGE), "app")
    said = [each["note"] for each in found["skips"] if CANNOT in each["note"]]
    assert cycles(found) == [] and code == 0, found
    assert said == [LINE.format(change="the changes since HEAD")
                    + "; no finding is made of it, since no changed file under app can take one"], found["skips"]


def test_a_changed_file_under_the_path_takes_the_finding(tmp_path, monkeypatch, capsys):
    repo = _cpp(tmp_path, {**HEAD, **APP}, {**CHANGE, "app/v.hpp": "struct V { int v; };\n"})
    code, found = since(monkeypatch, capsys, repo, "app")
    assert [(each["file"], each["severity"]) for each in cycles(found)] == [("app/v.hpp", "error")] and code == 1, found
    is_undetermined(cycles(found)[0]["message"], UTIL, "one", "two")


# ---------- the record at a commit ----------

def test_the_record_of_a_commit(tmp_path):
    from headrace import Headrace
    from headrace.cli_cycles import commit_findings, place_unread
    repo = _cpp(tmp_path, HEAD, CHANGE)
    guard = Headrace(str(repo))
    found = commit_findings(guard, repo, True)
    place_unread(guard, found)
    assert dict(found) == {} and len(found.cuts) == 1, (found, found.cuts)
    record = found.cuts[0]
    assert (record.cause, record.rule, record.checks, record.files) == (
        "error", "old side of the commit-time cycle step", ("dependency_cycle",), (UTIL,)), record
    assert record.note() == LINE.format(change="this commit") + COUNTED


def test_no_exemption_leaves_out_the_line_of_a_commit(tmp_path, monkeypatch, capsys):
    repo = _cpp(tmp_path, HEAD, CHANGE, RULES + exempt("one/**", "two/**"))
    passes_with_the_line(on(STAGED, monkeypatch, capsys, repo))


# ---------- files that cannot be determined beside layers that are counted as old ----------

RING = '#include "x.hpp"\n'  # two/util.hpp and one/x.hpp include each other
BOTH = {**INTO, UTIL: _bad(RING)}
MENDED = RING + "struct U {};\n"
FILES = "it cannot be determined whether one/x.hpp, two/util.hpp already depended on each other in a circular dependency before "


def test_a_commit_refuses_for_the_files_and_has_the_line_of_the_layers(tmp_path, monkeypatch, capsys):
    code, out = on(STAGED, monkeypatch, capsys, _cpp(tmp_path, BOTH, {UTIL: MENDED}))
    assert code == 1 and not CLOSES.search(out), out
    assert sum(FILES + "this commit" in line and COUNTED not in line for line in _lines(out)) == 1, out
    assert [line for line in _lines(out) if FILES not in line] == ["Skipped: " + LINE.format(change="this commit") + COUNTED], out


def test_check_base_refuses_for_the_files_and_for_the_layers(tmp_path, monkeypatch, capsys):
    code, found = since(monkeypatch, capsys, _cpp(tmp_path, BOTH, {UTIL: MENDED}))
    messages = sorted(each["message"] for each in cycles(found))
    assert len(messages) == 2 and code == 1 and {each["severity"] for each in cycles(found)} == {"error"}, found
    assert messages[0].startswith(FILES) and messages[1].startswith(LINE.format(change="the changes since HEAD")), messages


@pytest.mark.parametrize("tool", TOOLS)
def test_a_write_has_a_record_of_the_files_and_one_of_the_layers(tmp_path, tool):
    root = _cpp(tmp_path, BOTH)
    found = offer(root, tool, UTIL, MENDED)
    notes = [each["note"] for each in records(found)]
    assert passes(tool, found) and cycles(found) == [], found
    of_files, of_layers = ([note for note in notes if note.startswith(FILES) is kind] for kind in (True, False))
    assert len(of_files) == 1 and of_files[0].endswith(")" + NO_FINDING), notes
    assert len(of_layers) == 1 and "the layers one, two" in of_layers[0] and of_layers[0].endswith(")" + COUNTED), notes
    assert [line for line in found["skipped_checks"] if CANNOT in line] == notes, found["skipped_checks"]
    assert {each["rule"] for each in records(found)} == {"old side of the cycle step"}, notes


def test_two_such_cycles_in_one_write_have_a_record_each(tmp_path):
    """As at a commit, so that the sentence of each speaks of one cycle"""
    second = {"three/x2.hpp": '#include "util2.hpp"\n', "three/w2.hpp": "struct W {};\n", "four/z2.hpp": '#include "w2.hpp"\n',
              "four/util2.hpp": _bad(IN_DOUBT[0])}
    rules = RULES + "  - name: three\n    pattern: 'three/**'\n  - name: four\n    pattern: 'four/**'\n"
    found = offer(_cpp(tmp_path, {**HEAD, **second}, rules=rules), "check_new_code", "other/n.hpp", '#include "w.hpp"\n')
    notes = sorted(each["note"] for each in records(found))
    assert passes("check_new_code", found) and cycles(found) == [], found
    assert len(notes) == 2 and all(note.endswith(")" + COUNTED) for note in notes), notes
    assert "whether the layers four, three already" in notes[0] and "whether the layers one, two already" in notes[1], notes
    # each header may have given its layer a dependency on every other, so each sentence names both
    assert all(": four/util2.hpp, two/util.hpp could not be read as they were before this change (the first: " in note for note in notes)
    assert sorted(line for line in found["skipped_checks"] if CANNOT in line) == notes, found["skipped_checks"]


# ---------- a second file of the header's name: where the include leads when the header is passed over ----------

FIRST, SECOND, THIRD = (f"{root}/two/util.hpp" for root in ("include", "src", "lib"))  # in the order of the roots
TWOS = RULES.replace("'two/**'", "'**/two/**'")
NAMED_TWICE = {"CMakeLists.txt": INTO["CMakeLists.txt"], "one/x.hpp": '#include "two/util.hpp"\n', "one/w.hpp": "struct W {};\n",
               "src/two/z.hpp": '#include "w.hpp"\n', FIRST: _bad(GTEST), SECOND: "struct V {};\n"}
UNREAD_TOO = {**NAMED_TWICE, SECOND: _bad(GTEST), THIRD: "struct T {};\n"}


def _apart(rel):
    """The rules by which the file rel alone is of a third layer"""
    return TWOS.replace("layers:\n  - name: one", f"layers:\n  - name: three\n    pattern: '{rel}'\n  - name: one")


@both
@pytest.mark.parametrize("held", [GTEST, "struct U {};\n"], ids=["test code", "ordinary code"])
def test_a_cycle_that_a_second_file_of_the_layer_holds_too_is_old(tmp_path, monkeypatch, capsys, held, road):
    """The header read, as each of the two that it may be: one depends on two by the one file or by the other"""
    code, out = on(road, monkeypatch, capsys, _cpp(tmp_path, {**NAMED_TWICE, FIRST: held}, ELSEWHERE, TWOS))
    assert no_word(out) and code == 0, out


UNREAD_TWICE = pytest.mark.parametrize("head, unread", [(NAMED_TWICE, (FIRST,)), (UNREAD_TOO, (FIRST, SECOND))],
                                       ids=["unread", "both unread, a third read"])


@both
@UNREAD_TWICE
def test_open_n491_with_the_header_unread_it_cannot_be_determined(tmp_path, monkeypatch, capsys, head, unread, road):
    """OPEN, NOT RIGHT: N-491. The cycle is old whatever the header held (the test above). Due: no word, exit 0. To see that, one has
    to ask where the include leads with the header passed over, of an index with the files and the include roots of the old side;
    the roots of the one there is are read from the disk of now"""
    held_in_doubt(road, on(road, monkeypatch, capsys, _cpp(tmp_path, head, ELSEWHERE, TWOS)), unread)


@UNREAD_TWICE
def test_open_n491_so_it_is_before_a_write(tmp_path, head, unread):
    """OPEN, NOT RIGHT: N-491. Due: no record"""
    found = offer(_cpp(tmp_path, head, rules=TWOS), "check_new_code", "other/n.hpp", '#include "w.hpp"\n')
    assert passes("check_new_code", found), found
    says_it_once(found, unread, "one", "two", ending=COUNTED)


# The change adds, or takes away, a directory that is an include root by its name: with the header passed over, the include reaches a
# file of the layer two after the change, and before it nothing, or a file of the layer three. So the cycle may be new
ROOT_ADDED = {"app/one/x.hpp": '#include "../two/util.hpp"\n', "app/one/w.hpp": "struct W {};\n", "app/two/util.hpp": _bad(GTEST),
              "two/util.hpp": "struct V {};\n", "two/z.hpp": '#include "w.hpp"\n'}
ROOT_TAKEN = {"one/x.hpp": '#include "two/util.hpp"\n', "one/w.hpp": "struct W {};\n", FIRST: _bad(GTEST), SECOND: "struct V {};\n",
              THIRD: "struct T {};\n", "lib/two/z.hpp": '#include "w.hpp"\n'}
IN_DOUBT_STILL = {
    "of another layer": (NAMED_TWICE, ELSEWHERE, _apart(SECOND), (FIRST,)),
    "both unread, the third of another layer": (UNREAD_TOO, ELSEWHERE, _apart(THIRD), (FIRST, SECOND)),
    "both unread, and no third": ({**NAMED_TWICE, SECOND: _bad(GTEST)}, ELSEWHERE, TWOS, (FIRST, SECOND)),
    "test code": ({**NAMED_TWICE, SECOND: GTEST}, ELSEWHERE, TWOS, (FIRST,)),
    "added by the change": ({**INTO, "one/x.hpp": NAMED_TWICE["one/x.hpp"], FIRST: _bad(GTEST)}, {SECOND: "struct V {};\n"}, TWOS, (FIRST,)),
    "with a scope": (NAMED_TWICE, ELSEWHERE, TWOS + "scope: ['one/**', 'src/**', 'include/**', 'other/**']\n", (FIRST,)),
    "with a scope, added by the change": ({key: text for key, text in NAMED_TWICE.items() if key != SECOND}, {SECOND: "struct V {};\n"},
                                          TWOS + "scope: ['one/**', 'src/**', 'include/**']\n", (FIRST,)),
    "reached by a root that the change adds": (ROOT_ADDED, {"include/new.hpp": "struct N {};\n"},
                                               TWOS.replace("'one/**'", "'**/one/**'"), ("app/two/util.hpp",)),
    "reached by the loss of a root": (ROOT_TAKEN, {SECOND: None, **ELSEWHERE}, _apart(SECOND), (FIRST,)),
}


@both
@pytest.mark.parametrize("case", IN_DOUBT_STILL)
def test_a_second_file_that_does_not_hold_it_changes_nothing(tmp_path, monkeypatch, capsys, case, road):
    """What such a file gives may be of the change: with a scope the files, and always the include roots, are read from the disk of
    now (N-491)"""
    head, change, rules, unread = IN_DOUBT_STILL[case]
    repo = _cpp(tmp_path, head, change, rules)
    for rel in (rel for rel, text in change.items() if text is None):  # git takes the empty directories away
        (repo / rel).parent.rmdir()
        (repo / rel).parent.parent.rmdir()
    held_in_doubt(road, on(road, monkeypatch, capsys, repo), unread)


# ---------- pins: what does not change ----------

CERTAIN = {**HEAD, "one/y.hpp": '#include "z.hpp"\n'}  # one depends on two by an include of a header that was read, too


@both
def test_a_cycle_that_another_include_holds_too_has_no_word(tmp_path, monkeypatch, capsys, road):
    code, out = on(road, monkeypatch, capsys, _cpp(tmp_path, CERTAIN, CHANGE))
    assert no_word(out) and code == 0, out


def test_nor_has_a_write(tmp_path):
    written_with_no_word(_cpp(tmp_path, CERTAIN), *IN_DOUBT[1:])


@both
def test_a_cycle_that_the_old_side_as_it_was_read_lacks_stays_refused(tmp_path, monkeypatch, capsys, road):
    """two depends on one by the change alone, or did so by what the header held: the designer's answer of 2026-12-27"""
    repo = _cpp(tmp_path, {**HEAD, HELD: "struct Z {};\n"}, {HELD: INTO[HELD]})
    refused(on(road, monkeypatch, capsys, repo), UTIL, "one", "two")


@both
def test_a_certainly_new_cycle_through_them_is_found(tmp_path, monkeypatch, capsys, road):
    """three was read, and depended on nothing"""
    repo = _cpp(tmp_path, {**HEAD, "three/t.hpp": "struct T {};\n", "one/k.hpp": "struct K {};\n"},
                {"three/t.hpp": '#include "w.hpp"\n', "one/k.hpp": '#include "t.hpp"\n'},
                RULES + "  - name: three\n    pattern: 'three/**'\n")
    code, out = on(road, monkeypatch, capsys, repo)
    assert CLOSES.search(out) and _lines(out) == [] and code == 1, out


@both
@pytest.mark.parametrize("rules", [RULES.replace("  layers: true\n", "  enabled: true\n"),
                                   RULES.replace("  layers: true\n", "  layers: true\n  commits: false\n")],
                         ids=["layers off", "commits: false"])
def test_switched_off_it_has_no_word(tmp_path, monkeypatch, capsys, rules, road):
    code, out = on(road, monkeypatch, capsys, _cpp(tmp_path, HEAD, CHANGE, rules))
    assert no_word(out) and code == 0, out


def test_with_the_layers_off_a_write_has_no_word(tmp_path):
    written_with_no_word(_cpp(tmp_path, HEAD, rules=RULES.replace("  layers: true\n", "  enabled: true\n")), *IN_DOUBT[1:])


def test_an_exemption_of_the_written_file_covers_its_record(tmp_path):
    written_with_no_word(_cpp(tmp_path, HEAD, rules=RULES + exempt(UTIL)), *IN_DOUBT[1:])


SCOPE = "scope: ['one/**', 'two/z.hpp']\n"


@both
def test_with_the_header_outside_the_scope_it_has_no_word(tmp_path, monkeypatch, capsys, road):
    """A stated limit (ledger row N-491): the layers count the include into it, and the header is not known as unread"""
    code, out = on(road, monkeypatch, capsys, _cpp(tmp_path, HEAD, CHANGE, RULES + SCOPE))
    assert no_word(out) and code == 0, out


def test_nor_has_a_write_with_that_scope(tmp_path):
    written_with_no_word(_cpp(tmp_path, HEAD, rules=RULES + SCOPE), *IN_DOUBT[1:])
