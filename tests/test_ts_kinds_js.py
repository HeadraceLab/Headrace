"""The twelve kinds of JavaScript/TypeScript function that function length does not measure, read from the tree of the
parse that measures the file (the stream js-kinds; queue row AZ14-1, the designer's answer 1 of 2026-12-04,
"Consequence": "with it they can be exact where the parser is installed").

A kind is named for an outermost function of the file (no function holds it) that the tree records no length for: a
function declaration, a named function expression and a function assigned to a const, let or var are measured where the
rules declare them, a class method is the class method note's, and what a function holds counts toward it. The forms
below try to make a false note (the brief's list: class fields holding arrow functions, getters and setters, overload
signatures, declare forms, decorators, object-literal methods, generators, async arrows, IIFEs, JSX and TSX). The forms
tree-sitter reads wrongly without marking an error are the rows of ts_kinds.JS_MISREADINGS: the file names no kind and
says so, as a file whose tree holds an error does."""
import pytest

from conformance.language_note_projects import write
from headrace import Headrace, tree_sitter_parser, ts_kinds

HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()
needs_the_extra = pytest.mark.skipif(not HAS_TREE_SITTER, reason="the grammar's reading needs the tree-sitter extra")

# The words of the note of a file whose kinds are not named (alone, or joined to the note of its unread functions)
_KINDS_NOT_NAMED = "the kinds of function that are not measured are not named)"

