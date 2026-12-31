"""Whether a JavaScript/TypeScript or Swift file holds a shape of function the function length check does not
measure (src/headrace/core_function_shapes.py; ruling Q10 (b)), read without a parser: by the reader alone, and as the
note of a file's check result."""
from pathlib import Path

import pytest
from _timing import in_turn

from conformance.language_note_projects import write
from headrace import Headrace, tree_sitter_parser
from headrace.core_function_shapes import js_class_method, shapes_in
from headrace.language_checks import UNMEASURED_SHAPES
from headrace.skip_notes import FUNCTION_LENGTH_LABELS, KINDS_NOT_NAMED


# With the extra a JavaScript/TypeScript file's class-method note is read from the tree (exact; the designer's answer 1 of
# 2026-12-04); without it by the own reader, approximate: a known corner of the own reader is seen in this environment
HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()


def _shape_notes(notes) -> list:
    """The notes of unmeasured shapes (not the note of a tree with an error, whose words name the kinds)"""
    return [note for note in notes if "are not measured" in str(note) and KINDS_NOT_NAMED not in str(note)]


def _class_method_notes(notes) -> list:
    """The notes that name the methods of classes (the twelve JS/TS kinds read from the tree with the extra, which the
    files of these tests may also hold, are told apart by tests/test_shape_readers.py and tests/test_ts_kinds_js.py)"""
    return [note for note in _shape_notes(notes) if "methods of classes" in str(note)]


def _own(code: str) -> set:
    """The own reader's answer (core_function_shapes.js_class_method), the one a file without the extra gets"""
    return {"class method"} if js_class_method(code) else set()


