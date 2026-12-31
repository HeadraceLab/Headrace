"""The readers of the unmeasured shapes against their samples (queue row SR-1): for every shape the table names
(language_checks.UNMEASURED_SHAPES), the reader says yes exactly for the files that hold it.

Each row of the table has, beside its positive samples, the same construct in its broken-line forms (the brace or
the arrow on the next line, a comment between, the type on its own line) and negative samples, the look-alikes that
are not the shape (a lambda parameter named like the keyword, the keyword inside a string or a comment, an identifier
that contains it, a call that looks like a declaration). Every sample runs through the reader (core_function_shapes.
shapes_in) and through a real check of a one-file project, in both environments: the note names the shape exactly
when the sample holds it. Where tree-sitter is installed, the grammar's reading of every sample is the expected
answer too. A row added to the table without its broken-line and negative samples fails here. The JavaScript and
TypeScript reader is main's, approximate (README.md, "JS/TS recognition is approximate"): the forms it reads otherwise
than the grammar are JS_KNOWN_CORNERS, held to its answer and to the grammar's opposite one."""
import re
from pathlib import Path
from typing import Dict, List, Tuple

import pytest

from conformance import shape_pairs
from conformance.kind_samples import KIND_SAMPLES, READ_EXACTLY, TREE_READ
from conformance.language_note_projects import write
from headrace import Headrace, tree_sitter_parser
from headrace.core_function_shapes import shapes_in
from headrace.language_checks import UNMEASURED_SHAPES

HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()
# The forms every row's samples must hold, by their tags: broken-line forms of the shape, and look-alikes
BROKEN_FORMS = ("next line", "comment between")
NEGATIVE_FORMS = ("string", "comment", "identifier", "call")

_JS_PROJECT = ({"package.json": "{}\n"}, "src/a.{ext}")
_SWIFT_PROJECT = ({"Package.swift": "// swift-tools-version:5.9\n"}, "Sources/App/A.swift")
_CS_PROJECT = ({"A.csproj": "<Project/>\n"}, "src/A.cs")

_JS_POSITIVE = [("one line", "class A {\n  run() {\n    return 1;\n  }\n}\n"),
                ("getter", "class A {\n  get x() {\n    return 1;\n  }\n}\n"),
                ("constructor", "class A {\n  constructor(x) {\n    this.x = x;\n  }\n}\n")]
_JS_BROKEN = [("next line", "class A {\n  run()\n  {\n    return 1;\n  }\n}\n"),
              ("comment between", "class A {\n  run() // the runner\n  {\n    return 1;\n  }\n}\n"),
              ("parameters on their own lines", "class A {\n  run(\n    a,\n    b\n  )\n  {\n    return a + b;\n  }\n}\n"),
              ("after a nested class", "class A {\n  h = wrap(class {})\n  run() {\n    return 1;\n  }\n}\n")]
_JS_NEGATIVE = [
    ("arrow field, brace on the next line", "class A {\n  y = (e) =>\n  {\n    return e;\n  };\n}\n"),
    ("a class expression continued on the next line", "class A {\n  x = class {}\n  (y)\n  z = { a: 1 }\n}\n"),
    ("string", "const s = 'class A { run() { return 1; } }';\n"),
    ("comment", "// class A { run() { return 1; } }\nfunction f() {\n  return 1;\n}\n"),
    ("identifier", "const subclass = wrap({ run() { return 1; } });\n"),
    ("call", "class A {\n  value = compute(1)\n  other = 2\n}\nrun(1)\n{\n  go();\n}\n"),
    ("object literal method", "const o = {\n  run() {\n    return 1;\n  },\n};\n"),
]
_TS_ONLY_POSITIVE = [("after a field with a non-null mark", "class A {\n  private el = this.root!\n  private run(): void {\n"
                                                           "    return\n  }\n}\n"),
                     ("computed name after a typed field", "class A {\n  x: number\n  [Symbol.iterator]() {\n"
                                                           "    return this\n  }\n}\n"),
                     ("non-null mark after a template", "class A {\n  label = `${a}`!\n  run(): void {\n"
                                                        "    return\n  }\n}\n")]
