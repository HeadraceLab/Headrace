"""The GUIDE dependency item, the Swift lookup and its links, the final wording of group two and the project layout
hold (split out of tests/test_swift_docs.py, which keeps the GUIDE "Supported languages" part)."""
from headrace import Headrace
from headrace.swift_symbols import swift_symbols

from _swift_docs import (README, CONFIG, API, CHANGELOG, _section, _write, _unreleased, _config_section, _package,
                         _duplicates)
from test_swift_docs import _line, _import_links


def test_dependency_item_states_the_swift_lookup_and_its_limits():
    item = _line(README, "- **Recognition of dependencies between files**:")
    assert ("C# `using` directives and the type names a C# file uses from its enclosing namespaces, Swift `import` "
            "declarations and the type names a Swift file uses from its own module, C++ `#include` lines, and imports") in item
    for phrase in ("A Swift `import` resolves through the modules of the project's package manifests",
                   "and in a repository without a `Package.swift` to the module of its top-level directory",
                   "a module sees itself, the targets it depends on transitively (through a product of another scanned "
                   "package too), and the modules those re-export with `@_exported import`",
                   "and a file of a non-test module never links to test code",
                   "`import M`, `@testable import M`, and `@_exported import M` link to the visible files of module `M`, "
                   "and of the modules `M` re-exports with `@_exported import`, that declare a top-level type whose "
                   "name the importing file uses and that the importing module may reach: in another module an `open` "
                   "or `public` type, or a `package` type when both modules are targets of one manifest, and with "
                   "`@testable import M` an `internal` type of `M` as well (not of the modules `M` re-exports)",
                   "a qualified name `Q.N` counts when `Q` is a visible module or a type of the file's module that the "
                   "file does not declare itself",
                   "`import func M.f` to those that declare the free function `f`, while `import var` and `import let` "
                   "link to no file",
                   "so Swift file cycles include references within one module, which Java and Kotlin do not record",
                   # Follow-up items 12 and 16: members and enum cases link through an import
                   "through an import of a target, a bare call (`name(`) links to the files of `M`, and of the modules "
                   "`M` re-exports, that declare an `open`, `public`, or `package` free function of that name, when "
                   "exactly one module the file sees declares a free function of that name and none declares it in "
                   "another kind, and it is not the file's own module, while members (`.shared`, `.init()`, "
                   "`.name(`), key paths, global `let`s, and lower-case names within a module give no edge, an "
                   "extension does not count as declaring its type for the files that use it, and `private` and "
                   "`fileprivate` types draw no edge from other files",
                   "the other modules (`Foundation`, `UIKit`, `XCTest`, and the packages the manifests depend on) are "
                   "external"):
        assert phrase in item, phrase


def test_the_link_rules_follow_re_exports_access_and_layers(tmp_path):
    """B-1 = RR-1, B-2, RR-6, RR-2 (Addenda 5 and 6): the re-export links, the access rule, the qualifier rule and the
    layer of an import that links to no file"""
    bullet = _line(_config_section(2), "   - Swift `import` declarations name a module")
    for phrase in ("point to the visible files of module `M`, and of the modules `M` re-exports with `@_exported "
                   "import`, that declare a top-level type whose name the importing file uses (a name starting with an "
                   "upper-case letter, outside comments and strings) and that the importing module may reach: in "
                   "another module an `open` or `public` type, or a `package` type when both modules are targets of "
                   "one manifest, and with `@testable import M` an `internal` type of `M` as well (not of the modules "
                   "`M` re-exports)",
                   "A module that re-exports others adds no layer of its own: an import of it is judged by the layer "
                   "of each file that declares a type it points to, and an import of the project's own module that "
                   "points to no file (the importing file uses only its extensions, enum cases, macros, or property "
                   "wrappers) is judged by the layer of the first of the module's files, in path order, that lies in a "
                   "layer."):
        assert phrase in bullet, phrase
    assert ("which the module index counts when `Q` is a visible module or a type of the file's module that the file "
            "does not declare itself") in API
    assert ("link to the files of `M`, and of the modules `M` re-exports, that declare a type the importing file uses "
            "and may reach") in _line(_unreleased("Added"), "- Swift layer dependencies and import resolution:")
    root = _write(tmp_path, {
        "Package.swift": _package("P", '.target(name: "A", dependencies: ["B"]), .target(name: "B"), .target(name: "C", '
                                       'dependencies: ["A"]), .testTarget(name: "CTests", dependencies: ["A"])'),
        "Sources/A/Facade.swift": "@_exported import B\nstruct AInternal {}\n",
        "Sources/B/Hidden.swift": "struct Hidden {}\n", "Sources/B/Shown.swift": "public struct Shown {}\n",
        "Sources/C/Use.swift": "import A\nlet s = Shown()\n",
        "Tests/CTests/T.swift": "@testable import A\nlet a = AInternal()\nlet h = Hidden()\n"})
    links = _import_links(root)
    assert ("Sources/C/Use.swift", "Sources/B/Shown.swift") in links
    assert ("Tests/CTests/T.swift", "Sources/A/Facade.swift") in links
    assert ("Tests/CTests/T.swift", "Sources/B/Hidden.swift") not in links
    # The layer of an own import that links to no file is the layer of the module's first file in a layer
    layered = Headrace(str(_write(tmp_path / "layers", {
        "Package.swift": _package("P", '.target(name: "Core"), .target(name: "App", dependencies: ["Core"])'),
        ".headrace/rules.yaml": ('layers:\n  - name: app\n    pattern: "Sources/App/**"\n    forbidden_dependencies: '
                               '[core]\n  - name: core\n    pattern: "Sources/Core/**"\ntest_presence:\n  enabled: false\n'),
        "Sources/Core/Ext.swift": "extension Int { public var doubled: Int { self * 2 } }\n",
        "Sources/App/Uses.swift": "import Core\nlet x = 3.doubled\n"})))
    assert [v.type for v in layered.check_file("Sources/App/Uses.swift").violations] == ["dependency"]


