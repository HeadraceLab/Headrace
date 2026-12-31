"""The GUIDE "Features" rows describe the Swift support the way the code behaves (split out of
tests/test_swift_docs.py, which keeps the GUIDE "Supported languages" part)."""
from headrace import Headrace
from headrace.checkers.base import is_test_path
from headrace.checkers.naming import NamingChecker
from headrace.checkers.coverage import SWIFT_TEST_NAMES, TestCoverageChecker
from headrace.core import SWIFT_FILE_OUTSIDE_SWIFT_PROJECT, SWIFT_MANIFEST_NOTE
from headrace.source_walk import should_skip_dir
from headrace.swift_symbols import (SWIFT_TEST_DIR_NAMES, SWIFT_TEST_DIR_SUFFIXES, SWIFT_TEST_STEM_SUFFIXES,
                                  is_swift_test_path)

from _swift_docs import README, CHANGELOG, OUTSIDE_NOTE, MANIFEST, _write, _unreleased, _names, _package
from test_swift_docs import _line, _feature_row


# ---------- GUIDE: Features ----------

def test_applies_to_cells_name_swift():
    for row in ("Layer dependencies", "Naming", "Duplicate detection", "Test-file check", "Forbidden patterns",
                "Circular dependencies", "Skipped checks"):
        assert _feature_row(row)[-1] == "Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R", row
    assert _feature_row("Size limits")[-1] == (
        "File length (lines): Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R; function length (lines): Python "
        "and R, and JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ with the `tree-sitter` extra; "
        "methods per class: Python, and JS/TS, Java, Kotlin, PHP, C#, Swift, and C++ with the `tree-sitter` extra (off by default: set `size.max_class_methods`; test code left out)"
        "; nesting depth: Python and R, and JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ with the `tree-sitter` extra")


def test_naming_row_gives_the_swift_defaults():
    defaults = NamingChecker.LANGUAGE_DEFAULTS["swift"]
    assert defaults == {"files": None, "classes": "PascalCase", "functions": "camelCase", "constants": "camelCase"}
    row = _feature_row("Naming")[1]
    assert ("for Swift, type names (classes, structs, enums, actors, protocols, and type aliases) in `PascalCase`, "
            "function, method, and local function names in `camelCase`, and constants (file-level and `static` "
            "`let`s, and enum cases) in `camelCase` by default, as the Swift API Design Guidelines have them, with "
            "file names checked only when configured, and a `// swiftlint:disable` comment for `identifier_name` or "
            "`type_name` or a `// swift-format-ignore` comment exempts a name") in row
    assert _names("class bad_t {}\nstruct S { func Bad() {}; static let Max = 1 }\nenum E { case Up }\nlet G_X = 1\n"
                  "actor bad_a {}\nprotocol bad_p {}\ntypealias bad_alias = Int\nextension bad_x {}\n"
                  "func outer() { func Inner() {} }\n") == [
        (1, "class name 'bad_t'"), (2, "function name 'Bad'"), (2, "constant name 'Max'"), (3, "constant name 'Up'"),
        (4, "constant name 'G_X'"), (5, "class name 'bad_a'"), (6, "class name 'bad_p'"),
        (7, "class name 'bad_alias'"), (9, "function name 'Inner'")]
    assert _names("class URLSession {}\nfunc parseURL() {}\nlet userID = 1\n", "Sources/App/lower_case_file.swift") == []
    # Wrong variants: Swift constants in UPPER_SNAKE_CASE, Swift methods in PascalCase
    assert "for Swift, type names (classes, structs, enums, actors, protocols, and type aliases) in `PascalCase`, " \
           "function, method, and local function names in `PascalCase`" not in row


