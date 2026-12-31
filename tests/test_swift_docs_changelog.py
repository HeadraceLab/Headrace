"""The [Unreleased] section of docs/CHANGELOG.md records each Swift check and each changed behaviour (split out of
tests/test_swift_docs.py, which keeps the GUIDE "Supported languages" part)."""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers.coverage import TestCoverageChecker
from headrace.core import SWIFT_MANIFEST_NOTE
from headrace.swift_symbols import swift_symbols
from headrace.utils import detect_language

from _swift_docs import (README, CONFIG, API, CHANGELOG, OUTSIDE_NOTE, INSTALL_NOTE, UNREADABLE_NOTE, MANIFEST, _write,
                         _unreleased, _package)
from test_swift_docs import _line


# ---------- docs/CHANGELOG.md ----------

ADDED_STARTS = ("- Swift support:", "- Swift naming rules:", "- Swift test-file check:", "- Generated Swift files:",
                "- Swift layer dependencies and import resolution:", "- Swift function length:",
                "- Swift duplicate detection:", "- Swift forbidden patterns:", "- Swift files in other projects:",
                "- Swift modules:")
CHANGED_STARTS = ("- Swift scan entries take", "- Swift imports record", "- The `swift_standard` template",
                  "- Detection of Swift projects:", "- A custom pattern of `forbidden_patterns.custom` without "
                  "`languages` now applies to the `.swift` files", "- Dependencies and build output of Apple platform "
                  "projects in every project:", "- The `tree-sitter` extra adds `tree-sitter-swift>=0.7.4`.", "- The `tree-sitter` extra requires `tree-sitter>=0.25`")


@pytest.mark.parametrize("start", ADDED_STARTS)
def test_changelog_adds_one_entry_per_swift_check(start):
    assert _line(_unreleased("Added"), start)


@pytest.mark.parametrize("start", CHANGED_STARTS)
def test_changelog_records_the_changed_swift_behaviour(start):
    assert _line(_unreleased("Changed"), start)


def test_changelog_entries_give_the_swift_rules():
    added = _unreleased("Added")
    support = _line(added, "- Swift support:")
    for phrase in ("Swift joins Python, JavaScript/TypeScript, Go, Java, Kotlin, Rust, PHP, and C#, as a language "
                   "family of its own",
                   "is detected as Swift, directly after C# and before the Composer autoload rule",
                   "an Xcode project or workspace without a `.swift` file within those levels (a package manifest "
                   "counts as none) marks no project",
                   "`--language swift` (whose help now lists it), `HEADRACE_LANGUAGE=swift`",
                   f"\"{SWIFT_MANIFEST_NOTE}\"",
                   "and scans the pages of a `.playground`"):
        assert phrase in support, phrase
    assert "`// swiftlint:disable` with `identifier_name`, `type_name`, or `all`" in _line(added, "- Swift naming rules:")
    tests = _line(added, "- Swift test-file check:")
    assert "the suggestion names `Tests/<Module>Tests/<Base>Tests.swift` for a file of a target" in tests
    generated = _line(added, "- Generated Swift files:")
    assert "`+Generated.swift`, `.pb.swift`, or `.grpc.swift`" in generated
    resolution = _line(added, "- Swift layer dependencies and import resolution:")
    assert ("A change to a `Package.swift`, `Package@swift-*.swift`, or `project.pbxproj` alone refreshes the results"
            in resolution)
    lengths = _line(added, "- Swift function length:")
    assert "which now includes `tree-sitter-swift`" in lengths and f"`{INSTALL_NOTE}`" in lengths
    assert f"\"{UNREADABLE_NOTE}\"" in lengths and "with `Swift` as the language and \"tree-sitter 0.25 or newer " \
        "is required\" as the reason" in lengths
    duplicates = _line(added, "- Swift duplicate detection:")
    assert ("Extensions, nested types, functions, `private` and `fileprivate` types, generated files and test code take "
            "no part, and declarations under exclusive `#if` platform conditions are not compared") in duplicates
    patterns = _line(added, "- Swift forbidden patterns:")
    for name in ("`shell command`", "`NSKeyedUnarchiver.unarchiveObject`", "`dlopen`", "`dynamic code`",
                 "`sqlite3 with built text`"):
        assert name in patterns, name
    outside = _line(added, "- Swift files in other projects:")
    assert f"`{OUTSIDE_NOTE}` instead of nothing" in outside
    modules = _line(added, "- Swift modules:")
    assert "`SwiftModuleIndex` (`module_of`, `package_of`, `is_test`, `visible`, `sees`, `compile_together`, " \
           "`tested_by`, and `test_modules`)" in modules


def test_changelog_needs_no_test_follows_the_module_rule():
    tests = _line(_unreleased("Added"), "- Swift test-file check:")
    assert ("`main.swift`, a file that declares an `@main` type (or `@UIApplicationMain` or `@NSApplicationMain`), the "
            "files of executable, plugin, and macro targets, the files of a module without a manifest target that holds "
            "`main.swift` or an `@main` type, and the files of benchmark packages need no test") in tests


