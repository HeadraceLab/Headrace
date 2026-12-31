"""Swift import resolution through the module index (swift_packages.SwiftModuleIndex, design 2.3, D4, D5, D10, D11,
D16, O-2, O-3, O-9, O-10, findings 22, 24, 25).

visible(importer) is the importer's module, its dependencies transitively (products of scanned packages included) and
the modules those re-export (@_exported import), closed per strongly connected component; a package's implicit module
sees nothing but itself; an Xcode-only module sees every module of the repository. links(importer):
- implicit same-module links: the other files of the importer's module declaring a top-level type (not an
  extension, not private or fileprivate) whose name the importer references;
- import M, @testable import M and @_exported import M: the files of the visible module named M declaring such a
  type the importer references;
- import struct M.T (class, enum, protocol, typealias): the files of M declaring T; import func M.f: the files whose
  top_level_functions hold f; import var and import let: nothing;
- a qualified reference Q.N adds N (and Q) only when Q is a visible module name or a type of the importer's module;
- a file that is not test code never links to test code, in every clause.
The own rule: a module name is the project's own when a target of a scanned package or an Xcode-only directory
module of that name holds a .swift file; everything else (Foundation, Darwin.C, a C target) is external."""
import pytest

from headrace.swift_packages import SwiftModuleIndex
from headrace.sync import ImportResolver, ResolutionContext


def _target(kind="target", path="", dependencies=(), test=False, exported=()):
    return {"kind": kind, "path": path, "dependencies": list(dependencies), "test": test, "exported": list(exported)}


MODEL = {
    "packages": {
        # Kit is a local dependency (.package(path: "Kit")): its products are reached through it (multi-language
        # design, section 6)
        ".": {"name": "App", "products": {}, "local_dependencies": ["Kit"], "targets": {
            "Domain": _target(path="Sources/Domain"),
            "Data": _target(path="Sources/Data", dependencies=["Domain", "product:Kit/KitCore"]),
            "UI": _target(path="Sources/UI", dependencies=["target:Data"]),
            "CNIOLinux": _target(path="Sources/CNIOLinux"),
            "AppTests": _target("testTarget", "Tests/AppTests", ["byName:UI", "CNIOLinux"], True),
        }},
        "Kit": {"name": "Kit", "products": {"KitCore": ["KitCore"]}, "targets": {
            "KitCore": _target(path="Kit/Sources/KitCore"),
            "KitPrivate": _target(path="Kit/Sources/KitPrivate"),
        }},
    },
    "files": {
        "Sources/Domain/User.swift": "./Domain", "Sources/Domain/Order.swift": "./Domain",
        "Sources/Domain/User+Codable.swift": "./Domain", "Sources/Domain/Secret.swift": "./Domain",
        "Sources/Domain/UserSpec.swift": "./Domain",
        "Sources/Data/Repo.swift": "./Data", "Sources/UI/View.swift": "./UI",
        "Tests/AppTests/ViewTests.swift": "./AppTests", "Tests/AppTests/Fake.swift": "./AppTests",
        "Kit/Sources/KitCore/Log.swift": "Kit/KitCore", "Kit/Sources/KitPrivate/Hidden.swift": "Kit/KitPrivate",
        "Scripts/gen.swift": "./",
    },
}


def _entry(path, types=(), names=(), imports=(), functions=(), qualified=()):
    return {"path": path, "top_level_types": [list(item) if isinstance(item, tuple) else [item, "public"]
                                              for item in types],
            "referenced_names": list(names), "qualified_references": [list(pair) for pair in qualified],
            "imports": list(imports), "top_level_functions": list(functions)}


