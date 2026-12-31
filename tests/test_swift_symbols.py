"""swift_symbols, the regex recognizer of Swift declarations (types, functions, constants and enum cases, imports),
written from the block-shape list and the signature shapes of the design (section 4 and 2.2) before the code.

Every function record is keyed on the line of its name (of init, deinit, subscript for those); a head is recognized
only at a statement start, and the body of a function is the { that balances its signature, never the first {. Every
other { opens a block that keeps the frame and may hold nested functions, which are kind local with the enclosing
function as container."""
import gc
import tracemalloc

import pytest

from headrace.swift_symbols import qualified_references, referenced_names, swift_symbols
from _timing import fastest as _best


def _functions(code):
    return [(f.base, f.line, f.kind, f.container) for f in swift_symbols(code).functions]


def _names(code):
    return [(f.name, f.line) for f in swift_symbols(code).functions]


# ---------- signatures: the body is the { after the signature ----------

SIGNATURES = {
    "generic": "func f<T: Collection<Int>, U>(_ a: T, b: U) -> [T.Element] where T: Sendable {\n  func inner() {}\n}\n",
    "throws": "func f() throws -> Int {\n  func inner() {}\n  return 1\n}\n",
    "typed-throws": "func f() throws(MyError) -> Int {\n  func inner() {}\n  return 1\n}\n",
    "async-throws": "func f() async throws -> Int {\n  func inner() {}\n  return 1\n}\n",
    "rethrows": "func f(_ g: () throws -> Void) rethrows {\n  func inner() {}\n}\n",
    "tuple-return": "func f() -> (Int, String) {\n  func inner() {}\n  return (1, \"\")\n}\n",
    "function-return": "func f() -> (Int) -> Void {\n  func inner(_ x: Int) {}\n  return inner\n}\n",
    "some-view": "func f() -> some View {\n  func inner() {}\n  return EmptyView()\n}\n",
    "where-before-brace": "func f<T>(_ x: T) -> Int\n    where T: Equatable\n{\n  func inner() {}\n  return 1\n}\n",
    "closure-default": "func f(_ g: @escaping () -> Void = { print(1) }) {\n  func inner() {}\n}\n",
    "function-typed-param": "func f(handler: (Int, String) -> Void, other: @Sendable (Int) async -> Int) {\n"
                            "  func inner() {}\n}\n",
    "multi-line-params": "func f(\n  a: Int,\n  b: String = \"{\"\n) -> Int {\n  func inner() {}\n  return a\n}\n",
    "return-on-next-line": "func f()\n    -> Int {\n  func inner() {}\n  return 1\n}\n",
}


@pytest.mark.parametrize("shape", sorted(SIGNATURES))
def test_signature_shapes_find_the_body(shape):
    """Mutant: a body taken at the first { (a closure default value, a tuple-type brace) loses inner or misplaces it"""
    functions = _functions(SIGNATURES[shape])
    assert functions[0][:3] == ("f", 1, "func")
    inner = [f for f in functions if f[0] == "inner"]
    assert inner and inner[0][2] == "local" and inner[0][3] == "f", functions
    assert swift_symbols(SIGNATURES[shape]).functions[0].has_body


def test_operator_functions():
    code = ("struct V {\n  static func == (lhs: V, rhs: V) -> Bool { true }\n"
            "  static func +<T>(lhs: V, rhs: T) -> V { lhs }\n}\nprefix func √(x: Double) -> Double { x }\n"
            "infix operator <+>: AdditionPrecedence\n")
    functions = swift_symbols(code).functions
    assert [(f.base, f.kind, f.line) for f in functions] == [("==", "operator", 2), ("+", "operator", 3),
                                                              ("√", "operator", 5)]
    assert functions[0].name == "==(_:_:)" or functions[0].name == "==(lhs:rhs:)"


