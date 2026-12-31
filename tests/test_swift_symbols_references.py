"""swift_symbols: referenced names, test paths, duplicates and generated files, the shapes the real repositories
hold, and member references and declarations (split out of tests/test_swift_symbols.py, whose docstring describes
the recognizer)."""
import pytest

from headrace.swift_symbols import (MAX_REFERENCED_NAMES, is_generated_swift, is_swift_test_path, parse_swift_source,
                                  qualified_references, reference_lines, referenced_names, swift_symbols,
                                  takes_part_in_duplicates)


# ---------- referenced names ----------

def test_referenced_names():
    code = ("import Foundation\n#if canImport(UIKit)\nimport UIKit\n#endif\n"
            "struct User: Codable {\n  let kind: User.Kind\n  let date: Foundation.Date\n  @Published var x = Self.make()\n"
            "  func f() -> Order { .shared; Cache.shared; let k = \\User.name; let j = \\.name; return Order(\"\\(Item.a)\") }\n"
            "}\nextension Account {}\n#selector(Foo.bar)\n")
    names = referenced_names(code)
    assert names == ["Account", "Cache", "Codable", "Foo", "Foundation", "Item", "Order"]
    assert "Published" not in names and "Self" not in names and "UIKit" not in names
    assert qualified_references(code) == [["Foundation", "Date"], ["User", "Kind"]]


def test_referenced_names_leave_out_the_files_own_types_but_keep_extended_ones():
    code = "struct A {}\nextension B { func f() -> A { A() } }\nlet c: C = C()\n"
    assert referenced_names(code) == ["B", "C"]


def test_referenced_names_leave_out_the_files_own_cases_constants_and_generic_parameters():
    """A-8: an upper-case enum case, constant or generic parameter of the file is no reference to a type"""
    code = "extension Foo { func bar() -> Baz { Baz() } }\nstruct Q {}\nenum E { case A }\n"
    assert referenced_names(code) == ["Baz", "Foo"]
    code = ("let AF = Session()\nstruct S {\n  static let Shared = S()\n}\n"
            "func f<Value, Content: View>(_ v: Value, c: Collection<Item>) -> Content { fatalError() }\n"
            "struct Box<Element, let Count: Int> { let e: Element }\nclass C<T>: Base<T> {}\n")
    assert referenced_names(code) == ["Base", "Collection", "Int", "Item", "Session", "View"]
    assert referenced_names("let a: Array<Element> = []\n") == ["Array", "Element"]


def test_a_generic_parameter_name_is_left_out_only_within_its_declaration():
    """R2B-1 = R2R-1 = R2R-2 (Addendum 7, A-8 as amended): a generic parameter name is no reference only within the
    declaration that introduces it, its signature and its body, never in the rest of the file; the <...> of an
    extension head are generic arguments, so they stay references (mutants: names collected from extension heads;
    the names left out file-wide)"""
    code = "extension Array<Item> {}\nextension Dictionary<String, Order> {}\nlet x: Result<Order, Error>\n"
    assert referenced_names(code) == ["Array", "Dictionary", "Error", "Item", "Order", "Result", "String"]
    # TCA GameCore.swift: Three is used as a type and as the extension's argument
    code = ("struct Game {\n  var board: Three<Three<Player?>> = .empty\n}\n"
            "extension Three<Three<Player?>> {\n  static let empty = Self()\n}\n")
    assert referenced_names(code) == ["Player", "Three"]
    assert swift_symbols(code).generic_names == ()
    # Alamofire Session.swift: the module's typealias Parameters, and a generic parameter of that name elsewhere
    code = ("func request(parameters: Parameters?) {}\n"
            "func encode<Parameters: Encodable>(_ p: Parameters) -> Parameters where Parameters: Sendable {\n"
            "  let copy: Parameters = p\n  return copy\n}\n")
    assert referenced_names(code) == ["Encodable", "Parameters", "Sendable"]
    # Alamofire RequestInterceptorTests.swift: the module's class Interceptor and a generic class parameter
    code = ("let interceptor = Interceptor(adapters: [])\n"
            "final class InspectorInterceptor<Interceptor: RequestInterceptor>: RequestInterceptor {\n"
            "  let wrapped: Interceptor\n  func adapt() -> Interceptor { wrapped }\n}\n")
    assert referenced_names(code) == ["Interceptor", "RequestInterceptor"]
    # Within the declaration, nested ones included, the names stay out; after it they are references again
    code = ("func f<T>(_ t: T) -> T where T: P {\n  func g<U>(_ u: U) -> (T, U) { (t, u) }\n  return t\n}\n"
            "struct S<V> {\n  func h() -> V { fatalError() }\n}\nlet t: T\nlet v: V\nlet u: U\n")
    assert referenced_names(code) == ["P", "T", "U", "V"]
    # A requirement without a body ends at the end of its signature; init and subscript heads introduce names too
    code = ("protocol Q {\n  func f<W>(_ w: W) -> W\n}\nlet w: W\n"
            "struct R {\n  init<X>(_ x: X) { let y: X = x }\n  subscript<Y>(_ y: Y) -> Y { y }\n}\nlet z: X\n")
    assert referenced_names(code) == ["W", "X"]
    assert swift_symbols(code).generic_names == ("W", "X", "Y")


