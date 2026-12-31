"""Swift dependencies (design 2.3: the layer check, forbidden_packages, scoped mode and the disk index).

Layer dependencies: the imports and the referenced type names of a Swift file, read from its content, resolve
through the module index (test_swift_resolution*.py) to the files declaring the types the file references; an
import's layer is the layer of the first of those files (in path order) that belongs to a layer, reported on the
import's line in the form it is written (import M, @testable import M, @_exported import M, import struct M.T); an own
import that links to no file is judged by the first file of its module in path order (RR-2); a type
of the file's own module, reached through no import, is reported on the first line that names it, as Module.Type (the
type alone for a module without a name). forbidden_packages entries match external module imports on "." segments
(Foundation matches import Foundation and import struct Foundation.Date, not FoundationEssentials; Darwin matches
Darwin.C), testable: and exported: dropped and a declaration import shown with its kind; an own module is never a
forbidden package, an Xcode-only folder module is own only through a type the file references (B-3), and a target
without .swift files (a C target) is external. Without scan results the index is
read from disk, and with a scope from every .swift file and manifest on disk; scoped and unscoped results agree."""
import os
from pathlib import Path

from headrace import Headrace
from headrace.checker import DependencyChecker
from headrace.checkers.dependency import DISK_INDEX_FAMILIES
from headrace.swift_packages import SwiftModuleIndex
from headrace.sync import ResolutionContext

MANIFEST = '''// swift-tools-version:5.9
import PackageDescription
let package = Package(
    name: "Shop",
    targets: [
        .target(name: "Domain", dependencies: ["Infrastructure", "CSQLite"]),
        .target(name: "Infrastructure"),
        .target(name: "CSQLite"),
        .executableTarget(name: "App", dependencies: ["Domain", "Infrastructure"]),
        .testTarget(name: "DomainTests", dependencies: ["Domain"]),
    ]
)
'''

LAYER_RULES = """layers:
  - name: domain
    pattern: "Sources/Domain/**"
    forbidden_dependencies: [infrastructure]
  - name: infrastructure
    pattern: "Sources/Infrastructure/**"
  - name: app
    pattern: "Sources/App/**"
"""

ORDER = "Sources/Domain/Order.swift"
ORDER_CODE = (
    "import Foundation\n"
    "import Infrastructure\n"
    "\n"
    "public struct Order {\n"
    "    let repo: Repo\n"
    "    let money: Money\n"
    "}\n"
)

