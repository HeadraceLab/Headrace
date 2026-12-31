"""Swift import resolution through the module index: the links of a file (implicit same-module links,
imports, declaration imports, qualified references, the own rule, locate and owner) and the member-level
links of free functions (split out of tests/test_swift_resolution.py, whose docstring describes the
rules)."""
from headrace.swift_packages import SwiftLink, SwiftModuleIndex

from test_swift_resolution import _target, MODEL, _entry, ENTRIES, _links, _member_entry
from test_swift_resolution import index  # noqa: F401  (a pytest fixture)


# ---------- resolution ----------

def test_implicit_same_module_links_by_referenced_type_names(index):  # noqa: F811  (the fixture)
    """D5: Order references User and Secret; Secret is fileprivate (O-3), User+Codable extends User and declares no
    type (mutant: a fileprivate type attracts a link; or the extension file counts as declaring User)"""
    assert _links(index, "Sources/Domain/Order.swift") == [
        (None, "User", "./Domain", ("Sources/Domain/User.swift",))]
    assert _links(index, "Sources/Domain/User+Codable.swift") == [
        (None, "User", "./Domain", ("Sources/Domain/User.swift",))]
    assert index.implicit_targets("Sources/Domain/User.swift") == ["Sources/Domain/Order.swift"]


def test_import_links_to_the_referenced_types_of_the_visible_module(index):  # noqa: F811  (the fixture)
    """import Domain links to User only (Repo references User); KitCore through the product; KitPrivate is own but
    not visible: unresolved (mutant: link every file of the module; or link a module the importer does not see)"""
    assert _links(index, "Sources/Data/Repo.swift") == [
        ("Domain", "User", "./Domain", ("Sources/Domain/User.swift",)),
        ("KitCore", "Log", "Kit/KitCore", ("Kit/Sources/KitCore/Log.swift",))]
    assert index.targets("KitPrivate", "Sources/Data/Repo.swift") == []
    assert not index.is_external("KitPrivate", "Sources/Data/Repo.swift")


def test_main_code_never_links_to_test_code(index):  # noqa: F811  (the fixture)
    """O-9, per clause: UserSpec.swift is test code by the path rule inside the main module Domain; Repo references
    UserFixture through import Domain, User references nothing of it implicitly (mutant: drop the test filter of the
    import clause)"""
    assert "Sources/Domain/UserSpec.swift" not in index.targets("Domain", "Sources/Data/Repo.swift")
    spec = SwiftModuleIndex(MODEL, ENTRIES + [_entry("Sources/Domain/Late.swift", ["Late"], ["UserFixture"])])
    assert spec.implicit_targets("Sources/Domain/Late.swift") == []
    assert spec.implicit_targets("Sources/Domain/UserSpec.swift") == ["Sources/Domain/User.swift"]


def test_testable_import_links_like_import_and_test_code_links_to_tests(index):  # noqa: F811  (the fixture)
    """D4: @testable import UI links to View; the test's own module links implicitly to Fake (test to test)"""
    assert _links(index, "Tests/AppTests/ViewTests.swift") == [
        (None, "Fake", "./AppTests", ("Tests/AppTests/Fake.swift",)),
        ("Domain", "User", "./Domain", ("Sources/Domain/User.swift",)),
        ("testable:UI", "View", "./UI", ("Sources/UI/View.swift",))]


def test_declaration_imports_link_to_the_declaring_files(index):  # noqa: F811  (the fixture)
    """D11: import struct Data.Repo links to Repo whatever the file references"""
    links = index.links("Sources/UI/View.swift", imports=["struct:Data.Repo", "func:Domain.total", "let:Domain.x",
                                                          "class:Domain.Missing"], names=[], qualified=[])
    assert sorted((link.source, link.name, link.targets) for link in links) == [
        ("func:Domain.total", "total", ("Sources/Domain/Order.swift",)),
        ("struct:Data.Repo", "Repo", ("Sources/Data/Repo.swift",))]


