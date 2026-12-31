"""The test-file check for Swift (2.5).

A Swift file is test code when its path matches the Swift path rule (case-sensitive: below a directory named Tests,
Test, UITests, tests or test, or one whose name ends in Tests, Test or Specs, or named <X>Tests.swift, <X>Test.swift,
<X>Spec.swift or <X>Specs.swift) or when its module is a test module (the scan results' swift_packages, read through
swift_packages.SwiftModuleIndex). A Swift source file counts as tested when <Stem>Tests.swift, <Stem>Test.swift,
<Stem>Spec.swift or <Stem>Specs.swift exists (for Type+Category.swift also those of Type, for a dotted stem also those
of the stem before the first .) in a test location of the path rule (the index is built with the Swift rule, never
the generic one), in a test module that tests the file's module (tested_by), or next to it; the source file never
counts as its own test. Needs no test: a file that declares no func with a body anywhere (protocols, enums without
methods, typealiases, extensions without functions, views with only computed properties), main.swift, a file holding
an @main type, a generated file, the files of executable, plugin and macro targets (for a file of no target or of
a target of the conventions: of a module, as the index gives it, one of whose files is main.swift or holds an @main
type; A-1), and every file of a package whose directory or name holds Benchmarks. The suggestion
names Tests/<Module>Tests/<Base>Tests.swift for a file of a target, else Tests/<Base>Tests.swift.
"""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers.base import is_test_path
from headrace.checkers.coverage import SWIFT_TEST_NAMES, TestCoverageChecker
from headrace.checkers.coverage_rules import NO_TEST_FILE_READING_MESSAGE
from headrace.language_checks import TEST_FILE_READS

# The finding of a file without a test: what the check reads of a swift file's code (language_checks.TEST_FILE_READS)
MISSING_MESSAGE = NO_TEST_FILE_READING_MESSAGE.format(words=TEST_FILE_READS["swift"])

TYPE = "struct OrderService {\n    func place() {}\n}\n"
# Sources/App is a target of the conventions (the empty Package.swift declares none), so the suggestion names its
# module's test directory
MISSING = (MISSING_MESSAGE,
           "consider adding a test file (for example Tests/AppTests/OrderServiceTests.swift), or name the project's test files in test_presence.patterns")


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _tests(root: Path, rel: str, code=None, config=None, project_map=None):
    if code is None and (root / rel).is_file():
        code = (root / rel).read_text(encoding="utf-8")
    checker = TestCoverageChecker(root, "swift", config, gitignore=None)
    return [(v.message, v.suggestion) for v in checker.check(rel, code, project_map)]


def test_swift_has_test_patterns():
    assert TestCoverageChecker.has_patterns("swift")
    assert SWIFT_TEST_NAMES == ("{stem}Tests.swift", "{stem}Test.swift", "{stem}Spec.swift", "{stem}Specs.swift")
    assert TestCoverageChecker.LANGUAGE_TEST_PATTERNS["swift"] == list(SWIFT_TEST_NAMES)


@pytest.mark.parametrize("name,expected", [
    ("OrderService.swift", {"OrderServiceTests.swift", "OrderServiceTest.swift", "OrderServiceSpec.swift",
                            "OrderServiceSpecs.swift"}),
    ("Request+Alamofire.swift", {f"{stem}{suffix}.swift" for stem in ("Request+Alamofire", "Request")
                                 for suffix in ("Tests", "Test", "Spec", "Specs")}),
    ("ByteBuffer.int.swift", {f"{stem}{suffix}.swift" for stem in ("ByteBuffer.int", "ByteBuffer")
                              for suffix in ("Tests", "Test", "Spec", "Specs")}),
])
def test_expected_names(name, expected):
    """Mutant: expected names without the base before + (or .) fail the second (third) line"""
    assert TestCoverageChecker.expected_test_names(name) == expected


