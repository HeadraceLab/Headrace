"""The C# project model in the scan (design section 2.3 and the PHP wiring map's section 14.11): the model is read on
every build of the scan results, never cached per file, and the project files join the scan results' signature, so an
edit of a .csproj or Directory.Build.props alone (adding a ProjectReference, marking a test project) rebuilds the
results in the same process; the files of a test project record no exported_types (they take no part in duplicate
detection, as a file the C# path rule names a test file), while the cached entries keep what the file declares; the
test-file check reads the test projects from the scan results' csharp_projects, or, without them, from the project
files on disk (as PHP reads autoload-dev)."""
import os
from pathlib import Path

from headrace.checkers.coverage import TestCoverageChecker
from headrace.scanning import ProjectScanning
from headrace.checkers.coverage_rules import NO_TEST_FILE_READING_MESSAGE
from headrace.language_checks import TEST_FILE_READS

# The finding of a file without a test: what the check reads of a csharp file's code (language_checks.TEST_FILE_READS)
MISSING_MESSAGE = NO_TEST_FILE_READING_MESSAGE.format(words=TEST_FILE_READS["csharp"])

SDK = '<Project Sdk="Microsoft.NET.Sdk">{body}</Project>\n'
CLASS = "namespace App;\n\npublic class {name}\n{{\n    public void Run() {{ }}\n}}\n"
TEST_PROJECT = SDK.format(body="<PropertyGroup><IsTestProject>true</IsTestProject></PropertyGroup>")


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _rewrite(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")
    os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 5_000_000_000))


def test_a_project_file_edit_alone_rebuilds_the_scan_results(tmp_path):
    """Mutant: leave the project files out of the signature (the results stay as they were)"""
    root = _write(tmp_path, {"src/Checks/Checks.csproj": SDK.format(body=""), "src/Checks/Builder.cs":
                             CLASS.format(name="Builder")})
    scanning = ProjectScanning(root, "csharp", gitignore=None)
    assert scanning.project_map["csharp_projects"]["projects"]["src/Checks"]["test"] is False
    _rewrite(root / "src/Checks/Checks.csproj", TEST_PROJECT)
    assert scanning.project_map["csharp_projects"]["projects"]["src/Checks"]["test"] is True


def test_a_project_file_edit_of_the_same_size_rebuilds_the_scan_results(tmp_path):
    """The signature holds the mtime as well as the size: false -> "true " keeps the byte length; mutant B19: drop
    the mtime from the signature"""
    before = SDK.format(body="<PropertyGroup><IsTestProject>false</IsTestProject></PropertyGroup>")
    after = SDK.format(body="<PropertyGroup><IsTestProject>true </IsTestProject></PropertyGroup>")
    assert len(before.encode()) == len(after.encode())
    root = _write(tmp_path, {"src/Checks/Checks.csproj": before, "src/Checks/Builder.cs": CLASS.format(name="Builder")})
    scanning = ProjectScanning(root, "csharp", gitignore=None)
    assert scanning.project_map["csharp_projects"]["projects"]["src/Checks"]["test"] is False
    _rewrite(root / "src/Checks/Checks.csproj", after)
    assert scanning.project_map["csharp_projects"]["projects"]["src/Checks"]["test"] is True


def test_a_project_file_added_or_a_props_file_written_rebuilds_the_scan_results(tmp_path):
    root = _write(tmp_path, {"App.csproj": SDK.format(body=""), "src/Lib/Thing.cs": CLASS.format(name="Thing")})
    scanning = ProjectScanning(root, "csharp", gitignore=None)
    assert scanning.project_map["csharp_projects"]["files"] == {"src/Lib/Thing.cs": ""}
    _write(root, {"src/Lib/Lib.csproj": SDK.format(body="")})
    assert scanning.project_map["csharp_projects"]["files"] == {"src/Lib/Thing.cs": "src/Lib"}
    _write(root, {"src/Directory.Build.props": "<Project />"})
    scanning.project_map
    _rewrite(root / "src/Directory.Build.props", "<Project><PropertyGroup><IsTestProject>true</IsTestProject>"
                                                 "</PropertyGroup></Project>")
    assert scanning.project_map["csharp_projects"]["projects"]["src/Lib"]["test"] is True


def test_without_changes_the_scan_results_are_the_same_object(tmp_path):
    root = _write(tmp_path, {"App.csproj": SDK.format(body=""), "A.cs": CLASS.format(name="A")})
    scanning = ProjectScanning(root, "csharp", gitignore=None)
    assert scanning.project_map is scanning.project_map


def test_the_files_of_a_test_project_record_no_exported_types(tmp_path):
    """The project index decides (CsharpProjectIndex.is_test); the cached entry keeps what the file declares; mutant:
    keep the exported types of a test project"""
    root = _write(tmp_path, {"src/Checks/Checks.csproj": TEST_PROJECT, "src/Checks/Builder.cs":
                             CLASS.format(name="Builder"), "src/App/App.csproj": SDK.format(body=""),
                             "src/App/Order.cs": CLASS.format(name="Order")})
    scanning = ProjectScanning(root, "csharp", gitignore=None)
    entries = {entry["path"]: entry for entry in scanning.project_map["files"]}
    assert entries["src/Checks/Builder.cs"]["exported_types"] == []
    assert entries["src/App/Order.cs"]["exported_types"] == [["Order", "App", "public"]]
    assert scanning._infos["src/Checks/Builder.cs"].exported_types == [["Builder", "App", "public"]]
    _rewrite(root / "src/Checks/Checks.csproj", SDK.format(body=""))
    entries = {entry["path"]: entry for entry in scanning.project_map["files"]}
    assert entries["src/Checks/Builder.cs"]["exported_types"] == [["Builder", "App", "public"]]


def test_without_scan_results_the_test_file_check_reads_the_test_projects_from_disk(tmp_path):
    """As PHP reads autoload-dev from composer.json; mutant: only the path rule without csharp_projects"""
    root = _write(tmp_path, {"src/Checks/Checks.csproj": TEST_PROJECT, "src/Checks/Builder.cs":
                             CLASS.format(name="Builder"), "src/App/App.csproj": SDK.format(body=""),
                             "src/App/Order.cs": CLASS.format(name="Order"),
                             "src/Checks/Cases/OrderCase.cs": "namespace App;\npublic class OrderCase { }\n"})
    checker = TestCoverageChecker(root, "csharp", gitignore=None)
    assert checker.check("src/Checks/Builder.cs", CLASS.format(name="Builder"), {"files": []}) == []
    assert checker.check("src/Checks/Builder.cs", CLASS.format(name="Builder"), None) == []
    assert [v.message for v in checker.check("src/App/Order.cs", CLASS.format(name="Order"), None)] == [
        MISSING_MESSAGE]
    configured = TestCoverageChecker(root, "csharp", {"patterns": ["{stem}Case.cs"]}, gitignore=None)
    assert configured.check("src/App/Order.cs", CLASS.format(name="Order"), None) == []
