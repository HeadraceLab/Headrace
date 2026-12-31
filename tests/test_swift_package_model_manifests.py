"""The Swift module model: the empty model, a manifest that cannot be read and the manifest cap, the disk
reader, the manifest signature, the scan results, and the manifest variants (split out of
tests/test_swift_package_model.py, whose docstring describes the model)."""
import os

import pytest

from headrace import Headrace, swift_package_files
from headrace.swift_packages import (SwiftModuleIndex, empty_swift_package_model, project_swift_packages,
                                   swift_manifest_signature, swift_package_model)

from test_swift_package_model import CORE, _write, _model


def test_without_swift_files_or_a_root_the_model_is_empty(tmp_path):
    _write(tmp_path, {"Package.swift": 'let package = Package(name: "p", targets: [.target(name: "A")])'})
    assert swift_package_model(tmp_path, ["a.py", "Package.swift", "../x.swift"]) == empty_swift_package_model()
    assert swift_package_model(None, ["Sources/A/a.swift"]) == empty_swift_package_model()


def _logged_by_both(monkeypatch, logged):
    """The warnings of the model's reader and of the one reader of repository files, which says a refused manifest
    itself (line R-C), into logged; the reader's debug trace of a refusal met with no collector in hand (brief w73,
    ruling 7) is no warning and is left out"""
    from headrace import repository_files
    for module in (swift_package_files, repository_files):
        monkeypatch.setattr(module, "write_log", lambda message, level="info": level != "debug" and
                            logged.append((level, message)))


def test_a_manifest_that_cannot_be_read_falls_back_to_the_conventions(tmp_path, monkeypatch):
    """A manifest above the 1 MB cap reads as empty (logged, RB-10)"""
    logged = []
    _logged_by_both(monkeypatch, logged)
    model = _model(tmp_path, {"Package.swift": 'let package = Package(name: "p", targets: [.target(name: "Z")])\n' +
                              "//\n" * (1 << 19), "Sources/A/a.swift": ""})
    assert model["files"] == {"Sources/A/a.swift": "./A"} and model["packages"]["."]["name"] == tmp_path.name
    assert logged == [("warning", "Package.swift is larger than 1048576 bytes; its targets are not used to resolve "
                                  "Swift imports")]


@pytest.mark.parametrize("size, read", [(1 << 20, True), ((1 << 20) + 1, False)])
def test_the_manifest_cap_holds_at_the_byte(tmp_path, monkeypatch, size, read):
    """RB-10, TDD-12 (B02): 1,048,576 bytes are read, 1,048,577 bytes are not (mutant: no cap in the model's read, or
    one byte off)"""
    logged = []
    _logged_by_both(monkeypatch, logged)
    head = 'let package = Package(name: "p", targets: [.target(name: "Z", path: "Sources/A")])\n//'
    text = head + "x" * (size - len(head) - 1) + "\n"
    assert len(text.encode("utf-8")) == size
    model = _model(tmp_path, {"Package.swift": text, "Sources/A/a.swift": ""})
    assert model["files"] == {"Sources/A/a.swift": "./Z" if read else "./A"}
    assert bool(logged) is not read


def test_project_swift_packages_reads_the_disk_without_scan_results(tmp_path):
    """The disk index without a scan: the model of the entries over the manifests on disk"""
    _write(tmp_path, {"Package.swift": CORE, "Sources/Core/User.swift": ""})
    model = project_swift_packages({"files": [{"path": "Sources/Core/User.swift"}]}, tmp_path)
    assert model["files"] == {"Sources/Core/User.swift": "./Core"}


def test_the_manifest_signature_covers_nested_manifests_and_variants(tmp_path):
    """O-13, finding 32: every Package.swift and Package@swift-*.swift from the files up to the root (the variants
    read with it, follow-up item 10); a manifest elsewhere is not listed (mutant: the root manifest only)"""
    _write(tmp_path, {"Package.swift": CORE, "Package@swift-5.9.swift": CORE, "Sources/Core/User.swift": "",
                      "Kit/Package.swift": 'let package = Package(name: "Kit")', "Kit/Sources/k.swift": "",
                      "Other/Package.swift": 'let package = Package(name: "Other")', "Other/readme.txt": ""})
    signature = swift_manifest_signature(tmp_path, ["Sources/Core/User.swift", "Kit/Sources/k.swift"])
    assert [item[0] for item in signature] == ["Kit/Package.swift", "Package.swift", "Package@swift-5.9.swift"]
    # The variant glob is case-sensitive (TDD-12, C23): a lower-case package@swift-*.swift is no manifest
    (tmp_path / "Kit" / "package@swift-5.10.swift").write_text(CORE, encoding="utf-8")
    assert swift_manifest_signature(tmp_path, ["Sources/Core/User.swift", "Kit/Sources/k.swift"]) == signature
    assert all(isinstance(item[1], int) and isinstance(item[2], int) for item in signature)
    variant = tmp_path / "Package@swift-5.9.swift"
    variant.write_text(CORE + "// changed\n", encoding="utf-8")
    os.utime(variant, ns=(1, 1))
    assert swift_manifest_signature(tmp_path, ["Sources/Core/User.swift", "Kit/Sources/k.swift"]) != signature


