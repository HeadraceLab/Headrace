"""The manifest signature in the scan cache key is read per family through sync.FAMILY_INDEXES (FamilyIndex.signature,
empty by default): scanning.ProjectScanning._read_manifest_signature asks the index of every family whose source
suffixes the scanned paths carry, and concatenates the answers, so the C# code is one entry among several and a family
added later (Swift) adds its own manifests without a branch in scanning.py."""
import os
import time
from pathlib import Path

from headrace import sync
from headrace.csharp_projects import csharp_manifest_signature
from headrace.scanning import ProjectScanning


def _write(root: Path, files: dict) -> None:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def test_the_family_index_has_a_signature_hook_empty_by_default():
    index = sync.FAMILY_INDEXES["jvm"]
    assert index.signature("/nowhere", ["a.java"]) == ()
    assert sync.FAMILY_INDEXES["csharp"].signature is csharp_manifest_signature


def test_the_hook_is_asked_for_each_family_the_paths_carry(tmp_path, monkeypatch):
    """Mutant: a loop that asks every family whatever the paths (or only C#) fails the call record"""
    calls = []

    def rust_signature(root, paths):
        calls.append(("rust", sorted(paths)))
        return (("Cargo.toml", 1, 2),)

    rust = sync.FAMILY_INDEXES["rust"]
    hooked = sync.FamilyIndex(rust.field, rust.manifests, rust.of_project, rust.of_scan, rust_signature)
    # The signature loop asks every index of RESOLUTION_INDEXES (FAMILY_INDEXES plus the Go modules)
    monkeypatch.setitem(sync.FAMILY_INDEXES, "rust", hooked)
    monkeypatch.setitem(sync.RESOLUTION_INDEXES, "rust", hooked)
    _write(tmp_path, {"setup.py": "", "a.py": "x = 1\n", "src/lib.rs": "fn a() {}\n", "App/App.csproj": "<Project/>",
                      "App/A.cs": "class A {}\n"})
    scanning = ProjectScanning(tmp_path, "python", gitignore=None)
    signature = scanning._read_manifest_signature(["a.py", "src/lib.rs", "App/A.cs"])
    assert calls == [("rust", ["src/lib.rs"])]
    assert ("Cargo.toml", 1, 2) in signature
    assert any(item[0] == "App/App.csproj" for item in signature)
    calls.clear()
    assert scanning._read_manifest_signature(["a.py"]) == () and calls == []


def test_a_csharp_project_file_edit_alone_still_rebuilds_the_results(tmp_path):
    """The C# behavior moved behind the hook unchanged: an edit of a .csproj alone rebuilds the scan results"""
    _write(tmp_path, {"App/App.csproj": "<Project Sdk=\"Microsoft.NET.Sdk\"></Project>\n",
                      "App/A.cs": "namespace App { class A {} }\n"})
    scanning = ProjectScanning(tmp_path, "csharp", gitignore=None)
    first = scanning.project_map
    assert scanning._manifest_signature
    project = tmp_path / "App" / "App.csproj"
    project.write_text("<Project Sdk=\"Microsoft.NET.Sdk\"><PropertyGroup/></Project>\n", encoding="utf-8")
    later = time.time() + 5
    os.utime(project, (later, later))
    assert scanning._manifests_changed()
    second = scanning.project_map
    assert second is not first


def test_an_edit_of_a_project_file_alone_rebuilds_the_swift_scan_results(tmp_path):
    """Design 2026-11-06 section 4: the Swift signature covers project.pbxproj, so an edit of a project file alone
    rebuilds the scan results and the files move to the target it now lists (mutant: manifests only)"""
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from _xcode_projects import target, xcode_project
    _write(tmp_path, {"App/A.swift": "struct A {}\n", "App.xcodeproj/project.pbxproj": "{}\n"})
    scanning = ProjectScanning(tmp_path, "swift", gitignore=None)
    first = scanning.project_map
    assert first["swift_packages"]["files"] == {"App/A.swift": "App/"}
    assert any(item[0] == "App.xcodeproj/project.pbxproj" for item in scanning._manifest_signature)
    project = tmp_path / "App.xcodeproj" / "project.pbxproj"
    project.write_text(xcode_project([target("App", ["App/A.swift"])]), encoding="utf-8")
    later = time.time() + 5
    os.utime(project, (later, later))
    assert scanning._manifests_changed()
    second = scanning.project_map
    assert second is not first and second["swift_packages"]["files"] == {"App/A.swift": "App.xcodeproj/App"}