@pytest.mark.parametrize("name,example", [("OrderService.swift", "Tests/OrderServiceTests.swift"),
                                          ("Request+Alamofire.swift", "Tests/RequestTests.swift"),
                                          ("ByteBuffer.int.swift", "Tests/ByteBufferTests.swift"),
                                          ("A+B.C.swift", "Tests/ATests.swift"), ("A.B+C.swift", "Tests/ATests.swift")])
def test_example_names(name, example):
    assert TestCoverageChecker.example_test_name(name) == example


def test_the_base_test_path_rule_reads_the_swift_rule():
    assert is_test_path("AppTests/Foo.swift") and is_test_path("Sources/App/FooSpec.swift")
    assert not is_test_path("spec/Foo.swift") and not is_test_path("testdata/Foo.swift")  # the generic dirs
    assert not is_test_path("Sources/App/Latest.swift")


def test_a_missing_test_is_reported(tmp_path):
    root = _write(tmp_path, {"Package.swift": "", "Sources/App/OrderService.swift": TYPE})
    assert _tests(root, "Sources/App/OrderService.swift") == [MISSING]


@pytest.mark.parametrize("test", ["Tests/AppTests/OrderServiceTests.swift", "Tests/OrderServiceTest.swift",
                                  "AppTests/Unit/OrderServiceSpec.swift", "Sources/App/OrderServiceTests.swift",
                                  "IntegrationTests/OrderServiceSpecs.swift", "AppUITests/OrderServiceTests.swift"])
def test_a_test_in_a_test_location_or_next_to_the_source(tmp_path, test):
    root = _write(tmp_path, {"Package.swift": "", "Sources/App/OrderService.swift": TYPE, test: ""})
    assert _tests(root, "Sources/App/OrderService.swift") == []


@pytest.mark.parametrize("test", ["Other/OrderServiceTests.swift.txt", "TESTS/Other/OrderServiceTestsX.swift",
                                  "spec/OrderServiceHelper.swift"])
def test_other_files_hold_no_test(tmp_path, test):
    root = _write(tmp_path, {"Package.swift": "", "Sources/App/OrderService.swift": TYPE, test: ""})
    assert _tests(root, "Sources/App/OrderService.swift") == [MISSING]


def test_category_files_are_tested_by_the_type_test(tmp_path):
    root = _write(tmp_path, {"Package.swift": "", "Source/Request+Alamofire.swift": "extension Request {\n  func a() {}\n}\n",
                             "Tests/RequestTests.swift": ""})
    assert _tests(root, "Source/Request+Alamofire.swift") == []


@pytest.mark.parametrize("code", [
    "protocol Store {\n  func load() -> Int\n}\n",
    "enum Mode { case a, b }\n",
    "typealias Handler = (Int) -> Void\n",
    "extension Store {\n  var count: Int { 1 }\n}\n",
    "struct ContentView: View {\n  var body: some View { Text(\"a\") }\n}\n",
    "struct Plain {\n  init(x: Int) {}\n  let x: Int\n}\n",
    "@main\nstruct App {\n  static func main() {}\n}\n",
    "import Foundation\n",
])
def test_files_that_need_no_test(tmp_path, code):
    root = _write(tmp_path, {"Package.swift": "", "Sources/App/OrderService.swift": code})
    assert _tests(root, "Sources/App/OrderService.swift") == []


@pytest.mark.parametrize("code", ["func freeFunction() {}\n", "extension Store {\n  func load() {}\n}\n",
                                  "struct E: Equatable {\n  static func == (a: E, b: E) -> Bool { true }\n}\n"])
def test_a_func_with_a_body_anywhere_needs_a_test(tmp_path, code):
    """Mutant: a rule that reads only type members (the C# rule) misses the free function"""
    root = _write(tmp_path, {"Package.swift": "", "Sources/App/OrderService.swift": code})
    assert _tests(root, "Sources/App/OrderService.swift") == [MISSING]