@pytest.mark.parametrize("code,holds", [
    ("class A {\n  constructor(x) {\n    this.x = x;\n  }\n}\n", True),
    ("class A {\n  get x() {\n    return 1;\n  }\n}\n", True),
    ("class A {\n  static async *items(a = {b: 1}) {\n    yield a;\n  }\n}\n", True),
    ("const A = class extends B {\n  run() {\n    return 1;\n  }\n};\n", True),
    ("class A {\n  @dec() name;\n  @HostListener('x') onX() {\n    return 1;\n  }\n}\n", True),
    ("class A {\n  run(): { a: number } {\n    return { a: 1 };\n  }\n}\n", True),
    ("class A {\n  x = 1;\n  y = () => {\n    return 2;\n  };\n  z = compute();\n  static {\n    init();\n  }\n}\n",
     False),
    ("class A {\n  abstract run(): void;\n}\n", False),
    ("class A {\n  @Input() options = {\n    a: 1,\n  };\n}\n", False),
    # Review of Q10, M1: TypeScript fields whose annotations hold ( or [ before an object type are no methods
    ("class X {\n  @Input() options: { a: number; b: string };\n  @Input() name: string;\n}\n", False),
    ("class A {\n  @Input()\n  opts: { a: number };\n}\n", False),
    ("class A {\n  [key: string]: { a: number };\n}\n", False),
    ("class A {\n  pair: [number, string]\n  cfg: { a: number }\n}\n", False),
    ("class A {\n  handler: (e: Event) => void\n  cfg: { a: number }\n}\n", False),
    # an Allman-style method, a computed method name, implements, braces in generics and heritage (L1, L3)
    ("class A {\n  run()\n  {\n    return 1;\n  }\n}\n", True),
    ("class A {\n  run(): number\n  {\n    return 1;\n  }\n}\n", True),
    ("class A {\n  [Symbol.iterator]() {\n    return 1;\n  }\n}\n", True),
    ("class A implements I {\n  run() {\n    return 1;\n  }\n}\n", True),
    ("class App extends React.Component<{}, {}> {\n  render() {\n    return 1;\n  }\n}\n", True),
    ("class Store<T extends { id: string }> {\n  add(item: T) {\n    return item;\n  }\n}\n", True),
    # Second look at Q10, M1: a class expression inside ( or [, and a class head left open in code without ;
    ("customElements.define('x-a', class extends HTMLElement {\n  connectedCallback() {\n    this.x = 1;\n  }\n});\n",
     True),
    ("(class {\n  i() {\n    return 1;\n  }\n});\n", True),
    ("const xs = [class {\n  run() {\n    return 1;\n  }\n}];\n", True),
    ("f(class {})\nfunction g(a) {\n  if (a) {\n    return 1\n  }\n}\n", False),
    ("vi.stubGlobal('M', class M {})\nconst o = {\n  run(a) {\n    if (a) {\n      return 1\n    }\n  },\n}\n", False),
    ("class A extends React.Component<{ fn: any; params: any }> {\n  render() {\n    return 1;\n  }\n}\n", True),
    # Second look, L1: the witnesses of the mutants X01, X06, X10, X11, X12 with the reader's answers
    ("class A {\n  x: number\n  run() {\n    return 1\n  }\n}\n", True),
    ("class A extends mixin({ a: 1 }) {\n  run() {\n    return 1;\n  }\n}\n", True),
    ("class A {\n  handler =\n    (e) => {\n      return e\n    }\n}\n", False),
    ("abstract class A {\n  abstract run(): void;\n  cfg: { a: number };\n}\n", False),
    ("class A {\n  @ng.Input() opts: { a: number };\n}\n", False),
    # Second look, L2: a field with a generic argument holding braces and a call, then an object-typed field
    ("class A {\n  private cache = new Map<string, { v: number }>()\n  cfg: { a: number }\n}\n", False),
    # Third look, L1: the word class in JSX text inside a bracket ends with the bracket (not past the ;)
    ("function A() {\n  return (<p>first class citizen</p>);\n}\nfunction B(x, y) {\n  if (x) {\n    if (y) {\n"
     "      for (const k of x) {\n        use(k);\n      }\n    }\n  }\n}\n", False),
    ("const T = () => (\n  <table>\n    <tr><td>class Foo</td></tr>\n  </table>\n);\nfunction f(a) {\n"
     "  while (a) {\n    if (a.next) {\n      a = a.next;\n    }\n  }\n}\n", False),
    ("export function A({ c }) {\n  return (\n    <div>\n      Pick a class\n    </div>\n  );\n}\n"
     "function f(a) {\n  while (a) {\n    if (a.next) {\n      a = a.next;\n    }\n  }\n}\n", False),
    # Third look, L2: the witnesses of the mutants H02, H08, H10, H15 with the reader's answers
    ("foo(class A<T extends { a: 1 }> {\n  m() {\n    return 1\n  }\n})\n", True),
    ("class A extends (x < 1 ? B : C) {\n  m() {\n    return 1\n  }\n}\n", True),
    ("function A() {\n  return <p>first class citizen</p>;\n}\nfunction B(x) {\n  if (x) {\n"
     "    for (const k of x) {\n      use(k);\n    }\n  }\n}\n", False),
    ("class A {\n  x = class { m() { return 1 } }\n}\n", True),
    ("class A {\n  abstract run(): void\n}\nclass B {\n  cfg: { a: number }\n}\n", False),
    ("const o = {\n  run() {\n    return 1;\n  }\n};\n", False),
    ("// class A { run() { } }\nconst s = 'class B { run() { } }';\nfunction f() {\n  return s;\n}\n", False),
    ("const o = { class: 1 };\nfunction f() {\n  return o;\n}\n", False),
])
def test_a_javascript_class_method_is_told_apart(code, holds, tmp_path):
    for suffix in (".js", ".ts"):
        rel = f"src/a{suffix}"
        result = Headrace(str(write(tmp_path, {"package.json": "{}\n", rel: code}))).check_file(rel)
        assert bool(_class_method_notes(result.skipped_checks)) == holds, (suffix, result.skipped_checks)
        assert ("class method" in shapes_in(code, "typescript" if suffix == ".ts" else "javascript")) == holds


