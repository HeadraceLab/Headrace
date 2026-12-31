"""The literal Package.swift reader (swift_packages.read_package_manifest, design 2.3, D3, findings 25 and 26): the
masked manifest is read once as tokens with one bracket-pair pass; the package name: of the Package( call, every
target call (.target, .executableTarget, .testTarget, .macro, .plugin without targets:, .systemLibrary,
.binaryTarget, also Target.-qualified) inside targets: or an appending statement (package.targets.append, +=; B-4)
and every product call (.library, .executable, .plugin with targets:) wherever it stands, unless it lies inside
another target or product call (a dependency .target(name:) or a plugin usage); inside each call name:, path:,
exclude:, sources:, dependencies: and, for products, targets:, each read only when it is a string literal or an
array; every #if branch is read; nothing is evaluated."""
from headrace.swift_packages import read_package_manifest

ARGUMENT_PARSER = '''// swift-tools-version:5.7
import PackageDescription

var package = Package(
  name: "swift-argument-parser",
  products: [
    .library(
      name: "ArgumentParser",
      targets: ["ArgumentParser"]),
    .plugin(
      name: "GenerateManual",
      targets: ["GenerateManual"]),
  ],
  dependencies: [],
  targets: [
    .target(
      name: "ArgumentParser",
      dependencies: ["ArgumentParserToolInfo"],
      exclude: ["CMakeLists.txt"]),
    .plugin(
      name: "GenerateManual",
      capability: .command(
        intent: .custom(verb: "generate-manual", description: "Generate a manual.")),
      dependencies: ["generate-manual"]),
    .executableTarget(
      name: "roll",
      dependencies: ["ArgumentParser"],
      path: "Examples/roll"),
    .testTarget(
      name: "ArgumentParserUnitTests",
      dependencies: ["ArgumentParser", .target(name: "ArgumentParserToolInfo")],
      exclude: ["CMakeLists.txt", "Snapshots"]),
  ]
)

#if os(macOS)
package.targets.append(contentsOf: [
  .executableTarget(
    name: "count-lines",
    dependencies: ["ArgumentParser"],
    path: "Examples/count-lines"),
])
#endif
'''


def _target(kind, path=None, dependencies=(), exclude=(), sources=None):
    return {"kind": kind, "path": path, "dependencies": list(dependencies), "exclude": list(exclude),
            "sources": sources}


def test_the_package_name_targets_products_and_appended_targets():
    """Mutant: read only the targets inside the Package( call (count-lines, appended under #if, vanishes)"""
    read = read_package_manifest(ARGUMENT_PARSER)
    assert read["name"] == "swift-argument-parser"
    assert read["products"] == {"ArgumentParser": ["ArgumentParser"], "GenerateManual": ["GenerateManual"]}
    assert read["targets"] == {
        "ArgumentParser": _target("target", dependencies=["ArgumentParserToolInfo"], exclude=["CMakeLists.txt"]),
        "GenerateManual": _target("plugin", dependencies=["generate-manual"]),
        "roll": _target("executableTarget", "Examples/roll", ["ArgumentParser"]),
        "ArgumentParserUnitTests": _target("testTarget", None, ["ArgumentParser", "target:ArgumentParserToolInfo"],
                                           ["CMakeLists.txt", "Snapshots"]),
        "count-lines": _target("executableTarget", "Examples/count-lines", ["ArgumentParser"]),
    }


def test_every_target_kind_and_the_target_qualifier():
    """Mutant: drop one kind from the list of target calls"""
    text = '''let package = Package(name: "K", targets: [
        .target(name: "A"), .executableTarget(name: "B"), .testTarget(name: "C"), .macro(name: "D"),
        .plugin(name: "E", capability: .buildTool()), .systemLibrary(name: "F", pkgConfig: "f"),
        .binaryTarget(name: "G", path: "G.xcframework"), Target.target(name: "H"),
        PackageDescription.Target.executableTarget(name: "I")])'''
    kinds = {name: target["kind"] for name, target in read_package_manifest(text)["targets"].items()}
    assert kinds == {"A": "target", "B": "executableTarget", "C": "testTarget", "D": "macro", "E": "plugin",
                     "F": "systemLibrary", "G": "binaryTarget", "H": "target", "I": "executableTarget"}


