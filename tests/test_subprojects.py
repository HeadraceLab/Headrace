"""The sub-project model (design item 24, cluster C1, section 2): a sub-project is (family, root, manifest), read from
the family models a scan already builds; within a family a file belongs to the nearest enclosing sub-project in that
family's own sense, and a file of no sub-project is loose.

Design test 17: subproject_of and the subprojects summary on the contract shapes of section 13 (go_modules and
go_links, jvm_builds, rust_crates, php_packages, csharp_projects, swift_packages, cpp_projects with "roots"), and
once on the models a real scan of a synthetic tree builds.
"""
from pathlib import Path

import pytest

from headrace.scanner import ProjectScanner
from headrace.subprojects import SUBPROJECT_FAMILIES, subproject_of, subproject_roots, subprojects_summary


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _files(*paths):
    return [{"path": path} for path in paths]


# ---------- Go: each go.mod directory, go.work roots of kind workspace; the nearest go.mod ----------

GO_MAP = {
    "files": _files("main.go", "pkg/b/b.go", "pkg/b/sub/c.go", "tools/x.go"),
    "go_modules": {"": "example.com/a", "pkg/b": "example.com/b"},
    "go_links": {"workspaces": {"": ["", "pkg/b"]}, "replaces": {}},
}


def test_go_roots_are_the_modules_and_the_workspaces():
    assert subproject_roots(GO_MAP)["go"] == [
        {"root": ".", "manifest": "go.mod", "kind": "module"},
        {"root": ".", "manifest": "go.work", "kind": "workspace"},
        {"root": "pkg/b", "manifest": "pkg/b/go.mod", "kind": "module"},
    ]


@pytest.mark.parametrize("path, expected", [("main.go", "."), ("pkg/b/b.go", "pkg/b"), ("pkg/b/sub/c.go", "pkg/b"),
                                            ("pkg/bb/x.go", "."), ("tools/x.go", ".")])
def test_a_go_file_belongs_to_its_nearest_module(path, expected):
    assert subproject_of(path, "go", GO_MAP) == expected


def test_a_go_file_without_a_module_is_loose():
    project_map = {"files": _files("svc/a.go", "x.go"), "go_modules": {"svc": "example.com/svc"}}
    assert subproject_of("x.go", "go", project_map) is None
    assert subprojects_summary(project_map) == {
        "roots": {"go": [{"root": "svc", "manifest": "svc/go.mod", "kind": "module"}]}, "loose": {"go": 1}}


# ---------- JVM: the item 17 builds ----------

JVM_MAP = {
    "files": _files("g/app/src/main/java/A.java", "m/src/main/java/B.java", "m/core/src/main/java/C.java",
                    "lone/src/main/kotlin/D.kt", "loose/E.java"),
    "jvm_builds": {"g": "gradle", "g/app": "module", "m": "maven", "m/core": "maven", "lone": "module"},
}


def test_jvm_roots_are_the_gradle_settings_the_outermost_pom_and_a_lone_build_script():
    assert subproject_roots(JVM_MAP)["jvm"] == [
        {"root": "g", "manifest": "g/settings.gradle", "kind": "gradle"},
        {"root": "lone", "manifest": "lone/build.gradle", "kind": "module"},
        {"root": "m", "manifest": "m/pom.xml", "kind": "maven"},
    ]


@pytest.mark.parametrize("path, expected", [
    ("g/app/src/main/java/A.java", "g"), ("m/core/src/main/java/C.java", "m"), ("m/src/main/java/B.java", "m"),
    ("lone/src/main/kotlin/D.kt", "lone"), ("loose/E.java", None)])
def test_a_jvm_file_belongs_to_its_build(path, expected):
    assert subproject_of(path, "jvm", JVM_MAP) == expected


def test_the_manifest_names_come_from_disk_when_the_root_is_given(tmp_path):
    _write(tmp_path, {"g/settings.gradle.kts": "", "lone/build.gradle.kts": "", "m/pom.xml": ""})
    assert [entry["manifest"] for entry in subproject_roots(JVM_MAP, tmp_path)["jvm"]] == [
        "g/settings.gradle.kts", "lone/build.gradle.kts", "m/pom.xml"]


