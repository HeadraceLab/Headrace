"""Swift project detection, the Swift extension, the manifests and the scan scope.

A regular file Package.swift at the root marks a Swift project (since the C++ milestone unless C++ sources lie within
three directory levels and no .swift file does: nlohmann/json ships one beside C++ sources only), and so does a root
directory whose name ends in .xcodeproj or .xcworkspace when a .swift file other than a manifest lies within three
directory levels of the root (the root is level 0; the walk skips what a scan skips); without such a file the
directory is no marker (an Objective-C project). Swift comes directly after C# in the detection table; a Package.swift one or two levels below the root is a fallback after
C#'s .csproj fallback and before the Python default. .swift is the only Swift extension and Swift is a family of its
own. Package.swift and Package@swift-*.swift are manifests, not sources: the scan does not collect them, single-file
checks, pre-commit and directory mode do not check them, and check_file and skipped_checks give them the note "all
checks (Package.swift is a Swift package manifest, not a source file)" whatever the project language. Pods next to a
Podfile, Carthage next to a Cartfile, and DerivedData and xcuserdata at any depth are skipped in projects of every
language; .build and .swiftpm are hidden; the contents of a .playground directory are scanned.
"""
import time
from pathlib import Path

import pytest

from headrace import Headrace, detection
from headrace.checkers.base import is_code_file, language_for_path
from headrace.languages import (EXTENSION_MAP, SWIFT_MANIFEST, SWIFT_MANIFEST_VARIANTS, SWIFT_SUFFIXES,
                              family_suffixes, is_swift_manifest, language_family)
from headrace.source_walk import OUTPUT_DIRS, SWIFT_OUTPUT_DIRS, should_skip_dir, walk_source_files
from headrace.utils import DETECTION_ORDER, detect_language

MANIFEST_NOTE = "all checks (Package.swift is a Swift package manifest, not a source file)"
SWIFT_NOTE = "all checks (the project language is {language}; set --language swift to check Swift files)"


def _write(root: Path, files) -> Path:
    for rel in files:
        text = files[rel] if isinstance(files, dict) else ""
        path = root / rel
        if rel.endswith("/"):
            path.mkdir(parents=True, exist_ok=True)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


# ---------- markers ----------

@pytest.mark.parametrize("files", [
    ["Package.swift", "Sources/A/a.swift"],
    ["App.xcodeproj/project.pbxproj", "App/AppDelegate.swift"],
    ["App.xcworkspace/contents.xcworkspacedata", "Sources/A/B/x.swift"],
    ["My App.xcodeproj/project.pbxproj", "My App/Views/Main/ContentView.swift"],
    ["App.xcodeproj/", "x.swift"],
    ["Package.swift", "package.json", "Sources/A/a.swift"],
    # A root Package.swift counts unless C++ sources lie within three levels and no .swift source does (nlohmann/json)
    ["Package.swift"],
    ["Package.swift", "package.json"],
    ["Package.swift", "A/B/C/D/x.swift"],
    ["Package.swift", "Package@swift-5.9.swift"],
])
def test_swift_markers(tmp_path, files):
    assert detect_language(_write(tmp_path, files), gitignore=None) == "swift"


@pytest.mark.parametrize("files", [
    ["App.xcodeproj/project.pbxproj", "App/main.m"],                       # an Objective-C project
    ["App.xcodeproj/project.pbxproj", "A/B/C/D/x.swift"],                  # deeper than three levels
    ["App.xcodeproj/project.pbxproj", "node_modules/a/x.swift"],           # a directory a scan skips
    ["App.xcodeproj/project.pbxproj", ".build/x.swift"],
    ["App.xcodeproj", "x.swift"],                                          # a file, no directory
    ["Sources/A/x.swift"],                                                 # no marker at all
    # A manifest is no .swift source for the three-level rule (A-5); one or two levels down it is the fallback
    ["X.xcodeproj/", "Vendor/Libs/Lib/Package.swift", "Vendor/Libs/Lib/a.m"],
    ["X.xcodeproj/", "A/B/C/Package@swift-6.swift"],
])
def test_no_swift_marker(tmp_path, files):
    assert detect_language(_write(tmp_path, files), gitignore=None) == "python"