def test_an_open_generic_list_stops_at_the_next_declaration():
    """A < that never closes fails at the next declaration keyword (never in a generic parameter list), so the
    declaration after it keeps its record; let stays out of the set (value generics <let count: Int, Element>), and a
    generic parameter list spanning lines still reads"""
    symbols = swift_symbols("func f<A\nstruct Box<T> {}\n")
    assert [t.name for t in symbols.types] == ["Box"]
    assert _names("func f<\n  A: P,\n  B\n>(a: A) {\n  func inner() {}\n}\n") == [("f(a:)", 1), ("inner()", 5)]
    code = "struct V<let count: Int, Element> {\n  func g<let n: Int>() {}\n}\n"
    assert [t.name for t in swift_symbols(code).types] == ["V"] and _names(code) == [("g()", 2)]


def test_backticked_names_and_failable_initializers():
    code = ("struct S {\n  func `default`() {}\n  init?(raw: Int) {}\n  init!(other: Int) {}\n"
            "  init<T>(value: T) {}\n  convenience init() { self.init(raw: 1)! }\n}\n")
    functions = swift_symbols(code).functions
    assert [(f.name, f.base, f.kind, f.line) for f in functions] == [
        ("default()", "default", "func", 2), ("init(raw:)", "init", "init", 3), ("init(other:)", "init", "init", 4),
        ("init(value:)", "init", "init", 5), ("init()", "init", "init", 6)]


def test_full_names_carry_the_argument_labels():
    code = ("struct P {\n  func parse(_ text: String, into result: inout Int) {}\n  func move(to p: Int) {}\n"
            "  func move(by d: Int) {}\n  init(from decoder: Decoder) throws {}\n  subscript(i: Int) -> Int { 0 }\n"
            "  subscript(key key: String) -> Int { 0 }\n  deinit {}\n  func none() {}\n}\n")
    assert [f.name for f in swift_symbols(code).functions] == [
        "parse(_:into:)", "move(to:)", "move(by:)", "init(from:)", "subscript(_:)", "subscript(key:)", "deinit",
        "none()"]


def test_subscripts_and_protocol_requirements_without_bodies():
    code = ("protocol P {\n  func f() -> Int\n  func g() async throws\n  init(x: Int)\n"
            "  subscript(_ i: Int) -> Int { get }\n  subscript(_ s: String) -> Int { get set }\n"
            "  var x: Int { get }\n}\n"
            "extension P {\n  func f() -> Int { 1 }\n}\n"
            "@_silgen_name(\"swift_foo\")\nfunc foo() -> Int\nfunc free() {}\n")
    functions = swift_symbols(code).functions
    assert [(f.base, f.line, f.has_body) for f in functions] == [
        ("f", 2, False), ("g", 3, False), ("init", 4, False), ("subscript", 5, False), ("subscript", 6, False),
        ("f", 10, True), ("foo", 13, False), ("free", 14, True)]
    assert functions[5].container == "P" and functions[5].container_kind == "extension"
    assert functions[0].container_kind == "protocol"


def test_subscripts_with_bodies():
    code = ("class C {\n  subscript(i: Int) -> Int {\n    get { 1 }\n    set { }\n  }\n"
            "  static subscript(k: String) -> Int { 2 }\n  subscript(j: Int) -> Int { return j }\n  deinit {\n  }\n}\n")
    assert [(f.base, f.line, f.has_body) for f in swift_symbols(code).functions] == [
        ("subscript", 2, True), ("subscript", 6, True), ("subscript", 7, True), ("deinit", 8, True)]


def test_distributed_is_a_modifier():
    code = "distributed actor A {\n  distributed func greet() -> String { \"\" }\n}\n"
    symbols = swift_symbols(code)
    assert [(t.name, t.kind, t.modifiers) for t in symbols.types] == [("A", "actor", ("distributed",))]
    assert [(f.base, f.container, f.modifiers) for f in symbols.functions] == [("greet", "A", ("distributed",))]


