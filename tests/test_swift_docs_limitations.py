"""The GUIDE "Known limitations" items on Swift recognition, the manifest reader and the implicit modules hold
(split out of tests/test_swift_docs.py, which keeps the GUIDE "Supported languages" part)."""
import re

import pytest

from headrace import Headrace
from headrace.swift_symbols import is_generated_swift, swift_symbols

from _swift_docs import README, API, MANIFEST, _section, _write, _unreleased, _config_section, _names, _duplicates
from test_swift_docs import _line, _limitations


# ---------- GUIDE: Known limitations and layout ----------

LIMITATIONS = (
    "A bare regex literal (`/.../`) is recognized by the SE-0354 heuristic: a `/` opens one where the character "
    "before it is no identifier character, digit, `)`, `]`, or `}` (at the start of a line, after an operator, a comma, a colon, or an opening bracket, or after "
    "`return`, `case`, `try`, `await`, or `in`), when no space or tab follows it, and when a `/` that no space or tab precedes closes it on "
    "the same line; any other `/` is read as division.",
    "A line break inside the interpolation hole of a single-line string is masked with the string, and an "
    "unterminated `#/` regex literal masks the rest of the file.",
    "A pair of `#if` branches whose braces do not balance leaves the rest of the file inside the block it opens.",
    "`#if` blocks nested more than 64 deep are not followed: their conditions are not recorded, and a declaration inside "
    "them is never compared by name for duplicates; the result names the file with the line of the first `#if` past the "
    "limit, and so does the result of another file that declares the same name within the limit, where the limit alone kept "
    "the two from being compared.",
    "`macro`, `associatedtype`, `precedencegroup`, and `operator` declarations are not recorded.",
    "Variables, parameters, generic parameters, and associated types are not checked for naming.",
    "A `let` that declares several names records only the first, and one with a tuple pattern (`let (a, b) = ...`) "
    "records none.",
    "A declaration with more than 64 attributes on the line of its keyword is not recorded.",
    "`.swiftlint.yml` and `.swift-format` configuration files are not read.",
    "`Package.swift` is read literally: every `#if` branch counts, except that a top-level binding written in several "
    "`#if` branches is read from the first branch, and `let` helpers, loops, string concatenation, and `traits` are "
    "not evaluated, so a target whose name is not a string literal is not recorded.",
    "A target bound in a top-level `let` or `var` is read where `targets:` or an appending statement names it "
    "(`targets: [core]`, or `targets: all` for a bound array), and a `dependencies:` value that names a top-level "
    "array binding is read as that array (`dependencies: deps`); a binding to another binding or to a call of a "
    "helper, and an expression such as `deps + [\"Core\"]`, is not read.",
    "A target call whose parentheses do not close is not recorded (the targets before it are).",
    "Brackets nested more than 256 deep end the reading of the manifest there.",
    "A `path` that leads outside the project root is read as absent, so the target takes its default directory.",
    "The `Package@swift-*.swift` variants are read with `Package.swift`, and a target declared in any of them counts, "
    "the first declaration of a name winning (`Package.swift` first, then the variants from the newest Swift version "
    "down).",
    "A target without a `path` whose directory under `Sources` (or `Tests`) does not exist owns `Sources` (or "
    "`Tests`) itself when it is the only source target (or the only test target) of the manifest, plugins and binary "
    "targets not counted, and that directory holds `.swift` files directly.",
    ('`project.pbxproj` is read for the targets of each `*.xcodeproj` on the way from a `.swift` file '
     "up to the project root: the Swift files of a target's Sources phases and of its Xcode 16 "
     'synchronized folders, with their membership exceptions (files removed from the owning target, or '
     "added to another target), form one module named after the target's literal `PRODUCT_MODULE_NAME` "
     'or `PRODUCT_NAME` setting, else after the target (characters other than letters, digits, and `_` '
     'replaced by `_`), and also after the folder that holds all of its files (an import of that folder '
     "name counts as the project's own only when it reaches one of the target's types); unit-test and "
     'UI-testing bundles are test modules; a file that several targets hold (through a Sources phase, a '
     'synchronized folder, or a membership exception adding it) belongs to the first non-test one in the '
     "project's order, of the deepest project, and a file under nested synchronized folders to the "
     'innermost; a file no target lists keeps its folder module.'),
    ('The targets of a `Package.swift` own their files before the targets of a project file.'),
    ('An Xcode target sees the modules its folder would see, and below a package its declarations are '
     'compared for duplicates only with the modules its files import.'),
    ('Other build settings, `contents.xcworkspacedata`, a project file in a directory off the way from '
     'the `.swift` files up to the root, a project file larger than 8,388,608 bytes or holding more '
     'than 100,000 objects or producing more than 16 characters of paths and names per byte, groups '
     'nested more than 256 deep, paths longer than 4,096 characters, and the owners of one synchronized '
     'folder after its first 64 distinct sets of exclusions are not read, and a warning is logged for an '
     'unreadable or oversize file and for one over the budget of paths and names.'),
    ('A file that no target of a manifest or of a project file holds keeps the folder rule: in a '
     'repository without a `Package.swift`, each top-level directory that holds `.swift` files is one '
     'module that sees every other module, and each folder below a directory that holds an '
     '`*.xcodeproj` or `*.xcworkspace` (a subdirectory of a package, or a directory of such a '
     'repository other than its root) is one module named after it, and so are the files directly in '
     'that directory; an Xcode project in the directory of a package itself (as in Alamofire) leaves '
     'the files no target holds in the one implicit module of the package.'),
    "The targets that SwiftPM's conventions give a manifest without a readable target see the other targets of the "
    "package (a main target the main ones, a test target all of them), since their dependencies are unknown.",
    "A package under `Vendor/` or `ThirdParty/` with its own `Package.swift` counts as the project's own code.",
    "A target without `.swift` files, such as a system-library target, counts as external.",
    "`import Darwin.C` and every module that is not one of the project's own count as external.",
    "Free functions, methods, and the members of extensions are not compared for duplicates.",
    "Two declarations under different compound `#if` conditions are compared, except when one is `os(X)` and every "
    "`||` term of the other is an `os(Y)` with another platform or a `canImport` of a module that platform lacks, "
    "or the other holds `!os(X)` among its `&&` terms.",
    "A name declared twice in one file is not reported as a duplicate.",
    "The declarations of one name in one file count with all their access levels together for duplicate detection.",
    "A dangerous call is reported only in a file that imports a module that provides it, directly or through the "
    "`@_exported import`s of its own module and of the own modules it imports, so a file that relies on another file's plain import (a "
    "`dlsym` call in a file without a `Darwin` or `Glibc` import) is not reported.",
    "A `Process` runs a shell for the check only when its `executableURL` is set through `URL(fileURLWithPath:)` or "
    "`URL(filePath:)` or its `launchPath` names the shell, within the 64 statements or 4,096 characters after it is "
    "made.",
    "A pattern such as `if case let system(s)` and an unqualified construction of an enum case named like a "
    "dangerous call, written inside its enum (`system(cmd)` in an enum with `case system(String)`), are reported as "
    "calls.",
    "Operator functions are not measured, and a file that holds one with a body says so in `skipped_checks` (a "
    "generated file and a file exempt from `size` aside).",
    "With the `tree-sitter` extra a Swift scan takes about twice as long as without it, as measured on "
    "swift-nio.",
    "The test-file check reports each source file without a test of its name, while Swift suites are usually grouped "
    "by feature: on open-source packages it reported 42 of the 105 main files of swift-argument-parser, 17 of 51 of "
    "Alamofire, 123 of 220 of vapor, and 117 of 328 of swift-nio, so a project narrows it with "
    "`test_presence.patterns` or `exemptions` (see section 6 of [CONFIG.md](../CONFIG.md)).",
    "The generated-file markers `Generated by` and `Generated using SwiftGen` count only with that case and at the "
    "start of a comment's text.",
)