_TS_ONLY_NEGATIVE = [("object type on the next line", "class A {\n  cfg:\n    { a: number }\n}\n"),
                     ("abstract method", "abstract class A {\n  abstract run(): void;\n}\n"),
                     ("decorated field with a union holding an object type", "class A {\n  @dec() x: A | { a: number }\n}\n"),
                     ("decorated field with a keyof object type", "class A {\n  @dec() x: keyof { a: number }\n}\n")]
# The JavaScript and TypeScript reader is main's (b30d3fd9; the split of queue row SR-1): the forms it reads otherwise
# than the grammar, held as main holds its corners (README.md, "JS/TS recognition is approximate"): (language, form,
# code, whether the reader says the file holds a method of a class); the grammar says the opposite of each
_JS_ARROW_FIELDS = [("arrow field, value on the next line",
                     "class A {\n  handler =\n    (e) =>\n    {\n      return e;\n    }\n}\n"),
                    ("arrow field, comment before the value",
                     "class A {\n  handler = // the handler\n    (e) =>\n    {\n      return e;\n    }\n}\n"),
                    ("arrow field without semicolons",
                     "class A {\n  handler =\n    (e) =>\n    {\n      return e\n    }\n  z = 1\n}\n"),
                    ("a nested class followed by a call",
                     "class A {\n  h = wrap(class {}) ?? ((e) => e)\n  static {\n    init();\n  }\n}\n"),
                    ("a nested class then a function expression",
                     "class A {\n  h = wrap(class {}) || function (e) { return e }\n}\n")]
# JS_KNOWN_CORNERS counts the JS and TS forms the own reader reads wrong, each held as a strict expected failure with
# OWN_READER_CORNER; an entry is added only by the lead, with a reason, seen by an independent look (L2).
JS_KNOWN_CORNERS: List[Tuple[str, str, str, bool]] = [
    *[(language, form, code, True) for language in ("javascript", "typescript") for form, code in _JS_ARROW_FIELDS],
    ("typescript", "arrow field with a type", "class A {\n  handler: H =\n    (e) =>\n    {\n      return e;\n    }\n}\n",
     True),
    ("typescript", "signature with an object return type", "abstract class A {\n  abstract load(): Promise<{ a: number }>;\n"
                                                            "  run(a: string): { a: number }\n}\n", True),
    ("typescript", "signature then a static block", "abstract class A {\n  abstract run(): void\n  static {\n"
                                                     "    init()\n  }\n}\n", True),
    ("typescript", "function return type", "class A {\n  handler(): () => void {\n    return () => {}\n  }\n}\n", False),
    ("typescript", "default type parameter", "class A {\n  run<T = unknown>(x: T): T {\n    return x\n  }\n}\n", False),
    # The forms of the corpus of real classes the own reader reads otherwise (queue row AZ14-1; the tool
    # tests/conformance/js_class_agreement.py lists them)
    ("typescript", "signature then a field with an object type",
     "class A {\n  submit(): void\n  config: {\n    a: number\n  } | null = null\n}\n", True),
    ("typescript", "field of a function type then a field with an object type",
     "class A {\n  regular!:\n    () => void\n  errors: { [key: string]: string } = {}\n}\n", True),
]
# Why a corner stays: the own reader is approximate (README.md, "JS/TS recognition is approximate"), and only the
# environment without the tree-sitter extra reads with it (the designer's answer 1 of 2026-12-04, queue row AZ14-1)
OWN_READER_CORNER = ("a corner of the own reader, approximate where the tree-sitter extra is not installed (queue row "
                     "AZ14-1): with the extra the note is read from the syntax tree")

