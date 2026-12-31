"""Swift import resolution for Xcode targets (design 2026-11-06, section 3, part 3; tests B-3): named
modules, folder names, owner by synchronized folder, test bundles and function links (split out of
tests/test_swift_resolution.py, whose docstring describes the rules)."""
from headrace.swift_packages import SwiftModuleIndex

from test_swift_resolution import _target, _entry, _member_entry


# ---------- Xcode targets (design 2026-11-06, section 3, part 3; tests B-3) ----------

def _xcode(product_type="com.apple.product-type.application", test=False, module_name="", folder=None, folders=None,
           dependencies=()):
    return {"product_type": product_type, "test": test, "module_name": module_name, "folder": folder,
            "folders": dict(folders or {}), "dependencies": list(dependencies)}


UNIT_TESTS = "com.apple.product-type.bundle.unit-test"
UI_TESTS = "com.apple.product-type.bundle.ui-testing"

XCODE_ONLY = {
    "packages": {"Kit": {"name": "Kit", "products": {}, "targets": {"KitCore": _target(path="Kit/Sources/KitCore")}}},
    "files": {"MyLib/Lib.swift": "MyLib.xcodeproj/MyLib iOS", "MyLib/Internal.swift": "MyLib.xcodeproj/MyLib iOS",
              "App/Main.swift": "MyLib.xcodeproj/App", "AppTests/MainTests.swift": "MyLib.xcodeproj/AppTests",
              "Tools/gen.swift": "Tools/", "Kit/Sources/KitCore/K.swift": "Kit/KitCore"},
    "projects": {"MyLib.xcodeproj": {"name": "MyLib", "targets": {
        "App": _xcode(module_name="App", folder="App", dependencies=["MyLib iOS"]),
        "MyLib iOS": _xcode("com.apple.product-type.framework", module_name="MyLib_iOS", folder="MyLib"),
        "AppTests": _xcode(UNIT_TESTS, True, "AppTests", "AppTests", dependencies=["App"])}}}}

XCODE_ENTRIES = [
    _entry("MyLib/Lib.swift", ["Lib"], []), _entry("MyLib/Internal.swift", [("Hidden", "internal")], []),
    _entry("App/Main.swift", ["Main"], ["Lib"], ["MyLib"]), _entry("AppTests/MainTests.swift", ["MainTests"], ["Main"],
                                                                  ["testable:App"]),
    _entry("Tools/gen.swift", ["Gen"], [], ["Network"]), _entry("Kit/Sources/KitCore/K.swift", ["K"], [])]

BELOW_A_PACKAGE = {
    "packages": {".": {"name": "tca", "products": {}, "targets": {"Core": _target(path="Sources/Core")}},
                 "Examples": {"name": "Examples", "products": {}, "targets": {}}},
    "files": {"Sources/Core/Store.swift": "./Core",
              "Examples/Todos/Todos/App.swift": "Examples/Todos/Todos.xcodeproj/Todos",
              "Examples/Todos/TodosTests/T.swift": "Examples/Todos/Todos.xcodeproj/TodosTests",
              "Examples/Todos/Extra/E.swift": "Examples/Todos/Extra/"},
    "xcode": ["Examples/Todos"],
    "projects": {"Examples/Todos/Todos.xcodeproj": {"name": "Todos", "targets": {
        "Todos": _xcode(module_name="Todos", folder="Examples/Todos/Todos"),
        "TodosTests": _xcode(UNIT_TESTS, True, "TodosTests", "Examples/Todos/TodosTests", dependencies=["Todos"])}}}}