def test_the_scan_results_carry_the_model_and_test_modules_export_no_types(tmp_path):
    """build_project_map sets swift_packages, and a file of a test target outside the test path rule records no
    exported_types (mutant: no _drop_swift_test_exports, Checks/Helper.swift keeps Helper)"""
    _write(tmp_path, {"Package.swift": 'let package = Package(name: "p", targets: [.target(name: "Core"), '
                                       '.testTarget(name: "Checks", dependencies: ["Core"], path: "Checks")])',
                      "Sources/Core/User.swift": "public struct User {}\n",
                      "Checks/Helper.swift": "public struct Helper {}\n"})
    guard = Headrace(str(tmp_path), language="swift")
    project_map = guard.project_map
    assert project_map["swift_packages"]["files"] == {"Sources/Core/User.swift": "./Core",
                                                      "Checks/Helper.swift": "./Checks"}
    entries = {entry["path"]: entry for entry in project_map["files"]}
    assert entries["Sources/Core/User.swift"]["exported_types"] == [["User", "public"]]
    assert entries["Checks/Helper.swift"]["exported_types"] == []
    assert SwiftModuleIndex(project_map["swift_packages"]).is_test("Checks/Helper.swift")


def test_scan_results_of_other_languages_carry_the_empty_model(tmp_path):
    _write(tmp_path, {"pyproject.toml": "", "app.py": "x = 1\n"})
    assert Headrace(str(tmp_path)).project_map["swift_packages"] == empty_swift_package_model()


def _package(name: str, body: str) -> str:
    return f'// swift-tools-version:5.9\nimport PackageDescription\nlet package = Package(name: "{name}", {body})\n'


def test_the_manifest_variants_are_read_as_a_union(tmp_path):
    """Follow-up item 10: Package.swift first, then the Package@swift-*.swift variants in descending numeric version
    order (5.10 before 5.9), the first declaration of a target, product or name winning (mutants: Package.swift
    only; the variants in name order, 5.10 before 5.9 lost)"""
    model = _model(tmp_path, {
        "Package.swift": _package("P", 'products: [.library(name: "Lib", targets: ["A"])], '
                                       'targets: [.target(name: "A", path: "Sources/A")]'),
        "Package@swift-5.9.swift": _package("Old", 'products: [.library(name: "Lib", targets: ["B"]), '
                                                   '.library(name: "Extra", targets: ["C"])], '
                                                   'targets: [.target(name: "A", path: "Other"), '
                                                   '.target(name: "B", path: "Nine"), .target(name: "C")]'),
        "Package@swift-5.10.swift": _package("New", 'targets: [.target(name: "B", path: "Ten")]'),
        "Sources/A/a.swift": "", "Ten/b.swift": "", "Nine/b.swift": "", "Sources/C/c.swift": ""})
    package = model["packages"]["."]
    assert package["name"] == "P"
    assert list(package["targets"]) == ["A", "B", "C"]
    assert {name: target["path"] for name, target in package["targets"].items()} == \
        {"A": "Sources/A", "B": "Ten", "C": "Sources/C"}
    assert package["products"] == {"Lib": ["A"], "Extra": ["C"]}
    assert model["files"] == {"Sources/A/a.swift": "./A", "Ten/b.swift": "./B", "Nine/b.swift": "./",
                              "Sources/C/c.swift": "./C"}


def test_a_variant_alone_makes_no_package(tmp_path):
    """Follow-up item 10: a directory with a Package@swift-*.swift and no Package.swift is no package"""
    model = _model(tmp_path, {"Kit/Package@swift-6.0.swift": _package("Kit", 'targets: [.target(name: "K")]'),
                              "Kit/Sources/K/k.swift": ""})
    assert model["packages"] == {}
    assert model["files"] == {"Kit/Sources/K/k.swift": "Kit/"}


def test_the_name_comes_from_the_first_manifest_that_gives_one(tmp_path):
    """Follow-up item 10: a Package.swift whose name: is no literal takes the name of the newest variant giving one"""
    model = _model(tmp_path, {"Package.swift": 'let n = "P"\nlet package = Package(name: n, targets: [])\n',
                              "Package@swift-6.swift": _package("Six", 'targets: [.target(name: "A")]'),
                              "Package@swift-5.10.0.swift": _package("Five", 'targets: [.target(name: "A")]'),
                              "Sources/A/a.swift": ""})
    assert model["packages"]["."]["name"] == "Six"
    assert model["files"] == {"Sources/A/a.swift": "./A"}
