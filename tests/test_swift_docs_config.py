"""CONFIG.md describes the Swift layers, forbidden packages, own code, naming rules, generated files and function
length the way the code behaves (split out of tests/test_swift_docs.py, which keeps the GUIDE "Supported languages"
part)."""
from headrace import Headrace
from headrace.checkers.naming import NamingChecker
from headrace.swift_symbols import is_generated_swift

from _swift_docs import (README, CONFIG, API, INSTALL_NOTE, UNREADABLE_NOTE, MANIFEST, _section, _cells, _write,
                         _unreleased, _config_section, _names)
from test_swift_docs import _line


# ---------- CONFIG.md ----------

def test_config_layers_section_covers_swift():
    block = _config_section(2)
    assert "The layer dependency check applies to Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R files." in block
    bullet = _line(block, "   - Swift `import` declarations name a module")
    for phrase in ("resolve through the modules of the project's package manifests",
                   "Each `.swift` file belongs to the target of the nearest `Package.swift` on the way up to the "
                   "project root whose directory holds it",
                   "(`.target`, `.executableTarget`, `.testTarget`, `.macro`, `.plugin`, `.systemLibrary`, and "
                   "`.binaryTarget`), each in its `path` (a `path` leading outside the project root counts as absent), "
                   "or else in `<name>` under the first of `Sources`, `Source`, "
                   "`src`, and `srcs` that exists (`Tests` first for a test target, `Plugins` for a plugin)",
                   "a manifest from which no target can be read gives each directory under the first of `Sources`, "
                   "`Source`, `src`, and `srcs` that exists a target and each directory under `Tests` a test target",
                   "A file that no target holds belongs to an implicit module",
                   "each top-level directory that holds `.swift` files is a module named after it that sees every "
                   "other one, the files directly in the root form one module",
                   "a file of a non-test target never resolves into test code",
                   "while `import var` and `import let` point to no file",
                   "so the files of one module need no import of each other",
                   "An extension does not count as declaring its type for the files that use it, a `private` or "
                   "`fileprivate` type draws no other file to it, and within a module lower-case names give no edge.",
                   # Follow-up items 12 and 16
                   "Through an import of a target, `import M`, `@testable import M`, and `@_exported import M` also "
                   "point to the files of `M`, and of the modules `M` re-exports, that declare an `open`, `public`, or "
                   "`package` free function the importing file calls bare (`name(`, not after a `.`; a `package` one "
                   "when both modules are targets of one manifest), when exactly one of the modules the importing file "
                   "sees declares a free function of that name",
                   "Calls of extension members (`.name(`) and implicit members (`.fast`) are recorded in the scan "
                   "entries and point to no file, so an import used only through them is judged as before, by the "
                   "layer of the first of the module's files."):
        assert phrase in bullet, phrase
    assert ("for Swift files, it is the import as written, without `@_spi(...)`, `@preconcurrency`, and access-level "
            "modifiers (`import Repositories`, `@testable import Repositories`, "
            "`import struct Repositories.UserRepository`), or, for a type the file uses from its own module, the "
            "module and the type (`App.UserRepository`), reported on the line of its first use.") in block
    assert "dependency from the 'views' layer on the 'repositories' layer is forbidden (import Repositories)" in block
    assert "the seventh from a C# file, and the eighth from a Swift file." in block


def test_config_swift_dependency_message_is_real(tmp_path):
    root = _write(tmp_path, {
        "Package.swift": ('// swift-tools-version:5.9\nimport PackageDescription\nlet package = Package(name: "P", '
                          'targets: [.target(name: "Repositories", path: "src/repositories"), .target(name: "Views", '
                          'dependencies: ["Repositories"], path: "src/views")])\n'),
        ".headrace/rules.yaml": ("layers:\n  - name: views\n    pattern: \"src/views/**\"\n    forbidden_dependencies: "
                               "[repositories]\n  - name: repositories\n    pattern: \"src/repositories/**\"\n"
                               "test_presence:\n  enabled: false\n"),
        "src/repositories/UserRepository.swift": "public struct UserRepository { public init() {} }\n",
        "src/views/Home.swift": "import Repositories\n\nstruct Home { let repo = UserRepository() }\n",
        "src/views/Spi.swift": "@_spi(Internal) public import Repositories\n\nstruct Spi { let r = UserRepository() }\n"})
    guard = Headrace(str(root))
    for path in ("src/views/Home.swift", "src/views/Spi.swift"):
        messages = [(v.line, v.message) for v in guard.check_file(path).violations if v.type == "dependency"]
        assert messages == [(1, "dependency from the 'views' layer on the 'repositories' layer is forbidden "
                                "(import Repositories)")], path


