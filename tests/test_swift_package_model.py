"""The Swift module model (swift_packages.swift_package_model, design 2.3, D3, D16, O-5, O-8, findings 8 to 10, 25,
28, 32): every Package.swift from a scanned .swift file up to the root is a package; a file belongs to the target of
its nearest package whose path holds it (the longest path, minus exclude:, within sources:); targets without path:
take SwiftPM's default directories, with the single-target layout; a manifest without targets falls back to the
conventions; a file under no target belongs to the implicit module of the nearest directory below its package that
holds an .xcodeproj or .xcworkspace, else to its package's; in a repository without a root manifest, a file under no
package belongs to the module of its top-level directory, or to "" in the root. The manifest signature lists every
manifest and variant the model of the files depends on."""
import tracemalloc
from pathlib import Path

import pytest

from headrace import Headrace, swift_package_files
from headrace.swift_packages import swift_package_model

CORE = '''// swift-tools-version:5.9
import PackageDescription
let package = Package(
    name: "App",
    products: [.library(name: "AppKit", targets: ["Core", "Util"])],
    targets: [
        .target(name: "Core", dependencies: ["Util", .product(name: "Logging", package: "swift-log")]),
        .target(name: "Util"),
        .executableTarget(name: "cli", dependencies: ["Core"], path: "Tools/cli"),
        .testTarget(name: "CoreTests", dependencies: ["Core"]),
        .plugin(name: "Lint", capability: .buildTool()),
    ]
)
'''


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _model(root: Path, files: dict) -> dict:
    _write(root, files)
    return swift_package_model(root, [rel for rel in files if rel.endswith(".swift")])


def test_literal_targets_with_default_paths(tmp_path):
    """Mutant: put a test target under Sources (Tests is the first predefined test directory); or a plugin under
    Sources"""
    model = _model(tmp_path, {"Package.swift": CORE, "Sources/Core/User.swift": "struct User {}\n",
                              "Sources/Util/Log.swift": "enum Log {}\n", "Tools/cli/main.swift": "print(1)\n",
                              "Tests/CoreTests/UserTests.swift": "import XCTest\n",
                              "Plugins/Lint/Plugin.swift": "struct P {}\n"})
    package = model["packages"]["."]
    assert package["name"] == "App" and package["products"] == {"AppKit": ["Core", "Util"]}
    assert package["targets"] == {
        "Core": {"kind": "target", "path": "Sources/Core", "dependencies": ["Util", "product:swift-log/Logging"],
                 "test": False, "exported": [], "exclude": [], "sources": None},
        "Util": {"kind": "target", "path": "Sources/Util", "dependencies": [], "test": False, "exported": [],
                 "exclude": [], "sources": None},
        "cli": {"kind": "executableTarget", "path": "Tools/cli", "dependencies": ["Core"], "test": False,
                "exported": [], "exclude": [], "sources": None},
        "CoreTests": {"kind": "testTarget", "path": "Tests/CoreTests", "dependencies": ["Core"], "test": True,
                      "exported": [], "exclude": [], "sources": None},
        "Lint": {"kind": "plugin", "path": "Plugins/Lint", "dependencies": [], "test": False, "exported": [],
                 "exclude": [], "sources": None},
    }
    assert model["files"] == {"Sources/Core/User.swift": "./Core", "Sources/Util/Log.swift": "./Util",
                              "Tools/cli/main.swift": "./cli", "Tests/CoreTests/UserTests.swift": "./CoreTests",
                              "Plugins/Lint/Plugin.swift": "./Lint"}


def test_the_first_predefined_directory_that_exists(tmp_path):
    """SwiftyJSON keeps its sources in Source/ without path: (mutant: Sources only)"""
    model = _model(tmp_path, {
        "Package.swift": 'let package = Package(name: "SwiftyJSON", targets: [.target(name: "SwiftyJSON"), '
                         '.testTarget(name: "SwiftJSONTests", dependencies: ["SwiftyJSON"])])',
        "Source/SwiftyJSON/SwiftyJSON.swift": "public struct JSON {}\n",
        "Tests/SwiftJSONTests/BaseTests.swift": "import XCTest\n"})
    assert model["files"] == {"Source/SwiftyJSON/SwiftyJSON.swift": "./SwiftyJSON",
                              "Tests/SwiftJSONTests/BaseTests.swift": "./SwiftJSONTests"}
    assert model["packages"]["."]["targets"]["SwiftyJSON"]["path"] == "Source/SwiftyJSON"


