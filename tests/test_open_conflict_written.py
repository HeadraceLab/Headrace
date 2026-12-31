"""Code about to be written that still holds a merge conflict, over a file on the disk that holds one (ledger row N-459; the
designer's P2 of 2026-12-28, section 3: "a partly open conflict on the disk gets a record ... the offered text is read as main reads
it today, so a forbidden import main refuses stays refused, and where Python cannot read the text the record says so"). So an agent
can resolve one conflict of a file at a time. A commit refuses the marks (tests/test_conflict_at_a_commit.py)."""
import json
import os
import sys

import pytest

from conflict_texts import JAVASCRIPT, LANGUAGES, PYTHON, conflict, in_strings
from cycle_commits import git_env  # noqa: F401  (a fixture)
from headrace import Headrace
from headrace.source_decoding import whole_conflicts
from headrace.js_scan import extract_js_imports
from old_side_unread import STAGED, TOOLS, cycles, judged, offer, passes, project, put, records
from test_conflict_at_a_commit import SAID, SIX
from test_old_side_conflict_write import LAYERS, _names
from unread_changed_files import exempt

pytestmark = pytest.mark.usefixtures("git_env")
tools = pytest.mark.parametrize("tool", TOOLS)
two_tools = pytest.mark.parametrize("tool", ("check_new_code", "safe_write"))
RULE = "open merge conflict in the text"
js = JAVASCRIPT.file
MORE = conflict("export const more = 1;\n", "export const more = 2;\n")
MORE_PY = conflict("X = 1\n", "X = 2\n")
# language -> (the file, the marked text of the disk, the text that resolves one of its two conflicts)
JS_REL, JS_HELD, JS_OPEN = "src/a.js", JAVASCRIPT.round_body("b") + MORE, js("a", "b", number=2) + MORE
PY_HELD, PY_OPEN = PYTHON.round_body("b") + MORE_PY, PYTHON.file("a", "b", number=2) + MORE_PY
JS_PLACE, PY_PLACE = {"src/b.js": js("b")}, {"b.py": PYTHON.body(0)}


def _open(found):
    """The records of an answer that name open conflicts"""
    return [each for each in found.get("skips") or () if each["rule"] == RULE]


def _none(found):
    assert _open(found) == [] and not [line for line in found["skipped_checks"] if "merge conflict in the text offered" in line], found


def _one(found, rel, text, language, unread=False):
    """One record and its line, which names the file and the lines of each conflict that the text holds"""
    said = _open(found)
    assert len(said) == 1 and found["skipped_checks"].count(said[0]["note"]) == 1, found
    spans = ", ".join(f"{first} to {last}" for first, last in whole_conflicts(text, language, js_imports=extract_js_imports))
    start = f"{rel} still holds a merge conflict in the text offered, lines {spans}; "
    assert said[0]["note"].startswith(start), said
    rest = said[0]["note"][len(start):]
    if unread:
        assert rest.startswith("Python cannot read it (SyntaxError: "), rest
        assert rest.endswith("), so its imports, and every check that needs its syntax, were not judged"), rest
    else:
        assert rest == "it was checked as it stands, with both sides of the conflict", rest
    assert (said[0]["cause"], said[0]["checks"], said[0]["file"], said[0]["source"]) == ("error", [], "", ""), said


def _on_disk(tmp_path, files, language, rules="", name="repo"):
    return project(tmp_path, files, language=language, rules=rules, name=name)


def _written(root, tool, rel, text):
    """The answer of a tool that lets the write take place; safe_write writes the bytes"""
    held = (root / rel).read_bytes()
    found = offer(root, tool, rel, text)
    assert passes(tool, found), found
    assert (root / rel).read_bytes() == (text.encode("utf-8") if tool == "safe_write" else held)
    return found


def _types(found):
    return [each["type"] for each in found.get("violations") or ()]


# ---------- written, with the record ----------

@tools
def test_one_of_two_conflicts_resolved_in_javascript(tmp_path, tool):
    root = _on_disk(tmp_path, {**JS_PLACE, JS_REL: JS_HELD}, "javascript")
    _one(_written(root, tool, JS_REL, JS_OPEN), JS_REL, JS_OPEN, "javascript")


