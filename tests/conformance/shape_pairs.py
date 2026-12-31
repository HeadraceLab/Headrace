"""Generated member pairs for the shape readers of Swift and C# (queue row SR-1, round 2; the review's section 9): for
each family, a table of member forms and the files made of them (a member after a member; for C# also a type head
before a member; for Swift also a property head before its braces, in each kind of container, and the line boundary
inside a property head of tests/conformance/line_tokens.py), each read by the reader (core_function_shapes.shapes_in)
and by tree-sitter's grammar. The JavaScript and TypeScript reader is main's, approximate (docs/GUIDE.md, "JS/TS
recognition is approximate"): it has no pairs here, and its corners are tests/test_shape_readers.py's
JS_KNOWN_CORNERS.

The pairs on which the reader still disagrees with the grammar are recorded in shape_pairs_known.json beside this
file, each with its cause (CAUSES), together with the grammar's reading of every pair (so that an environment without
the tree-sitter extra compares the reader with the recorded reading). The list may only shrink:
tests/test_shape_pairs.py fails on a disagreement the list does not hold, and on a listed pair that now agrees, until
the list is written again, shorter, by this module (in an environment with the extra):

    python tests/conformance/shape_pairs.py [--base-src <the src directory of the main the branch started from>]

The writer refuses a list that gains a pair: a pair that was compared before and is not listed is a regression; a
pair of a new form is listed only when the reader of --base-src disagrees on it too (the base's own misreading).
A pair is added only by the lead, with a reason, seen by an independent look (L2), by writing it into
shape_pairs_known.json by hand (a pair the reader does read otherwise than the grammar, with a cause that CAUSES
holds and the counts "disagree" and "by cause" moved with it); the writer then keeps it as a listed pair."""
import hashlib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Tuple

FILE = Path(__file__).with_name("shape_pairs_known.json")
FAMILIES = ("swift", "csharp")
# The shapes each family's pairs are compared on, in the order of a recorded reading
SHAPES: Dict[str, Tuple[str, ...]] = {"swift": ("computed property", "operator function"),
                                      "csharp": ("property accessor", "event accessor", "operator",
                                                 "conversion operator")}

# ---------- the member forms ----------

CS_FIRST = ["int x;", "int x = 1;", "O o = new O { A = 1 };", "System.Action a = () => { };", "int M() => 1;",
            "void M() { }", "public int Q { get; set; }", "[A(new[] { 1 })]\n    int y;", "const int K = 1;",
            "string s = $\"{x}\";", "public C(int k) : base(new O { A = k }) { }", "int[] xs = { 1, 2 };",
            "static C() { }", "public int R { get; } = 1;", "class N { }", "enum E { A, B }", "delegate void D();",
            "event System.EventHandler G;", "#region R", "int when;", "System.Func<int, int> f = set => set;",
            "object p = new { get = 1 };", "char c = '{';", "string v = @\"a \"\" { b\";",
            "int y = M(() => { return 1; });", "string r = \"\"\"\n        {\n        \"\"\";", "int z = x switch { 1 => 2, _ => 3 };",
            "#if DEBUG\n    int d;\n    #endif", "[System.Obsolete]"]
CS_SECOND = ["public int P { get { return 1; } }", "public int P { get => 1; }", "public int P => 1;",
             "public int P { get; set; }", "public int P { get; init { } }", "public int P { get; private set { } }",
             "public int this[int i] { get { return i; } }", "public int this[int i] => i;",
             "public int P\n    {\n        get\n        {\n            return 1;\n        }\n    }",
             "public int P\n    {\n        #pragma warning disable CS0001\n        get { return 1; }\n    }",
             "public event System.EventHandler E { add { } remove { } }", "public event System.EventHandler F;",
             "public static C operator +(C a, C b) { return a; }", "public static C operator -(C a) => a;",
             "public static implicit operator int(C c) => 1;",
             "public static explicit operator C(int i) { return default; }",
             "static C I<C>.operator +(C a, C b) => a;", "static C I<C>.operator +(C a, C b) { return a; }",
             "static explicit I<C>.operator int(C a) => 1;", "int when() => 1;", "int @default() => 1;",
             "int with() => 2;", "int M(int[] xs) => xs.Length;", "int M<T>(T x) where T : class => 1;",
             "void M() { }", "(int, int) T => (1, 2);", "int I.P => 1;", "static int S => 1;",
             "int N(int[] xs) => xs.Count(set => set > 0);", "System.Func<int, int> g = get => get;",
             "public int P { get { return 1; } } = 1;", "public int this[int i]\n        => i;",
             "public int P { internal get => 1; set { } }", "public event System.EventHandler E\n    {\n        add => h += value;\n        remove { }\n    }",
             "public static bool operator true(C c) => true;", "public static C operator checked +(C a, C b) => a;",
             "public required int P { get; init; }", "public virtual int P => 1;", "int I<int>.P => 1;",
             "T M<T>() where T : struct => default;", "public C() => x = 1;", "~C() => x = 0;"]
