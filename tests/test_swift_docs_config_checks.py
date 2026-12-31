"""CONFIG.md describes the Swift load-failure note, duplicate detection, test-file check, observed rates, scan scope
and dangerous calls the way the code behaves (split out of tests/test_swift_docs.py, which keeps the GUIDE
"Supported languages" part)."""
from headrace import Headrace
from headrace.checkers.patterns import ForbiddenPatternChecker
from headrace.checkers.coverage import TestCoverageChecker

from _swift_docs import (OUTSIDE_NOTE, LOAD_FAILURE_NOTE, SHELL_SUGGESTION, UNARCHIVER_SUGGESTION, DLOPEN_SUGGESTION,
                         DYNAMIC_SUGGESTION, SQL_SUGGESTION, MANIFEST, _write, _unreleased, _config_section)
from test_swift_docs import _line, _limitations


def test_the_load_failure_sentence_is_real():
    from headrace.core import grammar_load_failed_note
    from headrace.tree_sitter_parser import GRAMMAR_VERSION_REASON
    assert grammar_load_failed_note("Swift", GRAMMAR_VERSION_REASON) == LOAD_FAILURE_NOTE


def test_config_duplicates_section_covers_swift():
    block = _config_section(5)
    assert ("Semantics: **functions with the same name appearing in different files** (for Java, Kotlin, Rust, PHP, "
            "and C#, types as well; for Swift, types alone).") in block
    bullet = _line(block, "- Swift: the check compares types")
    for phrase in ("the classes, structs, enums, actors, protocols, and type aliases that no other type holds, by "
                   "name, case-sensitively",
                   "Two files of one module that declare one name clash, and so do two files of different modules when "
                   "the module of the checked file sees the other module (section 2; a file of an implicit module, "
                   "or of an Xcode target below a package, meets only the modules it imports) and the other declaration is `open` or `public`, or `package` "
                   "with both modules targets of one manifest, so `internal` types of "
                   "different modules never clash.",
                   "the branches of one `#if` directive, `os(X)` against `!os(X)` (the `#else` of `#if os(X)` "
                   "included), and `os(X)` against a condition whose top-level `||` terms are each an `os(Y)` of "
                   "another platform or a `canImport` of a module that does not exist on `X` (`Darwin` on Windows "
                   "and Linux, `Glibc` and `Musl` on the Apple platforms, `WinSDK` outside Windows; a single `os(Y)` "
                   "is such a condition)",
                   "`!os(X)` against anything else, a condition against its textual negation (`canImport(X)` against "
                   "`!canImport(X)`), other `&&` conditions, `canImport()` against `canImport()`, and a declaration under a "
                   "condition against one under none are compared",
                   "A name declared twice in one file is not reported, since the message names the other files that "
                   "declare it",
                   "`skip_common_names` skips no Swift name, and `duplication.ignore` matches a Swift type name, "
                   "case-sensitively",
                   "A group of k files declaring one name costs k visibility tests per checked file, and the "
                   "extensions of one type in many files cost nothing."):
        assert phrase in bullet, phrase
    assert ("C# skips methods and nested and `partial` types, and Swift skips functions, extensions, and nested and "
            "file-scoped types, as described above") in block
    assert "for Swift: none, since functions are not compared |" in block
    assert "Function names (for Java, Kotlin, Rust, PHP, and C#, type names too; for Swift, type names alone)" in block
    assert "(Python, JS/TS, Go, Java and Kotlin, Rust, PHP, C#, or Swift)" in block


def test_swift_duplicate_fields_follow_the_documented_rule(tmp_path):
    root = _write(tmp_path, {"Package.swift": MANIFEST, "Sources/App/A.swift": (
        "public struct User {}\nstruct Inner {}\nfileprivate struct Local {}\nprivate class Hidden {}\n"
        "extension User {}\nstruct Outer { struct Nested {} }\nfunc helper() {}\n#if os(iOS)\nstruct Screen {}\n#endif\n")})
    entry = Headrace(str(root)).project_map["files"][0]
    assert entry["exported_functions"] == []
    assert ["User", "public"] in entry["exported_types"] and ["Inner", "internal"] in entry["exported_types"]
    assert "Nested" not in {name for name, _ in entry["exported_types"]}
    assert entry["gated_types"] == [["Screen", 9, [[8, 0, "os(iOS)"]]]]