def test_main_swift_and_executable_module_directories_need_no_test(tmp_path):
    root = _write(tmp_path, {"Package.swift": "", "Sources/Tool/main.swift": "func run() {}\n",
                             "Sources/Tool/Commands/Run.swift": "struct Run { func go() {} }\n",
                             "Sources/Lib/L.swift": "struct L { func go() {} }\n"})
    assert _tests(root, "Sources/Tool/main.swift") == []
    assert _tests(root, "Sources/Tool/Commands/Run.swift") == []
    assert _tests(root, "Sources/Lib/L.swift") == [
        (MISSING_MESSAGE, "consider adding a test file (for example Tests/LibTests/LTests.swift), or name the project's test files in test_presence.patterns")]


def test_a_module_directory_with_an_at_main_type_needs_no_test(tmp_path):
    root = _write(tmp_path, {"Package.swift": "", "Sources/Tool/Tool.swift": "@main\nstruct Tool { static func main() {} }\n",
                             "Sources/Tool/Helper.swift": "struct Helper { func go() {} }\n"})
    assert _tests(root, "Sources/Tool/Helper.swift") == []


ENTRY_POINTS = {
    "main": "@main\nstruct App {\n  func run() {}\n  static func main() {}\n}\n",
    "UIApplicationMain": "@UIApplicationMain\nclass AppDelegate: UIResponder {\n  func application() -> Bool { true }\n}\n",
    "NSApplicationMain": "@NSApplicationMain\nclass AppDelegate: NSObject {\n  func launch() {}\n}\n",
}


@pytest.mark.parametrize("attribute", sorted(ENTRY_POINTS))
def test_an_entry_point_type_with_methods_in_a_library_target_needs_no_test(tmp_path, attribute):
    """The content rule: a file of a .target declaring an @main type (or the older @UIApplicationMain and
    @NSApplicationMain, A-3) needs no test, its methods included"""
    root = _write(tmp_path, {"Package.swift": "", "Sources/Core/OrderService.swift": ENTRY_POINTS[attribute]})
    project_map = {"files": [], "swift_packages": MODEL}
    assert _tests(root, "Sources/Core/OrderService.swift", project_map=project_map) == []


@pytest.mark.parametrize("attribute", ["UIApplicationMain", "NSApplicationMain"])
def test_a_module_directory_with_an_older_entry_point_needs_no_test(tmp_path, attribute):
    root = _write(tmp_path, {"Package.swift": "", "Sources/Tool/AppDelegate.swift": ENTRY_POINTS[attribute],
                             "Sources/Tool/Helper.swift": "struct Helper { func go() {} }\n"})
    assert _tests(root, "Sources/Tool/AppDelegate.swift") == []
    assert _tests(root, "Sources/Tool/Helper.swift") == []


def test_an_entry_point_attribute_in_a_comment_or_another_name_counts_for_nothing(tmp_path):
    code = "// @UIApplicationMain\n@UIApplicationMainX\nclass AppDelegate {\n  func go() {}\n}\n"
    root = _write(tmp_path, {"Package.swift": "", "Sources/Tool/AppDelegate.swift": code,
                             "Sources/Tool/Helper.swift": "struct Helper { func go() {} }\n"})
    assert _tests(root, "Sources/Tool/AppDelegate.swift") != []
    assert _tests(root, "Sources/Tool/Helper.swift") != []


def test_benchmark_packages_need_no_test(tmp_path):
    root = _write(tmp_path, {"Package.swift": "", "Benchmarks/Package.swift": "",
                             "Benchmarks/Benchmarks/Encode/Encode.swift": "struct E { func go() {} }\n"})
    assert _tests(root, "Benchmarks/Benchmarks/Encode/Encode.swift") == []


def test_a_package_named_benchmarks_by_its_manifest_needs_no_test(tmp_path):
    """TDD-7 (T08): the manifest's name: holds Benchmarks, the directory does not (mutant: the directory only)"""
    root = _write(tmp_path, {"Package.swift": 'let package = Package(name: "PerfBenchmarks", targets: '
                                              '[.target(name: "Perf")])',
                             "Sources/Perf/Run.swift": "struct Run { func go() {} }\n"})
    assert _tests(root, "Sources/Perf/Run.swift") == []


