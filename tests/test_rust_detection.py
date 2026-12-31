"""Rust project detection and scan scope.

A Cargo.toml in the project root (a package or a virtual workspace) marks a Rust project, after the markers of
Python, JavaScript/TypeScript, Go, Kotlin and Java; Cargo.lock alone is no marker. The build output target/ and the
vendored crates vendor/ (cargo vendor) next to a Cargo.toml are skipped at any depth; directories of those names
elsewhere below the root are source as before.
"""
from pathlib import Path

import pytest

from headrace.source_walk import should_skip_dir, walk_source_files
from headrace import detection
from headrace.utils import detect_language


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


@pytest.mark.parametrize("cargo", ['[package]\nname = "app"\n', '[workspace]\nmembers = ["crates/*"]\n'])
def test_cargo_toml_marks_a_rust_project(tmp_path, cargo):
    assert detect_language(_write(tmp_path, {"Cargo.toml": cargo}), gitignore=None) == "rust"


def test_cargo_lock_alone_is_no_marker(tmp_path):
    assert detect_language(_write(tmp_path, {"Cargo.lock": "", "src/main.rs": "fn main() {}\n"}), gitignore=None) == "python"


@pytest.mark.parametrize("marker, language", [("pyproject.toml", "python"), ("package.json", "javascript"),
                                              ("go.mod", "go"), ("build.gradle.kts", "kotlin"), ("pom.xml", "java")])
def test_the_earlier_markers_win(tmp_path, marker, language):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "app"\n', marker: ""})
    if language == "kotlin":
        _write(root, {"src/main/kotlin/A.kt": "class A\n"})
    assert detect_language(root, gitignore=None) == language


def test_the_docstring_names_the_order():
    doc = " ".join(detection.__doc__.split())
    assert ("Go (go.mod, or go.work for a workspace whose modules lie below the root), Kotlin, Java, Rust, PHP "
            "(any other composer.json), R again (a renv.lock or *.Rproj file) and C++ again") in doc
    assert "Rust: Cargo.toml (a package or a workspace; Cargo.lock alone is no marker)" in doc


@pytest.mark.parametrize("name", ["target", "vendor"])
def test_target_and_vendor_next_to_a_cargo_toml_are_skipped_at_any_depth(tmp_path, name):
    root = _write(tmp_path, {
        "Cargo.toml": '[workspace]\nmembers = ["crates/*"]\n',
        "crates/core/Cargo.toml": '[package]\nname = "core"\n',
        "crates/core/src/lib.rs": "pub fn f() {}\n",
        f"crates/core/{name}/debug/build/out.rs": "pub fn generated() {}\n",
        f"crates/other/{name}/kept.rs": "pub fn kept() {}\n",
    })
    files = walk_source_files(root, {".rs"}, gitignore=None)
    assert "crates/core/src/lib.rs" in files
    assert f"crates/core/{name}/debug/build/out.rs" not in files
    assert f"crates/other/{name}/kept.rs" in files
    assert should_skip_dir(str(root / "crates/core"), name, root, gitignore=None)
    assert not should_skip_dir(str(root / "crates/other"), name, root, gitignore=None)


def test_target_and_vendor_at_the_root_stay_skipped(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "app"\n', "src/lib.rs": "",
                             "target/a.rs": "", "vendor/serde/src/lib.rs": ""})
    assert walk_source_files(root, {".rs"}, gitignore=None) == ["src/lib.rs"]


def test_a_source_module_named_target_below_src_is_scanned(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "app"\n', "src/lib.rs": "mod target;\n",
                             "src/target/mod.rs": "pub fn f() {}\n"})
    assert "src/target/mod.rs" in walk_source_files(root, {".rs"}, gitignore=None)


def test_the_rust_output_table():
    from headrace.source_walk import JVM_OUTPUT_DIRS, OUTPUT_DIRS, RUST_OUTPUT_DIRS, VENDOR_MARKERS
    assert RUST_OUTPUT_DIRS == {"target": ("Cargo.toml",)}
    assert JVM_OUTPUT_DIRS == {"build": ("build.gradle", "build.gradle.kts"), "target": ("pom.xml",)}
    # One table per family: a marker of one family next to the directory and a build file of the same family inside it
    assert {name: OUTPUT_DIRS[name] for name in ("build", "target")} == {
        "build": (("build.gradle", "build.gradle.kts"),), "target": (("pom.xml",), ("Cargo.toml",))}
    # The PHP framework output (var/cache and the like) and the C# build output (bin, obj and the like) join the table,
    # and so do the dependencies of a Swift application (Pods, Carthage) and the output of a Visual C++ project (x64,
    # x86, Debug, Release, obj), see tests/test_php_detection.py, tests/test_csharp_detection.py,
    # tests/test_swift_detection.py and tests/test_cpp_scan_scope.py
    assert set(OUTPUT_DIRS) - {"build", "target"} == {"var/cache", "var/log", "bootstrap/cache", "storage/framework",
                                                      "bin", "obj", "TestResults", "artifacts/bin", "artifacts/obj",
                                                      "Pods", "Carthage", "x64", "x86", "Debug", "Release",
                                                      "renv", "_targets", "revdep"}
    assert VENDOR_MARKERS == ("go.mod", "Cargo.toml", "composer.json")


def test_a_target_crate_holding_its_own_manifest_is_scanned(tmp_path):
    # one level below the root (at the root, target/ is skipped by name as before)
    nested = _write(tmp_path / "ws", {"crates/Cargo.toml": "", "crates/target/Cargo.toml": "",
                                      "crates/target/src/lib.rs": ""})
    assert "crates/target/src/lib.rs" in walk_source_files(nested, {".rs"}, gitignore=None)


@pytest.mark.parametrize("marker, inside", [("pom.xml", "Cargo.toml"), ("Cargo.toml", "pom.xml")])
def test_a_build_file_of_the_other_family_inside_target_keeps_it_build_output(tmp_path, marker, inside):
    """Each output directory is judged by its own family, and a project manifest of any family directly inside it
    makes it a project (follow-up item 8): a Maven target/ with a Cargo.toml directly in it is scanned; one with the
    Cargo.toml deeper down (target/package/<crate>/, the output of cargo package) is still Maven output"""
    root = _write(tmp_path, {f"mod/{marker}": "", f"mod/target/package/x/{inside}": "", "mod/target/gen.rs": "",
                             "mod/target/Gen.java": "", "src/lib.rs": ""})
    assert should_skip_dir(str(root / "mod"), "target", root, gitignore=None)
    assert walk_source_files(root, {".rs", ".java"}, gitignore=None) == ["src/lib.rs"]
    root = _write(tmp_path / "direct", {f"mod/{marker}": "", f"mod/target/{inside}": "", "mod/target/gen.rs": "",
                                        "src/lib.rs": ""})
    assert not should_skip_dir(str(root / "mod"), "target", root, gitignore=None)
    assert walk_source_files(root, {".rs"}, gitignore=None) == ["mod/target/gen.rs", "src/lib.rs"]
    # A build file of the same family inside it: a module named target, scanned
    root = _write(tmp_path / "own", {f"mod/{marker}": "", f"mod/target/{marker}": "", "mod/target/gen.rs": ""})
    assert not should_skip_dir(str(root / "mod"), "target", root, gitignore=None)