def test_config_test_file_section_covers_swift(tmp_path):
    block = _config_section(6)
    assert ("`.swift` for Swift (the package manifests `Package.swift` and `Package@swift-*.swift` are no source "
            "files).") in block
    for phrase in ("a Swift file that declares no `func` with a body anywhere, in a type, in an extension, or at the "
                   "top level",
                   "`main.swift`, a file that declares a type with the `@main` attribute (or `@UIApplicationMain` or "
                   "`@NSApplicationMain`), the files of an `.executableTarget`, a `.plugin`, or a `.macro` target "
                   "(without a manifest target, the files of a module, as section 2 gives it, that holds `main.swift` or "
                   "an `@main` type)",
                   "and every file of a package whose directory or manifest name holds `Benchmarks`",
                   "A Swift file counts when it lies below a directory named `Tests`, `Test`, `UITests`, `tests`, or "
                   "`test`, or below one whose name ends in `Tests`, `Test`, or `Specs`",
                   "or when its stem ends in `Tests`, `Test`, `Spec`, or `Specs` (`OrderTests.swift`)",
                   "a file with `@Test` functions that lies in no test location is main code",
                   "  - Swift: `<Stem>Tests.swift`, `<Stem>Test.swift`, `<Stem>Spec.swift`, or `<Stem>Specs.swift`",
                   "`Sources/App/Services/OrderService.swift` is tested by `Tests/AppTests/OrderServiceTests.swift`",
                   "on open-source packages the check reported 42 of the 105 main files of swift-argument-parser, 17 "
                   "of 51 of Alamofire, 123 of 220 of vapor, and 117 of 328 of swift-nio",
                   "so a project names its own conventions with `patterns` or leaves files out with `exemptions` "
                   "(section 10)",
                   "For a Swift file of a target, it names `Tests/<Module>Tests/<Base>Tests.swift`",
                   "and for any other Swift file `Tests/<Base>Tests.swift`, where `<Base>` is the stem before its "
                   "first `+` or `.`, for example `Tests/RequestTests.swift` for `Request+Validation.swift`",
                   "`patterns` replaces the default test file names for Python, JS/TS, Go, Java, Kotlin, Rust, PHP, "
                   "C#, Swift, C++, and R source files"):
        assert phrase in block, phrase
    checker = TestCoverageChecker(tmp_path, "swift", {"enabled": True}, gitignore=None)
    assert checker.example_test_name("Request+Validation.swift") == "Tests/RequestTests.swift"
    root = _write(tmp_path / "p", {"Package.swift": MANIFEST, "Sources/App/Order.swift": "struct O { func f() {} }\n",
                                   "Benchmarks/Package.swift": MANIFEST,
                                   "Benchmarks/Sources/B/Bench.swift": "struct B { func f() {} }\n"})
    guard = Headrace(str(root))
    assert [v.type for v in guard.check_file("Sources/App/Order.swift").violations] == ["test_presence"]
    assert not [v for v in guard.check_file("Benchmarks/Sources/B/Bench.swift").violations
                if v.type == "test_presence"]


def test_the_observed_rates_are_stated_alike():
    """The rates of the test-file check on the candidate packages read the same everywhere (D-10: measured with the
    module model of 06c6119, measured again on c9af377 by the round-2 rework: swift-nio's `check` reports 118 files,
    117 `.swift` files of its 328 main files and one Python file, R2R-7)"""
    rates = ("42 of the 105 main files of swift-argument-parser, 17 of 51 of Alamofire, 123 of 220 of vapor, and 117 "
             "of 328 of swift-nio")
    for name, text in (("README", _limitations()), ("CONFIG", _config_section(6)),
                       ("CHANGELOG", _line(_unreleased("Added"), "- Swift test-file check:"))):
        assert rates in text, name