_SWIFT_COMPUTED = {
    "positive": [("one line", "struct A {\n    var one: Int { 1 }\n}\n"),
                 ("getter and setter", "struct A {\n    var x: Int {\n        get { 1 }\n        set { }\n    }\n}\n"),
                 ("file level", "var shared: Int {\n    return 1\n}\n"),
                 ("empty body", "struct A {\n    var body: Int {\n    }\n}\n"),
                 ("accessor words outside a protocol", "struct A {\n    var x: Bool { get }\n}\n"),
                 ("in a do block of top-level code", "do {\n    var x: Int { 1 }\n    print(x)\n}\n"),
                 ("generic type closed on its own line", "struct A {\n    var x: Result<\n        Int, Error\n    > {\n"
                                                         "        .success(1)\n    }\n}\n"),
                 ("composition continued by &", "struct A {\n    var x: P\n        & Q {\n        self\n    }\n}\n"),
                 ("some on its own line", "struct A {\n    var x: some\n        P {\n        self\n    }\n}\n")],
    "broken": [("type on its own line", "struct A {\n    var two:\n        Int { 2 }\n}\n"),
               ("next line", "struct A {\n    var three: Int\n    {\n        3\n    }\n}\n"),
               ("comment between", "struct A {\n    var four: Int // the count\n    {\n        4\n    }\n}\n"),
               ("file level, next line", "var shared: Int\n{\n    return 1\n}\n")],
    "negative": [("observers", "struct A {\n    var x: Int = 0 {\n        didSet { }\n    }\n}\n"),
                 ("observers on the next line", "class A {\n    var x: Int = 0\n    {\n        willSet { }\n    }\n}\n"),
                 ("requirement on the next line", "protocol P {\n    var x: Int\n    { get set }\n}\n"),
                 ("requirement with empty braces", "protocol P {\n    var x: Int {\n    }\n}\n"),
                 ("in a closure at top level", "let f = {\n    var x: Int { 1 }\n    return x\n}\n"),
                 ("stored then another", "struct A {\n    var x: Int\n    var y: Int\n}\n"),
                 ("local computed property",
                  "func f() -> Int {\n    var local: Int {\n        return 1\n    }\n    return local\n}\n"),
                 ("string", "let s = \"var x: Int { 1 }\"\n"),
                 ("comment", "// var x: Int { 1 }\nlet y = 1\n"),
                 ("identifier", "struct A {\n    let invariant: Int\n}\n"),
                 ("call", "struct A {\n    var x = make(1) { 2 }\n}\n")],
}
_SWIFT_OPERATOR = {
    "positive": [("one line", "struct V {\n    var v: Int\n    static func + (l: V, r: V) -> V { l }\n}\n"),
                 ("file level", "func +++ (l: Int, r: Int) -> Int {\n    return l\n}\n")],
    "broken": [("next line", "struct V {\n    var v: Int\n    static func + (l: V, r: V) -> V\n    {\n        l\n    }\n}\n"),
               ("comment between",
                "struct V {\n    var v: Int\n    static func + (l: V, r: V) -> V // add\n    {\n        l\n    }\n}\n"),
               ("return type on its own line",
                "struct V {\n    var v: Int\n    static func + (l: V, r: V)\n        -> V {\n        l\n    }\n}\n")],
    "negative": [("requirement", "protocol P {\n    static func + (l: Self, r: Self) -> Self\n}\n"),
                 ("operator declaration", "prefix operator +++\n"),
                 ("string", "let s = \"func + (l: V, r: V) -> V { l }\"\n"),
                 ("comment", "// func + (l: V, r: V) -> V { l }\nlet y = 1\n"),
                 ("identifier", "func plus(l: Int, r: Int) -> Int {\n    return l\n}\n"),
                 ("call", "let x = a + (b)\n")],
}
_CS_ACCESSOR = {
    "positive": [("one line", "class C {\n    int P { get { return 1; } }\n}\n"),
                 ("expression accessor", "class C {\n    int P { get => 1; set => x = value; }\n    int x;\n}\n"),
                 ("init accessor", "class C {\n    int P { get; init { x = value; } }\n    int x;\n}\n"),
                 ("expression-bodied property", "class C {\n    int P => 1;\n}\n"),
                 ("indexer", "class C {\n    int this[int i] { get { return i; } }\n}\n"),
                 ("expression-bodied indexer", "class C {\n    int this[int i] => i;\n}\n"),
                 ("primary constructor with an initialiser in its base call",
                  "class O { public int A; }\nclass B(O o);\nclass C(int k) : B(new O { A = k })\n{\n"
                  "    public int P { get { return k; } }\n}\n"),
                 ("record with a block lambda in its base call",
                  "record B(System.Action a);\nrecord R(int X) : B(() => { System.Console.WriteLine(X); })\n{\n"
                  "    public int Y { get { return X; } }\n}\n"),
                 ("long expression body", "class C {\n    int k;\n    string Name => k switch\n    {\n"
                                          "        0 => \"zero\",\n        1 => \"one\",\n        2 => \"two\",\n"
                                          "        _ => \"many\",\n    };\n}\n")],
    "broken": [("next line", "class C {\n    int P\n    {\n        get\n        {\n            return 1;\n        }\n    }\n}\n"),
               ("comment between", "class C {\n    int P\n    {\n        get // the value\n        {\n            return 1;\n"
                                   "        }\n    }\n}\n"),
               ("arrow on the next line", "class C {\n    int P\n    {\n        get\n            => 1;\n    }\n}\n"),
               ("expression body on the next line", "class C {\n    int P\n        => 1;\n}\n"),
               ("indexer on lines", "class C {\n    int this[int i]\n    {\n        get => i;\n    }\n}\n")],
    "negative": [("lambda parameters", "class C {\n    int M(int[] sets) => sets.Count(set => set > 0);\n"
                                       "    int N(int[] xs) => xs.Count(init => init > 0);\n"
                                       "    int O(int[] xs) => xs.Count(get => get > 0);\n}\n"),
                 ("lambda parameter in a block", "class C {\n    int M(int[] xs)\n    {\n        return xs.Count(\n"
                                                 "            set\n                => set > 0);\n    }\n}\n"),
                 ("auto-property", "class C {\n    int P { get; set; }\n    int Q { get; init; }\n}\n"),
                 ("explicit interface operator", "interface I<T> where T : I<T> {\n    static abstract T operator +(T a, T b);\n}\n"
                                                 "struct V : I<V> {\n    static V I<V>.operator +(V a, V b) => a;\n}\n"),
                 ("generic method with a constraint and an initialiser",
                  "class O { public int A; }\nclass C\n{\n    O M<T>() where T : class => new O { A = 1 };\n}\n"),
                 ("methods named by contextual words", "class C\n{\n    int when() => 1;\n    int with() => 2;\n"
                                                       "    int @default() => 1;\n}\n"),
                 ("field holding a lambda", "class C {\n    System.Func<int, int> f = set => set;\n}\n"),
                 ("collection of lambdas", "class C {\n    void M()\n    {\n        var fs = new System.Collections.Generic."
                                           "List<System.Func<int, int>> { set => set };\n    }\n}\n"),
                 ("switch arm", "class C {\n    int M(object o) => o switch { int get => get, _ => 0 };\n}\n"),
                 ("property pattern in a field initialiser",
                  "class C {\n    static System.Func<object, int> f = o => o switch\n    {\n"
                  "        string { Length: > 0 } s => s.Length,\n        _ => 0,\n    };\n}\n"),
                 ("string", "class C {\n    string S() { return \"int P { get { return 1; } }\"; }\n}\n"),
                 ("comment", "class C {\n    // int P { get { return 1; } }\n    void M() { }\n}\n"),
                 ("identifier", "class C {\n    int GetValue() { return 1; }\n    int target = 1;\n}\n"),
                 ("call", "class C {\n    void M()\n    {\n        Set(1);\n        {\n            Get();\n        }\n"
                          "    }\n}\n")],
}
_CS_EVENT = {
    "positive": [("one line", "class C {\n    event System.EventHandler E { add { } remove { } }\n}\n"),
                 ("expression accessors", "class C {\n    System.EventHandler h;\n"
                                          "    event System.EventHandler E { add => h += value; remove => h -= value; }\n}\n")],
    "broken": [("next line", "class C {\n    event System.EventHandler E\n    {\n        add\n        {\n        }\n"
                             "        remove\n        {\n        }\n    }\n}\n"),
               ("comment between", "class C {\n    event System.EventHandler E\n    {\n        add // subscribe\n"
                                   "        {\n        }\n        remove { }\n    }\n}\n")],
    "negative": [("field-like event", "class C {\n    event System.EventHandler E;\n}\n"),
                 ("lambda parameter", "class C {\n    int M(int[] xs) => xs.Count(add => add > 0);\n}\n"),
                 ("string", "class C {\n    string S() { return \"event E { add { } }\"; }\n}\n"),
                 ("comment", "class C {\n    // event E { add { } remove { } }\n    void M() { }\n}\n"),
                 ("identifier", "class C {\n    void M(System.Collections.Generic.List<int> xs) { xs.Add(1); }\n}\n"),
                 ("call", "class C {\n    void M()\n    {\n        Add(1);\n        {\n            Remove();\n        }\n"
                          "    }\n}\n")],
}
_CS_OPERATOR = {
    "positive": [("one line", "struct V {\n    public static V operator +(V a, V b) { return a; }\n}\n"),
                 ("expression body", "struct V {\n    public static bool operator ==(V a, V b) => true;\n"
                                     "    public static bool operator !=(V a, V b) => false;\n}\n"),
                 ("true operator", "struct V {\n    public static bool operator true(V a) => true;\n"
                                   "    public static bool operator false(V a) => false;\n}\n"),
                 ("explicit interface operator", "interface I<T> where T : I<T> {\n    static abstract T operator +(T a, T b);\n}\n"
                                                 "struct V : I<V> {\n    static V I<V>.operator +(V a, V b) { return a; }\n}\n"),
                 ("in a type whose base call holds braces", "class B(int[] xs);\nclass C(int k) : B(new[] { k, k })\n{\n"
                                                            "    public static C operator +(C a, C b) { return a; }\n}\n")],
    "broken": [("next line", "struct V {\n    public static V operator +(V a, V b)\n    {\n        return a;\n    }\n}\n"),
               ("comment between", "struct V {\n    public static V operator +(V a, V b) // add\n    {\n        return a;\n"
                                   "    }\n}\n"),
               ("arrow on the next line", "struct V {\n    public static V operator -(V a)\n        => a;\n}\n")],
    "negative": [("abstract requirement", "interface I<T> where T : I<T> {\n    static abstract T operator +(T a, T b);\n}\n"),
                 ("string", "class C {\n    string S() { return \"static V operator +(V a, V b) { }\"; }\n}\n"),
                 ("comment", "class C {\n    // static V operator +(V a, V b) { return a; }\n    void M() { }\n}\n"),
                 ("identifier", "class C {\n    int operatorCount = 1;\n    int Operator() { return 1; }\n}\n"),
                 ("call", "class C {\n    int M(int a, int b) { return Plus(a + b); }\n}\n"),
                 ("conversion operator", "struct W {\n    public static implicit operator int(W w) { return 1; }\n}\n")],
}
_CS_CONVERSION = {
    "positive": [("one line", "struct W {\n    public static implicit operator int(W w) { return 1; }\n}\n"),
                 ("explicit, expression body", "struct W {\n    public static explicit operator W(int i) => new W();\n}\n"),
                 ("explicit interface conversion", "interface I<T> where T : I<T> {\n    static abstract explicit operator int(T a);\n}\n"
                                                   "struct V : I<V> {\n    static explicit I<V>.operator int(V a) => 1;\n}\n")],
    "broken": [("next line", "struct W {\n    public static implicit operator int(W w)\n    {\n        return 1;\n    }\n}\n"),
               ("comment between", "struct W {\n    public static implicit operator int(W w) // to int\n    {\n"
                                   "        return 1;\n    }\n}\n"),
               ("arrow on the next line", "struct W {\n    public static implicit operator int(W w)\n        => 1;\n}\n")],
    "negative": [("abstract requirement",
                  "interface I<T> where T : I<T> {\n    static abstract implicit operator int(T w);\n}\n"),
                 ("string", "class C {\n    string S() { return \"implicit operator int(W w) { }\"; }\n}\n"),
                 ("comment", "class C {\n    // public static implicit operator int(W w) { return 1; }\n    void M() { }\n}\n"),
                 ("identifier", "class C {\n    int implicitValue = 1;\n    int Implicit() { return 1; }\n}\n"),
                 ("call", "class C {\n    int M(object w) { return (int)w; }\n}\n"),
                 ("operator", "struct V {\n    public static V operator +(V a, V b) { return a; }\n}\n")],
}