# (grammar, form, code, the kinds the file holds): one form a row, so that a form whose kind is wrong or missing is not
# hidden by another line of the same file giving that kind (the second look's mutants s01, s02)
FORMS = [
    ("javascript", "what an immediately invoked function holds counts toward it",
     "(function () {\n  exports.f = function () {};\n  run(() => 1);\n  const o = { m() {} };\n})();\n",
     ["immediately invoked function"]),
    ("javascript", "what a callback holds counts toward it", "run(() => ({ m() { return 1; }, f: () => 2 }));\n",
     ["callback at module level"]),
    ("javascript", "a measured function holds every form", "function f() {\n  run(() => 1);\n  exports.g = () => 1;\n"
     "  return { m() {}, p: () => 1 };\n}\nconst g = () => { (() => 1)(); };\n", []),
    ("javascript", "a class's getters, setters, constructor and methods (the class method note)",
     "class A {\n  constructor() {}\n  get v() { return 1; }\n  set v(x) {}\n  static m() {}\n  *g() {}\n"
     "  async n() {}\n}\n", []),
    ("javascript", "a generator assigned to module.exports", "module.exports = function* () { yield 1; };\n",
     ["anonymous function assigned to module.exports"]),
    ("javascript", "an async arrow function in a class field", "class A {\n  f = async () => 1;\n}\n",
     ["arrow function in a class field"]),
    ("javascript", "an async arrow function as a callback", "run(async () => 1);\n", ["callback at module level"]),
    ("javascript", "a member named exports of another object is a member, not module.exports (the review's r02)",
     "foo.exports = () => 1;\n", ["anonymous function assigned to a member"]),
    ("javascript", "a member named exports of exports is a member, not module.exports",
     "exports.exports = function () {};\n", ["anonymous function assigned to a member"]),
    ("javascript", "||= assigns an arrow function to a member", "obj.f ||= () => 1;\n",
     ["anonymous function assigned to a member"]),
    ("javascript", "&&= assigns a function to a member", "obj.g &&= function () {};\n",
     ["anonymous function assigned to a member"]),
    ("javascript", "??= assigns an arrow function to module.exports", "module.exports ??= () => 1;\n",
     ["arrow function assigned to module.exports"]),
    ("javascript", "||= assigns a function to module.exports", "module.exports ||= function () {};\n",
     ["anonymous function assigned to module.exports"]),
    ("javascript", "+= assigns no function (no kind of the twelve)", "obj.h += () => 1;\n", []),
    ("javascript", "||= to a plain variable (no kind of the twelve)", "x ||= () => 1;\n", []),
    ("typescript", "a logical assignment to a member, typed", "obj.f ??= (a: number): number => a;\n",
     ["anonymous function assigned to a member"]),
    ("javascript", "a function assigned to a plain variable (no kind of the twelve)", "let f;\nf = function () {};\n", []),
    ("javascript", "a function in an array (no kind of the twelve)", "const a = [() => 1];\n", []),
    ("javascript", "a function in a condition (no kind of the twelve)", "const b = ready ? () => 1 : null;\n", []),
    ("javascript", "a named function expression assigned to module.exports (measured)",
     "module.exports = function main() {\n  return 1;\n};\n", []),
    ("javascript", "a function expression called at once: the grammar's call is the program's",
     "exports.f = function () { return 1; }\n(function () {})();\n",
     ["callback at module level", "immediately invoked function"]),
    ("javascript", "an object literal called: the grammar's call is the program's",
     "const o = { m() {} }\n(function () {})();\n", ["callback at module level", "object literal method"]),
    ("javascript", "JSX: a function in an attribute is no kind of the twelve; a component is measured",
     "const C = () => <button onClick={() => run()} />;\nrender(<C f={() => 1} />, root);\n", []),
    ("javascript", "JSX: a default export", "export default () => <div />;\n", ["export default arrow"]),
    ("javascript", "a decorator's argument at module level", "@Component({ init: () => 1 })\nclass A {}\n",
     ["function in an object property"]),
    ("javascript", "a static block of an exported default class", "export default class {\n  static { init(); }\n}\n",
     ["class static block"]),
    ("typescript", "overload signatures and an implementation",
     "export function f(a: string): void;\nexport function f(a: number): void;\nexport function f(a: any) {\n"
     "  return a;\n}\n", []),
    ("typescript", "declare forms", "declare const o: { m(): void; f: () => void };\ndeclare function g(): void;\n"
     "declare class C {\n  f: () => void;\n  m(): void;\n  static { }\n}\ndeclare module 'm' {\n"
     "  export function h(): void;\n}\n", []),
    ("typescript", "an abstract class, a type and an interface",
     "abstract class A {\n  abstract f(): void;\n  g!: () => void;\n}\ntype F = () => void;\ninterface I {\n"
     "  m(): void;\n  f: () => void;\n}\n", []),
    ("typescript", "decorators on members", "class A {\n  @Input() set v(x: number) {}\n  @on(() => 1) x = 1;\n"
     "  @HostListener('click') handle() {}\n}\n", []),
    ("typescript", "a typed field holding an arrow function",
     "class A {\n  private readonly f: (x: number) => number = (x) => x;\n}\n", ["arrow function in a class field"]),
    ("typescript", "a typed object's arrow function property", "export const o: Handlers = { a: (x: number) => x };\n",
     ["function in an object property"]),
    ("typescript", "a typed object's method", "export const o: Handlers = { b(x: number) { return x; } };\n",
     ["object literal method"]),
    ("typescript", "export = an arrow function", "export = (a: number) => a;\n",
     ["arrow function assigned to module.exports"]),
    ("typescript", "as leaves a function where it stands (module.exports)", "module.exports = (() => 1) as unknown;\n",
     ["arrow function assigned to module.exports"]),
    ("typescript", "satisfies leaves a function where it stands (export default)",
     "export default (function () {}) satisfies F;\n", ["export default anonymous function"]),
    ("typescript", "! leaves a function where it stands (an object property)", "const o = { m: ((x: number) => x)! };\n",
     ["function in an object property"]),
    ("typescript", "<T> leaves a function where it stands (a callback)", "run(<F>(() => 1));\n",
     ["callback at module level"]),
    ("typescript", "as leaves a function where it stands (called at once)", "((() => 1) as Run)();\n",
     ["immediately invoked function"]),
    ("typescript", "an enum", "enum E { A, B }\n", []),
    ("typescript", "a namespace", "namespace N {\n  export const f = () => 1;\n  run(() => 1);\n}\n",
     ["callback at module level"]),
    ("tsx", "TSX: a class component's handler field and its render method",
     "class A extends React.Component {\n  handle = () => { this.setState({}); };\n  render() {\n"
     "    return <div onClick={this.handle} />;\n  }\n}\n", ["arrow function in a class field"]),
    ("tsx", "TSX: a generic arrow component (measured)", "const C = <T,>(p: P<T>) => <div />;\n", []),
    ("tsx", "TSX: a memo", "export default memo(() => <div />);\n", ["callback at module level"]),
]


@needs_the_extra
@pytest.mark.parametrize("grammar,form,code,kinds", FORMS, ids=[row[1] for row in FORMS])
def test_the_tree_names_the_kinds_a_file_holds_exactly(grammar, form, code, kinds):
    tree = tree_sitter_parser.TreeSitterParser(use_worker=False)._parsers[grammar].parse(code.encode("utf-8"))
    assert not tree.root_node.has_error, form
    assert ts_kinds.unmeasured_kinds(tree.root_node, grammar, code.encode("utf-8")) == kinds