def test_referenced_names_leave_out_macros_attributes_and_type():
    """TDD-10: a freestanding macro (#Preview, #Stringify) or an attached one is no reference; nor is a bare Type"""
    assert referenced_names("#Preview { ContentView() }\n") == ["ContentView"]
    assert referenced_names("let x = #Stringify(a + b)\n@Observable final class M {}\n") == []
    assert referenced_names("let t = Type.self\n") == []


def test_the_scan_and_the_single_file_reading_agree_on_the_own_names():
    """The scan passes the file's symbols, the dependency check its declared types: both leave out the same names"""
    from headrace.source_masking import mask_source
    from headrace.swift_symbols import references
    code = "enum E { case A }\nlet K = A.b\nfunc f<T>(_ t: T) -> Q { Q() }\nstruct Q {}\nlet u = U()\n"
    masked = mask_source(code, "swift")
    symbols = swift_symbols(code, masked)
    assert references(code, masked, symbols=symbols) == references(code) == references(code, masked, {"Q", "E"})
    assert references(code)[0] == ["U"]


def test_referenced_names_above_the_cap_are_none():
    code = "\n".join(f"let v{i} = T{i}.x" for i in range(MAX_REFERENCED_NAMES + 1))
    assert referenced_names(code) is None and qualified_references(code) is None


def test_reference_lines():
    from headrace.source_masking import mask_source
    code = "import A\nlet x = 1\nlet y: B = B()\nlet z: C = c\nlet w: B\n"
    assert reference_lines(mask_source(code, "swift"), ["B", "C", "D"]) == {"B": 3, "C": 4}


def test_a_bodiless_requirement_keeps_its_generic_scope_to_the_end_of_its_signature():
    """R3-3 (follow-up item 15): a requirement without a body introduces its generic parameter up to the end of its
    signature, its where clause included (mutant G5: the scope ends at the keyword)"""
    code = "protocol P { func decode<T: Decodable>(_ t: T.Type) -> T where T: Sendable }\n"
    assert referenced_names(code) == ["Decodable", "Sendable"]


def test_reference_lines_skip_uses_within_a_generic_scope():
    """R3-4 (follow-up item 15): a use of a name within a declaration that introduces it as a generic parameter is no
    reference, so its line is the first use outside such a declaration; the symbols are read when not given
    (mutant: the scopes ignored, line 1)"""
    from headrace.source_masking import mask_source
    code = ("func encode<Parameters: Encodable>(_ p: Parameters) -> Parameters { p }\n"
            "let x: Parameters? = nil\n")
    masked = mask_source(code, "swift")
    assert reference_lines(masked, ["Parameters", "Encodable"], swift_symbols(code, masked)) == {
        "Parameters": 2, "Encodable": 1}
    assert reference_lines(masked, ["Parameters"]) == {"Parameters": 2}
    assert reference_lines(mask_source("func f<T>(_ t: T) {}\n", "swift"), ["T"]) == {}


# ---------- test paths, duplicates, generated files ----------