def test_config_forbidden_packages_cover_swift():
    block = _config_section(2)
    assert "applies to every Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R file" in block
    bullet = _line(block, "- Swift: the entry is a module name")
    for phrase in ("matched on `.` segments", "`UIKit` matches `import UIKit`",
                   "`Foundation` matches `import Foundation` and `import struct Foundation.Date`, not "
                   "`FoundationEssentials` or `FoundationNetworking`, which are listed on their own",
                   "`Darwin` matches `import Darwin.C`",
                   "and the message shows the import in the form compared: a `@testable` or `@_exported` import as "
                   "its module (`imported as 'UIKit'` for `@testable import UIKit`), and a declaration import with its "
                   "kind (`imported as 'struct:Foundation.Date'`)",
                   "a target that holds no `.swift` file counts as external"):
        assert phrase in bullet, phrase
    assert "layer 'views' must not import the package 'UIKit' (imported as 'UIKit')" in block
    assert "no file may import the package 'Foundation' (imported as 'struct:Foundation.Date')" in block
    assert ("and the ninth and the tenth come from a Swift file, whose `import UIKit` the `views` layer forbids and "
            "whose `import struct Foundation.Date` the top-level `Foundation` entry forbids.") in block


def test_config_own_code_paragraph_covers_swift(tmp_path):
    """D-12 with B-3 and R2D-8: the own rule of Swift and its disk index in the paragraph of every language, and the
    rule of a folder module of a repository without a `Package.swift`"""
    own = _line(_config_section(2), "The check covers imports that resolve outside the project")
    assert ("; in Swift, an import counts as the project's own when its module (the first segment) is a target of a "
            "scanned package that holds `.swift` files, or a folder module (a top-level directory of a repository "
            "without a `Package.swift`, or an application folder below an Xcode project) that declares a `public` or "
            "`open` type the importing file uses (with `@testable import`, an `internal` type as well), and every "
            "other import, the "
            "system modules, `Darwin.C`, and the packages the manifests depend on included, is checked.") in own
    assert ("; in Swift, `Headrace` reads the project's `Package.swift` files and `.swift` files from disk, so an import "
            "is the project's own by the rules above without a scan)") in own
    from headrace.checkers.dependency import DISK_INDEX_FAMILIES
    assert "swift" in DISK_INDEX_FAMILIES
    bullet = _line(_config_section(2), "- Swift: the entry is a module name")
    assert ("a target of a scanned package, or a folder module (a top-level directory of a repository without a "
            "`Package.swift`, or an application folder below an Xcode project) that declares a `public` or `open` "
            "type the importing file uses (with `@testable import`, an `internal` type as well), is the project's "
            "own") in bullet
    item = _line(README, "- **Recognition of dependencies between files**:")
    assert ("A target of a scanned package, or a folder module (a top-level directory of a repository without a "
            "`Package.swift`, or an application folder below an Xcode project) that declares a `public` or `open` "
            "type the importing file uses (with `@testable import`, an `internal` type as well), is the project's own "
            "module") in item
    rules = "forbidden_packages: [Network]\ntest_presence:\n  enabled: false\n"
    for access, imported, reported in (("", "import", True), ("public ", "import", False), ("", "@testable import", False)):
        root = _write(tmp_path / f"{access}{imported}".replace(" ", "_"), {
            "App.xcodeproj/project.pbxproj": "{}\n", ".headrace/rules.yaml": rules,
            "Network/APIClient.swift": f"{access}final class APIClient {{}}\n",
            "App/Home.swift": f"{imported} Network\nlet client = APIClient()\n"})
        found = [v for v in Headrace(str(root), language="swift").check_file("App/Home.swift").violations
                 if v.type == "dependency"]
        assert bool(found) is reported, (access, imported)


