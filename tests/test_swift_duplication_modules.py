"""Swift duplicate detection across modules, under #if stacks, and for Xcode targets (design 2026-11-06,
section 3, part 4; tests B-4) (sections 2, 3 and the Xcode section, split out of
tests/test_swift_duplication.py, whose docstring describes the rules)."""
import os

import pytest

from headrace import Headrace
from headrace.checkers.duplication import swift_gates_exclusive
from headrace.swift_packages import SwiftModuleIndex

from _swift_duplication import MANIFEST, _target, _write, _scan, _dups, _check, _class
from _swift_duplication import stub_index  # noqa: F401  (a pytest fixture)


# ---------- 2. Across modules ----------

def test_a_public_type_of_a_dependency_clashes_in_the_dependent_module_only(tmp_path, stub_index):  # noqa: F811  (the fixture)
    """App depends on Core: App's User meets Core's public User; Core does not see App, so Core's file is clean.
    Mutant: testing sees in both directions reports Core's file too"""
    files = {"Sources/App/User.swift": "public struct User {}\n", "Sources/Core/User.swift": "public struct User {}\n"}
    project_map = _scan(tmp_path, files)
    assert _check(project_map, files, "Sources/App/User.swift") == [(1, _class("User", "Sources/Core/User.swift"))]
    assert _check(project_map, files, "Sources/Core/User.swift") == []
    assert ("sees", "Sources/App/User.swift", "Sources/Core/User.swift") in stub_index.calls


@pytest.mark.parametrize("access, reported", [("open", True), ("public", True), ("package", True), ("internal", False),
                                              ("", False)])
def test_the_access_of_the_declaration_in_the_dependency_decides(tmp_path, stub_index, access, reported):  # noqa: F811  (the fixture)
    """package: both modules belong to the root package. Mutant: internal clashing across modules"""
    keyword = "class" if access == "open" else "struct"
    files = {"Sources/App/User.swift": "struct User {}\n",
             "Sources/Core/User.swift": f"{access} {keyword} User {{}}\n".lstrip()}
    project_map = _scan(tmp_path, files)
    expected = [(1, _class("User", "Sources/Core/User.swift"))] if reported else []
    assert _check(project_map, files, "Sources/App/User.swift") == expected


def test_package_access_does_not_reach_another_package(tmp_path, stub_index):  # noqa: F811  (the fixture)
    """App sees Lib of the package Vendor/Lib: a public type clashes, a package one does not"""
    files = {"Sources/App/User.swift": "struct User {}\n", "Vendor/Lib/Sources/Lib/User.swift": "package struct User {}\n"}
    project_map = _scan(tmp_path, files)
    project_map["swift_packages"]["packages"]["."]["targets"]["App"]["dependencies"].append("product:Lib/Lib")
    project_map["swift_packages"]["packages"]["."]["local_dependencies"] = ["Vendor/Lib"]  # .package(path:)
    assert _check(project_map, files, "Sources/App/User.swift") == []
    files["Vendor/Lib/Sources/Lib/User.swift"] = "public struct User {}\n"
    project_map = _scan(tmp_path / "second", files)
    project_map["swift_packages"]["packages"]["."]["targets"]["App"]["dependencies"].append("product:Lib/Lib")
    project_map["swift_packages"]["packages"]["."]["local_dependencies"] = ["Vendor/Lib"]
    assert _check(project_map, files, "Sources/App/User.swift") == [
        (1, _class("User", "Vendor/Lib/Sources/Lib/User.swift"))]


def test_an_app_below_a_package_gets_no_package_access_to_its_library(tmp_path):
    """B-2 (Addendum 6): an app folder below a package sees the library (B-9) but is no target of its manifest, so a
    package type of the library never clashes with it, a public one does (mutant: package_of equality, the app's
    package is the library's)"""
    files = {"Examples/Cases/App/Store.swift": "import Core\nstruct Store {}\n",
             "Sources/Core/Store.swift": "package struct Store {}\n"}
    project_map = _scan(tmp_path, files)
    project_map["swift_packages"]["files"]["Examples/Cases/App/Store.swift"] = "Examples/Cases/App/"
    assert _check(project_map, files, "Examples/Cases/App/Store.swift") == []
    files["Sources/Core/Store.swift"] = "public struct Store {}\n"
    project_map = _scan(tmp_path / "second", files)
    project_map["swift_packages"]["files"]["Examples/Cases/App/Store.swift"] = "Examples/Cases/App/"
    assert _check(project_map, files, "Examples/Cases/App/Store.swift") == [
        (2, _class("Store", "Sources/Core/Store.swift"))]