def test_a_plain_import_reaches_only_open_and_public_types(tmp_path=None):
    """B-2: two modules each declare an internal Linux (swift-nio's NIOCore and NIOPosix); import Core reaches Core's
    public types only, @testable import Core its internal ones too, a package type only from a target of the same
    manifest (mutant: any access links, NIOPosix links to NIOCore's Linux)"""
    model = {"packages": {".": {"name": "nio", "products": {"CoreLib": ["Core"]}, "targets": {
        "Core": _target(path="Sources/Core"), "Posix": _target(path="Sources/Posix", dependencies=["Core"]),
        "CoreTests": _target("testTarget", "Tests/CoreTests", ["Core"], True)}},
        "Other": {"name": "other", "products": {}, "local_dependencies": ["."], "targets": {
            "Client": _target(path="Other/Sources/Client", dependencies=["product:nio/CoreLib"])}}},
        "files": {"Sources/Core/Linux.swift": "./Core", "Sources/Posix/Linux.swift": "./Posix",
                  "Sources/Posix/Socket.swift": "./Posix", "Tests/CoreTests/T.swift": "./CoreTests",
                  "Other/Sources/Client/c.swift": "Other/Client"}}
    entries = [_entry("Sources/Core/Linux.swift", [("Linux", "internal"), ("Buffer", "public"), ("Shared", "package"),
                                                   ("Opened", "open")]),
               _entry("Sources/Posix/Linux.swift", [("Linux", "internal")]),
               _entry("Sources/Posix/Socket.swift", [], ["Linux", "Buffer", "Shared", "Opened"], ["Core"]),
               _entry("Tests/CoreTests/T.swift", [], ["Linux", "Buffer"], ["testable:Core"]),
               _entry("Other/Sources/Client/c.swift", [], ["Buffer", "Shared"], ["Core"])]
    index = SwiftModuleIndex(model, entries)  # noqa: F811  (the fixture's name, a local here)
    assert [(link.source, link.name) for link in index.links("Sources/Posix/Socket.swift")] == [
        (None, "Linux"), ("Core", "Buffer"), ("Core", "Opened"), ("Core", "Shared")]
    assert [(link.source, link.name) for link in index.links("Tests/CoreTests/T.swift")] == [
        ("testable:Core", "Buffer"), ("testable:Core", "Linux")]
    assert [(link.source, link.name) for link in index.links("Other/Sources/Client/c.swift")] == [("Core", "Buffer")]


def test_the_packages_own_loose_files_get_no_package_access():
    """R2B-10 (P12, B-2): the package's own implicit module ("./", its loose files) shares the directory of the
    package's targets, yet an import of a target from it reaches public types only; a target of the manifest
    reaches the package type (mutant: package access whenever the package directories match)"""
    model = {"packages": {".": {"name": "p", "products": {}, "targets": {
        "Core": _target(path="Sources/Core"), "App": _target(path="Sources/App", dependencies=["Core"])}}},
        "files": {"Sources/Core/c.swift": "./Core", "Sources/App/a.swift": "./App", "Scripts/gen.swift": "./"}}
    entries = [_entry("Sources/Core/c.swift", [("Pkg", "package"), ("Pub", "public")]),
               _entry("Sources/App/a.swift", [], ["Pkg", "Pub"], ["Core"]),
               _entry("Scripts/gen.swift", [], ["Pkg", "Pub"], ["Core"])]
    index = SwiftModuleIndex(model, entries)  # noqa: F811  (the fixture's name, a local here)
    assert [link.name for link in index.links("Sources/App/a.swift")] == ["Pkg", "Pub"]
    assert [link.name for link in index.links("Scripts/gen.swift")] == ["Pub"]