def test_config_forbidden_packages_match_swift_modules(tmp_path):
    root = _write(tmp_path, {
        "Package.swift": MANIFEST,
        ".headrace/rules.yaml": ("forbidden_packages: [Foundation]\nlayers:\n  - name: views\n    pattern: "
                               "\"Sources/**\"\n    forbidden_packages: [UIKit]\ntest_presence:\n  enabled: false\n"),
        "Sources/App/Home.swift": ("import UIKit\nimport struct Foundation.Date\nimport FoundationEssentials\n\n"
                                   "struct Home {}\n"),
        "Sources/App/Test.swift": "@testable import UIKit\n@_exported import Foundation\n\nstruct Test {}\n"})
    guard = Headrace(str(root))
    messages = sorted(v.message for v in guard.check_file("Sources/App/Home.swift").violations
                      if v.type == "dependency")
    assert messages == ["layer 'views' must not import the package 'UIKit' (imported as 'UIKit')",
                        "no file may import the package 'Foundation' (imported as 'struct:Foundation.Date')"]
    # D-4: the compared form, not the import as written
    messages = sorted(v.message for v in guard.check_file("Sources/App/Test.swift").violations
                      if v.type == "dependency")
    assert messages == ["layer 'views' must not import the package 'UIKit' (imported as 'UIKit')",
                        "no file may import the package 'Foundation' (imported as 'Foundation')"]


SWIFT_NAMING_PHRASES = (
                   "an extension bears the name of the type it extends and is not checked",
                   "by their base name (`parse` for `parse(_:into:)`), reported as `function name '...'`",
                   "reported as `constant name '...'` (an enum case by its own name)",
                   "Initializers, deinitializers, subscripts, and operator functions bear no name of their own and "
                   "are not checked, and neither are variables, parameters, generic parameters, and associated types.",
                   "Acronyms written in capitals inside a name are accepted (`URLSession`, `userID`, `parseURL`)",
                   "an `@Test` function, and a method whose name starts with `test`, that takes no parameters, in a "
                   "type that inherits from a name ending in `TestCase`",
                   "`@_cdecl` and `@_silgen_name` functions, which carry a native name, and a type whose name ends in "
                   "`_Previews` and that inherits from `PreviewProvider`",
                   "so a test-support target in `Sources` is checked as main code",
                   "In test code, the path rule exempts the functions, and the type names and constant names are "
                   "checked as those of main code are.",
                   "A file that mirrors the names of a system library (the shim files of a networking package, such "
                   "as `Sources/NIOPosix/System.swift` in swift-nio) is left out with an `exemptions` entry (section "
                   "10), and single names are accepted with `naming.ignore` patterns, for example "
                   "`ignore: [\"atomic_*\", \"nio_*\"]`; an enum case is matched by its own name (`GET`, not "
                   "`HTTPMethod.GET`).",
                   "names starting with `__` or `_$` are not checked",
                   "`// swiftlint:disable:next` exempts a declaration whose name is on the first non-blank code line "
                   "after the comment (as in SwiftLint, an attribute alone on that line leaves the declaration below "
                   "it checked)",
                   "a list joined with commas, and another rule id, exempt nothing",
                   "`.swiftlint.yml` is not read.")