@pytest.mark.parametrize("path,expected", [
    ("Tests/AppTests/FooTests.swift", True), ("AppTests/Foo.swift", True), ("AppUITests/Foo.swift", True),
    ("Sources/App/FooTests.swift", True), ("Sources/App/FooSpec.swift", True), ("Sources/App/FooSpecs.swift", True),
    ("Sources/App/FooTest.swift", True), ("test/a.swift", True), ("tests/a.swift", True), ("Test/a.swift", True),
    ("Sources/App/Latest.swift", False), ("Sources/ArgumentParserTestHelpers/A.swift", False),
    ("Sources/App/Foo.swift", False), ("TESTS/a.swift", False), ("Sources/AppSpecs/a.swift", True),
    ("IntegrationTests/x/a.swift", True), ("Sources/App/Contest.swift", False),
])
def test_the_swift_test_path_rule(path, expected):
    """Case-sensitive (O-15): a directory named Tests, Test, UITests, tests or test, a directory ending in Tests,
    Test or Specs, or a stem ending in Tests, Test, Spec or Specs"""
    assert is_swift_test_path(path) is expected


def test_takes_part_in_duplicates():
    code = "struct A {}\nextension A {}\nstruct B { struct C {} }\nfunc f() {}\nlet k = 1\ntypealias T = Int\n"
    symbols = swift_symbols(code)
    taking = [t.name for t in symbols.types if takes_part_in_duplicates(t, False, "Sources/M/a.swift")]
    assert taking == ["A", "B", "T"]
    assert not any(takes_part_in_duplicates(t, True, "Sources/M/a.swift") for t in symbols.types)
    assert not any(takes_part_in_duplicates(t, False, "Tests/MTests/a.swift") for t in symbols.types)
    assert not any(takes_part_in_duplicates(f, False, "a.swift") for f in symbols.functions)
    assert not any(takes_part_in_duplicates(c, False, "a.swift") for c in symbols.constants)


@pytest.mark.parametrize("code,path,expected", [
    ("// DO NOT EDIT\nfunc a() {}\n", "a.swift", True),
    ("// do not edit\n", "a.swift", True),
    ("//\n// THIS FILE IS AUTO-GENERATED BY A SCRIPT\n", "a.swift", True),
    ("// @generated\n", "a.swift", True),
    ("/* autogenerated */\n", "a.swift", True),
    ("// This file was automatically generated and should not be edited.\n", "a.swift", True),
    ("// Generated by Sourcery\n", "a.swift", True),
    ("/*\n Generated by the protocol buffer compiler\n*/\n", "a.swift", True),
    ("// Generated using SwiftGen\n", "a.swift", True),
    ("// generated using: ./scripts/gen.sh\n", "a.swift", False),
    ("// Code Generated by hand\n", "a.swift", False),
    ("// This was Generated by a tool\n", "a.swift", False),
    ("// Generated using Sourcery\n", "a.swift", False),
    ("let s = \"DO NOT EDIT\"\n", "a.swift", False),
    ("\n" * 20 + "// DO NOT EDIT\n", "a.swift", False),
    ("func a() {}\n", "Sources/A/Strings.generated.swift", True),
    ("func a() {}\n", "Sources/A/Foo+Generated.swift", True),
    ("func a() {}\n", "Sources/A/msg.pb.swift", True),
    ("func a() {}\n", "Sources/A/svc.GRPC.swift", True),
    ("func a() {}\n", "Sources/A/Generated.swift", False),
])
def test_generated_files(code, path, expected):
    """Addendum 3: DO NOT EDIT, @generated, auto-generated, autogenerated and automatically generated in any case (in
    the first 5 lines);
    Generated by and Generated using SwiftGen case-sensitively at the start of a comment's text; the name rules in
    any case"""
    assert is_generated_swift(code, path) is expected


LICENSE = "//===---===//\n//\n// This source file is part of a project\n//\n// Licensed under Apache 2.0\n//\n//===---===//\n"


