"""The kinds of Go, Java, Kotlin, Rust, PHP and C++ function read from the tree of the parse that measures the file
(queue row KN-1, the lead's ruling of 2026-12-04; headrace.ts_kinds).

The test that lets a file through to a parse of its own (MAY_HOLD) is a superset: every sample of every such row and
every kind of the kinds table passes it (the reference copies are run in a scratch script, the report says how).
Every sample is read by the grammar without an error. The parse that measures a file leaves its kinds, so its note
costs no second parse; a file that cannot hold a kind is not parsed for it; the worker's answer carries the kinds, and
an answer without them says nothing of them (None), which the note does not read as "none"."""
import pytest

from conformance.function_kinds import KINDS
from conformance.kind_samples import TREE_READ
from conformance.language_note_projects import write
from test_js_kinds_docs import NO_EXTRA_INSTALL
from headrace import Headrace, tree_sitter_parser, ts_kinds
from headrace.core_function_shapes import tree_kinds
from headrace.ts_languages import TSFileResult

HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()
_SAMPLES = [(language, shape, group, form, code) for (language, shape), (_, _, samples) in sorted(TREE_READ.items())
            for group, listed in samples.items() for form, code in listed]


# The grammar a sample of a language is read with: JavaScript's and TypeScript's by their path (their grammar of the
# same name; the class walk's report asks for the parse)
_GRAMMARS = {**{language: tree for language, (tree, _) in ts_kinds.TREE_LANGUAGES.items()},
             **{language: language for language in ("javascript", "typescript")}}


def test_every_tree_row_is_a_language_of_the_tree():
    """Every language whose rows are read from the tree: the eight of TREE_LANGUAGES and JavaScript and TypeScript, read
    by the parse their path asks for (the stream js-kinds)"""
    assert {language for language, _ in TREE_READ} == set(ts_kinds.TREE_LANGUAGES) | {"javascript", "typescript"}


@pytest.mark.parametrize("language,shape,group,form,code", [row for row in _SAMPLES if row[2] != "negative"])
def test_every_sample_that_holds_a_kind_passes_the_test_on_its_text(language, shape, group, form, code):
    assert ts_kinds.MAY_HOLD[language](code)


@pytest.mark.parametrize("language,kind", [(language, kind) for language in sorted(_GRAMMARS)
                                           for kind in KINDS[language] if (language, kind) in TREE_READ])
def test_every_kind_of_the_kinds_table_passes_the_test_on_its_text(language, kind):
    """The kinds table's file of every kind read from the tree"""
    assert ts_kinds.MAY_HOLD[language](KINDS[language][kind].text)


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the grammar's reading needs the tree-sitter extra")
@pytest.mark.parametrize("language,shape,group,form,code", _SAMPLES)
def test_the_grammar_reads_every_sample_without_an_error(language, shape, group, form, code):
    grammar = _GRAMMARS[language]
    tree = tree_sitter_parser.TreeSitterParser(use_worker=False)._parsers[grammar].parse(code.encode("utf-8"))
    assert not tree.root_node.has_error


def _counted_parses(monkeypatch):
    calls = []
    original = tree_sitter_parser.TreeSitterParser.parse_file

    def counted(self, file_path, content, **kwargs):
        calls.append(file_path)
        return original(self, file_path, content, **kwargs)
    monkeypatch.setattr(tree_sitter_parser.TreeSitterParser, "parse_file", counted)
    return calls


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the parse needs the tree-sitter extra")
def test_the_note_of_a_measured_file_costs_no_second_parse(tmp_path, monkeypatch):
    """The kinds of a file whose functions are measured come from that parse: the note never asks for one of its own
    (it would first ask MAY_HOLD). Mutant: the note parses the file again"""
    code = "package a\n\nvar F = func() {}\n\nfunc G() int {\n\treturn 1\n}\n"
    root = write(tmp_path, {"go.mod": "module a\n", "src/a.go": code})
    guard = Headrace(str(root))
    asked = []
    monkeypatch.setitem(ts_kinds.MAY_HOLD, "go", lambda text: asked.append(text) or True)
    notes = guard.check_file("src/a.go").skipped_checks
    assert "function length for Go (function literals at package level are not measured)" in notes
    assert not asked


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the parse needs the tree-sitter extra")
def test_a_file_without_a_function_is_parsed_for_its_kinds_only_when_it_may_hold_one(tmp_path, monkeypatch):
    root = write(tmp_path, {"go.mod": "module a\n", "src/a.go": "package a\n\nvar F = func() {}\n",
                            "src/b.go": "package a\n\nvar X = 1\n"})
    guard = Headrace(str(root))
    calls = _counted_parses(monkeypatch)
    assert "function length for Go (function literals at package level are not measured)" in \
        guard.check_file("src/a.go").skipped_checks
    assert not [note for note in guard.check_file("src/b.go").skipped_checks if "not measured" in note]
    assert len(calls) == 1, calls