def test_changelog_takes_in_the_rules_of_group_one():
    """Group 1's rework (feat/swift-R1), stated as rules in the Swift entries, with the probes of the round-2
    rework"""
    for kind, start, phrase in (
        ("Added", "- Swift test-file check:", "and the suggestion names `Tests/<Module>Tests/<Base>Tests.swift` for a file of a target and "
         "`Tests/<Base>Tests.swift` otherwise, `<Base>` being the stem before its first `+` or `.` "
         "(`Tests/ATests.swift` for `A+B.C.swift`)"),
        ("Added", "- Swift naming rules:", "with its `:next` form, which exempts a declaration whose name is on the next code line, and its "
         "`:this` form, and `// swift-format-ignore` and `// swift-format-ignore-file` with no rule list or "
         "with `AlwaysUseLowerCamelCase` exempt the names they cover, and names starting with `_$` (such as "
         "`_$id`) are exempt as names starting with `__` are (see section 3 of CONFIG.md)."),
        ("Changed", "- Swift scan entries take", "and reads a lone CR as a line break; an unclosed interpolation hole keeps the masked text at the "
         "length of the source. The recognizer records names with `$` after their first character (`_$id`), a "
         "function written after a closure's `in` on the same line, and the body of a function whose return "
         "type breaks after `<`; a closure parameter named `actor` (`{ actor in`) is no actor declaration; "
         "`#if` conditions are recorded without the whitespace next to parentheses and `!`; and "
         "`referenced_names` leaves out the enum cases and constants the file declares and a generic "
         "parameter name only within the declaration that introduces it (its signature and body), the generic "
         "arguments of an `extension X<Arg>` head counting as references. The masking and the recognizer take time linear in the input on long raw-string "
         "delimiters, blank lines before a body, open generic lists, deep `#if` nesting (the stack keeps 64 "
         "frames, and a declaration deeper down carries a truncation marker and is never paired as a duplicate),"
         " and thousands of suppressions. The scan cache"),
    ):
        assert phrase in _line(_unreleased(kind), start), phrase
    checker = TestCoverageChecker(Path("."), "swift", {"enabled": True}, gitignore=None)
    assert checker.example_test_name("A+B.C.swift") == "Tests/ATests.swift"
    assert checker.example_test_name("Foo.Bar+Baz.swift") == "Tests/FooTests.swift"
    broken = swift_symbols("func f() -> Dictionary<\n  String, Int> {\n  [:]\n}\n")
    assert [(f.name, f.has_body) for f in broken.functions] == [("f()", True)]
    assert [t.name for t in swift_symbols("let xs = items.map { actor in actor.id }\nactor Real {}\n").types] == ["Real"]
    assert [f.base for f in swift_symbols("let g = { x in func inner() {} }\n").functions] == ["inner"]
    assert swift_symbols("#if os( iOS ) || ! os (macOS)\nstruct S {}\n#endif\n").types[0].gates == (
        (1, 0, "os(iOS) || !os(macOS)"),)


