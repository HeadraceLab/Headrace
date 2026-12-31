"""docs/API.md describes the Swift scan entry, the packages, the modules and the module index the way the code
behaves (split out of tests/test_swift_docs.py, which keeps the GUIDE "Supported languages" part)."""
from headrace import Headrace
from headrace.core import SWIFT_MANIFEST_NOTE
from headrace.rule_ui import RuleUI
from headrace.source_walk import should_skip_dir
from headrace.swift_symbols import swift_symbols

from _swift_docs import (API, CHANGELOG, OUTSIDE_NOTE, INSTALL_NOTE, UNREADABLE_NOTE, MANIFEST, _section, _write,
                         _package)
from test_swift_docs import _line, _limitations, _import_links


# ---------- docs/API.md ----------

def test_api_values_name_swift():
    assert "`kotlin`, `rust`, `php`, `csharp`, `swift`, `cpp`, or `r`, or several of them" in API
    assert "a generated Java, Kotlin, Rust, PHP, C#, or Swift file (section 3 of CONFIG.md)" in _line(
        API, "- `check_naming(")


SWIFT_SCAN_ENTRY_PHRASES = (
                   "Swift entries record `constants` (the file-level and `static` `let`s, each by its first name and a "
                   "tuple pattern by none, and the enum cases as `Enum.case`, `Outer.Inner.case` for a nested enum)",
                   "`top_level_types` (the types no other type holds, extensions left out, each as `[name, access]` "
                   "with the access level `open`, `public`, `package`, `internal`, `fileprivate`, or `private`",
                   "`exported_functions` (empty: free functions are not compared)",
                   "`gated_types` (present only for a file with such a type: each type of `exported_types` that lies "
                   "inside `#if` blocks, as `[name, line, [[if_line, branch, condition], ...]]`",
                   "`exported_types` (the top-level types that are candidates for duplicate detection, in the same "
                   "form: extensions, nested types, and the types of generated files and test code left out; `private` "
                   "and `fileprivate` types are kept with their access level, and the duplicate check leaves them out, "
                   "section 5 of CONFIG.md)",
                   # R2D-3, R2B-5: the negation of every earlier condition, and the truncation marker
                   "and the condition with its whitespace collapsed, an `#else` after any `#elseif` written as the "
                   "negation of each earlier condition joined with `&&` (`!(A) && !(B)` after `#if A` and `#elseif B`), "
                   "an `#else` directly after an `#if` of a single `os(X)` as `!(os(X))`, and an `#else` directly after "
                   "any other `#if` as `else`; a type nested more than 64 `#if` blocks deep holds the 64 outer ones followed by "
                   "`[0, -1, \"#if nested deeper than 64\"]`, which duplicate detection never compares)",
                   "`referenced_names` (the distinct names starting with an upper-case letter that the file uses "
                   "outside comments, strings, and its import and `#if` lines, a name after `.`, `@`, or `#` left out",
                   "`qualified_references` (the `[qualifier, name]` pairs of `Q.N` with an upper-case `N`",
                   # A-8 (Addendum 5) as R2B-1 decided: a generic parameter within its own declaration only
                   "backticks removed, the types, enum cases, and constants the file declares, each generic parameter "
                   "name within the declaration that introduces it (its signature and body), `Self`, and `Type` left "
                   "out, and the generic arguments of an `extension X<Arg>` head counting as names the file uses",
                   "`functions` lists the base names of every function kind",
                   "Swift imports are the `import` declarations as `M` (`M.Sub` for a submodule), `testable:M` for "
                   "`@testable import`, `exported:M` for `@_exported import`, and `struct:M.T`, `class:M.T`, "
                   "`enum:M.T`, `protocol:M.T`, `typealias:M.T`, `func:M.f`, `var:M.x`, or `let:M.x` for a "
                   "declaration import.",
                   "# Swift entries also record constants, top_level_types, exported_types, exported_functions, "
                   "referenced_names, qualified_references, member_calls, function_calls, implicit_members, "
                   "declared_members, "
                   "and generated, and, when the file has one, gated_types",
                   # Follow-up items 12 and 16
                   "`member_calls` and `function_calls` (the distinct names starting with a lower-case letter or "
                   "`_`, keywords left out, that the file calls", "`implicit_members` (the distinct names the file "
                   "writes as implicit members", "`declared_members` (the members the file declares by name")


