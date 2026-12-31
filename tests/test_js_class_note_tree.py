"""The class-method note of JavaScript and TypeScript, read from the syntax tree where the tree-sitter extra is installed
(queue row AZ14-1; the designer's answer 1 of 2026-12-04, B, conditions 1 and 2; the design of methods per class, W27
and RD2): by the reader that measures the language's function length (one reader for a language's size checks), the
class walk's records, exact; without the extra (or where tree-sitter does not read the file) Headrace's own reader,
approximate, which the file's analysis mode and the Analysis line say. Every test runs in both environments."""
import pytest

from conformance.language_note_projects import write
from headrace import Headrace, core_function_shapes, language_checks, tree_sitter_parser
from headrace.core_analysis_mode import OWN, OWN_TREE_SITTER, analysis_line
from headrace.language_checks import OWN as OWN_ENGINE, TREE_SITTER, Cell
from headrace.skip_notes import KINDS_NOT_NAMED

HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()
METHOD_NOTE = "function length for JavaScript/TypeScript (methods of classes are not measured)"
# A form the own reader reads wrongly (README's list): a signature whose return type is an object type is no method
CORNER = "abstract class A {\n  abstract load(): Promise<{ a: number }>;\n}\n"
METHOD = "export class A {\n  run() {\n    return 1;\n  }\n}\n"


def _check(tmp_path, rel: str, code: str):
    return Headrace(str(write(tmp_path, {"package.json": "{}\n", rel: code}))).check_file(rel)


def test_the_note_is_exact_with_the_extra_and_the_own_reader_s_without(tmp_path):
    """Conditions 1 and 2: the corner's false note is the own reader's; with the extra the tree gives none"""
    result = _check(tmp_path, "src/a.ts", CORNER)
    assert (METHOD_NOTE in result.skipped_checks) == (not HAS_TREE_SITTER)
    assert result.analysis_mode == (OWN_TREE_SITTER if HAS_TREE_SITTER else OWN)


def test_without_the_extra_the_analysis_line_says_the_own_reader_read_the_file(tmp_path):
    """Condition 2: where the note is the own reader's, the file's analysis mode is own and the Analysis line says so;
    with the extra it says nothing (every note is the tree's)"""
    result = _check(tmp_path, "src/a.ts", METHOD)
    assert METHOD_NOTE in result.skipped_checks
    line = analysis_line([("src/a.ts", result.analysis_mode)])
    assert line == (None if HAS_TREE_SITTER else "Analysis: own reader")


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the tree's reading needs the tree-sitter extra")
def test_with_the_extra_the_own_reader_is_not_asked(tmp_path, monkeypatch):
    """One reader for a language's size checks: where tree-sitter reads the file, no second reader of its classes"""
    def refused(code):
        raise AssertionError("the own reader was asked")
    monkeypatch.setattr(core_function_shapes, "js_class_method", refused)
    assert METHOD_NOTE in _check(tmp_path, "src/a.ts", METHOD).skipped_checks
    assert METHOD_NOTE not in _check(tmp_path / "b", "src/b.ts", CORNER).skipped_checks


