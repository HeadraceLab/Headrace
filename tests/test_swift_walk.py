"""swift_walk: the declaration walker of the Swift recognizer, a state machine in its module. Its class
extends the reader of the parts of a declaration head (swift_heads._HeadReader), which holds nothing of the walk
(self-compliance design B-swift, section 3)."""
import ast
from pathlib import Path

from headrace import swift_heads
from headrace.swift_heads import _HeadReader
from headrace.swift_symbols import swift_symbols
from headrace.swift_tokens import _tokens
from headrace.swift_walk import _Walk

# What the walk holds beyond the tokens: its state, and the methods that read or write it
WALK_STATE = ("frames", "gates", "ignored_gates", "gates_cache", "records", "imports", "starts", "generic_names",
              "generic_scopes", "gate_tuple", "record", "run", "push", "close_brace", "directive", "statement",
              "import_directive", "generic_scope", "function", "add_function", "type_head", "add_type", "enum_cases",
              "constant", "type_alias")


def test_the_walk_extends_the_head_reader_and_defines_none_of_its_methods_again():
    assert _Walk.__mro__ == (_Walk, _HeadReader, object)
    readers = {name for name, value in vars(_HeadReader).items() if callable(value)} - {"__init__"}
    assert readers and not readers & set(vars(_Walk))


def test_the_head_reader_names_nothing_of_the_walk():
    tree = ast.parse(Path(swift_heads.__file__).read_text(encoding="utf-8"))
    named = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    named |= {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    assert named & set(WALK_STATE) == set()


def test_the_walk_sets_the_reader_first_then_its_own_state():
    walk = _Walk(_tokens("struct S {}\n"))
    assert list(vars(walk))[:4] == ["tokens", "n", "pairs", "after_lines"]
    assert [frame.kind for frame in walk.frames] == ["file"] and walk.records == [] and walk.gates == []


def _functions(source: str) -> dict:
    return {function.name: function for function in swift_symbols(source).functions}


def test_a_function_is_recorded_in_its_container():
    functions = _functions("struct S {\n    func f() {\n        func g() {}\n    }\n}\nfunc h() {\n    func k()\n}\n"
                           "extension S {\n    init?(x: Int) {}\n}\n")
    placed = {name: (function.kind, function.container, function.container_kind, function.has_body)
              for name, function in functions.items()}
    assert placed == {"f()": ("func", "S", "struct", True), "g()": ("local", "f", "func", True),
                      "h()": ("func", "", "", True), "k()": ("local", "h", "func", False),
                      "init(x:)": ("init", "S", "extension", True)}


def test_a_test_is_an_xctest_method_without_parameters_or_a_test_function():
    functions = _functions("import XCTest\nfinal class T: XCTest.XCTestCase {\n    func testA() {}\n"
                           "    func testB(x: Int) {}\n    func setUp() {}\n}\nstruct U {\n    func testC() {}\n}\n"
                           "@Test func d() {}\nfunc testE() {}\n")
    assert {name for name, function in functions.items() if function.test} == {"testA()", "d()"}
    assert functions["d()"].attributes == ("Test",) and functions["testA()"].access == "internal"


def test_a_constant_is_a_file_level_let_or_a_static_let_in_a_type_body():
    found = swift_symbols("let a = 1\nlet _ = 2\nprivate let b = 3, c = 4\nlet\nextension S {\n"
                          "    static let d = 5\n    let e = 6\n    static var f = 7\n}\nstruct T {\n"
                          "    public static let `g` = 8\n}\nfunc h() {\n    let i = 9\n}\n")
    assert [(constant.name, constant.kind, constant.container, constant.access, constant.line)
            for constant in found.constants] == [("a", "let", "", "internal", 1), ("b", "let", "", "private", 3),
                                                 ("d", "static", "S", "internal", 6),
                                                 ("g", "static", "T", "public", 11)]


def test_a_type_alias_is_a_type_without_a_body():
    found = swift_symbols("public typealias A = Int\ntypealias\nstruct S {\n    @usableFromInline typealias B = A\n}\n")
    assert [(type_.name, type_.kind, type_.access, type_.attributes, type_.container, type_.line)
            for type_ in found.types if type_.kind == "typealias"] == [("A", "typealias", "public", (), "", 1),
                                                                      ("B", "typealias", "internal",
                                                                       ("usableFromInline",), "S", 4)]