@pytest.mark.parametrize("code,holds", [
    ("struct A {\n    var x: Int {\n        get { return 1 }\n        set { }\n    }\n}\n", "computed property"),
    ("var shared: Int {\n    return 1\n}\n", "computed property"),
    ("struct V {\n    @ViewBuilder var body: some View {\n        Text()\n    }\n}\n", "computed property"),
    ("func + (left: A, right: A) -> A {\n    return left\n}\n", "operator function"),
    ("struct A {\n    var x: Int = 0 {\n        didSet { }\n    }\n    var y: Int {\n        willSet { }\n    }\n}\n",
     None),
    ("protocol P {\n    var x: Int { get set }\n    static func + (left: Self, right: Self) -> Self\n}\n", None),
    ("protocol P {\n    var a: Int { get async throws }\n    var b: Int { mutating get nonmutating set }\n}\n", None),
    # Second look, L2: typed throws and __consuming in a requirement
    ("protocol P {\n    var x: Int { get throws(MyError) }\n    var y: Int { __consuming get }\n}\n", None),
    ("struct A {\n    lazy var x: Int = {\n        return 1\n    }()\n}\n", None),
    ("func f() -> Int {\n    var local: Int {\n        return 1\n    }\n    return local\n}\n", None),
])
def test_a_swift_computed_property_and_operator_function_are_told_apart(code, holds, tmp_path):
    files = {"Package.swift": "// swift-tools-version:5.9\n", "Sources/App/A.swift": code}
    result = Headrace(str(write(tmp_path, files))).check_file("Sources/App/A.swift")
    words = UNMEASURED_SHAPES["swift"].get(holds)
    # main's two shapes (the kinds of queue row KN-1, read from the tree, are told apart by tests/test_shape_readers.py)
    kinds = [UNMEASURED_SHAPES["swift"][kind] for kind in _KINDS_OF_KN1 if kind in UNMEASURED_SHAPES["swift"]]
    # (a tree with an error says that its kinds are not named: tests/test_unread_tree_note.py)
    assert [note for note in _shape_notes(result.skipped_checks) if not any(word in note for word in kinds)
            and KINDS_NOT_NAMED not in note] == (
        [f"function length for {FUNCTION_LENGTH_LABELS['swift']} ({words} are not measured)"] if holds else [])
    assert shapes_in(code, "swift") - _KINDS_OF_KN1 == ({holds} if holds else set())


# ---------- the three corners of triage st-23: the JavaScript ones pinned as built (known cases; no score changes), the
# Swift one ruled a defect on 2026-12-02 (queue row SR-1) ----------

README = Path(__file__).resolve().parent.parent / "docs/GUIDE.md"
NESTED_CLASS = "class A {\n  h = wrap(class {}) ?? ((e) => e)\n  cfg: { a: number }\n}\n"
NESTED_CLASS_SENTENCE = (
    "Whether a file holds a method of a class, which its `skipped_checks` then says, is read on the masked text: in "
    "code without semicolons, a class field whose value holds a class expression followed by a `(` (or a class "
    "expression with a member that has a parameter list and no body), followed by a field with an object type or a "
    "static block, reads as a method, so the file says so although it holds no method; a class expression followed "
    "by a `)`, as in `wrap(class {})`, gives no such note.")
ARROW_SENTENCE = ("A class field whose value starts on the line after its `=` with an arrow function whose `{` stands "
                  "on a line of its own also reads as a method.")
SWIFT_SENTENCE = ("A computed property is recognized with a line break at any token boundary of its head, such as right "
                  "after `var`, before or after its `:`, or a `{` on the line after its type, and its file says that "
                  "computed properties are not measured.")


def _noted_and_plain(root, noted: str, plain: str, suffix: str):
    """The check results of a file with the code noted and of one with the code plain, in one project"""
    guard = Headrace(str(write(root, {"package.json": "{}\n", f"src/a{suffix}": noted, f"src/b{suffix}": plain})))
    return guard.check_file(f"src/a{suffix}"), guard.check_file(f"src/b{suffix}")


@pytest.mark.parametrize("code", [
    "class A {\n  y = () =>\n  {\n    return 2;\n  };\n}\n",
    "class A {\n  y = (e) =>\n    {\n      return e\n    }\n  z = 1\n}\n"])
def test_an_arrow_field_whose_brace_is_on_the_next_line_is_no_method(code, tmp_path):
    """Corner 1 (Q10 open point 4): an arrow function field whose ( stands on the line of the = and whose { stands
    on the line after the =>; no note, as tree-sitter reads it (a public_field_definition, no method_definition)"""
    for suffix in (".js", ".ts"):
        result = Headrace(str(write(tmp_path, {"package.json": "{}\n", f"src/a{suffix}": code}))).check_file(
            f"src/a{suffix}")
        assert _class_method_notes(result.skipped_checks) == [], suffix


