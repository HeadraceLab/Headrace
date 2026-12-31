"""The Swift module model over Xcode project files (design 2026-11-06, section 3; tests B-1): the targets
of a project own their files, synchronized folders and addition sets, the caps and the memo, and the
budgets (split out of tests/test_swift_package_model.py, which keeps the pinned memory test)."""
import sys
import pytest
import os

from headrace import swift_package_files, swift_packages
from headrace.swift_packages import SwiftModuleIndex, swift_manifest_signature, swift_package_model

from _xcode_projects import APP, FRAMEWORK, UI, UNIT, folder, target, xcode_project
from test_swift_package_model import _write, _project_file

# The words of the row "xcode model" (budgets.TABLE), in the frame of the other budgets reached (the lead's ruling (2)
# on M2 of the second look at line R-E): what stops the read, the bound, and what is not used
XCODE_WORDS = ("it lists more files, exclusions and dependencies than it has bytes, or its paths and names come to "
               "more than 16 characters for each byte of the file; its targets are not used to resolve Swift imports")


# ---------- Xcode project files (design 2026-11-06, section 3; tests B-1) ----------

def _record(product_type=APP, test=False, module_name="", folder_name=None, folders=None, dependencies=()):
    return {"product_type": product_type, "test": test, "module_name": module_name, "folder": folder_name,
            "folders": dict(folders or {}), "dependencies": list(dependencies)}


def test_the_targets_of_an_xcode_project_own_their_files(tmp_path):
    """Decisions 4, 7 (Backyard Birds' shape): the targets of an Xcode-only repository's project file own the files
    they compile; the model gains projects (name, and each target with product_type, test, module_name from its
    PRODUCT_NAME, folder, folders, dependencies); a file no target lists keeps its folder module (mutants: no claim,
    the folder rule for every file; the target name as module name; no folder)"""
    files = {"Multiplatform/App.swift": "", "Multiplatform/Views/Row.swift": "", "Multiplatform/Unlisted.swift": "",
             "Watch/WatchApp.swift": "", "Widgets/Widget.swift": "", "Tools/gen.swift": ""}
    _write(tmp_path, files)
    _project_file(tmp_path, "Backyard Birds.xcodeproj", xcode_project([
        target("Backyard Birds", ["Multiplatform/App.swift", "Multiplatform/Views/Row.swift", "Multiplatform/Logo.m"],
               dependencies=["Widgets", "Backyard Birds (Watch)"], settings={"PRODUCT_NAME": "Backyard Birds"}),
        target("Backyard Birds (Watch)", ["Watch/WatchApp.swift", "Multiplatform/App.swift"]),
        target("Widgets", ["Widgets/Widget.swift"], "com.apple.product-type.app-extension")]))
    model = swift_package_model(tmp_path, list(files))
    project = "Backyard Birds.xcodeproj"
    assert model["files"] == {
        "Multiplatform/App.swift": f"{project}/Backyard Birds", "Multiplatform/Views/Row.swift": f"{project}/Backyard Birds",
        "Multiplatform/Unlisted.swift": "Multiplatform/", "Watch/WatchApp.swift": f"{project}/Backyard Birds (Watch)",
        "Widgets/Widget.swift": f"{project}/Widgets", "Tools/gen.swift": "Tools/"}
    assert model["projects"] == {project: {"name": "Backyard Birds", "targets": {
        "Backyard Birds": _record(module_name="Backyard_Birds", folder_name="Multiplatform",
                                  dependencies=["Widgets", "Backyard Birds (Watch)"]),
        "Backyard Birds (Watch)": _record(module_name="Backyard_Birds__Watch_", folder_name="Watch"),
        "Widgets": _record("com.apple.product-type.app-extension", module_name="Widgets", folder_name="Widgets")}}}
    assert "xcode" not in model