def test_the_whole_module_of_an_at_main_file_needs_no_test(tmp_path):
    """A-1: the needs-no-test module is the module the index gives (an Xcode-only top-level directory, an app folder
    below a package's .xcodeproj), and the @main search covers its files, subdirectories included (mutant: the
    file's own directory, Models/Repo.swift and Views/ContentView.swift reported)"""
    files = {"MyApp/MyApp.swift": "@main\nstruct MyApp { static func main() {} }\n",
             "MyApp/Store.swift": "final class Store { func load() -> Int { 1 } }\n",
             "MyApp/Models/Repo.swift": "final class Repo { func load() -> Int { 1 } }\n",
             "MyApp/Views/ContentView.swift": "struct ContentView { func helper() {} }\n",
             "Shared/Util.swift": "struct Util { func go() {} }\n"}
    root = _write(tmp_path / "xcode", files)
    (root / "My App.xcodeproj").mkdir()
    for rel in ("MyApp/Store.swift", "MyApp/Models/Repo.swift", "MyApp/Views/ContentView.swift"):
        assert _tests(root, rel) == [], rel
    assert _tests(root, "Shared/Util.swift") != []
    files = {"Package.swift": 'let package = Package(name: "lib", targets: [.target(name: "Lib")])',
             "Sources/Lib/Lib.swift": "public struct Lib { public func go() {} }\n",
             "Demo/App/App.swift": "@main\nstruct DemoApp { static func main() {} }\n",
             "Demo/App/Screens/Home.swift": "struct Home { func show() {} }\n",
             "Demo/Widgets/Widget.swift": "struct Widget { func show() {} }\n"}
    root = _write(tmp_path / "pkg", files)
    (root / "Demo/Demo.xcodeproj").mkdir()
    guard = Headrace(str(root), language="swift")
    project_map = guard.project_map
    assert _tests(root, "Demo/App/Screens/Home.swift", project_map=project_map) == []
    assert _tests(root, "Demo/Widgets/Widget.swift", project_map=project_map) != []
    assert _tests(root, "Sources/Lib/Lib.swift", project_map=project_map) != []


def test_a_library_file_declaring_an_at_main_type_needs_no_test(tmp_path):
    """TDD-12 (T07): the content rule, for a file of a target whose kind needs tests"""
    root = _write(tmp_path, {"Package.swift": "", "Sources/Core/Entry.swift": "@main\nstruct Entry { func go() {} }\n"})
    model = {"packages": {".": {"name": "App", "products": {}, "targets": {
        "Core": {"kind": "target", "path": "Sources/Core", "dependencies": [], "test": False, "exported": []}}}},
        "files": {"Sources/Core/Entry.swift": "./Core"}}
    assert _tests(root, "Sources/Core/Entry.swift", project_map={"files": [], "swift_packages": model}) == []


# ---------- through the module model of the scan results ----------

MODEL = {"packages": {".": {"name": "App", "products": {}, "targets": {
    "Core": {"kind": "target", "path": "Sources/Core", "dependencies": [], "test": False, "exported": []},
    "Tool": {"kind": "executableTarget", "path": "Sources/Tool", "dependencies": ["Core"], "test": False,
             "exported": []},
    "Checks": {"kind": "testTarget", "path": "Checks", "dependencies": ["Core"], "test": True, "exported": []},
    "Other": {"kind": "testTarget", "path": "Other", "dependencies": [], "test": True, "exported": []},
    "Macros": {"kind": "macro", "path": "Sources/Macros", "dependencies": [], "test": False, "exported": []},
}}}, "files": {"Sources/Core/OrderService.swift": "./Core", "Sources/Tool/Run.swift": "./Tool",
               "Sources/Macros/Plugin.swift": "./Macros",
               "Checks/OrderServiceTests.swift": "./Checks", "Checks/Helpers.swift": "./Checks",
               "Other/X.swift": "./Other"}}


