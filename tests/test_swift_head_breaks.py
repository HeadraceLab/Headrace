"""The class guard of queue row SW-1: a line break at every token boundary of a Swift declaration head
(tests/conformance/swift_head_breaks.py) is read by the recognizer as the head's own reading, as tree-sitter's grammar
reads it: a func whose parameter list or generic parameter list starts on the line after its name is a function (it
is measured and named), a computed property whose head breaks right after var or before its : is one (its file says
so), a type whose inheritance list starts with a : on the next line has its body. A new kind of head is a row of
FORMS, and every break of it is held here at once."""
import pytest

from conformance import swift_head_breaks as breaks
from headrace import tree_sitter_parser

HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()
WRITE_AGAIN = "write the list again: python tests/conformance/swift_head_breaks.py (in an environment with tree-sitter)"


def test_the_recognizer_reads_every_break_the_grammar_reads_as_the_head_s_own_reading():
    errors = set(breaks.recorded_errors())
    wrong = [(breaks._key(key), breaks.reader_reading(code, key[0]), reading)
             for key, code, reading in breaks.breaks()
             if breaks._key(key) not in errors and breaks.reader_reading(code, key[0]) != reading]
    assert wrong == [], f"{len(wrong)} broken heads read otherwise (key, reader, the head's reading): {wrong[:8]}"


def test_most_breaks_are_compared():
    """The recorded errors leave most of the breaks to compare (a list that grew to hold every break would hold
    nothing)"""
    total = sum(1 for _ in breaks.breaks())
    assert total > 300 and len(breaks.recorded_errors()) < total // 4


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the grammar's reading needs the tree-sitter extra")
def test_the_grammar_reads_every_break_as_the_head_s_reading_or_with_a_recorded_error():
    """The forms say what the grammar says: each break tree-sitter reads without an error is read as its form's
    reading, and the breaks it reads with an error are exactly the recorded ones"""
    parser = breaks.parser()
    errors, wrong = [], []
    for key, code, reading in breaks.breaks():
        found = breaks.grammar_reading(code, parser, key[0])
        if found is None:
            errors.append(breaks._key(key))
        elif found != reading:
            wrong.append((breaks._key(key), found, reading))
    assert wrong == []
    assert errors == breaks.recorded_errors(), WRITE_AGAIN


# ---------- what a user sees of a broken function head, and the documents' words (every clause run) ----------

from pathlib import Path  # noqa: E402

from conformance.language_note_projects import write  # noqa: E402
from headrace import Headrace  # noqa: E402
from headrace.skip_notes import FUNCTION_LENGTH_LABELS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = "// swift-tools-version:5.9\n"
README_CLAUSES = [
    "A computed property is recognized with a line break at any token boundary of its head, such as right after "
    "`var`, before or after its `:`, or a `{` on the line after its type, and its file says that computed properties "
    "are not measured.",
    "the functions, initializers, subscripts, and types are recorded with a line break at any token boundary of their "
    "head, such as a parameter list that starts on the line after the name (`static func ==` and then "
    "`(lhs: A, rhs: A) -> Bool` on the next line)",
]
CHANGELOG_CLAUSE = ("A Swift head broken over lines where the grammar requires more is now read as it is on one line: a "
                    "function, initializer, or subscript whose parameter list or generic parameter list starts on the "
                    "line after its name (`static func ==` and then `(lhs: A, rhs: A) -> Bool` on the next line), and a "
                    "return type, a computed property's type, or an inheritance list that goes on over lines (a generic "
                    "argument list whose `<` or `>` starts a line, a line that ends in `.`, `some`, or `any`, a `:`, "
                    "`,`, `&`, or `==` at the start of a line). Such a function is named and measured with the "
                    "`tree-sitter` extra, and an operator function among them gets `function length for Swift "
                    "(operator functions are not measured)`")


def _check(root, code: str):
    guard = Headrace(str(write(root, {"Package.swift": MANIFEST, "Sources/App/A.swift": code})))
    return guard.check_file("Sources/App/A.swift")


def test_the_documents_say_what_a_broken_head_now_gets():
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert all(clause in readme for clause in README_CLAUSES)
    assert CHANGELOG_CLAUSE in (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "one whose head breaks right after `var` or before its `:` is not recognized" not in readme


@pytest.mark.parametrize("code", ["struct A {\n    var\n        x: Int { 1 }\n}\n",
                                  "struct A {\n    var x\n        : Int { 1 }\n}\n",
                                  "struct A {\n    var x:\n        Int { 1 }\n}\n",
                                  "struct A {\n    var x: Int\n    {\n        1\n    }\n}\n"])
def test_a_computed_property_broken_anywhere_in_its_head_is_said(code, tmp_path):
    """GUIDE's first clause, each of its breaks"""
    notes = [str(note) for note in _check(tmp_path, code).skipped_checks]
    assert f"function length for {FUNCTION_LENGTH_LABELS['swift']} (computed properties are not measured)" in notes


def test_an_operator_function_whose_parameters_start_on_the_next_line_is_said(tmp_path):
    code = "struct A {\n    static func ==\n        (lhs: A, rhs: A) -> Bool { true }\n}\n"
    notes = [str(note) for note in _check(tmp_path, code).skipped_checks]
    assert f"function length for {FUNCTION_LENGTH_LABELS['swift']} (operator functions are not measured)" in notes


def test_a_function_whose_parameters_start_on_the_next_line_is_named(tmp_path):
    code = "struct A {\n    func Bad_Name\n        (x: Int) -> Int { x }\n}\n"
    assert [v.message for v in _check(tmp_path, code).violations if v.type == "naming"] == [
        "function name 'Bad_Name' does not follow the naming convention"]


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="function length for Swift needs the tree-sitter extra")
def test_a_function_whose_parameters_start_on_the_next_line_is_measured(tmp_path):
    body = "".join(f"        let v{i} = x + {i}\n" for i in range(60))
    code = f"struct A {{\n    func long\n        (x: Int) -> Int {{\n{body}        return x\n    }}\n}}\n"
    found = [(v.line, v.message) for v in _check(tmp_path, code).violations
             if v.type == "size" and v.message.startswith("function ")]
    assert len(found) == 1 and found[0][0] == 2 and "'long'" in found[0][1], found