CS_SEPARATORS = ("\n    ", "\n\n    ")
# (the text before the member, the text after it): a type head and its body's braces
CS_HEADS = [("class C\n{", "}"), ("struct C\n{", "}"), ("record R(int X)\n{", "}"), ("record struct R(int X)\n{", "}"),
            ("class C<T>\n    where T : class\n{", "}"), ("class C(int k) : B(new O { A = k })\n{", "}"),
            ("class C(int k) : B(new { A = k })\n{", "}"), ("class C(int k) : B(() => { F(); })\n{", "}"),
            ("class C(int k) : B(new[] { k, k })\n{", "}"), ("class C(int k) : B(k switch { 0 => 1, _ => 2 })\n{", "}"),
            ("record R(int X) : B(new O { A = X })\n{", "}"), ("interface I\n{", "}"), ("partial class C : B, I {", "}"),
            ("static class C\n{", "}"), ("class Outer\n{\n  class C\n  {", "  }\n}"), ("namespace N;\nclass C\n{", "}"),
            ("namespace N\n{\n  class C\n  {", "  }\n}"), ("abstract class C\n{", "}"),
            ("[A(new[] { 1 })]\nclass C\n{", "}"), ("class C : B<(int, int)>\n{", "}"), ("readonly struct C : I<C>\n{", "}"),
            ("static class E\n{\n  extension(string s)\n  {", "  }\n}"),
            ("class C(System.Func<int, int> f) : B(x => { return f(x); })\n{", "}")]

SWIFT_CONTAINERS = [("struct A {\n    ", "\n}"), ("protocol P {\n    ", "\n}"), ("", ""),
                    ("extension A {\n    ", "\n}"), ("class A {\n    ", "\n}"), ("enum E {\n    ", "\n}"),
                    ("func f() {\n    ", "\n}"), ("do {\n    ", "\n}"), ("if true {\n    ", "\n}"),
                    ("actor A {\n    ", "\n}"), ("let f = {\n    ", "\n    return 1\n}"),
                    ("switch k {\ncase 1:\n    ", "\ndefault: break\n}"), ("struct A {\n    var y: Int {\n    ", "\n    }\n}"),
                    ("f {\n    ", "\n}"), ("struct A {\n    init() {\n    ", "\n    }\n}"),
                    ("func f() {\n    struct B {\n        ", "\n    }\n}"),
                    ("let f = {\n    if true {\n    ", "\n    }\n    return 1\n}")]  # a control block in a closure
SWIFT_HEADS = ["var x: Int", "var x:\n        Int", "var x: Int // c", "var x: [Int]", "var x: Result<\n        Int, Error\n    >",
               "var x: A\n        & B", "var x: some View", "static var x: Int", "@MainActor var x: Int",
               "private(set) var x: Int", "var x: Int = 0", "var x: (Int) -> Int", "var x: Int?",
               "var x: [String: Int]", "var x = make()", "var x: A.B", "@objc dynamic var x: Int",
               "var x: some\n        View", "var x: (Int, Int)", "nonisolated var x: Int", "var x:\n        some View",
               "var x: Int\n        // c", "var x: Int /* c */", "var x: any\n        P", "var x: Int?\n        = nil",
               "var x: [\n        Int\n    ]", "public\n    var x: Int", "var x = 0 // c"]
SWIFT_BODY_SEPARATORS = (" ", "\n    ", "\n\n    ")
SWIFT_BODIES = ["{ 1 }", "{\n        return 1\n    }", "{\n    }", "{ get }", "{ get set }",
                "{\n        get { 1 }\n        set { }\n    }", "{\n        didSet { }\n    }", "{ willSet(v) { } }",
                "{ get async throws }", "{ mutating get }", "{ x }", "{ async }", "{ get throws(E) }",
                "{\n        willSet { }\n        didSet { }\n    }", "{ _read { yield 1 } }"]