def test_functions_in_accessor_blocks_and_precedence_groups():
    """A func in a subscript's getter is local with the subscript as container; one in an unsafeMutableAddress
    accessor of a property is local with the type as container; one in a precedencegroup body is local at file level"""
    code = "struct S {\n  subscript(i: Int) -> Int {\n    get { func g() -> Int { 1 }; return g() }\n    set { }\n  }\n}\n"
    assert _functions(code)[1] == ("g", 3, "local", "subscript")
    code = "struct S {\n  var p: UnsafeMutablePointer<Int> {\n    unsafeMutableAddress { func h() {}; return x }\n  }\n}\n"
    assert _functions(code) == [("h", 3, "local", "S")]
    code = "precedencegroup P {\n  higherThan: A\n  func inner() {}\n}\nfunc after() {}\n"
    assert _functions(code) == [("inner", 3, "local", ""), ("after", 5, "func", "")]


# ---------- blocks that keep the frame ----------

BLOCKS = {
    "trailing-closure": "  list.forEach { x in\n    func nested() {}\n  }\n",
    "several-trailing-closures": "  Button {\n    func nested() {}\n  } label: {\n    Text(\"x\")\n  }\n",
    "immediately-called": "  let z = {\n    func nested() {}\n    return 1\n  }()\n",
    "capture-list": "  let c = { [weak self] (a: Int) in\n    func nested() {}\n  }\n",
    "result-builder": "  VStack {\n    func nested() {}\n    Text(\"a\")\n  }\n",
    "if": "  if a {\n    func nested() {}\n  } else if b {\n  }\n",
    "guard": "  guard let x = y else {\n    func nested() {}\n    return\n  }\n",
    "switch": "  switch v {\n  case .a:\n    func nested() {}\n  default:\n    break\n  }\n",
    "for-where": "  for i in a.map({ $0 }) where i > 0 {\n    func nested() {}\n  }\n",
    "while": "  while x {\n    func nested() {}\n  }\n",
    "repeat": "  repeat {\n    func nested() {}\n  } while x\n",
    "do-catch": "  do {\n    try a()\n  } catch {\n    func nested() {}\n  }\n",
    "defer": "  defer {\n    func nested() {}\n  }\n",
    "if-expression": "  let v = if a { 1 } else {\n    func nested() -> Int { 2 }\n    nested()\n  }\n",
    "switch-expression": "  let v = switch a {\n  case 1: 1\n  default:\n    { func nested() {} }()\n  }\n",
    "task": "  Task {\n    func nested() {}\n  }\n",
    "with-argument": "  withExtendedLifetime(a) {\n    func nested() {}\n  }\n",
    "macro-closure": "  #Preview {\n    func nested() {}\n  }\n",
    "label": "  outer: for x in y {\n    func nested() {}\n  }\n",
    "if-config": "  #if DEBUG\n  func nested() {}\n  #endif\n",
}


@pytest.mark.parametrize("shape", sorted(BLOCKS))
def test_blocks_keep_the_frame(shape):
    """A func inside each block is local to the enclosing function; the one after the block is at the outer level
    (the R2B-1 regression shape included: a for header with a closure in its sequence)"""
    code = "struct S {\n  func outer() {\n" + BLOCKS[shape] + "  }\n  func after() {}\n}\n"
    functions = {f[0]: f for f in _functions(code)}
    assert functions["nested"][2] == "local" and functions["nested"][3] == "outer", functions
    assert functions["after"][2:] == ("func", "S"), functions


ACCESSORS = {
    "computed": "  var x: Int {\n    func helper() -> Int { 1 }\n    return helper()\n  }\n",
    "get-set": "  var x: Int {\n    get { 1 }\n    set { func helper() {} }\n  }\n",
    "observers": "  var x = 1 {\n    willSet { }\n    didSet { func helper() {} }\n  }\n",
    "effectful": "  var x: Int {\n    get async throws { func helper() {}; return 1 }\n  }\n",
    "init-accessor": "  var x: Int {\n    init(initialValue) { func helper() {} }\n    get { 1 }\n  }\n",
    "modify": "  var x: Int {\n    _read { yield 1 }\n    _modify { func helper() {} }\n  }\n",
    "address": "  var x: Int {\n    unsafeAddress { func helper() {} }\n  }\n",
    "body": "  var body: some View {\n    VStack {\n      Text(\"a\")\n    }\n    .onAppear { func helper() {} }\n  }\n",
}


