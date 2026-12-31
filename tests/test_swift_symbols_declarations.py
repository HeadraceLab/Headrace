"""swift_symbols: types, enum cases and constants, imports, the #if stack and suppressions (split out of
tests/test_swift_symbols.py, whose docstring describes the recognizer)."""
import pytest

from headrace.swift_symbols import swift_symbols


# ---------- types ----------

def test_type_records():
    code = ("public final class A: Base, P where T: Q {}\nstruct B<T>: Codable {}\nenum C: String {}\n"
            "actor D {}\nprotocol E: AnyObject {}\nextension A.Inner: Equatable where T == Int {}\n"
            "typealias F = (Int) -> Void\nfileprivate struct G {}\nopen class H {}\npackage struct I {}\n"
            "extension Array where Element == Int {}\n")
    types = swift_symbols(code).types
    assert [(t.name, t.kind, t.line, t.access) for t in types] == [
        ("A", "class", 1, "public"), ("B", "struct", 2, "internal"), ("C", "enum", 3, "internal"),
        ("D", "actor", 4, "internal"), ("E", "protocol", 5, "internal"), ("A.Inner", "extension", 6, "internal"),
        ("F", "typealias", 7, "internal"), ("G", "struct", 8, "fileprivate"), ("H", "class", 9, "open"),
        ("I", "struct", 10, "package"), ("Array", "extension", 11, "internal")]
    assert types[0].inherits == ("Base", "P") and types[5].extended == "A.Inner"
    assert types[0].modifiers == ("public", "final")


def test_private_set_is_no_access_level_of_the_declaration():
    code = "public struct S {\n  public private(set) static let x = 1\n}\n"
    assert swift_symbols(code).constants[0].access == "public"


def test_nested_types_and_extension_members():
    code = ("struct Outer {\n  enum Kind { case a }\n  struct Inner {\n    func m() {}\n  }\n}\n"
            "extension Outer {\n  func e() {}\n  struct InExt {}\n}\n")
    symbols = swift_symbols(code)
    assert [(t.name, t.container, t.nested) for t in symbols.types] == [
        ("Outer", "", False), ("Kind", "Outer", True), ("Inner", "Outer", True), ("Outer", "", False),
        ("InExt", "Outer", True)]
    assert [(f.base, f.container, f.container_kind) for f in symbols.functions] == [
        ("m", "Outer.Inner", "struct"), ("e", "Outer", "extension")]


def test_attributes_and_modifiers_on_functions():
    code = ("@available(iOS 15, *)\n@MainActor @objc(doIt:)\npublic static func doIt(_ x: Int) {}\n"
            "@Test(\"name\") func check() {}\n@_cdecl(\"c_name\") func cName() {}\n"
            "nonisolated(unsafe) static let shared = 1\n@main struct App {}\n")
    symbols = swift_symbols(code)
    assert symbols.functions[0].attributes == ("available", "MainActor", "objc")
    assert symbols.functions[0].modifiers == ("public", "static") and symbols.functions[0].access == "public"
    assert symbols.functions[0].line == 3
    assert symbols.functions[1].test and symbols.functions[1].attributes == ("Test",)
    assert symbols.functions[2].attributes == ("_cdecl",)
    assert symbols.types[0].attributes == ("main",)


def test_xctest_methods_are_tests():
    code = ("final class ATests: XCTestCase {\n  func testA() {}\n  func testWith(_ x: Int) {}\n  func helper() {}\n}\n"
            "class BTests: BaseTestCase {\n  func testB() throws {}\n}\nclass Plain {\n  func testC() {}\n}\n")
    assert [(f.base, f.test) for f in swift_symbols(code).functions] == [
        ("testA", True), ("testWith", False), ("helper", False), ("testB", True), ("testC", False)]


def test_an_attribute_run_is_bounded_and_read_once():
    code = "@a " * 70 + "func f() {}\n"
    assert [f.base for f in swift_symbols(code).functions] == []
    code = "@a " * 60 + "func f() {}\n"
    assert [f.base for f in swift_symbols(code).functions] == ["f"]


# ---------- enum cases and constants ----------