def test_dependency_forms_are_recorded_as_written_and_other_items_are_skipped():
    """Mutant: record a non-literal item (swiftAtomics, a let helper) as a dependency; or drop the product form"""
    text = '''let swiftAtomics: Target.Dependency = .product(name: "Atomics", package: "swift-atomics")
    let package = Package(name: "nio", targets: [
        .target(name: "NIOCore", dependencies: [
            "NIOConcurrencyHelpers", .target(name: "CNIOLinux", condition: .when(platforms: [.linux])),
            .byName(name: "_NIOBase64"), .product(name: "Collections", package: "swift-collections"),
            .product(name: "Logging"), swiftAtomics, helper("x"),
        ]),
    ])'''
    target = read_package_manifest(text)["targets"]["NIOCore"]
    assert target["dependencies"] == ["NIOConcurrencyHelpers", "target:CNIOLinux", "byName:_NIOBase64",
                                      "product:swift-collections/Collections", "product:/Logging"]
    # The helper's .product( call outside every target is no target or product either
    assert set(read_package_manifest(text)["targets"]) == {"NIOCore"}


def test_a_target_call_inside_a_target_is_a_dependency_and_a_plugin_usage_no_target():
    """Mutant: record every target call wherever it stands, nested ones included (CNIOLinux becomes a target)"""
    text = '''let package = Package(name: "x", targets: [
        .target(name: "A", dependencies: [.target(name: "B")], plugins: [.plugin(name: "Lint", package: "lint")]),
        .testTarget(name: "ATests", dependencies: [.target(name: "A")]),
    ])'''
    assert sorted(read_package_manifest(text)["targets"]) == ["A", "ATests"]


def test_a_plugin_call_with_targets_is_a_product_and_without_one_a_target():
    """Mutant: read every .plugin( as a target (the product GenerateManual becomes a second target record)"""
    read = read_package_manifest(ARGUMENT_PARSER)
    assert read["products"]["GenerateManual"] == ["GenerateManual"]
    assert read["targets"]["GenerateManual"]["kind"] == "plugin"
    text = '''let package = Package(name: "p", products: [.executable(name: "tool", targets: ["Tool"]),
        .library(name: "Lib", type: .dynamic, targets: ["A", "B"])])'''
    assert read_package_manifest(text) == {"name": "p", "products": {"tool": ["Tool"], "Lib": ["A", "B"]},
                                           "targets": {}}


def test_path_exclude_and_sources_are_read_when_literal():
    """Mutant: take the first string of a non-literal value (exclude: flag ? [] : [...] or a concatenation)"""
    text = '''let package = Package(name: "x", targets: [
        .target(name: "A", path: "Source", exclude: ["Info.plist", "Test Data"], sources: ["Core", "Extra.swift"]),
        .target(name: "B", path: "Sources/" + name, exclude: includePrivacyManifest ? [] : ["PrivacyInfo.xcprivacy"]),
        .target(name: "C", path: base, sources: ["a"] + more),
    ])'''
    targets = read_package_manifest(text)["targets"]
    assert targets["A"] == _target("target", "Source", exclude=["Info.plist", "Test Data"],
                                   sources=["Core", "Extra.swift"])
    assert targets["B"] == _target("target") and targets["C"] == _target("target")


def test_a_target_whose_name_is_no_literal_is_not_recorded():
    """Mutant: record a target under the text of its non-literal name"""
    text = '''let package = Package(name: "x", targets: [
        .target(name: targetName), .target(name: "Lit\\(suffix)"), .target(name: "Ok")])'''
    assert list(read_package_manifest(text)["targets"]) == ["Ok"]