@pytest.mark.parametrize("code,expected", [
    # A-4: the any-case markers only within the first 5 lines, so prose further down is no marker
    ("// a\n" * 5 + "// Please do not edit the config below, it is read by CI\n", False),
    ("// a\n" * 5 + "// TODO: replace the auto-generated default with a real value\nfunc a() {}\n", False),
    ("// a\n" * 4 + "// do not edit\n", True),
    # written in capitals (or @generated as written) they hold within the first 20 lines: swift-nio's header shape
    (LICENSE + "\n/// NOTE: THIS FILE IS AUTO-GENERATED BY dev/generate-bytebuffer-multi-int.sh\n", True),
    (LICENSE + "// DO NOT EDIT\n", True),
    (LICENSE + "// @generated by a tool\n", True),
    (LICENSE + "// Do Not Edit\n", False),
    # Generated by / Generated using SwiftGen at the start of a comment's text: //, ///, /* */ and * lines
    ("/*\n * Generated by protoc\n */\n", True),
    ("/// Generated by Sourcery\n", True),
    ("/** Generated by Sourcery */\n", True),
    ("// x\n" * 19 + "// Generated by Sourcery\n", True),
    ("// x\n" * 20 + "// Generated by Sourcery\n", False),
    ("/*\n * The value is computed. Generated by hand\n */\n", False),
    ("// * Generated by protoc\n", False),
    # R2B-2 = TDD-11: Generated by is matched as written, so the lower-case prose of a hand-written file is no marker
    ("// generated by hand\nstruct A {}\n", False),
    ("/*\n * generated using swiftgen\n */\n", False),
    ("// GENERATED BY a tool\n", False),
])
def test_generated_markers_by_position(code, expected):
    assert is_generated_swift(code, "a.swift") is expected


def test_parse_swift_source_names_only():
    code = "import Foundation\nstruct A { func f() {} }\nextension A { func g() {} }\ntypealias T = Int\n"
    assert parse_swift_source(code) == (["f", "g"], ["A", "T"], ["Foundation"])


# ---------- shapes the real repositories hold (the tree-sitter comparison) ----------

REAL_SHAPES = {
    # vapor Base64.swift: a failable generic initializer, ?< read as one operator token
    "failable-generic-init": ("extension Array {\n  public init?<C>(decoding bytes: C) where C: Collection {\n"
                              "    return nil\n  }\n}\n", [("init", 2)]),
    # argument-parser: the name of a function on the line after func, throws on its own line
    "name-on-next-line": ("struct T {\n  @Test\n  func\n    longName()\n    throws\n  {\n  }\n}\n", [("longName", 4)]),
    # argument-parser: where on a line of its own before the body
    "where-alone": ("extension L\nwhere\n  Self: A & B,\n  RawValue: A\n{\n  public init?(argument: String) {}\n}\n",
                    [("init", 6)]),
    # argument-parser: an inheritance name continued on the next line with a leading .
    "dotted-continuation": ("extension A.B: Swift\n    .ExpressibleByIntegerLiteral\n{\n  init(x: Int) {}\n}\n",
                            [("init", 4)]),
    # composable-architecture: an extension of a sugared array type
    "sugared-extension": ("extension [Case] {\n  init(members: Int) {}\n}\nextension [K: V] {\n  init(x: Int) {}\n}\n",
                          [("init", 2), ("init", 5)]),
}


@pytest.mark.parametrize("shape", sorted(REAL_SHAPES))
def test_shapes_of_the_real_repositories(shape):
    """Mutant: each shape lost its initializer or function before the fix (found by the tree-sitter comparison)"""
    code, expected = REAL_SHAPES[shape]
    assert [(f.base, f.line) for f in swift_symbols(code).functions if f.has_body] == expected


def test_a_sugared_extension_names_array_or_dictionary():
    types = swift_symbols("extension [Case] {}\nextension [K: V] {}\n").types
    assert [(t.name, t.kind) for t in types] == [("Array", "extension"), ("Dictionary", "extension")]


# ---------- member references and declarations (follow-up items 12 and 16) ----------

def _members(code):
    from headrace.source_masking import mask_source
    from headrace.swift_symbols import member_references
    return member_references(mask_source(code, "swift"))