@tools
def test_one_of_two_conflicts_resolved_in_python(tmp_path, tool):
    """Python cannot read the text: its parse_error goes, and with it the line that says the checks were not made"""
    root = _on_disk(tmp_path, {**PY_PLACE, "a.py": PY_HELD}, "python")
    found = _written(root, tool, "a.py", PY_OPEN)
    _one(found, "a.py", PY_OPEN, "python", unread=True)
    if tool != "safe_write":
        assert "parse_error" not in _types(found) and "the code has a parse_error" not in str(found["skipped_checks"]), found


def test_what_safe_write_says_of_the_python_file_it_wrote(tmp_path):
    """The recheck reads the disk, as check does, and still finds the parse_error: the file is still broken"""
    root = _on_disk(tmp_path, {**PY_PLACE, "a.py": PY_HELD}, "python")
    found = offer(root, "safe_write", "a.py", PY_OPEN)
    assert found["action"] == "written" and found["post_check"].startswith("post-write recheck warning: "), found
    assert "cannot parse Python code" in json.dumps(found["check"]), found


ELSEWHERE = [*((name, LANGUAGES[name].place("a"), LANGUAGES[name].beside(b=[]), LANGUAGES[name].round_body("b"), LANGUAGES[name].language)
               for name in ("typescript", "go", "cpp", "java 14", "java 15")),
             ("python, marks in strings", "a.py", PYTHON.beside(b=[]), in_strings("import b\n", "import b\n", "\n\n" + PYTHON.body(0)), "python"),
             *((name, rel, beside, marked, name.split(",")[0]) for name, (rel, beside, _, marked) in SIX.items())]


@two_tools
@pytest.mark.parametrize("name, rel, beside, held, language", ELSEWHERE, ids=[each[0] for each in ELSEWHERE])
def test_a_conflict_that_is_still_open_in_the_other_languages(tmp_path, name, rel, beside, held, language, tool):
    text = held + ("# a comment\n" if language in ("python", "r") else "// a comment\n")
    _one(_written(_on_disk(tmp_path, {**beside, rel: held}, language), tool, rel, text), rel, text, language)


@two_tools
@pytest.mark.parametrize("language, rel, beside, held, more", [("javascript", JS_REL, JS_PLACE, JAVASCRIPT.round_body("b"), "// a comment\n"),
                                                               ("python", "a.py", PY_PLACE, PYTHON.round_body("b"), "# a comment\n")])
def test_the_one_conflict_still_open_and_another_line_changed(tmp_path, language, rel, beside, held, more, tool):
    root = _on_disk(tmp_path, {**beside, rel: held}, language)
    _one(_written(root, tool, rel, held + more), rel, held + more, language, unread=language == "python")


def test_several_open_conflicts_are_each_named_in_one_record(tmp_path):
    text = JS_OPEN + MORE
    _one(offer(_on_disk(tmp_path, {**JS_PLACE, JS_REL: JS_HELD + MORE}, "javascript"), "check_new_code", JS_REL, text), JS_REL, text, "javascript")


@two_tools
def test_a_forbidden_import_in_a_python_text_that_cannot_be_read_is_not_judged(tmp_path, tool):
    """ACCEPTED COST (our file of 2026-12-28, A.3, P2): "its imports are not judged, and the record says so" """
    root = _on_disk(tmp_path, {**PY_PLACE, "a.py": PY_HELD}, "python", "forbidden_packages: [requests]\n")
    text = "import requests\n" + PY_OPEN
    _one(_written(root, tool, "a.py", text), "a.py", text, "python", unread=True)


def test_another_syntax_error_cannot_be_told_from_the_marks(tmp_path):
    text = PY_OPEN + "\n\ndef broken(:\n    pass\n"
    root = _on_disk(tmp_path, {**PY_PLACE, "a.py": PY_HELD}, "python")
    _one(_written(root, "check_new_code", "a.py", text), "a.py", text, "python", unread=True)


def test_the_record_does_not_hang_on_the_cycle_step(tmp_path):
    root = _on_disk(tmp_path, {**JS_PLACE, JS_REL: JS_HELD}, "javascript", "dependency_cycles:\n  enabled: false\n")
    _one(_written(root, "check_new_code", JS_REL, JS_OPEN), JS_REL, JS_OPEN, "javascript")