LAYERED = {
    "Package.swift": MANIFEST,
    ".headrace/rules.yaml": LAYER_RULES,
    ORDER: ORDER_CODE,
    "Sources/Domain/Money.swift": "public struct Money {}\n",
    "Sources/Infrastructure/Repo.swift": "public struct Repo {}\n",
    "Sources/Infrastructure/Unused.swift": "public struct Unused {}\n",
    "Sources/CSQLite/include/sqlite.h": "int x;\n",
    "Sources/App/main.swift": "import Domain\nimport Infrastructure\nlet r = Repo()\nlet o: Order? = nil\n",
    "Tests/DomainTests/OrderTests.swift": "@testable import Domain\nimport XCTest\nfinal class OrderTests: XCTestCase {}\n",
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _guard(tmp_path, files) -> Headrace:
    return Headrace(str(_write(tmp_path, files)), language="swift")


def _dependency(result):
    return [(v.line, v.message) for v in result.violations if v.type == "dependency"]


def _forbidden(shown: str, source: str = "domain", target: str = "infrastructure") -> str:
    return f"dependency from the '{source}' layer on the '{target}' layer is forbidden ({shown})"


# ---------- Layer dependencies ----------

def test_the_layer_check_supports_swift_and_the_index_is_a_disk_index_family():
    assert DependencyChecker.supports("swift") and "swift" in DISK_INDEX_FAMILIES


def test_an_import_of_a_forbidden_layer_is_reported_on_its_line_as_written(tmp_path):
    """Mutant: no Swift branch in check (nothing reported)"""
    assert _dependency(_guard(tmp_path, LAYERED).check_file(ORDER)) == [(2, _forbidden("import Infrastructure"))]


def test_an_import_whose_module_gives_no_referenced_type_is_judged_by_the_modules_files(tmp_path):
    """RR-2 (Addendum 6): an own import used only through extensions, enum cases, macros or property wrappers
    links to no file; it is judged by the layer of the module's first file in path order that belongs to a layer
    (mutant: judged by no layer, the design before the review)"""
    code = "import Infrastructure\n\nstruct Order {\n    let money: Money\n}\n"
    assert _dependency(_guard(tmp_path, {**LAYERED, ORDER: code}).check_file(ORDER)) == [
        (1, _forbidden("import Infrastructure"))]


def test_an_import_used_only_through_an_extension_is_judged_by_file_glob_layers(tmp_path):
    """RR-2: the module's files are matched, not its directory, so a layer written as a file glob judges the import;
    an own module stays no forbidden package (mutant: the target's path string, which Sources/Core/*.swift does
    not match)"""
    manifest = ('let package = Package(name: "p", targets: [.target(name: "Core"), '
                '.executableTarget(name: "App", dependencies: ["Core"])])')
    rules = ('layers:\n  - name: app\n    pattern: "Sources/App/**"\n    forbidden_dependencies: [core]\n'
             '  - name: core\n    pattern: "Sources/Core/*.swift"\nforbidden_packages: [Core]\n')
    files = {"Package.swift": manifest, ".headrace/rules.yaml": rules,
             "Sources/Core/Ext.swift": "extension Int {\n    public var doubled: Int { self * 2 }\n}\n",
             "Sources/App/main.swift": "import Core\nlet x = 3.doubled\n"}
    assert _dependency(_guard(tmp_path, files).check_file("Sources/App/main.swift")) == [
        (1, _forbidden("import Core", "app", "core"))]


MEMBER_RULES = ('layers:\n  - name: app\n    pattern: "Sources/App/**"\n    forbidden_dependencies: [ext]\n'
                '  - name: base\n    pattern: "Sources/Core/A.swift"\n'
                '  - name: ext\n    pattern: "Sources/Core/[EM]*.swift"\n')
MEMBER_FILES = {
    "Package.swift": ('let package = Package(name: "p", targets: [.target(name: "Core"), '
                      '.executableTarget(name: "App", dependencies: ["Core"])])'),
    ".headrace/rules.yaml": MEMBER_RULES,
    "Sources/Core/A.swift": "public struct Unused {}\n",
    "Sources/Core/Ext.swift": "extension Int {\n    public func doubled() -> Int { self * 2 }\n}\n",
    "Sources/Core/Mode.swift": "public enum Mode {\n    case fast, slow\n}\n",
    "Sources/Core/Make.swift": "public func boot() -> Int { 1 }\n",
}


def test_an_import_used_through_a_free_function_is_judged_by_the_file_declaring_it(tmp_path):
    """Follow-up item 12 as decided: an own import used through a bare call of a public free function links to the
    file that declares it, so that file's layer judges it, not the module's first file (mutant: no function links,
    the import judged by Sources/Core/A.swift, no violation)"""
    files = {**MEMBER_FILES, "Sources/App/main.swift": "import Core\nlet x = boot()\n"}
    assert _dependency(_guard(tmp_path, files).check_file("Sources/App/main.swift")) == [
        (1, _forbidden("import Core", "app", "ext"))]


def test_an_import_used_through_an_extension_member_or_a_case_is_judged_by_the_fallback(tmp_path):
    """Items 12 and 16 as decided: an extension-member call and an implicit member link nothing, so the import is
    judged by the module's first file, as before (mutants: member calls linked; cases linked)"""
    for code in ("import Core\nlet x = 3.doubled()\n", "import Core\nfunc run() { configure(.fast) }\n"):
        files = {**MEMBER_FILES, "Sources/App/main.swift": code}
        assert _dependency(_guard(tmp_path, files).check_file("Sources/App/main.swift")) == [], code


def test_a_function_the_file_declares_itself_links_nothing(tmp_path):
    """Rule 2 for a file being written: a bare call of a name the file declares itself links nothing outward, so the
    import falls back to the module's first file (mutant: the file's own declarations not passed)"""
    guard = _guard(tmp_path, {**MEMBER_FILES, "Sources/App/main.swift": "print(1)\n"})
    code = "import Core\nlet x = boot()\n"
    assert _dependency(guard.check_new_code("Sources/App/New.swift", code)) == [
        (1, _forbidden("import Core", "app", "ext"))]
    code = "import Core\nfunc boot() -> Int { 1 }\nlet x = boot()\n"
    assert _dependency(guard.check_new_code("Sources/App/New.swift", code)) == []


def test_an_imports_layer_is_the_first_linked_file_in_path_order(tmp_path):
    """TDD-12 (C17): two linked files of one module in two layers: the first in path order decides (mutant: the
    last)"""
    rules = ('layers:\n  - name: domain\n    pattern: "Sources/Domain/**"\n    forbidden_dependencies: [{0}]\n'
             '  - name: alpha\n    pattern: "Sources/Infrastructure/A/**"\n'
             '  - name: beta\n    pattern: "Sources/Infrastructure/B/**"\n')
    files = {**LAYERED, ORDER: "import Infrastructure\nstruct Order { let a: Repo; let b: Store }\n",
             "Sources/Infrastructure/Repo.swift": "", "Sources/Infrastructure/A/Repo.swift": "public struct Repo {}\n",
             "Sources/Infrastructure/B/Store.swift": "public struct Store {}\n"}
    assert _dependency(_guard(tmp_path / "a", {**files, ".headrace/rules.yaml": rules.format("alpha")}).check_file(
        ORDER)) == [(1, _forbidden("import Infrastructure", target="alpha"))]
    assert _dependency(_guard(tmp_path / "b", {**files, ".headrace/rules.yaml": rules.format("beta")}).check_file(
        ORDER)) == []


def test_a_generated_file_keeps_the_layer_and_pattern_checks(tmp_path):
    """TDD-1 (design 2.9): a generated file is left out of naming, lengths, the test-file check and duplicates, but
    its imports are judged and its dangerous calls reported (mutants: a generated-file return in the layer check or
    in the Swift pattern check)"""
    path = "Sources/Domain/Model.generated.swift"
    code = "// DO NOT EDIT\nimport Foundation\nimport Infrastructure\nlet s = Repo()\nlet r = system(cmd)\n"
    files = {**LAYERED, path: code,
             ".headrace/rules.yaml": LAYER_RULES + "forbidden_patterns:\n  dangerous_calls: true\n"}
    result = _guard(tmp_path, files).check_file(path)
    assert [(v.type, v.line) for v in result.violations if v.type in ("dependency", "pattern")] == [
        ("dependency", 3), ("pattern", 5)]


def test_every_import_form_is_shown_as_written(tmp_path):
    code = ("@testable import Infrastructure\n@_exported import Infrastructure\nimport struct Infrastructure.Repo\n"
            "@_spi(Internal) public import Infrastructure\nstruct Order { let repo: Repo }\n")
    assert _dependency(_guard(tmp_path, {**LAYERED, ORDER: code}).check_file(ORDER)) == [
        (1, _forbidden("@testable import Infrastructure")), (2, _forbidden("@_exported import Infrastructure")),
        (3, _forbidden("import struct Infrastructure.Repo")), (4, _forbidden("import Infrastructure"))]


def test_a_declaration_import_is_judged_whatever_the_file_references(tmp_path):
    code = "import struct Infrastructure.Repo\nstruct Order {}\n"
    assert _dependency(_guard(tmp_path, {**LAYERED, ORDER: code}).check_file(ORDER)) == [
        (1, _forbidden("import struct Infrastructure.Repo"))]


XCODE_RULES = """layers:
  - name: views
    pattern: "Shop/Views/**"
    forbidden_dependencies: [services]
  - name: viewmodels
    pattern: "Shop/ViewModels/**"
  - name: services
    pattern: "Shop/Services/**"
"""

XCODE = {
    ".headrace/rules.yaml": XCODE_RULES,
    "Shop/Views/LoginView.swift": ("import SwiftUI\n\nstruct LoginView: View {\n    let model: LoginViewModel\n"
                                   "    let auth: AuthService\n}\n"),
    "Shop/ViewModels/LoginViewModel.swift": "final class LoginViewModel {\n    let auth: AuthService\n}\n",
    "Shop/Services/AuthService.swift": "final class AuthService {}\n",
    "Shop/Models/User.swift": "struct User {}\n",
}


def test_a_same_module_reference_is_reported_on_its_first_line_as_module_and_type(tmp_path):
    """D5 in an Xcode-only application (layer directories of one module): the implicit link from the view to the
    service is reported on the first line naming AuthService (mutant: leave the implicit links out of the check)"""
    _write(tmp_path, XCODE)
    (tmp_path / "Shop.xcodeproj").mkdir()
    guard = Headrace(str(tmp_path), language="swift")
    assert guard.project_map["swift_packages"]["files"]["Shop/Views/LoginView.swift"] == "Shop/"
    assert _dependency(guard.check_file("Shop/Views/LoginView.swift")) == [
        (5, _forbidden("Shop.AuthService", "views", "services"))]


def test_a_same_module_reference_is_reported_on_its_first_line_outside_a_generic_scope(tmp_path):
    """R3-4 (follow-up item 15): a use of the name as a generic parameter of a declaration is no reference, so the
    implicit link is reported on the first line naming the type outside such a declaration (mutant: reference_lines
    without the generic scopes, line 3)"""
    _write(tmp_path, {**XCODE, "Shop/Views/LoginView.swift": (
        "import SwiftUI\n\nfunc wrap<AuthService>(_ s: AuthService) -> AuthService { s }\n"
        "struct LoginView: View {\n    let auth: AuthService\n}\n")})
    (tmp_path / "Shop.xcodeproj").mkdir()
    guard = Headrace(str(tmp_path), language="swift")
    assert _dependency(guard.check_file("Shop/Views/LoginView.swift")) == [
        (5, _forbidden("Shop.AuthService", "views", "services"))]


def test_layer_edges_follow_the_imports_and_the_implicit_links(tmp_path):
    """Mutant: no Swift branch in layer_edges (the implicit link views -> services vanishes)"""
    _write(tmp_path, XCODE)
    guard = Headrace(str(tmp_path), language="swift")
    assert set(guard.dep_checker.layer_edges(guard.project_map)) == {
        ("views", "viewmodels"), ("views", "services"), ("viewmodels", "services")}
    guard = _guard(tmp_path / "pkg", LAYERED)
    assert set(guard.dep_checker.layer_edges(guard.project_map)) == {
        ("domain", "infrastructure"), ("app", "domain"), ("app", "infrastructure")}


def test_a_file_being_written_is_checked_by_what_it_says(tmp_path):
    guard = _guard(tmp_path, LAYERED)
    code = "import Infrastructure\nstruct New { let repo: Repo }\n"
    assert _dependency(guard.check_new_code("Sources/Domain/New.swift", code)) == [
        (1, _forbidden("import Infrastructure"))]
    assert _dependency(guard.check_new_code(ORDER, "struct Order {}\n")) == []


def test_a_module_the_file_does_not_see_is_judged_by_no_layer(tmp_path):
    """Infrastructure does not depend on Domain: import Domain there resolves to nothing (unresolved own)"""
    rules = LAYER_RULES.replace('    pattern: "Sources/Infrastructure/**"\n',
                                '    pattern: "Sources/Infrastructure/**"\n    forbidden_dependencies: [domain]\n')
    files = {**LAYERED, ".headrace/rules.yaml": rules,
             "Sources/Infrastructure/Repo.swift": "import Domain\npublic struct Repo { let money: Money }\n"}
    assert _dependency(_guard(tmp_path, files).check_file("Sources/Infrastructure/Repo.swift")) == []


def test_layer_of_import_and_layer_cycles_for_swift(tmp_path):
    manifest = MANIFEST.replace('.target(name: "Infrastructure")',
                                '.target(name: "Infrastructure", dependencies: ["Domain"])')
    files = {**LAYERED, "Package.swift": manifest,
             "Sources/Infrastructure/Repo.swift": "import Domain\npublic struct Repo { let money: Money }\n"}
    guard = _guard(tmp_path, files)
    checker = guard.dep_checker
    assert checker.layer_of_import(ORDER, "Infrastructure", guard.project_map) == "infrastructure"
    assert checker.layer_of_import(ORDER, "struct:Infrastructure.Repo", guard.project_map) == "infrastructure"
    assert checker.layer_of_import(ORDER, "Missing", guard.project_map) == "unknown"
    assert checker.layer_of_import(ORDER, "Foundation", guard.project_map) == "unknown"
    assert guard.get_dependency_report()["layer_cycles"] == [["domain", "infrastructure"]]


def test_dependency_checker_on_its_own_takes_a_resolution_context():
    layers = [{"name": "domain", "pattern": "Sources/Domain/**", "forbidden_dependencies": ["infrastructure"]},
              {"name": "infrastructure", "pattern": "Sources/Infrastructure/**"}]
    model = {"packages": {".": {"name": "p", "products": {}, "targets": {
        "Domain": {"kind": "target", "path": "Sources/Domain", "dependencies": ["Infrastructure"], "test": False,
                   "exported": []},
        "Infrastructure": {"kind": "target", "path": "Sources/Infrastructure", "dependencies": [], "test": False,
                           "exported": []}}}},
        "files": {"Sources/Infrastructure/Repo.swift": "./Infrastructure"}}
    entries = [{"path": "Sources/Infrastructure/Repo.swift", "top_level_types": [["Repo", "public"]]}]
    context = ResolutionContext(swift_packages=SwiftModuleIndex(model, entries))
    code = "import Infrastructure\nstruct V { let r: Repo }\n"
    for resolution in (context, lambda: context):
        checker = DependencyChecker(layers, "swift", resolution=resolution)
        assert [(v.line, v.message) for v in checker.check("Sources/Domain/V.swift", code, {})] == [
            (1, _forbidden("import Infrastructure"))]
    assert DependencyChecker(layers, "swift").check("Sources/Domain/V.swift", code, {}) == []


def test_check_dependency_tool_accepts_swift_module_names(tmp_path):
    from headrace.tools import get_all_tools
    tool = next(t for t in get_all_tools() if t.get_name() == "check_dependency")
    guard = _guard(tmp_path, {**LAYERED, ".headrace/rules.yaml": LAYER_RULES + "forbidden_packages: [Foundation]\n"})
    for target, layer, forbidden in (("Infrastructure", "infrastructure", True),
                                     ("struct:Infrastructure.Repo", "infrastructure", True),
                                     ("Domain", "domain", False), ("Missing", "unknown", False),
                                     ("Foundation", "unknown", True), ("UIKit", "unknown", False)):
        result = tool.execute_tool(guard, {"source": ORDER, "target": target})
        assert (result["target_layer"], result["is_forbidden"]) == (layer, forbidden), target


# ---------- Forbidden packages ----------

PACKAGE_CODE = (
    "import Foundation\n"
    "import FoundationEssentials\n"
    "import struct Foundation.Date\n"
    "@testable import UIKit\n"
    "import Darwin.C\n"
    "import CSQLite\n"
    "import Infrastructure\n"
    "@_exported import Combine\n"
    "struct Order { let repo: Repo }\n"
)


def test_forbidden_packages_match_swift_modules_on_dot_segments(tmp_path):
    """Mutants: compare with / segments (Darwin.C escapes Darwin); a prefix match (FoundationEssentials matches
    Foundation); testable: kept (UIKit escapes); a C target counted as own (CSQLite escapes)"""
    rules = LAYER_RULES.replace("    forbidden_dependencies: [infrastructure]\n",
                                "    forbidden_dependencies: []\n    forbidden_packages: [UIKit, Combine]\n") + \
        "forbidden_packages: [Foundation, Darwin, CSQLite, Infrastructure]\n"
    files = {**LAYERED, ".headrace/rules.yaml": rules, ORDER: PACKAGE_CODE}
    assert _dependency(_guard(tmp_path, files).check_file(ORDER)) == [
        (1, "no file may import the package 'Foundation' (imported as 'Foundation')"),
        (3, "no file may import the package 'Foundation' (imported as 'struct:Foundation.Date')"),
        (4, "layer 'domain' must not import the package 'UIKit' (imported as 'UIKit')"),
        (5, "no file may import the package 'Darwin' (imported as 'Darwin.C')"),
        (6, "no file may import the package 'CSQLite' (imported as 'CSQLite')"),
        (8, "layer 'domain' must not import the package 'Combine' (imported as 'Combine')"),
    ]


def test_an_own_module_is_never_a_forbidden_package_and_no_prefix_makes_one_own(tmp_path):
    """D16: import Foundation stays external in a project declaring a module FoundationExtras"""
    manifest = MANIFEST.replace('.target(name: "CSQLite"),', '.target(name: "CSQLite"), .target(name: "FoundationExtras"),')
    files = {**LAYERED, "Package.swift": manifest, ".headrace/rules.yaml": "forbidden_packages: [Foundation]\n",
             "Sources/FoundationExtras/Ext.swift": "struct Ext {}\n"}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file(ORDER)) == [
        (1, "no file may import the package 'Foundation' (imported as 'Foundation')")]
    code = "import FoundationExtras\n"
    assert _dependency(guard.check_new_code("Sources/Domain/New.swift", code)) == []


