"""The samples of the kinds of Swift function that function length does not measure (queue row KN-1), read from the
tree of the parse that measures the file (headrace.ts_kinds; the review's H2): for each row positive, broken-line and
negative samples, and the matrix's sample."""
from typing import Dict, List, Tuple

Rows = Dict[Tuple[str, str], Tuple[dict, str, Dict[str, List[Tuple[str, str]]]]]

_SW = ({"Package.swift": "// swift-tools-version:5.9\n"}, "Sources/App/A.swift")

_OBSERVER = {
    "positive": [("one line", "struct A {\n    var x: Int = 0 { didSet { print(x) } }\n}\n"),
                 ("will set", "class A {\n    var x: Int = 0 {\n        willSet {\n            print(newValue)\n        }\n"
                              "    }\n}\n"),
                 ("without a type", "struct A {\n    var x = 0 {\n        didSet { }\n    }\n}\n"),
                 ("file level", "var x: Int = 0 {\n    didSet {\n        print(x)\n    }\n}\n")],
    "broken": [("next line", "struct A {\n    var x: Int = 0\n    {\n        didSet { }\n    }\n}\n"),
               ("comment between", "struct A {\n    var x: Int = 0 // the value\n    {\n        didSet { }\n    }\n}\n")],
    "negative": [("string", "struct A {\n    let s = \"var x: Int = 0 { didSet { } }\"\n}\n"),
                 ("comment", "struct A {\n    // var x: Int = 0 { didSet { } }\n    var y = 1\n}\n"),
                 ("identifier", "struct A {\n    var didSetCount = 0\n}\n"),
                 ("call", "struct A {\n    var x = make(1) { 2 }\n}\n"),
                 ("in a function", "func f() {\n    var x = 0 {\n        didSet { }\n    }\n    x = 1\n}\n"),
                 ("in a closure", "let f = {\n    var x = 0 {\n        didSet { }\n    }\n    x = 1\n}\n"),
                 ("in a computed property", "var y: Int {\n    var x = 0 {\n        didSet { }\n    }\n    x = 1\n"
                                            "    return x\n}\n"),
                 ("a computed property", "struct A {\n    var x: Int { 1 }\n}\n")],
}
_STORED = {
    "positive": [("one line", "struct A {\n    let f: (Int) -> Int = { $0 }\n}\n"),
                 ("with parameters", "class A {\n    var f = { (x: Int) -> Int in\n        x\n    }\n}\n"),
                 ("lazy", "class A {\n    lazy var f: () -> Int = { 1 }\n}\n")],
    "broken": [("next line", "struct A {\n    let f: (Int) -> Int =\n        { $0 }\n}\n"),
               ("comment between", "struct A {\n    let f: (Int) -> Int = /* f */ { $0 }\n}\n")],
    "negative": [("string", "struct A {\n    let s = \"let f = { 1 }\"\n}\n"),
                 ("comment", "struct A {\n    // let f = { 1 }\n    let y = 1\n}\n"),
                 ("identifier", "struct A {\n    let closure = 1\n}\n"),
                 ("call", "struct A {\n    let f: Int = { 1 }()\n}\n"),
                 ("in a function", "func g() -> Int {\n    let f = { 1 }\n    return f()\n}\n"),
                 ("file level", "let f = { 1 }\n"),
                 ("a computed property", "struct A {\n    var x: Int { 1 }\n}\n"),
                 ("observers", "struct A {\n    var x: Int = 0 {\n        didSet { }\n    }\n}\n")],
}
_CALLED = {
    "positive": [("one line", "struct A {\n    let x: Int = { 1 }()\n}\n"),
                 ("lazy", "class A {\n    lazy var x: [Int] = {\n        var a = [Int]()\n        a.append(1)\n        return a\n"
                          "    }()\n}\n")],
    "broken": [("next line", "struct A {\n    let x: Int =\n        { 1 }()\n}\n"),
               ("comment between", "struct A {\n    let x: Int = /* x */ { 1 }()\n}\n")],
    "negative": [("string", "struct A {\n    let s = \"let x = { 1 }()\"\n}\n"),
                 ("comment", "struct A {\n    // let x = { 1 }()\n    let y = 1\n}\n"),
                 ("identifier", "struct A {\n    let calledValue = 1\n}\n"),
                 ("call", "struct A {\n    let x = make()\n}\n"),
                 ("stored", "struct A {\n    let f: () -> Int = { 1 }\n}\n"),
                 ("in a function", "func g() -> Int {\n    let x = { 1 }()\n    return x\n}\n"),
                 ("file level", "let x = { 1 }()\n")],
}
_FILE = {
    "positive": [("stored", "let f: (Int) -> Int = { $0 }\n"),
                 ("called", "let x: Int = {\n    return 1\n}()\n"),
                 ("var", "var f = { (x: Int) in x }\n")],
    "broken": [("next line", "let f: (Int) -> Int =\n    { $0 }\n"),
               ("comment between", "let f: (Int) -> Int = /* f */ { $0 }\n")],
    "negative": [("string", "let s = \"let f = { 1 }\"\n"),
                 ("comment", "// let f = { 1 }\nlet y = 1\n"),
                 ("identifier", "let closure = 1\n"),
                 ("call", "let x = make()\n"),
                 ("in a type", "struct A {\n    let f = { 1 }\n}\n"),
                 ("in a function", "func g() -> Int {\n    let f = { 1 }\n    return f()\n}\n"),
                 ("a computed property", "var x: Int { 1 }\n")],
}
_PASSED = {
    "positive": [("trailing", "run { print(1) }\n"),
                 ("an argument", "run(work: { print(1) })\n"),
                 ("in a top-level block", "if ready {\n    run { print(1) }\n}\n"),
                 ("a call whose name starts with defer", "deferred { print(1) }\n")],
    "broken": [("next line", "run(work:\n    { print(1) })\n"),
               ("comment between", "run /* work */ { print(1) }\n")],
    "negative": [("string", "let s = \"run { print(1) }\"\n"),
                 ("comment", "// run { print(1) }\nlet y = 1\n"),
                 ("identifier", "let runClosure = 1\n"),
                 ("call", "run(1)\n"),
                 ("in a function", "func g() {\n    run { print(1) }\n}\n"),
                 ("a declaration's initialiser", "let f = { 1 }\n"),
                 ("a defer block", "defer {\n    print(1)\n}\nprint(2)\n"),
                 ("a for-in whose sequence is a call", "for i in zip(1..., xs) {\n    print(i)\n}\n"),
                 ("multiple trailing closures of a declaration", "let v = Button { print(1) } label: { print(2) }\n")],
}
_TOP = {
    "positive": [("a call", "print(1)\n"),
                 ("an assignment", "var x = 0\nx = 1\n"),
                 ("a control statement", "if CommandLine.arguments.isEmpty {\n    exit(1)\n}\n")],
    "broken": [("next line", "print(\n    1\n)\n"),
               ("comment between", "print( /* one */ 1)\n")],
    "negative": [("string", "let s = \"print(1)\"\n"),
                 ("comment", "// print(1)\nlet y = 1\n"),
                 ("identifier", "let printed = 1\n"),
                 ("call", "func f() {\n    print(1)\n}\n"),
                 ("multiple trailing closures of a declaration", "let v = Button {\n    print(1)\n} label: {\n    print(2)\n}\n"),
                 ("a line break after let", "let\n    id: Int = 1\n"),
                 ("an #if with _runtime", "#if _runtime(_ObjC)\nimport Foundation\n#endif\nlet x = 1\n"),
                 ("a range operator continuing a declaration", "let window = lower\n    ..< upper\n"),
                 ("a closed range operator continuing a declaration", "var window = lower\n    ... upper\n"),
                 ("a freestanding macro", "#Preview {\n    Text(\"a\")\n}\nlet x = 1\n"),
                 ("a macro declaration", "@freestanding(expression)\nmacro m() -> Int = #externalMacro(module: \"M\", type: \"T\")\n"),
                 ("declarations", "import Foundation\n@main\nstruct App {\n    static func main() {\n        print(1)\n"
                                  "    }\n}\npublic typealias T = Int\nlet x = 1\n")],
}