@tools
def test_it_stands_beside_the_record_of_a_cycle(tmp_path, tool):
    root = _on_disk(tmp_path, {**JAVASCRIPT.beside(c=["a"]), JS_REL: JAVASCRIPT.round_body("c") + MORE}, "javascript")
    text = js("a", "c", number=2) + MORE
    found = _written(root, tool, JS_REL, text)
    _one(found, JS_REL, text, "javascript")
    assert len(records(found)) == 1 and len(found["skips"]) == 2 and cycles(found) == [], found


@pytest.mark.skipif(sys.platform == "win32", reason="a symbolic link needs a privilege there")
def test_a_write_through_a_link_inside_the_project(tmp_path):
    """It is judged under both names, and each has the record"""
    root = _on_disk(tmp_path, {**PY_PLACE, "a.py": PY_HELD}, "python")
    os.symlink("a.py", root / "other.py")
    found = offer(root, "safe_write", "other.py", PY_OPEN)
    assert found["action"] == "written" and (root / "a.py").read_text(encoding="utf-8") == PY_OPEN, found
    assert (root / "other.py").is_symlink()
    assert sorted(each["note"].split(" still holds")[0] for each in _open(found)) == ["a.py", "other.py"], found


@two_tools
def test_a_cycle_of_layers_is_refused_as_ever_beside_it(tmp_path, tool):
    """The input of test_open_a_cycle_of_layers_is_refused_beside_the_record_of_its_files, with a second conflict still open"""
    head = "import '../two/b.js';\n"
    held = head + conflict("export const a = 1;\n", "export const a = 2;\n") + MORE
    root = _on_disk(tmp_path, {"one/a.js": held, "two/b.js": _names("b", "one/a"), "three/c.js": _names("c", "one/a")}, "javascript", LAYERS)
    text = head + "import '../three/c.js';\nexport const a = 2;\n" + MORE
    found = offer(root, tool, "one/a.js", text)
    assert not passes(tool, found) and [each["message"] for each in cycles(found)] == [
        "this change closes a circular dependency between layers: one -> three -> one (one cycle of a group of 3 layers that "
        "depend on each other)"], found
    _one(found, "one/a.js", text, "javascript")
    assert "layer" not in _open(found)[0]["note"] and len(records(found)) == 1, found


def test_the_record_in_the_python_api_names_the_file_and_no_edge_is_short(tmp_path):
    """An empty list of checks says of a cut of the scan that every edge may be short; this record is none of the scan's"""
    guard = Headrace(str(_on_disk(tmp_path, {**JS_PLACE, JS_REL: JS_HELD}, "javascript")))
    found = guard.check_new_code(JS_REL, JS_OPEN)
    [record] = [each for each in found.skips if each.rule == RULE]
    assert record.files == (JS_REL,) and record.checks == (), record
    assert not [line for line in found.skipped_checks if "dependency edges" in line], found.skipped_checks
    assert guard.skipped_checks(JS_REL, JS_OPEN).count(record.line()) == 1


# ---------- what stays ----------

@pytest.mark.parametrize("beside", [{}, {JS_REL: js("a", "b")}], ids=["a new file", "over a text without marks"])
def test_a_javascript_text_with_marks_and_no_conflict_on_the_disk(tmp_path, beside):
    found = offer(_on_disk(tmp_path, {**JS_PLACE, **beside}, "javascript"), "check_new_code", JS_REL, JS_OPEN)
    assert passes("check_new_code", found), found
    _none(found)


@pytest.mark.parametrize("beside", [{}, {"a.py": PYTHON.file("a", "b")}], ids=["a new file", "over a text without marks"])
def test_a_python_text_with_marks_and_no_conflict_on_the_disk_is_refused(tmp_path, beside):
    found = offer(_on_disk(tmp_path, {**PY_PLACE, **beside}, "python"), "check_new_code", "a.py", PY_OPEN)
    assert not passes("check_new_code", found) and "parse_error" in _types(found), found
    _none(found)


@two_tools
def test_a_forbidden_import_in_a_text_that_is_read_is_refused(tmp_path, tool):
    rules = "forbidden_packages: [lodash, requests]\n"
    text = "import 'lodash';\n" + JS_OPEN
    found = offer(_on_disk(tmp_path, {**JS_PLACE, JS_REL: JS_HELD}, "javascript", rules), tool, JS_REL, text)
    assert not passes(tool, found) and "lodash" in json.dumps(found["violations"]), found
    held = in_strings("import b\n", "import b\n", "\n\n" + PYTHON.body(0))
    root = _on_disk(tmp_path, {**PY_PLACE, "a.py": held}, "python", rules, "python")
    found = offer(root, tool, "a.py", held + "import requests\n")
    assert not passes(tool, found) and "requests" in json.dumps(found["violations"]), found