def test_the_files_an_unlinked_import_is_judged_by():
    """R2B-10 (P20, P21; RR-2): the files of the imported target in path order, test code only for a test importer
    (mutants: the files in reverse order; test code for a main importer too)"""
    model = {"packages": {".": {"name": "p", "products": {}, "targets": {
        "Core": _target(path="Sources/Core"), "App": _target(path="Sources/App", dependencies=["Core"]),
        "AppTests": _target("testTarget", "Tests/AppTests", ["Core"], True)}}},
        "files": {"Sources/Core/B.swift": "./Core", "Sources/Core/A.swift": "./Core",
                  "Sources/Core/CoreSpec.swift": "./Core", "Sources/App/main.swift": "./App",
                  "Tests/AppTests/T.swift": "./AppTests"}}
    index = SwiftModuleIndex(model, [_entry(path) for path in model["files"]])  # noqa: F811  (the fixture's name, a local here)
    assert index.unlinked_import_files("Core", "Sources/App/main.swift") == [
        "Sources/Core/A.swift", "Sources/Core/B.swift"]
    assert index.unlinked_import_files("Core", "Tests/AppTests/T.swift") == [
        "Sources/Core/A.swift", "Sources/Core/B.swift", "Sources/Core/CoreSpec.swift"]


def test_an_import_reaches_the_types_of_the_modules_it_re_exports():
    """B-1 = RR-1 (Addendum 6): import M links through M's @_exported re-exports, a chain and a cycle, to the module
    that declares the type; the access rule holds in every re-exported module, and @testable lifts it for M only; a
    plain dependency of M is not re-exported (mutants: M's own types only; testable lifts the rule for the closure)"""
    model = {"packages": {".": {"name": "p", "products": {}, "targets": {
        "Core": _target(path="Core"), "Facade": _target(path="Facade", dependencies=["Core"], exported=["Core"]),
        "Reexp": _target(path="Reexp", dependencies=["Facade"], exported=["Facade"]),
        "CycA": _target(path="CycA", exported=["CycB"]), "CycB": _target(path="CycB", exported=["CycA"]),
        "Plain": _target(path="Plain", dependencies=["Core"]),
        "App": _target(path="App", dependencies=["Reexp", "CycA", "Plain"]),
        "AppTests": _target("testTarget", "AppTests", ["Reexp"], True)}}},
        "files": {f"{name}/{name}.swift": f"./{name}" for name in
                  ("Core", "Facade", "Reexp", "CycA", "CycB", "Plain", "App", "AppTests")}}
    entries = [_entry("Core/Core.swift", ["Order", ("Hidden", "internal")]), _entry("Facade/Facade.swift"),
               _entry("Reexp/Reexp.swift", [("Mine", "internal")]), _entry("CycA/CycA.swift"),
               _entry("CycB/CycB.swift", ["BType"]), _entry("Plain/Plain.swift"),
               _entry("App/App.swift", [], ["Order", "BType", "Hidden", "Mine"], ["Reexp", "CycA", "Plain"]),
               _entry("AppTests/AppTests.swift", [], ["Order", "Hidden", "Mine"], ["testable:Reexp"])]
    index = SwiftModuleIndex(model, entries)  # noqa: F811  (the fixture's name, a local here)
    assert _links(index, "App/App.swift") == [("CycA", "BType", "./CycB", ("CycB/CycB.swift",)),
                                              ("Reexp", "Order", "./Core", ("Core/Core.swift",))]
    assert _links(index, "AppTests/AppTests.swift") == [
        ("testable:Reexp", "Mine", "./Reexp", ("Reexp/Reexp.swift",)),
        ("testable:Reexp", "Order", "./Core", ("Core/Core.swift",))]


def test_a_qualified_reference_to_a_type_the_file_declares_adds_nothing():
    """RR-6 (Addendum 6): two files of one module each declare Gated under exclusive #if gates and write Gated.State;
    neither links to the other (mutant: the qualifier is added back, a false 2-cycle as swift-nio's ThreadOpsSystem)"""
    model = {"packages": {".": {"name": "p", "products": {}, "targets": {"T": _target(path="T")}}},
             "files": {"T/Posix.swift": "./T", "T/Windows.swift": "./T"}}
    entries = [_entry("T/Posix.swift", ["Gated"], [], qualified=[("Gated", "State")]),
               _entry("T/Windows.swift", ["Gated"], [], qualified=[("Gated", "State")])]
    index = SwiftModuleIndex(model, entries)  # noqa: F811  (the fixture's name, a local here)
    assert index.links("T/Posix.swift") == [] and index.links("T/Windows.swift") == []
    # The facts of a file being written: its declared types come with them
    assert index.links("T/New.swift", [], [], [["Gated", "State"]], declared=["Gated"]) == []
    assert [link.name for link in index.links("T/New.swift", [], [], [["Gated", "State"]])] == ["Gated"]