GROUP_TWO_NAMES_PHRASES = (
        (API, "`exclude` and `sources` (the paths of the manifest's `exclude:` and `sources:` arguments, "
         "project-relative and sorted, `sources` null when the target lists none)"),
        (API, "`<dir>/<folder>/` for an application folder below a directory that holds an `*.xcodeproj` or "
         "`*.xcworkspace`"),
        (API, "`swift_package_model(root, files, imports=None)` builds the `swift_packages` model of the given scan"
         " entries (with the scan's `imports` map, the `exported` field of each target)"),
        (API, "With the scan entries and their imports as well, `links(importer, imports=None, names=None, "
         "qualified=None, declared=None, calls=None, functions=None, implicit=None, own=None)` gives"),
        (API, "from its scan entry or, for a file being written, from the facts passed (`declared`: the types the "
         "file declares; `calls`, `functions`, and `implicit`: its `member_calls`, `function_calls`, and "
         "`implicit_members`, of which the `function_calls` link an import of a target to the free functions of "
         "`declared_members` that exactly one visible module declares, in no other kind; `own`: the names the file "
         "declares, which never link); `targets(path, importer)`"),
        (API, "and `is_external(path, importer=\"\", links=None)` says whether an import names a module outside the "
         "project (section 2 of CONFIG.md; `links`, the file's links, decide it for a folder module); "
         "`same_package(a, b)` says whether the modules of two files are targets of one manifest, between "
         "which `package` access holds, `module_files(key)` gives the files of a module, "
         "`unlinked_import_files(path, importer)` the files by which an own import that links to no file is "
         "judged, and `reexported_names(path, imports=())` the modules a file reaches through `@_exported "
         "import` without importing them."),
        (CHANGELOG, "is one module named after its folder, and the files directly in that directory one module named "
         "after it, so `import <Folder>` resolves to it, and a file being written as the first file of a new app folder of an Xcode project takes that folder's module; implicit modules see the non-test targets of their package, of the packages above it, and of the"
         " packages nested in it. Targets are read from the `targets:` argument of `Package(...)` and from "
         "`package.targets.append(...)` and `package.targets += [...]` after it, and a manifest larger than "
         "1,048,576 bytes is not read (a warning is logged)."),
        (CHANGELOG, "a module seeing the targets it depends on, transitively (a target of the conventions the other "
         "targets of its package: a main target the main ones, a test target all of them), and their re-exports (links through `@_exported` re-exports cost linear time), and a non-test file never linking to test code; "
         "`@testable import M` reaches the `internal` types of `M` (not of the modules `M` re-exports). A "
         "facade import is judged by the layer that declares the type, and an own import used only through "
         "extensions, enum cases, macros, or property wrappers by the layer of its module's first file. A "
         "folder module named like a framework is the project's own only through a `public` or `open` type the"
         " import reaches (with `@testable import`, an `internal` type as well), so `import Network` stays the system framework, and `forbidden_packages` (which "
         "matches external imports only) matches a plain `import Kit` that reaches no such type of a `Kit` "
         "folder."),
        (CHANGELOG, "each only in a file whose imports bind it (an own module's `@_exported import` included); optional "
         "chaining (`task?.launchPath`), `Process.init()`, `URL(filePath:)`, a value on the line after `=`, "
         "and module-qualified calls such as `Glibc.system(` are read, while enum case lists (on several lines"
         " too) and `macro` declarations are no calls (see section 11"),
        (CHANGELOG, "and declarations under exclusive `#if` platform conditions are not compared, an `#else` after "
         "`#elseif` negating every earlier condition and `!(os(X))` reading as `!os(X)` (see section 5"),
        (README, "A `Package.swift` larger than 1,048,576 bytes is not read, and a warning is logged. "
         "The `Package@swift-*.swift` variants are read with `Package.swift`"),
        (CONFIG, "is the project's own by the rules of \"Determining the target layer\" above (so `import Network` names"
         " the system framework when an application's `Network` folder declares no `public` or `open` type the"
         " file uses, and the entry `Network` matches it),"),
)


def test_the_names_and_changelog_of_group_two(tmp_path, caplog):
    """Group 2's rework (feat/swift-R2 = 2ae5710): the new names of the module index, the model fields, and the
    CHANGELOG sentences, with the probes of the round-2 rework"""
    for document, phrase in GROUP_TWO_NAMES_PHRASES:
        assert phrase in document, phrase
    import logging
    from headrace.swift_packages import SwiftModuleIndex
    root = _write(tmp_path / "fields", {
        "Package.swift": _package("P", '.target(name: "A", exclude: ["e"], sources: ["s"]), .target(name: "C")'),
        "Sources/A/s/a.swift": "struct A {}\n", "Sources/C/x.swift": "struct C {}\n",
        "Examples/App.xcodeproj/project.pbxproj": "{}\n", "Examples/App/y.swift": "struct Y {}\n"})
    model = Headrace(str(root)).project_map["swift_packages"]
    target = model["packages"]["."]["targets"]["A"]
    assert (target["exclude"], target["sources"]) == (["Sources/A/e"], ["Sources/A/s"])
    assert model["packages"]["."]["targets"]["C"]["sources"] is None
    index = SwiftModuleIndex(model)
    assert index.same_package("Sources/C/x.swift", "Sources/A/s/a.swift") is True
    assert index.same_package("Sources/C/x.swift", "Examples/App/y.swift") is False
    big = _write(tmp_path / "big", {"Package.swift": "// " + "x" * 1_048_576 + "\n" + _package("B", '.target(name: "T")'),
                                    "Sources/Big/b.swift": "struct B {}\n"})
    with caplog.at_level(logging.WARNING):
        assert Headrace(str(big)).project_map["swift_packages"]["files"] == {"Sources/Big/b.swift": "./Big"}
    assert any("Package.swift" in record.getMessage() for record in caplog.records)


def test_changelog_changed_entries_give_the_swift_rules(tmp_path):
    changed = _unreleased("Changed")
    entries = _line(changed, "- Swift scan entries take")
    assert "The scan cache formats moved on, so the first scan after the upgrade parses every file again." in entries
    assert "reads a lone CR as a line break" in entries
    imports = _line(changed, "- Swift imports record")
    assert "where they were recorded as the path alone (`M`, `M.T`)" in imports
    detection = _line(changed, "- Detection of Swift projects:")
    assert ("so a Swift package with a `package.json` beside it is detected as Swift where it was detected as "
            "JavaScript") in detection
    assert detect_language(_write(tmp_path, {"package.json": "{}\n", "Package.swift": MANIFEST, "Sources/A/a.swift": ""}), gitignore=None) == "swift"