# (language, shape) -> (marker files, path, {"positive": [...], "broken": [...], "negative": [...]}), each sample a
# (form, code) pair
SAMPLES: Dict[Tuple[str, str], Tuple[dict, str, Dict[str, List[Tuple[str, str]]]]] = {
    ("javascript", "class method"): (_JS_PROJECT[0], _JS_PROJECT[1].format(ext="js"),
                                     {"positive": _JS_POSITIVE, "broken": _JS_BROKEN, "negative": _JS_NEGATIVE}),
    ("typescript", "class method"): (_JS_PROJECT[0], _JS_PROJECT[1].format(ext="ts"),
                                     {"positive": _JS_POSITIVE + _TS_ONLY_POSITIVE, "broken": _JS_BROKEN,
                                      "negative": _JS_NEGATIVE + _TS_ONLY_NEGATIVE}),
    ("swift", "computed property"): (*_SWIFT_PROJECT, _SWIFT_COMPUTED),
    ("swift", "operator function"): (*_SWIFT_PROJECT, _SWIFT_OPERATOR),
    ("csharp", "property accessor"): (*_CS_PROJECT, _CS_ACCESSOR),
    ("csharp", "event accessor"): (*_CS_PROJECT, _CS_EVENT),
    ("csharp", "operator"): (*_CS_PROJECT, _CS_OPERATOR),
    ("csharp", "conversion operator"): (*_CS_PROJECT, _CS_CONVERSION),
    **KIND_SAMPLES,  # the kinds of queue row KN-1
}
CASES = [(language, shape, kind, form) for (language, shape), (_, _, samples) in sorted(SAMPLES.items())
         for kind, listed in samples.items() for form, _ in listed]