def test_qualified_references_count_through_a_module_or_an_own_type(index):  # noqa: F811  (the fixture)
    """A qualified pair counts its name only when the qualifier is a visible module or a type of the importer's
    module (mutant: every qualified name counts, Foundation.Order links Order)"""
    links = index.links("Sources/Data/Repo.swift", imports=["Domain"], names=[],
                        qualified=[["Foundation", "User"], ["Domain", "Order"]])
    assert [(link.name, link.targets) for link in links] == [("Order", ("Sources/Domain/Order.swift",))]
    links = index.links("Sources/Domain/User.swift", imports=[], names=[], qualified=[["Order", "Kind"]])
    assert [(link.name, link.targets) for link in links] == [("Order", ("Sources/Domain/Order.swift",))]


def test_a_file_above_the_names_bound_links_to_nothing(index):  # noqa: F811  (the fixture)
    assert index.links("Sources/Data/Repo.swift", imports=["Domain"], names=None, qualified=None) == []


def test_the_own_rule_by_module_name_exactly(index):  # noqa: F811  (the fixture)
    """D16: Foundation, Darwin.C and modules no manifest declares are external; a C target without .swift files is
    external too (finding 24); no prefix rule (mutant: DomainExtras is own through Domain)"""
    importer = "Sources/Data/Repo.swift"
    assert index.is_external("Foundation", importer) and index.is_external("Darwin.C", importer)
    assert index.is_external("CNIOLinux", importer) and index.is_external("DomainExtras", importer)
    assert not index.is_external("Domain", importer) and not index.is_external("testable:Domain", importer)
    assert not index.is_external("struct:Domain.User", importer) and index.is_external("struct:Foundation.Date")


def test_two_modules_of_one_name_the_visible_one_wins():
    model = {"packages": {".": {"name": "p", "products": {}, "targets": {
        "Util": _target(path="Sources/Util"), "App": _target(path="Sources/App", dependencies=["Util"])}},
        "Other": {"name": "o", "products": {}, "targets": {"Util": _target(path="Other/Sources/Util")}}},
        "files": {"Sources/Util/u.swift": "./Util", "Sources/App/a.swift": "./App",
                  "Other/Sources/Util/u.swift": "Other/Util"}}
    entries = [_entry("Sources/Util/u.swift", ["Helper"]), _entry("Other/Sources/Util/u.swift", ["Helper"]),
               _entry("Sources/App/a.swift", [], ["Helper"], ["Util"])]
    assert SwiftModuleIndex(model, entries).targets("Util", "Sources/App/a.swift") == ["Sources/Util/u.swift"]


def test_locate_names_the_files_of_a_module_or_a_declaration(index):  # noqa: F811  (the fixture)
    assert index.locate("Domain", "Sources/Data/Repo.swift") == [
        "Sources/Domain/Order.swift", "Sources/Domain/Secret.swift", "Sources/Domain/User+Codable.swift",
        "Sources/Domain/User.swift"]
    assert index.locate("struct:Domain.User") == ["Sources/Domain/User.swift"]
    assert index.locate("Foundation") == []


def test_locate_leaves_the_importer_itself_out(index):  # noqa: F811  (the fixture)
    """locate's docstring: "the importer itself left out", for a module import and for a declaration import"""
    assert index.locate("Domain", "Sources/Domain/User.swift") == [
        "Sources/Domain/Order.swift", "Sources/Domain/Secret.swift", "Sources/Domain/User+Codable.swift"]
    assert index.locate("struct:Domain.User", "Sources/Domain/User.swift") == []


