"""The notes of methods per class where the reader could not read the classes (the designer's answers of 2026-12-05,
entry 2, "B, with one addition"; the lead's rulings NS1 A, NS2 A and NS3 B of 2026-12-07): a class the grammar could
not read completely is named when the check is on; a file whose tree holds an error says the check may have missed
classes of it; one note per file (the two joined); both notes are "could not measure" notes (Unmeasured) and only while
the check is on; for C# the error that remains after the second parse decides."""
import pytest

from headrace import tree_sitter_parser
from headrace.skip_notes import Unmeasured

from class_methods_fixtures import SEVEN
from conformance.class_walk_grid import PIN_CPP, PIN_KOTLIN
from test_class_methods_check import OFF_NOTE, _class_notes, _classes, _project

pytestmark = pytest.mark.skipif(not tree_sitter_parser.get_tree_sitter_parser().is_available(),
                                reason="the class records come from the tree-sitter tree")

ON = "size:\n  max_class_methods: 20\n"
MISSED = "the check may have missed classes of this file"
CPP_NOTE = f"methods per class for C++ (tree-sitter could not read 1 class completely: {MISSED})"
KOTLIN_NOTE = f"methods per class for Kotlin (tree-sitter could not read all of this file: {MISSED})"
CS_DIRECTIVE = ("class C\n{\n    int A(int x)\n    {\n        return x\n#if DEBUG\n            + 1\n#endif\n            ;\n"
                "    }\n    void B() { }\n}\n")


def _notes_of(result, text):
    return [note for note in result.skipped_checks if str(note) == text]


def test_a_class_the_grammar_could_not_read_completely_is_named_once_with_the_file(tmp_path):
    """His example: "Skipped: methods per class for C++ (tree-sitter could not read 1 class completely)"; the class
    node holds an error, so the file's tree does: one note, the two joined (NS1 A)"""
    guard = _project(tmp_path, ON, files={PIN_CPP[0]: PIN_CPP[1]})
    result = guard.check_file(PIN_CPP[0])
    assert _classes(result) == [] and _class_notes(result) == [CPP_NOTE]
    assert isinstance(_notes_of(result, CPP_NOTE)[0], Unmeasured)
    assert guard.skipped_checks(PIN_CPP[0], PIN_CPP[1]) == result.skipped_checks


def test_a_class_lost_whole_gives_the_file_note(tmp_path):
    """His addition: "when a file's tree holds an error and methods per class is on, the note says that the check may
    have missed classes of this file" (Exposed's form, PIN_KOTLIN: the class gets no record)"""
    guard = _project(tmp_path, ON, files={PIN_KOTLIN[0]: PIN_KOTLIN[1]})
    result = guard.check_file(PIN_KOTLIN[0])
    assert _classes(result) == [] and _class_notes(result) == [KOTLIN_NOTE]
    assert isinstance(_notes_of(result, KOTLIN_NOTE)[0], Unmeasured)
    assert guard.skipped_checks(PIN_KOTLIN[0], PIN_KOTLIN[1]) == result.skipped_checks


def test_no_note_of_what_the_reader_missed_while_the_check_is_off(tmp_path):
    guard = _project(tmp_path, files={PIN_CPP[0]: PIN_CPP[1], PIN_KOTLIN[0]: PIN_KOTLIN[1]})
    for rel in (PIN_CPP[0], PIN_KOTLIN[0]):
        assert _class_notes(guard.check_file(rel)) == [OFF_NOTE]


def test_a_class_over_the_limit_keeps_its_finding_and_is_not_named_again(tmp_path):
    """ "A class over the limit gets its finding unchanged": an incomplete class over the limit is not counted in the
    note; the file's error still says classes may be missing"""
    code = PIN_CPP[1].replace("class G { void a() {}", "class G { void a() {} void b() {}")
    guard = _project(tmp_path, "size:\n  max_class_methods: 1\n", files={PIN_CPP[0]: code})
    result = guard.check_file(PIN_CPP[0])
    [finding] = _classes(result)
    assert finding.startswith("class 'G' exceeds 1 method")
    assert _class_notes(result) == [f"methods per class for C++ (tree-sitter could not read all of this file: {MISSED})"]


def test_csharp_the_second_parse_decides_the_file_note(tmp_path):
    """NS3 B: a C# class the first parse leaves with an error and the second parse (the directive lines blanked) reads
    whole is counted, and no note says classes may be missing"""
    guard = _project(tmp_path, "size:\n  max_class_methods: 1\n", files={"src/C.cs": CS_DIRECTIVE})
    result = guard.check_file("src/C.cs")
    assert _classes(result) == ["class 'C' exceeds 1 method (2 methods)"] and _class_notes(result) == []


def test_a_directory_counts_them_per_language(tmp_path, monkeypatch, capsys):
    import json
    import sys
    from headrace import cli
    second = PIN_CPP[1].replace("class G", "class H")
    _project(tmp_path, ON, files={"src/g.cpp": PIN_CPP[1], "src/h.cpp": second, PIN_KOTLIN[0]: PIN_KOTLIN[1],
                                  "src/ok.ts": SEVEN["typescript"][2](3)})
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "src", "--format", "json"])
    cli.main()
    notes = [note for note in json.loads(capsys.readouterr().out)["skipped_checks"]
             if note.startswith("methods per class for")]
    assert notes == ["methods per class for Kotlin (tree-sitter could not read all of 1 file: the check may have "
                     "missed classes of these files)",  # src/Schema.kt is the first file
                     "methods per class for C++ (tree-sitter could not read 2 classes completely in 2 files)",
                     "methods per class for C++ (tree-sitter could not read all of 2 files: the check may have missed "
                     "classes of these files)"]


def test_an_exemption_of_size_covers_the_notes(tmp_path):
    """C-9: an exemption of size stands in place of the notes of methods per class, as of function length's"""
    rules = ON + "exemptions:\n  - pattern: 'src/**'\n    checks: [size]\n    reason: generated by hand\n"
    guard = _project(tmp_path, rules, files={PIN_CPP[0]: PIN_CPP[1], "src/big.ts": SEVEN["typescript"][2](30)})
    for rel in (PIN_CPP[0], "src/big.ts"):
        result = guard.check_file(rel)
        assert _classes(result) == [] and _class_notes(result) == [], rel

