"""Swift packages across sub-projects (design test 37, section 6 "Swift", decision 4): a product dependency reaches
another package of the repository only through a local dependency, .package(path:) or .package(name:, path:).

- read_package_manifest lists the local dependencies ([name or "", path], only when there is one; .package(url:) is
  none); the module model lists, per package, the package keys they name (local_dependencies, only when there is
  one; a path may name an ancestor, path: "..");
- product:<package>/<name> resolves among the packages of the local-dependency closure only (matched by package
  name, directory name or the name: given), so a product of a package declared by url: alone links to nothing, and
  a module of another package the importer's package does not depend on locally is external;
- the modules of the importer's own package, and of a repository of one package, resolve as before.
"""
from pathlib import Path

from headrace.scanner import ProjectScanner
from headrace.swift_packages import SwiftModuleIndex, read_package_manifest


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _scan(root: Path, files: dict):
    _write(root, files)
    project_map = ProjectScanner(root, "swift", gitignore=None).scan()
    return project_map["swift_packages"], SwiftModuleIndex(project_map["swift_packages"], project_map["files"],
                                                           project_map["imports"])


def _library(name: str) -> str:
    return (f'// swift-tools-version:5.9\nimport PackageDescription\n\nlet package = Package(\n    name: "{name}",\n'
            f'    products: [.library(name: "{name}", targets: ["{name}"])],\n    targets: [.target(name: "{name}")]\n)\n')


APP_MANIFEST = '''// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "App",
    dependencies: [
        .package(path: "../Lib"),
        .package(name: "Renamed", path: "../Other"),
        .package(url: "https://example.com/Remote.git", from: "1.0.0"),
    ],
    targets: [
        .target(name: "AppCore", dependencies: [
            .product(name: "Lib", package: "Lib"),
            .product(name: "Other", package: "Renamed"),
            .product(name: "Remote", package: "Remote"),
        ]),
    ]
)
'''

USES = '''import Lib
import Other
import Remote

let a = LibThing()
let b = OtherThing()
let c = RemoteThing()
'''

REPO = {
    "App/Package.swift": APP_MANIFEST,
    "App/Sources/AppCore/Use.swift": USES,
    "Lib/Package.swift": _library("Lib"),
    "Lib/Sources/Lib/L.swift": "public struct LibThing {}\n",
    "Other/Package.swift": _library("Other"),
    "Other/Sources/Other/O.swift": "public struct OtherThing {}\n",
    "Remote/Package.swift": _library("Remote"),
    "Remote/Sources/Remote/R.swift": "public struct RemoteThing {}\n",
}
USE = "App/Sources/AppCore/Use.swift"


def test_the_manifest_reader_lists_the_local_dependencies():
    read = read_package_manifest(APP_MANIFEST)
    assert read["local_dependencies"] == [["", "../Lib"], ["Renamed", "../Other"]]
    assert "local_dependencies" not in read_package_manifest(_library("Lib"))


def test_the_model_lists_the_local_dependencies_of_each_package(tmp_path):
    model, _ = _scan(tmp_path, REPO)
    assert model["packages"]["App"]["local_dependencies"] == ["Lib", "Other"]
    assert "local_dependencies" not in model["packages"]["Lib"]


def test_a_product_resolves_only_through_a_local_dependency(tmp_path):
    _, index = _scan(tmp_path, REPO)
    visible = index.visible(USE)
    assert "Lib/Lib" in visible and "Other/Other" in visible and "Remote/Remote" not in visible
    assert index.targets("Lib", USE) == ["Lib/Sources/Lib/L.swift"]
    assert index.targets("Other", USE) == ["Other/Sources/Other/O.swift"]
    assert index.targets("Remote", USE) == []
    assert not index.is_external("Lib", USE)
    assert index.is_external("Remote", USE)


def test_an_ancestor_path_names_the_package_around(tmp_path):
    files = {
        "Package.swift": _library("Core"),
        "Sources/Core/C.swift": "public struct CoreThing {}\n",
        "Examples/Package.swift": ('// swift-tools-version:5.9\nimport PackageDescription\n\nlet package = Package(\n'
                                   '    name: "Examples",\n    dependencies: [.package(path: "..")],\n'
                                   '    targets: [.executableTarget(name: "Demo", dependencies: [\n'
                                   '        .product(name: "Core", package: "Core")])]\n)\n'),
        "Examples/Sources/Demo/main.swift": "import Core\n\nlet x = CoreThing()\n",
    }
    model, index = _scan(tmp_path, files)
    assert model["packages"]["Examples"]["local_dependencies"] == ["."]
    assert index.targets("Core", "Examples/Sources/Demo/main.swift") == ["Sources/Core/C.swift"]


def test_one_package_resolves_as_before(tmp_path):
    files = {
        "Package.swift": ('// swift-tools-version:5.9\nimport PackageDescription\n\nlet package = Package(\n'
                          '    name: "P",\n    targets: [.target(name: "A"), .target(name: "B", dependencies: ["A"])]\n)\n'),
        "Sources/A/A.swift": "public struct AThing {}\n",
        "Sources/B/B.swift": "import A\n\nlet x = AThing()\n",
    }
    _, index = _scan(tmp_path, files)
    assert index.targets("A", "Sources/B/B.swift") == ["Sources/A/A.swift"]
    assert not index.is_external("A", "Sources/B/B.swift")


def test_the_local_dependencies_are_followed_transitively(tmp_path):
    # review L4b (decisions Addendum 10): A depends locally on B and B on C; a product of C named by A's target
    # resolves through B's local dependency
    def manifest(name, dependency, product):
        return ('// swift-tools-version:5.9\nimport PackageDescription\n\nlet package = Package(\n'
                f'    name: "{name}",\n    products: [.library(name: "{name}", targets: ["{name}"])],\n'
                f'    dependencies: [.package(path: "../{dependency}")],\n'
                f'    targets: [.target(name: "{name}", dependencies: [.product(name: "{product}", package: "{product}")])]\n)\n')
    files = {
        "A/Package.swift": manifest("A", "B", "C"), "A/Sources/A/a.swift": "import C\n\nlet x = CThing()\n",
        "B/Package.swift": manifest("B", "C", "C"), "B/Sources/B/b.swift": "public struct BThing {}\n",
        "C/Package.swift": _library("C"), "C/Sources/C/c.swift": "public struct CThing {}\n",
    }
    model, index = _scan(tmp_path, files)
    assert model["packages"]["A"]["local_dependencies"] == ["B"]
    assert index.local_closure("A") == frozenset({"B", "C"})
    assert index.targets("C", "A/Sources/A/a.swift") == ["C/Sources/C/c.swift"]
    assert not index.is_external("C", "A/Sources/A/a.swift")