def test_a_declaration_below_the_if_cap_is_never_compared(tmp_path):
    """RB-4, R2B-3: below 64 nested `#if` blocks a declaration carries the truncation marker and takes no part in
    duplicate detection; at 64 it is compared as any other"""
    def nest(depth):
        return "".join(f"#if A{k}\n" for k in range(depth)) + "public struct Dup {}\n" + "#endif\n" * depth
    for depth, expected in ((64, ["class name 'Dup' is already defined in other files: Sources/App/Deep.swift"]),
                            (65, [])):
        root = _write(tmp_path / str(depth), {"Package.swift": MANIFEST, "Sources/App/Deep.swift": nest(depth),
                                              "Sources/App/Plain.swift": "public struct Dup {}\n"})
        found = sorted(v.message for v in Headrace(str(root)).check_file("Sources/App/Plain.swift").violations
                       if v.type == "duplication")
        assert found == expected, depth
    assert swift_symbols(nest(65)).types[0].gates[-1] == (0, -1, "#if nested deeper than 64")


@pytest.mark.parametrize("sentence", LIMITATIONS)
def test_each_swift_limitation_is_one_sentence(sentence):
    item = _limitations()
    assert sentence in item
    # One sentence: no sentence break inside it
    assert not re.search(r"[a-z`)]\. [A-Z`]", sentence[:-1]), sentence