def test_xcode_targets_are_named_modules_that_see_their_package_or_everything():
    """Design section 3, part 3 (decisions 4, 5, H5, M3): an Xcode target is a module of kind xcode_target named by its module_name and by
    the directory that holds all of its files (import MyLib resolves to MyLib iOS); it is own by its module name
    without a reached type, by the folder name only through one (Addendum 5, M2: B-3's rule, as for folder modules),
    never a target of a manifest; in an Xcode-only repository it
    sees everything, below a package what an app folder of its place sees, and an app folder sees the non-test Xcode
    targets of its package (mutants: kind implicit; no second name; the folder loop over Xcode keys; own only
    through a reached type; the test bundle in the app folders' view)"""
    index = SwiftModuleIndex(XCODE_ONLY, XCODE_ENTRIES)
    lib, app, tests = "MyLib.xcodeproj/MyLib iOS", "MyLib.xcodeproj/App", "MyLib.xcodeproj/AppTests"
    assert index.module_kind(lib) == "xcode_target" and index.module_name(lib) == "MyLib_iOS"
    assert index._by_name["MyLib"] == [lib] and index._by_name["MyLib_iOS"] == [lib]
    assert "MyLib/" not in index._by_name.get("MyLib", ())
    assert index.visible("App/Main.swift") == frozenset({app, lib, tests, "Kit/KitCore", "Tools/"})
    assert index.visible("Tools/gen.swift") >= {app, lib, tests}
    assert index.targets("MyLib", "App/Main.swift") == ["MyLib/Lib.swift"]
    assert not index.is_external("MyLib", "App/Main.swift") and not index.is_external("MyLib_iOS", "Tools/gen.swift")
    assert not index.is_external("MyLib")
    assert index.locate("MyLib", "App/Main.swift") == ["MyLib/Internal.swift", "MyLib/Lib.swift"]
    assert index.unlinked_import_files("MyLib", "App/Main.swift") == []
    assert index.unlinked_import_files("MyLib_iOS", "App/Main.swift") == ["MyLib/Internal.swift", "MyLib/Lib.swift"]
    assert not index.same_package("App/Main.swift", "MyLib/Lib.swift")
    assert index.target_kind("MyLib/Lib.swift") is None and index.target_of("MyLib/Lib.swift") is None
    assert index.package_of("MyLib/Lib.swift") is None

    below = SwiftModuleIndex(BELOW_A_PACKAGE)
    todos, todos_tests = "Examples/Todos/Todos.xcodeproj/Todos", "Examples/Todos/Todos.xcodeproj/TodosTests"
    assert below.module_kind(todos) == "xcode_target" and below.package_of("Examples/Todos/Todos/App.swift") == \
        "Examples"
    assert below.visible("Examples/Todos/Todos/App.swift") == frozenset({todos, "./Core", "Examples/Todos/Extra/"})
    assert below.visible("Examples/Todos/Extra/E.swift") == frozenset({todos, "./Core", "Examples/Todos/Extra/"})
    assert below.visible("Examples/Todos/TodosTests/T.swift") == frozenset(
        {todos_tests, todos, "./Core", "Examples/Todos/Extra/"})


def test_the_folder_name_of_an_xcode_target_is_own_only_through_a_reached_type():
    """Addendum 5, M2 (the review's input): target Client holds only Network/API.swift, so its second name is
    Network; import Network of a file that reaches no type of Client stays Apple's framework (external, nothing
    located), as it was for the folder module Network; import Client is own whatever it reaches; import Network
    reaching API is own (mutant: the second name own by name)"""
    model = {"packages": {}, "files": {"App/Main.swift": "P.xcodeproj/App", "App/Use.swift": "P.xcodeproj/App",
                                       "Network/API.swift": "P.xcodeproj/Client"},
             "projects": {"P.xcodeproj": {"name": "P", "targets": {
                 "App": _xcode(module_name="App", folder="App"),
                 "Client": _xcode("com.apple.product-type.framework", module_name="Client", folder="Network")}}}}
    entries = [_entry("App/Main.swift", ["Main"], ["NWConnection"], ["Network", "Client"]),
               _entry("App/Use.swift", ["Use"], ["API"], ["Network"]), _entry("Network/API.swift", ["API"], [])]
    index = SwiftModuleIndex(model, entries)
    assert index.is_external("Network", "App/Main.swift")
    assert index.locate("Network", "App/Main.swift") == []
    assert index.unlinked_import_files("Network", "App/Main.swift") == []
    assert not index.is_external("Client", "App/Main.swift")
    assert not index.is_external("Network", "App/Use.swift")
    assert index.targets("Network", "App/Use.swift") == ["Network/API.swift"]


