"""The shared header of the Swift docs guard, split out of tests/test_swift_docs.py: the documents it reads, the
sentences of the skip notes and the suggestions, a sample manifest, and the helpers that hold no assert (those that
do stay in the test modules, so that pytest rewrites their asserts)."""
import re
from pathlib import Path

from headrace.checkers.naming import NamingChecker
from headrace.core import SWIFT_FILE_OUTSIDE_SWIFT_PROJECT

import _changelog


ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
TESTING = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
CONTRIBUTING = (ROOT / "docs" / "CONTRIBUTING.md").read_text(encoding="utf-8")

OUTSIDE_NOTE = SWIFT_FILE_OUTSIDE_SWIFT_PROJECT.format(language="<language>")
# The skip sentences of Swift function length, in the Go pattern (written out by cluster C)
INSTALL_NOTE = ("function length for Swift (install the tree-sitter extra: '/path/to/headrace[tree-sitter]' "
                "with pip install, pipx install --force or uv tool install)")
UNREADABLE_NOTE = "function length for Swift (tree-sitter could not read N functions of this file)"
LOAD_FAILURE_NOTE = ("function length for Swift (the tree-sitter extra is installed, but its Swift grammar could not "
                     "be loaded: tree-sitter 0.25 or newer is required)")
# The dangerous calls of Swift and their suggestions (design 2.8; cluster C)
SHELL_SUGGESTION = "run the program directly through executableURL and arguments, without a shell, and validate every argument"
UNARCHIVER_SUGGESTION = "use NSKeyedUnarchiver.unarchivedObject(ofClass:from:) with secure coding, or Codable"
DLOPEN_SUGGESTION = "load only libraries from a fixed, verified location, or link them at build time"
DYNAMIC_SUGGESTION = "remove the dynamic code; use a data format or a dispatch table"
SQL_SUGGESTION = "use a literal statement with sqlite3_bind parameters"
MANIFEST = ('// swift-tools-version:5.9\nimport PackageDescription\n\nlet package = Package(\n    name: "App",\n'
            '    targets: [\n        .target(name: "App"),\n        .testTarget(name: "AppTests", dependencies: ["App"]),\n'
            '    ]\n)\n')


def _section(text, heading):
    start = text.index(heading)
    level = len(heading) - len(heading.lstrip("#"))
    following = re.search(r"^#{1,%d} " % level, text[start + len(heading):], re.M)
    return text[start:start + len(heading) + (following.start() if following else len(text))]


def _cells(row):
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _unreleased(kind):
    """The entries of that kind in every section above 0.1.1: [Unreleased] and the version not yet released"""
    return _changelog.since("internal 0.1.1", kind)


def _readme_languages():
    return _section(README, "## Supported languages")


def _config_section(number):
    start = CONFIG.index(f"\n## {number}. ")
    return CONFIG[start:CONFIG.index("\n## ", start + 1)]


def _names(code, path="Sources/App/A.swift"):
    return [(v.line, v.message.split(" does not")[0]) for v in NamingChecker({}, "swift").check(code, path)]


def _package(name, targets):
    return f'import PackageDescription\nlet package = Package(name: "{name}", targets: [{targets}])\n'


def _duplicates(guard, path):
    return sorted(v.message for v in guard.check_file(path).violations if v.type == "duplication")