@needs_the_extra
@pytest.mark.parametrize("grammar", ["javascript", "typescript", "tsx"])
def test_a_tree_with_an_error_names_no_kind(grammar):
    """A JS/TS tree with an error names no kind, only UNREAD_TREE, of which the file's note speaks (as Swift's and C#'s)"""
    code = b"run(() => 1);\nconst = ;\n"
    tree = tree_sitter_parser.TreeSitterParser(use_worker=False)._parsers[grammar].parse(code)
    assert tree.root_node.has_error
    assert ts_kinds.unmeasured_kinds(tree.root_node, grammar, code) == [ts_kinds.UNREAD_TREE]


@needs_the_extra
@pytest.mark.parametrize("grammar", ["javascript", "typescript", "tsx"])
def test_a_tree_whose_only_error_is_a_missing_node_names_no_kind(grammar):
    """A missing node (the grammar supplied a `)` the text lacks) and no ERROR node: a tree with an error all the same
    (the third look's mutant s05)"""
    code = b"run(() => 1);\nif (x { y(); }\n"
    root = tree_sitter_parser.TreeSitterParser(use_worker=False)._parsers[grammar].parse(code).root_node
    pending, errors = [root], []
    while pending:
        node = pending.pop()
        errors.extend([node] if node.is_missing or node.type == "ERROR" else [])
        pending.extend(node.children)
    assert root.has_error and errors and all(node.is_missing for node in errors)
    assert ts_kinds.unmeasured_kinds(root, grammar, code) == [ts_kinds.UNREAD_TREE]


# ---------- an error node the readers read as a form of valid code (RJ3's generator signature) ----------

# The reviewers' file of RJ3 (tests/test_js_generator_signatures.py), and one of a generator signature beside a measured
# function, a class method and a callback; and the same file without the signature (a tree with no error node)
_SIGNATURE = "function* gen(): Generator<number>;\n"
_BESIDE = ("function* gen(): any {\n  yield 1;\n}\nfunction measured() {\n  return 1;\n}\n"
           "class A {\n  m() {\n    return 1;\n  }\n}\nrun(() => 1);\n")
_SIGNATURE_FILES = [("the reviewers' file", "function* go(): Generator<number>;\nfunction* go(): any {\n  yield 1;\n}\n",
                     "function* go(): any {\n  yield 1;\n}\n"),
                    ("beside a measured function, a class method and a callback", _SIGNATURE + _BESIDE, _BESIDE)]


@needs_the_extra
@pytest.mark.parametrize("grammar", ["typescript", "tsx"])
@pytest.mark.parametrize("form,code,without", _SIGNATURE_FILES, ids=[row[0] for row in _SIGNATURE_FILES])
def test_a_generator_signature_is_no_error_of_the_tree_for_its_kinds(grammar, form, code, without):
    """The grammar reads a generator overload signature as an error node, which main's reader reads as a declaration
    without a body (RJ3): the kinds are named as for the file without it"""
    parsers = tree_sitter_parser.TreeSitterParser(use_worker=False)._parsers
    tree = parsers[grammar].parse(code.encode("utf-8"))
    assert tree.root_node.has_error, form  # the raw tree holds the error node
    plain = parsers[grammar].parse(without.encode("utf-8"))
    assert not plain.root_node.has_error
    assert ts_kinds.unmeasured_kinds(tree.root_node, grammar, code.encode("utf-8")) == \
        ts_kinds.unmeasured_kinds(plain.root_node, grammar, without.encode("utf-8"))


@needs_the_extra
@pytest.mark.parametrize("form,code,without", _SIGNATURE_FILES, ids=[row[0] for row in _SIGNATURE_FILES])
def test_a_file_with_a_generator_signature_says_what_the_file_without_it_says(tmp_path, form, code, without):
    """No "could not read all of this file" note; the class method and the callback are named"""
    def notes(rel, text):
        root = write(tmp_path / rel.replace("/", "-"), {"package.json": "{}", rel: text})
        return Headrace(str(root)).check_file(rel).skipped_checks
    held = notes("src/a.ts", code)
    assert not [note for note in held if "could not read" in note], held
    assert held == notes("src/a.ts", without)


# ---------- the forms tree-sitter reads wrongly without an error: one table (as SWIFT_MISREADINGS) ----------

_KNOWN_MISREADINGS = {"const f = () => {\n  return 1;\n}\n(function () {})();\n",
                      "export default function () {}\n(function () {})();\n",
                      "export default class {}\n[1, 2].forEach((x) => x);\n"}


def _misreadings():
    return getattr(ts_kinds, "JS_MISREADINGS", ())