def test_swift_recognition_item_describes_the_rules():
    item = _limitations()
    for phrase in ("scan results, naming, duplicate detection, the test-file check, and the function length check "
                   "share the same set of regex rules, with or without tree-sitter",
                   "the code of every `#if`, `#elseif`, and `#else` branch stays, so a declaration written in several "
                   "branches is recorded once per branch, with the conditions of the `#if` blocks that hold it",
                   "The functions are the `func` declarations at every level (methods, free functions, and local "
                   "functions), initializers, deinitializers, subscripts, and operator functions, each with the line of "
                   "its name; computed properties and accessors are no functions.",
                   "an extension is recorded with the type it extends; the constants are the file-level and `static` "
                   "`let`s and the enum cases (recorded as `Enum.case`)",
                   "`import M` recorded as `M`, `@testable import M` as `testable:M`, `@_exported import M` as "
                   "`exported:M`, and a declaration import such as `import struct M.T` as `struct:M.T`",
                   "\"function length for Swift (tree-sitter could not read N functions of this file)\""):
        assert phrase in item, phrase
    # The facts the limitations state, run where the foundation has the code
    # Follow-up item 13: a bare regex literal is masked, so the function after it on its line is recorded; a / after an
    # operand is division
    regex = swift_symbols('let r = /"x/; func lost() {}\nfunc next() {}\n')
    assert [f.base for f in regex.functions] == ["lost", "next"]
    division = swift_symbols('let r = a /"x/; func lost() {}\nfunc next() {}\n')
    assert [f.base for f in division.functions] == ["next"]
    unbalanced = swift_symbols("struct A {\n#if X\n  func f() {\n#else\n  func f() {\n#endif\n  }\n}\nfunc g() {}\n")
    assert [(f.base, f.container) for f in unbalanced.functions if f.base == "g"] != [("g", "")]
    passed = swift_symbols("precedencegroup P { }\ninfix operator <> : P\nmacro m() = #externalMacro(module: \"M\", "
                           "type: \"T\")\nprotocol Q { associatedtype Item }\n")
    assert [t.name for t in passed.types] == ["Q"] and [f.base for f in passed.functions] == []
    cases = swift_symbols("enum Kind { case admin, guest }\n#if os(iOS)\nstruct S {}\n#else\nstruct S {}\n#endif\n")
    assert [c.name for c in cases.constants] == ["admin", "guest"]
    assert [t.gates for t in cases.types if t.name == "S"] == [((2, 0, "os(iOS)"),), ((2, 1, "!(os(iOS))"),)]
    imports = swift_symbols("@testable import Core\n@_exported import Log\nimport struct Foundation.Date\n"
                            "@_spi(X) public import Mod\n").imports
    assert [i.path for i in imports] == ["testable:Core", "exported:Log", "struct:Foundation.Date", "Mod"]
    assert _names("func f(Bad_Param: Int) { var Bad_Var = 1 }\nstruct S<T_x> { var Bad = 1 }\n") == []
    # D-8: the first name of a let, none of a tuple pattern; the attribute bound on one line
    lets = swift_symbols("let a = 1, B_bad = 2\nlet (x, Y_bad) = (1, 2)\nstruct S { static let p = 1, Q_x = 2 }\n")
    assert [c.name for c in lets.constants] == ["a", "p"]
    assert [t.name for t in swift_symbols("@a " * 64 + "struct Big {}\n").types] == ["Big"]
    assert [t.name for t in swift_symbols("@a " * 65 + "struct Big {}\n").types] == []
    assert [t.name for t in swift_symbols("@a\n" * 65 + "struct Big {}\n").types] == ["Big"]
    assert is_generated_swift("// Generated by Sourcery\n") and not is_generated_swift("// generated by Sourcery\n")
    assert not is_generated_swift("// Note: Generated by hand\n")