def test_a_project_in_a_subdirectory_gives_repository_relative_paths(tmp_path):
    """M8: the reader's paths are relative to the directory holding the .xcodeproj; the model's are
    repository-relative: files and owned folders; an exclusion stays relative to its folder (Addendum 5, H2)
    (mutant: the reader's paths taken as they are)"""
    files = {"Examples/CaseStudies/SwiftUICaseStudies/Root.swift": "", "Examples/CaseStudies/Synced/New.swift": "",
             "Examples/CaseStudies/Synced/Old.swift": ""}
    _write(tmp_path, files)
    project = "Examples/CaseStudies/CaseStudies.xcodeproj"
    _project_file(tmp_path, project, xcode_project(
        [target("SwiftUICaseStudies", ["SwiftUICaseStudies/Root.swift"], owns=["Synced"])],
        [folder("Synced", {"SwiftUICaseStudies": ["Old.swift"]})]))
    model = swift_package_model(tmp_path, list(files))
    assert model["files"] == {
        "Examples/CaseStudies/SwiftUICaseStudies/Root.swift": f"{project}/SwiftUICaseStudies",
        "Examples/CaseStudies/Synced/New.swift": f"{project}/SwiftUICaseStudies",
        "Examples/CaseStudies/Synced/Old.swift": "Examples/CaseStudies/Synced/"}
    record = model["projects"][project]["targets"]["SwiftUICaseStudies"]
    assert record["folders"] == {"Examples/CaseStudies/Synced": ["Old.swift"]}
    assert record["folder"] is None
    assert model["projects"][project]["name"] == "CaseStudies"


def test_a_manifests_targets_own_their_files_before_the_project_file(tmp_path):
    """Design section 3, part 2 (Alamofire's shape): a target of a Package.swift owns its files whatever the project file lists; the
    project's targets still appear in projects; an example project's target owns its files below the package
    (mutant: the project file first)"""
    files = {"Package.swift": 'let package = Package(name: "Alamofire", targets: [.target(name: "Alamofire", '
                              'path: "Source"), .testTarget(name: "AlamofireTests", path: "Tests")])',
             "Source/Session.swift": "", "Tests/SessionTests.swift": "", "Example/Source/AppDelegate.swift": "",
             "Example/Source/Unlisted.swift": ""}
    _write(tmp_path, files)
    _project_file(tmp_path, "Alamofire.xcodeproj", xcode_project([
        target("Alamofire iOS", ["Source/Session.swift"], FRAMEWORK, settings={"PRODUCT_NAME": "Alamofire"}),
        target("Alamofire iOS Tests", ["Tests/SessionTests.swift"], UNIT, dependencies=["Alamofire iOS"])]))
    _project_file(tmp_path, "Example/iOS Example.xcodeproj",
                  xcode_project([target("iOS Example", ["Source/AppDelegate.swift"])]))
    model = swift_package_model(tmp_path, [rel for rel in files if rel.endswith(".swift")])
    assert model["files"] == {"Source/Session.swift": "./Alamofire", "Tests/SessionTests.swift": "./AlamofireTests",
                              "Example/Source/AppDelegate.swift": "Example/iOS Example.xcodeproj/iOS Example",
                              "Example/Source/Unlisted.swift": "Example/Source/"}
    assert set(model["projects"]) == {"Alamofire.xcodeproj", "Example/iOS Example.xcodeproj"}
    framework = model["projects"]["Alamofire.xcodeproj"]["targets"]["Alamofire iOS"]
    assert framework == _record(FRAMEWORK, module_name="Alamofire")
    assert model["projects"]["Alamofire.xcodeproj"]["targets"]["Alamofire iOS Tests"]["test"] is True


def test_an_empty_targets_manifest_with_xcode_targets_below_it(tmp_path):
    """Design section 3, part 2 (TCA's shape): Examples/Package.swift declares targets: [], so the targets of an example's project file
    own its app and test files, an unlisted file keeps its app folder and a nested package its files (the test at
    237 keeps the empty-directory behaviour)"""
    files = {"Package.swift": 'let package = Package(name: "tca", targets: [.target(name: "ComposableArchitecture")])',
             "Sources/ComposableArchitecture/Store.swift": "",
             "Examples/Package.swift": 'let package = Package(name: "Examples", products: [], targets: [])',
             "Examples/Todos/Todos/App.swift": "", "Examples/Todos/Todos/Extra.swift": "",
             "Examples/Todos/TodosTests/TodosTests.swift": ""}
    _write(tmp_path, files)
    project = "Examples/Todos/Todos.xcodeproj"
    _project_file(tmp_path, project, xcode_project([
        target("Todos", ["Todos/App.swift"]),
        target("TodosTests", ["TodosTests/TodosTests.swift"], UNIT, dependencies=["Todos"])]))
    model = swift_package_model(tmp_path, [rel for rel in files if rel.endswith(".swift")])
    assert model["files"] == {
        "Sources/ComposableArchitecture/Store.swift": "./ComposableArchitecture",
        "Examples/Todos/Todos/App.swift": f"{project}/Todos", "Examples/Todos/Todos/Extra.swift": "Examples/Todos/Todos/",
        "Examples/Todos/TodosTests/TodosTests.swift": f"{project}/TodosTests"}
    assert model["projects"][project]["targets"]["TodosTests"] == _record(
        UNIT, True, "TodosTests", "Examples/Todos/TodosTests", dependencies=["Todos"])
    assert model["xcode"] == ["Examples/Todos"]