def test_an_xcode_only_folder_named_like_a_framework_leaves_the_framework_external(tmp_path):
    """B-3 (Addendum 6): import Network beside a folder Network of internal types is Apple's framework, so
    forbidden_packages: [Network] reports it, in the folder itself too; a folder whose public type the file
    references is own, also for a file being written (mutant: every top-level directory name own)"""
    files = {".headrace/rules.yaml": "forbidden_packages: [Network, Kit]\n",
             "Network/APIClient.swift": "import Network\nfinal class APIClient { let c: NWConnection? = nil }\n",
             "Screens/Home.swift": "import Network\nlet m = NWPathMonitor()\nlet a = APIClient()\n",
             "Kit/Box.swift": "public struct Box {}\n", "Screens/Shop.swift": "import Kit\nlet b = Box()\n"}
    _write(tmp_path, files)
    (tmp_path / "MyApp.xcodeproj").mkdir()
    guard = Headrace(str(tmp_path), language="swift")
    network = "no file may import the package 'Network' (imported as 'Network')"
    assert _dependency(guard.check_file("Screens/Home.swift")) == [(1, network)]
    assert _dependency(guard.check_file("Network/APIClient.swift")) == [(1, network)]
    assert _dependency(guard.check_file("Screens/Shop.swift")) == []
    assert _dependency(guard.check_new_code("Screens/New.swift", "import Kit\nlet b = Box()\n")) == []
    assert _dependency(guard.check_new_code("Screens/New.swift", "import Kit\nlet n = 1\n")) == [
        (1, "no file may import the package 'Kit' (imported as 'Kit')")]