def test_three_levels_count_and_four_do_not(tmp_path):
    """Mutant: a walk of depth 4 (or 2) fails one of the two"""
    assert detect_language(_write(tmp_path / "a", ["App.xcodeproj/", "A/B/C/x.swift"]), gitignore=None) == "swift"
    assert detect_language(_write(tmp_path / "b", ["App.xcodeproj/", "A/B/C/D/x.swift"]), gitignore=None) == "python"
    assert detect_language(_write(tmp_path / "c", ["App.xcodeproj/", "A/B/x.swift"]), gitignore=None) == "swift"


def test_the_order_puts_swift_directly_after_csharp():
    assert [language for language, _ in DETECTION_ORDER] == [
        "python", "csharp", "swift", "cpp", "php", "r", "javascript", "go", "kotlin", "java", "rust", "php", "r",
        "cpp"]


@pytest.mark.parametrize("other,expected", [
    ("pyproject.toml", "python"), ("App.csproj", "csharp"), ("package.json", "swift"), ("go.mod", "swift"),
    ("Cargo.toml", "swift"), ("pom.xml", "swift"), ("build.gradle.kts", "swift"),
])
def test_swift_against_the_other_markers(tmp_path, other, expected):
    assert detect_language(_write(tmp_path, ["Package.swift", "Sources/A/a.swift", other]), gitignore=None) == expected


def test_a_composer_autoload_table_comes_after_swift(tmp_path):
    root = _write(tmp_path, {"Package.swift": "", "Sources/A/a.swift": "", "composer.json": '{"autoload": {"psr-4": {"A\\\\": "src/"}}}'})
    assert detect_language(root, gitignore=None) == "swift"


@pytest.mark.parametrize("rel", ["ios/Package.swift", "apps/ios/Package.swift"])
def test_a_manifest_one_or_two_levels_below_the_root_is_a_fallback(tmp_path, rel):
    assert detect_language(_write(tmp_path, [rel]), gitignore=None) == "swift"


def test_the_manifest_fallback_comes_after_the_csharp_fallback_and_skips_what_a_scan_skips(tmp_path):
    assert detect_language(_write(tmp_path / "a", ["src/App/App.csproj", "ios/Package.swift"]), gitignore=None) == "csharp"
    assert detect_language(_write(tmp_path / "b", ["a/b/c/Package.swift"]), gitignore=None) == "python"
    assert detect_language(_write(tmp_path / "c", ["node_modules/x/Package.swift"]), gitignore=None) == "python"
    assert detect_language(_write(tmp_path / "d", [".build/checkouts/Package.swift"]), gitignore=None) == "python"
    assert detect_language(_write(tmp_path / "e", ["main.cpp", "ios/Package.swift"]), gitignore=None) == "cpp"


def test_no_fallback_for_an_xcode_project_below_the_root(tmp_path):
    # No fallback names Swift here; step 4 of item 24 does (the confirmed sub-directory language with more files
    # than Python): ios/ confirms Swift and the root holds no Python file
    assert detect_language(_write(tmp_path, ["ios/App.xcodeproj/", "ios/App/a.swift"]), gitignore=None) == "swift"
    assert detect_language(_write(tmp_path / "py", ["ios/App.xcodeproj/", "ios/App/a.swift", "a.py", "b.py"]),
                           gitignore=None) == "python"


def test_the_docstring_names_the_order():
    doc = " ".join(detection.__doc__.split())
    assert ("Look for the markers of Python, C# (a *.csproj, or a *.sln or *.slnx that names a .csproj), Swift (a "
            "Package.swift, or an *.xcodeproj or *.xcworkspace directory with a .swift file within three directory "
            "levels), C++ (CMakeLists.txt, meson.build, vcpkg.json, conanfile.txt, conanfile.py, compile_commands.json, "
            "a *.vcxproj, or a *.sln or *.slnx that names a .vcxproj, with a C++ source within three directory "
            "levels), PHP (a composer.json with an autoload or autoload-dev table), R (a DESCRIPTION or _targets.R "
            "file in the root with an .R or .r file within three directory levels), JavaScript (TypeScript when "
            "tsconfig.json is also present), Go (go.mod, or go.work for a workspace whose modules lie below the "
            "root), Kotlin, Java, Rust, PHP (any other composer.json), R again (a renv.lock or *.Rproj file) and C++ "
            "again (a Makefile, GNUmakefile, BUILD, "
            "BUILD.bazel, WORKSPACE or MODULE.bazel with a C++ source within three directory levels) in that "
            "order") in doc
    assert "a Package.swift one or two directory levels below the root means Swift" in doc