def test_config_scope_and_pattern_sections_cover_swift():
    scope = _config_section(10)
    assert ("the `*.csproj`, `*.sln`, `*.slnx`, and `Directory.Build.props` files; `Package.swift` and "
            "`Package@swift-*.swift`), whatever the scope,") in scope
    block = _config_section(11)
    assert "It covers Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R files" in block
    assert f"and a `.swift` file of a project whose language is not `swift` lists `{OUTSIDE_NOTE}`." in block
    assert "`csharp`, `swift`, `cpp`, `r`, or a list of them" in block and "`swift` covers `.swift` in a Swift project) |" in block
    assert ("the `.cs` files of a C# project, and the `.swift` files of a Swift project included;") in block
    for phrase in ("Swift calls are recognized with regular expressions on the source",
                   "each kind only in a file that imports a module that provides it",
                   "(so `Font.system(size:)` and `.system(...)` are no calls)",
                   "Text is built from values when it is a `+` concatenation with an operand that is not a string "
                   "literal, or a string literal with interpolation holes; a string literal alone, or literals joined "
                   "by `+`, is safe",
                   f"reported as `shell command`, with the suggestion \"{SHELL_SUGGESTION}\"",
                   f"reported as `NSKeyedUnarchiver.unarchiveObject`, with the suggestion \"{UNARCHIVER_SUGGESTION}\"",
                   "`NSKeyedUnarchiver(forReadingFrom:)` is not reported",
                   f"reported as `dlopen`, with the suggestion \"{DLOPEN_SUGGESTION}\"",
                   f"as `dynamic code`, with the suggestion \"{DYNAMIC_SUGGESTION}\"",
                   "`evaluateScript` with text built from values on a variable the file assigns a `JSContext(...)` to, "
                   "or on `JSContext()` itself (`JavaScriptCore`)",
                   "`NSAppleScript(source:)` with a source that is not a single string literal (`Foundation`, `AppKit`, "
                   "`UIKit`, or `Cocoa`)",
                   f"`sqlite3 with built text`, with the suggestion \"{SQL_SUGGESTION}\"",
                   "A Swift finding reads, for example, `forbidden pattern 'shell command': dangerous call`."):
        assert phrase in block, phrase


def test_config_swift_call_forms_follow_the_decided_patterns():
    """C-2, C-3, C-4, C-5, RR-9 (Addenda 5 and 6): the call forms, with the forms that are no calls and the
    `if case let` limitation"""
    block = _config_section(11)
    for phrase in ("each kind only in a file that imports a module that provides it (named below), directly or through "
                   "the `@_exported import`s of its own module and of the own modules it imports",
                   "`system(`, `popen(`, `dlopen(`, `dlsym(`, and the `sqlite3_` functions count as bare calls and as "
                   "calls qualified by a module that provides them (`Glibc.system(`, `Darwin.dlopen(`), with no other "
                   "`.` or identifier character before the name (so `Font.system(size:)` and `.system(...)` are no "
                   "calls), an enum `case` and every declaration head are no calls",
                   "a `Process` (made with `Process()` or `Process.init()`) whose `launchPath` or `executableURL` "
                   "(`URL(fileURLWithPath:)` or `URL(filePath:)`) is",
                   "set in one statement or on the same variable later in the same function, through optional chaining "
                   "(`task?.arguments`, `task!.arguments`) too and with the value on the line after the `=`"):
        assert phrase in block, phrase
    assert "(an `executableURL` counts when it is set through `URL(fileURLWithPath:)`)" not in block
    checker = ForbiddenPatternChecker({"dangerous_calls": True})

    def found(code):
        return [v.line for v in checker.check(code, "swift", file_path="Sources/A/a.swift")]
    shell = 'launchPath = "/bin/sh"; '
    for code in ('import Foundation\nclass C { var task: Process?\n func f(cmd: String) { task = Process(); task?.'
                 + shell + 'task?.arguments = ["-c", cmd] } }\n',
                 'import Foundation\nclass C { var task: Process?\n func f(cmd: String) { self.task = Process(); '
                 'self.task?.' + shell + 'self.task?.arguments = ["-c", cmd] } }\n',
                 'import Foundation\nfunc f(cmd: String) { var p: Process! = Process(); p!.' + shell
                 + 'p!.arguments = ["-c", cmd] }\n',
                 'import Foundation\nfunc f(cmd: String) { let p = Process.init(); p.' + shell
                 + 'p.arguments = ["-c", cmd] }\n',
                 'import Foundation\nfunc f(cmd: String) { let p = Process(); p.executableURL = URL(filePath: '
                 '"/bin/sh"); p.arguments = ["-c", cmd] }\n',
                 'import Foundation\nfunc f(cmd: String) { let p = Process()\n p.launchPath = "/bin/sh"\n '
                 'p.arguments =\n   ["-c", cmd] }\n',
                 'import Glibc\nlet r = Glibc.system("ls")\n', 'import Darwin\nlet h = Darwin.dlopen(path, 0)\n',
                 'import SQLite3\nlet r = SQLite3.sqlite3_exec(db, "x" + s, nil, nil, nil)\n',
                 'import Foundation\nfunc f(x: E) { if case let system(s) = x { print(s) } }\n'):
        assert found(code), code
    for code in ('import Foundation\nlet r = MyMod.system("ls")\n',
                 'import SQLite3\nimport Glibc\nlet r = Glibc.sqlite3_exec(db, "x" + s, nil, nil, nil)\n',
                 'import Foundation\nenum F { case a, system(Int) }\n',
                 'import Foundation\nenum F {\n  case a(Int),\n       system(Int)\n}\n',
                 'import Foundation\nindirect enum E { case popen(E) }\n',
                 'import Foundation\n@freestanding(expression) public macro system(_ x: String) -> Int = '
                 '#externalMacro(module: "M", type: "T")\n'):
        assert found(code) == [], code
    assert ("each only in a file whose imports bind it (an own module's `@_exported import` included)"
            in _line(_unreleased("Added"), "- Swift forbidden patterns:"))