def test_every_if_branch_is_read_and_the_first_declaration_of_a_name_wins():
    """Mutant: read only the #if branch (the #else target vanishes); or let a later declaration replace the first"""
    text = '''let package = Package(name: "x", targets: [
        #if os(Linux)
        .target(name: "Platform", path: "Linux", dependencies: ["A"]),
        .target(name: "LinuxOnly"),
        #elseif os(Windows)
        .target(name: "Platform", path: "Windows"),
        #else
        .target(name: "DarwinOnly", dependencies: [
            "A",
            #if canImport(Foundation)
            "B",
            #endif
        ]),
        #endif
    ])'''
    targets = read_package_manifest(text)["targets"]
    assert sorted(targets) == ["DarwinOnly", "LinuxOnly", "Platform"]
    assert targets["Platform"]["path"] == "Linux"
    assert targets["DarwinOnly"]["dependencies"] == ["A", "B"]


def test_comments_strings_and_traits_are_not_read():
    """Mutant: tokenize the raw text (a target call in a comment or a string is recorded)"""
    text = '''// .target(name: "Commented")
    /* .target(name: "Block") */
    let note = ".target(name: \\"InString\\")"
    let package = Package(name: "vapor", traits: [.trait(name: "WebSockets"), .default(enabledTraits: ["X"])],
        targets: [.target(name: "Vapor", dependencies: [
            .product(name: "NIOWebSocket", package: "swift-nio", condition: .when(traits: ["WebSockets"]))])])'''
    read = read_package_manifest(text)
    assert list(read["targets"]) == ["Vapor"]
    assert read["targets"]["Vapor"]["dependencies"] == ["product:swift-nio/NIOWebSocket"]


def test_raw_strings_names_with_spaces_and_a_first_line_import():
    """Mutant: take string text from the masked source (every name reads as blanks)"""
    text = '''import CompilerPluginSupport
import PackageDescription
let package = Package(name: #"My "Pkg""#, targets: [.target(name: "A", exclude: ["Test Data"])])'''
    read = read_package_manifest(text)
    assert read["name"] == 'My "Pkg"' and read["targets"]["A"]["exclude"] == ["Test Data"]


def test_unbalanced_parentheses_keep_the_targets_complete_so_far():
    """Mutant: give up on the whole manifest at the first unbalanced parenthesis. B's missing ) is taken from the
    Package( call, so B holds C (a call inside a target is no target) and Package( and targets: [ stay open"""
    text = '''let package = Package(name: "x", targets: [
        .target(name: "A", path: "a"),
        .target(name: "B", dependencies: ["A"],
        .target(name: "C"),
    ])'''
    read = read_package_manifest(text)
    assert read["name"] == "x" and list(read["targets"]) == ["A", "B"]
    assert read["targets"]["B"]["dependencies"] == ["A"]
    # A call left open to the end of the file is not read
    read = read_package_manifest('let package = Package(name: "y", targets: [.target(name: "A"), .target(name: "B"')
    assert read["name"] == "y" and list(read["targets"]) == ["A"]


def test_an_empty_targets_list_and_text_without_a_package():
    """TCA's Examples/Package.swift declares targets: []"""
    assert read_package_manifest('let package = Package(name: "Examples", products: [], targets: [])') == {
        "name": "Examples", "products": {}, "targets": {}}
    assert read_package_manifest("") == {"name": "", "products": {}, "targets": {}}
    assert read_package_manifest("func f() { .target(") == {"name": "", "products": {}, "targets": {}}


def test_a_manifest_above_the_size_cap_reads_as_empty():
    """Mutant: drop the 1 MB cap"""
    text = 'let package = Package(name: "big", targets: [.target(name: "A")])\n' + "// x\n" * (1 << 18)
    assert len(text) > 1 << 20
    assert read_package_manifest(text) == {"name": "", "products": {}, "targets": {}}


def test_nesting_beyond_the_bound_ends_the_read():
    """Mutant: an unbounded bracket stack (the read goes on past the bound and records Late)"""
    text = 'let package = Package(name: "deep", targets: [.target(name: "Early")])\nlet x = ' + "(" * 300 + \
        '\nlet more = [.target(name: "Late")]\n'
    read = read_package_manifest(text)
    assert read["name"] == "deep" and list(read["targets"]) == ["Early"]