def test_enum_cases_are_constants():
    """Mutant: a recognizer that records switch cases fails the second enum's method"""
    code = ("enum Direction: Int {\n  case north = 1, south\n  indirect case tree(Direction, left: Int)\n"
            "  @available(*, deprecated) case old\n  case `default`\n"
            "  func f() {\n    switch self {\n    case .north: break\n    case let .tree(d, _): break\n"
            "    default: break\n    }\n  }\n}\n"
            "struct Box {\n  enum Inner { case one,\n    two }\n}\n")
    constants = swift_symbols(code).constants
    assert [(c.name, c.kind, c.container, c.line) for c in constants] == [
        ("north", "case", "Direction", 2), ("south", "case", "Direction", 2), ("tree", "case", "Direction", 3),
        ("old", "case", "Direction", 4), ("default", "case", "Direction", 5), ("one", "case", "Box.Inner", 15),
        ("two", "case", "Box.Inner", 16)]


def test_global_and_static_lets_are_constants():
    code = ("let maxCount = 10\nvar notConstant = 1\npublic let API_KEY = \"x\"\nstruct S {\n"
            "  static let shared = S()\n  let instance = 1\n  static var v = 2\n  func f() {\n    let local = 1\n  }\n}\n"
            "extension S {\n  public static let other = 3\n}\n#if DEBUG\nlet debugFlag = true\n#endif\n")
    assert [(c.name, c.kind, c.container, c.access) for c in swift_symbols(code).constants] == [
        ("maxCount", "let", "", "internal"), ("API_KEY", "let", "", "public"), ("shared", "static", "S", "internal"),
        ("other", "static", "S", "public"), ("debugFlag", "let", "", "internal")]


# ---------- imports ----------

def test_imports_with_their_prefixes():
    code = ("import Foundation\n@testable import App\n@_exported import NIOCore\nimport struct M.T\n"
            "import func Darwin.free\nimport let WinSDK.INFINITE\n@_spi(X) import Y\n@preconcurrency import Z\n"
            "@_implementationOnly import W\npublic import V\nimport WinSDK.GetStdHandle\n"
            "#if canImport(UIKit)\nimport UIKit\n#endif\nfunc f() {\n  let `import` = 1\n}\n")
    imports = swift_symbols(code).imports
    assert [i.path for i in imports] == [
        "Foundation", "testable:App", "exported:NIOCore", "struct:M.T", "func:Darwin.free", "let:WinSDK.INFINITE",
        "Y", "Z", "W", "V", "WinSDK.GetStdHandle", "UIKit"]
    assert [i.module for i in imports][3:5] == ["M", "Darwin"] and imports[10].module == "WinSDK"
    assert [i.kind for i in imports][:4] == ["module", "testable", "exported", "struct"]
    assert imports[11].can_import and not imports[0].can_import
    assert imports[11].gates == ((12, 0, "canImport(UIKit)"),)


def test_an_import_is_a_file_level_directive_only():
    code = "func f() {\n  import Foundation\n}\nstruct S { let x = 1 }\n"
    assert swift_symbols(code).imports == []


# ---------- the #if stack ----------

def test_declarations_record_their_if_stack():
    code = ("#if os(iOS)\nstruct A {}\n#elseif os(macOS)\nstruct A {}\n#else\nstruct A {}\n#endif\n"
            "#if canImport(UIKit)\n#if   DEBUG \nfunc f() {}\n#endif\n#else\nfunc f() {}\n#endif\nstruct B {}\n#endif\n")
    symbols = swift_symbols(code)
    assert [t.gates for t in symbols.types] == [
        ((1, 0, "os(iOS)"),), ((1, 1, "os(macOS)"),), ((1, 2, "!(os(iOS)) && !(os(macOS))"),), ()]  # C-6
    assert [f.gates for f in symbols.functions] == [
        ((8, 0, "canImport(UIKit)"), (9, 0, "DEBUG")), ((8, 1, "else"),)]


def test_an_else_after_a_mixed_elseif_chain_negates_every_earlier_condition():
    """R2B-5 (Addendum 7, C-6): after an #elseif the #else records !(<each earlier condition>) joined by &&, whatever
    the conditions (swift-nio's NIOLock.swift); an #else right after an #if that is no single os(X) stays else
    (mutant: the negations only when every earlier condition is a single os(X))"""
    code = ("#if os(Windows)\nstruct L {}\n#elseif os(FreeBSD) || os(OpenBSD)\nstruct L {}\n#else\nstruct L {}\n#endif\n"
            "#if DEBUG\nstruct M {}\n#elseif TEST\nstruct M {}\n#else\nstruct M {}\n#endif\n"
            "#if DEBUG\nstruct N {}\n#else\nstruct N {}\n#endif\n")
    assert [t.gates[-1][2] for t in swift_symbols(code).types] == [
        "os(Windows)", "os(FreeBSD) || os(OpenBSD)", "!(os(Windows)) && !(os(FreeBSD) || os(OpenBSD))",
        "DEBUG", "TEST", "!(DEBUG) && !(TEST)", "DEBUG", "else"]