def test_duplicate_row_gives_the_swift_rule():
    row = _feature_row("Duplicate detection")[1]
    assert ("In Swift, the check compares types (classes, structs, enums, actors, protocols, and type aliases) by "
            "name, case-sensitively, within one module, and across two modules where one sees the other when the "
            "type in the seen module is `open` or `public`, or `package` between targets of one manifest (a file of an implicit module, or of an "
            "Xcode target below a package, meets only the modules it imports), so `internal` types of "
            "different modules never clash; two declarations in exclusive `#if` branches (the branches of one "
            "directive, or `os(X)` against `!os(X)` or another `os(Y)`) are no duplicates; functions, extensions, "
            "nested types, `fileprivate` and `private` types, and generated files do not participate, the files of "
            "test targets and test paths are test files, and Swift has no common names.") in row
    # Wrong variant: Swift functions compared
    assert "In Swift, the check compares functions" not in row


def test_swift_duplicates_follow_the_feature_row(tmp_path):
    root = _write(tmp_path, {
        "Package.swift": ('// swift-tools-version:5.9\nimport PackageDescription\nlet package = Package(name: "P", '
                          'targets: [.target(name: "Core"), .target(name: "UI", dependencies: ["Core"]), '
                          '.target(name: "Other")])\n'),
        "Sources/Core/User.swift": "public struct User {}\nstruct Hidden {}\nfunc helper() {}\n",
        "Sources/UI/User.swift": "struct User {}\nstruct Hidden {}\nfunc helper() {}\n",
        "Sources/UI/Platform.swift": "#if os(iOS)\nstruct Screen {}\n#else\nstruct Screen {}\n#endif\n",
        "Sources/UI/Twice.swift": "struct Box {}\n",
        "Sources/UI/Twice2.swift": "struct Box {}\nextension Box {}\nprivate struct Local {}\n",
        "Sources/UI/Twice3.swift": "private struct Local {}\n",
        "Sources/Other/User.swift": "struct User {}\n"})
    guard = Headrace(str(root))

    def duplicates(path):
        return sorted(v.message for v in guard.check_file(path).violations if v.type == "duplication")
    assert duplicates("Sources/UI/User.swift") == [
        "class name 'User' is already defined in other files: Sources/Core/User.swift"]
    assert duplicates("Sources/UI/Platform.swift") == []
    assert duplicates("Sources/UI/Twice2.swift") == ["class name 'Box' is already defined in other files: "
                                                     "Sources/UI/Twice.swift"]
    assert duplicates("Sources/UI/Twice3.swift") == []
    assert duplicates("Sources/Other/User.swift") == []


def test_test_file_row_gives_the_swift_rule(tmp_path):
    row = _feature_row("Test-file check")[1]
    assert ("for Swift, the default test names are `<Stem>Tests.swift`, `<Stem>Test.swift`, `<Stem>Spec.swift`, and "
            "`<Stem>Specs.swift`, in any test location (below a directory named `Tests`, `Test`, `UITests`, `tests`, "
            "or `test`, or one whose name ends in `Tests`, `Test`, or `Specs`, or in a test target that depends on "
            "the file's module) or next to the source; a source named `Type+Category.swift`, or whose stem holds a "
            "`.`, is also tested by the test names of the part before the first `+` or `.` "
            "(`RequestTests.swift` for `Request+Validation.swift`); and a file that declares no `func` with a body "
            "(initializers and computed properties alone need no test), `main.swift`, a file that declares an `@main` "
            "type (`@UIApplicationMain` and `@NSApplicationMain` count as `@main`), the files of executable, plugin, "
            "and macro targets, the other files of a module without a manifest target that holds `main.swift` or an `@main` "
            "type, and the files of benchmark packages need no test") in row
    assert SWIFT_TEST_NAMES == ("{stem}Tests.swift", "{stem}Test.swift", "{stem}Spec.swift", "{stem}Specs.swift")
    assert SWIFT_TEST_DIR_NAMES == {"Tests", "Test", "UITests", "tests", "test"}
    assert SWIFT_TEST_DIR_SUFFIXES == ("Tests", "Test", "Specs")
    assert SWIFT_TEST_STEM_SUFFIXES == ("Tests", "Test", "Spec", "Specs")
    checker = TestCoverageChecker(tmp_path, "swift", {"enabled": True}, gitignore=None)
    assert {"RequestTests.swift", "Request+ValidationTests.swift", "RequestSpecs.swift"} <= \
        checker.expected_test_names("Request+Validation.swift")
    assert "CheckoutTests.swift" in checker.expected_test_names("Checkout.view.swift")
    for path in ("Tests/AppTests/A.swift", "UITests/A.swift", "AppUITests/A.swift", "FeatureSpecs/A.swift",
                 "Sources/App/OrderSpec.swift", "tests/a.swift"):
        assert is_test_path(path) and is_swift_test_path(path), path
    for path in ("TESTS/a.swift", "Testing/a.swift", "Sources/ArgumentParserTestHelpers/a.swift"):
        assert not is_test_path(path), path