def test_a_file_in_several_targets_and_projects_takes_the_first_non_test_target_of_the_deepest_project(tmp_path):
    """Decision 3: within a project the first non-test target in the project's order, else the first; among projects
    the deepest directory (mutants: the first target; the shallowest project)"""
    files = {"Shared/S.swift": "", "Shared/Deep.swift": "", "Shared/OnlyTests.swift": ""}
    _write(tmp_path, files)
    _project_file(tmp_path, "App.xcodeproj", xcode_project([
        target("AppTests", ["Shared/S.swift", "Shared/OnlyTests.swift"], UNIT),
        target("App", ["Shared/S.swift"]), target("Other", ["Shared/S.swift", "Shared/Deep.swift"]),
        target("MoreTests", ["Shared/OnlyTests.swift"], UI)]))
    _project_file(tmp_path, "Shared/Inner.xcodeproj", xcode_project([target("Inner", ["Deep.swift"])]))
    model = swift_package_model(tmp_path, list(files))
    assert model["files"] == {"Shared/S.swift": "App.xcodeproj/App", "Shared/Deep.swift": "Shared/Inner.xcodeproj/Inner",
                              "Shared/OnlyTests.swift": "App.xcodeproj/AppTests"}


def test_a_file_listed_by_several_targets_takes_the_first_non_test_one_whatever_lists_it(tmp_path):
    """Addendum 5, H1 (decision 3 for explicit memberships too): the target owning a synchronized folder, the target
    an exception set adds a file to, and the targets whose Sources phases list it compete in one order: the deepest
    project, then the non-test targets before the test bundles, then the project's order (mutants: a listing or an
    addition before the folder owner; the shallow project's listing before the deep project's folder)"""
    from headrace.swift_packages import SwiftModuleIndex
    cases = [
        ([target("App", owns=["A"]), target("Widget", product_type="com.apple.product-type.app-extension")],
         [folder("A", {"Widget": ["x.swift"]})], "P.xcodeproj/App"),
        ([target("App", owns=["A"]), target("AppTests", product_type=UNIT)], [folder("A", {"AppTests": ["x.swift"]})],
         "P.xcodeproj/App"),
        ([target("AppTests", product_type=UNIT, owns=["A"]), target("App", files=["A/x.swift"])], [folder("A")],
         "P.xcodeproj/App"),
        ([target("AppTests", ["A/x.swift"], UNIT), target("App", owns=["A"])], [folder("A")], "P.xcodeproj/App"),
        ([target("Kit", owns=["A"]), target("App", ["A/x.swift"])], [folder("A")], "P.xcodeproj/Kit")]
    for number, (targets, folders, expected) in enumerate(cases):
        root = tmp_path / str(number)
        files = {"A/x.swift": "", "A/y.swift": ""}
        _write(root, files)
        _project_file(root, "P.xcodeproj", xcode_project(targets, folders))
        model = swift_package_model(root, list(files))
        assert model["files"]["A/x.swift"] == expected, number
        assert SwiftModuleIndex(model).is_test("A/x.swift") is False, number
    # A deeper project's folder against a shallower project's listing: the deeper project wins
    root = tmp_path / "deep"
    files = {"Inner/A/x.swift": "", "Inner/A/y.swift": ""}
    _write(root, files)
    _project_file(root, "Outer.xcodeproj", xcode_project([target("Outer", ["Inner/A/x.swift"])]))
    _project_file(root, "Inner/Inner.xcodeproj", xcode_project([target("In", owns=["A"])], [folder("A")]))
    assert swift_package_model(root, list(files))["files"] == {"Inner/A/x.swift": "Inner/Inner.xcodeproj/In",
                                                               "Inner/A/y.swift": "Inner/Inner.xcodeproj/In"}