def test_config_naming_section_gives_the_swift_rules():
    block = _config_section(3)
    assert "The naming check applies to Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R files." in block
    header = _cells(_line(block, "| Item | Python projects |"))
    assert header[-1] == "Swift projects"
    rows = {_cells(line)[0]: _cells(line) for line in block.splitlines()
            if line.startswith("| `") and len(_cells(line)) == len(header)}
    assert rows["`files`"][-1] == "Not checked (checked only when configured)"
    assert rows["`classes`"][-1] == "`PascalCase`"
    assert rows["`functions`"][-1] == "`camelCase` (functions, methods, and local functions)"
    assert rows["`constants`"][-1] == "`camelCase` (file-level and `static` `let`s, and enum cases)"
    bullet = _line(block, "- Swift names are taken from the source")
    for phrase in SWIFT_NAMING_PHRASES:
        assert phrase in bullet, phrase
    assert _names("func Bad() {}\nclass bad {}\nlet Bad_C = 1\n", "Tests/AppTests/ATests.swift") == [
        (2, "class name 'bad'"), (3, "constant name 'Bad_C'")]
    assert _names("func Bad() {}\n", "Sources/ArgumentParserTestHelpers/A.swift") == [(1, "function name 'Bad'")]
    assert _names("class X: XCTestCase { func test_Bad() {} }\nstruct Y { @Test func Bad_t() {} }\n"
                  "@_cdecl(\"x\") func Bad_c() {}\nstruct bad_Previews: PreviewProvider {}\nstruct x_Previews {}\n"
                  "struct S { init() {}; subscript(i: Int) -> Int { 0 }; static func == (a: S, b: S) -> Bool { true } }\n"
                  "func _hidden() {}\nfunc __Odd() {}\nfunc `default`() {}\n") == [(5, "class name 'x_Previews'")]
    assert _names("// swiftlint:disable identifier_name type_name\nfunc Bad() {}\nclass bad {}\n") == []
    # A-2 and RR-11 (Addenda 5 and 6): the next-code-line rule and the `_$` exemption
    assert _names("// swiftlint:disable:next identifier_name\n\nfunc Bad_x() {}\n") == []
    assert _names("class C {\n// swiftlint:disable:next identifier_name\n@objc\nfunc Bad_x() {}\n}\n") == [
        (4, "function name 'Bad_x'")]
    assert _names("func _$tag() {}\nlet _$Reg = 1\nstruct _$Hidden {}\n") == []
    assert _names("let a$B_c = 1\n") == [(1, "constant name 'a$B_c'")]
    assert _names("// swiftlint:disable identifier_name,type_name\nfunc Bad() {}\n") == [(2, "function name 'Bad'")]
    ignored = NamingChecker({"ignore": ["atomic_*", "nio_*"]}, "swift").check(
        "let atomic_flag = 1\nfunc nio_close() {}\nenum HTTPMethod { case GET }\n", "Sources/A/a.swift")
    assert [v.message.split(" does not")[0] for v in ignored] == ["constant name 'GET'"]
    assert NamingChecker({"ignore": ["GET"]}, "swift").check("enum HTTPMethod { case GET }\n", "Sources/A/a.swift") == []
    assert NamingChecker({"ignore": ["HTTPMethod.*"]}, "swift").check("enum HTTPMethod { case GET }\n",
                                                                       "Sources/A/a.swift")
    # RR-4: the documents give no pattern that hides every underscore or capitalized name
    for text in (README, CONFIG):
        assert '"*_*"' not in text and '"[A-Z][A-Z]*"' not in text
    violations = NamingChecker({}, "swift").check("enum E { case Up }\n", "Sources/A/a.swift")
    assert violations[0].suggestion == "use camelCase naming for constants (global and static let) and enum cases"