SWIFT_FIRST = ["var a: Int", "let a = 1", "func f() {}", "var a: Int = 0 {\n        didSet { }\n    }",
               "@Published var a = 0", "subscript(i: Int) -> Int { i }", "init() {}", "case a",
               "#if X\n    var b: Int { 1 }\n    #endif", "var a: Int,", "var a = [\n        1,\n    ]",
               "let a: Int = {\n        1\n    }()", "typealias T = Int", "var a: Int { get }", "@State var a = 1",
               "static let a = 1", "var a = 1 + 2", "var (a, b) = (1, 2)"]
SWIFT_SECOND = ["var x: Int { 1 }", "static func + (l: A, r: A) -> A { l }", "static func +\n        (l: A, r: A) -> A { l }",
                "var x: Int", "func f() -> Int { 1 }", "static func == (l: A, r: A) -> Bool", "var x: Int {\n        1\n    }",
                "var x: Int\n    {\n        1\n    }", "prefix static func - (a: A) -> A { a }", "var x: Int { get }",
                "static func +(l: A, r: A) -> A\n    {\n        l\n    }", "static func <*> <T>(l: A, r: T) -> A { l }",
                "var x: Int {\n        get { 1 }\n    }", "struct B {\n        var x: Int { 1 }\n    }",
                "func g() {\n        var x: Int { 1 }\n    }"]
SWIFT_SEPARATORS = ("\n    ", "\n\n    ")


def pairs(family: str) -> Iterator[Tuple[Tuple[str, ...], str]]:
    """Every generated file of the family, in a fixed order: (its key, a tuple of the forms it is made of; its code)"""
    if family == "csharp":
        for first in CS_FIRST:
            for separator in CS_SEPARATORS:
                for second in CS_SECOND:
                    yield ("members", first, separator, second), f"class C\n{{\n    {first}{separator}{second}\n}}\n"
        for before, after in CS_HEADS:
            indent = "    " + "  " * (before.count("{") - 1)
            for member in CS_SECOND:
                yield ("heads", before, after, member), f"{before}\n{indent}{member}\n{after}\n"
    elif family == "swift":
        for before, after in SWIFT_CONTAINERS:
            for head in SWIFT_HEADS:
                for separator in SWIFT_BODY_SEPARATORS:
                    for body in SWIFT_BODIES:
                        yield ("heads", before, head, separator, body), f"{before}{head}{separator}{body}{after}\n"
        for first in SWIFT_FIRST:
            for separator in SWIFT_SEPARATORS:
                for second in SWIFT_SECOND:
                    yield ("members", first, separator, second), f"struct A {{\n    {first}{separator}{second}\n}}\n"
        from conformance.line_tokens import swift_boundary_pairs  # (the module's own sys.path when run as a script)
        yield from swift_boundary_pairs()
    else:
        raise ValueError(family)


def digest(family: str) -> str:
    """The fingerprint of the family's generated files: a recorded reading belongs to the files it was made from"""
    sha = hashlib.sha256()
    for _, code in pairs(family):
        sha.update(code.encode("utf-8") + b"\0")
    return sha.hexdigest()[:16]


# ---------- the grammar's reading (one definition, also used by tests/test_shape_readers.py) ----------

def walk(node, ancestors=()):
    yield node, ancestors
    for child in node.children:
        yield from walk(child, ancestors + (node.type,))


def _js_method(node, ancestors) -> bool:
    return node.type == "method_definition" and ancestors[-1:] == ("class_body",)


def _swift_computed(node, ancestors) -> bool:
    return (node.type == "property_declaration" and any(child.type == "computed_property" for child in node.children)
            and not {"function_body", "lambda_literal"} & set(ancestors))


def _swift_operator(node, ancestors) -> bool:
    name = node.child_by_field_name("name") if node.type == "function_declaration" else None
    return (name is not None and name.type != "simple_identifier"
            and any(child.type == "function_body" for child in node.children))


_BODIES = ("block", "arrow_expression_clause")


def _cs_accessor_of(holders: Tuple[str, ...]) -> Callable:
    def holds(node, ancestors) -> bool:
        if node.type == "accessor_declaration":
            return ancestors[-2:-1] in tuple((holder,) for holder in holders) and any(
                child.type in _BODIES for child in node.children)
        return node.type in holders and node.type != "event_declaration" and any(
            child.type == "arrow_expression_clause" for child in node.children)
    return holds