def test_an_app_folder_clashes_only_with_a_module_it_imports(tmp_path):
    """B-9's visibility of an implicit module is an approximation (the project file is not read), so across modules
    an implicit module's file is compared only with the modules it imports: TCA's SyncUps and Todos apps declare
    AppView beside the nested tic-tac-toe package's public AppView without importing it (mutant: every module the
    approximation sees, two false findings)"""
    files = {"Examples/Todos/Todos/Todos.swift": "import SwiftUI\nstruct AppView {}\n",
             "Examples/Games/Game.swift": "import SwiftUI\nimport Lib\nstruct AppView {}\n",
             "Sources/Lib/AppView.swift": "public struct AppView {}\n"}
    project_map = _scan(tmp_path, files)
    project_map["swift_packages"]["files"]["Examples/Todos/Todos/Todos.swift"] = "Examples/Todos/Todos/"
    project_map["swift_packages"]["files"]["Examples/Games/Game.swift"] = "Examples/Games/"
    project_map["swift_packages"]["packages"]["."]["targets"]["Lib"] = _target("Sources/Lib")
    project_map["swift_packages"]["files"]["Sources/Lib/AppView.swift"] = "./Lib"
    assert _check(project_map, files, "Examples/Todos/Todos/Todos.swift") == []
    assert _check(project_map, files, "Examples/Games/Game.swift") == [(3, _class("AppView", "Sources/Lib/AppView.swift"))]


def test_two_app_folders_of_one_xcode_project_never_clash(tmp_path):
    """C-1 = RR-5: the app folders of one .xcodeproj are modules of their own (TCA's RootView, Counter, AppDelegate
    in SwiftUICaseStudies, UIKitCaseStudies, tvOSCaseStudies; mutant: one module per .xcodeproj)"""
    root = _write(tmp_path, {"Examples/Cases/iOS/RootView.swift": "struct RootView {}\n",
                             "Examples/Cases/tvOS/RootView.swift": "struct RootView {}\n",
                             "Examples/Cases/iOS/Extra.swift": "struct RootView {}\n"})
    (root / "Examples/Cases/Cases.xcodeproj").mkdir()
    guard = Headrace(str(root), language="swift")
    assert _dups(guard.check_file("Examples/Cases/tvOS/RootView.swift").violations) == []
    assert _dups(guard.check_file("Examples/Cases/iOS/RootView.swift").violations) == [
        (1, _class("RootView", "Examples/Cases/iOS/Extra.swift"))]


def test_modules_that_do_not_see_each_other_are_never_compared(tmp_path, stub_index):  # noqa: F811  (the fixture)
    files = {"Sources/App/User.swift": "public struct User {}\n", "Sources/Other/User.swift": "public struct User {}\n"}
    project_map = _scan(tmp_path, files)
    assert _check(project_map, files, "Sources/App/User.swift") == []
    assert _check(project_map, files, "Sources/Other/User.swift") == []


def test_a_transitive_dependency_is_seen(tmp_path, stub_index):  # noqa: F811  (the fixture)
    files = {"Sources/App/User.swift": "struct User {}\n", "Sources/Core/User.swift": "public struct User {}\n",
             "Sources/Other/User.swift": "public struct User {}\n"}
    project_map = _scan(tmp_path, files)
    project_map["swift_packages"]["packages"]["."]["targets"]["Core"]["dependencies"] = ["Other"]
    assert _check(project_map, files, "Sources/App/User.swift") == [
        (1, _class("User", "Sources/Core/User.swift, Sources/Other/User.swift"))]


def test_one_module_uses_the_same_module_rule_whatever_the_access(tmp_path, stub_index):  # noqa: F811  (the fixture)
    files = {"Sources/Core/A.swift": "internal struct User {}\n", "Sources/Core/B.swift": "public struct User {}\n"}
    project_map = _scan(tmp_path, files)
    assert _check(project_map, files, "Sources/Core/A.swift") == [(1, _class("User", "Sources/Core/B.swift"))]
    assert _check(project_map, files, "Sources/Core/B.swift") == [(1, _class("User", "Sources/Core/A.swift"))]