ENTRIES = [
    _entry("Sources/Domain/User.swift", ["User"], ["Order", "String"]),
    _entry("Sources/Domain/Order.swift", ["Order"], ["User", "Secret"], functions=["total"]),
    _entry("Sources/Domain/User+Codable.swift", [], ["User", "Codable"]),
    _entry("Sources/Domain/Secret.swift", [("Secret", "fileprivate")], []),
    _entry("Sources/Domain/UserSpec.swift", ["UserFixture"], ["User"]),
    _entry("Sources/Data/Repo.swift", ["Repo"], ["User", "Log", "UserFixture", "Hidden"],
           ["Domain", "Foundation", "KitCore", "KitPrivate", "CNIOLinux", "Darwin.C"]),
    _entry("Sources/UI/View.swift", ["View"], ["Repo", "User"], ["Data", "Domain", "struct:Data.Repo"]),
    _entry("Tests/AppTests/ViewTests.swift", ["ViewTests"], ["View", "Fake", "User", "Repo"],
           ["XCTest", "testable:UI", "Domain"]),
    _entry("Tests/AppTests/Fake.swift", ["Fake"], []),
    _entry("Kit/Sources/KitCore/Log.swift", ["Log"], []),
    _entry("Kit/Sources/KitPrivate/Hidden.swift", ["Hidden"], []),
    _entry("Scripts/gen.swift", ["Gen"], ["User"], ["Domain"]),
]


@pytest.fixture
def index():
    return SwiftModuleIndex(MODEL, ENTRIES)


# ---------- visibility ----------

def test_visible_is_the_module_its_dependencies_transitively_and_products(index):
    """Mutant: direct dependencies only (UI does not see Domain); or a product left unresolved (Data does not see
    KitCore)"""
    assert index.visible("Sources/UI/View.swift") == frozenset({"./UI", "./Data", "./Domain", "Kit/KitCore"})
    assert index.visible("Sources/Data/Repo.swift") == frozenset({"./Data", "./Domain", "Kit/KitCore"})
    assert index.visible("Tests/AppTests/ViewTests.swift") == frozenset(
        {"./AppTests", "./UI", "./Data", "./Domain", "Kit/KitCore", "./CNIOLinux"})


def test_an_implicit_module_sees_the_non_test_targets_of_its_package(index):
    """B-9 = RR-8 (Addendum 6): a package's implicit module sees the non-test targets of its package and of the
    packages nested in it, never a test target (mutant: itself only, the design before the review)"""
    assert index.visible("Scripts/gen.swift") == frozenset(
        {"./", "./Domain", "./Data", "./UI", "./CNIOLinux", "Kit/KitCore", "Kit/KitPrivate"})
    assert not index.sees("Sources/Domain/User.swift", "Scripts/gen.swift")


APPS = {
    "packages": {".": {"name": "tca", "products": {}, "targets": {
        "Core": _target(path="Sources/Core"), "CoreTests": _target("testTarget", "Tests/CoreTests", ["Core"], True)}},
        "Examples": {"name": "Examples", "products": {}, "targets": {}},
        "Examples/Game": {"name": "game", "products": {}, "targets": {
            "GameCore": _target(path="Examples/Game/Sources/GameCore")}},
        "Vendor": {"name": "vendor", "products": {}, "targets": {"Far": _target(path="Vendor/Sources/Far")}}},
    "files": {"Sources/Core/Store.swift": "./Core", "Tests/CoreTests/Fake.swift": "./CoreTests",
              "Examples/Game/Sources/GameCore/Game.swift": "Examples/Game/GameCore",
              "Vendor/Sources/Far/Far.swift": "Vendor/Far",
              "Examples/Cases/SwiftUICases/Root.swift": "Examples/Cases/SwiftUICases/",
              "Examples/Cases/SwiftUICases/Counter.swift": "Examples/Cases/SwiftUICases/",
              "Examples/Cases/UIKitCases/Counter.swift": "Examples/Cases/UIKitCases/",
              "Examples/Cases/SwiftUICasesTests/RootTests.swift": "Examples/Cases/SwiftUICasesTests/"},
}
APP_ENTRIES = [
    _entry("Sources/Core/Store.swift", ["Store", ("Reducer", "package")]),
    _entry("Tests/CoreTests/Fake.swift", ["FakeStore"]),
    _entry("Examples/Game/Sources/GameCore/Game.swift", ["Game"]),
    _entry("Vendor/Sources/Far/Far.swift", ["Far"]),
    _entry("Examples/Cases/SwiftUICases/Root.swift", [("Root", "internal")],
           ["Store", "Reducer", "FakeStore", "Game", "Far", "Counter"], ["Core", "GameCore", "Far"]),
    _entry("Examples/Cases/SwiftUICases/Counter.swift", [("Counter", "internal")], [], ["Core"]),
    _entry("Examples/Cases/UIKitCases/Counter.swift", [("Counter", "internal")], ["Root"], ["SwiftUICases"]),
    _entry("Examples/Cases/SwiftUICasesTests/RootTests.swift", [("RootTests", "internal")], ["Root", "Counter"],
           ["testable:SwiftUICases", "Core"]),
]