def _code(language: str, shape: str, kind: str, form: str) -> str:
    return dict(SAMPLES[(language, shape)][2][kind])[form]


def _read_here(language: str, shape: str) -> None:
    """A row read from the tree of the parse that measures the file is read where tree-sitter is installed alone"""
    if (language, shape) in TREE_READ and not HAS_TREE_SITTER:
        pytest.skip("read from the tree of the parse that measures the file: named only where the tree-sitter extra reads it")


def test_every_row_of_the_table_has_its_samples():
    """Every shape the table names has positive samples, the broken-line forms and the look-alikes (a row added
    without them fails here); no sample names a row the table does not hold"""
    assert set(SAMPLES) == {(language, shape) for language, shapes in UNMEASURED_SHAPES.items() for shape in shapes}
    for key, (_, _, samples) in SAMPLES.items():
        assert samples["positive"], key
        forms = {kind: " | ".join(form for form, _ in samples[kind]) for kind in ("broken", "negative")}
        assert all(form in forms["broken"] for form in BROKEN_FORMS), (key, forms["broken"])
        assert all(form in forms["negative"] for form in NEGATIVE_FORMS), (key, forms["negative"])


@pytest.mark.parametrize("language,shape,kind,form", CASES)
def test_the_reader_says_yes_exactly_for_the_files_that_hold_the_shape(language, shape, kind, form):
    _read_here(language, shape)
    code = _code(language, shape, kind, form)
    assert (shape in shapes_in(code, language)) == (kind != "negative")