def test_a_path_argument_overrides_the_default(tmp_path):
    """Alamofire: path: "Source" and path: "Tests", with exclude: holding a name with a space"""
    model = _model(tmp_path, {
        "Package.swift": 'let package = Package(name: "Alamofire", targets: [.target(name: "Alamofire", '
                         'path: "Source", exclude: ["Info.plist"]), .testTarget(name: "AlamofireTests", '
                         'dependencies: ["Alamofire"], path: "Tests", exclude: ["Info.plist", "Test Data"])])',
        "Source/Core/Session.swift": "open class Session {}\n",
        "Tests/SessionTests.swift": "import XCTest\n",
        "Tests/Test Data/Fixture.swift": "struct Fixture {}\n"})
    assert model["files"] == {"Source/Core/Session.swift": "./Alamofire", "Tests/SessionTests.swift":
                              "./AlamofireTests", "Tests/Test Data/Fixture.swift": "./"}
    # The model records exclude: and sources: project-relative (B-7, D-9), so owner() places a new file alike
    targets = model["packages"]["."]["targets"]
    assert targets["AlamofireTests"]["exclude"] == ["Tests/Info.plist", "Tests/Test Data"]
    assert targets["Alamofire"]["sources"] is None


def test_sources_restricts_a_target(tmp_path):
    """Mutant: ignore sources: (Other.swift joins the target)"""
    model = _model(tmp_path, {
        "Package.swift": 'let package = Package(name: "p", targets: [.target(name: "A", '
                         'sources: ["Core", "Main.swift"])])',
        "Sources/A/Core/C.swift": "", "Sources/A/Main.swift": "", "Sources/A/Other.swift": "",
        "Sources/A/CoreExtra/X.swift": ""})
    assert model["files"] == {"Sources/A/Core/C.swift": "./A", "Sources/A/Main.swift": "./A",
                              "Sources/A/Other.swift": "./", "Sources/A/CoreExtra/X.swift": "./"}
    assert model["packages"]["."]["targets"]["A"]["sources"] == ["Sources/A/Core", "Sources/A/Main.swift"]


def test_the_single_target_layout(tmp_path):
    """SwiftPM 5.9: the only non-test target owns Sources itself when Sources holds .swift files directly and
    Sources/<name> does not exist; the only test target owns Tests (mutant: never apply the layout)"""
    model = _model(tmp_path, {
        "Package.swift": 'let package = Package(name: "Tool", targets: [.executableTarget(name: "Tool"), '
                         '.testTarget(name: "ToolTests", dependencies: ["Tool"])])',
        "Sources/main.swift": "print(1)\n", "Sources/Helpers/Help.swift": "struct Help {}\n",
        "Tests/ToolTests.swift": "import XCTest\n"})
    assert model["packages"]["."]["targets"]["Tool"]["path"] == "Sources"
    assert model["packages"]["."]["targets"]["ToolTests"]["path"] == "Tests"
    assert set(model["files"].values()) == {"./Tool", "./ToolTests"}


def test_the_single_target_layout_needs_one_target_of_its_kind(tmp_path):
    """Mutant: apply the layout to one of two non-test targets"""
    model = _model(tmp_path, {
        "Package.swift": 'let package = Package(name: "p", targets: [.target(name: "A"), .target(name: "B")])',
        "Sources/loose.swift": "", "Sources/B/b.swift": ""})
    assert model["files"] == {"Sources/loose.swift": "./", "Sources/B/b.swift": "./B"}
    assert model["packages"]["."]["targets"]["A"]["path"] == "Sources/A"


