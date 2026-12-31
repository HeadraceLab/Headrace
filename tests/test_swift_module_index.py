"""SwiftModuleIndex answers the questions that read the model's shape (module_of, package_of, is_test, tested_by,
test_modules, target_kind) from a fixture model; the model itself is test_swift_package_model*.py's, visible,
sees, compile_together and resolution test_swift_resolution*.py's."""
from headrace.swift_packages import (SwiftModuleIndex, empty_swift_package_model, project_swift_packages,
                                   swift_package_model)

MODEL = {
    "packages": {
        ".": {"name": "App", "products": {"AppKit": ["Core"]}, "targets": {
            "Core": {"kind": "target", "path": "Sources/Core", "dependencies": [], "test": False, "exported": []},
            "CLI": {"kind": "executableTarget", "path": "Sources/CLI", "dependencies": ["Core"], "test": False,
                    "exported": []},
            "Util": {"kind": "target", "path": "Sources/Util", "dependencies": [], "test": False, "exported": []},
            "CoreTests": {"kind": "testTarget", "path": "Tests/CoreTests", "dependencies": ["Core"], "test": True,
                          "exported": []},
            "Checks": {"kind": "testTarget", "path": "Checks", "dependencies": [], "test": True, "exported": []},
        }},
        "Sub/Pkg": {"name": "Pkg", "products": {}, "targets": {
            "Lib": {"kind": "target", "path": "Sub/Pkg/Sources/Lib", "dependencies": [], "test": False,
                    "exported": []}}},
    },
    "files": {
        "Sources/Core/A.swift": "./Core", "Sources/CLI/main.swift": "./CLI", "Sources/Util/U.swift": "./Util",
        "Tests/CoreTests/ATests.swift": "./CoreTests", "Checks/UtilChecks.swift": "./Checks",
        "Sub/Pkg/Sources/Lib/L.swift": "Sub/Pkg/Lib", "Sub/Pkg/Example/App/E.swift": "Sub/Pkg/Example/App/",
        "Scripts/s.swift": "./", "App/V.swift": "App/", "root.swift": "",
    },
}
ENTRIES = [{"path": "Checks/UtilChecks.swift", "imports": ["XCTest", "testable:Util"]},
           {"path": "Sources/Core/A.swift", "imports": ["testable:Util"]}]


def test_project_swift_packages_prefers_the_scan_results_model(tmp_path):
    (tmp_path / "Package.swift").write_text("let package = Package(name: \"A\")\n", encoding="utf-8")
    assert swift_package_model(tmp_path, ["a.py"]) == empty_swift_package_model() == {"packages": {}, "files": {}}
    assert project_swift_packages({"swift_packages": MODEL}, tmp_path) is MODEL
    assert project_swift_packages({"files": [{"path": "a.swift"}]}, tmp_path) == {
        "packages": {".": {"name": "A", "products": {}, "targets": {}}}, "files": {"a.swift": "./"}}


def test_module_of_and_package_of():
    index = SwiftModuleIndex(MODEL)
    assert index.module_of("Sources/Core/A.swift") == "./Core"
    assert index.module_of("./Sources/Core/A.swift") == "./Core" and index.module_of("Elsewhere/x.swift") is None
    assert [index.package_of(path) for path in ("Sources/Core/A.swift", "Sub/Pkg/Sources/Lib/L.swift",
                                                "Sub/Pkg/Example/App/E.swift", "Scripts/s.swift", "App/V.swift",
                                                "root.swift", "Elsewhere/x.swift")] == [
        ".", "Sub/Pkg", "Sub/Pkg", ".", ".", None, None]


def test_is_test_by_module_or_path():
    index = SwiftModuleIndex(MODEL)
    assert index.test_modules == frozenset({"./CoreTests", "./Checks"})
    assert index.is_test("Checks/UtilChecks.swift")          # by its module only
    assert index.is_test("Tests/CoreTests/ATests.swift")
    assert index.is_test("Sources/Core/ATests.swift")        # by the path rule only
    assert not index.is_test("Sources/Core/A.swift")


def test_tested_by_reads_dependencies_and_testable_imports():
    """Mutant: a tested_by that counts a non-test module's @testable import names ./Core for Util"""
    index = SwiftModuleIndex(MODEL, ENTRIES)
    assert index.tested_by("Sources/Core/A.swift") == frozenset({"./CoreTests"})
    assert index.tested_by("Sources/Util/U.swift") == frozenset({"./Checks"})
    assert index.tested_by("Sources/CLI/main.swift") == frozenset()
    assert index.tested_by("Scripts/s.swift") == frozenset() and index.tested_by("nowhere.swift") == frozenset()


def test_tested_by_reads_the_by_name_and_target_forms():
    """TDD-12 (E06): byName: and target: dependencies of a test target count (mutant: the plain "Name" form only)"""
    model = {"packages": {".": {"name": "p", "products": {}, "targets": {
        "A": {"kind": "target", "path": "Sources/A", "dependencies": [], "test": False, "exported": []},
        "B": {"kind": "target", "path": "Sources/B", "dependencies": [], "test": False, "exported": []},
        "ATests": {"kind": "testTarget", "path": "Tests/ATests", "dependencies": ["byName:A", "target:B"],
                   "test": True, "exported": []}}}},
        "files": {"Sources/A/a.swift": "./A", "Sources/B/b.swift": "./B"}}
    index = SwiftModuleIndex(model)
    assert index.tested_by("Sources/A/a.swift") == index.tested_by("Sources/B/b.swift") == frozenset({"./ATests"})


def test_target_kind():
    index = SwiftModuleIndex(MODEL)
    assert index.target_kind("Sources/CLI/main.swift") == "executableTarget"
    assert index.target_kind("Sources/Core/A.swift") == "target" and index.target_kind("Scripts/s.swift") is None


def test_a_malformed_model_holds_no_module():
    for model in (None, {}, {"packages": [], "files": []}, {"packages": {"x": 1}, "files": {"a.swift": 3}}):
        index = SwiftModuleIndex(model)
        assert index.module_of("a.swift") is None and index.test_modules == frozenset()
        assert index.is_test("Tests/a.swift") and not index.is_test("Sources/a.swift")
