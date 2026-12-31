"""Manifest signatures of the families whose models follow declared links (design test 40, section 9): an edit of a
build file alone rebuilds the scan results in the same process.

- sync.sync.ancestor_manifest_signature(root, paths, names): (path, size, mtime_ns) of every file of names on the way from
  each path up to the root, sorted;
- PHP (composer.json), JVM (the Gradle settings and build files and pom.xml) and Rust (Cargo.toml) take it as their
  FamilyIndex.signature, so a full scan rebuilds when one of them is added, removed or written;
- GO_INDEX.signature covers go.mod and go.work (it takes effect when the scan asks RESOLUTION_INDEXES);
- the C++ signature also covers the databases and build files of each C++ sub-project root.
"""
import json
import os
from pathlib import Path

from headrace.scanning import ProjectScanning
from headrace import sync
from headrace.sync import FAMILY_INDEXES, GO_INDEX


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _rewrite(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")
    os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 5_000_000_000))


def _names(signature) -> list:
    return [item[0] for item in signature]


def test_the_ancestor_signature_lists_the_named_files_up_to_the_root(tmp_path):
    root = _write(tmp_path, {"composer.json": "{}", "a/composer.json": "{}", "a/b/x.php": "", "c/y.php": "",
                             "a/b/other.json": "{}"})
    signature = sync.ancestor_manifest_signature(root, ["a/b/x.php", "c/y.php"], ("composer.json",))
    assert _names(signature) == ["a/composer.json", "composer.json"]
    assert all(isinstance(size, int) and isinstance(mtime, int) for _, size, mtime in signature)
    before = signature
    _rewrite(root / "a/composer.json", '{"name": "x/y"}')
    assert sync.ancestor_manifest_signature(root, ["a/b/x.php", "c/y.php"], ("composer.json",)) != before
    _write(root, {"c/composer.json": "{}"})
    assert "c/composer.json" in _names(sync.ancestor_manifest_signature(root, ["a/b/x.php", "c/y.php"], ("composer.json",)))
    assert sync.ancestor_manifest_signature(None, ["a/b/x.php"], ("composer.json",)) == ()


def test_the_family_signatures():
    assert all(FAMILY_INDEXES[family].signature(None, ["a/x"]) == () for family in ("php", "jvm", "rust"))
    assert GO_INDEX.signature(None, ["a/x.go"]) == ()


def test_go_signature_covers_go_mod_and_go_work(tmp_path):
    root = _write(tmp_path, {"go.mod": "module example.com/m\n", "a/go.mod": "module example.com/a\n",
                             "a/x/x.go": "package x\n"})
    assert _names(GO_INDEX.signature(root, ["a/x/x.go"])) == ["a/go.mod", "go.mod"]
    _write(root, {"go.work": "use ./a\n"})
    assert _names(GO_INDEX.signature(root, ["a/x/x.go"])) == ["a/go.mod", "go.mod", "go.work"]


def test_a_composer_json_edit_alone_rebuilds_the_scan_results(tmp_path):
    root = _write(tmp_path, {"composer.json": json.dumps({"name": "a/b", "autoload": {"psr-4": {"App\\": "src/"}}}),
                             "src/A.php": "<?php\nnamespace App;\n\nclass A {}\n",
                             "packages/x/src/X.php": "<?php\nnamespace X;\n\nclass X {}\n"})
    scanning = ProjectScanning(root, "php", gitignore=None)
    assert set(scanning.project_map["php_packages"]["packages"]) == {""}
    _write(root, {"packages/x/composer.json": json.dumps({"name": "a/x"})})
    assert set(scanning.project_map["php_packages"]["packages"]) == {"", "packages/x"}
    _rewrite(root / "composer.json", json.dumps({"name": "a/b", "repositories": [{"type": "path", "url": "packages/x"}]}))
    assert scanning.project_map["php_packages"]["packages"][""]["path_repositories"] == ["packages/x"]


def test_a_cargo_toml_edit_alone_rebuilds_the_scan_results(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "app"\n', "src/lib.rs": "pub fn f() {}\n"})
    scanning = ProjectScanning(root, "rust", gitignore=None)
    before = scanning.project_map["rust_crates"]
    _rewrite(root / "Cargo.toml", '[package]\nname = "renamed"\n')
    after = scanning.project_map["rust_crates"]
    assert after != before
    assert json.dumps(after).count("renamed") > 0


def test_a_jvm_build_file_added_alone_rebuilds_the_scan_results(tmp_path):
    root = _write(tmp_path, {"a/pom.xml": "<project/>\n", "a/src/main/java/com/a/A.java": "package com.a;\n\nclass A {}\n",
                             "b/src/main/java/com/b/B.java": "package com.b;\n\nclass B {}\n"})
    scanning = ProjectScanning(root, "java", gitignore=None)
    before = json.dumps(scanning.project_map["jvm_builds"], sort_keys=True)
    _write(root, {"b/pom.xml": "<project/>\n"})
    assert json.dumps(scanning.project_map["jvm_builds"], sort_keys=True) != before


def test_the_cpp_signature_covers_each_sub_project_roots_database(tmp_path):
    root = _write(tmp_path, {"cpp/CMakeLists.txt": "", "cpp/src/a.cc": ""})
    signature = FAMILY_INDEXES["cpp"].signature(root, ["cpp/src/a.cc"])
    assert "cpp/build/compile_commands.json" not in _names(signature)
    _write(root, {"cpp/build/compile_commands.json": "[]"})
    assert "cpp/build/compile_commands.json" in _names(FAMILY_INDEXES["cpp"].signature(root, ["cpp/src/a.cc"]))