@pytest.mark.parametrize("shape", sorted(ACCESSORS))
def test_accessors_are_blocks_and_no_functions(shape):
    """Mutant: an init accessor read as an initializer records init; accessors never become functions"""
    code = "struct S {\n" + ACCESSORS[shape] + "  func after() {}\n}\n"
    functions = {f[0]: f for f in _functions(code)}
    assert set(functions) == {"helper", "after"}, functions
    assert functions["helper"][2] == "local"
    assert functions["after"][2:] == ("func", "S")


def test_precedence_groups_macros_and_associated_types_are_passed_over():
    code = ("precedencegroup Pow {\n  higherThan: MultiplicationPrecedence\n  associativity: right\n}\n"
            "public macro Stringify(_ v: Int) = #externalMacro(module: \"M\", type: \"T\")\n"
            "protocol Q {\n  associatedtype Element\n  func f()\n}\ninfix operator **: Pow\nfunc g() {}\n")
    symbols = swift_symbols(code)
    assert [(t.name, t.kind) for t in symbols.types] == [("Q", "protocol")]
    assert [(f.base, f.line) for f in symbols.functions] == [("f", 8), ("g", 11)]


def test_heads_after_case_labels_and_on_one_line():
    code = "func a() { switch x { case 1: func b() {}; default: func c() {} } }; func d() {}\n"
    assert [(f[0], f[2], f[3]) for f in _functions(code)] == [("a", "func", ""), ("b", "local", "a"),
                                                               ("c", "local", "a"), ("d", "func", "")]


def test_heads_need_a_statement_start():
    code = ("let a = foo.init(x)\nlet b = super.init\nself.subscript = 1\nlet c = obj.func\n"
            "let s = \"func fake() {}\"\n// func commented() {}\nfunc real() {}\n")
    assert [f.base for f in swift_symbols(code).functions] == ["real"]


@pytest.mark.parametrize("code", [
    "final class B {\n  func f() {\n    self.assumeIsolated { actor in\n      actor.run()\n    }\n  }\n}\n",
    "let c = { actor in actor.run() }\n",
    "let c = { actor, x in x }\nlet d = { (actor) in actor }\n",
    "let c = { actor\n  in actor.run() }\n",
])
def test_a_closure_parameter_named_actor_is_no_head(code):
    """{ actor in: a closure parameter named after a contextual keyword is never a type head (RR-3: the type 'in')"""
    assert [t.name for t in swift_symbols(code).types if t.kind == "actor"] == []


def test_an_actor_head_after_a_closure_parameter_list():
    code = "let c = { actor in actor.run() }\nactor Store {}\n"
    assert [(t.name, t.kind, t.line) for t in swift_symbols(code).types] == [("Store", "actor", 2)]


def test_a_function_after_a_closures_in_on_the_same_line():
    """The in that closes a closure's parameter clause is a statement start (A-9)"""
    code = "func f() {\n  Task { [weak self] in func tk() {} }\n  let c = { x in func inner() {} }\n}\n"
    assert _functions(code) == [("f", 1, "func", ""), ("tk", 2, "local", "f"), ("inner", 3, "local", "f")]


def test_a_return_type_broken_after_its_generic_bracket():
    """A line ending in < (an open generic argument list) continues the signature (A-9)"""
    code = "func f() -> Dictionary<\n  String, Int> {\n  func inner() {}\n  return [:]\n}\n"
    assert swift_symbols(code).functions[0].has_body
    assert _functions(code)[1] == ("inner", 3, "local", "f")