@pytest.mark.parametrize("text, what", [("def one(:\n    pass\n", "cannot parse Python code"),
                                        ("# coding: nosuchcodec\n" + PY_OPEN, "invalid coding declaration")], ids=["no marks", "an encoding"])
def test_another_fault_of_a_python_text_is_refused(tmp_path, text, what):
    found = offer(_on_disk(tmp_path, {**PY_PLACE, "a.py": PY_HELD}, "python"), "check_new_code", "a.py", text)
    assert not passes("check_new_code", found) and what in json.dumps(found["violations"]), found
    _none(found)


IN_STRINGS = "A = '''\n<<<<<<< HEAD\n'''\nX = 1\nB = '''\n=======\n'''\nX = 2\nC = '''\n>>>>>>> other\n'''\n"


@two_tools
def test_a_syntax_error_beside_marks_that_all_stand_in_strings_is_refused(tmp_path, tool):
    """The parser never stops at a mark inside a string, so the error is another one: the refusal stays"""
    root = _on_disk(tmp_path, {"a.py": IN_STRINGS}, "python", "forbidden_packages: [requests]\n")
    found = offer(root, tool, "a.py", IN_STRINGS + "import requests\ndef f(:\n    pass\n")
    assert not passes(tool, found) and "parse_error" in _types(found), found
    assert (root / "a.py").read_text(encoding="utf-8") == IN_STRINGS
    _none(found)
    _one(_written(root, tool, "a.py", IN_STRINGS + "X = 3\n"), "a.py", IN_STRINGS + "X = 3\n", "python")


@two_tools
@pytest.mark.parametrize("before, after", [("", "Y = 'abc\n"), ("Y = 'abc\n", ""), ("", 'Y = """abc\n'), ("", "Y = f'{a'\n"),
                                           ("", "Y = f\"{a\n")],
                         ids=["a string after the marks", "a string before them", "a triple-quoted string", "a field", "a field to the end"])
def test_so_it_is_where_a_string_or_a_field_is_not_closed(tmp_path, before, after, tool):
    """The lexer reads no further there, and what it had read still says that the marks stand in strings"""
    root = _on_disk(tmp_path, {"a.py": IN_STRINGS}, "python", "forbidden_packages: [requests]\n")
    found = offer(root, tool, "a.py", before + IN_STRINGS + "import requests\n" + after)
    assert not passes(tool, found) and "parse_error" in _types(found), found
    assert (root / "a.py").read_text(encoding="utf-8") == IN_STRINGS
    _none(found)


@pytest.mark.parametrize("label, after", [("HEAD", "Y = 'abc\n"), ("Martin's branch", "")], ids=["a string below", "a quote in the label"])
def test_a_conflict_in_code_above_an_unclosed_string_goes(tmp_path, label, after):
    text = PY_OPEN.replace("<<<<<<< HEAD", "<<<<<<< " + label) + after
    root = _on_disk(tmp_path, {**PY_PLACE, "a.py": PY_HELD}, "python")
    _one(_written(root, "check_new_code", "a.py", text), "a.py", text, "python", unread=True)


def test_one_mark_in_code_is_enough_for_the_error_to_go(tmp_path):
    """The middle mark alone stands in code: the parser stops at it"""
    held = "A = '''\n<<<<<<< HEAD\n'''\n=======\nC = '''\n>>>>>>> other\n'''\n"
    text = held + "X = 3\n"
    _one(_written(_on_disk(tmp_path, {"a.py": held}, "python"), "check_new_code", "a.py", text), "a.py", text, "python", unread=True)


def test_a_reason_without_a_line_names_none(tmp_path):
    """Python 3.12 words a NUL as a syntax error that has no line"""
    found = offer(_on_disk(tmp_path, {**PY_PLACE, "a.py": PY_HELD}, "python"), "check_new_code", "a.py", PY_OPEN + "Y = \0\n")
    assert "line 0" not in json.dumps(found), found