def test_every_known_silent_misreading_of_the_js_grammars_is_a_row():
    """An arrow function with a block body, or a default export of a function or class declaration, followed by a line
    that starts with ( or [ or a template: JavaScript ends the statement there (no call or index of such a function is
    valid), the grammars read a call or an index of it"""
    rows = _misreadings()
    assert _KNOWN_MISREADINGS <= {sample for row in rows for sample in row.samples}
    assert all(row.form and row.grammar and row.reader and row.samples for row in rows)


@needs_the_extra
@pytest.mark.parametrize("grammar", ["javascript", "typescript"])
def test_every_js_row_s_sample_is_read_both_ways(monkeypatch, grammar):
    """With the row the file names no kind (UNREAD_TREE, the note says so); without it, what the grammar's reading
    would name (a grammar that stops misreading the form, or a rule that stops applying, fails here)"""
    rows = _misreadings()
    assert rows
    parser = tree_sitter_parser.TreeSitterParser(use_worker=False)._parsers[grammar]
    for row in rows:
        assert len(row.grammar_names) == len(row.samples), row.form
        for sample, grammar_names in zip(row.samples, row.grammar_names):
            source = sample.encode("utf-8")
            tree = parser.parse(source)
            assert not tree.root_node.has_error, (row.form, sample)
            assert ts_kinds.unmeasured_kinds(tree.root_node, grammar, source) == [ts_kinds.UNREAD_TREE], sample
            monkeypatch.setattr(ts_kinds, "JS_MISREADINGS", tuple(other for other in rows if other is not row))
            assert ts_kinds.unmeasured_kinds(tree.root_node, grammar, source) == list(grammar_names), sample
            monkeypatch.setattr(ts_kinds, "JS_MISREADINGS", rows)


@needs_the_extra
@pytest.mark.parametrize("code", ["const f = () => {\n  return 1;\n};\n(function () {})();\n",
                                  "export default function () {}\n;(function () {})();\n",
                                  "const f = () => 1\n(function () {})();\n"])
def test_a_statement_the_program_ends_is_no_misreading(code):
    """A ; ends the arrow function or the default export, and an arrow function with an expression body takes the call
    into its body, as JavaScript does: the kinds are named"""
    tree = tree_sitter_parser.TreeSitterParser(use_worker=False)._parsers["javascript"].parse(code.encode("utf-8"))
    assert ts_kinds.UNREAD_TREE not in ts_kinds.unmeasured_kinds(tree.root_node, "javascript", code.encode("utf-8"))


# ---------- the check: one parse, the language table's reader, the note of a tree it cannot trust ----------

def _counted_parses(monkeypatch):
    calls = []
    original = tree_sitter_parser.TreeSitterParser.parse_file

    def counted(self, file_path, content, **kwargs):
        calls.append(file_path)
        return original(self, file_path, content, **kwargs)
    monkeypatch.setattr(tree_sitter_parser.TreeSitterParser, "parse_file", counted)
    return calls


@needs_the_extra
def test_the_kinds_of_a_measured_file_cost_no_second_parse(tmp_path, monkeypatch):
    """The kinds of a file whose functions are measured come from that parse (the class walk's report, which the class
    method note asks for too): the notes add no parse to those the measurement makes (the scan's and the check's).
    Mutant: the report parses the file again"""
    from headrace import core_function_shapes
    code = "export function f() {\n  return 1;\n}\nrun(() => 1);\nclass A {\n  m() {}\n}\n"
    calls = _counted_parses(monkeypatch)
    notes = Headrace(str(write(tmp_path / "a", {"package.json": "{}", "src/a.js": code}))).check_file("src/a.js")
    assert "function length for JavaScript/TypeScript (methods of classes and callbacks at module level are not " \
           "measured)" in notes.skipped_checks, notes.skipped_checks
    with_notes = list(calls)
    calls.clear()
    monkeypatch.setattr(core_function_shapes, "_class_report", lambda code, language, path: None)
    Headrace(str(write(tmp_path / "b", {"package.json": "{}", "src/a.js": code}))).check_file("src/a.js")
    assert with_notes == calls and calls, (with_notes, calls)


@needs_the_extra
def test_a_file_without_a_function_is_parsed_for_its_kinds_only_when_it_may_hold_one(tmp_path, monkeypatch):
    root = write(tmp_path, {"package.json": "{}", "src/a.js": "module.exports = { m() { return 1; } };\n",
                            "src/b.js": "module.exports = [1, 2];\n"})
    guard = Headrace(str(root))
    calls = _counted_parses(monkeypatch)
    assert "function length for JavaScript/TypeScript (object literal methods are not measured)" in \
        guard.check_file("src/a.js").skipped_checks
    assert not [note for note in guard.check_file("src/b.js").skipped_checks if "not measured" in note]
    assert len(calls) == 1, calls
    assert not ts_kinds.MAY_HOLD["javascript"]("module.exports = [1, 2];\n")