def test_the_single_target_layout_needs_swift_files_directly_in_the_directory(tmp_path):
    """TDD-3: the only target of its kind owns Sources only when Sources holds .swift files directly (mutant: drop
    that condition, Other/B.swift joins Lib)"""
    model = _model(tmp_path, {
        "Package.swift": 'let package = Package(name: "p", targets: [.target(name: "Lib")])',
        "Sources/Other/B.swift": ""})
    assert model["files"] == {"Sources/Other/B.swift": "./"}
    assert model["packages"]["."]["targets"]["Lib"]["path"] == "Sources/Lib"


@pytest.mark.parametrize("directory", ["Sources", "Source", "src", "srcs"])
def test_every_default_source_directory(tmp_path, directory):
    """TDD-4: SwiftPM's predefined source directories, in its order (mutant: Sources and Source only)"""
    model = _model(tmp_path, {
        "Package.swift": 'let package = Package(name: "p", targets: [.target(name: "Lib")])',
        f"{directory}/Lib/A.swift": ""})
    assert model["files"] == {f"{directory}/Lib/A.swift": "./Lib"}


def test_the_first_default_source_directory_wins(tmp_path):
    """TDD-4: with Sources and src both present, Sources holds the target"""
    model = _model(tmp_path, {
        "Package.swift": 'let package = Package(name: "p", targets: [.target(name: "Lib")])',
        "Sources/Lib/A.swift": "", "src/Lib/B.swift": ""})
    assert model["files"] == {"Sources/Lib/A.swift": "./Lib", "src/Lib/B.swift": "./"}


def test_a_manifest_without_targets_falls_back_to_the_conventions(tmp_path):
    """D3: each directory under Sources is a target named after it, each under Tests a test target (mutant: no
    fallback, every file in the implicit module)"""
    model = _model(tmp_path / "pkg", {
        "Package.swift": "let targets = makeTargets()\nlet package = Package(name: \"Gen\", targets: targets)\n",
        "Sources/Core/a.swift": "", "Sources/Net/b.swift": "", "Tests/CoreTests/aTests.swift": ""})
    targets = model["packages"]["."]["targets"]
    assert {name: (target["kind"], target["path"], target["test"]) for name, target in targets.items()} == {
        "Core": ("conventional", "Sources/Core", False), "Net": ("conventional", "Sources/Net", False),
        "CoreTests": ("conventional", "Tests/CoreTests", True)}
    assert model["files"]["Tests/CoreTests/aTests.swift"] == "./CoreTests"


def test_the_conventions_with_sources_holding_files_only(tmp_path):
    """Sources with .swift files and no directories is one target named after the package directory"""
    model = _model(tmp_path / "MyTool", {"Package.swift": 'let package = Package(name: "x")\n',
                                         "Sources/main.swift": "print(1)\n"})
    assert model["files"] == {"Sources/main.swift": "./MyTool"}
    nested = _model(tmp_path / "repo", {"Package.swift": 'let package = Package(name: "x")\n',
                                        "Kit/Package.swift": 'let package = Package(name: "Kit")\n',
                                        "Kit/Sources/k.swift": ""})
    assert nested["files"] == {"Kit/Sources/k.swift": "Kit/Kit"}


def test_nested_packages_own_their_files(tmp_path):
    """D16: the nearest Package.swift owns a file; a nested package's files are not the root package's (mutant:
    the root manifest only)"""
    model = _model(tmp_path, {
        "Package.swift": 'let package = Package(name: "vapor", targets: [.target(name: "Vapor")])',
        "Sources/Vapor/App.swift": "",
        "Benchmarks/Package.swift": 'let package = Package(name: "vapor-benchmarks", targets: ['
                                    '.executableTarget(name: "Bench", dependencies: [.product(name: "Vapor", '
                                    'package: "vapor")], path: "Sources")])',
        "Benchmarks/Sources/main.swift": ""})
    assert model["files"] == {"Sources/Vapor/App.swift": "./Vapor", "Benchmarks/Sources/main.swift": "Benchmarks/Bench"}
    assert set(model["packages"]) == {".", "Benchmarks"}
    assert model["packages"]["Benchmarks"]["targets"]["Bench"]["path"] == "Benchmarks/Sources"