@pytest.mark.parametrize("head", ["handler =", "handler: H ="])
def test_an_arrow_field_whose_value_starts_on_the_next_line_gives_a_false_note(head, tmp_path):
    """Corner 1, the form the review of this branch found (M1): the value starts on the line after the =, the arrow's
    ( on its own line and its { on the next; the reader reads a method (a known false note: tree-sitter reads one
    field and no method), which GUIDE's "JS/TS recognition is approximate" names. The note changes no score"""
    code = f"class A {{\n  {head}\n    (e) =>\n    {{\n      return e\n    }}\n}}\n"
    plain = code.replace("\n    (e) =>\n    {", " (e) => {")
    for suffix in (".js", ".ts"):
        noted, plain_result = _noted_and_plain(tmp_path / suffix[1:], code, plain, suffix)
        # the own reader's false note, where it reads the file (without the extra); none from the tree
        assert len(_class_method_notes(noted.skipped_checks)) == (0 if HAS_TREE_SITTER else 1)
        assert _class_method_notes(plain_result.skipped_checks) == []
        assert (noted.risk_score, noted.go_ahead) == (plain_result.risk_score, plain_result.go_ahead)
    assert _own(code) == {"class method"}
    assert ARROW_SENTENCE in README.read_text(encoding="utf-8")


@pytest.mark.parametrize("swift", [
    "struct A {\n    var x:\n        Int { 1 }\n}\n",
    "struct A {\n    var x: Int\n    {\n        1\n    }\n}\n",
    "struct A {\n    var\n        x: Int { 1 }\n}\n",          # queue row SW-1: right after var
    "struct A {\n    var x\n        : Int { 1 }\n}\n"])
def test_a_type_or_a_brace_on_the_next_line_gives_the_note(swift, tmp_path):
    """Corner 2: a TypeScript field whose object type stands on the next line is no method; a Swift computed property
    with a line break between var and its { (the type on the line after the :, or the { on the line after the type)
    is one, and its file says so (ruled a defect on 2026-12-02: a measurement not made is said)"""
    field = "class A {\n  cfg:\n    { a: number }\n}\n"
    assert shapes_in(field, "typescript") == set()
    assert shapes_in(swift, "swift") == {"computed property"}
    result = Headrace(str(write(tmp_path, {"Package.swift": "// swift-tools-version:5.9\n",
                                         "Sources/App/A.swift": swift}))).check_file("Sources/App/A.swift")
    assert _shape_notes(result.skipped_checks) == [
        f"function length for {FUNCTION_LENGTH_LABELS['swift']} (computed properties are not measured)"]
    assert SWIFT_SENTENCE in README.read_text(encoding="utf-8")


def test_a_nested_class_leaves_the_outer_member_read_afresh(tmp_path):
    """Corner 3: the members of a class nested in a member are read with a fresh member state, and the outer member's
    state is not restored after the nested class closes: in code without semicolons, a field whose value holds a class
    expression and then a (, followed by an object-typed field, reads as a method (a known false note; tree-sitter
    reads two public_field_definition and no method_definition); followed by a ), it does not. The note changes no
    score"""
    for suffix in (".js", ".ts"):
        noted, plain = _noted_and_plain(tmp_path / suffix[1:], NESTED_CLASS,
                                        NESTED_CLASS.replace(" ?? ((e) => e)", ""), suffix)
        assert len(_class_method_notes(noted.skipped_checks)) == (0 if HAS_TREE_SITTER else 1)
        assert _class_method_notes(plain.skipped_checks) == []
        assert (noted.risk_score, noted.go_ahead) == (plain.risk_score, plain.go_ahead)
    assert _own(NESTED_CLASS) == {"class method"}
    assert NESTED_CLASS_SENTENCE in README.read_text(encoding="utf-8")



# ---------- the known gaps GUIDE.md names (the lead's rulings after the split of queue row SR-1) ----------

# (the GUIDE's words, the language, a file of the form, the shapes the reader finds in it): each sentence is true of
# its example, and a gap closed later makes its row fail until the sentence goes
README_GAPS = [
    ("a signature without a body whose return type is an object type (an overload or an abstract method such as "
     "`abstract load(): Promise<{ a: number }>;`), and one without a `;` followed by a static block, also read as a "
     "method", "typescript", "abstract class A {\n  abstract load(): Promise<{ a: number }>;\n}\n", {"class method"}),
    ("one without a `;` followed by a static block", "typescript",
     "abstract class A {\n  abstract run(): void\n  static {\n    init()\n  }\n}\n", {"class method"}),
    ("a method that returns a function type (`handler(): () => void {`) or has a default type parameter "
     "(`run<T = unknown>(x: T) {`) is not recognized, so its file does not say so", "typescript",
     "class A {\n  handler(): () => void {\n    return () => {}\n  }\n}\n", set()),
    ("has a default type parameter (`run<T = unknown>(x: T) {`) is not recognized", "typescript",
     "class A {\n  run<T = unknown>(x: T): T {\n    return x\n  }\n}\n", set()),
    ("A signature without a `;` followed by a field whose type is an object type", "typescript",
     "class A {\n  submit(): void\n  config: {\n    a: number\n  } | null = null\n}\n", {"class method"}),
    ("a field whose function type stands on the line after its `:` followed by such a field, also read as a method",
     "typescript", "class A {\n  regular!:\n    () => void\n  errors: { [key: string]: string } = {}\n}\n",
     {"class method"}),
]