def test_owner_places_a_new_file_by_synchronized_folder_then_by_its_siblings_then_by_folder(tmp_path):
    """Decision 8 (L10): a file being written goes to the Xcode target that owns a synchronized folder holding it
    (the longest, its exclusions at or under), else to the Xcode target of all the model's files of its directory,
    else by today's rules; the scan keeps an unlisted file in its folder module, an asymmetry pinned on purpose
    (mutants: no synchronized folders; siblings of a mixed directory; owner before the package targets)"""
    model = {"packages": {}, "files": {
        "App/Main.swift": "P.xcodeproj/App", "Kit/K.swift": "P.xcodeproj/Kit", "Kit/L.swift": "P.xcodeproj/Kit",
        "Mixed/a.swift": "P.xcodeproj/App", "Mixed/b.swift": "P.xcodeproj/Kit", "Loose/x.swift": "Loose/"},
        "projects": {"P.xcodeproj": {"name": "P", "targets": {
            "App": _xcode(module_name="App", folders={"App": ["Legacy"], "Shared": []}),
            "Kit": _xcode(module_name="Kit", folder="Kit")}}}}
    index = SwiftModuleIndex(model)
    assert index.owner("App/New.swift") == "P.xcodeproj/App" and index.owner("App/Deep/N.swift") == "P.xcodeproj/App"
    assert index.owner("Shared/S.swift") == "P.xcodeproj/App"
    assert index.owner("App/Legacy/N.swift") == "App/"
    assert index.owner("Kit/New.swift") == "P.xcodeproj/Kit" and index.owner("Kit/Sub/New.swift") == "Kit/"
    assert index.owner("Mixed/New.swift") == "Mixed/" and index.owner("Loose/y.swift") == "Loose/"
    # A manifest target first, below a package
    model["packages"] = {".": {"name": "p", "products": {}, "targets": {
        "Core": {**_target(path="App/Core"), "exclude": [], "sources": None}}}}
    assert SwiftModuleIndex(model).owner("App/Core/c.swift") == "./Core"
    # The asymmetry: the scan keeps an unlisted file of a target's directory in its folder module
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent))
    from _xcode_projects import target, xcode_project
    from headrace.swift_packages import swift_package_model
    (tmp_path / "Kit").mkdir()
    (tmp_path / "P.xcodeproj").mkdir()
    (tmp_path / "P.xcodeproj" / "project.pbxproj").write_text(xcode_project([target("Kit", ["Kit/K.swift"])]),
                                                               encoding="utf-8")
    scanned = swift_package_model(tmp_path, ["Kit/K.swift", "Kit/New.swift"])["files"]
    assert scanned == {"Kit/K.swift": "P.xcodeproj/Kit", "Kit/New.swift": "Kit/"}
    assert SwiftModuleIndex(swift_package_model(tmp_path, ["Kit/K.swift"])).owner("Kit/New.swift") == "P.xcodeproj/Kit"