def test_targets_are_read_only_from_targets_and_the_appending_statements():
    """B-4 (Addendum 6): a .target(name:) dependency in a let helper before or after Package( is no target and never
    shadows the real one; targets come from Package('s targets: and from package.targets.append(contentsOf:),
    .append(...) and targets += [...] after it"""
    text = '''let deps: [Target.Dependency] = [.target(name: "Core"), .product(name: "X", package: "x")]
    let package = Package(name: "p", targets: [
        .executableTarget(name: "Core", dependencies: ["Util"], path: "Code"),
        .target(name: "Util"),
    ])
    let more: [Target.Dependency] = [.target(name: "Util"), .target(name: "Helper")]
    package.targets.append(.target(name: "One"))
    package.targets.append(contentsOf: [.target(name: "Two", dependencies: deps)])
    package.targets += [.testTarget(name: "Three", dependencies: [.target(name: "Core")])]
    let unused = [.target(name: "Stray")]'''
    targets = read_package_manifest(text)["targets"]
    assert list(targets) == ["Core", "Util", "One", "Two", "Three"]
    assert targets["Core"] == _target("executableTarget", "Code", ["Util"])
    assert targets["Three"]["kind"] == "testTarget"


def test_an_if_between_two_arguments_of_one_call_reads_both_branches():
    """B-5: dependencies: ["X"] #else dependencies: ["Y"] with no comma between them (the union of the branches,
    repeated labels merged)"""
    text = '''let package = Package(name: "p", targets: [
        .target(name: "A",
            #if os(Linux)
            dependencies: ["X"], exclude: ["L"]
            #else
            dependencies: ["Y", "X"], exclude: ["D"]
            #endif
        ),
        .target(name: "B", path: "b"),
    ])'''
    targets = read_package_manifest(text)["targets"]
    assert targets["A"]["dependencies"] == ["X", "Y"]
    assert targets["A"]["exclude"] == ["L", "D"]
    assert targets["B"]["path"] == "b"


def test_a_target_bound_in_a_let_or_var_is_read_in_place():
    """Follow-up item 11: a bare identifier item of targets: (or of an appending statement) that names a top-level
    let or var bound to a target call is read as that declaration at the identifier's place, so the first
    declaration of a name still wins in reading order (mutants: no bindings; bindings read where they stand)"""
    text = '''let core = Target.target(name: "Core", path: "Code", dependencies: ["Util"])
    var util: Target = .target(name: "Util")
    let tests: PackageDescription.Target = .testTarget(name: "CoreTests", dependencies: ["Core"])
    let early = .target(name: "App", path: "Early")
    let package = Package(name: "p", targets: [
        .target(name: "App"), core, util,
    ])
    package.targets.append(tests)
    package.targets += [early]
    let unused = Target.target(name: "Stray")'''
    targets = read_package_manifest(text)["targets"]
    assert list(targets) == ["App", "Core", "Util", "CoreTests"]
    assert targets["App"] == _target("target")
    assert targets["Core"] == _target("target", "Code", ["Util"])
    assert targets["CoreTests"] == _target("testTarget", dependencies=["Core"])


def test_targets_naming_a_bound_array_reads_that_array():
    """Follow-up item 11: targets: arr (and append(contentsOf: arr), += arr) naming a top-level array binding reads
    that array as a targets: array, its bare identifiers included, at the place of its name; an array no targets: names
    stays unread"""
    text = '''let extra = [.target(name: "Extra"), .target(name: "Main", path: "Late")]
    let one = Target.target(name: "One")
    let all: [Target] = [.target(name: "Main", dependencies: [.target(name: "Dep")]), one]
    let more = [.testTarget(name: "MainTests")]
    let unused = [.target(name: "Stray")]
    let package = Package(name: "p", targets: all)
    package.targets.append(contentsOf: more)
    package.targets += extra'''
    targets = read_package_manifest(text)["targets"]
    assert list(targets) == ["Main", "One", "MainTests", "Extra"]
    # The array named last is read last, wherever it is bound
    assert targets["Main"]["path"] is None