def test_an_import_of_an_xcode_target_is_own_by_name(tmp_path):
    """Design 2026-11-06 decision 5, contrast to the folder rule above: when the project file has a target Network
    listing Network/APIClient.swift, import Network names that own module whatever the file references, so
    forbidden_packages: [Network] reports nothing; with no target listing it the folder stays Apple's framework
    (mutant: an Xcode target own only through a reached type)"""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent))
    from _xcode_projects import FRAMEWORK, target, xcode_project
    files = {".headrace/rules.yaml": "forbidden_packages: [Network]\n",
             "Network/APIClient.swift": "final class APIClient {}\n",
             "Screens/Home.swift": "import Network\nlet m = NWPathMonitor()\n"}
    _write(tmp_path, files)
    (tmp_path / "MyApp.xcodeproj").mkdir()
    (tmp_path / "MyApp.xcodeproj" / "project.pbxproj").write_text(xcode_project([
        target("MyApp", ["Screens/Home.swift"], dependencies=["Network"]),
        target("Network", ["Network/APIClient.swift"], FRAMEWORK)]), encoding="utf-8")
    guard = Headrace(str(tmp_path), language="swift")
    assert _dependency(guard.check_file("Screens/Home.swift")) == []
    assert _dependency(guard.check_new_code("Screens/New.swift", "import Network\nlet n = 1\n")) == []