def test_a_test_module_that_tests_the_module_holds_the_test(tmp_path):
    root = _write(tmp_path, {"Package.swift": "", "Sources/Core/OrderService.swift": TYPE,
                             "Checks/OrderServiceTests.swift": "", "Other/X.swift": ""})
    project_map = {"files": [], "swift_packages": MODEL}
    assert _tests(root, "Sources/Core/OrderService.swift", project_map=project_map) == []


def test_the_files_of_a_test_module_and_of_an_executable_target_need_no_test(tmp_path):
    """TDD-7 (T03): a macro target's files too (mutant: macro dropped from the kinds)"""
    root = _write(tmp_path, {"Package.swift": "", "Checks/Helpers.swift": TYPE, "Sources/Tool/Run.swift": TYPE,
                             "Sources/Macros/Plugin.swift": TYPE})
    project_map = {"files": [], "swift_packages": MODEL}
    assert _tests(root, "Checks/Helpers.swift", project_map=project_map) == []
    assert _tests(root, "Sources/Tool/Run.swift", project_map=project_map) == []
    assert _tests(root, "Sources/Macros/Plugin.swift", project_map=project_map) == []


def test_the_suggestion_names_the_module_of_a_target(tmp_path):
    root = _write(tmp_path, {"Package.swift": "", "Sources/Core/OrderService.swift": TYPE})
    project_map = {"files": [], "swift_packages": MODEL}
    assert _tests(root, "Sources/Core/OrderService.swift", project_map=project_map) == [
        (MISSING_MESSAGE,
         "consider adding a test file (for example Tests/CoreTests/OrderServiceTests.swift), or name the project's test files in test_presence.patterns")]


def test_configured_patterns_apply(tmp_path):
    root = _write(tmp_path, {"Package.swift": "", "Sources/App/OrderService.swift": TYPE,
                             "Tests/Feature/OrderServiceFeatureTests.swift": ""})
    config = {"patterns": ["{stem}FeatureTests.swift"]}
    assert _tests(root, "Sources/App/OrderService.swift", config=config) == []


def test_check_file_runs_the_check_for_swift(tmp_path):
    root = _write(tmp_path, {"Package.swift": "", "Sources/App/OrderService.swift": TYPE})
    result = Headrace(str(root)).check_file("Sources/App/OrderService.swift")
    assert [v.suggestion for v in result.violations if v.type == "test_presence"] == [MISSING[1]]
    assert not any(note.startswith("test file check") for note in result.skipped_checks)


def test_configured_patterns_read_the_swift_rule_for_test_locations(tmp_path):
    """Mutant: the generic rule for the index (spec/ and testdata/ are test directories) counts the spec/ file"""
    config = {"patterns": ["{stem}Check.swift"]}
    root = _write(tmp_path / "a", {"Package.swift": "", "Sources/App/OrderService.swift": TYPE,
                                   "spec/OrderServiceCheck.swift": ""})
    assert _tests(root, "Sources/App/OrderService.swift", config=config) == [
        (f"no test file matching test_presence.patterns was found (the check reads {TEST_FILE_READS['swift']})", "consider adding a test file (for example OrderServiceCheck.swift), or adjust test_presence.patterns")]
    root = _write(tmp_path / "b", {"Package.swift": "", "Sources/App/OrderService.swift": TYPE,
                                   "Tests/AppTests/OrderServiceCheck.swift": ""})
    assert _tests(root, "Sources/App/OrderService.swift", config=config) == []


# ---------- Xcode project files (design 2026-11-06, section 3, part 4; tests B-5) ----------

def _xcode_root(root: Path, files: dict, targets) -> Path:
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from _xcode_projects import xcode_project
    _write(root, files)
    (root / "App.xcodeproj").mkdir(parents=True, exist_ok=True)
    (root / "App.xcodeproj" / "project.pbxproj").write_text(xcode_project(targets), encoding="utf-8")
    return root