def test_the_swift_lookup_is_real(tmp_path):
    root = _write(tmp_path, {
        "Package.swift": ('// swift-tools-version:5.9\nimport PackageDescription\nlet package = Package(name: "P", '
                          'targets: [.target(name: "Core"), .target(name: "UI", dependencies: ["Core"]), '
                          '.testTarget(name: "UITests", dependencies: ["UI"])])\n'),
        "Sources/Core/User.swift": "public struct User {}\n",
        "Sources/Core/Unused.swift": "public struct Unused {}\n",
        "Sources/Core/Ext.swift": "extension User { func a() {} }\n",
        "Sources/Core/Secret.swift": "private struct Hidden {}\n",
        "Sources/UI/Screen.swift": "import Core\nimport Foundation\n\nstruct Screen { let user: User }\n",
        "Sources/UI/Panel.swift": "struct Panel { let screen: Screen; let h = Hidden() }\n",
        "Tests/UITests/ScreenTests.swift": "@testable import UI\nfinal class ScreenTests { let s: Screen? = nil }\n"})
    links = _import_links(root)
    assert ("Sources/UI/Screen.swift", "Sources/Core/User.swift") in links
    assert ("Sources/UI/Screen.swift", "Sources/Core/Unused.swift") not in links
    assert ("Sources/UI/Screen.swift", "Sources/Core/Ext.swift") not in links
    assert ("Sources/UI/Panel.swift", "Sources/UI/Screen.swift") in links
    assert ("Sources/UI/Panel.swift", "Sources/Core/Secret.swift") not in links
    assert ("Tests/UITests/ScreenTests.swift", "Sources/UI/Screen.swift") in links
    assert not any(target.startswith("Tests/") for source, target in links if source.startswith("Sources/"))


def test_graph_json_keeps_the_recorded_form_of_external_swift_imports(tmp_path):
    """D-5: an external import keeps its recorded form; an own import links to its files, or to none"""
    export = _line(README, "- **Export**:")
    assert ("For Swift, the string is the import as the scan records it, with its prefix (`testable:UIKit`, "
            "`struct:Foundation.Date`), and it is kept for external modules only: an import of the project's own "
            "module links to each file it resolves to, and to none when it resolves to no file.") in export
    root = _write(tmp_path, {
        "Package.swift": ('// swift-tools-version:5.9\nimport PackageDescription\nlet package = Package(name: "P", '
                          'targets: [.target(name: "Core"), .target(name: "UI", dependencies: ["Core"])])\n'),
        "Sources/Core/A.swift": "public struct A {}\n", "Sources/Core/B.swift": "public struct B {}\n",
        "Sources/Core/C.swift": "public struct C {}\n",
        "Sources/UI/Screen.swift": ("@testable import UIKit\nimport struct Foundation.Date\nimport Core\n\n"
                                    "struct Screen { let a: A; let b: B }\n"),
        "Sources/UI/Other.swift": "import Core\n\nstruct Other {}\n"})
    links = _import_links(root)
    assert {target for source, target in links if source == "Sources/UI/Screen.swift"} == {
        "testable:UIKit", "struct:Foundation.Date", "Sources/Core/A.swift", "Sources/Core/B.swift"}
    assert not [target for source, target in links if source == "Sources/UI/Other.swift"]