@pytest.mark.parametrize("language,shape,kind,form", CASES)
def test_the_note_of_a_checked_file_names_the_shape_exactly_when_the_file_holds_it(tmp_path, language, shape, kind,
                                                                                  form):
    """A real check of a one-file project, in either environment: the note of the file names the shape's words (and
    no note of the shape speaks for a file without it)"""
    from headrace.core_language_notes import ShapesNote
    _read_here(language, shape)
    markers, rel, _ = SAMPLES[(language, shape)]
    code = _code(language, shape, kind, form)
    root = write(tmp_path, {**markers, rel: code})
    notes = [note for note in Headrace(str(root)).check_file(rel).skipped_checks
             if isinstance(note, ShapesNote) and note.check == "function length"]
    named = any(shape in note.shapes for note in notes)
    assert named == (kind != "negative"), notes
    assert all(UNMEASURED_SHAPES[language][shape] in note for note in notes if shape in note.shapes)


# ---------- the grammar's reading: where tree-sitter is installed, it is the expected answer ----------

# One definition of the grammar's reading, shared with the generated pairs (tests/test_shape_pairs.py)
_walk, GRAMMAR = shape_pairs.walk, shape_pairs.GRAMMAR


def test_every_row_has_the_grammar_reading_it_follows():
    """Every row has its grammar's reading, or is read exactly by a reader of its own (READ_EXACTLY), not both"""
    assert set(GRAMMAR) | set(READ_EXACTLY) == set(SAMPLES)
    assert not set(GRAMMAR) & set(READ_EXACTLY)


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the grammar's reading needs the tree-sitter extra")
@pytest.mark.parametrize("language,shape,kind,form", [case for case in CASES if case[:2] in GRAMMAR])
def test_the_grammar_reads_each_sample_as_the_table_expects(language, shape, kind, form):
    """The samples' expected answers are the grammar's: a sample tree-sitter reads with an error is no sample"""
    grammar, holds = GRAMMAR[(language, shape)]
    parser = tree_sitter_parser.TreeSitterParser(use_worker=False)._parsers[grammar]
    tree = parser.parse(_code(language, shape, kind, form).encode("utf-8"))
    assert not tree.root_node.has_error
    assert any(holds(node, ancestors) for node, ancestors in _walk(tree.root_node)) == (kind != "negative")