@pytest.mark.parametrize("engine", [TREE_SITTER, OWN_ENGINE])
def test_the_reader_asked_is_the_one_of_the_language_table(engine, monkeypatch):
    """The guard of the reader (the brief's rule: ask the language table, do not compare language names): the note's
    reader follows the cell of the language's function length; a cell of another engine asks no tree"""
    from headrace import ts_class_report
    asked = []
    original = ts_class_report.class_method_report
    monkeypatch.setattr(ts_class_report, "class_method_report",
                        lambda *args, **kwargs: asked.append(args[0]) or original(*args, **kwargs))
    monkeypatch.setitem(language_checks.CELLS, ("typescript", "function length"), Cell(engine))
    held = core_function_shapes.class_method_held(CORNER, "typescript", "src/a.ts")
    assert bool(asked) == (engine == TREE_SITTER)
    assert held == (not (engine == TREE_SITTER and HAS_TREE_SITTER))


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the tree's reading needs the tree-sitter extra")
def test_a_declaration_file_s_declare_class_is_read_exactly(tmp_path):
    """The .d.ts example of the designer's question: an ambient class holds no method (T2); the own reader's note on a
    signature with an object return type is not given with the extra"""
    code = "declare class D {\n  load(): Promise<{ a: number }>;\n  run(a: string): { a: number }\n}\n"
    assert core_function_shapes.js_class_method(code)
    assert METHOD_NOTE not in _check(tmp_path, "src/types.d.ts", code).skipped_checks


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the tree's reading needs the tree-sitter extra")
def test_a_tree_with_an_error_names_no_class_method_and_says_so(tmp_path):
    """A tree with an error can lose a class or read one that is not there: no class-method note from it, and the
    file says that its kinds are not named (the rule of Swift's and C#'s trees, carried by the designer's rule 3)"""
    notes = _check(tmp_path, "src/a.ts", METHOD + "const x = (;\n").skipped_checks
    assert METHOD_NOTE not in notes
    assert any(KINDS_NOT_NAMED in note and note.startswith("function length for JavaScript/TypeScript") for note in notes)


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the tree's reading needs the tree-sitter extra")
def test_a_javascript_file_the_tsx_grammar_reads_is_read_from_its_tree(tmp_path):
    """As function length does: a .js file the JavaScript grammar cannot read is read by the TSX grammar"""
    code = "class A {\n  handler: (e: Event) => void\n  cfg: { a: number }\n}\n"
    notes = _check(tmp_path, "src/a.js", code).skipped_checks
    assert not [note for note in notes if "are not measured" in note]


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the tree's reading needs the tree-sitter extra")
def test_a_file_tree_sitter_does_not_read_keeps_the_own_reader_s_note(tmp_path, monkeypatch):
    """A file over the size limit with the extra: the own reader's note (not a silence), and its analysis mode says the
    own reader read it"""
    monkeypatch.setenv(tree_sitter_parser.TREE_SITTER_MAX_KB_ENV, "0.05")
    result = _check(tmp_path, "src/a.ts", CORNER)
    assert METHOD_NOTE in result.skipped_checks and result.analysis_mode == OWN


def test_a_text_without_the_keyword_class_is_read_by_neither(monkeypatch):
    from headrace import ts_class_report
    monkeypatch.setattr(ts_class_report, "class_method_report", lambda *args, **kwargs: pytest.fail("asked"))
    monkeypatch.setattr(core_function_shapes, "js_class_method", lambda code: pytest.fail("asked"))
    assert not core_function_shapes.class_method_held("const o = { run() { return 1; } };\n", "javascript")


CHANGELOG_CLAUSES = ("is read from the syntax tree, by the reader that measures the language's function length",
                     "an ambient class (`declare class`, a class of a `.d.ts` file) and a signature without a body hold none",
                     "the two readings agree on 98.1 % (13,667)")