# ---------- Rust: each package, workspace roots of kind workspace ----------

RUST_MAP = {
    "files": _files("src/main.rs", "crates/a/src/lib.rs", "crates/a/tests/t.rs", "scripts/x.rs"),
    "rust_crates": {"manifests": {"": {"workspace": True}, "crates/a": {"workspace": False}},
                    "packages": {"": {"name": "root"}, "crates/a": {"name": "a"}}},
}


def test_rust_roots_are_the_packages_and_the_workspaces():
    assert subproject_roots(RUST_MAP)["rust"] == [
        {"root": ".", "manifest": "Cargo.toml", "kind": "package"},
        {"root": ".", "manifest": "Cargo.toml", "kind": "workspace"},
        {"root": "crates/a", "manifest": "crates/a/Cargo.toml", "kind": "package"},
    ]


def test_a_virtual_workspace_is_a_root_but_its_loose_files_have_no_package():
    project_map = {"files": _files("crates/a/src/lib.rs", "xtask.rs"),
                   "rust_crates": {"manifests": {"": {"workspace": True}, "crates/a": {"workspace": False}},
                                   "packages": {"crates/a": {"name": "a"}}}}
    assert subproject_of("crates/a/src/lib.rs", "rust", project_map) == "crates/a"
    assert subproject_of("xtask.rs", "rust", project_map) is None
    assert subprojects_summary(project_map)["loose"] == {"rust": 1}


# The review of q31 (2026-11-29), old: Rust files without any Cargo.toml form the crate model's package of the project
# root, which was listed as a sub-project root "." with a Cargo.toml that does not exist; without a manifest there is
# no sub-project, and the files are loose (as Go files without a go.mod)
def test_rust_files_without_a_manifest_have_no_sub_project_and_are_loose():
    project_map = {"files": _files("tool.rs", "lib.rs"),
                   "rust_crates": {"manifests": {}, "packages": {"": {"name": ""}}}}
    assert subproject_of("tool.rs", "rust", project_map) is None
    assert subprojects_summary(project_map) == {"roots": {}, "loose": {"rust": 2}}


def test_a_scan_of_rust_files_without_a_manifest_names_no_cargo_toml(tmp_path):
    root = _write(tmp_path, {"app.py": "def f():\n    return 1\n", "svc/go.mod": "module example.com/svc\n",
                             "svc/f.go": "package svc\n", "tool.rs": "pub fn tool() -> i32 {\n    1\n}\n"})
    from headrace.scanning import ProjectScanning
    summary = ProjectScanning(str(root), languages=["python", "go", "rust"], gitignore=None).project_map["subprojects"]
    assert summary == {"roots": {"go": [{"root": "svc", "manifest": "svc/go.mod", "kind": "module"}]},
                       "loose": {"rust": 1}}


@pytest.mark.parametrize("path, expected", [("src/main.rs", "."), ("crates/a/tests/t.rs", "crates/a"),
                                            ("scripts/x.rs", ".")])
def test_a_rust_file_belongs_to_its_nearest_package(path, expected):
    assert subproject_of(path, "rust", RUST_MAP) == expected


# ---------- PHP: each composer.json package ----------

PHP_MAP = {"files": _files("src/A.php", "packages/b/src/B.php", "bin/x.php"),
           "php_packages": {"packages": {"packages/b": {"name": "x/b"}, "": {"name": "x/root"}}}}


def test_php_roots_and_owners():
    assert subproject_roots(PHP_MAP)["php"] == [
        {"root": ".", "manifest": "composer.json", "kind": "package"},
        {"root": "packages/b", "manifest": "packages/b/composer.json", "kind": "package"},
    ]
    assert subproject_of("packages/b/src/B.php", "php", PHP_MAP) == "packages/b"
    assert subproject_of("bin/x.php", "php", PHP_MAP) == "."


# ---------- C#: each project, the project compiling a file ----------

CSHARP_MAP = {"files": _files("src/App/A.cs", "src/App/Sub/B.cs", "shared/C.cs", "tools/D.cs"),
              "csharp_projects": {"projects": {"src/App": {"name": "App"}, "src/Lib": {"name": "Lib.Core"}},
                                  "files": {"src/App/A.cs": "src/App", "src/App/Sub/B.cs": "src/App",
                                            "shared/C.cs": "src/Lib"}}}


