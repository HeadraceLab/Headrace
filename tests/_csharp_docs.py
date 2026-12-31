"""The shared header of the C# docs guard, split out of tests/test_csharp_docs.py: the documents it reads, the
sentences of the skip notes and the suggestions, a sample project file and solution, and the helpers that hold no
assert (those that do stay in tests/test_csharp_docs.py, so that pytest rewrites their asserts)."""
import re
from pathlib import Path

from headrace.core import CSHARP_FILE_OUTSIDE_CSHARP_PROJECT
from headrace.scanner import ProjectScanner, build_project_map
from headrace.sync import ResolutionContext

import _changelog


ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
TESTING = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
CONTRIBUTING = (ROOT / "docs" / "CONTRIBUTING.md").read_text(encoding="utf-8")

OUTSIDE_NOTE = CSHARP_FILE_OUTSIDE_CSHARP_PROJECT.format(language="<language>")
# The skip sentences of C# function length, in the Go pattern (written out by cluster C)
INSTALL_NOTE = ("function length for C# (install the tree-sitter extra: '/path/to/headrace[tree-sitter]' "
                "with pip install, pipx install --force or uv tool install)")
UNREADABLE_NOTE = "function length for C# (tree-sitter could not read N functions of this file)"
# The dangerous calls of C# and their suggestions (design 2.8; cluster C)
SHELL_SUGGESTION = ("pass the program and its arguments without a shell, through ProcessStartInfo.ArgumentList, and "
                    "validate every argument")
FORMATTER_SUGGESTION = "use System.Text.Json or another format without type information"
ASSEMBLY_SUGGESTION = "load only assemblies from a fixed, verified location"
SCRIPT_SUGGESTION = "remove the dynamic code; use a data format or a dispatch table"
SQL_SUGGESTION = "use parameters"
CSPROJ = '<Project Sdk="Microsoft.NET.Sdk">\n  <PropertyGroup>\n    <TargetFramework>net8.0</TargetFramework>\n  </PropertyGroup>\n</Project>\n'
SLN = ('Microsoft Visual Studio Solution File, Format Version 12.00\r\n'
       'Project("{FAE04EC0-301F-11D3-BF4B-00C04F79EFBC}") = "App", "src\\App\\App.csproj", "{11111111-1111-1111-1111-111111111111}"\r\n'
       'EndProject\r\n')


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


def _index(root: Path, files: dict):
    """The C# project index of a scanned project"""
    _write(root, files)
    project_map = build_project_map(ProjectScanner(root, "csharp", gitignore=None).scan_files(), "csharp", root)
    return ResolutionContext.from_project_map(project_map).csharp_projects


def _dependencies(guard, path):
    return [(v.line, v.message) for v in guard.check_file(path).violations if v.type == "dependency"]


def _unreleased(kind):
    """The entries of that kind in every section above 0.1.1: [Unreleased] and the version not yet released"""
    return _changelog.since("internal 0.1.1", kind)


def _readme_languages():
    return _section(README, "## Supported languages")


def _config_section(number):
    return _section(CONFIG, f"## {number}. ")