def test_whitespace_next_to_parentheses_and_negations_is_collapsed():
    """#if os( Linux ) and #if canImport (Darwin) read as os(Linux) and canImport(Darwin) (A-10); the spaces around
    && and || stay"""
    code = ("#if os( Linux )\nstruct A {}\n#else\nstruct A {}\n#endif\n#if canImport (Darwin)\nimport Darwin\n#endif\n"
            "#if ! ( os(iOS) )  &&  DEBUG\nfunc f() {}\n#endif\n")
    symbols = swift_symbols(code)
    assert [t.gates for t in symbols.types] == [((1, 0, "os(Linux)"),), ((1, 1, "!(os(Linux))"),)]
    assert symbols.imports[0].can_import and symbols.imports[0].gates == ((6, 0, "canImport(Darwin)"),)
    assert symbols.functions[0].gates == ((9, 0, "!(os(iOS)) && DEBUG"),)


def test_an_attribute_under_has_attribute_and_the_head_after_endif():
    code = "#if hasAttribute(retroactive)\n@retroactive\n#endif\nextension A: P {}\nfunc f() {}\n"
    symbols = swift_symbols(code)
    assert [(t.name, t.line, t.gates) for t in symbols.types] == [("A", 4, ())]
    assert [f.line for f in symbols.functions] == [5]


def test_the_if_stack_is_capped_at_64_frames():
    """A record under more than 64 nested #if carries the outermost 64 frames and the truncation marker; the deeper
    #if, #elseif, #else and #endif are still counted, so the 64th #endif closes the right frame"""
    from headrace.swift_symbols import GATES_TRUNCATED, MAX_IF_DEPTH
    assert MAX_IF_DEPTH == 64
    code = ("".join(f"#if C{depth}\n" for depth in range(70)) + "func deep() {}\n#else\nfunc other() {}\n"
            + "#endif\n" * 6 + "func at64() {}\n#elseif D\nfunc elsewhere() {}\n" + "#endif\n" * 64
            + "func outside() {}\n")
    functions = {f.base: f.gates for f in swift_symbols(code).functions}
    assert len(functions["deep"]) == 65 and functions["deep"][-1] == GATES_TRUNCATED
    assert functions["deep"][:64] == tuple((depth + 1, 0, f"C{depth}") for depth in range(64))
    assert functions["other"] == functions["deep"]
    assert functions["at64"] == functions["deep"][:64]
    assert functions["elsewhere"][-1] == (64, 1, "D") and len(functions["elsewhere"]) == 64
    assert functions["outside"] == ()


def test_records_under_one_if_stack_share_it():
    code = "#if os(iOS)\nstruct A {}\nstruct B {}\nfunc f() {}\n#endif\n"
    symbols = swift_symbols(code)
    assert symbols.types[0].gates is symbols.types[1].gates is symbols.functions[0].gates


def test_unbalanced_branches_desync_to_the_end_of_the_file():
    code = "#if os(Linux)\nextension A {\n#else\nextension A: P {\n#endif\n  func f() {}\n}\nfunc g() {}\n"
    symbols = swift_symbols(code)
    assert [f.base for f in symbols.functions] == ["f", "g"]
    assert symbols.functions[1].kind != "func" or symbols.functions[1].container != ""


# ---------- suppressions ----------

def test_swiftlint_disable_and_enable():
    code = ("// swiftlint:disable identifier_name\nfunc bad_one() {}\n// swiftlint:enable identifier_name\n"
            "func bad_two() {}\n// swiftlint:disable:next identifier_name\nfunc bad_three() {}\n"
            "func bad_four() {} // swiftlint:disable:this identifier_name\n"
            "// swiftlint:disable identifier_name,type_name\nfunc bad_five() {}\n"
            "// swiftlint:disable:previous identifier_name\n// swiftlint:disable type_name\nstruct bad_type {}\n"
            "func bad_six() {}\n// swiftlint:disable all\nfunc bad_seven() {}\nstruct bad_type2 {}\n")
    symbols = swift_symbols(code)
    assert [(f.base, f.allowed) for f in symbols.functions] == [
        ("bad_one", True), ("bad_two", False), ("bad_three", True), ("bad_four", True), ("bad_five", False),
        ("bad_six", False), ("bad_seven", True)]
    assert [(t.name, t.allowed) for t in symbols.types] == [("bad_type", True), ("bad_type2", True)]


