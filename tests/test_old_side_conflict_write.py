"""Code about to be written while a file on the disk holds a whole conflict of an unfinished merge (ledger row N-459; the
designer's letter of 2026-12-28, section 3): such a text cannot tell what the file held before, so a cycle through a file in
conflict cannot be determined, and the file is written with one record. A cycle with no file in conflict is judged as ever.
The inputs have the numbers of the row's table (conflict_texts.case)."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

import headrace
from conflict_texts import JAVASCRIPT, LANGUAGES, PYTHON, case, conflict, in_strings
from cycle_commits import git, git_env  # noqa: F401  (git_env: a fixture)
from headrace import Headrace
from headrace.scanner import ProjectScanner
from headrace.source_decoding import whole_conflict
from old_side_unread import (BASE, BOTH, CANNOT, CLOSES, COUNTED, NO_FINDING, NOT_TOLD, STAGED, TOOLS, commit, cycles, fn, is_new,
                             is_undetermined, judged, no_word, offer, passes, project, put, records, refused_as_new, written_with_the_record)
from test_old_side_unread_layers import IN_DOUBT, INTO, NOT_UTF_8, RULES, _bad

pytestmark = pytest.mark.usefixtures("git_env")
tools = pytest.mark.parametrize("tool", TOOLS)
TWO = ("check_new_code", "safe_write")
two_tools = pytest.mark.parametrize("tool", TWO)
JS, js = "javascript", JAVASCRIPT.file
AT_ERROR = "dependency_cycles:\n  severity: error\n"


def _on_disk(tmp_path, files, language=JS, rules="", name="repo"):
    """A repository whose disk holds these files, some of them in conflict"""
    return project(tmp_path, files, language=language, rules=rules, name=name)


def _reason(text, language):
    first, last = whole_conflict(text, language)
    return f"(a merge conflict stands in it, lines {first} to {last})"


def _recorded(root, tool, rel, text, marked, *files, language=JS):
    """The write takes place with one record that names the file in conflict and where the conflict stands"""
    reason = _reason((root / marked).read_text(encoding="utf-8"), language)
    found = written_with_the_record(root, tool, rel, text, marked, *files, form=NOT_TOLD)
    assert reason in records(found)[0]["note"], records(found)
    return found


def _silent(root, tool, rel, text):
    found = offer(root, tool, rel, text)
    assert passes(tool, found) and no_word(found), found


def _case_is_recorded(tmp_path, tool, language, number):
    files, rel, text, marked, group = case(language, number)
    language = LANGUAGES[language].language
    _recorded(_on_disk(tmp_path, files, language), tool, rel, text, marked, *group, language=language)


# ---------- the inputs of the table: a record in the place of main's silence ----------

@tools
def test_a_cycle_that_neither_branch_held_is_written_with_the_record(tmp_path, tool):
    """Input 1. The text offered has the imports of the marked text, so main compares nothing"""
    _case_is_recorded(tmp_path, tool, JS, "1")


def test_the_whole_record_of_one_file_in_conflict(tmp_path):
    """The words that the designer asked for on 2026-12-28 (section 3 of his letter on batch fourteen, its second point): the scan reads the file, so
    that no read failed"""
    files, rel, text, _, _ = case(JS, "1")
    assert [each["note"] for each in records(offer(_on_disk(tmp_path, files), "check_new_code", rel, text))] == [
        "it cannot be determined whether src/a.js, src/c.js already depended on each other in a circular dependency before this change: "
        "what src/a.js held before this change cannot be determined (a merge conflict stands in it, lines 2 to 6); no finding is made "
        "of it"]


@two_tools
@pytest.mark.parametrize("language", ["typescript", "go"])
def test_so_it_is_in_the_other_languages_that_read_both_sides(tmp_path, language, tool):
    _case_is_recorded(tmp_path, tool, language, "1")


@two_tools
@pytest.mark.parametrize("language, number", [
    *((language, number) for language in (JS, "typescript", "go") for number in ("4", "6", "7", "8", "9", "12")),
    *((language, number) for language in (JS, "typescript") for number in ("10", "11"))])
def test_a_resolution_is_written_with_the_record(tmp_path, language, number, tool):
    """Input 6 was the test test_open_n459_so_it_does_before_a_write of tests/test_old_side_unread_limits.py"""
    _case_is_recorded(tmp_path, tool, language, number)


@two_tools
@pytest.mark.parametrize("language", [JS, "typescript", "go"])
@pytest.mark.parametrize("number", ["3", "5"])
def test_a_refusal_that_becomes_a_record(tmp_path, language, number, tool):
    """THE ACCEPTED COST (the designer's letter, section 3): main refuses input 3, rightly, and input 5"""
    _case_is_recorded(tmp_path, tool, language, number)


@tools
def test_marks_in_the_strings_of_a_python_file(tmp_path, tool):
    """Input 8. Python reads the file, with the imports of both sides"""
    _case_is_recorded(tmp_path, tool, "python", "8")


@two_tools
@pytest.mark.parametrize("number", ["1", "4", "9", "3", "5", "6", "7", "8", "10", "11", "12"])
def test_cpp_headers(tmp_path, number, tool):
    _case_is_recorded(tmp_path, tool, "cpp", number)


# ---------- further forms of a conflict, in JavaScript ----------

BESIDE = JAVASCRIPT.beside(b=["a"], c=["a"])


@two_tools
def test_marks_inside_an_import_of_several_lines(tmp_path, tool):
    """Both sides hold the cycle of a and b, and main reads the import of neither: it refuses a harmless text"""
    end = "} from './b.js';\nexport const xa = 0;\n"
    root = _on_disk(tmp_path, {**BESIDE, "src/a.js": "import {\n" + conflict("  p,\n", "  r,\n") + end})
    _recorded(root, tool, "src/a.js", "import {\n  p,\n" + end, "src/a.js", "src/a.js", "src/b.js")


@two_tools
def test_an_import_that_the_base_part_alone_shows(tmp_path, tool):
    """Marks of three parts: both sides dropped the import of b"""
    held = conflict("import './z.js';\n", "import './y.js';\n", parent=JAVASCRIPT.imports("b")) + JAVASCRIPT.body(0)
    root = _on_disk(tmp_path, {**BESIDE, "src/a.js": held})
    text = "import './z.js';\n" + js("a", "b")
    _recorded(root, tool, "src/a.js", text, "src/a.js", "src/a.js", "src/b.js")


@two_tools
def test_two_files_in_conflict_are_both_named(tmp_path, tool):
    marked = JAVASCRIPT.whole(JAVASCRIPT.imports("a"), conflict(JAVASCRIPT.body(1, "c"), JAVASCRIPT.body(2, "c")))
    root = _on_disk(tmp_path, {"src/a.js": JAVASCRIPT.round_body("c"), "src/c.js": marked})
    found = written_with_the_record(root, tool, "src/a.js", js("a", "c", number=2), ["src/a.js", "src/c.js"], "src/a.js", "src/c.js",
                                    form=NOT_TOLD)
    assert records(found)[0]["note"].endswith(
        ": what src/a.js, src/c.js held before this change cannot be determined (the first: a merge conflict stands in it, lines 2 "
        "to 6)" + NO_FINDING), records(found)


HALF_COMMENTED = conflict("/* off since 2025\n", "/* off since 2026\n") + JAVASCRIPT.imports("c") + "*/\n" + JAVASCRIPT.body(1)


@two_tools
def test_an_import_that_both_sides_had_commented_out(tmp_path, tool):
    """A COST of the kind of input 3: main refuses it, rightly. The opener of the comment stands inside the marks"""
    root = _on_disk(tmp_path, {**BESIDE, "src/a.js": HALF_COMMENTED})
    _recorded(root, tool, "src/a.js", js("a", "c", number=1), "src/a.js", "src/a.js", "src/c.js")


@two_tools
def test_a_write_to_another_file_while_the_conflict_stands_in_a_cycle(tmp_path, tool):
    """THE LETTER OF HIS SCOPE, told to the designer: the cycle of a and b runs through a file in conflict, so each write that
    changes an import has the record while the conflict stands, also one that does not touch the cycle"""
    root = _on_disk(tmp_path, {**JAVASCRIPT.beside(b=["a"], d=[], z=[]), "src/a.js": JAVASCRIPT.round_body("b")})
    _recorded(root, tool, "src/z.js", js("z", "d"), "src/a.js", "src/a.js", "src/b.js")


@tools
def test_one_of_two_conflicts_resolved(tmp_path, tool):
    second = conflict("export const more = 1;\n", "export const more = 2;\n")
    root = _on_disk(tmp_path, {**BESIDE, "src/a.js": JAVASCRIPT.round_body("c") + second})
    _recorded(root, tool, "src/a.js", js("a", "c", number=2) + second, "src/a.js", "src/a.js", "src/c.js")


# ---------- the layers: judged exactly as with no such rule ----------

LAYERS = "dependency_cycles:\n  layers: true\nlayers:\n" + "".join(
    f"  - name: {name}\n    pattern: '{name}/**'\n" for name in ("one", "two", "three"))


def _names(name, *paths):
    return "".join(f"import '../{path}.js';\n" for path in paths) + f"export const {name} = 1;\n"


@tools
def test_open_the_record_names_the_files_alone(tmp_path, tool):
    """OPEN: input 1, whose files lie in two layers. The cycle of the layers counts as old, by the imports of both sides, and has no
    word. Due: with the step for the layers, that it cannot be determined"""
    held = "import '../two/c.js';\n" + conflict("export const a = 1;\n", "export const a = 2;\n")
    root = _on_disk(tmp_path, {"one/a.js": held, "two/c.js": _names("c", "one/a")}, rules=LAYERS)
    found = _recorded(root, tool, "one/a.js", "import '../two/c.js';\nexport const a = 2;\n", "one/a.js", "one/a.js", "two/c.js")
    assert "layer" not in records(found)[0]["note"], records(found)


@tools
def test_open_a_cycle_of_layers_is_refused_beside_the_record_of_its_files(tmp_path, tool):
    """OPEN: input 3, each file in a layer of its own. The files have the record; the layers are refused by name, so the write
    is. Due: with the step for the layers, one record"""
    held = "import '../two/b.js';\n" + conflict("export const a = 1;\n", "export const a = 2;\n")
    root = _on_disk(tmp_path, {"one/a.js": held, "two/b.js": _names("b", "one/a"), "three/c.js": _names("c", "one/a")}, rules=LAYERS)
    found = offer(root, tool, "one/a.js", "import '../two/b.js';\nimport '../three/c.js';\nexport const a = 2;\n")
    assert not passes(tool, found) and [each["message"] for each in cycles(found)] == [
        "this change closes a circular dependency between layers: one -> three -> one (one cycle of a group of 3 layers that "
        "depend on each other)"], found
    assert len(records(found)) == 1 and "layer" not in records(found)[0]["note"], records(found)
    assert "whether one/a.js, three/c.js, two/b.js already depended" in records(found)[0]["note"], records(found)


@tools
def test_a_cycle_of_layers_with_no_file_in_conflict_is_refused_as_ever(tmp_path, tool):
    """one/x.js and two/y.js close a cycle, and both reach three/m.js, which is in conflict: neither group holds it"""
    held = conflict("export const m = 1;\n", "export const m = 2;\n")
    root = _on_disk(tmp_path, {"one/x.js": _names("x", "two/y"), "two/y.js": _names("y", "three/m"), "three/m.js": held},
                    rules=LAYERS)
    found = offer(root, tool, "two/y.js", _names("y", "three/m", "one/x"))
    assert not passes(tool, found) and records(found) == [], found
    files, layers = cycles(found)
    is_new(files, "two/y.js", 2, "two/y.js", "one/x.js")
    assert "between layers: two -> one -> two" in layers["message"] and CLOSES.search(layers["message"]), layers


# two/m.js is in conflict round its body; two/y.js gains an import of one/z.js, which makes two depend on one
MARKED_M = conflict("export const m = 1;\n", "export const m = 2;\n")
BESIDE_M = {"one/z.js": _names("z"), "two/w.js": _names("w"), "two/y.js": _names("y")}


@tools
@pytest.mark.parametrize("path", ["two/w", "two/m"], ids=["by a file without marks", "by the file in conflict, as a target"])
def test_a_cycle_of_layers_that_files_without_marks_make_is_refused_as_ever(tmp_path, tool, path):
    """one/x.js was read whole, so its import is certain, also where it leads to two/m.js"""
    root = _on_disk(tmp_path, {**BESIDE_M, "one/x.js": _names("x", path), "two/m.js": MARKED_M}, rules=LAYERS)
    found = offer(root, tool, "two/y.js", _names("y", "one/z"))
    assert not passes(tool, found) and len(cycles(found)) == 1 and records(found) == [], found
    assert cycles(found)[0]["message"] == "this change closes a circular dependency between layers: two -> one -> two"


MARKED_X = conflict("export const x = 1;\n", "export const x = 2;\n")


@two_tools
def test_open_a_cycle_of_layers_that_needs_an_import_of_the_file_in_conflict(tmp_path, tool):
    """OPEN: two depends on one already, and one/x.js, in conflict, alone makes one depend on two. Refused by name, and no file
    of it lies in a cycle of files. Due: with the step for the layers, the record"""
    root = _on_disk(tmp_path, {**BESIDE_M, "two/y.js": _names("y", "one/z"), "one/x.js": MARKED_X}, rules=LAYERS)
    found = offer(root, tool, "one/x.js", _names("x", "two/w"))
    assert not passes(tool, found) and len(cycles(found)) == 1 and records(found) == [], found
    assert cycles(found)[0]["message"] == "this change closes a circular dependency between layers: one -> two -> one"


@two_tools
def test_a_cycle_of_layers_that_no_text_of_the_file_in_conflict_supplies(tmp_path, tool):
    """As input 2: two depended on nothing, whatever one/x.js held, so the cycle is certainly new"""
    root = _on_disk(tmp_path, {**BESIDE_M, "one/x.js": "import '../two/w.js';\n" + MARKED_X}, rules=LAYERS)
    found = offer(root, tool, "two/y.js", _names("y", "one/z"))
    assert not passes(tool, found) and records(found) == [] and len(cycles(found)) == 1, found
    assert cycles(found)[0]["message"] == "this change closes a circular dependency between layers: two -> one -> two"


# two/m.hpp is a test by what it holds, and one/x.hpp, which is none, passes over it: one depends on nothing
A_TEST = {"two/m.hpp": "#include <gtest/gtest.h>\n" + conflict("struct M {};\n", "struct M { int m; };\n"),
          "one/x.hpp": '#include "../two/m.hpp"\n', "one/z.hpp": "struct Z {};\n", "one/w.hpp": "struct W {};\n",
          "two/y.hpp": '#include "../one/z.hpp"\n', "two/k.hpp": "struct K {};\n"}


@tools
def test_a_cpp_test_in_conflict_does_not_make_a_new_cycle_of_layers_old(tmp_path, tool):
    """With no symbols two/m.hpp would be no test any more, and the include of one/x.hpp would reach it"""
    found = offer(_on_disk(tmp_path, A_TEST, "cpp", LAYERS), tool, "one/w.hpp", '#include "../two/k.hpp"\nstruct W {};\n')
    assert not passes(tool, found) and len(cycles(found)) == 1, found
    assert cycles(found)[0]["message"] == "this change closes a circular dependency between layers: one -> two -> one"
    assert records(found) == [], found


def _include(name, *paths):
    return "".join(f'#include "../{path}.hpp"\n' for path in paths) + f"struct {name.upper()} {{ int v[1]; }};\n"


def _a_test(*paths):
    """The text of one/m.hpp, in conflict round its body and a test by its include of a test framework alone"""
    return "#include <gtest/gtest.h>\n" + "".join(f'#include "../{path}.hpp"\n' for path in paths) + conflict(
        "struct M { int v[1]; };\n", "struct M { int v[2]; };\n")


@tools
def test_an_include_of_a_cpp_test_in_conflict_does_not_hide_a_new_cycle_of_layers(tmp_path, tool):
    """one/x.hpp closes one -> three -> one, which no file in conflict makes. two/w.hpp includes one/m.hpp, which is a test, so
    that main passes the include over: two does not depend on one"""
    root = _on_disk(tmp_path, {
        "one/m.hpp": _a_test(), "one/x.hpp": _include("x", "two/y"), "one/q.hpp": _include("q"), "two/y.hpp": _include("y"),
        "two/w.hpp": _include("w", "one/m"), "three/z.hpp": _include("z", "one/q"), "three/t.hpp": _include("t")}, "cpp", LAYERS)
    found = offer(root, tool, "one/x.hpp", _include("x", "two/y", "three/t"))
    assert not passes(tool, found) and [each["message"].split(" (one cycle")[0] for each in cycles(found)] == [
        "this change closes a circular dependency between layers: one -> three -> one"] and records(found) == [], found


@two_tools
def test_a_cycle_of_layers_that_is_named_is_one_that_exists(tmp_path, tool):
    """two/y.hpp includes one/m.hpp, a test in conflict, which main passes over: two -> one is no dependency"""
    root = _on_disk(tmp_path, {
        "one/m.hpp": _a_test("two/y", "three/z"), "one/x.hpp": _include("x", "two/y", "two/w"), "two/y.hpp": _include("y", "one/m"),
        "two/w.hpp": _include("w"), "three/z.hpp": _include("z", "one/x")}, "cpp", LAYERS)
    found = offer(root, tool, "two/y.hpp", _include("y", "one/m", "three/z"))
    assert not passes(tool, found), found
    named = [each["message"] for each in cycles(found) if "between layers" in each["message"]]
    assert len(named) == 1 and named[0].endswith("between layers: two -> three -> one -> two") and records(found) == [], found


# ---------- a cycle with no file in conflict: judged as ever ----------

REACHED = {"src/x.js": js("x", "y"), "src/y.js": js("y", "m"), "src/m.js": JAVASCRIPT.round_body()}


@tools
def test_a_cycle_of_two_files_that_both_reach_the_conflict_is_refused_as_ever(tmp_path, tool):
    """The designer: "only cycles through a file in conflict; a cycle with no file in conflict judged as today". m.js may have
    imported x.js, so that x -> y -> m -> x may be old, and that is not asked"""
    refused_as_new(_on_disk(tmp_path, REACHED), tool, "src/y.js", js("y", "m", "x"), 2, "src/y.js", "src/x.js")


@tools
def test_two_groups_of_one_project_have_each_its_own_answer(tmp_path, tool):
    """a and c, of which a is in conflict: the record. x and y, which both reach a: refused by name. In one answer"""
    files = {**JAVASCRIPT.beside(c=["a"], x=["y"], y=["a"]), "src/a.js": JAVASCRIPT.round_body("c")}
    found = offer(_on_disk(tmp_path, files), tool, "src/y.js", js("y", "a", "x"))
    assert not passes(tool, found) and len(cycles(found)) == 1 and len(records(found)) == 1, found
    is_new(cycles(found)[0], "src/y.js", 2, "src/y.js", "src/x.js")
    note = records(found)[0]["note"]
    assert "whether src/a.js, src/c.js already depended" in note and _reason(files["src/a.js"], JS) in note, note


INNER = {"src/m.js": JAVASCRIPT.round_body("x"), "src/x.js": js("x", "m"), "src/y.js": js("y", "x")}


@tools
def test_a_new_cycle_without_marks_inside_a_group_that_holds_the_conflict(tmp_path, tool):
    """The designer's word is "cycle": x -> y -> x holds no file in conflict and is refused by name, though m, which is in
    conflict, lies in one group with both. That group cannot be determined, and its record stands beside the refusal"""
    found = offer(_on_disk(tmp_path, INNER), tool, "src/x.js", js("x", "m", "y"))
    assert not passes(tool, found) and len(cycles(found)) == 1, found
    is_new(cycles(found)[0], "src/x.js", 2, "src/x.js", "src/y.js")
    assert "src/x.js -> src/y.js -> src/x.js (one cycle of a group of 3 files that depend on each other)" in cycles(found)[0]["message"]


@two_tools
def test_the_record_stands_beside_that_refusal(tmp_path, tool):
    found = offer(_on_disk(tmp_path, INNER), tool, "src/x.js", js("x", "m", "y"))
    assert not passes(tool, found) and len(cycles(found)) == 1 and len(records(found)) == 1, found
    note = records(found)[0]["note"]
    assert "whether src/m.js, src/x.js, src/y.js already depended" in note and _reason(INNER["src/m.js"], JS) in note, note


@two_tools
def test_a_cycle_without_marks_that_main_holds_for_old_is_not_refused(tmp_path, tool):
    """The control: as main reads the old side, x and y lie in one group already, by way of m. The record alone"""
    root = _on_disk(tmp_path, {**INNER, "src/m.js": JAVASCRIPT.round_body("x", "y")})
    text = js("x", "m", "y")
    _recorded(root, tool, "src/x.js", text, "src/m.js", "src/m.js", "src/x.js", "src/y.js")


@two_tools
def test_a_conflict_that_the_cycle_does_not_reach(tmp_path, tool):
    root = _on_disk(tmp_path, {"src/x.js": js("x", "y"), "src/y.js": js("y"), "src/m.js": JAVASCRIPT.round_body("x")})
    refused_as_new(root, tool, "src/y.js", js("y", "x"), 1, "src/y.js", "src/x.js")


@two_tools
def test_an_old_cycle_beside_a_conflict_has_no_word(tmp_path, tool):
    files = {**JAVASCRIPT.beside(d=["e"], e=["d"], f=[]), "src/m.js": JAVASCRIPT.round_body("d")}
    _silent(_on_disk(tmp_path, files), tool, "src/d.js", js("d", "e", "f"))


GO = LANGUAGES["go"]


@two_tools
def test_two_go_files_that_both_reach_the_conflict_are_refused_as_ever(tmp_path, tool):
    root = _on_disk(tmp_path, {**GO.beside(x=["y"], y=["m"]), "m/m.go": GO.round_body().replace("package a", "package m")}, "go")
    refused_as_new(root, tool, "y/y.go", GO.file("y", "m", "x"), 5, "y/y.go", "x/x.go")


@two_tools
def test_a_new_go_cycle_without_marks_inside_a_group_that_holds_the_conflict(tmp_path, tool):
    held = GO.round_body("x").replace("package a", "package m")
    found = offer(_on_disk(tmp_path, {**GO.beside(x=["m"], y=["x"]), "m/m.go": held}, "go"), tool, "x/x.go", GO.file("x", "m", "y"))
    assert not passes(tool, found) and len(cycles(found)) == 1 and len(records(found)) == 1, found
    is_new(cycles(found)[0], "x/x.go", 5, "x/x.go", "y/y.go")
    note = records(found)[0]["note"]
    assert "whether m/m.go, x/x.go, y/y.go already depended" in note and _reason(held, "go") in note, note


@two_tools
def test_a_cycle_of_layers_that_go_files_without_marks_make_is_refused_as_ever(tmp_path, tool):
    """m, in conflict, lies in the layer two, and the cycle one -> two -> one is made by x and y"""
    rules = ("dependency_cycles:\n  layers: true\nlayers:\n  - name: one\n    pattern: 'x/**, z/**'\n"
             "  - name: two\n    pattern: 'y/**, m/**, w/**'\n")
    root = _on_disk(tmp_path, {**GO.beside(x=["w"], w=[], y=[], z=[]), "m/m.go": GO.round_body().replace("package a", "package m")},
                    "go", rules)
    found = offer(root, tool, "y/y.go", GO.file("y", "z"))
    assert not passes(tool, found) and records(found) == [], found
    assert [each["message"] for each in cycles(found)] == ["this change closes a circular dependency between layers: two -> one -> two"]


@two_tools
def test_two_new_cycles_without_marks_inside_one_group_that_holds_the_conflict(tmp_path, tool):
    """x -> y -> x and x -> w -> x: one refusal, which names the first by path, and the record of the whole group"""
    found = offer(_on_disk(tmp_path, {**INNER, "src/w.js": js("w", "x")}), tool, "src/x.js", js("x", "m", "y", "w"))
    assert not passes(tool, found) and len(cycles(found)) == 1 and len(records(found)) == 1, found
    is_new(cycles(found)[0], "src/x.js", 3, "src/x.js", "src/w.js")
    assert "whether src/m.js, src/w.js, src/x.js, src/y.js already depended" in records(found)[0]["note"], records(found)


@two_tools
def test_so_it_is_with_the_marks_round_the_imports(tmp_path, tool):
    held = JAVASCRIPT.round_imports(["x"], [])
    found = offer(_on_disk(tmp_path, {**INNER, "src/m.js": held}), tool, "src/x.js", js("x", "m", "y"))
    assert not passes(tool, found) and len(cycles(found)) == 1 and len(records(found)) == 1, found
    is_new(cycles(found)[0], "src/x.js", 2, "src/x.js", "src/y.js")
    assert _reason(held, JS) in records(found)[0]["note"], records(found)


TWO_LANGUAGES = {"a.py": fn("one", "b", broken=True), "b.py": fn("two", "a"), "src/m.js": JAVASCRIPT.round_body("n"),
                 "src/n.js": js("n", "m"), "src/d.js": js("d")}


@two_tools
def test_an_unread_python_file_and_a_javascript_file_in_conflict(tmp_path, tool):
    """A write that repairs a.py has both cycles in the after-graph: one record, which names the two groups apart"""
    found = offer(_on_disk(tmp_path, TWO_LANGUAGES, "[javascript, python]"), tool, "a.py", fn("one", "b"))
    assert passes(tool, found) and cycles(found) == [] and len(records(found)) == 1, found
    note = records(found)[0]["note"]
    assert "whether a.py, b.py, or src/m.js, src/n.js already depended" in note, note
    assert ": a.py could not be read as it was before this change (SyntaxError: " in note, note
    assert note.endswith("), and what src/m.js held before this change cannot be determined (a merge conflict stands in it, lines "
                         "2 to 6)" + NO_FINDING), note


@two_tools
def test_a_write_beside_them_names_the_cycle_that_can_be_seen_alone(tmp_path, tool):
    """a.py is unread on both sides, so its cycle is not seen, and no word names it"""
    root = _on_disk(tmp_path, TWO_LANGUAGES, "[javascript, python]")
    found = _recorded(root, tool, "src/n.js", js("n", "m", "d"), "src/m.js", "src/m.js", "src/n.js")
    assert "a.py" not in records(found)[0]["note"], records(found)


# ---------- an unread C++ header and a file in conflict in one project, with the layers (ledger row N-439, matter C) ----------

N_ONE, N_TWO = "struct N { int v[1]; };\n", "struct N { int v[2]; };\n"
UNREAD_BESIDE = {**INTO, "two/util.hpp": _bad(IN_DOUBT[0]), "other/n.hpp": conflict(N_ONE, N_TWO)}
OF_THE_LAYERS = ("it cannot be determined whether the layers one, two already depended on each other in a circular dependency between "
                 "layers before this change: two/util.hpp could not be read as it was before this change "
                 f"({NOT_UTF_8}){COUNTED}")


@two_tools
def test_a_resolution_with_its_imports_as_they_were_beside_an_unread_header(tmp_path, tool):
    """The write is compared, since other/n.hpp was in conflict, and the cycle of the layers is counted as old and named"""
    root = _on_disk(tmp_path, UNREAD_BESIDE, "cpp", RULES)
    found = offer(root, tool, "other/n.hpp", N_TWO)
    assert passes(tool, found) and cycles(found) == [], found
    assert [each["note"] for each in records(found)] == [OF_THE_LAYERS], records(found)


@two_tools
def test_a_resolution_that_closes_a_cycle_of_files_beside_an_unread_header(tmp_path, tool):
    """Two records: that of the files, where two/util.hpp may have included every header, and that of the layers as it is above"""
    files = {**UNREAD_BESIDE, "other/m.hpp": '#include "n.hpp"\nstruct M {};\n'}
    found = offer(_on_disk(tmp_path, files, "cpp", RULES), tool, "other/n.hpp", '#include "m.hpp"\n' + N_TWO)
    assert passes(tool, found) and cycles(found) == [] and len(records(found)) == 2, found
    of_files, of_layers = [each["note"] for each in records(found)]
    assert of_layers == OF_THE_LAYERS, of_layers
    assert "whether other/m.hpp, other/n.hpp already depended" in of_files and of_files.endswith(")" + NO_FINDING), of_files
    is_undetermined(of_files, ("two/util.hpp", "other/n.hpp"), "other/m.hpp", "other/n.hpp", way_out="", form=BOTH)
    assert of_files.endswith(
        f": two/util.hpp could not be read as it was before this change ({NOT_UTF_8}), and what other/n.hpp held before this change "
        "cannot be determined (a merge conflict stands in it, lines 1 to 5)" + NO_FINDING), of_files


# ---------- a real merge, a stored scan, no repository ----------

def _merge(tmp_path, texts, before, ours, theirs, how=("merge", "other")):
    """The disk that git leaves where the branch other cannot be merged into ours"""
    root = project(tmp_path, before, language=texts.language)
    for branch, files in (("other", theirs), ("ours", ours)):
        git(root, "checkout", "-q", "-b", branch, *(() if branch == "other" else ("other~1",)))
        put(root, files)
        commit(root, branch)
    done = subprocess.run(["git", "-C", str(root), *how], capture_output=True, text=True)
    assert done.returncode == 1 and git(root, "diff", "--name-only", "--diff-filter=U").split() == [texts.place("a")], done
    return root


GAP = "".join(f"export const gap{n} = {n};\n" for n in range(5))


def test_the_marks_that_git_writes_in_a_merge(tmp_path):
    """Input 1: git took their import of a into c, and set marks in a"""
    def a(number, *names):
        return JAVASCRIPT.imports(*names) + GAP + JAVASCRIPT.body(number)
    root = _merge(tmp_path, JAVASCRIPT, {"src/a.js": a(0), **JAVASCRIPT.beside(b=["a"], c=[])}, {"src/a.js": a(1, "c")},
                  {"src/a.js": a(2), "src/c.js": js("c", "a")})
    _recorded(root, "check_new_code", "src/a.js", a(2, "c"), "src/a.js", "src/a.js", "src/c.js")


def test_the_marks_that_git_writes_in_the_strings_of_a_python_file(tmp_path):
    """Input 8"""
    def a(year, name):
        return f'"""\nCopyright {year}\n"""\nimport {name}\nNOTES = """\nNotes of {year}\n"""\n\n\n' + PYTHON.body(0)
    root = _merge(tmp_path, PYTHON, {"a.py": a(2024, "os"), **PYTHON.beside(b=["a"], c=["a"])}, {"a.py": a(2025, "b")},
                  {"a.py": a(2026, "c")})
    _recorded(root, "check_new_code", "a.py", a(2026, "c"), "a.py", "a.py", "c.py", language="python")


def test_the_marks_that_git_writes_in_a_cherry_pick(tmp_path):
    """Input 12"""
    def a(number, *names):
        return JAVASCRIPT.imports(*names) + GAP + JAVASCRIPT.body(number)
    root = _merge(tmp_path, JAVASCRIPT, {"src/a.js": a(0, "b"), **BESIDE}, {"src/a.js": a(1, "b")}, {"src/a.js": a(2, "b", "c")},
                  how=("cherry-pick", "other"))
    _recorded(root, "check_new_code", "src/a.js", a(2, "b", "c"), "src/a.js", "src/a.js", "src/b.js", "src/c.js")


@two_tools
def test_a_directory_without_a_repository(tmp_path, tool):
    files, rel, text, marked, group = case(JS, "1")
    put(tmp_path, {**files, ".headrace/rules.yaml": "language: javascript\n"})
    _recorded(tmp_path, tool, rel, text, marked, *group)


@two_tools
def test_a_file_in_conflict_that_another_process_scanned(tmp_path, monkeypatch, tool):
    files, rel, text, marked, group = case(JS, "9")
    root = _on_disk(tmp_path, files)
    for name in files:
        os.utime(root / name, (1_600_000_000, 1_600_000_000))
    env = dict(os.environ, PYTHONPATH=str(Path(headrace.__file__).resolve().parents[1]))
    subprocess.run([sys.executable, "-m", "headrace", "check", "."], cwd=root, env=env, capture_output=True, timeout=120)
    read, parse = [], ProjectScanner.parse_path
    monkeypatch.setattr(ProjectScanner, "parse_path", lambda self, path, *more: read.append(path) or parse(self, path, *more))
    _recorded(root, "check_new_code", rel, text, marked, *group)
    assert read == []
    if tool == "safe_write":
        _recorded(root, tool, rel, text, marked, *group)


def test_the_question_changes_nothing_of_the_scan_that_is_held(tmp_path):
    """One session asks twice: the old side is made of copies"""
    files, rel, text, marked, group = case(JS, "4")
    guard = Headrace(str(_on_disk(tmp_path, files)))
    guard.project_map
    held = guard._scanner.held_infos()[marked]
    before = (held.imports[:], held.functions[:], held.conflict, held.parse_error)
    answers = [guard.check_new_code(rel, text) for _ in range(2)]
    notes = [[record.note() for record in found.skips if CANNOT in record.note()] for found in answers]
    assert len(notes[0]) == 1 and notes[0] == notes[1], notes
    assert guard._scanner.held_infos()[marked] is held
    assert (held.imports, held.functions, held.conflict, held.parse_error) == before and held.imports


@two_tools
def test_a_neighbour_in_conflict_that_the_file_already_reached(tmp_path, tool):
    """x imports m, which is in conflict and imports x, and so does y; the write gives x an import of y. m may have imported y, so
    the longer cycle by way of y may be old: the record alone, where main refuses"""
    root = _on_disk(tmp_path, {**JAVASCRIPT.beside(x=["m"], y=["m"]), "src/m.js": JAVASCRIPT.round_body("x")})
    _recorded(root, tool, "src/x.js", js("x", "m", "y"), "src/m.js", "src/m.js", "src/x.js", "src/y.js")


# ---------- what stays: refused by name ----------

@two_tools
@pytest.mark.parametrize("number", ["2", "2t"])
@pytest.mark.parametrize("language, line", [(JS, 1), ("typescript", 1), ("go", 4), ("cpp", 2)])
def test_a_neighbour_in_conflict_is_read_with_both_sides(tmp_path, language, line, number, tool):
    """Inputs 2 and 2t: the new import is a's, a was read whole, and nothing that b could have held supplies it"""
    files, rel, text, _, group = case(language, number)
    refused_as_new(_on_disk(tmp_path, files, LANGUAGES[language].language), tool, rel, text, line, *group)


@pytest.mark.parametrize("number, circle", [("3", ("a.py", "c.py")), ("5", ("a.py", "b.py"))])
def test_a_python_import_whose_name_the_marked_text_does_not_hold(tmp_path, number, circle):
    files, rel, text, _, _ = case("python", number)
    refused_as_new(_on_disk(tmp_path, files, "python"), "check_new_code", rel, text, 2 if number == "3" else 1, *circle)


@two_tools
def test_so_it_is_where_the_marks_stand_in_strings(tmp_path, tool):
    """Input 3 with its marks in strings: the word c stands nowhere in the old text"""
    held = in_strings("import b\n", "import b\n", "\n\n" + PYTHON.body(0))
    root = _on_disk(tmp_path, {**PYTHON.beside(b=["a"], c=["a"]), "a.py": held}, "python")
    refused_as_new(root, tool, "a.py", PYTHON.file("a", "b", "c"), 2, "a.py", "c.py")


@two_tools
def test_a_literal_that_shows_a_conflict_is_none(tmp_path, tool):
    shown = "export const shown = `\n" + conflict("a\n", "b\n") + "`;\n"
    root = _on_disk(tmp_path, {**BESIDE, "src/a.js": js("a", "b") + shown})
    refused_as_new(root, tool, "src/a.js", js("a", "b", "c") + shown, 2, "src/a.js", "src/c.js")


# ---------- what stays: Python and Java ----------

@pytest.mark.parametrize("number", ["1", "4", "6", "7", "9", "10", "11", "12"])
def test_a_python_file_in_conflict_has_the_reason_of_its_parser(tmp_path, number):
    files, rel, text, marked, group = case("python", number)
    found = written_with_the_record(_on_disk(tmp_path, files, "python"), "check_new_code", rel, text, marked, *group)
    assert "(SyntaxError: " in records(found)[0]["note"] and "merge conflict" not in records(found)[0]["note"]


def test_two_files_that_both_reach_a_python_file_in_conflict_have_the_record(tmp_path):
    """m.py does not parse, so it is an unread old file (ledger row N-439), whose words name x: the record, as without this rule"""
    files = {**PYTHON.beside(x=["y"], y=["m"]), "m.py": PYTHON.round_imports(["x"], ["os"])}
    found = written_with_the_record(_on_disk(tmp_path, files, "python"), "check_new_code", "y.py", PYTHON.file("y", "m", "x"),
                                    "m.py", "x.py", "y.py")
    assert "(SyntaxError: " in records(found)[0]["note"], records(found)


@two_tools
def test_a_sound_file_that_builds_a_conflict_text_is_no_file_in_conflict(tmp_path, tool):
    """a.js is sound, and what it held is known; its one template literal builds the text of a conflict, with holes between the marks"""
    builds = "export const shown = `\n" + conflict("${1}\n", "${2}\n") + "`;\n"
    root = _on_disk(tmp_path, {**BESIDE, "src/a.js": js("a", "b") + builds})
    refused_as_new(root, tool, "src/a.js", js("a", "b", "c") + builds, 2, "src/a.js", "src/c.js")


@two_tools
def test_a_template_in_conflict_whose_holes_import(tmp_path, tool):
    """The scan reads the imports of both sides, so the new cycle through c.js would count as old: the record"""
    head, end = "export const view = html`\n", "`;\n"
    held = head + conflict("${() => import('./b.js')}\n", "${() => import('./c.js')}\n") + end
    root = _on_disk(tmp_path, {**JAVASCRIPT.beside(b=[], c=["a"]), "src/a.js": held})
    _recorded(root, tool, "src/a.js", head + "${() => import('./c.js')}\n" + end, "src/a.js", "src/a.js", "src/c.js")


def test_open_n293_a_python_neighbour_in_conflict_shows_no_cycle(tmp_path):
    """OPEN, NOT RIGHT: N-293. Input 2: b.py is unread on both sides"""
    files, rel, text, _, _ = case("python", "2")
    _silent(_on_disk(tmp_path, files, "python"), "check_new_code", rel, text)


@pytest.mark.parametrize("language, refused", [("java 14", ("3", "5")), ("java 15", ("3", "4", "5", "6"))])
@pytest.mark.parametrize("number", ["1", "2", "2t", "3", "4", "5", "6", "7", "8", "9", "12"])
def test_open_n476_java_keeps_its_answers(tmp_path, language, refused, number):
    """OPEN: Java and the other five families wait for row N-476"""
    files, rel, text, _, _ = case(language, number)
    root = _on_disk(tmp_path, files, "java", AT_ERROR)
    if number not in refused:
        return _silent(root, "check_new_code", rel, text)
    found = offer(root, "check_new_code", rel, text)
    assert not passes("check_new_code", found) and len(cycles(found)) == 1 and records(found) == [], found
    assert CLOSES.search(cycles(found)[0]["message"])


# ---------- what stays: written with no word ----------

def test_a_write_that_changes_no_import_of_a_file_without_marks(tmp_path):
    """Told to the designer"""
    files, _, _, _, _ = case(JS, "1")
    _silent(_on_disk(tmp_path, files), "check_new_code", "src/c.js", files["src/c.js"] + "// a comment\n")


def test_a_file_that_was_resolved_by_hand(tmp_path):
    """Told to the designer: the disk holds no marks any more"""
    files, rel, text, _, _ = case(JS, "1")
    _silent(_on_disk(tmp_path, {**files, rel: text}), "check_new_code", rel, text + "// a comment\n")


def test_open_marks_of_another_length_are_not_known(tmp_path):
    """OPEN, a stated limit (the designer's P4): input 4 with marks of ten characters"""
    files, rel, text, _, _ = case(JS, "4")
    held = JAVASCRIPT.round_imports(["b"], ["c"], length=10)
    _silent(_on_disk(tmp_path, {**files, rel: held}), "check_new_code", rel, text)


def test_the_comment_kept(tmp_path):
    root = _on_disk(tmp_path, {**BESIDE, "src/a.js": HALF_COMMENTED})
    text = "/* off since 2025\n" + JAVASCRIPT.imports("c") + "*/\n" + JAVASCRIPT.body(1)
    _silent(root, "check_new_code", "src/a.js", text)


# ---------- a text offered with marks in it ----------

def test_a_javascript_text_with_marks_over_a_disk_without(tmp_path):
    """As main: read with the imports of both sides"""
    root = _on_disk(tmp_path, {**BESIDE, "src/a.js": js("a", "b")})
    _silent(root, "check_new_code", "src/a.js", JAVASCRIPT.round_body("b"))
    refused_as_new(root, "check_new_code", "src/a.js", JAVASCRIPT.round_imports(["b"], ["b", "c"]), 5, "src/a.js", "src/c.js")


def _names_what_is_open(found):
    """The one record of a conflict still open in the text offered (tests/test_open_conflict_written.py holds its words)"""
    said = [each for each in found["skips"] if each["rule"] == "open merge conflict in the text"]
    assert len(said) == 1 and found["skipped_checks"].count(said[0]["note"]) == 1, found


def test_a_javascript_file_in_no_cycle_with_one_of_two_conflicts_resolved(tmp_path):
    """No word of a cycle, and the record of the conflict that is still open"""
    second = conflict("export const more = 1;\n", "export const more = 2;\n")
    root = _on_disk(tmp_path, {"src/a.js": JAVASCRIPT.round_body("b") + second, "src/b.js": js("b")})
    _silent(root, "check_new_code", "src/a.js", js("a", "b", number=2) + second)
    _names_what_is_open(offer(root, "check_new_code", "src/a.js", js("a", "b", number=2) + second))


@pytest.mark.parametrize("held, is_written", [(PYTHON.file("a", "b"), False), (PYTHON.round_body("b") + conflict("X = 1\n", "X = 2\n"), True)],
                         ids=["over a disk without marks", "one of two resolved"])
def test_a_python_text_with_marks_is_refused_but_over_marks(tmp_path, held, is_written):
    root = _on_disk(tmp_path, {"a.py": held, "b.py": fn("two")}, "python")
    found = offer(root, "check_new_code", "a.py", PYTHON.file("a", "b", number=2) + conflict("X = 1\n", "X = 2\n"))
    assert passes("check_new_code", found) == is_written, found
    assert ("parse_error" in [each["type"] for each in found["violations"]]) == (not is_written), found
    if is_written:
        _names_what_is_open(found)


# ---------- a commit (tests/test_conflict_in_the_base.py has the whole of it) ----------

@pytest.mark.parametrize("road", (STAGED, BASE))
@pytest.mark.parametrize("number, passed", [("1", True), ("3", False), ("9", True)])
def test_a_commit_over_committed_marks(tmp_path, monkeypatch, capsys, number, passed, road):
    """The designer's letter of 2026-12-28, section 3: at pre-commit a line in 1 and 9, and 3, which main refuses there, stays refused;
    at check --base all three are refused; each time as one of which it cannot be determined whether it is new"""
    files, rel, text, _, group = case(JS, number)
    code, out = judged(monkeypatch, capsys, project(tmp_path, files, change={rel: text}, language=JS), road)
    [told] = [line for line in out.splitlines() if CANNOT in line]
    assert not CLOSES.search(out) and "what src/a.js held before " in told and all(each in told for each in group), out
    assert told.endswith(COUNTED) is (passed and road == STAGED) and code == int(not (passed and road == STAGED)), out


@pytest.mark.parametrize("number, before, after, circle", [
    ("1", {"a": ["c"], "c": []}, {"a": ["c"], "c": ["a"]}, "src/c.js -> src/a.js -> src/c.js"),
    ("6", {"a": ["b"], "c": ["a"]}, {"a": ["c"]}, "src/a.js -> src/c.js -> src/a.js"),
    ("7", {"a": ["b"], "c": ["a"]}, {"a": ["b", "c"]}, "src/a.js -> src/c.js -> src/a.js")])
def test_the_merge_commit_is_compared_with_the_last_commit(tmp_path, monkeypatch, capsys, number, before, after, circle):
    """The designer: "At the merge commit nothing changes under (d)". HEAD is whole, and the marks are resolved and staged"""
    held = {**JAVASCRIPT.beside(b=["a"], **before)}
    _, rel, text, _, _ = case(JS, number)
    root = project(tmp_path, held, change={**JAVASCRIPT.beside(**after), rel: text}, language=JS)
    code, out = judged(monkeypatch, capsys, root, STAGED)
    assert CLOSES.search(out) and circle in out and code == 1, out