def test_files_that_need_no_test_are_real(tmp_path):
    """D-18, A-1 and A-3 (Addendum 5): the kinds of files that need no test, the module of an `@main` file, and the
    two application attributes"""
    root = _write(tmp_path, {"Package.swift": MANIFEST,
                             "Sources/App/Order.swift": "struct Order { func total() -> Int { 1 } }\n",
                             "Sources/App/Proto.swift": "protocol P { func f() }\nenum E { case a }\ntypealias T = Int\n",
                             "Sources/App/View.swift": "struct V { var body: Int { 1 } }\n",
                             "Sources/App/Init.swift": "struct I { let a: Int\n init(a: Int) { self.a = a } }\n",
                             "Sources/Cli/Entry.swift": "@main struct Entry { static func main() {} }\n",
                             "Sources/Tool/main.swift": "func run() {}\nrun()\n",
                             "Sources/App/Model.pb.swift": "struct M { func f() {} }\n"})
    guard = Headrace(str(root))

    def untested(path):
        return [v.suggestion for v in guard.check_file(path).violations if v.type == "test_presence"]
    assert untested("Sources/App/Order.swift")
    for path in ("Sources/App/Proto.swift", "Sources/App/View.swift", "Sources/App/Init.swift", "Sources/Cli/Entry.swift",
                 "Sources/Tool/main.swift", "Sources/App/Model.pb.swift"):
        assert untested(path) == [], path
    app = Headrace(str(_write(tmp_path / "xcode", {
        "App.xcodeproj/project.pbxproj": "{}\n", "App/App.swift": "@main struct MyApp { static func main() {} }\n",
        "App/Views/Deep/Svc.swift": "struct Svc { func f() {} }\n", "Lib/Svc2.swift": "struct Svc2 { func f() {} }\n",
        "UI/AppDelegate.swift": "@UIApplicationMain\nclass AppDelegate: UIResponder { func application() {} }\n",
        "UI/Screens/Home.swift": "struct Home { func f() {} }\n"})), language="swift")
    for path, expected in (("App/Views/Deep/Svc.swift", False), ("Lib/Svc2.swift", True),
                           ("UI/AppDelegate.swift", False), ("UI/Screens/Home.swift", False)):
        assert bool([v for v in app.check_file(path).violations if v.type == "test_presence"]) is expected, path