def test_the_changelog_says_what_these_tests_hold():
    """Each clause of the CHANGELOG's line is held by a test above (the ambient class, the reader) or by the tool's
    figure (tests/conformance/js_class_agreement.py, run where the reference copies are)"""
    from pathlib import Path
    text = (Path(__file__).resolve().parent.parent / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert all(clause in text for clause in CHANGELOG_CLAUSES)


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the tool reads the tree-sitter tree")
def test_the_agreement_tool_reads_a_corpus(tmp_path, capsys):
    """The tool of condition 3 runs on a small corpus of the repository's own examples (the figure is measured where the
    reference copies are, not here)"""
    from pathlib import Path
    from conformance import js_class_agreement
    root = Path(__file__).resolve().parent.parent
    files = sorted(str(path.relative_to(root)) for path in (root / "examples").rglob("*")
                   if path.suffix in (".ts", ".js"))
    listed = tmp_path / "files.txt"
    listed.write_text("\n".join(files) + "\n", encoding="utf-8")
    assert js_class_agreement.main(["--groups", "20", "--files", str(listed)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("typescript: the readings agree on ") and lines[1].startswith("javascript: ")


UNREAD = "function length for JavaScript/TypeScript (tree-sitter could not read all of this file: " + KINDS_NOT_NAMED + ")"


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the tree's reading needs the tree-sitter extra")
def test_a_javascript_file_both_grammars_read_with_an_error_names_no_class_method(tmp_path):
    """The TSX parse of a .js file is taken only where its tree is clean: where the TSX tree holds an error too, the
    file names no class method and says its kinds are not named (the review's mutant 24)"""
    code = "class A {\n  run() {\n    return 1;\n  }\n}\nconst x = (;\n"
    notes = _check(tmp_path, "src/a.js", code).skipped_checks
    assert METHOD_NOTE not in notes and UNREAD in notes


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the tree's reading needs the tree-sitter extra")
def test_the_superset_on_the_text_decides_whether_the_tree_is_asked(tmp_path):
    """The review's L4, kept and pinned; since the stream js-kinds the tree is asked for the class method and the twelve
    kinds, so for a text that may hold one of them (ts_kinds.MAY_HOLD: an arrow, the word function or class, or a ) with
    a { after it), a superset on the text, which a comment or a string passes too. So a file with a syntax error gets
    the note that its kinds are not named when such a word stands anywhere in it (a comment included), and no such note
    without one: both notes are true, the first says more than it must (the review's mutant 27)"""
    error = "const x = (;\n"
    assert UNREAD in _check(tmp_path / "a", "src/a.js", "// a class of its own\n" + error).skipped_checks
    assert UNREAD in _check(tmp_path / "c", "src/c.js", "// a function of its own\n" + error).skipped_checks
    assert UNREAD not in _check(tmp_path / "b", "src/b.js", "// a kind of its own\n" + error).skipped_checks


# M1 of the review (condition 2 of the designer's answer 1 of 2026-12-04): wherever the note a file gets was read by the
# own reader, its result says so (its analysis mode own and the Analysis line), whatever the reason. A file of classes
# only: function length makes no parse of it, so the note's parse alone decides
CLASS_ONLY = "export abstract class Y {\n  abstract load(): Promise<{ a: number }>;\n}\n"
CLASS_ONLY_ERROR = "export class Y {\n  run() {\n    return 1;\n  }\n}\nconst x = (;\n"


def _failing(reason):
    def setup(monkeypatch):
        from headrace.ts_worker_io import TreeSitterFailure

        def fails(self, file_path, content, **kwargs):
            raise TreeSitterFailure(reason, "made to fail by the test")
        monkeypatch.setattr(tree_sitter_parser.TreeSitterParser, "parse_file", fails)
    return setup


def _too_large(monkeypatch):
    monkeypatch.setenv(tree_sitter_parser.TREE_SITTER_MAX_KB_ENV, "0.02")


# (the reason, its setup, the code, whether the own reader made the note, the mode, the Analysis line)
READERS = [
    ("read", None, CLASS_ONLY, False, OWN_TREE_SITTER, None),
    ("a tree with an error", None, CLASS_ONLY_ERROR, False, OWN_TREE_SITTER, None),
    ("too large", _too_large, CLASS_ONLY, True, OWN, "Analysis: own reader"),
    ("the worker failed", _failing("worker_failed"), CLASS_ONLY, True, OWN, "Analysis: own reader"),
    ("the worker timed out", _failing("timed_out"), CLASS_ONLY, True, OWN, "Analysis: own reader"),
]


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the reasons of a parse need the tree-sitter extra")
@pytest.mark.parametrize("reason,setup,code,own,mode,line", READERS, ids=[row[0] for row in READERS])
def test_the_result_says_which_reader_made_the_note(tmp_path, monkeypatch, reason, setup, code, own, mode, line):
    from headrace import ts_class_walk
    ts_class_walk._RECENT.clear()
    if setup is not None:
        setup(monkeypatch)
    asked = []
    original = core_function_shapes.js_class_method
    monkeypatch.setattr(core_function_shapes, "js_class_method", lambda text: asked.append(text) or original(text))
    result = _check(tmp_path, "src/y.ts", code)
    assert (bool(asked), result.analysis_mode, analysis_line([("src/y.ts", result.analysis_mode)])) == (own, mode, line)
    assert (METHOD_NOTE in result.skipped_checks) == own  # the own reader's false note; the tree gives none


def test_without_the_extra_the_note_and_the_mode_are_the_own_reader_s(tmp_path, monkeypatch):
    """The row of the reason "not installed", in both environments (a stand-in parser without grammars)"""
    from test_ts_class_report import NoGrammar
    monkeypatch.setattr(tree_sitter_parser, "get_tree_sitter_parser", lambda: NoGrammar())
    result = _check(tmp_path, "src/y.ts", CLASS_ONLY)
    assert METHOD_NOTE in result.skipped_checks
    assert (result.analysis_mode, analysis_line([("src/y.ts", result.analysis_mode)])) == (OWN, "Analysis: own reader")