def test_a_declaration_on_the_enable_line_is_not_covered():
    """R2B-10 (S14, RB-7): a swiftlint:disable region ends on the line before its swiftlint:enable, so a declaration
    written on the enable line itself is not covered (mutant: the region ends on the enable line)"""
    code = ("// swiftlint:disable identifier_name\nlet A_b = 1\nlet C_d = 2 // swiftlint:enable identifier_name\n"
            "let E_f = 3\n")
    assert [(c.name, c.allowed) for c in swift_symbols(code).constants] == [("A_b", True), ("C_d", False),
                                                                           ("E_f", False)]


@pytest.mark.parametrize("code", [
    "struct S {\n  // swiftlint:disable:next identifier_name\n  var id: Int\n\n  func Bad_A() {}\n}\n",
    "struct S {\n  func f() {\n    // swiftlint:disable:next identifier_name\n    let x = 1\n  }\n  static let Bad_K = 1\n}\n",
    "// swiftlint:disable:next type_name\nprivate var Foo_x = 1\nstruct bad_t {}\n",
    "// swiftlint:disable:next identifier_name\n@objc\nfunc Bad_A() {}\n",
    "func Bad_A() {} // swiftlint:disable:next identifier_name\n",
])
def test_swiftlint_disable_next_covers_only_the_next_code_line(code):
    """:next exempts only a declaration whose name is on the first non-blank code line after the comment (A-2): not
    a declaration further down after a variable, nor one whose name follows an attribute line, nor the comment's own
    line"""
    symbols = swift_symbols(code)
    assert not any(record.allowed for record in symbols.types + symbols.functions + symbols.constants)


def test_swiftlint_disable_next_skips_blank_and_comment_lines():
    code = ("// swiftlint:disable:next identifier_name\n\n// a comment\n/* another */\nfunc Bad_A() {}\n"
            "// swiftlint:disable:next identifier_name\n@objc func Bad_B() {}\nfunc Bad_C() {}\n")
    assert [(f.base, f.allowed) for f in swift_symbols(code).functions] == [
        ("Bad_A", True), ("Bad_B", True), ("Bad_C", False)]


def test_swiftlint_whitespace_separated_ids_and_other_rules():
    code = ("// swiftlint:disable line_length type_name\nstruct bad_t {}\nfunc bad_f() {}\n"
            "// swiftlint:disable:next line_length\nfunc bad_g() {}\n")
    symbols = swift_symbols(code)
    assert symbols.types[0].allowed and [f.allowed for f in symbols.functions] == [False, False]


def test_swift_format_ignore():
    code = ("// swift-format-ignore\nstruct bad_s {\n  func bad_m() {}\n}\nfunc bad_after() {}\n"
            "// swift-format-ignore: AlwaysUseLowerCamelCase\nfunc bad_x() {}\n"
            "// swift-format-ignore: NeverForceUnwrap\nfunc bad_y() {}\n"
            "// swift-format-ignore: NeverForceUnwrap, AlwaysUseLowerCamelCase\nlet BAD_Z = 1\n"
            "// swift-format-ignore\nvar notRecorded = 1\nfunc bad_w() {}\n")
    symbols = swift_symbols(code)
    assert symbols.types[0].allowed
    assert [(f.base, f.allowed) for f in symbols.functions] == [
        ("bad_m", True), ("bad_after", False), ("bad_x", True), ("bad_y", False), ("bad_w", False)]
    assert symbols.constants[0].allowed


def test_swift_format_ignore_file():
    assert all(f.allowed for f in swift_symbols("// swift-format-ignore-file\nfunc bad_a() {}\n").functions)
    code = "// swift-format-ignore-file: NeverForceUnwrap\nfunc bad_a() {}\n"
    assert not any(f.allowed for f in swift_symbols(code).functions)
    code = "// swift-format-ignore-file: AlwaysUseLowerCamelCase\nfunc bad_a() {}\n"
    assert all(f.allowed for f in swift_symbols(code).functions)