def test_the_marker_walk_stops_early_and_is_bounded(tmp_path):
    """A wide tree below an .xcodeproj marker: the walk stops at the first .swift file and never goes below three
    levels"""
    root = _write(tmp_path, ["App.xcodeproj/"] + [f"d{i}/e/f/g/h.txt" for i in range(300)] + ["z/a.swift"])
    start = time.perf_counter()
    assert detect_language(root, gitignore=None) == "swift"
    assert time.perf_counter() - start < 2.0


# ---------- extension, family and manifests ----------

def test_the_swift_extension_and_family():
    assert SWIFT_SUFFIXES == (".swift",)
    assert EXTENSION_MAP["swift"] == {".swift"}
    assert language_family("swift") == "swift" and family_suffixes("swift") == {".swift"}
    assert SWIFT_MANIFEST == "Package.swift" and SWIFT_MANIFEST_VARIANTS == "Package@swift-*.swift"


@pytest.mark.parametrize("name,expected", [
    ("Package.swift", True), ("Package@swift-5.9.swift", True), ("Package@swift-6.swift", True),
    ("Sub/Package.swift", True), ("package.swift", False), ("MyPackage.swift", False), ("Package+X.swift", False),
    ("Package@swift-5.9.swift.orig", False), ("Packages.swift", False), ("package@swift-5.9.swift", False),
])
def test_is_swift_manifest(name, expected):
    """The base name equals Package.swift or matches the variant glob, case-sensitively"""
    assert is_swift_manifest(name) is expected


@pytest.mark.parametrize("language", ["swift", "python", "go"])
def test_manifests_are_no_code_files(language):
    for rel in ("Package.swift", "Sub/Package@swift-5.9.swift"):
        assert language_for_path(rel, language) is None
        assert not is_code_file(rel, language)
    assert (language_for_path("Sources/A/a.swift", language) == "swift") is (language == "swift")


def test_the_scan_does_not_collect_manifests(tmp_path):
    root = _write(tmp_path, ["Package.swift", "Package@swift-5.9.swift", "Sources/A/a.swift", "Sub/Package.swift"])
    assert walk_source_files(root, {".swift"}, gitignore=None) == ["Sources/A/a.swift"]
    # A walk that names the manifest (the family index of the module model) still finds them
    assert walk_source_files(root, {".swift", "Package.swift"}, gitignore=None) == [
        "Package.swift", "Package@swift-5.9.swift", "Sources/A/a.swift", "Sub/Package.swift"]
    guard = Headrace(str(root))
    assert guard.language == "swift"
    assert [entry["path"] for entry in guard.scan_project()["files"]] == ["Sources/A/a.swift"]


@pytest.mark.parametrize("marker", ["Package.swift", "pyproject.toml"])
def test_a_manifest_gets_its_note_whatever_the_project_language(tmp_path, marker):
    """Mutant: the manifest note placed after the family notes gives a Python project the swift note instead"""
    root = _write(tmp_path, {marker: "", "Sub/Package@swift-5.9.swift": "func bad_name() {}\n",
                             "Sources/A/a.swift": "func f() {}\n"})
    (root / "Package.swift").write_text("// swift-tools-version:5.9\nimport PackageDescription\n"
                                        "let package = Package(name: \"A\")\nfunc bad_name() {}\n", encoding="utf-8")
    guard = Headrace(str(root))
    for rel in ("Package.swift", "Sub/Package@swift-5.9.swift"):
        result = guard.check_file(rel)
        assert result.violations == [] and result.skipped_checks == [MANIFEST_NOTE]
        assert guard.skipped_checks(rel, "func bad_name() {}\n") == [MANIFEST_NOTE]


def test_a_swift_file_in_a_project_of_another_language_lists_the_swift_note(tmp_path):
    root = _write(tmp_path, {"pyproject.toml": "", "ios/App/a.swift": "func bad_name() {}\n"})
    guard = Headrace(str(root))
    assert guard.check_file("ios/App/a.swift").skipped_checks == [SWIFT_NOTE.format(language="python")]
    assert guard.skipped_checks("ios/App/a.swift", "") == [SWIFT_NOTE.format(language="python")]