def test_api_documents_the_swift_scan_entry(tmp_path):
    for phrase in SWIFT_SCAN_ENTRY_PHRASES:
        assert phrase in API, phrase
    code = ("@testable import Core\nimport struct Foundation.Date\n\npublic enum Kind { case admin, guest }\n\n"
            "public struct Order {\n    static let maxLines = 50\n    deinit { }\n"
            "    func parse(_ text: String, into value: inout Int) -> Bool { Kind.admin == .guest }\n}\n\n"
            "#if os(iOS)\npublic struct Screen { }\n#endif\n\nextension Order {\n"
            "    func total() -> Int { Foundation.Date().hashValue }\n}\n")
    root = _write(tmp_path, {"Package.swift": MANIFEST, "Sources/App/Order.swift": code})
    guard = Headrace(str(root))
    entry = guard.project_map["files"][0]
    documented = {"path": "Sources/App/Order.swift", "language": "swift", "lines": 18,
                  "functions": ["deinit", "parse", "total"], "classes": ["Kind", "Order", "Screen"],
                  "top_level_functions": [], "constants": ["Kind.admin", "Kind.guest", "maxLines"],
                  "top_level_types": [["Kind", "public"], ["Order", "public"], ["Screen", "public"]],
                  "exported_types": [["Kind", "public"], ["Order", "public"], ["Screen", "public"]],
                  "exported_functions": [], "gated_types": [["Screen", 13, [[12, 0, "os(iOS)"]]]],
                  "referenced_names": ["Bool", "Foundation", "Int", "String"],
                  "qualified_references": [["Foundation", "Date"]], "generated": False}
    assert {key: entry[key] for key in documented} == documented
    assert '"qualified_references": [["Foundation", "Date"]], "generated": false,' in API
    assert guard.project_map["imports"]["Sources/App/Order.swift"] == ["testable:Core", "struct:Foundation.Date"]
    assert "module" not in entry and "gated_functions" not in entry
    # R2D-3: the `#else` after an `os()` chain, and the truncation marker
    chain = swift_symbols("#if os(iOS)\n#elseif os(macOS)\n#else\nstruct A {}\n#endif\n")
    assert chain.types[0].gates == ((1, 2, "!(os(iOS)) && !(os(macOS))"),)
    deep = swift_symbols("#if X\n" * 66 + "struct Deep {}\n" + "#endif\n" * 66)
    assert len(deep.types[0].gates) == 65 and deep.types[0].gates[-1] == (0, -1, "#if nested deeper than 64")


def test_referenced_names_and_else_frames_follow_the_round_two_decisions(tmp_path):
    """A-8 as R2B-1 decided and R2B-5 (Addendum 7), which the code rework R4 implements: own types, enum cases and
    constants are left out file-wide, a generic parameter only within its declaration, an extension head's arguments
    count, and an `#else` after a mixed chain negates every earlier condition"""
    from headrace.swift_symbols import referenced_names
    assert referenced_names("enum E { case A }\nlet K = 1\nstruct S<T> { let t: T }\nlet u: E = .A\n") == []
    assert referenced_names("extension Array<Item> {}\nlet r: Result<Order, Error>\n") == [
        "Array", "Error", "Item", "Order", "Result"]
    assert referenced_names("struct Box<T> { let t: T }\nlet other: T? = nil\n") == ["T"]
    mixed = swift_symbols("#if os(Windows)\n#elseif DEBUG\n#else\nstruct B {}\n#endif\n")
    assert mixed.types[0].gates == ((1, 2, "!(os(Windows)) && !(DEBUG)"),)
    # D-7, D-17: file-scoped types stay in exported_types; gated_types only for a file with a gated type
    hidden = _write(tmp_path / "hidden", {"Package.swift": MANIFEST, "Sources/App/H.swift": (
        "private struct Hidden {}\nfileprivate enum Inner {}\npublic struct Shown {}\n")})
    entry = Headrace(str(hidden)).project_map["files"][0]
    assert entry["exported_types"] == [["Hidden", "private"], ["Inner", "fileprivate"], ["Shown", "public"]]
    assert "gated_types" not in entry