def test_the_first_binding_wins_and_bindings_in_if_branches_are_read():
    """Follow-up item 11: every #if branch is read, so a name bound in two branches takes its first binding; a
    reassignment (no let or var) is not read; a binding inside a function or closure is not top-level"""
    text = '''#if os(Linux)
    let core = Target.target(name: "CoreLinux")
    #else
    let core = Target.target(name: "CoreOther")
    #endif
    var later = Target.target(name: "Later")
    later = .target(name: "Reassigned")
    func make() -> Target { let inner = Target.target(name: "Inner"); return inner }
    let package = Package(name: "p", targets: [core, later, inner])'''
    assert list(read_package_manifest(text)["targets"]) == ["CoreLinux", "Later"]


def test_a_binding_that_is_no_single_target_call_is_not_read():
    """Follow-up item 11: one level of indirection only: a binding to another binding, to a call of a helper or
    to a product is no target; a bound .plugin( with targets: is a product, as written in place"""
    text = '''let a = Target.target(name: "A")
    let b = a
    let c = makeTarget("C")
    let d = Product.library(name: "D", targets: ["A"])
    let e = .plugin(name: "E", capability: .buildTool())
    let f = .plugin(name: "F", targets: ["A"])
    let package = Package(name: "p", targets: [b, c, d, e, f])'''
    # review round 1, tdd L12: f, a bound .plugin( with targets:, is a product (mutant: read as a target binding)
    assert list(read_package_manifest(text)["targets"]) == ["E"]


def test_dependencies_naming_a_bound_array_read_that_array():
    """Leftover row 15: dependencies: deps, one identifier naming a top-level array binding, reads that array as the
    dependencies written in place; one level only (a binding of a binding, an expression stay unread)"""
    text = '''let deps: [Target.Dependency] = ["Core", .product(name: "Log", package: "log")]
    let same = deps
    let package = Package(name: "p", targets: [
        .target(name: "Core"),
        .target(name: "App", dependencies: deps),
        .target(name: "Alias", dependencies: same),
        .target(name: "Sum", dependencies: deps + ["Core"]),
    ])'''
    targets = read_package_manifest(text)["targets"]
    assert targets["App"]["dependencies"] == ["Core", "product:log/Log"]
    assert targets["Alias"]["dependencies"] == []
    assert targets["Sum"]["dependencies"] == []


def test_a_name_bound_to_an_array_in_several_if_branches_takes_its_first_binding():
    """Review L2: a top-level array bound in #if and #else branches is read from the first branch, for dependencies:
    (leftover row 15) as for targets: (follow-up item 11) (mutant: a later array binding replaces an earlier one)"""
    text = '''#if os(Linux)
    let deps: [Target.Dependency] = ["Core"]
    let all = [.target(name: "Core"), .target(name: "App", dependencies: deps)]
    #else
    let deps: [Target.Dependency] = ["Other"]
    let all = [.target(name: "Mac")]
    #endif
    let package = Package(name: "p", targets: all)'''
    targets = read_package_manifest(text)["targets"]
    assert list(targets) == ["Core", "App"]
    assert targets["App"]["dependencies"] == ["Core"]


def test_a_bound_dependencies_value_ends_at_a_label_in_the_next_if_branch():
    """Review L3: dependencies: deps in one #if branch and dependencies: [...] in the next, without a comma between
    them, are two arguments, both read whatever their order (mutant: an identifier ends no value, so the bound value
    swallows the next label or is swallowed)"""
    head = 'let deps: [Target.Dependency] = ["Core"]\nlet package = Package(name: "p", targets: [.target(name: "App",\n'
    for first, second, expected in (("deps", '["B"]', ["Core", "B"]), ('["B"]', "deps", ["B", "Core"])):
        text = f"{head}#if os(Linux)\ndependencies: {first}\n#else\ndependencies: {second}\n#endif\n)])\n"
        assert read_package_manifest(text)["targets"]["App"]["dependencies"] == expected
    # Within one branch an identifier followed by a label is no new argument: a ternary stays one value
    text = ('let sources = ["a.swift"]\nlet package = Package(name: "p", targets: [.target(name: "App", '
            'exclude: flag ? sources : [])])\n')
    assert read_package_manifest(text)["targets"]["App"]["sources"] is None
