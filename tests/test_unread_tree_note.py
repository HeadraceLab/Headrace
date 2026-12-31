"""A Swift or C# file whose syntax tree holds an error names no kind of function (the grammar may have read a function's
body as statements of the file), and says so in one note (queue row KN-1, the lead's ruling 2 of round 3 on the
confirming look's F2 and F3).

The note is "function length for Swift (tree-sitter could not read all of this file: the kinds of function that are
not measured are not named)"; where the file already says "tree-sitter could not read N functions of this file", the two
facts are that one note with the same words added, its count kept. It is made by the code path of the other notes of
kinds (core_skips), so every output that gives a file's skipped_checks gives it, and a directory folds it per language
with the count of its files. Without the extra no tree is read and no such note is made (the extra's own note, or the
analysis line, speaks for the file)."""
import json
from pathlib import Path

import pytest

from conformance.language_note_projects import write
from conformance.result_calls import DIRECTORY, ONE_FILE
from headrace import Headrace, tree_sitter_parser, ts_kinds
from test_core_language_notes import STRUCTURED, TEXT

HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()
_CLAUSE = "the kinds of function that are not measured are not named"
SWIFT_NOTE = f"function length for Swift (tree-sitter could not read all of this file: {_CLAUSE})"
CSHARP_JOINED = f"function length for C# (tree-sitter could not read 1 function of this file: {_CLAUSE})"
_SWIFT = {"Package.swift": "// swift-tools-version:5.9\n", ".headrace/rules.yaml": "test_presence:\n  enabled: false\n"}
_CSHARP = {"a.csproj": "<Project/>\n", ".headrace/rules.yaml": "test_presence:\n  enabled: false\n"}
# Swift's unit value as an expression: valid Swift the grammar reads with an error (swift-nio's succeed(()))
UNIT = ("Sources/App/Unit.swift", "let unit: Void = ()\nprint(unit)\n")
UNIT_2 = ("Sources/App/Other.swift", "var value: Void = ()\nprint(value)\n")
# A C# method the grammar cannot read: the note of the functions it could not read, joined
CS_UNREAD = ("A.cs", "class A\n{\n    void M( {\n    }\n    int N() { return 1; }\n}\n")
needs_tree = pytest.mark.skipif(not HAS_TREE_SITTER, reason="the tree is read where the tree-sitter extra is installed")


def _notes(root: Path, rel: str):
    return Headrace(str(root)).check_file(rel).skipped_checks


@needs_tree
@pytest.mark.parametrize("language,code", [
    ("swift", "struct A {\n    var x: Int = 0 { didSet { } }\n    func f( {\n}\nrun { 1 }\n"),
    ("csharp", "class A\n{\n    System.Func<int, int> f = v => v;\n    void M( {\n}\n")])
def test_a_swift_or_csharp_tree_with_an_error_names_no_kind_and_says_so(language, code):
    """Found on the reference copies (swift-composable-architecture): the tree names no kind, only that it holds an
    error (ts_kinds.UNREAD_TREE), which the note is made of"""
    grammar = ts_kinds.TREE_LANGUAGES[language][0]
    tree = tree_sitter_parser.TreeSitterParser(use_worker=False)._parsers[grammar].parse(code.encode("utf-8"))
    assert tree.root_node.has_error
    assert ts_kinds.unmeasured_kinds(tree.root_node, grammar, code.encode("utf-8")) == [ts_kinds.UNREAD_TREE]


def test_a_file_whose_tree_has_an_error_carries_one_note(tmp_path):
    root = write(tmp_path, {**_SWIFT, UNIT[0]: UNIT[1]})
    notes = _notes(root, UNIT[0])
    assert [note for note in notes if note.startswith("function length")] == ([SWIFT_NOTE] if HAS_TREE_SITTER else [])
    assert Headrace(str(root)).skipped_checks(UNIT[0], UNIT[1]) == notes


@needs_tree
def test_the_note_of_unread_functions_is_the_one_note_with_its_count(tmp_path):
    root = write(tmp_path, {**_CSHARP, CS_UNREAD[0]: CS_UNREAD[1]})
    notes = _notes(root, CS_UNREAD[0])
    assert [note for note in notes if note.startswith("function length")] == [CSHARP_JOINED]
    assert "duplicate bodies for C# (tree-sitter could not read 1 function of this file)" in notes
    assert Headrace(str(root)).skipped_checks(CS_UNREAD[0], CS_UNREAD[1]) == notes


@needs_tree
def test_a_nesting_limit_gives_the_note_of_nesting_depth_beside_it(tmp_path):
    rules = "test_presence:\n  enabled: false\nsize:\n  max_nesting: 4\n"
    root = write(tmp_path, {**_SWIFT, ".headrace/rules.yaml": rules, UNIT[0]: UNIT[1]})
    notes = _notes(root, UNIT[0])
    assert SWIFT_NOTE in notes and SWIFT_NOTE.replace("function length", "nesting depth", 1) in notes
    root = write(tmp_path / "cs", {**_CSHARP, ".headrace/rules.yaml": rules, CS_UNREAD[0]: CS_UNREAD[1]})
    assert CSHARP_JOINED.replace("function length", "nesting depth", 1) in _notes(root, CS_UNREAD[0])