def test_operator_functions_are_recorded_but_not_measured(tmp_path):
    """D-1: tree-sitter measures the functions other than operator functions, and an operator function is no
    unread function either"""
    item = _limitations()
    assert ("When tree-sitter is installed, it supplies the function length (lines) of the functions other than "
            "operator functions, and of the initializers, deinitializers, and subscripts, that have a body") in item
    body = "".join(f"        let v{i} = {i}\n" for i in range(60))
    root = _write(tmp_path, {"Package.swift": MANIFEST, "Sources/App/V.swift": (
        "struct V {\n    static func == (a: V, b: V) -> Bool {\n" + body + "        return true\n    }\n}\n")})
    guard = Headrace(str(root))
    entry = guard.project_map["files"][0]
    assert "==" in entry["functions"] and entry["function_lines"].get("==", 0) == 0
    result = guard.check_file("Sources/App/V.swift")
    assert not [v for v in result.violations if v.type == "size"]
    assert not [s for s in result.skipped_checks if "could not read" in s]


def test_the_unread_rates_of_the_real_repositories_are_stated():
    """D-11, R2R-4: each share divides by the scanned `.swift` files, measured on c9af377 (21 of 318 for
    swift-composable-architecture, and 76 of its 1,596 functions with a body; 101 of the 9,193 functions of swift-nio);
    the two files RR-11 added to swift-composable-architecture's share hold 14 of its 76 functions"""
    assert ("on open-source packages, as measured on November 5, 2026, this left 0 % of the files of SwiftyJSON, 0.6 % of swift-argument-parser, 2.1 % of "
            "Alamofire, 1.5 % of vapor, 6.6 % of swift-composable-architecture, and 8.9 % of swift-nio partly unread "
            "(about 5 % and 1 % of the functions of the last two, the swift-nio ones mostly arguments written `(())` on "
            "one line)") in _limitations()


def _the_manifest_reader_and_the_bullet_that_states_it(tmp_path):
    root = _write(tmp_path, {
        "Package.swift": ('// swift-tools-version:5.9\nimport PackageDescription\nlet name = "Helper"\n'
                          'let package = Package(name: "P", targets: [.target(name: "App"), .target(name: name)'
                          '\n#if os(macOS)\n, .target(name: "Mac")\n#endif\n])\n'),
        "Package@swift-5.9.swift": 'import PackageDescription\nlet package = Package(name: "P", targets: '
                                   '[.target(name: "Variant")])\n',
        "Sources/App/A.swift": "struct A {}\n", "Sources/Mac/M.swift": "struct M {}\n",
        "Sources/Helper/H.swift": "struct H {}\n", "Sources/Variant/V.swift": "struct V {}\n"})
    model = Headrace(str(root)).project_map["swift_packages"]
    # Follow-up item 10: the variant's target counts as well
    assert set(model["packages"]["."]["targets"]) == {"App", "Mac", "Variant"}
    # D-2: the limits of the reader; B-4: the targets of Package(targets:) and of the statements after it
    from headrace.swift_packages import read_package_manifest
    head = 'let package = Package(name: "P", targets: [.target(name: "A"), .target(name: "B"'
    assert set(read_package_manifest(head + ', dependencies: ["A"]')["targets"]) == {"A"}
    deep = head + ")], x: " + "(" * 300 + ")" * 300 + ")\npackage.targets.append(.target(name: \"C\"))\n"
    assert set(read_package_manifest(deep)["targets"]) == {"A", "B"}
    added = head + ")])\npackage.targets.append(contentsOf: [.target(name: \"C\")])\npackage.targets += " \
        "[.target(name: \"D\")]\npackage.targets.append(.target(name: \"E\"))\n"
    assert set(read_package_manifest(added)["targets"]) == {"A", "B", "C", "D", "E"}
    # Follow-up item 11 (was R2B-8): a target bound in a `let` or `var` and listed by name is read in place
    assert set(read_package_manifest('let core = Target.target(name: "Core")\nlet package = Package(name: "p", '
                                     'targets: [core, .target(name: "App")])')["targets"]) == {"Core", "App"}
    # One level only: a binding to another binding is not read
    assert set(read_package_manifest('let core = Target.target(name: "Core")\nlet alias = core\nlet package = '
                                     'Package(name: "p", targets: [alias])')["targets"]) == set()
    outside = _write(tmp_path / "outside", {"Package.swift": 'import PackageDescription\nlet package = Package(name: '
                                                             '"P", targets: [.target(name: "A", path: "../Shared")])\n',
                                            "Sources/A/A.swift": "struct A {}\n"})
    model = Headrace(str(outside)).project_map["swift_packages"]
    assert model["packages"]["."]["targets"]["A"]["path"] == "Sources/A"
    bullet = _line(_config_section(2), "   - Swift `import` declarations name a module")
    assert ("the targets the manifest lists in the `targets:` argument of `Package(...)` and in "
            "`package.targets.append(...)`, `package.targets.append(contentsOf: [...])`, and `package.targets += "
            "[...]` statements after it") in bullet
    assert "each in its `path` (a `path` leading outside the project root counts as absent), or else" in bullet