def test_a_test_bundle_of_the_project_file_is_a_test_location(tmp_path):
    """Design section 3, part 4: a unit-test bundle that depends on the target App, or whose files @testable import it, tests App
    (tested_by), and its files are test code; the check finds Checks/FooTests.swift for App/Foo.swift in each case.
    Without the dependency and without @testable import the bundle tests nothing, yet the file is still found: every
    expected name (<Stem>Tests.swift, Test, Spec, Specs) is test code by the Swift path rule, so the design's
    not-found case cannot arise (recorded in the cluster report) (mutants: test bundles no test modules; tested_by
    without the bundle's dependencies)"""
    from _xcode_projects import UNIT, target
    from headrace.swift_packages import SwiftModuleIndex
    layouts = {"depends": (["App"], "import XCTest\n"), "testable": ([], "@testable import App\n"),
               "neither": ([], "import XCTest\n")}
    found = {}
    for name, (dependencies, head) in layouts.items():
        root = _xcode_root(tmp_path / name, {"App/Foo.swift": TYPE.replace("OrderService", "Foo"),
                                             "Checks/FooTests.swift": head + "final class FooTests {}\n"},
                           [target("App", ["App/Foo.swift"]),
                            target("Checks", ["Checks/FooTests.swift"], UNIT, dependencies=dependencies)])
        project_map = Headrace(str(root), language="swift").project_map
        index = SwiftModuleIndex(project_map["swift_packages"], project_map["files"], project_map.get("imports"))
        found[name] = (sorted(index.tested_by("App/Foo.swift")), index.module_kind(index.owner("Checks/FooTests.swift")),
                       index.is_test("Checks/FooTests.swift"), _tests(root, "App/Foo.swift", project_map=project_map))
    bundle = ["App.xcodeproj/Checks"]
    assert found == {"depends": (bundle, "xcode_target", True, []), "testable": (bundle, "xcode_target", True, []),
                     "neither": ([], "xcode_target", True, [])}


def test_the_whole_app_target_of_an_at_main_file_needs_no_test(tmp_path):
    """A-1 with the project file read: the module is the app target, so a file it compiles outside its folder
    (Shared/Util.swift) needs no test either, while a file of another target does (mutant: the folder rule)"""
    from _xcode_projects import FRAMEWORK, target
    files = {"MyApp/MyApp.swift": "@main\nstruct MyApp { static func main() {} }\n",
             "MyApp/Store.swift": "final class Store { func load() -> Int { 1 } }\n",
             "Shared/Util.swift": "struct Util { func go() {} }\n",
             "Kit/Box.swift": "struct Box { func open() {} }\n"}
    root = _xcode_root(tmp_path, files, [target("MyApp", ["MyApp/MyApp.swift", "MyApp/Store.swift",
                                                          "Shared/Util.swift"]),
                                         target("Kit", ["Kit/Box.swift"], FRAMEWORK)])
    project_map = Headrace(str(root), language="swift").project_map
    assert _tests(root, "Shared/Util.swift", project_map=project_map) == []
    assert _tests(root, "MyApp/Store.swift", project_map=project_map) == []
    assert _tests(root, "Kit/Box.swift", project_map=project_map) != []


def test_the_files_of_a_test_bundle_export_no_types_in_the_scan_results(tmp_path):
    """L9: scanner._drop_swift_test_exports clears the exported_types of a test bundle's files outside the path rule,
    as for a manifest's test target (mutant: test bundles no test modules)"""
    from _xcode_projects import UNIT, target
    root = _xcode_root(tmp_path, {"App/Foo.swift": "public struct Foo {}\n",
                                  "Checks/Helper.swift": "public struct Helper {}\n"},
                       [target("App", ["App/Foo.swift"]), target("Checks", ["Checks/Helper.swift"], UNIT)])
    entries = {entry["path"]: entry for entry in Headrace(str(root), language="swift").project_map["files"]}
    assert entries["App/Foo.swift"]["exported_types"] == [["Foo", "public"]]
    assert entries["Checks/Helper.swift"]["exported_types"] == []