def test_the_nearest_package_owns_a_file_inside_an_outer_targets_path(tmp_path):
    """TDD-2, B-8: a nested package inside the path of an outer target owns its files; a file of it that none of its
    targets holds belongs to its implicit module, never to the outer target (mutants: the outermost package first;
    fall through to the enclosing packages)"""
    model = _model(tmp_path, {
        "Package.swift": 'let package = Package(name: "root", targets: [.target(name: "Demo", path: "Examples")])',
        "Examples/demo.swift": "",
        "Examples/Inner/Package.swift": 'let package = Package(name: "inner", targets: [.target(name: "Core", '
                                        'path: "Code")])',
        "Examples/Inner/Code/A.swift": "", "Examples/Inner/Other/w.swift": ""})
    assert model["files"] == {"Examples/demo.swift": "./Demo", "Examples/Inner/Code/A.swift": "Examples/Inner/Core",
                              "Examples/Inner/Other/w.swift": "Examples/Inner/"}


def test_files_under_no_target_and_the_xcode_projects_below_a_package(tmp_path):
    """Findings 9 and 10, C-1 = RR-5 (Addenda 5 and 6): a file no target holds belongs to the folder below the nearest
    directory strictly below its package that holds an .xcodeproj or .xcworkspace (one module per app folder, names
    with spaces as written; a file directly beside the project to the project's directory), else to the package's
    implicit module; the root's own .xcodeproj does not count (mutants: every such file in the package's implicit
    module; no split below the project's directory)"""
    files = {"Package.swift": 'let package = Package(name: "Alamofire", targets: [.target(name: "Alamofire", '
                              'path: "Source")])',
             "Source/Session.swift": "", "Example/Source/AppDelegate.swift": "",
             "Example/Deep/View.swift": "", "Example/Deep/Inner/Cell.swift": "",
             "Scripts/gen.swift": "", "Demo.playground/Contents.swift": "", "loose.swift": ""}
    _write(tmp_path, files)
    for directory in ("Alamofire.xcodeproj", "Example/iOS Example.xcodeproj", "Example/Deep/Inner/My App.xcworkspace"):
        (tmp_path / directory).mkdir(parents=True)
    model = swift_package_model(tmp_path, [rel for rel in files if rel.endswith(".swift")])
    assert model["files"] == {
        "Source/Session.swift": "./Alamofire", "Example/Source/AppDelegate.swift": "Example/Source/",
        "Example/Deep/View.swift": "Example/Deep/", "Example/Deep/Inner/Cell.swift": "Example/Deep/Inner/",
        "Scripts/gen.swift": "./", "Demo.playground/Contents.swift": "./", "loose.swift": "./"}


def test_an_empty_targets_list_with_xcode_applications(tmp_path):
    """TCA's Examples/Package.swift declares targets: []; each app folder of an .xcodeproj below it is one module
    (the app and its tests apart), and a nested package keeps its own files"""
    files = {"Package.swift": 'let package = Package(name: "tca", targets: [.target(name: "ComposableArchitecture")])',
             "Sources/ComposableArchitecture/Store.swift": "",
             "Examples/Package.swift": 'let package = Package(name: "Examples", products: [], targets: [])',
             "Examples/Todos/Todos/App.swift": "", "Examples/Todos/TodosTests/TodosTests.swift": "",
             "Examples/TicTacToe/App/Main.swift": "",
             "Examples/TicTacToe/tic-tac-toe/Package.swift": 'let package = Package(name: "tic-tac-toe", '
                                                             'targets: [.target(name: "GameCore")])',
             "Examples/TicTacToe/tic-tac-toe/Sources/GameCore/Game.swift": ""}
    _write(tmp_path, files)
    (tmp_path / "Examples/Todos/Todos.xcodeproj").mkdir()
    (tmp_path / "Examples/TicTacToe/TicTacToe.xcodeproj").mkdir()
    model = swift_package_model(tmp_path, [rel for rel in files if rel.endswith(".swift")])
    assert model["files"] == {
        "Sources/ComposableArchitecture/Store.swift": "./ComposableArchitecture",
        "Examples/Todos/Todos/App.swift": "Examples/Todos/Todos/", "Examples/Todos/TodosTests/TodosTests.swift":
            "Examples/Todos/TodosTests/", "Examples/TicTacToe/App/Main.swift": "Examples/TicTacToe/App/",
        "Examples/TicTacToe/tic-tac-toe/Sources/GameCore/Game.swift": "Examples/TicTacToe/tic-tac-toe/GameCore"}
    assert model["packages"]["Examples"]["targets"] == {}