def test_readme_states_that_a_generic_parameter_in_an_extension_of_its_type_is_referenced(tmp_path):
    """R3-1 (accepted as a limitation): the exclusion of a generic parameter is scoped to the declaration that
    introduces it, so `T` in `extension Box` of `struct Box<T>` counts as a referenced name and can link"""
    assert ("A generic parameter is left out of the referenced names only within the declaration that introduces it, "
            "so one used in an extension of its type (`struct Box<T>` and then `extension Box { ... T ... }`, in the "
            "same file or another) counts as a referenced name and links the file to a visible type of that name."
            ) in _limitations()
    assert "a generic parameter name only within the declaration that introduces it (its signature and body)" in \
        CHANGELOG.replace("\n", " ")
    from headrace.swift_symbols import referenced_names
    assert referenced_names("struct Box<T> { let t: T }\nextension Box { func get() -> T { t } }\n") == ["T"]
    assert referenced_names("struct Box<T> { let t: T; func get() -> T { t } }\n") == []
    root = _write(tmp_path / "ext", {
        "Package.swift": MANIFEST,
        "Sources/App/Box.swift": "struct Box<T> { let t: T }\nextension Box { func get() -> T { t } }\n",
        "Sources/App/Pair.swift": "struct Pair<T> { let t: T; func get() -> T { t } }\n",
        "Sources/App/T.swift": "struct T {}\n"})
    assert _import_links(root) == {("Sources/App/Box.swift", "Sources/App/T.swift")}

def test_api_documents_swift_packages(tmp_path):
    """D-9, B-6, B-7 (Addenda 5 and 6): the model records `exclude` and `sources` per target and fills `exported`;
    the example is the model of a scan of the one-target package it describes"""
    assert '"swift_packages": {"packages": {".": {"name": "App", "products": {}, "targets": {"App": {"kind": "target", ' \
           '"path": "Sources/App", "dependencies": [], "exclude": [], "sources": null, "test": false, "exported": []}}}},' \
        in API
    assert ("`dependencies` (as written, a product as `product:<package>/<name>`), `exclude` and `sources` (the paths "
            "of the manifest's `exclude:` and `sources:` arguments, project-relative and sorted, `sources` null when "
            "the target lists none), `test`, and `exported`") in _line(API, "`swift_packages` is the module model")
    paragraph = _line(API, "`swift_packages` is the module model")
    for phrase in ("read from the `Package.swift` manifests found on the way from each scanned `.swift` file up to the "
                   "project root (with the `Package@swift-*.swift` variants of each, read as one union in which "
                   "the first declaration of a target wins, `Package.swift` first, then the variants from the newest "
                   "Swift version down)",
                   "(`target`, `executableTarget`, `testTarget`, `macro`, `plugin`, `systemLibrary`, `binaryTarget`, "
                   "or `conventional` for a target of SwiftPM's conventions)",
                   "`files` maps each scanned `.swift` file to its module, `<package dir>/<target>` (`./App`)",
                   "and `\"\"` for the files directly in the root of such a repository",
                   "every scan result carries it, built again on every scan, and it is empty when the scan holds no "
                   "`.swift` file"):
        assert phrase in paragraph, phrase
    # R2B-6 (Addendum 7): the directories that hold an Xcode project, present only when there is one
    assert ("`xcode` (present only when it is not empty) lists the directories below the root that hold an "
            "`*.xcodeproj` or `*.xcworkspace`, so that a file being written as the first file of a new app folder "
            "takes that folder's module") in paragraph
    import json
    example = API[API.index('"swift_packages": {"packages"') + len('"swift_packages": '):]
    example = example[:example.index("   # Swift: the module model")].rstrip().rstrip(",")
    root = _write(tmp_path, {"Package.swift": _package("App", '.target(name: "App")'),
                             "Sources/App/Order.swift": "struct Order {}\n"})
    assert json.loads(example) == Headrace(str(root)).project_map["swift_packages"]


def test_api_swift_packages_are_in_every_scan(tmp_path):
    swift = _write(tmp_path / "swift", {"Package.swift": MANIFEST, "Sources/App/Order.swift": "struct Order {}\n"})
    model = Headrace(str(swift)).project_map["swift_packages"]
    assert model["files"] == {"Sources/App/Order.swift": "./App"}
    assert model["packages"]["."]["name"] == "App"
    assert model["packages"]["."]["targets"]["App"]["kind"] == "target"
    python = _write(tmp_path / "python", {"pyproject.toml": "\n", "a.py": "x = 1\n"})
    assert not Headrace(str(python)).project_map["swift_packages"].get("files")


