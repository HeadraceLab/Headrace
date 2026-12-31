"""headrace report for Swift projects: every format lists the .swift files and the project language, detected from a
root Package.swift, from a root *.xcodeproj directory with a .swift file within three levels, and from a
Package.swift below the root, as for C# (test_csharp_report.test_report_formats_for_a_csharp_project); the manifest
is no source file: the JSON report lists it as not checked (follow-up tail T3, as check . lists it), and the Markdown
and HTML reports name it only in their skipped checks, with the note check . gives it (queue row AZL-20, ruling U2)."""
import json
import sys

import pytest

from headrace import cli

MANIFEST = ('// swift-tools-version:5.9\nimport PackageDescription\n\nlet package = Package(\n    name: "App",\n'
            '    targets: [.target(name: "App")]\n)\n')
FILES = {
    "Sources/App/Services/OrderService.swift": ("import Foundation\n\npublic struct OrderService {\n"
                                                "    public func run(_ x: Int) -> Int { x * 2 }\n}\n"),
    "Sources/App/Models/Order.swift": ("public final class Order {\n    let id: Int\n    init(id: Int) { self.id = id }\n"
                                       "    func twice() -> Int { return id * 2 }\n}\n"),
}
MARKERS = {
    "package": {"Package.swift": MANIFEST},
    "xcodeproj": {"My App.xcodeproj/project.pbxproj": "// !$*UTF8*$!\n{\n}\n"},
}


@pytest.mark.parametrize("markers", sorted(MARKERS))
@pytest.mark.parametrize("fmt", ["markdown", "json", "html"])
def test_report_formats_for_a_swift_project(tmp_path, monkeypatch, capsys, markers, fmt):
    for rel, text in {**MARKERS[markers], **FILES}.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    out = tmp_path / f"report.{fmt}"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "report", ".", "--format", fmt, "--output", str(out)])
    assert cli.main() == 0, capsys.readouterr()
    text = out.read_text(encoding="utf-8")
    if fmt == "json":
        data = json.loads(text)
        manifests = {"Package.swift"} if markers == "package" else set()
        assert {entry["file"] for entry in data["files"]} == set(FILES) | manifests
        assert all(entry["risk_level"] == "not_checked" for entry in data["files"] if entry["file"] in manifests)
        assert data["summary"]["total_files"] == 2 and data["summary"]["files_checked"] == 2
        assert data["summary"]["files_not_checked"]["total"] == len(manifests)
    elif fmt == "markdown":
        assert "- **Language**: swift" in text
    else:
        assert "<strong>Language</strong>: swift" in text
    for rel in FILES:
        assert rel in text, rel
    if fmt != "json":
        note = "all checks (Package.swift is a Swift package manifest, not a source file)"
        assert text.count("Package.swift") == text.count(note) == (1 if markers == "package" else 0)


def test_report_for_a_swift_package_below_the_root(tmp_path, monkeypatch, capsys):
    """A Package.swift one directory level below the root (ios/Package.swift) is the Swift fallback"""
    for rel, text in {"ios/Package.swift": MANIFEST, **{f"ios/{k}": v for k, v in FILES.items()}}.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    out = tmp_path / "report.json"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "report", ".", "--format", "json", "--output", str(out)])
    assert cli.main() == 0, capsys.readouterr()
    data = json.loads(out.read_text(encoding="utf-8"))
    assert {entry["file"] for entry in data["files"]} == {f"ios/{rel}" for rel in FILES} | {"ios/Package.swift"}