def _cs_declared(kind: str) -> Callable:
    return lambda node, ancestors: node.type == kind and any(child.type in _BODIES for child in node.children)


# (language, shape) -> (tree-sitter's grammar, whether a node with its ancestors' types is the shape)
GRAMMAR: Dict[Tuple[str, str], Tuple[str, Callable]] = {
    ("javascript", "class method"): ("javascript", _js_method),
    ("typescript", "class method"): ("typescript", _js_method),
    ("swift", "computed property"): ("swift", _swift_computed),
    ("swift", "operator function"): ("swift", _swift_operator),
    ("csharp", "property accessor"): ("c_sharp", _cs_accessor_of(("property_declaration", "indexer_declaration"))),
    ("csharp", "event accessor"): ("c_sharp", _cs_accessor_of(("event_declaration",))),
    ("csharp", "operator"): ("c_sharp", _cs_declared("operator_declaration")),
    ("csharp", "conversion operator"): ("c_sharp", _cs_declared("conversion_operator_declaration")),
}


def grammar_reading(family: str, code: str, parsers) -> Optional[str]:
    """The grammar's reading of a file: one character per shape of SHAPES[family] ("1" holds it, "0" not), or None
    when tree-sitter reads the file with an error (no answer)"""
    tree = parsers[GRAMMAR[(family, SHAPES[family][0])][0]].parse(code.encode("utf-8"))
    if tree.root_node.has_error:
        return None
    nodes = list(walk(tree.root_node))
    return "".join("1" if any(GRAMMAR[(family, shape)][1](node, ancestors) for node, ancestors in nodes) else "0"
                   for shape in SHAPES[family])


def reader_reading(family: str, code: str) -> str:
    from headrace.core_function_shapes import shapes_in
    held = shapes_in(code, family)
    return "".join("1" if shape in held else "0" for shape in SHAPES[family])


def parsers():
    from headrace import tree_sitter_parser
    return tree_sitter_parser.TreeSitterParser(use_worker=False)._parsers


# ---------- the causes of the disagreements that are listed ----------

# (the family, the cause in words a user understands, whether a disagreement is of it: a predicate over the pair's key
# and the shape). The first cause that holds is the pair's; a disagreement that no cause holds cannot be listed.
# The words README.md and docs/CHANGELOG.md name each listed cause by (tests/test_shape_pairs.py holds them there)
CAUSE_PHRASES: Dict[str, str] = {}
# None is listed since queue row SW-1 (an operator function whose parameter list starts on the line after its name
# was the last cause): a disagreement that comes back is a regression, which the writer refuses
CAUSES: List[Tuple[str, str, Callable[[Tuple[str, ...], str], bool]]] = []
# The third kind of entry, beside the pairs that disagree and their causes: a form on which the reader is right where
# the grammar's reading differs. Not generated and not a pair: one sample each, with the reader's answer (held by
# tests/test_shape_pairs.py), the grammar's (held where tree-sitter is installed) and the reason, which every entry
# must give (the lead's ruling of 2026-12-03 on the review of the split, L2).
READER_RIGHT: List[Dict[str, str]] = [
    {"family": "swift", "cause": "the grammar reads `defer` as a call",
     "sample": "defer {\n    var x: Int { 1 }\n    print(x)\n}\nprint(2)\n", "reader": "10", "grammar": "00",
     "reason": "tree-sitter-swift has no defer statement and parses every `defer { }` as a call with a trailing closure; "
               "in Swift the block is a defer block of top-level code, not a closure, so the computed property in it "
               "is not measured and the note says what is so"},
]


def cause_of(family: str, key: Tuple[str, ...], shape: str) -> Optional[str]:
    return next((words for listed, words, holds in CAUSES if listed == family and holds(key, shape)), None)


def disagreements(family: str, recorded: Dict[str, str]) -> Iterator[Tuple[Tuple[str, ...], str, str]]:
    """The pairs on which the reader disagrees with the recorded reading: (the key, the shape, "missing note" or
    "false note"), the files tree-sitter reads with an error left out"""
    for key, code in pairs(family):
        grammar = recorded.get(_key_text(key))
        if grammar is None:
            continue
        reader = reader_reading(family, code)
        for shape, said, read in zip(SHAPES[family], reader, grammar):
            if said != read:
                yield key, shape, "false note" if said == "1" else "missing note"