def test_config_describes_generated_swift_files(tmp_path):
    """A-4 (Addendum 5): the case-insensitive markers count within the first 5 lines, the capitals and `@generated`
    within 20, and `Generated by` with that case at the start of a comment's text (TDD-11)"""
    block = _section(CONFIG, "### Generated Swift files")
    assert "A Swift file is generated when a comment within its first 5 lines holds `DO NOT EDIT`" in block
    assert ("or a comment within its first 20 lines holds them in capitals (`DO NOT EDIT`, `AUTO-GENERATED`, "
            "`AUTOGENERATED`, `AUTOMATICALLY GENERATED`) or holds `@generated` as written") in block
    bullet = _line(_section(README, "## What Headrace checks"), "- **Swift**:")
    assert ("comment, in any case in its first 5 lines and in capitals, or `@generated` as written, in its first 20, "
            "or a comment starting with `Generated by` or `Generated using SwiftGen` in its first 20 lines") in bullet
    assert ("comment, in any case within its first 5 lines and in capitals, or `@generated` as written, within its "
            "first 20, or a comment starting with `Generated by` or `Generated using SwiftGen` (after `//`, `///`, "
            "`/*`, or a block comment's leading `*`) within its first 20 lines") in _line(
        _unreleased("Added"), "- Generated Swift files:")
    assert ("`automatically generated` comment (in any case in its first 5 lines, in capitals or `@generated` as "
            "written in its first 20) or one starting with `Generated by` or `Generated using SwiftGen` in its first 20 "
            "lines") in _section(API, "### CheckResult")
    for phrase in ("holds `DO NOT EDIT`, `@generated`, `auto-generated`, `autogenerated`, or `automatically "
                   "generated` (in any case, so `THIS FILE IS AUTO-GENERATED` counts)",
                   "or a comment within its first 20 lines starts with `Generated by` or `Generated using SwiftGen` (as "
                   "written, at the start of the comment's text, in a `//`, `///`, or `/* ... */` comment or a ` * ` "
                   "continuation line)",
                   "or when its name ends in `.generated.swift`, `+Generated.swift`, `.pb.swift`, or `.grpc.swift` (in "
                   "any case",
                   "Text in strings is no marker.",
                   "\"naming (generated file)\", \"file length (generated file)\", \"function length (generated "
                   "file)\", and \"test file check (generated file)\"",
                   "a generated Swift file takes no part in duplicate detection (section 5)",
                   "a `Model.pb.swift` without a header is generated in the scan and in a single-file check alike"):
        assert phrase in block, phrase
    root = _write(tmp_path, {"Package.swift": MANIFEST, "Sources/App/Model.pb.swift": "struct bad_name {}\n",
                             "Sources/App/Gen.swift": "// Code auto-generated. DO NOT EDIT.\nstruct bad_name {}\n"})
    guard = Headrace(str(root))
    for path in ("Sources/App/Model.pb.swift", "Sources/App/Gen.swift"):
        result = guard.check_file(path)
        assert [v for v in result.violations if v.type in ("naming", "test_presence")] == [], path
        assert {"naming (generated file)", "test file check (generated file)"} <= set(result.skipped_checks), path
    assert guard.check_naming("// @generated\nstruct bad_name {}\n", "Sources/App/X.swift") == []
    for code, generated in (("\n" * 2 + "// please do not edit lightly\n", True),
                            ("\n" * 5 + "// please do not edit lightly\n", False),
                            ("\n" * 14 + "// DO NOT EDIT\n", True), ("\n" * 14 + "// @generated\n", True),
                            ("\n" * 14 + "// auto-generated\n", False), ("/// Generated by Foo\n", True),
                            ("/*\n * Generated by Foo\n */\n", True), ("// generated by hand\nstruct A {}\n", False),
                            ("// Text Generated by Foo\n", False), ('let s = "DO NOT EDIT"\n', False)):
        assert is_generated_swift(code) is generated, code


def test_config_size_section_gives_the_swift_function_length_rules():
    block = _config_section(4)
    for phrase in ("functions at every level (free functions, methods, the members of extensions, and local "
                   "functions), initializers, deinitializers, and subscripts, from the line of their name (of the "
                   "`init`, `deinit`, or `subscript` keyword) to the closing brace of the body, attributes excluded",
                   "computed properties, accessors, and closures are no functions, a closure counting toward the "
                   "function that holds it, and operator functions and protocol requirements are not measured",
                   f"`{INSTALL_NOTE}`", f"\"{UNREADABLE_NOTE}\"",
                   "`function length for <Language> (the tree-sitter extra is installed, but its <Language> grammar "
                   "could not be loaded: <reason>)` with `Swift` as the language and \"tree-sitter 0.25 or newer is "
                   "required\", or the error the loader gave, as the reason;",
                   "Every Swift function is a leaf as well: a closure counts toward the function that holds it, and a "
                   "local function is measured on its own and counts toward the function that holds it.",
                   "for Swift with tree-sitter installed, so do the functions the Swift rules recognize, every one of "
                   "them a leaf."):
        assert phrase in block, phrase


def test_config_swift_skip_sentences_are_real():
    from headrace.core import FUNCTION_LENGTH_LABELS, FUNCTION_LENGTH_SKIPS
    assert FUNCTION_LENGTH_LABELS["swift"] == "Swift"
    assert INSTALL_NOTE in FUNCTION_LENGTH_SKIPS["Swift"].values()