def test_app_folders_below_a_package_see_its_libraries_and_each_other():
    """C-1 = RR-5, B-9 = RR-8 (Addenda 5 and 6): an app folder module sees the non-test targets of its package (TCA's
    Examples/Package.swift declares none), of the packages above it and of the packages nested in its package, and
    its sibling folders by name (import <Folder>); a test target and a package nested elsewhere stay unseen; an app
    gets no package access to the library's types (B-2)"""
    index = SwiftModuleIndex(APPS, APP_ENTRIES)
    root = "Examples/Cases/SwiftUICases/Root.swift"
    assert index.visible(root) == frozenset({"Examples/Cases/SwiftUICases/", "./Core", "Examples/Game/GameCore",
                                             "Examples/Cases/UIKitCases/", "Examples/Cases/SwiftUICasesTests/"})
    assert index.module_name("Examples/Cases/SwiftUICases/") == "SwiftUICases" and index.module_name("./") == ""
    assert _links(index, root) == [
        (None, "Counter", "Examples/Cases/SwiftUICases/", ("Examples/Cases/SwiftUICases/Counter.swift",)),
        ("Core", "Store", "./Core", ("Sources/Core/Store.swift",)),
        ("GameCore", "Game", "Examples/Game/GameCore", ("Examples/Game/Sources/GameCore/Game.swift",))]
    # Vendor is no local dependency of Examples: its module is another package's, external (multi-language design,
    # section 6)
    assert index.is_external("Far", root) is True and index.targets("Far", root) == []


def test_import_of_a_sibling_app_folder_is_own_only_through_a_type_it_can_reach():
    """B-3's rule for folder modules: @testable import SwiftUICases reaches its internal types and is own; a plain
    import of a folder that declares no public type the file references is external (string kept)"""
    index = SwiftModuleIndex(APPS, APP_ENTRIES)
    tests = "Examples/Cases/SwiftUICasesTests/RootTests.swift"
    assert _links(index, tests) == [
        ("testable:SwiftUICases", "Counter", "Examples/Cases/SwiftUICases/",
         ("Examples/Cases/SwiftUICases/Counter.swift",)),
        ("testable:SwiftUICases", "Root", "Examples/Cases/SwiftUICases/", ("Examples/Cases/SwiftUICases/Root.swift",))]
    assert not index.is_external("testable:SwiftUICases", tests)
    other = "Examples/Cases/UIKitCases/Counter.swift"
    assert index.targets("SwiftUICases", other) == [] and index.is_external("SwiftUICases", other)