@pytest.mark.parametrize("language,form,code,says", JS_KNOWN_CORNERS, ids=[f"{row[0]}-{row[1]}" for row in JS_KNOWN_CORNERS])
def test_a_known_corner_is_read_by_the_reader_of_the_environment(tmp_path, language, form, code, says):
    """With the extra the note is the tree's, exact (the grammar's answer, the opposite of the own reader's); without it
    the own reader's (queue row AZ14-1): the reader and a real check of a one-file project"""
    from headrace.core_language_notes import ShapesNote
    says = not says if HAS_TREE_SITTER else says
    assert ("class method" in shapes_in(code, language)) == says
    markers, rel, _ = SAMPLES[(language, "class method")]
    root = write(tmp_path, {**markers, rel: code})
    notes = [note for note in Headrace(str(root)).check_file(rel).skipped_checks
             if isinstance(note, ShapesNote) and note.check == "function length"]
    assert any("class method" in note.shapes for note in notes) == says, notes


@pytest.mark.parametrize("language,form,code,says", [
    pytest.param(*row, marks=pytest.mark.xfail(strict=True, reason=f"{OWN_READER_CORNER}: {row[1]}"))
    for row in JS_KNOWN_CORNERS], ids=[f"{row[0]}-{row[1]}" for row in JS_KNOWN_CORNERS])