# ---------- 3. #if stacks ----------

PLATFORM = "#if os({0})\nstruct User {{}}\n#endif\n"


def test_branches_of_one_directive_in_one_file_never_clash(tmp_path, stub_index):  # noqa: F811  (the fixture)
    files = {"Sources/App/A.swift": "#if os(iOS)\nstruct User {}\n#elseif os(Linux)\nstruct User {}\n#else\n"
                                    "struct User {}\n#endif\n"}
    project_map = _scan(tmp_path, files)
    assert _check(project_map, files, "Sources/App/A.swift") == []


@pytest.mark.parametrize("first, second, reported", [
    # (c) two different os() atoms
    ("#if os(macOS)", "#if os(Linux)", False),
    ("#if os(Linux)", "#if os(Linux)", True),
    # (b) os(X) against !os(X), and against the #else of #if os(X)
    ("#if os(iOS)", "#if !os(iOS)", False),
    ("#if os(Linux)", "#if os(Linux)\n#else", False),
    # C-6: the #else after #elseif negates every earlier condition
    ("#if os(macOS)", "#if os(iOS)\n#elseif os(macOS)\n#else", False),
    ("#if os(Linux)", "#if os(iOS)\n#elseif os(macOS)\n#else", True),
    # R2B-5: also after a mixed chain (swift-nio's NIOLock.swift), each earlier condition negated as a whole
    ("#if os(Windows)", "#if os(Windows)\n#elseif os(FreeBSD) || os(OpenBSD)\n#else", False),
    ("#if os(Linux)", "#if DEBUG\n#elseif os(Linux)\n#else", False),
    ("#if os(Linux)", "#if DEBUG\n#elseif os(macOS)\n#else", True),
    # !os(X) against anything else is compared
    ("#if !os(Linux)", "#if os(Windows)", True),
    ("#if !os(Linux)", "#if !os(Windows)", True),
    # (c) every || term an os(Y) with Y != X, or a canImport of a module that does not exist on X
    ("#if os(Linux) || os(Android)", "#if os(macOS)", False),
    ("#if os(Linux) || canImport(Glibc)", "#if os(macOS)", False),
    ("#if canImport(Musl)", "#if os(iOS)", False),
    ("#if canImport(Darwin)", "#if os(Windows)", False),
    ("#if canImport(Darwin)", "#if os(Linux)", False),
    ("#if canImport(WinSDK)", "#if os(Linux)", False),
    ("#if os(Linux) || canImport(Darwin)", "#if os(macOS)", True),
    ("#if canImport(WinSDK) || os(Linux)", "#if os(Windows)", True),
    ("#if os(Linux) || os(macOS)", "#if os(macOS)", True),
    ("#if (os(Linux) || os(Android))", "#if os(Windows)", False),
    # Other conditions are compared: canImport of two UI modules, a textual negation of another atom, &&
    ("#if canImport(UIKit)", "#if canImport(AppKit)", True),
    ("#if canImport(Darwin)", "#if !canImport(Darwin)", True),
    ("#if os(Linux) && arch(x86_64)", "#if os(macOS)", True),
    # One side gated, the other not
    ("#if os(Linux)", "", True),
])
def test_conditions_across_two_files(tmp_path, stub_index, first, second, reported):  # noqa: F811  (the fixture)
    """The rules (a) to (c) of Addendum 4, point 3. Mutants: (c) without the canImport atoms, an os() mismatch as
    exclusive under !, a general textual negation as exclusive, each flips one line"""
    def file(head):
        if not head:
            return "struct User {}\n"
        lines = head.split("\n")
        if len(lines) == 2:  # the #else branch
            return f"{lines[0]}\nstruct Other {{}}\n#else\nstruct User {{}}\n#endif\n"
        return f"{head}\nstruct User {{}}\n#endif\n"
    files = {"Sources/App/A.swift": file(first), "Sources/App/B.swift": file(second)}
    project_map = _scan(tmp_path, files)
    a = _check(project_map, files, "Sources/App/A.swift")
    b = _check(project_map, files, "Sources/App/B.swift")
    assert bool(a) is reported and bool(b) is reported, (a, b)