def test_the_innermost_synchronized_folder_decides_in_the_scan_and_in_owner_alike(tmp_path):
    """Addendum 4 and Addendum 5, M1 (the review's nested inputs): T1 owns A and T2 owns A/B; when A/B's owner
    excludes the file (a file, or a directory above it), neither the scan nor owner() walks on to A: the file keeps
    the folder rules in both (no sibling rule either, since a folder decided); when A excludes B, or nothing is
    excluded, T2 holds it in both (mutant: owner() walking past an innermost folder whose owners all exclude the
    file)"""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent))
    from _xcode_projects import folder, target, xcode_project
    from headrace.swift_packages import swift_package_model
    cases = [({"T2": ["x.swift"]}, (), "A/B/x.swift", "A/"), ({"T2": ["Sub"]}, (), "A/B/Sub/x.swift", "A/"),
             ({}, ("B",), "A/B/y.swift", "P.xcodeproj/T2"), ({}, (), "A/B/z.swift", "P.xcodeproj/T2")]
    for number, (inner, outer, probe, expected) in enumerate(cases):
        root = tmp_path / str(number)
        (root / "P.xcodeproj").mkdir(parents=True)
        (root / "P.xcodeproj" / "project.pbxproj").write_text(xcode_project(
            [target("T1", owns=["A"]), target("T2", owns=["A/B"])],
            [folder("A", explicit=outer), folder("A/B", inner)]), encoding="utf-8")
        scanned = ["A/a.swift", "A/B/b.swift"]
        for rel in scanned + [probe]:
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text("struct X {}\n", encoding="utf-8")
        assert swift_package_model(root, scanned + [probe])["files"][probe] == expected, probe
        assert SwiftModuleIndex(swift_package_model(root, scanned)).owner(probe) == expected, probe


def test_owner_sees_the_additions_of_exception_sets_as_the_scan_does(tmp_path):
    """Item 14 of the older leftovers (ruling O1): an exception set of a target on a synchronized folder it does not
    own adds entries (a file, a directory) to that target; a file being written there takes the module the scan gives
    it once it exists: the addition against the folder's owner by rank, an addition in a folder no target owns, an
    addition of a test target losing to a non-test owner (WWDC: 8 of 266 files; mutant: owner() without the
    additions)"""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent))
    from _xcode_projects import UNIT, folder, target, xcode_project
    from headrace.swift_packages import swift_package_model
    root = tmp_path / "p"
    (root / "P.xcodeproj").mkdir(parents=True)
    (root / "P.xcodeproj" / "project.pbxproj").write_text(xcode_project(
        [target("App", owns=["App"]), target("Kit", owns=["Shared"]), target("Tests", product_type=UNIT, owns=["T"])],
        [folder("App"), folder("Shared", {"App": ["Extra.swift", "Sub"], "Tests": ["t.swift"]}), folder("T"),
         folder("Loose", {"App": ["x.swift"]})]), encoding="utf-8")
    scanned = ["App/a.swift", "Shared/s.swift", "T/t1.swift", "Loose/l.swift"]
    probes = ["Shared/Extra.swift", "Shared/Sub/n.swift", "Shared/other.swift", "Shared/t.swift", "Loose/x.swift",
              "Loose/y.swift"]
    for rel in scanned + probes:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("struct X {}\n", encoding="utf-8")
    full = swift_package_model(root, scanned + probes)["files"]
    assert [full[rel] for rel in probes[:5]] == ["P.xcodeproj/App"] * 2 + ["P.xcodeproj/Kit"] * 2 + ["P.xcodeproj/App"]
    for probe in probes:
        rest = [rel for rel in scanned + probes if rel != probe]
        assert SwiftModuleIndex(swift_package_model(root, rest)).owner(probe) == full[probe], probe


def test_owner_ranks_the_additions_among_themselves_as_the_scan_does(tmp_path):
    """Ruling O1, the other side (review of wave 4): of two additions on the way up to a file (App adds Sub/q.swift,
    the test target adds Sub) and of one entry two targets add (dup.swift), the lowest rank wins, in the scan and in
    owner() alike; a test target's addition still loses to the folder's non-test owner (Sub/r.swift). Mutants: an
    addition wins whatever its rank; of two additions of one entry the last target's is kept"""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent))
    from _xcode_projects import UNIT, folder, target, xcode_project
    from headrace.swift_packages import swift_package_model
    root = tmp_path / "p"
    (root / "P.xcodeproj").mkdir(parents=True)
    (root / "P.xcodeproj" / "project.pbxproj").write_text(xcode_project(
        [target("App", owns=["App"]), target("Kit", owns=["Shared"]), target("Tests", product_type=UNIT, owns=["T"])],
        [folder("App"), folder("Shared", {"App": ["Sub/q.swift", "dup.swift"], "Tests": ["Sub", "dup.swift"]}),
         folder("T")]), encoding="utf-8")
    scanned = ["App/a.swift", "Shared/s.swift", "T/t1.swift"]
    probes = {"Shared/Sub/q.swift": "P.xcodeproj/App", "Shared/dup.swift": "P.xcodeproj/App",
              "Shared/Sub/r.swift": "P.xcodeproj/Kit"}
    for rel in scanned + list(probes):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("struct X {}\n", encoding="utf-8")
    full = swift_package_model(root, scanned + list(probes))["files"]
    assert {probe: full[probe] for probe in probes} == probes
    for probe, expected in probes.items():
        rest = [rel for rel in scanned + list(probes) if rel != probe]
        assert SwiftModuleIndex(swift_package_model(root, rest)).owner(probe) == expected, probe