def test_api_documents_the_swift_modules():
    paragraph = _line(API, "`headrace.swift_symbols` holds the Swift recognizer.")
    for phrase in ("`swift_symbols(code)` returns a `SwiftSymbols` with `types`, `functions`, `constants`, `imports`, "
                   "`comments`, and `generic_names` (a `GenericNames` tuple of the generic parameter names the file "
                   "declares, whose `scopes` hold the first and last offset and the names of each declaration that "
                   "introduces them)",
                   "`own_names(symbols, declared=None)` the names a file declares that `referenced_names` leaves out "
                   "(its types, constants, and enum cases; a generic parameter name is left out only within the "
                   "declaration that introduces it, through the `scopes` of `generic_names`)",
                   "`SwiftFunction` (the full name with argument labels, such as `parse(_:into:)`, the base name, line, "
                   "kind: `func`, `init`, `deinit`, `subscript`, `local`, or `operator`",
                   "`is_swift_test_path(path)` applies the Swift path rule of section 6 of CONFIG.md"):
        assert phrase in paragraph, phrase
    # A-8: the fields of the record, and the names a file declares
    from headrace.swift_symbols import own_names
    assert set(swift_symbols("struct A {}").__class__._fields) == {"types", "functions", "constants", "imports",
                                                                   "comments", "generic_names", "cuts"}
    # line K16 Qt: the record of where the walk reached the limit of #if nesting, documented in its own sentence
    assert "`SwiftSymbols.cuts` holds the record of where the walk reached the limit of `#if` nesting" in paragraph
    assert {"A", "E", "K", "S"} <= own_names(swift_symbols("enum E { case A }\nlet K = 1\nstruct S<T> {}\n"))
    # R2B-5 (Addendum 7): a generic parameter name is no own name of the file; its scope is in generic_names.scopes
    generic = swift_symbols("struct S<T> {}\n")
    assert "T" not in own_names(generic) and generic.generic_names.scopes[0][2] == ("T",)
    # an #else directly after an #if that is not a single os(X) records else
    assert swift_symbols("#if DEBUG\n#else\nstruct B {}\n#endif\n").types[0].gates == ((1, 1, "else"),)
    assert own_names(swift_symbols("struct S {}\nlet K = 1\n"), declared=["D"]) == {"D", "K"}
    index = _line(API, "`headrace.swift_packages` holds the Swift module model and index.")
    for phrase in ("`SwiftModuleIndex(model, entries=(), imports=None)`", "`module_of(path)`", "`package_of(path)`",
                   "`is_test(path)`", "`visible(importer)`", "`sees(a, b)`", "`compile_together(a, b)`",
                   "`tested_by(path)`", "`test_modules`",
                   "`links(importer, imports=None, names=None, qualified=None, declared=None, calls=None, "
                   "functions=None, implicit=None, own=None)`",
                   "`SwiftLink`", "`project_swift_packages(project_map, root)`",
                   # review round 1, docs M1: a link carries a type's or a free function's name, never a member's
                   "the name of the type or free function, the module, and the files"):
        assert phrase in index, phrase
    from headrace import swift_packages
    for name in ("module_of", "package_of", "is_test", "visible", "sees", "compile_together", "tested_by"):
        assert hasattr(swift_packages.SwiftModuleIndex, name), name
    assert callable(swift_packages.swift_package_model) and callable(swift_packages.project_swift_packages)


def test_api_swift_example_runs():
    block = API[API.index("from headrace.swift_symbols import is_swift_test_path, swift_symbols"):]
    block = block[:block.index("```")]
    namespace = {}
    lines = [line.split("#")[0].rstrip() for line in block.splitlines()]
    exec("\n".join(line for line in lines if line.startswith(("from ", "symbols ="))), namespace)
    symbols = namespace["symbols"]
    assert [i.path for i in symbols.imports] == ["testable:Core"]
    assert [(f.name, f.kind, f.container_kind) for f in symbols.functions] == [
        ("deinit", "deinit", "struct"), ("parse(_:into:)", "func", "struct"), ("total()", "func", "extension")]
    assert [(c.name, c.kind) for c in symbols.constants] == [("admin", "case"), ("guest", "case"), ("maxLines", "static")]
    assert '# [("deinit", "deinit", "struct"), ("parse(_:into:)", "func", "struct"), ("total()", "func", "extension")]' \
        in block