def _key_text(key: Tuple[str, ...]) -> str:
    return "\x1f".join(key)


def load() -> dict:
    """The recorded table, each family's readings unpacked into {the key's text: the reading}"""
    known = json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}
    for family, data in known.get("families", {}).items():
        if family in FAMILIES and data.get("digest") == digest(family):
            packed = iter(data["readings"].split(","))
            data["readings"] = {_key_text(key): reading for (key, _), reading in zip(pairs(family), packed)
                                if reading != "-"}
        else:
            data["readings"] = {}
    return known


def _packed(family: str, recorded: Dict[str, str]) -> str:
    """The readings in the order of the pairs, one field per pair ("-" for a file read with an error)"""
    return ",".join(recorded.get(_key_text(key), "-") for key, _ in pairs(family))


def readings(family: str) -> Dict[str, str]:
    """The grammar's reading of every pair of the family, live (a pair read with an error left out)"""
    found = parsers()
    out = {}
    for key, code in pairs(family):
        reading = grammar_reading(family, code, found)
        if reading is not None:
            out[_key_text(key)] = reading
    return out


def _base_readings(base_src: str, family: str, codes: List[str]) -> List[str]:
    """The readings of the reader of another source tree (run apart, so that its modules do not mix with this tree's)"""
    script = ("import json, sys; sys.path.insert(0, sys.argv[1]); sys.path.insert(0, sys.argv[2]);"
              "from conformance import shape_pairs as p;"
              "print(json.dumps([p.reader_reading(sys.argv[3], code) for code in json.loads(sys.stdin.read())]))")
    tests = str(Path(__file__).resolve().parent.parent)
    done = subprocess.run([sys.executable, "-I", "-c", script, base_src, tests, family],
                          input=json.dumps(codes), capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def write(base_src: Optional[str]) -> int:
    old = load()
    out = {"why": "written by tests/conformance/shape_pairs.py; the list may only shrink (tests/test_shape_pairs.py)",
           "families": {}}
    refused = []
    for family in FAMILIES:
        recorded = readings(family)
        before = old.get("families", {}).get(family, {})
        was_compared = set(before.get("readings", {}))
        was_listed = {(tuple(row[0]), row[1]): row for row in before.get("pairs", [])}
        rows = []
        listed = list(disagreements(family, recorded))
        base = {}
        if base_src:
            codes = dict(pairs(family))
            keys = [key for key, shape, _ in listed if (key, shape) not in was_listed]
            base = dict(zip(keys, _base_readings(base_src, family, [codes[key] for key in keys])))
        for key, shape, kind in listed:
            cause, row = cause_of(family, key, shape), [list(key), shape, kind]
            old_row = was_listed.get((key, shape))
            if cause is None:
                refused.append(f"{family}: no cause holds {key!r} ({shape}, {kind})")
            elif old_row is not None:
                row.append(cause)
            elif _key_text(key) in was_compared or key not in base:
                refused.append(f"{family}: a pair the list did not hold disagrees {key!r} ({shape}, {kind})")
            elif base[key][SHAPES[family].index(shape)] != recorded[_key_text(key)][SHAPES[family].index(shape)]:
                row.append(cause)  # the base disagreed too: its own misreading, kept
            else:
                refused.append(f"{family}: the base agreed on {key!r} ({shape}, {kind})")
            rows.append(row)
        counts = Counter(row[3] for row in rows if len(row) > 3)
        out["families"][family] = {"digest": digest(family), "compared": len(recorded) * len(SHAPES[family]),
                                   "files read with an error (left out)": sum(1 for _ in pairs(family)) - len(recorded),
                                   "disagree": len(rows),
                                   "by cause": dict(sorted(counts.items())), "pairs": rows,
                                   "readings": _packed(family, recorded)}
    if refused:
        print("\n".join(refused[:40]) + f"\n{len(refused)} refused: nothing written", file=sys.stderr)
        return 1
    FILE.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for family, data in out["families"].items():
        print(f"{family}: {data['compared']} compared, {data['disagree']} disagree")
    return 0


if __name__ == "__main__":
    sys.path[:0] = [str(Path(__file__).resolve().parents[2] / "src"), str(Path(__file__).resolve().parents[1])]
    arguments = sys.argv[1:]
    sys.exit(write(arguments[arguments.index("--base-src") + 1] if "--base-src" in arguments else None))