def test_nested_stacks_are_compared_where_the_shallower_conditions_agree(tmp_path, stub_index):  # noqa: F811  (the fixture)
    """Exclusive at a depth only when every shallower frame has the same condition"""
    def nested(outer, inner):
        return f"#if {outer}\n#if {inner}\nstruct User {{}}\n#endif\n#endif\n"
    files = {"Sources/App/A.swift": nested("canImport(Foundation)", "os(Linux)"),
             "Sources/App/B.swift": nested("canImport(Foundation)", "os(macOS)"),
             "Sources/App/C.swift": nested("canImport(Network)", "os(Windows)"),
             "Sources/App/D.swift": "#if os(macOS)\nstruct User {}\n#endif\n"}
    project_map = _scan(tmp_path, files)
    # A against B: exclusive at depth 1; A against C: the outer conditions differ, compared; A against D: exclusive
    # at depth 0 (os(Linux) is A's inner frame, so A against D is compared)
    assert _check(project_map, files, "Sources/App/A.swift") == [
        (3, _class("User", "Sources/App/C.swift, Sources/App/D.swift"))]
    assert _check(project_map, files, "Sources/App/D.swift") == [
        (2, _class("User", "Sources/App/A.swift, Sources/App/B.swift, Sources/App/C.swift"))]


def test_a_file_with_two_alternatives_clashes_only_with_what_both_meet(tmp_path, stub_index):  # noqa: F811  (the fixture)
    """swift-nio's ThreadOpsSystem shape: one file declares the type for Linux and for the Apple platforms, another
    for Windows"""
    files = {"Sources/App/Posix.swift": "#if os(Linux) || os(Android)\ntypealias ThreadOpsSystem = ThreadOpsPosix\n"
                                        "#elseif canImport(Darwin)\ntypealias ThreadOpsSystem = ThreadOpsDarwin\n"
                                        "#endif\n",
             "Sources/App/Windows.swift": "#if os(Windows)\ntypealias ThreadOpsSystem = ThreadOpsWindows\n#endif\n"}
    project_map = _scan(tmp_path, files)
    assert _check(project_map, files, "Sources/App/Windows.swift") == []
    assert _check(project_map, files, "Sources/App/Posix.swift") == []


@pytest.mark.parametrize("a, b, same_file, exclusive", [
    (((1, 0, "os(iOS)"),), ((1, 1, "!(os(iOS))"),), True, True),
    (((1, 0, "canImport(UIKit)"),), ((1, 1, "else"),), True, True),
    (((1, 0, "canImport(UIKit)"),), ((1, 1, "else"),), False, False),
    (((1, 0, "canImport(UIKit)"),), ((1, 0, "canImport(UIKit)"),), True, False),
    ((), ((1, 0, "os(iOS)"),), False, False),
    (((1, 0, "os(iOS)"),), ((5, 0, "os( iOS )"),), False, False),
    (((1, 0, "os(iOS)"),), ((5, 0, "os(tvOS)"),), False, True),
    # C-6: !(os(X)) (an #else) equals !os(X), so the deeper frames are compared
    (((1, 1, "!(os(WASI))"), (3, 0, "os(Linux)")), ((1, 0, "!os(WASI)"), (2, 0, "os(macOS)")), False, True),
    (((1, 0, "!os(WASI)"),), ((7, 1, "!(os(WASI))"),), False, False),
    # C-6: an #else after #elseif negates every earlier condition
    (((1, 0, "os(macOS)"),), ((4, 2, "!(os(iOS)) && !(os(macOS))"),), False, True),
    (((1, 0, "os(Linux)"),), ((4, 2, "!(os(iOS)) && !(os(macOS))"),), False, False),
    # RB-4: a stack truncated by the recognizer's depth cap is never paired
    (((1, 0, "DEBUG"), (0, -1, "#if nested deeper than 64")), ((1, 0, "DEBUG"),), False, True),
    (((1, 0, "A"), [0, -1, "#if nested deeper than 64"]), (), False, True),
])
def test_the_exclusivity_rule(a, b, same_file, exclusive):
    """Mutant: (a) across two files (if lines compared without the file) makes the third case exclusive"""
    assert swift_gates_exclusive(a, b, same_file) is exclusive
    assert swift_gates_exclusive(b, a, same_file) is exclusive


# ---------- Xcode targets (design 2026-11-06, section 3, part 4; tests B-4) ----------