def test_synchronized_folders_and_addition_sets_claim_scanned_files(tmp_path):
    """H1, M5, Addendum 3 (WWDC's shape): an owned folder holds the files at or under it less its exclusions (a file,
    a directory, an explicit folder); an exception set of a folder the target does not own adds a file, or the files
    at or under a directory; a file both added to one target and held by another's folder goes to the first in
    decision 3's order (mutants: no exclusions; exclusions exact only; no additions; additions of .swift names
    only)"""
    files = {"App/Main.swift": "", "App/Legacy.swift": "", "App/Old/O.swift": "", "App/Resources/R.swift": "",
             "Helpers/H.swift": "", "Helpers/Other.swift": "", "Helpers/Sub/X.swift": "", "Kit/K.swift": "",
             "Kit/Shared.swift": ""}
    _write(tmp_path, files)
    _project_file(tmp_path, "WWDC.xcodeproj", xcode_project(
        [target("App", owns=["App"]), target("Kit", [], FRAMEWORK, owns=["Kit"])],
        [folder("App", {"App": ["Legacy.swift", "Old"]}, explicit=["Resources"]),
         folder("Helpers", {"App": ["H.swift", "/Sub"]}), folder("Kit", {"App": ["Shared.swift"]})]))
    model = swift_package_model(tmp_path, list(files))
    assert model["files"] == {
        "App/Main.swift": "WWDC.xcodeproj/App", "App/Legacy.swift": "App/", "App/Old/O.swift": "App/",
        "App/Resources/R.swift": "App/", "Helpers/H.swift": "WWDC.xcodeproj/App", "Helpers/Other.swift": "Helpers/",
        "Helpers/Sub/X.swift": "WWDC.xcodeproj/App", "Kit/K.swift": "WWDC.xcodeproj/Kit",
        "Kit/Shared.swift": "WWDC.xcodeproj/App"}
    targets = model["projects"]["WWDC.xcodeproj"]["targets"]
    assert targets["App"]["folders"] == {"App": ["Legacy.swift", "Old", "Resources"]}
    assert targets["Kit"]["folders"] == {"Kit": []} and targets["Kit"]["folder"] == "Kit"
    assert targets["App"]["folder"] is None