def test_the_manifest_limitations_are_real(tmp_path):
    """The literal manifest reader, the variants, the single-target layout, the Xcode-only modules, the own rule"""
    _the_manifest_reader_and_the_bullet_that_states_it(tmp_path)
    single = _write(tmp_path / "single", {"Package.swift": 'import PackageDescription\nlet package = Package(name: '
                                                           '"Tool", targets: [.executableTarget(name: "Tool")])\n',
                                          "Sources/main.swift": "print(1)\n"})
    assert Headrace(str(single)).project_map["swift_packages"]["files"] == {"Sources/main.swift": "./Tool"}
    # R2D-6: a plugin and a binary target beside the one source target leave `Sources` to it; a second source
    # target leaves it to the package's implicit module
    for targets, module in (('.target(name: "Lib"), .plugin(name: "Gen"), .binaryTarget(name: "Bin", path: '
                             '"b.xcframework")', "./Lib"), ('.target(name: "Lib"), .executableTarget(name: "Tool")', "./")):
        layout = _write(tmp_path / module.strip("./") / "x", {
            "Package.swift": f'import PackageDescription\nlet package = Package(name: "X", targets: [{targets}])\n',
            "Sources/l.swift": "struct L {}\n"})
        assert Headrace(str(layout)).project_map["swift_packages"]["files"] == {"Sources/l.swift": module}
    # D-14: per kind, a library and its test target; and the conventions' one target named after the package
    pair = _write(tmp_path / "pair", {"Package.swift": MANIFEST.replace('"App"', '"Lib"').replace('"AppTests"', '"LibTests"'),
                                      "Sources/A.swift": "struct A {}\n", "Tests/T.swift": "struct T {}\n"})
    assert Headrace(str(pair)).project_map["swift_packages"]["files"] == {"Sources/A.swift": "./Lib",
                                                                        "Tests/T.swift": "./LibTests"}
    conv = _write(tmp_path / "MyPkg", {"Package.swift": 'import PackageDescription\nlet package = Package(name: "X", '
                                                        'targets: makeTargets())\n', "Sources/C.swift": "struct C {}\n"})
    assert Headrace(str(conv)).project_map["swift_packages"]["files"] == {"Sources/C.swift": "./MyPkg"}
    assert ("as SwiftPM's conventions do (a `Sources` directory that holds `.swift` files and no directory is one "
            "target, named after the package directory)") in _config_section(2)
    xcode = _write(tmp_path / "xcode", {"App.xcodeproj/project.pbxproj": "{}\n", "App/Home.swift": "struct Home {}\n",
                                        "Widgets/W.swift": "struct W {}\n", "Root.swift": "struct R {}\n"})
    files = Headrace(str(xcode)).project_map["swift_packages"]["files"]
    assert files == {"App/Home.swift": "App/", "Widgets/W.swift": "Widgets/", "Root.swift": ""}


