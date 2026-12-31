"""A file whose code does not close keeps its note of function length when it also holds a shape or a kind of function
the check does not measure (the review of kinds-named, H1, class C): both are said; a note of shapes no longer stands in
for the note that the code does not close (core_unclosed._reading_checks). Main's own shapes (a Swift computed
property) and the kinds of queue row KN-1 (a Rust closure in a static, the reviewer's file) alike. Where the extra is
missing, its own note says that function length is not measured, as on main."""
import pytest

from conformance.language_note_projects import write
from headrace import Headrace, tree_sitter_parser

HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()
needs_tree = pytest.mark.skipif(not HAS_TREE_SITTER, reason="without the tree-sitter extra its own note is said")
# A line comment that opens a bracket the next line closes: the code's brackets do not close after line 1
SWIFT = "struct A {\n    var x: Int { 1 }\n}\n// f(\n)\nfunc g() -> Int {\n    return 1\n}\n"
RUST = '\n// static F: fn(\n)   = || {}  ;\n\n\nstatic F2: fn(\ni32) -> i32 = |v| {\n\n        let _ = 1;  \n        let _ =   1;\n\n        let _ =\n 1;\n    v\n}  ;  \n'


def _length_notes(root, rel):
    return [str(note) for note in Headrace(str(root)).check_file(rel).skipped_checks
            if str(note).startswith("function length")]


@needs_tree
def test_a_swift_computed_property_beside_code_that_does_not_close_keeps_both_notes(tmp_path):
    root = write(tmp_path, {"Package.swift": "// swift-tools-version:5.9\n", "Sources/App/A.swift": SWIFT})
    assert _length_notes(root, "Sources/App/A.swift") == [
        "function length for Swift (computed properties are not measured)",
        "function length for Swift (tree-sitter could not read all of this file: the kinds of function that are not "
        "measured are not named)",
        "function length for Swift (the code's brackets do not close after line 1)"]


@needs_tree
def test_a_rust_closure_in_a_static_beside_code_that_does_not_close_keeps_both_notes(tmp_path):
    root = write(tmp_path, {"Cargo.toml": "[package]\nname = \"a\"\n", "src/lib.rs": RUST})
    notes = _length_notes(root, "src/lib.rs")
    assert "function length for Rust (closures in static initialisers are not measured)" in notes, notes
    assert "function length for Rust (the code's brackets do not close after line 3)" in notes, notes


@pytest.mark.skipif(HAS_TREE_SITTER, reason="the extra's own note is said where the extra is missing")
def test_without_the_extra_a_note_that_the_check_is_not_made_stands_in_for_the_note_that_the_code_does_not_close(
        tmp_path):
    """Without the extra the extra's own note says why function length and duplicate bodies are not made (they read
    no tree, so no note that the code does not close is made for them); a note that says why a check is not made, the
    layer note of a file that matches no layer, stands in for that check's note that the code does not close, as on
    main (the confirming look's F7; its mutant r2-3, a note of any kind leaving the unclosed note beside it)"""
    root = write(tmp_path, {"Package.swift": "// swift-tools-version:5.9\n", "Sources/App/A.swift": SWIFT})
    notes = [str(note) for note in Headrace(str(root)).check_file("Sources/App/A.swift").skipped_checks]
    for check in ("function length", "duplicate bodies"):
        assert any(note.startswith(f"{check} for Swift (install the tree-sitter extra") for note in notes), notes
        assert not any(note.startswith(check) and "do not close" in note for note in notes), notes
    assert any(note.startswith("layer dependencies (") for note in notes), notes
    assert not any(note.startswith("layer dependencies") and "do not close" in note for note in notes), notes