def test_paths_leaving_the_root_or_absolute_are_not_claimed(tmp_path):
    """L4, decision 1: a SOURCE_ROOT reference with an absolute path claims nothing (the model's _rel strips a leading
    / and is no guard), nor does one leaving the root; a .. that stays inside it is kept (mutant: _rel on the
    reader's paths); nothing leaving the root reaches the model's projects (M4)"""
    files = {"etc/x.swift": "", "Source/A.swift": "", "Example/Main.swift": ""}
    _write(tmp_path, files)
    _project_file(tmp_path, "Example/Example.xcodeproj", xcode_project(
        [target("Example", ["../Source/A.swift", "../../outside/B.swift", "Main.swift"])],
        references=[{"id": "ABSOLUTE", "path": "/etc/x.swift", "sourceTree": "SOURCE_ROOT"},
                    {"id": "UP", "path": "../../etc/x.swift", "sourceTree": "SOURCE_ROOT"}]))
    model = swift_package_model(tmp_path, list(files))
    key = "Example/Example.xcodeproj/Example"
    assert model["files"] == {"etc/x.swift": "etc/", "Source/A.swift": key, "Example/Main.swift": key}
    # Addendum 5, M4: a synchronized folder leaving the root, and an exclusion leaving its folder, appear nowhere in
    # the model's projects (mutant: _in_project keeping ..)
    _project_file(tmp_path, "Example/Example.xcodeproj", xcode_project(
        [target("Example", ["Main.swift"], owns=["../../Outside", "../Source"])],
        [folder("../../Outside"), folder("../Source", {"Example": ["../../../etc/x.swift", "Old.swift"]})]))
    model = swift_package_model(tmp_path, list(files))
    assert model["projects"]["Example/Example.xcodeproj"]["targets"]["Example"]["folders"] == {"Source": ["Old.swift"]}
    assert ".." not in repr(model["projects"])


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_a_project_file_that_is_no_regular_file_or_lies_outside_the_root_gives_no_targets(tmp_path, monkeypatch):
    """H4: a project.pbxproj that is a symlink to a FIFO is never opened (the build returns), one whose real path
    lies outside the root gives no targets, and a missing one logs nothing (mutants: open without the stat; no
    real-path check). The first two are refused by the one reader and said as a warning, which names them by their
    path in the project (brief w73, ruling 1 and the lead's condition on F8: no reader passes an odd entry over in
    silence)"""
    logged = []
    monkeypatch.setattr(swift_package_files, "write_log", lambda message, level="info": logged.append((level, message)))
    monkeypatch.setattr("headrace.budgets.write_log", lambda message, level="info": logged.append((level, message)))
    root = tmp_path / "repo"
    files = {"App/A.swift": "", "Linked/L.swift": "", "Missing/M.swift": ""}
    _write(root, files)
    outside = tmp_path / "elsewhere.pbxproj"
    outside.write_text(xcode_project([target("Linked", ["Linked/L.swift"])]), encoding="utf-8")
    (root / "Linked.xcodeproj").mkdir()
    (root / "Linked.xcodeproj" / "project.pbxproj").symlink_to(outside)
    (root / "Missing.xcodeproj").mkdir()
    if hasattr(os, "mkfifo"):
        fifo = tmp_path / "pipe"
        os.mkfifo(fifo)
        (root / "App.xcodeproj").mkdir()
        (root / "App.xcodeproj" / "project.pbxproj").symlink_to(fifo)
    model = swift_package_model(root, list(files))
    assert model["files"] == {"App/A.swift": "App/", "Linked/L.swift": "Linked/", "Missing/M.swift": "Missing/"}
    assert "projects" not in model
    warnings = sorted(message.split(":")[0] for level, message in logged if level == "warning")
    expected = ["cannot read Linked.xcodeproj/project.pbxproj"]
    if hasattr(os, "mkfifo"):
        expected.insert(0, "cannot read App.xcodeproj/project.pbxproj")
    assert warnings == expected, logged


def test_a_project_file_above_the_cap_or_unreadable_keeps_the_folder_rule_with_one_warning(tmp_path, monkeypatch):
    """Decision 9: a project file above 8,388,608 bytes, or one that cannot be read, gives no targets and logs one
    warning naming it (mutant: no cap in the model's read; no warning)"""
    logged = []
    monkeypatch.setattr(swift_package_files, "write_log", lambda message, level="info": logged.append((level, message)))
    monkeypatch.setattr("headrace.budgets.write_log", lambda message, level="info": logged.append((level, message)))
    files = {"App/A.swift": ""}
    _write(tmp_path, files)
    text = xcode_project([target("App", ["App/A.swift"])])
    _project_file(tmp_path, "App.xcodeproj", text + "//" + "x" * ((8 << 20) - len(text) - 2) + "\n")
    assert (tmp_path / "App.xcodeproj" / "project.pbxproj").stat().st_size == (8 << 20) + 1
    model = swift_package_model(tmp_path, list(files))
    assert model["files"] == {"App/A.swift": "App/"} and "projects" not in model
    assert logged == [("warning", "App.xcodeproj/project.pbxproj is larger than 8388608 bytes; its targets are not "
                                  "used to resolve Swift imports")]
    logged.clear()
    _project_file(tmp_path, "App.xcodeproj", text)
    monkeypatch.setattr(swift_package_files, "_PBXPROJ_MEMO", {})
    from headrace import repository_files
    real_open = os.open

    def refuse(path, *args, **kwargs):  # the open of the one reader of repository files
        if str(path).endswith("project.pbxproj"):
            raise PermissionError(13, "Permission denied")
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(repository_files.os, "open", refuse)
    model = swift_package_model(tmp_path, list(files))
    assert model["files"] == {"App/A.swift": "App/"}
    assert logged == [("warning", "cannot read App.xcodeproj/project.pbxproj: Permission denied; its targets are not "
                                  "used to resolve Swift imports")]
    monkeypatch.setattr(repository_files.os, "open", real_open)
    assert swift_package_model(tmp_path, list(files))["files"] == {"App/A.swift": "App.xcodeproj/App"}