def test_forbidden_packages_apply_to_a_file_being_written(tmp_path):
    guard = _guard(tmp_path, {**LAYERED, ".headrace/rules.yaml": "forbidden_packages: [UIKit]\n"})
    assert _dependency(guard.check_new_code("Sources/Domain/New.swift", "#if canImport(UIKit)\nimport UIKit\n#endif\n")) == [
        (2, "no file may import the package 'UIKit' (imported as 'UIKit')")]


# ---------- Without scan results, with a scope ----------

def test_without_scan_results_the_module_index_is_read_from_disk(tmp_path):
    """The disk index without a scan (mutant: no swift entry in FAMILY_INDEXES, nothing resolves)"""
    guard = _guard(tmp_path, LAYERED)
    assert _dependency(guard._checker.check_new_code(ORDER, ORDER_CODE, {})) == [
        (2, _forbidden("import Infrastructure"))]


SCOPED = {**LAYERED, ".headrace/rules.yaml": LAYER_RULES + 'scope: ["Sources/Domain/**"]\n'}


def _touch(path: Path) -> None:
    os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 5_000_000_000))


def test_scoped_and_unscoped_results_agree(tmp_path):
    """The C# 5.28 shape: a scope leaves the Infrastructure files out of the scan, and imports of the checked files
    resolve against every .swift file and manifest on disk all the same"""
    scoped = _guard(tmp_path / "scoped", SCOPED)
    unscoped = _guard(tmp_path / "unscoped", LAYERED)
    assert {entry["path"] for entry in scoped.project_map["files"]} == {ORDER, "Sources/Domain/Money.swift"}
    for path in (ORDER, "Sources/Domain/Money.swift"):
        assert _dependency(scoped.check_file(path)) == _dependency(unscoped.check_file(path))
    assert _dependency(scoped.check_file(ORDER)) == [(2, _forbidden("import Infrastructure"))]


def test_a_manifest_edit_outside_the_scope_is_read_again(tmp_path):
    """With a scope, the disk index follows Package.swift: once Domain no longer depends on Infrastructure, the
    import resolves to nothing"""
    guard = _guard(tmp_path, SCOPED)
    assert _dependency(guard.check_file(ORDER)) == [(2, _forbidden("import Infrastructure"))]
    manifest = tmp_path / "Package.swift"
    manifest.write_text(MANIFEST.replace('dependencies: ["Infrastructure", "CSQLite"]', 'dependencies: ["CSQLite"]'),
                        encoding="utf-8")
    _touch(manifest)
    assert _dependency(guard.check_file(ORDER)) == []