def _xcode_repo(tmp_path, files, projects, manifest=False):
    """A repository of the files and project files ({.xcodeproj path: project.pbxproj text}), with a root
    Package.swift only when manifest is true; test files are not required"""
    root = tmp_path / "xc"
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    if manifest:
        (root / "Package.swift").write_text(MANIFEST, encoding="utf-8")
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text("test_presence:\n  enabled: false\n", encoding="utf-8")
    for project, text in projects.items():
        (root / project).mkdir(parents=True, exist_ok=True)
        if text is not None:
            (root / project / "project.pbxproj").write_text(text, encoding="utf-8")
    return root


def _xcode_text(*targets):
    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    from _xcode_projects import target, xcode_project
    return xcode_project([target(name, files) for name, files in targets])


def test_an_xcode_target_below_a_package_clashes_only_with_a_module_it_imports(tmp_path):
    """Addendum 2 (M4 as applied): an Xcode target below a package is approximate as an app folder is, so TCA's Todos
    app declaring AppView beside a library's public AppView without importing it stays clean, and one that imports
    it clashes (mutant: Xcode targets never approximate)"""
    files = {"Sources/Lib/AppView.swift": "public struct AppView {}\n",
             "Examples/Package.swift": 'let package = Package(name: "Examples", products: [], targets: [])\n',
             "Examples/Todos/Todos/Todos.swift": "import SwiftUI\nstruct AppView {}\n",
             "Examples/Games/Games/Game.swift": "import SwiftUI\nimport Lib\nstruct AppView {}\n"}
    root = _xcode_repo(tmp_path, files, {
        "Examples/Todos/Todos.xcodeproj": _xcode_text(("Todos", ["Todos/Todos.swift"])),
        "Examples/Games/Games.xcodeproj": _xcode_text(("Games", ["Games/Game.swift"]))}, manifest=True)
    guard = Headrace(str(root), language="swift")
    model = guard.project_map["swift_packages"]["files"]
    assert model["Examples/Todos/Todos/Todos.swift"] == "Examples/Todos/Todos.xcodeproj/Todos"
    assert _dups(guard.check_file("Examples/Todos/Todos/Todos.swift").violations) == []
    assert _dups(guard.check_file("Examples/Games/Games/Game.swift").violations) == [
        (3, _class("AppView", "Sources/Lib/AppView.swift"))]


def test_xcode_targets_of_an_xcode_only_repository_clash_as_the_folder_modules_did(tmp_path):
    """Addendum 1, M4 parity: in an Xcode-only repository an Xcode target is compared with every module it sees, as
    today's Xcode-only folder modules are: public struct Foo in two targets is reported without an import, with the
    project file read and without it (mutant: Xcode targets always approximate)"""
    files = {"App/Foo.swift": "import SwiftUI\npublic struct Foo {}\n", "Kit/Foo.swift": "public struct Foo {}\n"}
    found = {}
    for name, text in (("read", _xcode_text(("App", ["App/Foo.swift"]), ("Kit", ["Kit/Foo.swift"]))),
                       ("folders", None)):
        root = _xcode_repo(tmp_path / name, files, {"App.xcodeproj": text})
        guard = Headrace(str(root), language="swift")
        kinds = SwiftModuleIndex(guard.project_map["swift_packages"])
        found[name] = (_dups(guard.check_file("App/Foo.swift").violations),
                       kinds.module_kind(kinds.module_of("App/Foo.swift")))
    assert found == {"read": ([(2, _class("Foo", "Kit/Foo.swift"))], "xcode_target"),
                     "folders": ([(2, _class("Foo", "Kit/Foo.swift"))], "xcode")}


def test_two_targets_of_one_project_never_clash_on_internal_types(tmp_path):
    """Mirror of the app-folder test: two targets of one project are two modules, so an internal RootView in each is
    no duplicate, while two files of one target clash (mutant: one module per project)"""
    files = {"iOS/RootView.swift": "struct RootView {}\n", "tvOS/RootView.swift": "struct RootView {}\n",
             "Shared/Extra.swift": "struct RootView {}\n"}
    root = _xcode_repo(tmp_path, files, {"Cases.xcodeproj": _xcode_text(
        ("iOS", ["iOS/RootView.swift", "Shared/Extra.swift"]), ("tvOS", ["tvOS/RootView.swift"]))})
    guard = Headrace(str(root), language="swift")
    assert _dups(guard.check_file("tvOS/RootView.swift").violations) == []
    assert _dups(guard.check_file("iOS/RootView.swift").violations) == [(1, _class("RootView", "Shared/Extra.swift"))]