def test_a_project_file_is_parsed_once_per_change(tmp_path, monkeypatch):
    """M7: the memo answers by (absolute path, size, mtime_ns): two builds parse once, a touched file parses again,
    and the 65th project file evicts the first (mutants: no memo; a memo without the mtime; no bound)"""
    parsed = []
    real = swift_packages.read_pbxproj
    monkeypatch.setattr(swift_package_files, "read_pbxproj", lambda text: parsed.append(1) or real(text))
    monkeypatch.setattr(swift_package_files, "_PBXPROJ_MEMO", {})
    files = {"App/A.swift": ""}
    _write(tmp_path, files)
    _project_file(tmp_path, "App.xcodeproj", xcode_project([target("App", ["App/A.swift"])]))
    first = swift_package_model(tmp_path, list(files))
    assert swift_package_model(tmp_path, list(files)) == first and len(parsed) == 1
    os.utime(tmp_path / "App.xcodeproj" / "project.pbxproj", ns=(1, 1))
    swift_package_model(tmp_path, list(files))
    assert len(parsed) == 2
    many = tmp_path / "many"
    for number in range(64):
        _project_file(many, f"P{number}/P.xcodeproj", xcode_project([target("P", ["A.swift"])]))
        _write(many, {f"P{number}/A.swift": ""})
        swift_package_model(many, [f"P{number}/A.swift"])
    assert len(parsed) == 66 and len(swift_package_files._PBXPROJ_MEMO) == 64
    swift_package_model(tmp_path, list(files))
    assert len(parsed) == 67


def test_the_manifest_signature_covers_project_files(tmp_path):
    """Section 4: the project.pbxproj of every .xcodeproj on the way from the files up to the root is listed, so an
    edit of a project file alone rebuilds the results; one elsewhere, or a directory without one, is not (mutant:
    manifests only)"""
    _write(tmp_path, {"App/A.swift": "", "Other/B.txt": ""})
    _project_file(tmp_path, "App.xcodeproj", xcode_project([target("App", ["App/A.swift"])]))
    _project_file(tmp_path, "App/Inner.xcodeproj", "{}\n")
    _project_file(tmp_path, "Other/Other.xcodeproj", "{}\n")
    (tmp_path / "Empty.xcodeproj").mkdir()
    (tmp_path / "Work.xcworkspace").mkdir()
    signature = swift_manifest_signature(tmp_path, ["App/A.swift"])
    assert [item[0] for item in signature] == ["App.xcodeproj/project.pbxproj", "App/Inner.xcodeproj/project.pbxproj"]
    project = tmp_path / "App.xcodeproj" / "project.pbxproj"
    os.utime(project, ns=(1, 1))
    assert swift_manifest_signature(tmp_path, ["App/A.swift"]) != signature


def test_the_model_keeps_exclusions_relative_and_stays_within_sixteen_times_the_project_file(tmp_path, monkeypatch):
    """Addendum 5, H2: the folders of the model's projects keep their exclusions relative to the folder; the
    characters the model produces from a project file (folder keys made repository-relative, exclusions) count against
    sixteen times its size, above which the project gives no targets: 120 targets each owning the same 120 short
    folders of a project 401 characters deep, with one warning naming it (mutant: no budget in the model; no
    warning)"""
    monkeypatch.setattr(swift_package_files, "_PBXPROJ_MEMO", {})
    logged = []
    monkeypatch.setattr(swift_package_files, "write_log", lambda message, level="info": logged.append((level, message)))
    monkeypatch.setattr("headrace.budgets.write_log", lambda message, level="info": logged.append((level, message)))
    directory = "d" * 200 + "/" + "e" * 200
    names = [f"f{number}" for number in range(120)]
    files = {f"{directory}/{names[0]}/A.swift": ""}
    _write(tmp_path, files)
    _project_file(tmp_path, f"{directory}/P.xcodeproj", xcode_project(
        [target(f"T{number}", owns=names) for number in range(120)], [folder(name) for name in names]))
    model = swift_package_model(tmp_path, list(files))
    assert "projects" not in model and model["files"] == {f"{directory}/{names[0]}/A.swift": f"{directory}/f0/"}
    assert logged == [("warning", f"{directory}/P.xcodeproj/project.pbxproj: " + XCODE_WORDS)]
    logged.clear()
    _project_file(tmp_path, f"{directory}/P.xcodeproj", xcode_project(
        [target(f"T{number}", owns=names[:2]) for number in range(4)],
        [folder(names[0], {"T0": ["Old/"]}), folder(names[1])]))
    model = swift_package_model(tmp_path, list(files))
    assert model["files"] == {f"{directory}/{names[0]}/A.swift": f"{directory}/P.xcodeproj/T0"}
    assert model["projects"][f"{directory}/P.xcodeproj"]["targets"]["T0"]["folders"] == {
        f"{directory}/f0": ["Old"], f"{directory}/f1": []}