def test_an_xcode_only_repository(tmp_path):
    """D2, finding 10: without a root manifest, a file under no package belongs to the module of its top-level
    directory, a file directly in the root to "", and a nested package keeps its files (mutant: one module "")"""
    files = {"App/ContentView.swift": "", "App/Views/Row.swift": "", "Widgets/Widget.swift": "", "main.swift": "",
             "FoodTruckKit/Package.swift": 'let package = Package(name: "FoodTruckKit", targets: '
                                           '[.target(name: "FoodTruckKit")])',
             "FoodTruckKit/Sources/FoodTruckKit/Truck.swift": "", "FoodTruckKit/Scripts/tool.swift": ""}
    _write(tmp_path, files)
    (tmp_path / "Food Truck.xcodeproj").mkdir()
    model = swift_package_model(tmp_path, [rel for rel in files if rel.endswith(".swift")])
    assert model["files"] == {"App/ContentView.swift": "App/", "App/Views/Row.swift": "App/",
                              "Widgets/Widget.swift": "Widgets/", "main.swift": "",
                              "FoodTruckKit/Sources/FoodTruckKit/Truck.swift": "FoodTruckKit/FoodTruckKit",
                              "FoodTruckKit/Scripts/tool.swift": "FoodTruckKit/"}
    assert list(model["packages"]) == ["FoodTruckKit"]


def test_an_xcode_only_repository_with_its_project_one_level_down(tmp_path):
    """Addendum 6: an .xcodeproj inside a top-level directory (Apps/App.xcodeproj) splits that directory by its app
    folders as below a package (mutant: Apps/ is one module, iOS and macOS clash)"""
    files = {"Apps/iOS/ContentView.swift": "", "Apps/iOS/Views/Row.swift": "", "Apps/macOS/ContentView.swift": "",
             "Apps/Shared.swift": "", "Tools/gen.swift": ""}
    _write(tmp_path, files)
    (tmp_path / "Apps/App.xcodeproj").mkdir()
    model = swift_package_model(tmp_path, [rel for rel in files if rel.endswith(".swift")])
    assert model["files"] == {"Apps/iOS/ContentView.swift": "Apps/iOS/", "Apps/iOS/Views/Row.swift": "Apps/iOS/",
                              "Apps/macOS/ContentView.swift": "Apps/macOS/", "Apps/Shared.swift": "Apps/",
                              "Tools/gen.swift": "Tools/"}


def test_a_target_sourcing_or_excluding_its_whole_path(tmp_path):
    """R2B-10 (P26, RB-9): sources: ["."] of a target at the root holds every file below it, and exclude: ["."] of a
    target keeps none of its files, in the model and in owner() (mutant: the root path matching nothing)"""
    from headrace.swift_packages import SwiftModuleIndex
    files = {"Package.swift": 'let package = Package(name: "p", targets: [.target(name: "All", path: ".", '
                              'sources: ["."]), .target(name: "Gen", path: "Gen", exclude: ["."])])',
             "a/b.swift": "", "top.swift": "", "Gen/g.swift": ""}
    _write(tmp_path, files)
    model = swift_package_model(tmp_path, [rel for rel in files if rel.endswith(".swift")])
    assert model["files"] == {"a/b.swift": "./All", "top.swift": "./All", "Gen/g.swift": "./All"}
    index = SwiftModuleIndex(model)
    assert (index.owner("c/new.swift"), index.owner("Gen/new.swift")) == ("./All", "./All")
    files["Package.swift"] = 'let package = Package(name: "p", targets: [.target(name: "Gen", path: "Gen", exclude: ["."])])'
    _write(tmp_path, files)
    model = swift_package_model(tmp_path, ["Gen/g.swift"])
    assert model["files"] == {"Gen/g.swift": "./"}
    assert SwiftModuleIndex(model).owner("Gen/new.swift") == "./"