GROUP_TWO_PHRASES = (
    (CONFIG, "an implicit module sees itself, the non-test targets of its package, of the packages above it, and "
      "of those nested in it, and the application folders of its package, so an import of the name of "
      "another application folder resolves to it"),
    (README, "an implicit module the non-test targets of its package, of the packages above it, and of those "
      "nested in it, and the application folders of its package,"),
    (API, "for an implicit module, the non-test targets of its package, of the packages above it, and of those "
      "nested in it, and the application folders of its package)"),
    (CONFIG, "and in a repository whose `*.xcodeproj` or `*.xcworkspace` lies inside a top-level directory "
      "(`Apps/iOS/App.xcodeproj`), the folders below the directory that holds it are modules in the same "
      "way"),
    (README, "and each folder below a directory that holds an `*.xcodeproj` or `*.xcworkspace` (a subdirectory of "
      "a package, or a directory of such a repository other than its root)"),
    (CONFIG, "when the module of the checked file sees the other module (section 2; a file of an implicit module, "
      "or of an Xcode target below a package, meets only the modules it imports) and the other declaration is `open` or `public`, or `package` "
      "with both modules targets of one manifest,"),
    (CONFIG, "a single `os(Y)` is such a condition), and `os(X)` against a condition that holds `!os(X)` among its"
      " top-level `&&` terms (the `#else` after an `#elseif` chain holds each earlier condition negated, "
      "and `!(os(X))` reads as `!os(X)`); `!os(X)` against anything else, a condition against its textual "
      "negation (`canImport(X)` against `!canImport(X)`), other `&&` conditions,"),
    (README, "when the type in the seen module is `open` or `public`, or `package` between targets of one manifest"
      " (a file of an implicit module, or of an Xcode target below a package, meets only the modules it imports), so "
      "`internal` types"),
    (CHANGELOG, "or `package` between targets of one manifest, a file of an implicit module, or of an Xcode target "
      "below a package, meeting only the modules it imports. Extensions, nested types,"),
    (README, "except when one is `os(X)` and every `||` term of the other is an `os(Y)` with another platform or a"
      " `canImport` of a module that platform lacks, or the other holds `!os(X)` among its `&&` terms."),
    (CONFIG, "or a folder module (a top-level directory of a repository without a `Package.swift`, or an "
      "application folder below an Xcode project) that declares a `public` or `open` type the importing "
      "file uses (with `@testable import`, an `internal` type as well),"),
    (CONFIG, "or a folder module (a top-level directory of a repository without a `Package.swift`, or an "
      "application folder below an Xcode project) that declares a `public` or `open` type the importing "
      "file uses (with `@testable import`, an `internal` type as well), is the project's own"),
    (CONFIG, "directly or through the `@_exported import`s of its own module and of the own modules it imports,"),
    (README, "directly or through the `@_exported import`s of its own module and of the own modules it imports,"),
    (README, "directly or through the `@_exported import`s of its own module and of the own modules it imports;"),
)


def _package_access_between_the_targets_of_one_manifest(tmp_path):
    # `package` access between targets of one manifest, through a re-export, and not for an application folder
    access = _write(tmp_path / "access", {
        "Package.swift": _package("P", '.target(name: "A", dependencies: ["B"]), .target(name: "B"), '
                                       '.target(name: "C", dependencies: ["A"])'),
        "Sources/A/A.swift": "@_exported import B\n", "Sources/B/Pkg.swift": "package struct Pkg {}\n",
        "Sources/C/Use.swift": "import A\nlet p = Pkg()\n", "Examples/App.xcodeproj/project.pbxproj": "{}\n",
        "Examples/MyApp/Main.swift": "import A\nlet p = Pkg()\n"})
    links = _import_links(access)
    assert ("Sources/C/Use.swift", "Sources/B/Pkg.swift") in links
    assert ("Examples/MyApp/Main.swift", "Sources/B/Pkg.swift") not in links