def test_a_file_the_model_does_not_hold_takes_the_module_of_its_place(index):  # noqa: F811  (the fixture)
    """A file being written: the target whose path holds it, else its package's implicit module"""
    assert index.owner("Sources/Data/New.swift") == "./Data"
    assert index.owner("Elsewhere/New.swift") == "./"
    links = index.links("Sources/Data/New.swift", imports=["Domain"], names=["User", "Repo"], qualified=[])
    assert sorted(((link.source, link.name) for link in links), key=lambda item: item[0] or "") == [
        (None, "Repo"), ("Domain", "User")]
    assert SwiftModuleIndex({"packages": {}, "files": {}}).owner("App/New.swift") == "App/"


def test_owner_places_a_file_not_yet_scanned_as_the_scan_would():
    """B-7 (Addendum 5): owner() follows the model's exclude: and sources:, the nearest package only, and the app
    folder of a scanned sibling (mutants: target paths only; an enclosing package's target)"""
    model = {"packages": {".": {"name": "p", "products": {}, "targets": {
        "P": {**_target(path="Sources/P"), "exclude": ["Sources/P/Gen"], "sources": None},
        "S": {**_target(path="Sources/S"), "exclude": [], "sources": ["Sources/S/Core"]},
        "All": {**_target(path="Vendor"), "exclude": [], "sources": None}}},
        "Vendor/V": {"name": "v", "products": {}, "targets": {
            "V": {**_target(path="Vendor/V/Code"), "exclude": [], "sources": None}}}},
        "files": {"Sources/P/a.swift": "./P", "Demo/App/Repo.swift": "Demo/App/", "Apps/iOS/A.swift": "Apps/iOS/"}}
    index = SwiftModuleIndex(model)  # noqa: F811  (the fixture's name, a local here)
    assert index.owner("Sources/P/Gen/new.swift") == "./" and index.owner("Sources/P/b.swift") == "./P"
    assert index.owner("Sources/S/Core/c.swift") == "./S" and index.owner("Sources/S/Other/c.swift") == "./"
    assert index.owner("Demo/App/Brand.swift") == "Demo/App/" and index.owner("Demo/App/Sub/New.swift") == "Demo/App/"
    assert index.owner("Vendor/V/Code/v.swift") == "Vendor/V/V" and index.owner("Vendor/V/Other/w.swift") == "Vendor/V/"
    assert index.owner("Vendor/x.swift") == "./All"


def test_owner_splits_a_new_app_folder_as_the_scan_would(tmp_path):
    """R2B-6 (Addendum 7): a file being written as the first file of a new app folder of an .xcodeproj (below a
    package, and in an Xcode-only repository with its project one level down) takes the module the scan would give
    it, not the package's or the top-level directory's (mutant: owner() without the .xcodeproj directories)"""
    from headrace.swift_packages import swift_package_model
    layouts = {
        "pkg": ({"Package.swift": 'let package = Package(name: "tca", targets: [.target(name: "Core")])',
                 "Sources/Core/c.swift": "", "Examples/CaseStudies/A/a.swift": "", "Examples/CaseStudies/B/b.swift": ""},
                "Examples/CaseStudies/CS.xcodeproj",
                ["Examples/CaseStudies/C/New.swift", "Examples/CaseStudies/Top.swift", "Examples/CaseStudies/A/n.swift",
                 "Examples/Other/x.swift", "Sources/Core/d.swift"]),
        "xcode": ({"Apps/iOS/A.swift": "", "Tools/gen.swift": ""}, "Apps/iOS/MyApp.xcodeproj",
                  ["Apps/iOS/NewFolder/N.swift", "Apps/iOS/Views/Deep/V.swift", "Apps/New.swift", "Tools/t.swift"]),
    }
    for name, (files, project, new) in layouts.items():
        root = tmp_path / name
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        (root / project).mkdir(parents=True)
        scanned = [rel for rel in files if rel.endswith(".swift")]
        index = SwiftModuleIndex(swift_package_model(root, scanned))  # noqa: F811  (the fixture's name, a local here)
        expected = swift_package_model(root, scanned + new)["files"]
        assert {rel: index.owner(rel) for rel in new} == {rel: expected[rel] for rel in new}, name