@needs_the_extra
def test_the_kinds_are_read_by_the_reader_the_language_table_names(monkeypatch):
    """One reader per language for its size checks: where the table's cell of function length is not tree-sitter's,
    no kind is read from a tree (no second reader of the kinds)"""
    from headrace import core_function_shapes
    assert "callback at module level" in core_function_shapes.shapes_in("run(() => 1);\n", "javascript", None, "src/a.js")
    monkeypatch.setattr(core_function_shapes, "engine", lambda language, check: "own")
    assert core_function_shapes.shapes_in("run(() => 1);\n", "javascript", None, "src/a.js") == frozenset()


@needs_the_extra
@pytest.mark.parametrize("rel,code", [("src/a.js", "run(() => 1);\nconst = ;\n"),
                                      ("src/a.ts", "export default function () {}\n(function () {})();\n"),
                                      ("src/a.js", "const f = () => {\n  return 1;\n}\n(function () {})();\n"),
                                      # a class beside them: no class method either (the review's r10)
                                      ("src/a.js", "class A {\n  m() {\n    return 1;\n  }\n}\nconst f = () => {\n"
                                                   "  return 1;\n}\n(function () {})();\n"),
                                      ("src/a.ts", "class A {\n  m() {\n    return 1;\n  }\n}\nrun(() => 1);\n"
                                                   "const = ;\n")])
def test_a_tree_the_reader_cannot_trust_names_no_kind_and_says_so(tmp_path, rel, code):
    root = write(tmp_path, {"package.json": "{}", rel: code})
    notes = Headrace(str(root)).check_file(rel).skipped_checks
    assert not [note for note in notes if note.endswith("are not measured)")], notes
    assert any(note.startswith("function length for JavaScript/TypeScript (tree-sitter could not read")
               and note.endswith(_KINDS_NOT_NAMED) for note in notes), notes


_MISREADINGS_SENTENCE = ("and so does a file that holds a form the JavaScript and TypeScript grammars read wrongly without "
                         "marking an error: ")


def test_the_readme_names_every_row_of_the_js_table():
    """GUIDE's sentence of the forms the grammars are known to misread is the table's, row for row"""
    from pathlib import Path
    readme = (Path(__file__).resolve().parent.parent / "docs/GUIDE.md").read_text(encoding="utf-8")
    rows = _misreadings()
    assert rows
    forms = [f"{row.form} (the grammar gives {row.grammar})" for row in rows]
    listed = forms[0] if len(forms) == 1 else "; ".join(forms[:-1]) + "; and " + forms[-1]
    assert _MISREADINGS_SENTENCE + listed + "." in readme


def test_the_changelog_names_every_row_in_the_table_s_words():
    """The CHANGELOG's entry names the twelve rows by the words of their notes, the misreadings by the table's forms,
    and the module that reads them"""
    from pathlib import Path
    from headrace.language_checks import UNMEASURED_SHAPES
    from headrace.ts_kinds_js import KINDS_BY_PLACE
    changelog = (Path(__file__).resolve().parent.parent / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    entry = next(line for line in changelog.splitlines() if "the stream js-kinds" in line)
    words = [UNMEASURED_SHAPES["javascript"][kind] for kind in KINDS_BY_PLACE]
    assert ", ".join(words[:-1]) + ", or " + words[-1] in entry
    assert set(KINDS_BY_PLACE) == set(UNMEASURED_SHAPES["javascript"]) - {"class method"}
    assert UNMEASURED_SHAPES["javascript"] == UNMEASURED_SHAPES["typescript"]
    assert "`headrace.ts_kinds_js`" in entry


@needs_the_extra
def test_a_js_file_the_javascript_grammar_cannot_read_gets_the_kinds_of_its_tsx_parse(tmp_path):
    """As its function lengths and its class records: a .js file whose JavaScript tree holds an error is read by the TSX
    grammar, and the kinds of a clean TSX tree are named (mutant j21: the first parse's)"""
    code = "run((a: number): number => a);\n"
    root = write(tmp_path, {"package.json": "{}", "src/a.js": code})
    notes = Headrace(str(root)).check_file("src/a.js").skipped_checks
    assert "function length for JavaScript/TypeScript (callbacks at module level are not measured)" in notes, notes