def test_names_with_a_dollar_after_the_first_character():
    """_$ names (macro-generated, Observation) are recorded (RR-11)"""
    code = ("struct S {\n  func _$willModify() {}\n  static func _$id<T>(for x: T) -> Int { 0 }\n"
            "  let _$observationRegistrar = 1\n}\n")
    assert _names(code) == [("_$willModify()", 2), ("_$id(for:)", 3)]


def test_class_as_a_modifier_and_as_a_head():
    code = ("class A {\n  class func f() {}\n  class var v: Int { 1 }\n  class override func g() {}\n"
            "  final class Inner {}\n  class subscript(i: Int) -> Int { i }\n}\n")
    symbols = swift_symbols(code)
    assert [(t.name, t.container, t.nested) for t in symbols.types] == [("A", "", False), ("Inner", "A", True)]
    assert [f.base for f in symbols.functions] == ["f", "g", "subscript"]
    assert "class" in symbols.functions[0].modifiers


def test_nested_functions_at_any_depth():
    code = "func a() {\n  func b() {\n    let c = {\n      func d() {}\n    }\n  }\n}\n"
    assert [(f[0], f[2], f[3]) for f in _functions(code)] == [("a", "func", ""), ("b", "local", "a"),
                                                               ("d", "local", "b")]


def test_a_type_inside_a_function_and_its_init():
    code = "func a() {\n  struct Local {\n    init() {}\n    func m() {}\n  }\n}\n"
    symbols = swift_symbols(code)
    assert [(t.name, t.nested) for t in symbols.types] == [("Local", True)]
    assert [(f.base, f.kind) for f in symbols.functions] == [("a", "func"), ("init", "init"), ("m", "func")]


# ---------- linear time and memory ----------


@pytest.mark.parametrize("enabled", [True, False])
def test_best_measures_with_the_collector_off_and_restores_it(enabled):
    """F18: like timeit, the clock runs with the cyclic garbage collector off, so a full collection of a large
    heap does not land inside a measurement; the collector is left as it was found, also after an exception"""
    seen = []
    was = gc.isenabled()
    try:
        (gc.enable if enabled else gc.disable)()
        _best(lambda: seen.append(gc.isenabled()))
        assert seen == [False] * 5
        assert gc.isenabled() is enabled

        def boom():
            raise RuntimeError("boom")
        with pytest.raises(RuntimeError):
            _best(boom)
        assert gc.isenabled() is enabled
    finally:
        (gc.enable if was else gc.disable)()


REALISTIC = ("import Foundation\n\n/// A doc comment\n@MainActor\npublic final class Service<T: Codable>: Base, P "
             "where T: Sendable {\n  public static let shared = Service()\n  private var cache: [String: T] = [:]\n"
             "  enum Kind: String { case a, b = \"x\", c }\n"
             "  public func load(_ id: String, into result: inout [T]) async throws -> (Int, String) {\n"
             "    guard let x = cache[id] else { throw E.missing }\n    for i in items.map({ $0 }) where i > 0 {\n"
             "      func helper() -> Int { i }\n    }\n    let s = \"\\(id) and \\(x.name)\"\n"
             "    return (1, s)\n  }\n  var body: some View {\n    VStack { Text(\"a\") }\n  }\n}\n\n")