def test_member_and_function_calls_are_the_lower_case_names_a_file_calls():
    """Item 12 as tightened: member_calls holds the names starting with a lower-case letter or _ written as a member
    call (.name( after a ., spaces allowed before the parenthesis), function_calls those written as a bare call
    (name( after no ., a func declaration's name left out), outside comments, strings, import directives and #if
    lines, keywords left out; a property access (a.count), a trailing closure (list.map { }), an argument label
    (count: 3) and an upper-case call (String(...)) are neither (mutants: the parenthesis not required; bare and
    member calls not told apart; a declaration counted as a call)"""
    code = ("import Core\n#if canImport(UIKit)\nimport UIKit\n#endif\n"
            "// commented()\nlet s = \"quoted()\"\n"
            "func run(_ y: Int) -> Int {\n  let x = 3.doubled()\n  let z = a.count\n"
            "  return Core.helper(x) + _private + Value.make () + free(1) + .merge(a) + list.map { $0 }\n}\n"
            "let t = String(repeating: x, count: 3)\nif ok(t) { _private_call() }\n")
    members, functions, _ = _members(code)
    assert members == ["doubled", "helper", "make", "merge"]
    assert functions == ["_private_call", "free", "ok"]


def test_implicit_members_are_the_names_written_after_a_leading_dot():
    """Item 16: a name after a . that follows no expression (an implicit member: after ( [ , : = { ;, an operator
    set off by a space, return, case, in, try or await, or at the start of the file) is an implicit member; a member
    chain (a.b, f().b, a?.b, x[0].b, a line that starts with .b after an expression) is not (mutants: every ""
    qualifier counted; a member chain counted)"""
    code = ("let a: Mode = .fast\nf(.slow, mode: .idle)\nlet b = [.north, .south]\n"
            "switch m { case .up: return .down\ndefault: break }\nlet c = x ?? .none\n"
            "let d = y?.chained\nlet e = g().called\nlet h = z[0].indexed\nlet i = value\n  .continued()\n"
            "let j = Mode.qualified\nlet k = cond ? .yes : .no\n")
    _, _, implicit = _members(code)
    assert implicit == ["down", "fast", "idle", "no", "none", "north", "slow", "south", "up", "yes"]


def test_member_references_above_the_bound_are_none():
    from headrace.swift_symbols import MAX_REFERENCED_NAMES
    code = "\n".join(f"let v{i} = .c{i}" for i in range(MAX_REFERENCED_NAMES + 1)) + "\n"
    assert _members(code) == ([], [], None)


def test_declared_members_are_the_extension_members_functions_methods_and_enum_cases():
    """Items 12 and 16 as tightened: every member of an extension as [name, access, "extension"] (a member without an
    access level of a public extension takes the extension's), every free function as [name, access, "func"], every
    method of a type as [name, access, "method"], and every enum case as [Enum.case, access, "case"], the access of a
    case the lowest of its enum's and of the enclosing types the file declares; inits, subscripts, operators and
    properties are left out (mutants: methods left out; the extension's access not taken; nested access not
    lowered)"""
    from headrace.swift_symbols import declared_members
    code = ("public enum Outer {\n  enum Inner { case a, b }\n  public enum Pub { case c }\n}\n"
            "enum Hidden {\n  public enum Deep { case h }\n}\n"
            "enum Plain { case d }\npublic enum Mode { case fast, slow }\n"
            "extension Int {\n  public func doubled() -> Int { self * 2 }\n  public static func make() -> Int { 0 }\n"
            "  func hidden() {}\n  package func shared() {}\n}\n"
            "public func helper() {}\nfunc internalHelper() {}\npackage func packaged() {}\n"
            "public struct S {\n  public func method() {}\n}\n"
            "extension S {\n  public init(x: Int) {}\n  public var v: Int { 1 }\n"
            "  public subscript(i: Int) -> Int { i }\n  public static func + (a: S, b: S) -> S { a }\n}\n"
            "public extension String {\n  func up() -> String { self }\n  private func down() {}\n}\n")
    assert declared_members(swift_symbols(code)) == [
        ["Outer.Inner.a", "internal", "case"], ["Outer.Inner.b", "internal", "case"], ["Outer.Pub.c", "public", "case"],
        ["Hidden.Deep.h", "internal", "case"], ["Plain.d", "internal", "case"], ["Mode.fast", "public", "case"],
        ["Mode.slow", "public", "case"], ["doubled", "public", "extension"], ["make", "public", "extension"],
        ["hidden", "internal", "extension"], ["shared", "package", "extension"], ["helper", "public", "func"],
        ["internalHelper", "internal", "func"], ["packaged", "package", "func"], ["method", "public", "method"],
        ["up", "public", "extension"], ["down", "private", "extension"]]