def test_conventional_targets_see_the_other_targets_of_their_package(tmp_path):
    """D-3: the conventions give no dependencies, so a target of them sees its package's other targets"""
    from headrace.swift_packages import SwiftModuleIndex
    assert ("; a target of the conventions, whose dependencies are unknown, sees the other targets of its package "
            "instead (a main target the main ones, a test target all of them)") in _config_section(2)
    assert ("transitively (a target of the conventions the other targets of its package: a main target the main "
            "ones, a test target all of them), and their re-exports"
            in _line(_unreleased("Added"), "- Swift layer dependencies and import resolution:"))
    # R2D-7: the conventions read the first source directory that exists
    assert ("a manifest from which no target can be read gives each directory under the first of `Sources`, `Source`, "
            "`src`, and `srcs` that exists a target") in _config_section(2)
    first = _write(tmp_path / "first", {"Package.swift": 'import PackageDescription\nlet package = Package(name: "C", '
                                                         'targets: makeTargets())\n',
                                        "Sources/A/a.swift": "struct A {}\n", "Sources/B/b.swift": "struct B {}\n",
                                        "src/C/c.swift": "struct C {}\n"})
    assert Headrace(str(first)).project_map["swift_packages"]["files"] == {
        "Sources/A/a.swift": "./A", "Sources/B/b.swift": "./B", "src/C/c.swift": "./"}
    root = _write(tmp_path, {"Package.swift": 'import PackageDescription\nlet package = Package(name: "Conv", '
                                              'targets: makeTargets())\n',
                             "Sources/Core/Engine.swift": "public struct Engine {}\n",
                             "Sources/UI/Screen.swift": "import Core\nstruct Screen { let e: Engine }\n",
                             "Tests/CoreTests/EngineTests.swift": "@testable import Core\n"})
    index = SwiftModuleIndex(Headrace(str(root)).project_map["swift_packages"])
    assert index.visible("Sources/UI/Screen.swift") == {"./UI", "./Core"}
    assert index.visible("Tests/CoreTests/EngineTests.swift") == {"./UI", "./Core", "./CoreTests"}


def _the_documents_state_the_implicit_modules():
    bullet = _line(_config_section(2), "   - Swift `import` declarations name a module")
    for phrase in ("A file that no target holds belongs to an implicit module: below a subdirectory of its package that "
                   "holds an `*.xcodeproj` or `*.xcworkspace`, the module of the first folder below that subdirectory, "
                   "named after the folder (one module per application folder, which approximates the targets of the "
                   "project file), and for the files directly in that subdirectory a module named after it, else the "
                   "implicit module of the nearest package above it",
                   "an implicit module sees itself, the non-test targets of its package, of the packages above it, "
                   "and of those nested in it, and the application folders of its package, so an import of the name "
                   "of another application folder resolves to it",
                   "and in a repository whose `*.xcodeproj` or `*.xcworkspace` lies inside a top-level directory "
                   "(`Apps/iOS/App.xcodeproj`), the folders below the directory that holds it are modules in the same "
                   "way"):
        assert phrase in bullet, phrase
    assert "an implicit module sees no other module" not in bullet
    item = _line(README, "- **Recognition of dependencies between files**:")
    for phrase in ("a file under no target to an implicit module of its package (one per folder below a subdirectory "
                   "that holds an `*.xcodeproj` or `*.xcworkspace`, named after the folder, and one for the files "
                   "directly in that subdirectory)",
                   "an implicit module the non-test targets of its package, of the packages above it, and of those "
                   "nested in it, and the application folders of its package"):
        assert phrase in item, phrase
    model = _line(API, "`swift_packages` is the module model")
    assert ("`<dir>/` for the implicit module of a package or for a top-level directory of a repository without a "
            "`Package.swift`, `<dir>/<folder>/` for an application folder below a directory that holds an "
            "`*.xcodeproj` or `*.xcworkspace` and `<dir>/` for the files directly in that directory,") in model
    index = _line(API, "`headrace.swift_packages` holds the Swift module model and index.")
    assert ("`visible(importer)` gives the modules a file sees (its own, those it depends on transitively, and those "
            "they re-export; for an implicit module, the non-test targets of its package, of the packages above it, "
            "and of those nested in it, and the application folders of its package)") in index
    assert ("a repository without a `Package.swift` has one module per top-level directory, and each application "
            "folder below a directory that holds an `*.xcodeproj` or `*.xcworkspace` (a subdirectory of a package, or "
            "a directory of such a repository other than its root) is one module named after its folder, and the "
            "files directly in that directory one module named after it, so `import <Folder>` resolves to it") in _line(
        _unreleased("Added"), "- Swift layer dependencies and import resolution:")
    assert ("an implicit module of its package when no target holds it (one per application folder below an Xcode "
            "project, see section 2 of [CONFIG.md](../CONFIG.md)), and in a repository without a `Package.swift`") in \
        _section(README, "## Supported languages")