def test_csharp_roots_and_the_project_compiling_a_file():
    assert subproject_roots(CSHARP_MAP)["csharp"] == [
        {"root": "src/App", "manifest": "src/App/App.csproj", "kind": "project"},
        {"root": "src/Lib", "manifest": "src/Lib/Lib.Core.csproj", "kind": "project"},
    ]
    assert subproject_of("shared/C.cs", "csharp", CSHARP_MAP) == "src/Lib"
    assert subproject_of("src/App/New.cs", "csharp", CSHARP_MAP) == "src/App"
    assert subproject_of("tools/D.cs", "csharp", CSHARP_MAP) is None


# ---------- Swift: each package, Xcode projects of kind xcode ----------

SWIFT_MAP = {"files": _files("Sources/A/a.swift", "App/App/b.swift", "App/Other/c.swift", "Loose/d.swift"),
             "swift_packages": {"packages": {".": {"name": "A"}},
                                "files": {"Sources/A/a.swift": "./A", "App/App/b.swift": "App/App.xcodeproj/App",
                                          "App/Other/c.swift": "App/", "Loose/d.swift": ""},
                                "projects": {"App/App.xcodeproj": {"name": "App", "targets": {}}},
                                "xcode": ["App"]}}


def test_swift_roots_are_the_packages_and_the_xcode_projects():
    assert subproject_roots(SWIFT_MAP)["swift"] == [
        {"root": ".", "manifest": "Package.swift", "kind": "package"},
        {"root": "App", "manifest": "App/App.xcodeproj", "kind": "xcode"},
    ]


def test_a_swift_file_belongs_to_the_owner_of_its_module():
    nested = {"files": SWIFT_MAP["files"],
              "swift_packages": dict(SWIFT_MAP["swift_packages"], packages={"Pkg": {"name": "P"}})}
    assert subproject_of("Sources/A/a.swift", "swift", SWIFT_MAP) == "."
    assert subproject_of("App/App/b.swift", "swift", nested) == "App"
    assert subproject_of("App/Other/c.swift", "swift", nested) == "App"
    assert subproject_of("Pkg/Sources/P/p.swift", "swift", nested) == "Pkg"
    assert subproject_of("Loose/d.swift", "swift", nested) is None


# ---------- C++: the roots C3 records, and each read database ----------

CPP_MAP = {"files": _files("native/core/src/a.cc", "native/core/include/a.h", "ios/b.h", "build/gen/c.cc"),
           "cpp_projects": {"include_roots": ["."], "cmake_roots": [], "files": {},
                            "roots": ["native/core"],
                            "databases": {"build/compile_commands.json": {"entries": 1, "roots": [],
                                                                          "too_large": False}}}}


def test_cpp_roots_are_the_recorded_roots_and_the_database_directories(tmp_path):
    assert subproject_roots(CPP_MAP)["cpp"] == [
        {"root": "build", "manifest": "build/compile_commands.json", "kind": "database"},
        {"root": "native/core", "manifest": "", "kind": "build"},
    ]
    _write(tmp_path, {"native/core/CMakeLists.txt": "", "native/core/meson.build": ""})
    assert subproject_roots(CPP_MAP, tmp_path)["cpp"][1]["manifest"] == "native/core/CMakeLists.txt"


def test_a_database_below_a_cpp_sub_project_is_listed_once(tmp_path):
    """The model records a database's directory as a root of kind "database"; subprojects lists it once, as a
    database, not again as a build root (review L3)"""
    from headrace import Headrace
    _write(tmp_path, {"pyproject.toml": "[project]\nname = 'p'\n", "app.py": "x = 1\n",
                      "engine/CMakeLists.txt": "", "engine/a.cc": "int a() { return 1; }\n",
                      "tools/meson.build": "", "tools/b.cc": "int b() { return 2; }\n",
                      "tools/build/compile_commands.json": '[{"directory": ".", "file": "../b.cc", '
                                                           '"command": "c++ -c ../b.cc"}]'})
    guard = Headrace(str(tmp_path))
    roots = guard.project_map["subprojects"]["roots"]["cpp"]
    assert sorted((entry["root"], entry["kind"]) for entry in roots) == [
        ("engine", "build"), ("tools", "build"), ("tools/build", "database")]
    assert guard.get_dependency_report()["subprojects"]["cpp"] == 3