def test_exported_imports_fill_the_targets_exported_field(tmp_path):
    """D10: the module names a target's files @_exported import, from the scan entries"""
    _write(tmp_path, {"Package.swift": 'let package = Package(name: "p", targets: [.target(name: "A"), '
                                       '.target(name: "B")])', "Sources/A/a.swift": "", "Sources/A/b.swift": "",
                      "Sources/B/c.swift": ""})
    model = swift_package_model(tmp_path, [
        {"path": "Sources/A/a.swift", "imports": ["exported:B", "Foundation"]},
        {"path": "Sources/A/b.swift", "imports": ["exported:Dependencies", "exported:B"]},
        {"path": "Sources/B/c.swift", "imports": ["testable:A"]}])
    assert model["packages"]["."]["targets"]["A"]["exported"] == ["B", "Dependencies"]
    assert model["packages"]["."]["targets"]["B"]["exported"] == []


def test_the_exported_field_is_sorted_whatever_order_the_files_import_in(tmp_path):
    """exported is sorted, not in the order the files are read (mutant: the final sort dropped)"""
    _write(tmp_path, {"Package.swift": 'let package = Package(name: "p", targets: [.target(name: "A")])',
                      "Sources/A/a.swift": "", "Sources/A/b.swift": ""})
    model = swift_package_model(tmp_path, [
        {"path": "Sources/A/a.swift", "imports": ["exported:Zeta", "exported:Mid"]},
        {"path": "Sources/A/b.swift", "imports": ["exported:Alpha"]}])
    assert model["packages"]["."]["targets"]["A"]["exported"] == ["Alpha", "Mid", "Zeta"]


def test_the_scan_fills_the_exported_field_from_its_imports(tmp_path):
    """B-6 = RR-7: the scan's imports (project_map["imports"]; the entries hold none) fill exported (mutant: read the
    entries only, every exported list empty)"""
    _write(tmp_path, {"Package.swift": 'let package = Package(name: "p", targets: [.target(name: "Core"), '
                                       '.target(name: "Umbrella", dependencies: ["Core"])])',
                      "Sources/Core/Item.swift": "public struct Item {}\n",
                      "Sources/Umbrella/Exports.swift": "@_exported import Core\n@_exported import Foundation\n"})
    targets = Headrace(str(tmp_path), language="swift").project_map["swift_packages"]["packages"]["."]["targets"]
    assert targets["Umbrella"]["exported"] == ["Core", "Foundation"]
    assert targets["Core"]["exported"] == []


def _project_file(root: Path, project: str, text: str) -> None:
    path = root / project / "project.pbxproj"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")

def _model_peak(root: Path, text: str) -> int:
    swift_package_files._PBXPROJ_MEMO.clear()
    _project_file(root, "App.xcodeproj", text)
    tracemalloc.start()
    model = swift_package_model(root, ["x.swift"])
    _, top = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert model["files"] == {"x.swift": ""}
    return top


def test_a_hostile_project_file_takes_model_memory_linear_in_its_size_with_an_absolute_bound(tmp_path, monkeypatch):
    """Addendum 5, H2 (the review's whole-scan shape: a folder path of 4,000 characters and short exclusions, 285 MB
    of resident memory at 0.1 MB): the model built over the project file takes at most 8 times the memory at four
    times the input, and below 32 MB at the peak for a project file of about 1 MB (mutant: exclusions joined to
    their folder in the model)"""
    from test_swift_xcode import _sized
    monkeypatch.setattr(swift_package_files, "_PBXPROJ_MEMO", {})
    _write(tmp_path, {"x.swift": ""})
    small = _model_peak(tmp_path, _sized("exclusions", 250_000))
    large = _model_peak(tmp_path, _sized("exclusions", 1_000_000))
    assert large < 8 * max(small, 1 << 16), f"{large} bytes for four times the input, {small}"
    assert large < 32 << 20, f"{large} bytes at the peak for a project file of about 1 MB"