@pytest.mark.parametrize("words,language,code,shapes", README_GAPS, ids=[row[2][:40] for row in README_GAPS])
def test_the_readme_names_each_known_gap_and_it_is_so(words, language, code, shapes):
    assert words in README.read_text(encoding="utf-8")
    # a JS/TS gap is the own reader's (GUIDE describes the environment without the extra)
    assert (_own(code) if language in ("javascript", "typescript") else shapes_in(code, language)) == shapes


# ---------- the CHANGELOG's Swift and C# sentences of queue row SR-1, clause by clause (the review of the split, M1) ----------

CHANGELOG = Path(__file__).resolve().parent.parent / "docs" / "CHANGELOG.md"
_TOP = "\n    var x: Int { 1 }\n    print(x)\n}\n"
# (the CHANGELOG's words, the language, a file of the form, the shapes the reader finds in it)
CHANGELOG_CLAUSES = [
    ("a line break after its `:` (a type on the line after its `:`", "swift", "struct A {\n    var x:\n        Int { 1 }\n}\n",
     {"computed property"}),
    ("a `{` on the line after the type", "swift", "struct A {\n    var x: Int\n    {\n        1\n    }\n}\n",
     {"computed property"}),
    ("a comment between)", "swift", "struct A {\n    var x: Int // c\n    {\n        1\n    }\n}\n", {"computed property"}),
    ("a generic type closed on a line of its own", "swift",
     "struct A {\n    var x: Result<\n        Int, Error\n    > {\n        .success(1)\n    }\n}\n", {"computed property"}),
    ("`some` alone on a line", "swift", "struct A {\n    var x: some\n        P {\n        self\n    }\n}\n",
     {"computed property"}),
    ("a composition's `&` on the next line", "swift", "struct A {\n    var x: P\n        & Q {\n        self\n    }\n}\n",
     {"computed property"}),
    ("one whose braces are empty", "swift", "struct A {\n    var body: some View {\n    }\n}\n", {"computed property"}),
    ("or hold only `get` and `set` outside a protocol", "swift", "struct A {\n    var x: Bool { get set }\n}\n",
     {"computed property"}),
    ("one in an `if` or `do` block of top-level code whose head, from its keyword to its `{`, stands on one line and "
     "holds no closure (`if ready {`, `do {`)", "swift", "if ready {" + _TOP, {"computed property"}),
    ("(`if ready {`, `do {`)", "swift", "do {" + _TOP, {"computed property"}),
    ("right after `var` or before its `:`, or inside its type", "swift", "struct A {\n    var\n        x: Int { 1 }\n}\n",
     {"computed property"}),
    ("or before its `:`, or inside", "swift", "struct A {\n    var x\n        : Int { 1 }\n}\n", {"computed property"}),
    ("one in a block whose `{` stands on the next line", "swift", "if ready\n{" + _TOP, set()),
    ("or whose condition holds a closure", "swift", "if [1].contains(where: { $0 > 0 }) {" + _TOP, set()),
    ("or goes on over a line outside parentheses, get no note", "swift", "if a &&\n    b {" + _TOP, set()),
    ("the Swift and C# readers agree with tree-sitter's reading.", "swift",
     "struct A {\n    static func +\n        (l: A, r: A) -> A { l }\n}\n", {"operator function"}),
    ("a C# lambda whose parameter is named `get`, `set` or `init` (`xs.Count(set => set > 0)`) is no longer taken for a "
     "property accessor", "csharp", "class C {\n    int M(int[] xs) => xs.Count(set => set > 0);\n}\n", set()),
    ("an operator named by its interface (`static V I<V>.operator +(V a, V b) => a;`) gets `function length for C# "
     "(operators are not measured)`", "csharp", "interface I<T> where T : I<T> {\n    static abstract T operator +(T a, T b);\n}\n"
     "struct V : I<V> {\n    static V I<V>.operator +(V a, V b) => a;\n}\n", {"operator"}),
    ("C# operators, conversion operators and the `add` and `remove` accessors of events (with a body or an expression)",
     "csharp", "struct V {\n    public static V operator +(V a, V b) { return a; }\n}\n", {"operator"}),
    ("`function length for C# (conversion operators are not measured)`", "csharp",
     "struct W {\n    public static implicit operator int(W w) => 1;\n}\n", {"conversion operator"}),
    ("`function length for C# (event accessors are not measured)`", "csharp",
     "class C {\n    System.EventHandler h;\n    event System.EventHandler E { add => h += value; remove => h -= value; }\n}\n",
     {"event accessor"}),
    ("An expression-bodied property or indexer (`int P => ...;`) holds a `get` accessor", "csharp",
     "class C {\n    int this[int i] => i;\n}\n", {"property accessor"}),
    ("an auto-property (`{ get; set; }`) has no body and gets no note", "csharp", "class C {\n    int P { get; set; }\n}\n",
     set()),
]