def _the_re_exports_of_the_own_module_bind_its_dangerous_calls(tmp_path):
    # The re-exports of the file's own module bind its dangerous calls, in a scanned file and in a file being written
    calls = Headrace(str(_write(tmp_path / "calls", {
        "Package.swift": _package("P", '.target(name: "Sys")'),
        ".headrace/rules.yaml": "forbidden_patterns:\n  dangerous_calls: true\ntest_presence:\n  enabled: false\n",
        "Sources/Sys/Exports.swift": "@_exported import Darwin.C\n",
        "Sources/Sys/Run.swift": "func f(cmd: String) { system(cmd) }\n"})))
    assert [v.line for v in calls.check_file("Sources/Sys/Run.swift").violations if "dangerous call" in v.message] == [1]
    written = calls.check_new_code("Sources/Sys/New.swift", 'func g(cmd: String) { popen(cmd, "r") }\n')
    assert [v.line for v in written.violations if "dangerous call" in v.message] == [1]


def test_the_final_wording_of_group_two(tmp_path):
    """Group 2's commits on feat/swift-R2 (5650cf4, 7aec9da, 9492899, be25820, 3ac56c3): implicit modules see the
    packages above them and the application folders of their package, an Xcode project inside a top-level directory
    is split as well, a file of an implicit module meets only the modules it imports for duplicates, `package` access
    holds between targets of one manifest, `!os(X)` among `&&` terms is exclusive with `os(X)`, an application folder
    is own as a top-level directory is, and the re-exports of a file's own module bind its dangerous calls; with the
    probes of the round-2 rework"""
    for document, phrase in GROUP_TWO_PHRASES:
        assert phrase in document, phrase
    from headrace.checkers.duplication import swift_gates_exclusive
    from headrace.swift_packages import SwiftModuleIndex
    apps = _write(tmp_path / "apps", {
        "Package.swift": _package("Root", '.target(name: "R"), .testTarget(name: "RTests")'),
        "Sources/R/r.swift": "public struct RR {}\n", "Tests/RTests/t.swift": "struct T {}\n",
        "Inner/Package.swift": _package("Inner", '.target(name: "I")'),
        "Inner/Sources/I/same.swift": "public struct Same {}\n",
        "Inner/Deep/Package.swift": _package("Deep", '.target(name: "Dp")'),
        "Inner/Deep/Sources/Dp/d.swift": "public struct DD {}\n",
        "Inner/Apps/X.xcodeproj/project.pbxproj": "{}\n", "Inner/Apps/AppA/a.swift": "struct A {}\n",
        "Inner/Apps/AppB/b.swift": "public struct BB {}\nstruct Same {}\n",
        "Inner/Apps/AppC/c.swift": "import AppB\nlet x = BB()\nstruct Same {}\n",
        "Inner/Apps/AppD/d.swift": "import I\nstruct Same {}\n", "Inner/Apps/AppE/e.swift": "struct Same {}\n"})
    guard = Headrace(str(apps))
    index = SwiftModuleIndex(guard.project_map["swift_packages"], guard.project_map["files"],
                             guard.project_map["imports"])
    assert index.visible("Inner/Apps/AppA/a.swift") == {
        "./R", "Inner/I", "Inner/Deep/Dp", "Inner/Apps/AppA/", "Inner/Apps/AppB/", "Inner/Apps/AppC/",
        "Inner/Apps/AppD/", "Inner/Apps/AppE/"}
    assert ("Inner/Apps/AppC/c.swift", "Inner/Apps/AppB/b.swift") in _import_links(apps)
    assert _duplicates(guard, "Inner/Apps/AppD/d.swift") == [
        "class name 'Same' is already defined in other files: Inner/Sources/I/same.swift"]
    assert _duplicates(guard, "Inner/Apps/AppC/c.swift") == [] and _duplicates(guard, "Inner/Apps/AppE/e.swift") == []
    _package_access_between_the_targets_of_one_manifest(tmp_path)
    # The `#else` of an `os()` chain is exclusive with each branch
    gates = swift_symbols("#if os(iOS)\n#elseif os(macOS)\n#else\nstruct A {}\n#endif\n").types[0].gates
    assert gates == ((1, 2, "!(os(iOS)) && !(os(macOS))"),)
    assert swift_gates_exclusive(gates, ((1, 0, "os(macOS)"),), False)
    assert not swift_gates_exclusive(gates, ((1, 0, "os(Linux)"),), False)
    _the_re_exports_of_the_own_module_bind_its_dangerous_calls(tmp_path)


def test_project_layout_lists_the_swift_modules():
    layout = _section(README, "## Project layout")
    assert "swift_packages.py      # Packages and modules from package manifests, and the module that owns each file" \
        in layout
    assert "swift_symbols.py       # Functions, types, constants, enum cases, and imports, with lines" in layout