def test_an_xcode_only_directory_named_like_a_framework_is_own_only_through_a_public_type():
    """B-3 (Addendum 6): import Network from a file of the same app reaching only an internal type of the folder
    Network is Apple's framework (external, forbidden_packages sees it); a public type referenced makes it own"""
    model = {"packages": {}, "files": {"Network/APIClient.swift": "Network/", "Screens/Home.swift": "Screens/",
                                       "Kit/Box.swift": "Kit/", "Screens/Shop.swift": "Screens/"}}
    entries = [_entry("Network/APIClient.swift", [("APIClient", "internal")], [], ["Network"]),
               _entry("Kit/Box.swift", ["Box"]),
               _entry("Screens/Home.swift", [], ["NWPathMonitor", "APIClient"], ["Network"]),
               _entry("Screens/Shop.swift", [], ["Box"], ["Kit"])]
    index = SwiftModuleIndex(model, entries)
    assert index.is_external("Network", "Screens/Home.swift") and index.targets("Network", "Screens/Home.swift") == []
    assert index.locate("Network", "Screens/Home.swift") == []  # check_dependency agrees
    assert index.locate("Kit", "Screens/Shop.swift") == ["Kit/Box.swift"]
    assert not index.is_external("Kit", "Screens/Shop.swift")
    assert index.targets("Kit", "Screens/Shop.swift") == ["Kit/Box.swift"]


def test_sees_and_compile_together(index):
    assert index.sees("Sources/UI/View.swift", "Sources/Domain/User.swift")
    assert not index.sees("Sources/Domain/User.swift", "Sources/UI/View.swift")
    assert index.compile_together("Sources/Domain/User.swift", "Sources/Domain/Order.swift")
    assert not index.compile_together("Sources/Domain/User.swift", "Sources/Data/Repo.swift")


def test_a_product_matches_the_package_name_or_directory_without_regard_to_case():
    """Finding 25 (mutant: an exact-case match of the package name)"""
    model = {"packages": {".": {"name": "app", "products": {}, "local_dependencies": ["Kit", "Vendor/tools"],
                                "targets": {
        "A": _target(path="Sources/A", dependencies=["product:KIT/KitCore", "product:tools/Gen"])}},
        "Vendor/tools": {"name": "tool-suite", "products": {"Gen": ["GenCore", "GenExtra"]}, "targets": {
            "GenCore": _target(), "GenExtra": _target()}},
        "Kit": MODEL["packages"]["Kit"]}, "files": {"Sources/A/a.swift": "./A"}}
    assert SwiftModuleIndex(model).visible("Sources/A/a.swift") == frozenset(
        {"./A", "Kit/KitCore", "Vendor/tools/GenCore", "Vendor/tools/GenExtra"})


def test_re_exports_are_followed_through_a_chain_and_a_cycle():
    """D10: an importer of A sees what A re-exports, and what that re-exports (mutant: one level only); a cycle of
    re-exports closes once"""
    targets = {"A": _target(path="A", exported=["B"]), "B": _target(path="B", exported=["C"]),
               "C": _target(path="C", exported=["B"]), "D": _target(path="D", dependencies=["A"])}
    model = {"packages": {".": {"name": "p", "products": {}, "targets": targets}},
             "files": {f"{name}/{name}.swift": f"./{name}" for name in targets}}
    index = SwiftModuleIndex(model)
    assert index.visible("D/D.swift") == frozenset({"./D", "./A", "./B", "./C"})
    assert index.visible("B/B.swift") == frozenset({"./B", "./C"})


def test_re_exports_from_the_entries_when_the_model_records_none():
    targets = {"A": _target(path="A"), "B": _target(path="B"), "D": _target(path="D", dependencies=["A"])}
    model = {"packages": {".": {"name": "p", "products": {}, "targets": targets}},
             "files": {f"{name}/{name}.swift": f"./{name}" for name in targets}}
    index = SwiftModuleIndex(model, [_entry("A/A.swift", imports=["exported:B"])])
    assert index.visible("D/D.swift") == frozenset({"./D", "./A", "./B"})