LARGE = {
    "realistic": lambda n: REALISTIC * (n // len(REALISTIC)),
    "one-line": lambda n: "func f() { let a = { 1 }(); if a { } }; " * (n // 40),
    "attribute-runs": lambda n: ("@a(x) " * 63 + "func f() {}\n") * (n // 400),
    "long-attribute-run": lambda n: "@a " * (n // 3),
    "deep-generics": lambda n: "func f<" + "A<" * (n // 4) + ">() {}\n",
    "dotted-extension": lambda n: "extension " + "A." * (n // 2) + "B {}\n",
    "unclosed-parens": lambda n: "func f(" * (n // 7),
    "unclosed-braces": lambda n: "func f() {" * (n // 10),
    "unclosed-brackets": lambda n: "let a = [" * (n // 9),
    "deep-closures": lambda n: "let a = " + "{ " * (n // 4) + "}" * (n // 4) + "\n",
    "enum-cases": lambda n: "enum E {\n  case " + "a, " * (n // 3) + "z\n}\n",
    "many-ifs": lambda n: "#if os(iOS)\nfunc f() {}\n#endif\n" * (n // 33),
    "modifier-runs": lambda n: ("public " * 60 + "x\n") * (n // 400),
    "holes": lambda n: 'let s = "' + "\\(a)" * (n // 4) + '"\n',
    # RB-2: blank lines (or comment lines, which the masking blanks) between a head and its {
    "blank-lines-before-a-body": lambda n: "func f()" + "\n" * n + "{}\n",
    "blank-lines-before-a-type-body": lambda n: "struct S" + "\n" * n + "{}\n",
    "comment-lines-before-a-body": lambda n: "func f()\n" + "/* x */\n" * (n // 8) + "{}\n",
    # RB-3: a generic parameter list left open on every line
    "open-generics-per-line": lambda n: "func f<A\n" * (n // 9),
    "open-type-generics-per-line": lambda n: "struct S<A\n" * (n // 11),
    "open-init-generics-per-line": lambda n: "struct T {\n" + "init?<A\n" * (n // 8) + "}\n",
    # RB-4: #if nesting with declarations at every depth, and many declarations under deep nesting
    "if-nesting-with-types": lambda n: "#if A\nstruct S {\n" * (n // 32) + "}\n#endif\n" * (n // 32),
    # RB-7: thousands of suppressions in one file (at three times the size)
    "swiftlint-regions": lambda n: ("// swiftlint:disable identifier_name\nfunc f() {}\n"
                                    "// swiftlint:enable identifier_name\n") * (3 * n // 85),
    "swift-format-ignores": lambda n: "// swift-format-ignore\nfunc f() {}\n" * (3 * n // 35),
    "swiftlint-next": lambda n: "// swiftlint:disable:next identifier_name\nfunc f() {}\n" * (n // 55),
    "if-nesting-then-functions": lambda n: "#if A\n" * (n // 36) + "func f() {}\n" * (n // 36) + "#endif\n" * (n // 36),
    # Follow-up items 12 and 16: implicit members and member chains, and dots after long blank runs
    "implicit-members": lambda n: "f(.a, b ?? .c, d?.e, case .g)\n" * (n // 30),
    "dots-after-blank-lines": lambda n: ("x" + "\n" * 100 + ".y") * (n // 103),
    # (at four times the size, so the baseline outgrows the 100 milliseconds floor)
    "public-extension-members": lambda n: ("public extension S {\n  func f() {}\n}\npublic enum E { case a }\n"
                                           * (4 * n // 60)),
}


# The kinds whose names are too heavy to walk at both sizes (a name of 256 or more separators, or the names of the file
# past 16 MiB in total): the recognizer refuses them (budgets.NameTooHeavy, code too complex: the lead's ruling 5 of
# repair line R-E), and what is measured is the time until the refusal
REFUSED = {"dotted-extension", "if-nesting-with-types"}


def _refused(code, function=swift_symbols) -> bool:
    """Whether function (the recognizer, or a reader that runs it) refuses code as too heavy to walk"""
    from headrace.budgets import NameTooHeavy
    try:
        function(code)
    except NameTooHeavy:
        return True
    return False


@pytest.mark.parametrize("kind", sorted(LARGE))
def test_recognizer_is_linear(kind):
    """Four times the input takes at most eight times as long, the fastest of five runs each, with the baseline
    counted as at least 100 milliseconds; a kind of REFUSED is refused at both sizes, and in linear time"""
    function = _refused if kind in REFUSED else swift_symbols
    if kind in REFUSED:
        assert _refused(LARGE[kind](1 << 16)) and _refused(LARGE[kind](1 << 18)), kind
    small, large = _best(function, LARGE[kind](1 << 16)), _best(function, LARGE[kind](1 << 18))
    assert large < 8 * max(small, 0.1), f"{kind}: 64K took {small:.4f}s, 256K took {large:.4f}s"


@pytest.mark.parametrize("kind", ["realistic", "holes", "dotted-extension", "implicit-members",
                                  "dots-after-blank-lines", "public-extension-members"])
def test_referenced_names_are_linear(kind):
    """The referenced names, the qualified references, and (follow-up items 12 and 16) the member references and
    declared members"""
    from headrace.source_masking import mask_source
    from headrace.swift_symbols import declared_members, member_references
    for reader in (referenced_names, qualified_references):
        function = reader
        if kind in REFUSED:  # the readers run the recognizer, which refuses the kind: the time until the refusal
            assert _refused(LARGE[kind](1 << 16), reader) and _refused(LARGE[kind](1 << 18), reader), kind
            function = lambda code, reader=reader: _refused(code, reader)  # noqa: E731
            function.__name__ = reader.__name__
        small, large = _best(function, LARGE[kind](1 << 16)), _best(function, LARGE[kind](1 << 18))
        assert large < 8 * max(small, 0.1), f"{kind} {function.__name__}: 64K took {small:.4f}s, 256K took {large:.4f}s"
    # The member facts are measured on their inputs (the masked source, the symbols) alone; a kind of REFUSED has no
    # symbols to measure (the recognizer refuses it, test_recognizer_is_linear)
    for function, prepare in ((member_references, lambda code: mask_source(code, "swift")),
                              (declared_members, swift_symbols))[:1 if kind in REFUSED else 2]:
        small, large = (_best(function, prepare(LARGE[kind](size))) for size in (1 << 16, 1 << 18))
        assert large < 8 * max(small, 0.1), f"{kind} {function.__name__}: 64K took {small:.4f}s, 256K took {large:.4f}s"


def test_a_300_kb_realistic_file_is_read_quickly():
    code = REALISTIC * (300_000 // len(REALISTIC))
    assert _best(swift_symbols, code) < 3.0


def test_open_blocks_take_memory_linear_in_their_depth():
    def peak(code):
        tracemalloc.start()
        swift_symbols(code)
        _, top = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        return top
    small, large = peak("func f() {" * 4000), peak("func f() {" * 16000)
    assert large < 8 * small


def test_if_nesting_takes_memory_linear_in_its_depth():
    """Every record under d nested #if stored its own copy of the d frames (602 MB at depth 4,000). The types stand
    side by side, never nested: types nested d deep make a type path of d segments, which is too heavy to walk past 255
    (the lead's ruling 5 of repair line R-E) and refused before any record is kept. Two shapes: d records under all d
    frames (the frames shared, not copied) and one record at each level (the frames a record keeps capped; M1 of the
    look of 2026-12-18)"""
    def peak(code):
        tracemalloc.start()
        swift_symbols(code)
        _, top = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        return top
    def side_by_side(depth):  # d records under all d frames: one stack, shared (the frame copy, RB-4)
        return "#if A\n" * depth + "struct S {}\n" * depth + "#endif\n" * depth

    def one_a_level(depth):  # one record at each level: the stack changes before every record (the 64-frame cap)
        return "#if A\nstruct S {}\n" * depth + "#endif\n" * depth
    for shape in (side_by_side, one_a_level):
        small, large = peak(shape(500)), peak(shape(2000))
        assert large < 8 * small, shape.__name__


def test_the_records_under_one_if_stack_share_one_tuple():
    """The frame copy fault (RB-4) in its other half: the records under one #if stack share one tuple of gates, made
    once per change of the stack, not one copy each (the look of 2026-12-18, its mutant s1)"""
    symbols = swift_symbols("#if A\n#if B\nstruct S {}\nstruct T {}\nfunc f() {}\n#endif\n#endif\n")
    records = list(symbols.types) + list(symbols.functions)
    assert len(records) == 3 and all(record.gates for record in records), records
    assert len({id(record.gates) for record in records}) == 1, [record.gates for record in records]