def test_directory_mode_lists_the_manifests_with_their_note(tmp_path, monkeypatch, capsys):
    """A-6: in a Swift project directory mode checks the manifests too, each listing the manifest note and no
    violation (check_file gives the same)"""
    import json
    import sys
    from headrace import cli
    from headrace.core_directory_listing import _code_files_under
    root = _write(tmp_path, {"Package.swift": "import PackageDescription\nlet package = Package(name: \"A\")\n"
                                              "func bad_name() {}\n",
                             "Package@swift-6.swift": "let bad_Variant = 1\n", "Sources/A/a.swift": "func f() {}\n"})
    files, _ = _code_files_under(root, root, "swift", manifests=True, gitignore=None)
    assert files == ["Package.swift", "Package@swift-6.swift", "Sources/A/a.swift"]
    assert _code_files_under(root, root, "swift", gitignore=None)[0] == ["Sources/A/a.swift"]  # headrace report lists sources only
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "-f", "json"])
    assert cli.main() == 0
    listed = {entry["file"]: entry for entry in json.loads(capsys.readouterr().out)["files"]}
    for rel in ("Package.swift", "Package@swift-6.swift"):
        assert listed[rel]["skipped_checks"] == [MANIFEST_NOTE] and listed[rel]["violations_count"] == 0


def test_directory_mode_of_another_language_leaves_the_manifests_out(tmp_path):
    """As the .swift files of a project of another language, which directory mode does not list"""
    from headrace.core_directory_listing import _code_files_under
    root = _write(tmp_path, ["pyproject.toml", "ios/Package.swift", "app.py"])
    files, _ = _code_files_under(root, root, "python", manifests=True, gitignore=None)
    assert files == ["app.py"]


# ---------- scan scope ----------

def test_the_swift_output_table():
    assert SWIFT_OUTPUT_DIRS == {"Pods": ("Podfile",), "Carthage": ("Cartfile",)}
    assert all(SWIFT_OUTPUT_DIRS[name] in OUTPUT_DIRS[name] for name in SWIFT_OUTPUT_DIRS)


@pytest.mark.parametrize("marker", ["pyproject.toml", "Package.swift", "package.json"])
def test_the_dependency_and_build_directories_are_skipped_in_projects_of_every_language(tmp_path, marker):
    root = _write(tmp_path, [marker, "Podfile", "Pods/Lib/a.swift", "Cartfile", "Carthage/Checkouts/b.swift",
                             "Sources/DerivedData/c.swift", "App.xcodeproj/xcuserdata/d.swift", "DerivedData/e.swift",
                             ".build/f.swift", ".swiftpm/g.swift", "Sources/A/ok.swift",
                             "Docs.playground/Pages/One.xcplaygroundpage/Contents.swift",
                             "Sub/Pods/h.swift", "Sub/Carthage/i.swift"])
    assert walk_source_files(root, {".swift"}, gitignore=None) == [
        "Docs.playground/Pages/One.xcplaygroundpage/Contents.swift", "Sources/A/ok.swift", "Sub/Carthage/i.swift",
        "Sub/Pods/h.swift"]


def test_pods_holding_a_podfile_of_its_own_is_scanned(tmp_path):
    root = _write(tmp_path, ["Podfile", "Pods/Podfile", "Pods/a.swift"])
    assert not should_skip_dir(str(root), "Pods", root=str(root), gitignore=None)
    assert walk_source_files(root, {".swift"}, gitignore=None) == ["Pods/a.swift"]


def test_the_docstrings_say_the_project_file_is_read_by_the_module_model_not_for_detection():
    """Design 2026-11-06 section 5: detection still reads no project.pbxproj; the module model does"""
    from headrace.utils import _swift_markers
    for doc in (_swift_markers.__doc__, detection.__doc__):
        text = " ".join(doc.split())
        assert "project.pbxproj is not read for detection (the module model reads it)" in text
        assert "project.pbxproj is not read." not in text and "project.pbxproj is not read)" not in text
    text = " ".join(detect_language.__doc__.split())
    assert "project.pbxproj is not read." not in text and "is not read)" not in text


def test_a_package_swift_that_is_a_directory_marks_swift_by_its_name(tmp_path):
    """Package.swift is never read: it marks Swift by its name, whatever the entry is (the lead's ruling E1 of
    2026-12-18, line R-C)"""
    (tmp_path / "Package.swift").mkdir()
    assert detect_language(tmp_path, gitignore=None) == "swift"