def test_the_answer_of_the_worker_carries_the_kinds():
    result = TSFileResult(path="a.go", language="go", unmeasured_kinds=["function literal at package level"])
    assert TSFileResult.from_answer("a.go", result.answer()).unmeasured_kinds == ["function literal at package level"]
    assert TSFileResult.from_answer("a.go", {"language": "go"}).unmeasured_kinds is None


def test_an_answer_without_the_kinds_is_said_not_read_as_none(monkeypatch):
    """A parse whose answer carries no kinds (None): no note of a kind, and one warning that says so"""
    from headrace import ts_worker_io
    said = []
    monkeypatch.setattr(ts_worker_io, "_warn_once", lambda key, message: said.append(message))
    from collections import OrderedDict
    monkeypatch.setattr(ts_kinds, "_RECENT", OrderedDict())  # the remembered parses of this test alone
    code = "package a\n\nvar F = func() {}\n"
    ts_kinds.remember_kinds("go", code, None)
    assert tree_kinds(code, "go") == frozenset()
    assert said and "names no kinds of function" in said[0]


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the parse needs the tree-sitter extra")
@pytest.mark.parametrize("form,code", [
    ("a test head read as a call and a block", 'TEST_CASE("x") {\n    REQUIRE(check([](int) { return false; }));\n}\n'),
    ("a line continued by a backslash (a #define's body)", "static const int g = [](){ \\\n    return 1; \\\n}();\n")])
def test_a_cpp_lambda_in_code_the_grammar_read_outside_a_function_is_no_kind(form, code):
    """Found on the reference copies (Catch2's TEST_CASE bodies, json's and Catch2's macro bodies): a lambda under a
    statement of a function body at the declaration level, or on a line a backslash continues, lies in a measured test
    or in a macro, not in the namespace's own code. Mutants: either rule left out"""
    tree = tree_sitter_parser.TreeSitterParser(use_worker=False)._parsers["cpp"].parse(code.encode("utf-8"))
    assert ts_kinds.unmeasured_kinds(tree.root_node, "cpp", code.encode("utf-8")) == []


# ---------- the documents' sentences, each clause checked by a run (the pattern of CHANGELOG_CLAUSES) ----------

# GUIDE's install sentence; its part on the files without the extra is test_js_kinds_docs' NO_EXTRA_INSTALL, read
# from there so that the one sentence is held in one place
_NO_EXTRA = ("Without it, function length is not measured for those languages, and " + NO_EXTRA_INSTALL
             + " (such as a callback at module level, a function literal at package level or a lambda at namespace "
             "level): only the parser can tell whether it holds one, and its result says that the own reader alone "
             "read it (a known silence, see Known limitations).")
_KNOWN_CASE = ("and the known case in which a function the rules declare is left unmeasured without a note, a JavaScript "
               "`let` on a line of its own (a Rust function inside a macro invocation such as `cfg_if! { ... }` is named "
               "by `function length for Rust (functions in macro invocations are not measured)`)")
_CFG_IF = "cfg_if::cfg_if! {\n    if #[cfg(unix)] {\n        pub fn f() -> i32 {\n            1\n        }\n    }\n}\n"


def _documents():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    return (root / "docs/GUIDE.md").read_text(encoding="utf-8"), (root / "docs" / "API.md").read_text(encoding="utf-8")