def test_config_swift_dangerous_calls_are_real():
    checker = ForbiddenPatternChecker({"dangerous_calls": True})

    def found(code):
        return [(v.line, v.message, v.suggestion) for v in checker.check(code, "swift", file_path="Sources/A/a.swift")]
    shell = found('import Foundation\nfunc f(cmd: String) {\n    let p = Process()\n'
                  '    p.executableURL = URL(fileURLWithPath: "/bin/sh")\n    p.arguments = ["-c", cmd]\n}\n')
    assert [(m, s) for _, m, s in shell] == [("forbidden pattern 'shell command': dangerous call", SHELL_SUGGESTION)]
    assert found('import Foundation\nlet x = NSKeyedUnarchiver.unarchiveObject(with: data)\n')[0][2] == \
        UNARCHIVER_SUGGESTION
    assert found('import Foundation\nlet u = NSKeyedUnarchiver(forReadingFrom: data)\n') == []
    assert found('import Glibc\nlet h = dlopen(nil, RTLD_NOW)\n')[0][2] == DLOPEN_SUGGESTION
    assert found('import Foundation\nlet e = NSExpression(format: text)\n')[0][2] == DYNAMIC_SUGGESTION
    assert found('import SQLite3\nsqlite3_exec(db, "SELECT " + name, nil, nil, nil)\n')[0][2] == SQL_SUGGESTION
    assert found('import SQLite3\nsqlite3_exec(db, "SELECT 1", nil, nil, nil)\n') == []
    assert found('let y = system("ls")\n') == []
    assert found('import SwiftUI\nlet f = Font.system(size: 12)\n') == []
    # D-13: the receiver of evaluateScript is a JSContext the file creates; NSAppleScript binds like NSExpression
    script = found('import JavaScriptCore\nlet ctx = JSContext()\nfunc r(js: JSContext, s: String) {\n'
                   '  ctx.evaluateScript("a" + s)\n  js.evaluateScript("a" + s)\n  JSContext().evaluateScript("a" + s)\n}\n')
    assert [line for line, _, _ in script] == [4, 6]
    for module in ("Foundation", "AppKit", "UIKit", "Cocoa"):
        assert found(f'import {module}\nlet s = NSAppleScript(source: text)\n'), module
    assert found('import SwiftUI\nlet s = NSAppleScript(source: text)\n') == []
