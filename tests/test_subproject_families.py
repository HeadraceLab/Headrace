"""The families whose cross-sub-project resolution the multi-language milestone keeps, and the independence of the
families' declared links (design tests 39 and 41, section 6).

39 (characterisation pin, passes before the change): JVM builds never cross; Rust links the members of a workspace
(and path dependencies across workspaces); C# follows ProjectReference and nothing else.

41: nothing links across families: a go.work never makes a Composer package visible, a path repository never makes a
Go module visible, and each family's links are read from its own manifests only.
"""
import json
from pathlib import Path

from headrace import Headrace
from headrace.go_modules import find_go_links, find_go_modules, go_package_dir
from headrace.php_packages import PhpPackageIndex
from headrace.scanner import ProjectScanner


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _edges(root: Path, language: str) -> list:
    guard = Headrace(str(root), language=language)
    return sorted(guard._checker.file_import_edges(guard.project_map))


# ---------- 39: characterisation pins ----------

def test_jvm_builds_never_cross(tmp_path):
    root = _write(tmp_path, {
        "a/pom.xml": "<project/>\n",
        "a/src/main/java/com/a/A.java": "package com.a;\n\nimport com.b.B;\nimport com.a.Other;\n\npublic class A {}\n",
        "a/src/main/java/com/a/Other.java": "package com.a;\n\npublic class Other {}\n",
        "b/pom.xml": "<project/>\n",
        "b/src/main/java/com/b/B.java": "package com.b;\n\npublic class B {}\n"})
    assert _edges(root, "java") == [("a/src/main/java/com/a/A.java", "a/src/main/java/com/a/Other.java")]


def test_rust_links_the_members_of_a_workspace(tmp_path):
    root = _write(tmp_path, {
        "Cargo.toml": '[workspace]\nmembers = ["x", "y", "z"]\n',
        "x/Cargo.toml": '[package]\nname = "x"\n',
        "x/src/lib.rs": "pub fn f() {}\n",
        "y/Cargo.toml": '[package]\nname = "y"\n\n[dependencies]\nx = { path = "../x" }\nz = "0.1"\n',
        "y/src/lib.rs": "use x::f;\nuse z::g;\n\npub fn h() { f(); }\n",
        "z/Cargo.toml": '[package]\nname = "z"\n',
        "z/src/lib.rs": "pub fn g() {}\n"})
    assert _edges(root, "rust") == [("y/src/lib.rs", "x/src/lib.rs"), ("y/src/lib.rs", "z/src/lib.rs")]


def test_csharp_follows_project_references_only(tmp_path):
    sdk = '<Project Sdk="Microsoft.NET.Sdk">{body}</Project>\n'
    root = _write(tmp_path, {
        "A/A.csproj": sdk.format(body='<ItemGroup><ProjectReference Include="../B/B.csproj" /></ItemGroup>'),
        "A/Use.cs": "using Bee;\nusing Cee;\n\nnamespace Ay;\n\npublic class Use { BThing b; CThing c; }\n",
        "B/B.csproj": sdk.format(body=""),
        "B/BThing.cs": "namespace Bee;\n\npublic class BThing {}\n",
        "C/C.csproj": sdk.format(body=""),
        "C/CThing.cs": "namespace Cee;\n\npublic class CThing {}\n"})
    assert _edges(root, "csharp") == [("A/Use.cs", "B/BThing.cs")]


# ---------- 41: independence ----------

TWO_FAMILIES = {
    "go.work": "use (\n\t./a\n\t./b\n)\n",
    "a/go.mod": "module example.com/a\n", "a/x.go": "package a\n",
    "b/go.mod": "module example.com/b\n", "b/y.go": "package b\n",
    "a/composer.json": json.dumps({"name": "r/a", "autoload": {"psr-4": {"A\\": "src/"}}}),
    "a/src/Main.php": "<?php\nnamespace A;\n\nuse B\\Thing;\n\nclass Main {}\n",
    "b/composer.json": json.dumps({"name": "r/b", "autoload": {"psr-4": {"B\\": "src/"}},
                                   "repositories": [{"type": "path", "url": "../a"}]}),
    "b/src/Thing.php": "<?php\nnamespace B;\n\nuse A\\Main;\n\nclass Thing {}\n",
}


def test_a_go_work_never_makes_a_composer_package_visible(tmp_path):
    root = _write(tmp_path, TWO_FAMILIES)
    project_map = ProjectScanner(root, "php", gitignore=None).scan()
    index = PhpPackageIndex(project_map["php_packages"], project_map["files"], project_map["imports"])
    assert index.resolve("B\\Thing", "a/src/Main.php") == (False, [])
    assert index.resolve("A\\Main", "b/src/Thing.php") == (True, ["a/src/Main.php"])


def test_a_path_repository_never_makes_a_go_module_visible(tmp_path):
    files = dict(TWO_FAMILIES, **{"go.work": "use ./a\n"})
    root = _write(tmp_path, files)
    paths = sorted(files)
    modules = find_go_modules(root, paths)
    links = find_go_links(root, modules, paths)
    assert links == {"workspaces": {"": ["a"]}, "replaces": {}}
    assert go_package_dir("example.com/a", modules, importer="b/y.go", links=links) is None
    assert go_package_dir("example.com/b", modules, importer="a/x.go", links=links) is None