def test_cpp_roots_may_be_records():
    project_map = {"files": [], "cpp_projects": {"roots": [{"root": ".", "manifest": "CMakeLists.txt"}],
                                                 "databases": {}}}
    assert subproject_roots(project_map)["cpp"] == [{"root": ".", "manifest": "CMakeLists.txt", "kind": "build"}]


@pytest.mark.parametrize("path, expected", [("native/core/include/a.h", "native/core"), ("build/gen/c.cc", "build"),
                                            ("ios/b.h", None)])
def test_a_cpp_file_belongs_to_its_nearest_root(path, expected):
    assert subproject_of(path, "cpp", CPP_MAP) == expected


def test_before_c3_records_roots_every_cpp_file_is_loose():
    project_map = {"files": _files("a.cc"), "cpp_projects": {"include_roots": ["."], "databases": {}}}
    assert subproject_of("a.cc", "cpp", project_map) is None
    assert subprojects_summary(project_map) == {"roots": {}, "loose": {"cpp": 1}}


# ---------- the summary, the families, and the other inputs ----------

def test_the_families_are_the_nine_with_sub_projects():
    assert SUBPROJECT_FAMILIES == ("js", "go", "jvm", "rust", "php", "csharp", "swift", "cpp", "r")


@pytest.mark.parametrize("family", ["python", "js", "fortran"])
def test_python_has_no_sub_projects_and_js_ts_none_without_a_workspace(family):
    """The JS/TS sub-projects are the packages of declared workspaces (tests/test_js_workspace_subprojects.py)"""
    assert subproject_of("a.py", family, GO_MAP) is None
    assert subproject_of("web/a.ts", family, GO_MAP) is None


def test_an_empty_map_has_no_roots_and_nothing_loose():
    assert subprojects_summary({}) == {"roots": {}, "loose": {}}
    assert subprojects_summary({"files": _files("a.py", "b.ts")}) == {"roots": {}, "loose": {}}


def test_a_path_is_read_as_posix_and_without_a_leading_dot():
    assert subproject_of("./pkg\\b\\b.go", "go", GO_MAP) == "pkg/b"


def test_the_summary_of_several_families():
    project_map = {**GO_MAP, **PHP_MAP, "files": GO_MAP["files"] + PHP_MAP["files"] + _files("x/y.rs")}
    summary = subprojects_summary(project_map)
    assert sorted(summary["roots"]) == ["go", "php"]
    assert summary["loose"] == {"rust": 1}


# ---------- once on the models a real scan builds ----------

def test_the_models_of_a_real_scan(tmp_path):
    root = _write(tmp_path, {
        "go.mod": "module example.com/a\n", "x.go": "package a\n",
        "svc/go.mod": "module example.com/svc\n", "svc/y.go": "package svc\n",
        "j/settings.gradle": "", "j/app/build.gradle": "", "j/app/src/main/java/A.java": "class A {}",
        "r/Cargo.toml": '[package]\nname = "r"\nversion = "0.1.0"\n', "r/src/lib.rs": "pub fn f() {}",
        "p/composer.json": '{"name": "a/p", "autoload": {"psr-4": {"P\\\\": "src/"}}}', "p/src/X.php": "<?php class X {}",
        "c/App/App.csproj": '<Project Sdk="Microsoft.NET.Sdk"></Project>', "c/App/A.cs": "class A {}",
        "s/Package.swift": 'import PackageDescription\nlet package = Package(name: "S", targets: [.target(name: "S")])\n',
        "s/Sources/S/a.swift": "struct S {}",
    })
    expected = {"go": ("svc/y.go", "svc", "svc/go.mod"), "java": ("j/app/src/main/java/A.java", "j", "j/settings.gradle"),
                "rust": ("r/src/lib.rs", "r", "r/Cargo.toml"), "php": ("p/src/X.php", "p", "p/composer.json"),
                "csharp": ("c/App/A.cs", "c/App", "c/App/App.csproj"),
                "swift": ("s/Sources/S/a.swift", "s", "s/Package.swift")}
    for language, (path, owner, manifest) in expected.items():
        project_map = ProjectScanner(root, language, gitignore=None).scan()
        family = "jvm" if language == "java" else language
        assert subproject_of(path, family, project_map) == owner, language
        assert manifest in [entry["manifest"] for entry in subproject_roots(project_map, root)[family]], language


