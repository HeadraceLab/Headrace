"""report counts the files no check ran for exactly as check . does: the results of the Swift package manifests are
counted as "not checked (package manifest N)" and listed, not dropped before the count (follow-up tail T3, review
round 2 lens C, C-1: on alamofire check . said 5 files not checked, report none)."""
import json
import sys

from headrace.cli import main

MANIFEST = ('// swift-tools-version:5.9\nimport PackageDescription\n\nlet package = Package(\n    name: "App",\n'
            '    targets: [.target(name: "Core")]\n)\n')
FILES = {
    "Package.swift": MANIFEST,
    "Package@swift-5.9.swift": MANIFEST,
    "Sources/Core/Widget.swift": "public struct Widget {\n    public init() { }\n}\n",
    "Sources/Core/Gadget.swift": "public struct Gadget {\n    public init() { }\n}\n",
    ".headrace/rules.yaml": "test_presence:\n  enabled: false\n",
}


def _cli(root, monkeypatch, capsys, *args):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    code = main()
    return code, capsys.readouterr().out


def test_report_counts_the_manifests_as_check_does(tmp_path, monkeypatch, capsys):
    root = tmp_path / "pkg"
    for rel, text in FILES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    code, out = _cli(root, monkeypatch, capsys, "check", ".", "--format", "json")
    check = json.loads(out)
    assert check["files_not_checked"] == {"total": 2, "by_kind": {"package manifest": 2}}, check["files_not_checked"]
    code, out = _cli(root, monkeypatch, capsys, "report", ".", "--format", "json")
    assert code == 0
    summary = json.loads(out)["summary"]
    assert summary["files_checked"] == check["files_checked"] == 2
    assert summary["files_not_checked"] == check["files_not_checked"]
    assert summary["verdict"] == "✅ all 2 checked files pass; 2 files not checked (package manifest 2)"
    rows = {entry["file"]: entry for entry in json.loads(out)["files"]}
    assert rows["Package.swift"]["risk_level"] == "not_checked"
    assert rows["Package@swift-5.9.swift"]["risk_level"] == "not_checked"
    code, out = _cli(root, monkeypatch, capsys, "report", ".", "--format", "markdown")
    assert "- **Verdict**: ✅ all 2 checked files pass; 2 files not checked (package manifest 2)" in out