def test_a_nesting_that_the_parser_refuses_is_no_syntax_error(tmp_path, monkeypatch):
    """The type of the error decides, never its words: a limit is refused though the text holds the marks"""
    from headrace import utils

    def refusing(code, *more, **named):
        raise RecursionError("invalid syntax")
    root = _on_disk(tmp_path, {**PY_PLACE, "a.py": PY_HELD}, "python")
    guard = Headrace(str(root))
    guard.project_map
    monkeypatch.setattr(utils, "parse_python_ast", refusing)
    found = guard.check_new_code("a.py", PY_OPEN)
    assert not found.go_ahead and [each.type for each in found.violations][:1] == ["parse_error"], found
    assert not [each for each in found.skips if each.rule == RULE], found.skips


@pytest.mark.parametrize("rel, beside, held, text, language", [(JS_REL, JS_PLACE, JS_HELD, js("a", "b"), "javascript"),
                                                               ("a.py", PY_PLACE, PY_HELD, PYTHON.file("a", "b"), "python")])
def test_a_text_that_resolves_everything_has_no_record_of_this_kind(tmp_path, rel, beside, held, text, language):
    _none(_written(_on_disk(tmp_path, {**beside, rel: held}, language), "check_new_code", rel, text))


def test_a_forced_write_has_no_check_and_no_record(tmp_path):
    from headrace.enforcement import EnforcementLayer
    root = _on_disk(tmp_path, {**PY_PLACE, "a.py": PY_HELD}, "python")
    found = EnforcementLayer(str(root), guard=Headrace(str(root))).safe_write("a.py", PY_OPEN, force=True)
    assert found["action"] == "written" and RULE not in json.dumps(found), found


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes")
def test_the_protections_of_safe_write_are_as_they_were(tmp_path):
    """The mode of the file is kept, and a read-only one is not written"""
    root = _on_disk(tmp_path, {**PY_PLACE, "a.py": PY_HELD}, "python")
    os.chmod(root / "a.py", 0o640)
    assert offer(root, "safe_write", "a.py", PY_OPEN)["action"] == "written"
    assert (root / "a.py").stat().st_mode & 0o777 == 0o640
    os.chmod(root / "a.py", 0o440)
    assert offer(root, "safe_write", "a.py", PY_HELD)["action"] == "failed"
    assert (root / "a.py").read_text(encoding="utf-8") == PY_OPEN


def test_a_check_of_bytes_and_one_of_names_keep_the_parse_error(tmp_path):
    guard = Headrace(str(_on_disk(tmp_path, {**PY_PLACE, "a.py": PY_HELD}, "python")))
    found = guard.check_bytes("a.py", PY_OPEN.encode())
    assert not found.go_ahead and not [each for each in found.skips if each.rule == RULE], found
    assert [each.type for each in guard.check_naming(PY_OPEN, "a.py")] == ["parse_error"]


def test_a_file_exempt_from_every_check_has_no_record(tmp_path):
    root = _on_disk(tmp_path, {**PY_PLACE, "a.py": PY_HELD}, "python", exempt("a.py", checks=False))
    found = offer(root, "check_new_code", "a.py", PY_OPEN)
    assert passes("check_new_code", found), found
    _none(found)


@pytest.mark.parametrize("rel, beside, held, language", [(JS_REL, JS_PLACE, JS_HELD, "javascript"), ("a.py", PY_PLACE, PY_HELD, "python")])
def test_the_marked_text_of_the_disk_offered_unchanged_is_checked_as_the_file_is(tmp_path, rel, beside, held, language):
    root = _on_disk(tmp_path, {**beside, rel: held}, language)
    for text in (held, "\ufeff" + held):
        found = offer(root, "check_new_code", rel, text)
        assert passes("check_new_code", found) == (language == "javascript"), found
        _none(found)
    guard = Headrace(str(root))
    assert guard.skipped_checks(rel, held) == guard.check_file(rel).skipped_checks


@pytest.mark.parametrize("rel, beside, held, text, language", [(JS_REL, JS_PLACE, JS_HELD, JS_OPEN, "javascript"),
                                                               ("a.py", PY_PLACE, PY_HELD, PY_OPEN, "python")])
def test_what_was_written_is_refused_by_a_commit(tmp_path, monkeypatch, capsys, rel, beside, held, text, language):
    root = _on_disk(tmp_path, {**beside, rel: held}, language)
    put(root, {rel: text})
    from cycle_commits import git
    git(root, "add", rel)
    code, out = judged(monkeypatch, capsys, root, STAGED)
    assert code == 1 and (SAID if language == "javascript" else "cannot parse Python code") in out, out