def test_the_test_targets_and_program_targets_of_the_manifest(tmp_path):
    """The test of a file lies in a test target that depends on its module; an executable target needs no test, and
    the suggestion names the module's test directory"""
    root = _write(tmp_path, {
        "Package.swift": ('// swift-tools-version:5.9\nimport PackageDescription\nlet package = Package(name: "P", '
                          'targets: [.target(name: "App"), .executableTarget(name: "Tool"), '
                          '.testTarget(name: "Checks", dependencies: ["App"])])\n'),
        "Sources/App/Order.swift": "public struct Order { public func total() -> Int { 1 } }\n",
        "Sources/App/Basket.swift": "public struct Basket { public func total() -> Int { 1 } }\n",
        "Sources/Tool/Run.swift": "struct Run { func go() {} }\n",
        "Tests/Checks/Suite/OrderTests.swift": "import XCTest\n@testable import App\n"})
    guard = Headrace(str(root))

    def untested(path):
        return [v.suggestion for v in guard.check_file(path).violations if v.type == "test_presence"]
    assert untested("Sources/App/Order.swift") == []
    assert untested("Sources/Tool/Run.swift") == []
    assert untested("Sources/App/Basket.swift") == [
        "consider adding a test file (for example Tests/AppTests/BasketTests.swift), or name the project's test files in test_presence.patterns"]


def test_pattern_row_gives_the_swift_calls():
    row = _feature_row("Forbidden patterns")[1]
    assert ("in Swift a `Process` whose `launchPath` or `executableURL` is a shell (`/bin/sh`, `/bin/bash`, "
            "`/bin/zsh`, or `/usr/bin/env` running one of them) and whose `arguments` hold `-c`, "
            "`Process.launchedProcess` and `Process.run` with a shell and `-c`, and `system(` and `popen(` calls, "
            "bare or qualified by their module (`Glibc.system(`), `NSKeyedUnarchiver.unarchiveObject`, "
            "`unarchiveTopLevelObjectWithData`, and `NSKeyedUnarchiver(forReadingWith:)`, `dlopen(` and `dlsym(` "
            "calls, bare or qualified by their module, `NSExpression(format:)` with a "
            "format that is not a literal, `evaluateScript` of a `JSContext` the file creates and `evaluateJavaScript` and "
            "`callAsyncJavaScript` with text built from values, `NSAppleScript(source:)` with a source that is not a "
            "literal, and the `sqlite3_exec` and `sqlite3_prepare` calls whose statement is built from values, each "
            "reported in a file that imports a module that provides the call, directly or through the "
            "`@_exported import`s of its own module and of the own modules it imports;") in row


def test_layer_cycle_and_skipped_rows_describe_swift():
    layers = _feature_row("Layer dependencies")[1]
    assert ("and by module name on `.` segments in Swift, for example `Foundation` or `UIKit`, where the modules of "
            "the package manifests map each import, and each type name a file uses from its own module, to the files "
            "that declare the types") in layers
    cycles = _feature_row("Circular dependencies")[1]
    assert ("Swift file cycles include references within one module, so most files of a module usually form one "
            "cycle") in cycles
    skipped = _feature_row("Skipped checks")[1]
    assert f"a `.swift` file of a project whose language is not `swift` lists `{OUTSIDE_NOTE}`" in skipped
    assert f"a Swift package manifest lists \"{SWIFT_MANIFEST_NOTE}\" in a project of any language" in skipped
    assert SWIFT_MANIFEST_NOTE == "all checks (Package.swift is a Swift package manifest, not a source file)"
    assert OUTSIDE_NOTE == "all checks (the project language is <language>; set --language swift to check Swift files)"


def test_skipped_check_notes_are_real(tmp_path):
    swift = _write(tmp_path / "swift", {"Package.swift": MANIFEST, "Package@swift-5.9.swift": "let bad_x = 1\n",
                                        "Sources/App/A.swift": "struct A {}\n"})
    guard = Headrace(str(swift))
    assert guard.check_file("Package.swift").skipped_checks == [SWIFT_MANIFEST_NOTE]
    assert guard.check_file("Package@swift-5.9.swift").skipped_checks == [SWIFT_MANIFEST_NOTE]
    python = _write(tmp_path / "python", {"pyproject.toml": "\n", "ios/Package.swift": MANIFEST,
                                          "ios/A.swift": "struct a {}\n"})
    guard = Headrace(str(python), language="python")
    assert guard.check_file("ios/Package.swift").skipped_checks == [SWIFT_MANIFEST_NOTE]
    assert guard.check_file("ios/A.swift").skipped_checks == [
        SWIFT_FILE_OUTSIDE_SWIFT_PROJECT.format(language="python")]
    assert guard.check_file("ios/A.swift").violations == []