def test_the_additions_count_against_the_models_budget(monkeypatch):
    """Ruling O1 (review of wave 4): the additions a target's exception sets make count against the sixteen
    characters per byte of the project file, as its folders and exclusions do: the same target fits without them
    and runs over with them, with the warning. Mutant: additions left out of the budget"""
    logged = []
    monkeypatch.setattr(swift_package_files, "write_log", lambda message, level="info": logged.append(level))
    monkeypatch.setattr("headrace.budgets.write_log", lambda message, level="info": logged.append(level))
    plain = {"App": {"folders": {"Sh": []}}}
    records, left = swift_package_files._project_records("", "P.xcodeproj", plain, 4)
    assert list(records) == ["App"] and left == 64 - 2 and logged == []
    added = {"App": {"folders": {"Sh": []}, "additions": {"Sh": ["a" * 40, "b" * 30]}}}
    records, left = swift_package_files._project_records("", "P.xcodeproj", added, 4)
    assert records == {} and left == 64 - 2 - (2 + 41 + 31) and logged == ["warning"]


def test_a_folder_keeps_the_first_owner_of_each_exclusion_set_and_at_most_64_sets(tmp_path):
    """Addendum 5, H3: the owners of one synchronized folder are collapsed by exclusion set (the first owner of a set
    decides for it) and at most 64 distinct sets are kept per folder, later ones ignored (the Known limitations entry
    for Swift): 100 targets own A, target i excluding every file but f{i}.swift; f10 goes to T10, f70 to no target,
    and a second owner with the same set as T0 never shows (mutant: no cap)"""
    names = [f"f{number}.swift" for number in range(100)]
    files = {f"A/{name}": "" for name in names}
    _write(tmp_path, files)
    targets = [target(f"T{number}", owns=["A"]) for number in range(100)]
    exceptions = {f"T{number}": [name for name in names if name != names[number]] for number in range(100)}
    _project_file(tmp_path, "P.xcodeproj", xcode_project(targets, [folder("A", exceptions)]))
    model = swift_package_model(tmp_path, list(files))
    assert model["files"]["A/f0.swift"] == "P.xcodeproj/T0" and model["files"]["A/f10.swift"] == "P.xcodeproj/T10"
    assert model["files"]["A/f63.swift"] == "P.xcodeproj/T63" and model["files"]["A/f70.swift"] == "A/"
    del model["files"]["A/f70.swift"]
    index = SwiftModuleIndex(model)
    assert index.owner("A/new.swift") == "P.xcodeproj/T0" and index.owner("A/f70.swift") == "A/"