SWIFT_SAMPLES: Rows = {
    ("swift", "property observer"): (*_SW, _OBSERVER),
    ("swift", "closure stored in a property"): (*_SW, _STORED),
    ("swift", "closure called to initialise a property"): (*_SW, _CALLED),
    ("swift", "closure at file level"): (*_SW, _FILE),
    ("swift", "closure passed to a call at file level"): (*_SW, _PASSED),
    ("swift", "top-level code"): (*_SW, _TOP),
}

_BODY = "".join(f"    let a{index} = compute({index}, [1, 2, 3])\n" for index in range(6)) + "    return a5\n"
_PLAIN = "func f1() -> Int {\n" + _BODY + "}\nfunc f2() -> Int {\n" + _BODY + "}\n"
_TWO = {"property observer": "struct A {\n    var g1 = 0 { didSet { print(1) } }\n    var g2 = 0 { didSet { print(1) } }\n}\n",
        "closure stored in a property": "struct A {\n    let g1 = { 1 }\n    let g2 = { 1 }\n}\n",
        "closure called to initialise a property": "struct A {\n    let g1: Int = { 1 }()\n    let g2: Int = { 1 }()\n}\n",
        "closure at file level": "let g1 = { 1 }\nlet g2 = { 1 }\n",
        "closure passed to a call at file level": "run { print(1) }\nrun { print(1) }\n",
        "top-level code": "print(1)\nprint(1)\n"}
SWIFT_MATRIX = {("swift", kind): (*_SW, two + _PLAIN) for kind, two in _TWO.items()}