def test_directory_mode_and_language_variable_name_swift_files(tmp_path, capsys):
    # A-6 (Addendum 5): the manifests in directory mode and pre-commit
    assert ("in a C# project the `.cs` files, in a Swift project the `.swift` files (`check` lists the package "
            "manifests with their note alone, and `report` leaves them out),") in _line(
        README, "For a directory, `check` and `report` check")
    assert ("the pre-commit hook and the directory mode of `check` pick up `.swift` files and give the manifests their "
            "note and no violation") in _line(_unreleased("Added"), "- Swift support:")
    assert ("the `.cs` files when it is `csharp`, the `.swift` files when it is `swift`"
            in _line(README, "| `HEADRACE_LANGUAGE` |"))
    from unittest.mock import patch
    from headrace.cli import main
    root = _write(tmp_path, {"Package.swift": _package("App", '.target(name: "App")'), "Sources/A/A.swift": "struct A {}\n"})
    with patch("sys.argv", ["headrace", "check", str(root)]):
        assert main() == 0
    assert f"Skipped: {SWIFT_MANIFEST_NOTE}" in capsys.readouterr().out
    with patch("sys.argv", ["headrace", "report", str(root)]):
        main()
    assert "- **Files**: 1\n" in capsys.readouterr().out


def test_scan_scope_names_the_apple_platform_directories(tmp_path):
    scope = _line(README, "- **Scan scope**:")
    assert ("In projects of every language, a `Pods` directory next to a `Podfile` and a `Carthage` directory next "
            "to a `Cartfile` (the dependencies CocoaPods and Carthage install) are skipped at any depth, unless the "
            "directory holds such a file of its own, and so are `DerivedData` and `xcuserdata` (Xcode's build output "
            "and per-user state) and the documentation catalogs (`*.docc`) at any depth; in a Swift project, the "
            "contents of a `.playground` are scanned.") in scope
    # RR-10: a generated documentation site of a Swift package is left out with exemptions
    assert ("a generated site that keeps plain `.js` names, such as the `scripts/` directory of a Dokka site or the "
            "`docs/` directory that jazzy writes for a Swift package, is left out with an `exemptions` entry") in scope
    # R-1/D-6: the .docc rule is not a Swift rule
    for text in (README, CHANGELOG):
        assert "(`*.docc`) of a Swift project" not in text and "in a Swift project, the documentation catalogs" not in text
    _write(tmp_path, {"app/Podfile": "", "app/Pods/x.swift": "", "lib/Pods/y.swift": "", "app/Cartfile": "",
                      "app/Carthage/z.swift": "", "a/b/DerivedData/w.swift": "", "x/xcuserdata/v.swift": ""})
    assert should_skip_dir(str(tmp_path / "app"), "Pods", str(tmp_path), gitignore=None)
    assert not should_skip_dir(str(tmp_path / "lib"), "Pods", str(tmp_path), gitignore=None)
    assert should_skip_dir(str(tmp_path / "app"), "Carthage", str(tmp_path), gitignore=None)
    assert should_skip_dir(str(tmp_path / "a" / "b"), "DerivedData", str(tmp_path), gitignore=None)
    assert should_skip_dir(str(tmp_path / "x"), "xcuserdata", str(tmp_path), gitignore=None)
    # A python project skips them too
    root = _write(tmp_path / "py", {"pyproject.toml": "\n", "app/Podfile": "", "app/Pods/m.py": "x = 1\n",
                                    "DerivedData/n.py": "x = 1\n", "Guide.docc/o.py": "x = 1\n",
                                    "keep.py": "x = 1\n"})
    assert [entry["path"] for entry in Headrace(str(root)).project_map["files"]] == ["keep.py"]