def test_implicit_modules_are_split_by_folder_and_see_their_package(tmp_path):
    """C-1/RR-5, RR-8/B-9, B-8 (Addenda 5 and 6); R2D-2, R2D-5, R2D-9: the split starts below a subdirectory of the
    package, and the files directly in that subdirectory form a module of their own"""
    _the_documents_state_the_implicit_modules()
    # The probe: an Xcode project in a subdirectory of the package splits it, one in the package's directory does not
    library = 'import PackageDescription\nlet package = Package(name: "P", targets: [.target(name: "Lib")])\n'
    split = _write(tmp_path / "split", {"Package.swift": library, "Sources/Lib/L.swift": "struct L {}\n",
                                        "Examples/App.xcodeproj/project.pbxproj": "{}\n",
                                        "Examples/Direct.swift": "struct D {}\n", "Examples/A/a.swift": "struct A {}\n",
                                        "Examples/A/Deep/d.swift": "struct E {}\n"})
    assert Headrace(str(split)).project_map["swift_packages"]["files"] == {
        "Sources/Lib/L.swift": "./Lib", "Examples/Direct.swift": "Examples/", "Examples/A/a.swift": "Examples/A/",
        "Examples/A/Deep/d.swift": "Examples/A/"}
    whole = _write(tmp_path / "whole", {"Package.swift": library, "Sources/Lib/L.swift": "struct L {}\n",
                                        "App.xcodeproj/project.pbxproj": "{}\n", "App/A.swift": "struct A {}\n",
                                        "Other/O.swift": "struct O {}\n"})
    assert Headrace(str(whole)).project_map["swift_packages"]["files"] == {
        "Sources/Lib/L.swift": "./Lib", "App/A.swift": "./", "Other/O.swift": "./"}
    xcode = _write(tmp_path / "xcode", {"Apps/iOS/MyApp.xcodeproj/project.pbxproj": "{}\n",
                                        "Apps/iOS/Feature/F.swift": "struct F {}\n", "Apps/iOS/Shell/S.swift": "struct S {}\n",
                                        "Apps/iOS/Root.swift": "struct R {}\n", "Shared/X.swift": "struct X {}\n"})
    studies = Headrace(str(_write(tmp_path / "studies", {
        "Package.swift": library, "Sources/Lib/L.swift": "struct L {}\n",
        "Examples/CaseStudies/CaseStudies.xcodeproj/project.pbxproj": "{}\n",
        "Examples/CaseStudies/SwiftUICaseStudies/RootView.swift": "struct RootView {}\n",
        "Examples/CaseStudies/UIKitCaseStudies/RootView.swift": "struct RootView {}\n"})))
    assert studies.project_map["swift_packages"]["files"]["Examples/CaseStudies/SwiftUICaseStudies/RootView.swift"] == \
        "Examples/CaseStudies/SwiftUICaseStudies/"
    assert _duplicates(studies, "Examples/CaseStudies/SwiftUICaseStudies/RootView.swift") == []
    assert Headrace(str(xcode), language="swift").project_map["swift_packages"]["files"] == {
        "Apps/iOS/Feature/F.swift": "Apps/iOS/Feature/", "Apps/iOS/Shell/S.swift": "Apps/iOS/Shell/",
        "Apps/iOS/Root.swift": "Apps/iOS/", "Shared/X.swift": "Shared/"}