@needs_tree
def test_the_note_does_not_hide_the_note_that_the_code_does_not_close(tmp_path):
    """The code's brackets do not close: the check's own note of it stays (as beside a note of kinds, H1)"""
    rel, code = "Sources/App/Open.swift", "func f() -> Int {\n    return (\n}\nfunc g() -> Int {\n    return 1\n}\n"
    notes = _notes(write(tmp_path, {**_SWIFT, rel: code}), rel)
    assert "function length for Swift (the code's brackets do not close after line 1)" in notes
    assert SWIFT_NOTE in notes


@needs_tree
def test_the_note_does_not_mark_the_file_as_not_fully_checked(tmp_path):
    """Its functions are measured; the note is of the kinds, as the notes of kinds are"""
    from headrace.cli_baseline import fully_checked
    root = write(tmp_path, {**_SWIFT, UNIT[0]: UNIT[1]})
    result = Headrace(str(root)).check_file(UNIT[0])
    assert SWIFT_NOTE in result.skipped_checks and fully_checked(result)


@needs_tree
def test_the_notes_survive_a_round_trip_through_pickle(tmp_path):
    import pickle
    root = write(tmp_path, {**_CSHARP, CS_UNREAD[0]: CS_UNREAD[1], "B.cs": "int unit = 1;\n#if X\nclass\n#endif\n"})
    for rel in (CS_UNREAD[0], "B.cs"):
        notes = _notes(root, rel)
        assert [(type(note), note, getattr(note, "__dict__", None)) for note in pickle.loads(pickle.dumps(notes))] \
            == [(type(note), note, getattr(note, "__dict__", None)) for note in notes]


@needs_tree
@pytest.mark.parametrize("entry", STRUCTURED + TEXT)
def test_every_entry_point_gives_the_note(entry, tmp_path):
    root = write(tmp_path / "project", dict(_SWIFT))
    if not entry.endswith(("check_new_code", "pre_flight_check", "enforcement_check", "safe_write",
                           "check_before_write", "auto_check")):
        write(root, {UNIT[0]: UNIT[1]})
    found = ONE_FILE[entry](root, UNIT[0], UNIT[1])
    assert SWIFT_NOTE in (found if entry in TEXT else found["skipped_checks"]), found


def _directory_notes(found) -> str:
    """The directory's own notes: a structured answer's skipped_checks (its files keep their own notes), a text whole"""
    if isinstance(found, str):
        return found
    return json.dumps(found["skipped_checks"] if "skipped_checks" in found else found)


_FOLDED = "function length for {label} (tree-sitter could not read all of {files}: " + _CLAUSE + ")"


@needs_tree
@pytest.mark.parametrize("entry", ["cli.check.json", "cli.check.text", "cli.check.markdown", "cli.check.sarif",
                                   "mcp.check_project", "mcp.check_project.summary"])
def test_a_directory_folds_the_note_per_language_with_its_files(entry, tmp_path):
    """Two Swift files with the note: one note of the directory counting them; a C# file whose note of the functions
    tree-sitter could not read is joined: the counted note of those functions and the note of the kinds, each once"""
    swift = DIRECTORY[entry](write(tmp_path / "swift", {**_SWIFT, UNIT[0]: UNIT[1], UNIT_2[0]: UNIT_2[1]}))
    text = _directory_notes(swift)
    assert _FOLDED.format(label="Swift", files="2 files") in text, text
    assert SWIFT_NOTE not in text
    csharp = DIRECTORY[entry](write(tmp_path / "csharp", {**_CSHARP, CS_UNREAD[0]: CS_UNREAD[1]}))
    text = _directory_notes(csharp)
    assert _FOLDED.format(label="C#", files="1 file") in text, text
    assert "function length for C# (tree-sitter could not read 1 function in 1 file)" in text, text
    assert CSHARP_JOINED not in text


# ---------- the documents (review F3), each clause held by the runs above ----------

DOCUMENTS_SENTENCE = (
    "A Swift or C# file whose syntax tree holds an error names no kind, since the grammar may have read a function's "
    "body there as statements of the file, and says so in one note instead: `" + SWIFT_NOTE + "`; where the note that "
    "tree-sitter could not read some of the file's functions is given, that note carries the same words, for example `"
    + CSHARP_JOINED + "`.")


@pytest.mark.parametrize("document", ["docs/GUIDE.md", "CONFIG.md", "docs/API.md", "docs/CHANGELOG.md"])
def test_the_documents_say_it(document):
    root = Path(__file__).resolve().parent.parent
    assert DOCUMENTS_SENTENCE in (root / document).read_text(encoding="utf-8")