def test_a_gradle_build_inside_a_maven_directory_owns_its_files():
    project_map = {"files": [], "jvm_builds": {"m": "maven", "m/g": "gradle", "m/g/app": "maven"}}
    assert subproject_of("m/g/app/src/A.java", "jvm", project_map) == "m/g"
    assert subproject_of("m/src/B.java", "jvm", project_map) == "m"
    assert [entry["root"] for entry in subproject_roots(project_map)["jvm"]] == ["m", "m/g"]


def test_the_xcode_claim_places_a_file_outside_the_project_directory():
    model = {"packages": {}, "files": {"Shared/b.swift": "Proj/App.xcodeproj/App"},
             "projects": {"Proj/App.xcodeproj": {"name": "App", "targets": {}}}}
    assert subproject_of("Shared/b.swift", "swift", {"swift_packages": model}) == "Proj"
    assert subproject_of("Other/c.swift", "swift", {"swift_packages": model}) is None


# ---------- F1 (decisions Addendum 9): a family whose only root is the repository root ----------

GRPC_SHAPE = {
    "setup.py": "from setuptools import setup\nsetup(name='g')\n",
    "grpc/__init__.py": "X = 1\n",
    "CMakeLists.txt": "cmake_minimum_required(VERSION 3.16)\nproject(g CXX)\nadd_library(g src/core/lib.cc)\n",
    "src/core/lib.h": "int f();\n",
    "src/core/lib.cc": '#include "src/core/lib.h"\nint f() { return 1; }\n',
    "test/core/end2end/t.cc": '#include "src/core/lib.h"\nint g() { return f(); }\n',
}


def test_a_root_build_file_makes_the_repository_root_a_cpp_sub_project(tmp_path):
    from headrace import Headrace
    result = Headrace(str(_write(tmp_path, GRPC_SHAPE))).scan_project()
    assert result["project_languages"] == ["python", "cpp"]
    assert result["subprojects"]["roots"]["cpp"] == [{"root": ".", "manifest": "CMakeLists.txt", "kind": "build"}]
    assert "cpp" not in result["subprojects"]["loose"]
    assert subproject_of("test/core/end2end/t.cc", "cpp", result) == "."
    assert subproject_of("src/core/lib.h", "cpp", result) == "."


def test_the_root_cpp_sub_project_is_read_from_disk_when_the_model_records_no_roots(tmp_path):
    project_map = {"files": _files("a/x.cc"), "cpp_projects": {"include_roots": ["."], "databases": {}}}
    _write(tmp_path, {"meson.build": "project('g', 'cpp')\n"})
    assert subprojects_summary(project_map, tmp_path) == {
        "roots": {"cpp": [{"root": ".", "manifest": "meson.build", "kind": "build"}]}, "loose": {}}
    # a weak build file (Make) makes no root, as for every other directory
    other = tmp_path / "make"
    _write(other, {"Makefile": "all:\n"})
    assert subprojects_summary(project_map, other) == {"roots": {}, "loose": {"cpp": 1}}


