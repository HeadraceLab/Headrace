"""Addendum 4, point 1: a DocC catalog (a directory named *.docc: documentation whose tutorial snippets are never
compiled) is left out of the scan scope at any depth, in projects of every language, as Pods and DerivedData are; a
directory merely holding .docc elsewhere in its name is scanned."""
from pathlib import Path

from headrace import Headrace
from headrace.source_walk import should_skip_dir, walk_source_files


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


FILES = {
    "Package.swift": 'let package = Package(name: "p", targets: [.target(name: "Lib")])\n',
    "Sources/Lib/Lib.swift": "public struct Lib {}\n",
    "Sources/Lib/Lib.docc/Resources/code-files/Step1.swift": "import Lib\nlet broken = \n",
    "Docs.docc/Snippet.swift": "struct Snippet {}\n",
    "Sources/Lib/my.docc.notes/Kept.swift": "struct Kept {}\n",
}


def test_docc_catalogs_are_not_walked(tmp_path):
    """Mutant: no .docc rule (the tutorial snippets are scanned)"""
    root = _write(tmp_path, FILES)
    assert walk_source_files(root, {".swift"}, gitignore=None) == ["Sources/Lib/Lib.swift", "Sources/Lib/my.docc.notes/Kept.swift"]
    assert should_skip_dir(str(root / "Sources/Lib"), "Lib.docc", root, gitignore=None)
    assert not should_skip_dir(str(root / "Sources/Lib"), "my.docc.notes", root, gitignore=None)


def test_the_scan_of_a_swift_project_leaves_docc_catalogs_out(tmp_path):
    guard = Headrace(str(_write(tmp_path, FILES)), language="swift")
    assert sorted(entry["path"] for entry in guard.project_map["files"]) == [
        "Sources/Lib/Lib.swift", "Sources/Lib/my.docc.notes/Kept.swift"]


def test_docc_catalogs_are_skipped_in_projects_of_other_languages(tmp_path):
    root = _write(tmp_path, {"pyproject.toml": "", "app.py": "x = 1\n", "Guide.docc/gen.py": "y = 2\n"})
    assert walk_source_files(root, {".py"}, gitignore=None) == ["app.py"]