def test_the_own_reader_agrees_with_the_tree(language, form, code, says):
    """Condition 3 of the designer's answer 1 of 2026-12-04: each form on which the own reader and the tree disagree is
    a named expected failure (the tree's answer is the opposite of the own reader's, held by the next test where the
    extra is installed), so a change of the own reader on it is seen in both environments"""
    from headrace.core_function_shapes import js_class_method
    assert js_class_method(code) == (not says)


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the grammar's reading needs the tree-sitter extra")
@pytest.mark.parametrize("language,form,code,says", JS_KNOWN_CORNERS, ids=[f"{row[0]}-{row[1]}" for row in JS_KNOWN_CORNERS])
def test_the_grammar_reads_each_known_corner_otherwise(language, form, code, says):
    """A corner is one where the grammar disagrees with the reader (without an error): one it agrees on is a sample"""
    grammar, holds = GRAMMAR[(language, "class method")]
    tree = tree_sitter_parser.TreeSitterParser(use_worker=False)._parsers[grammar].parse(code.encode("utf-8"))
    assert not tree.root_node.has_error
    assert any(holds(node, ancestors) for node, ancestors in _walk(tree.root_node)) != says


# ---------- docs/API.md's list of the notes is held to the table, as the README's clauses are ----------

_API_NOTE = re.compile(r"`(function length for ([^`(]+) \(([^`]+) are not measured\))`")


def test_the_api_list_of_shape_notes_is_the_table():
    """The bullet of docs/API.md that lists the notes of unmeasured shapes (found by its first note) names the note of
    every row of the table, and every note it quotes is one the program can write (a language's shapes in the
    table's order). Mutant: a row of the table without its note in the list"""
    from itertools import combinations
    from headrace.core_language_notes import SHAPES_NOTE, _shape_words
    from headrace.language_table import ROW
    api = (Path(__file__).resolve().parent.parent / "docs" / "API.md").read_text(encoding="utf-8")
    first = SHAPES_NOTE.format(label=ROW["javascript"].label, shapes="methods of classes")
    bullet = next(line for line in api.splitlines() if line.startswith(f"- `{first}`"))
    quoted = {match.group(1) for match in _API_NOTE.finditer(bullet)}
    writable = set()
    for language, shapes in UNMEASURED_SHAPES.items():
        writable |= {SHAPES_NOTE.format(label=ROW[language].label, shapes=_shape_words(language, chosen))
                     for size in range(1, len(shapes) + 1) for chosen in combinations(shapes, size)}
        assert all(SHAPES_NOTE.format(label=ROW[language].label, shapes=word) in quoted
                   for word in shapes.values()), language
    assert quoted <= writable, quoted - writable


def test_a_note_of_three_shapes_or_more_is_written_as_a_list(tmp_path):
    """A C# file that holds all four shapes: one note naming each, "a, b, c and d" (not "a and b and c and d")"""
    code = ("class C {\n    int P => 1;\n    event System.EventHandler E { add { } remove { } }\n"
            "    public static C operator +(C a, C b) => a;\n    public static implicit operator int(C c) => 1;\n}\n")
    root = write(tmp_path, {"A.csproj": "<Project/>\n", "src/A.cs": code})
    notes = [note for note in Headrace(str(root)).check_file("src/A.cs").skipped_checks if "are not measured" in note]
    assert notes == ["function length for C# (property accessors, event accessors, operators and conversion operators "
                     "are not measured)"]