@pytest.mark.parametrize("language, files, path", [
    ("go", {"go.mod": "module example.com/a\n", "a/x.go": "package a\n"}, "a/x.go"),
    ("java", {"settings.gradle": "", "app/build.gradle": "", "app/src/main/java/A.java": "class A {}"},
     "app/src/main/java/A.java"),
    ("rust", {"Cargo.toml": '[package]\nname = "r"\nversion = "0.1.0"\n', "src/lib.rs": "pub fn f() {}"}, "src/lib.rs"),
    ("php", {"composer.json": '{"name": "a/p", "autoload": {"psr-4": {"P\\\\": "src/"}}}', "src/X.php": "<?php class X {}"},
     "src/X.php"),
    ("csharp", {"App.csproj": '<Project Sdk="Microsoft.NET.Sdk"></Project>', "A.cs": "class A {}"}, "A.cs"),
    ("swift", {"Package.swift": 'import PackageDescription\nlet package = Package(name: "S", targets: [.target(name: "S")])\n',
               "Sources/S/a.swift": "struct S {}"}, "Sources/S/a.swift"),
    ("cpp", {"CMakeLists.txt": "project(c CXX)\n", "src/a.cc": "int a() { return 1; }\n"}, "src/a.cc"),
])
def test_a_family_whose_only_root_is_the_repository_root_lists_it(tmp_path, language, files, path):
    root = _write(tmp_path, files)
    project_map = ProjectScanner(root, language, gitignore=None).scan()
    family = "jvm" if language == "java" else language
    assert subproject_of(path, family, project_map) == "."
    assert "." in [entry["root"] for entry in project_map["subprojects"]["roots"][family]]
    assert project_map["subprojects"]["loose"] == {}


# ---------- F2 (decisions Addendum 9 and 10): a Swift file follows the module model's owner order ----------

GRPC_SWIFT_SHAPE = {
    "setup.py": "from setuptools import setup\nsetup(name='g')\n",
    "grpc/__init__.py": "X = 1\n",
    "Package.swift": ('import PackageDescription\nlet package = Package(name: "gRPC", targets: [\n'
                      '  .target(name: "GRPCClient", path: "src/objective-c", sources: ["GRPCClient"]),\n])\n'),
    "src/objective-c/GRPCClient/client.swift": "public struct Client {}\n",
    "src/objective-c/examples/SwiftUseFrameworks/SwiftUseFrameworks.xcodeproj/project.pbxproj": "// !$*UTF8*$!\n{}\n",
    "src/objective-c/examples/SwiftUseFrameworks/SwiftUseFrameworks/ViewController.swift": "class ViewController {}\n",
    "src/objective-c/examples/SwiftUseFrameworks/SwiftUseFrameworks/AppDelegate.swift": "class AppDelegate {}\n",
    "src/objective-c/tools/helper.swift": "struct Helper {}\n",
}


def test_a_swift_file_no_target_holds_belongs_to_the_xcode_project_around_it(tmp_path):
    from headrace import Headrace
    root = _write(tmp_path, GRPC_SWIFT_SHAPE)
    result = Headrace(str(root)).scan_project()
    assert "swift" in result["project_languages"]
    example = "src/objective-c/examples/SwiftUseFrameworks"
    assert subproject_of("src/objective-c/GRPCClient/client.swift", "swift", result) == "."
    assert subproject_of(f"{example}/SwiftUseFrameworks/ViewController.swift", "swift", result) == example
    assert subproject_of(f"{example}/SwiftUseFrameworks/AppDelegate.swift", "swift", result) == example
    # a file every target leaves out, with no Xcode project around it, falls to its package
    assert subproject_of("src/objective-c/tools/helper.swift", "swift", result) == "."
    assert result["subprojects"]["loose"] == {}


@pytest.mark.parametrize("module, path, expected", [
    ("./A", "Sources/A/a.swift", "."),                                  # a manifest target of the root package
    ("Pkg/P", "Pkg/Sources/P/p.swift", "Pkg"),                          # a manifest target of a nested package
    ("App/App.xcodeproj/App", "App/App/b.swift", "App"),                # the project file, inside the root package
    ("App/Other/", "App/Other/c.swift", "App"),                         # the folder below an Xcode project directory
    ("./", "Tools/t.swift", "."),                                       # the root package's own module
    ("Pkg/", "Pkg/Extra/e.swift", "Pkg"),                               # a nested package's own module
])
def test_the_owner_order_is_manifest_targets_then_the_project_file_then_folders(module, path, expected):
    model = {"packages": {".": {"name": "A"}, "Pkg": {"name": "P"}}, "files": {path: module},
             "projects": {"App/App.xcodeproj": {"name": "App", "targets": {}}}, "xcode": ["App"]}
    assert subproject_of(path, "swift", {"swift_packages": model}) == expected