def test_conventional_targets_see_the_modules_of_their_package():
    """A package whose targets come from the conventions has no dependencies to read: its main modules see each
    other, its test modules see every module of the package"""
    model = {"packages": {".": {"name": "p", "products": {}, "targets": {
        "A": {**_target(path="Sources/A"), "kind": "conventional"},
        "B": {**_target(path="Sources/B"), "kind": "conventional"},
        "ATests": {**_target(path="Tests/ATests", test=True), "kind": "conventional"}}}},
        "files": {"Sources/A/a.swift": "./A", "Sources/B/b.swift": "./B", "Tests/ATests/t.swift": "./ATests"}}
    index = SwiftModuleIndex(model)
    assert index.visible("Sources/A/a.swift") == frozenset({"./A", "./B"})
    assert index.visible("Tests/ATests/t.swift") == frozenset({"./A", "./B", "./ATests"})


def test_xcode_only_modules_see_every_module_of_the_repository():
    model = {"packages": {"Kit": {"name": "Kit", "products": {}, "targets": {"Kit": _target(path="Kit/Sources/Kit")}}},
             "files": {"App/A.swift": "App/", "Widgets/W.swift": "Widgets/", "main.swift": "",
                       "Kit/Sources/Kit/K.swift": "Kit/Kit", "Kit/Tools/t.swift": "Kit/"}}
    index = SwiftModuleIndex(model)
    assert index.visible("App/A.swift") == frozenset({"App/", "Widgets/", "", "Kit/Kit"})
    assert index.visible("Kit/Tools/t.swift") == frozenset({"Kit/", "Kit/Kit"})  # B-9


def test_the_closure_is_computed_once_per_component():
    """RB-5: a chain of targets costs one walk (mutant: a walk per target, the second call recomputes)"""
    count = 200
    targets = {f"T{i}": _target(path=f"T{i}", dependencies=[f"T{i + 1}"] if i + 1 < count else []) for i in range(count)}
    model = {"packages": {".": {"name": "p", "products": {}, "targets": targets}},
             "files": {f"T{i}/a.swift": f"./T{i}" for i in range(count)}}
    index = SwiftModuleIndex(model)
    assert len(index.visible("T0/a.swift")) == count
    assert len(index._closures) == count


def _links(index, path):
    """The links of a file's scan entry, the implicit ones (source None) first"""
    return sorted(((link.source, link.name, link.module, link.targets) for link in index.links(path)),
                  key=lambda item: (item[0] or "", item[1]))


# ---------- the import resolver ----------

def test_the_import_resolver_takes_the_swift_branches(index):
    """sync.ImportResolver: resolve_targets, keeps_unresolved, implicit_targets and resolve for .swift importers"""
    resolver = ImportResolver([entry["path"] for entry in ENTRIES], context=ResolutionContext(swift_packages=index))
    importer = "Sources/Data/Repo.swift"
    assert resolver.resolve_targets(importer, "Domain") == ["Sources/Domain/User.swift"]
    assert resolver.resolve(importer, "Domain") == "Sources/Domain/User.swift"
    assert resolver.resolve(importer, "Foundation") == "Foundation"
    assert resolver.keeps_unresolved(importer, "Foundation") and not resolver.keeps_unresolved(importer, "KitPrivate")
    assert resolver.implicit_targets("Sources/Domain/Order.swift") == ["Sources/Domain/User.swift"]


def test_the_resolution_context_builds_the_swift_index_from_scan_results():
    context = ResolutionContext.from_project_map({"files": ENTRIES, "swift_packages": MODEL})
    assert context.swift_packages.implicit_targets("Sources/Domain/Order.swift") == ["Sources/Domain/User.swift"]


def _member_entry(path, declared=(), calls=(), functions=(), implicit=(), imports=(), types=()):
    entry = _entry(path, types, (), imports)
    entry.update({"declared_members": [list(item) for item in declared], "member_calls": list(calls),
                  "function_calls": list(functions), "implicit_members": list(implicit)})
    return entry