def test_test_bundles_are_test_modules_and_test_their_host():
    """Design section 3, part 3: the files of a unit-test or UI-testing bundle are test code whatever their path; a target is tested by
    the bundles that depend on it and those whose files @testable import it by either name (mutants: test_modules
    without Xcode keys; tested_by for targets of a manifest only; the second name not looked up)"""
    model = {"packages": {}, "files": {
        "App/Main.swift": "B.xcodeproj/Backyard Birds", "Checks/Helper.swift": "B.xcodeproj/Checks",
        "UITests/Flow.swift": "B.xcodeproj/UITests", "Second/S.swift": "B.xcodeproj/Second",
        "Other/O.swift": "B.xcodeproj/Other"},
        "projects": {"B.xcodeproj": {"name": "B", "targets": {
            "Backyard Birds": _xcode(module_name="Backyard_Birds", folder="App"),
            "Checks": _xcode(UNIT_TESTS, True, "Checks", "Checks"),
            "UITests": _xcode(UI_TESTS, True, "UITests", "UITests", dependencies=["Backyard Birds"]),
            "Second": _xcode(UNIT_TESTS, True, "Second", "Second"),
            "Other": _xcode(UNIT_TESTS, True, "Other", "Other")}}}}
    entries = [_entry("App/Main.swift", ["Bird"], []), _entry("Checks/Helper.swift", [], ["Bird"],
                                                              ["testable:Backyard_Birds"]),
               _entry("UITests/Flow.swift", [], []), _entry("Second/S.swift", [], ["Bird"], ["testable:App"]),
               _entry("Other/O.swift", [], [], ["XCTest"])]
    index = SwiftModuleIndex(model, entries)
    assert index.is_test("Checks/Helper.swift") and index.is_test("UITests/Flow.swift")
    assert not index.is_test("App/Main.swift")
    assert index.tested_by("App/Main.swift") == frozenset(
        {"B.xcodeproj/Checks", "B.xcodeproj/UITests", "B.xcodeproj/Second"})
    assert index.tested_by("Other/O.swift") == frozenset()


def test_an_xcode_target_gets_function_links_as_a_target_does():
    """Gap filled by the manifest-target precedent (the design is silent): an Xcode target is own by name, so a bare
    call of its public free function links through import MyKit, as for a target of a manifest, unlike a folder
    module (mutant: function links for targets of a manifest only)"""
    model = {"packages": {}, "files": {"MyKit/Ext.swift": "P.xcodeproj/MyKit", "Screens/Home.swift": "P.xcodeproj/App"},
             "projects": {"P.xcodeproj": {"name": "P", "targets": {
                 "App": _xcode(module_name="App", folder="Screens"),
                 "MyKit": _xcode("com.apple.product-type.framework", module_name="MyKit", folder="MyKit")}}}}
    entries = [_member_entry("MyKit/Ext.swift", [("send", "public", "func")]),
               _member_entry("Screens/Home.swift", functions=["send"], imports=["MyKit"])]
    index = SwiftModuleIndex(model, entries)
    assert [(link.source, link.name, link.module) for link in index.links("Screens/Home.swift")] == [
        ("MyKit", "send", "P.xcodeproj/MyKit")]