def test_the_documents_say_what_a_function_less_file_gets_without_the_extra(tmp_path):
    readme, _ = _documents()
    assert _NO_EXTRA in readme
    root = write(tmp_path, {"go.mod": "module a\n", "src/a.go": "package a\n\nvar F = func() {}\n"})
    notes = Headrace(str(root)).check_file("src/a.go").skipped_checks
    held = "function length for Go (function literals at package level are not measured)" in notes
    assert held == HAS_TREE_SITTER, notes
    assert not [note for note in notes if note.startswith("function length")] or HAS_TREE_SITTER, notes


def test_the_documents_say_a_function_in_a_macro_invocation_is_named(tmp_path):
    readme, api = _documents()
    assert _KNOWN_CASE in readme and _KNOWN_CASE in api
    root = write(tmp_path, {"Cargo.toml": "[package]\nname = \"a\"\n", "src/lib.rs": _CFG_IF})
    notes = Headrace(str(root)).check_file("src/lib.rs").skipped_checks
    assert ("function length for Rust (functions in macro invocations are not measured)" in notes) == HAS_TREE_SITTER


# ---------- the grammar's silent misreadings of Swift: one table (the lead's ruling 1 of round 3) ----------

# The samples of the forms known today; a form found later is a row of ts_kinds.SWIFT_MISREADINGS with its sample
_KNOWN_MISREADINGS = {"#if _runtime(_ObjC)\nimport Foundation\n#endif\nlet x = 1\n",
                      "defer {\n    print(1)\n}\nprint(2)\n",
                      "let window = lower\n    ..< upper\n",
                      "var window = lower\n    ... upper\n"}
_MISREADINGS_SENTENCE = ("tree-sitter-swift reads a few forms of valid Swift wrongly without marking an error, and the "
                         "reader names no kind there: ")


def _misreadings():
    return getattr(ts_kinds, "SWIFT_MISREADINGS", ())


def test_every_known_silent_misreading_of_the_swift_grammar_is_a_row():
    """The forms tree-sitter-swift reads wrongly and marks no error (`#if _runtime(...)`, `defer { }`, a range
    operator starting a line that continues a declaration): rows of one table, each with its sample"""
    rows = _misreadings()
    assert _KNOWN_MISREADINGS <= {sample for row in rows for sample in row.samples}
    assert all(row.form and row.grammar and row.reader and row.samples for row in rows)


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the grammar's reading needs the tree-sitter extra")
def test_every_row_s_sample_is_read_both_ways(monkeypatch):
    """With the row the reader names what the sample holds; without it, what the grammar's reading would name (so a
    grammar that stops misreading the form, or a rule that stops applying, fails here)"""
    rows = _misreadings()
    assert rows
    parser = tree_sitter_parser.TreeSitterParser(use_worker=False)._parsers["swift"]
    for row in rows:
        for sample in row.samples:
            source = sample.encode("utf-8")
            tree = parser.parse(source)
            assert not tree.root_node.has_error, (row.form, sample)
            assert ts_kinds.unmeasured_kinds(tree.root_node, "swift", source) == list(row.named), (row.form, sample)
            monkeypatch.setattr(ts_kinds, "SWIFT_MISREADINGS", tuple(other for other in rows if other is not row))
            assert ts_kinds.unmeasured_kinds(tree.root_node, "swift", source) == list(row.grammar_names), \
                (row.form, sample)
            monkeypatch.setattr(ts_kinds, "SWIFT_MISREADINGS", rows)


def test_the_readme_names_every_row_of_the_table():
    """GUIDE's sentence of the forms the reader is known to misread is the table's, row for row"""
    readme, _ = _documents()
    rows = _misreadings()
    assert rows
    forms = [f"{row.form} (the grammar gives {row.grammar})" for row in rows]
    listed = forms[0] if len(forms) == 1 else "; ".join(forms[:-1]) + "; and " + forms[-1]
    assert _MISREADINGS_SENTENCE + listed + "." in readme


def test_defer_is_matched_as_a_word():
    """A call whose name starts with defer is no defer block (review F4): its closure keeps its note"""
    code = b"deferred { print(1) }\n"
    if not HAS_TREE_SITTER:
        pytest.skip("the grammar's reading needs the tree-sitter extra")
    tree = tree_sitter_parser.TreeSitterParser(use_worker=False)._parsers["swift"].parse(code)
    assert "closure passed to a call at file level" in ts_kinds.unmeasured_kinds(tree.root_node, "swift", code)