def test_swift_link_fields():
    assert SwiftLink._fields == ("source", "name", "module", "targets")


# ---------- member-level links (follow-up items 12 and 16, as tightened) ----------

MEMBER_MODEL = {"packages": {".": {"name": "p", "products": {}, "targets": {
    "Core": _target(path="Sources/Core"),
    "Facade": _target(path="Sources/Facade", dependencies=["Core"], exported=["Core"]),
    "Other": _target(path="Sources/Other"),
    "App": _target(path="Sources/App", dependencies=["Core", "Facade", "Other"]),
    "Tool": _target(path="Sources/Tool", dependencies=["Facade"])}}},
    "files": {"Sources/Core/Ext.swift": "./Core", "Sources/Core/Free.swift": "./Core",
              "Sources/Core/Pkg.swift": "./Core", "Sources/Core/Method.swift": "./Core",
              "Sources/Core/Mode.swift": "./Core", "Sources/Core/CoreSpec.swift": "./Core",
              "Sources/Facade/F.swift": "./Facade", "Sources/Other/O.swift": "./Other",
              "Sources/Core/Quad.swift": "./Core",
              "Sources/App/main.swift": "./App", "Sources/App/Own.swift": "./App",
              "Sources/Tool/main.swift": "./Tool", "Scripts/gen.swift": "./"}}

MEMBER_ENTRIES = [
    _member_entry("Sources/Core/Ext.swift", [("doubled", "public", "extension"), ("twice", "public", "extension")]),
    _member_entry("Sources/Core/Free.swift", [("helper", "public", "func"), ("assist", "public", "func"),
                                              ("probe", "public", "func"), ("twice", "public", "func"),
                                              ("lone", "public", "func")]),
    _member_entry("Sources/Core/Pkg.swift", [("pkgfn", "package", "func"), ("Kind.local", "package", "case")]),
    _member_entry("Sources/Core/Method.swift", [("method", "public", "method")], types=["S"]),
    _member_entry("Sources/Core/Mode.swift", [("Mode.fast", "public", "case"), ("Outer.Inner.deep", "open", "case")]),
    _member_entry("Sources/Core/CoreSpec.swift", [("fixture", "public", "func")]),
    _member_entry("Sources/Facade/F.swift", imports=["exported:Core"]),
    _member_entry("Sources/Other/O.swift", [("probe", "internal", "method"), ("dup", "public", "func")]),
    _member_entry("Sources/Core/Quad.swift", [("dup", "public", "func")]),
    _member_entry("Sources/App/Own.swift", [("assist", "private", "func")]),
    _member_entry("Sources/Tool/main.swift", [("helper", "public", "method")]),
]


def _member_links(entries, importer):
    return [(link.source, link.name, link.module, link.targets)
            for link in SwiftModuleIndex(MEMBER_MODEL, MEMBER_ENTRIES + entries).links(importer)]


def test_only_a_bare_call_of_a_free_function_links():
    """Items 12 and 16 as decided (round 3): import M links to the files of M declaring an open, public or package free
    function the importer calls bare (name(), package only between targets of one manifest; extension-member calls,
    implicit members (enum cases), methods and test code link nothing (mutants: member calls linked; cases linked;
    package reached from any module)"""
    app = _member_entry("Sources/App/main.swift", calls=["doubled", "helper", "method"],
                        functions=["fixture", "helper", "pkgfn"], implicit=["deep", "fast", "local"],
                        imports=["Core"])
    assert _member_links([app], "Sources/App/main.swift") == [
        ("Core", "helper", "./Core", ("Sources/Core/Free.swift",)),
        ("Core", "pkgfn", "./Core", ("Sources/Core/Pkg.swift",))]
    # gen.swift (an implicit module) sees every target, Tool's method helper too, so helper is ambiguous there
    gen = _member_entry("Scripts/gen.swift", functions=["helper", "lone", "pkgfn"], implicit=["fast"],
                        imports=["Core"])
    assert _member_links([gen], "Scripts/gen.swift") == [("Core", "lone", "./Core", ("Sources/Core/Free.swift",))]