def test_a_target_name_with_a_slash_keeps_its_second_name_and_its_tests(tmp_path):
    """Addendum 5, L4 (the review's input): target "App/iOS" holds App/A.swift; its key P.xcodeproj/App/iOS splits
    at the .xcodeproj boundary, so its folder (second name) is App and the test bundle "Unit/Tests" depending on it
    tests it (mutant: the key split at its last /)"""
    files = {"App/A.swift": "", "Tests/T.swift": ""}
    _write(tmp_path, files)
    _project_file(tmp_path, "P.xcodeproj", xcode_project([
        target("App/iOS", ["App/A.swift"]),
        target("Unit/Tests", ["Tests/T.swift"], UNIT, dependencies=["App/iOS"])]))
    model = swift_package_model(tmp_path, list(files))
    assert model["files"] == {"App/A.swift": "P.xcodeproj/App/iOS", "Tests/T.swift": "P.xcodeproj/Unit/Tests"}
    assert model["projects"]["P.xcodeproj"]["targets"]["App/iOS"]["folder"] == "App"
    assert model["projects"]["P.xcodeproj"]["targets"]["Unit/Tests"]["folder"] == "Tests"
    index = SwiftModuleIndex(model)
    assert index.module_kind("P.xcodeproj/App/iOS") == "xcode_target"
    assert index.tested_by("App/A.swift") == frozenset({"P.xcodeproj/Unit/Tests"})


def test_a_project_file_over_the_readers_budget_is_named_at_every_build_and_read_once(tmp_path, monkeypatch):
    """Coordinator's addition (a) to Addendum 5, H2: a project file whose read stops at the reader's budget (the
    250-group chain of 20,000 references) gives no targets and logs a warning naming it (mutant: no warning). The
    memo keeps the refusal with the result: a memoised second build reads nothing again and names the file again, in
    its own check in hand too (the third look at line R-E, F4; the lead's ruling 3 of brief w76: as rust_lints' memo)"""
    from test_swift_xcode import _amplified
    from headrace.result_notes import check_in_hand
    monkeypatch.setattr(swift_package_files, "_PBXPROJ_MEMO", {})
    logged = []
    monkeypatch.setattr(swift_package_files, "write_log", lambda message, level="info": logged.append((level, message)))
    monkeypatch.setattr("headrace.budgets.write_log", lambda message, level="info": logged.append((level, message)))
    read = []
    original = swift_package_files.read_pbxproj
    monkeypatch.setattr(swift_package_files, "read_pbxproj", lambda text: read.append(1) or original(text))
    _write(tmp_path, {"x.swift": ""})
    _project_file(tmp_path, "App.xcodeproj", _amplified(20_000, "references"))
    said = "App.xcodeproj/project.pbxproj: " + XCODE_WORDS
    for asking in (1, 2):
        with check_in_hand() as collector:
            assert "projects" not in swift_package_model(tmp_path, ["x.swift"])
        assert [note for note in collector.notes() if note.startswith(said)], (asking, collector.notes())
    assert logged == [("warning", said)] * 2
    assert read == [1]


def test_the_memo_retains_at_most_its_bound_of_characters(tmp_path, monkeypatch):
    """Coordinator's addition (b) to Addendum 5: the memo of read project files keeps at most 64 MB of characters
    of results in all (_PBXPROJ_MEMO_CHARACTERS), the oldest evicted first, and a result larger than the bound is
    not kept; here the bound is lowered so that a run of large results crosses it (mutant: entries evicted by
    count only)"""
    assert swift_package_files._PBXPROJ_MEMO_CHARACTERS == 64 << 20
    monkeypatch.setattr(swift_package_files, "_PBXPROJ_MEMO", {})
    monkeypatch.setattr(swift_package_files, "_PBXPROJ_MEMO_CHARACTERS", 100_000)
    names = [f"Sources/File{number:05d}.swift" for number in range(1500)]
    keys = []
    for number in range(10):
        root = tmp_path / f"r{number}"
        _write(root, {"x.swift": ""})
        _project_file(root, "P.xcodeproj", xcode_project([target("App", names)]))
        swift_package_model(root, ["x.swift"])
        keys.append(str(root))
        held = swift_package_files._PBXPROJ_MEMO
        assert sum(size for _, size in held.values()) <= 100_000
        assert any(key[0].startswith(keys[-1] + os.sep) for key in held)
    assert len(swift_package_files._PBXPROJ_MEMO) < 10
    assert not any(key[0].startswith(keys[0] + os.sep) for key in swift_package_files._PBXPROJ_MEMO)
    monkeypatch.setattr(swift_package_files, "_PBXPROJ_MEMO_CHARACTERS", 1000)
    swift_package_model(tmp_path / "r0", ["x.swift"])
    assert swift_package_files._PBXPROJ_MEMO == {}