@pytest.mark.parametrize("words,language,code,shapes", CHANGELOG_CLAUSES,
                         ids=[row[0][:40] for row in CHANGELOG_CLAUSES])
def test_the_changelog_says_of_each_swift_and_csharp_form_what_the_reader_does(words, language, code, shapes):
    assert words in CHANGELOG.read_text(encoding="utf-8")
    # the clauses speak of SR-1's shapes; the kinds of queue row KN-1 a form also holds (top-level code) are not theirs
    assert shapes_in(code, language) - _KINDS_OF_KN1 == shapes


_KINDS_OF_KN1 = frozenset({"property observer", "closure stored in a property", "closure called to initialise a property",
                           "closure at file level", "closure passed to a call at file level", "top-level code",
                           "lambda in a field initialiser", "lambda in a property initialiser",
                           "anonymous method in a field initialiser", "lambda in top-level statements",
                           "top-level statements"})

# ---------- linear in the size of the source (review of Q10, L4; the ratio form of AZL-41) ----------

def _linear(read, quarter: str, whole: str) -> None:
    """The reading of whole takes at most 8 times that of quarter, a quarter of its size (the fastest of five runs,
    taken in turn, the baseline counted as at least 100 ms)"""
    took_quarter, took_whole = in_turn(lambda: read(quarter), lambda: read(whole))
    assert took_whole < 8 * max(took_quarter, 0.1), (took_quarter, took_whole)


def test_the_class_method_reader_is_linear_in_class_keywords_without_a_body():
    """Each class keyword is followed forward once: N lines "class A extends B" without a brace"""
    from headrace.core_function_shapes import js_class_method
    _linear(js_class_method, "class A extends B\n" * 1000, "class A extends B\n" * 4000)


def test_the_computed_property_reader_is_linear_in_protocol_requirements():
    """Each var's braces are read by index, not by a copy of the remaining tokens: a protocol of N requirements"""
    from headrace.core_function_shapes import swift_shapes
    body = "    var a: Int { get }\n"
    _linear(swift_shapes.__wrapped__, "protocol P {\n" + body * 4000 + "}\n",
            "protocol P {\n" + body * 16000 + "}\n")


@pytest.mark.parametrize("line", ["    var a: Int,\n", "    var a:\n"])
def test_a_property_head_continued_over_n_lines_costs_n_steps(monkeypatch, line):
    """M3 of round 1's review: each var of a head that goes on over lines read the run to its end (N squared). A line
    break of a head is now followed once for every head through it: the recognizer's continuation rule is asked at
    most twice per line, whatever the number of lines (8,000 lines took 27.6 s)"""
    from headrace import core_function_shapes
    asked = []
    continues = core_function_shapes._ShapeWalk.continues
    monkeypatch.setattr(core_function_shapes._ShapeWalk, "continues",
                        lambda walk, j: asked.append(j) or continues(walk, j))
    for lines in (500, 2000):
        asked.clear()
        core_function_shapes.swift_shapes.__wrapped__("struct A {\n" + line * lines + "}\n")
        assert len(asked) <= 2 * lines + 4, (lines, len(asked))