def test_api_module_index_names_are_real():
    from headrace import swift_packages
    assert hasattr(swift_packages.SwiftModuleIndex, "links") and hasattr(swift_packages, "SwiftLink")
    # D-20: the resolution names of the index and the modifiers of a function record
    index = _line(API, "`headrace.swift_packages` holds the Swift module model and index.")
    assert ("`targets(path, importer)` gives the files one import of the importer links to and "
            "`implicit_targets(importer)` the files of its own module it links to through no import, "
            "`locate(name, importer=\"\")` the files an import names whatever the importer references, and "
            "`is_external(path, importer=\"\", links=None)` says whether an import names a module outside the "
            "project (section 2 of CONFIG.md") in index
    for name in ("targets", "implicit_targets", "locate", "is_external"):
        assert callable(getattr(swift_packages.SwiftModuleIndex, name)), name
    assert "whether it has a body, attributes, modifiers, access level" in _line(
        API, "`headrace.swift_symbols` holds the Swift recognizer.")
    assert "modifiers" in swift_symbols("func f() {}").functions[0]._fields


def test_api_names_the_manifest_filter_of_the_walk(tmp_path):
    """R-4: walk_source_files leaves the manifests out of a walk by extension unless asked"""
    from headrace.scanner import walk_source_files
    assert ("When `extensions` is given, `walk_source_files` leaves out minified JavaScript and, unless "
            "`swift_manifests=True`, the Swift package manifests (`Package.swift` and `Package@swift-*.swift`); "
            "`swift_manifests` defaults to true when `extensions` names `Package.swift` itself.") in API
    root = _write(tmp_path, {"Package.swift": MANIFEST, "Package@swift-5.9.swift": MANIFEST, "A.swift": "",
                             "a.min.js": "", "b.js": ""})
    assert walk_source_files(root, {".swift", ".js"}, gitignore=None) == ["A.swift", "b.js"]
    assert walk_source_files(root, {".swift"}, swift_manifests=True, gitignore=None) == ["A.swift", "Package.swift",
                                                                          "Package@swift-5.9.swift"]
    assert walk_source_files(root, {"Package.swift"}, gitignore=None) == ["Package.swift"]


def test_api_skipped_checks_quote_the_swift_sentences():
    block = _section(API, "### CheckResult")
    assert f"- `{OUTSIDE_NOTE}`: the file is a `.swift` file of a project whose language is not `swift`" in block
    assert f"- \"{SWIFT_MANIFEST_NOTE}\": the file is a Swift package manifest" in block
    assert f"- `{INSTALL_NOTE}`: a Swift file with functions that have a body" in block
    assert f"- \"{UNREADABLE_NOTE}\": a Swift file with syntax the grammar of the extra does not read" in block
    assert ("- `function length for <Language> (the tree-sitter extra is installed, but its <Language> grammar could "
            "not be loaded: <reason>)`") in block
    assert ("\"tree-sitter 0.25 or newer is required\" when the installed `tree-sitter` rejects the grammar's language "
            "version, and the loader's error otherwise, with the language's label in place of `<Language>` (`Swift` "
            "for a Swift file)") in block
    assert ("or whose name ends in `.generated.swift`, `+Generated.swift`, `.pb.swift`, or `.grpc.swift` (see section 3 "
            "of CONFIG.md)") in block
    # D-16: the closing sentence names the C# and Swift notes of non-source files, in the order of the list
    assert ("a `.php` file of a project whose language is not `php`, a `.cs` file of a project whose language is not "
            "`csharp`, or a `.swift` file of a project whose language is not `swift`, which the third to the eighth "
            "states, or is a Swift package manifest, which the ninth states.") in block
    items = [line for line in block.splitlines() if line.startswith(("- \"", "- `"))]
    assert items[7].startswith(f"- `{OUTSIDE_NOTE}`") and items[8].startswith(f"- \"{SWIFT_MANIFEST_NOTE}\"")


def test_api_scan_scope_and_template_name_swift(tmp_path):
    assert ("`Pods` next to a `Podfile` and `Carthage` next to a `Cartfile` are skipped at any depth with or without "
            "`root` as well, unless the directory holds such a file of its own, and so are `DerivedData` and "
            "`xcuserdata` by name and the documentation catalogs (`*.docc`) by their suffix") in API
    assert should_skip_dir(str(tmp_path / "x"), "Guide.docc", gitignore=None)
    assert "jvm_standard, go_standard, csharp_standard, swift_standard, r_standard, r_package, etc." in API
    assert "and `swift_standard` (\"Swift standard - follows the Swift API Design Guidelines\")" in API
    template = next(t for t in RuleUI.TEMPLATES if t.name == "swift_standard")
    assert template.description == "Swift standard - follows the Swift API Design Guidelines"
    assert template.naming_language == "swift" and template.config == {}
    assert should_skip_dir(str(tmp_path / "x"), "DerivedData", gitignore=None)