def test_a_free_function_name_declared_in_another_kind_or_module_links_nothing():
    """A bare call links only when exactly one visible module declares a free function of that name and no visible
    module declares the name in any other kind: probe is also a method of Other, twice also an extension member of
    Core itself, dup a free function of Core and of Other, assist a function of the importer's own module; a module
    the importer does not see (Tool's method helper) does not count (mutants: other kinds not consulted; several
    declaring modules not consulted)"""
    app = _member_entry("Sources/App/main.swift", functions=["assist", "dup", "helper", "probe", "twice"],
                        imports=["Core", "Other"])
    assert _member_links([app], "Sources/App/main.swift") == [
        ("Core", "helper", "./Core", ("Sources/Core/Free.swift",))]


def test_an_internal_free_function_links_through_no_import():
    """Review round 1, tdd M4: an internal free function of Core (a second target of the same manifest) links
    nothing, through a plain import or through @testable import; only open, public and package free functions link
    (mutants: internal admitted to the package and testable tables)"""
    model = {**MEMBER_MODEL, "files": {**MEMBER_MODEL["files"], "Sources/Core/Internal.swift": "./Core"}}
    hidden = _member_entry("Sources/Core/Internal.swift", [("hidden", "internal", "func")])
    for imports in (["Core"], ["testable:Core"]):
        app = _member_entry("Sources/App/main.swift", functions=["hidden", "helper"], imports=imports)
        found = SwiftModuleIndex(model, MEMBER_ENTRIES + [hidden, app]).links("Sources/App/main.swift")
        assert [link.name for link in found] == ["helper"], imports


def test_function_links_go_through_the_re_exports_of_the_imported_module():
    """import Facade, which re-exports Core, links to Core's free functions the importer calls (mutant: the imported
    module's own functions only)"""
    tool = _member_entry("Sources/Tool/main.swift", functions=["assist", "pkgfn"], imports=["Facade"])
    assert _member_links([tool], "Sources/Tool/main.swift") == [
        ("Facade", "assist", "./Core", ("Sources/Core/Free.swift",)),
        ("Facade", "pkgfn", "./Core", ("Sources/Core/Pkg.swift",))]


def test_function_links_from_the_facts_of_a_file_being_written():
    """links(...) with the facts passed gives the same links as the scan entry would; own: the names the file declares
    (mutant: own ignored)"""
    index = SwiftModuleIndex(MEMBER_MODEL, MEMBER_ENTRIES)  # noqa: F811  (the fixture's name, a local here)
    found = index.links("Sources/App/new.swift", ["Core"], [], [], calls=["doubled"], functions=["helper"],
                        implicit=["fast"])
    assert [(link.name, link.targets) for link in found] == [("helper", ("Sources/Core/Free.swift",))]
    found = index.links("Sources/App/new.swift", ["Core"], [], [], functions=["helper"], own=["helper"])
    assert found == [] and index.links("Sources/App/new.swift", ["Core"], [], []) == []


def test_a_folder_module_gets_no_function_links():
    """An Xcode-only folder module is own only through a type the file reaches (B-3), so its free functions link
    nothing and import Network stays external (mutant: function links for every module)"""
    model = {"packages": {}, "files": {"Network/Ext.swift": "Network/", "Screens/Home.swift": "Screens/"}}
    entries = [_member_entry("Network/Ext.swift", [("send", "public", "func")]),
               _member_entry("Screens/Home.swift", functions=["send"], imports=["Network"])]
    index = SwiftModuleIndex(model, entries)  # noqa: F811  (the fixture's name, a local here)
    assert index.links("Screens/Home.swift") == [] and index.is_external("Network", "Screens/Home.swift")
