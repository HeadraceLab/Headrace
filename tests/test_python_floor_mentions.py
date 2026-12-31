"""Every mention of a Python version in the current documents and in the package agrees with requires-python.

- README.md, GUIDE.md, CONFIG.md, docs/API.md, docs/TESTING.md, docs/CONTRIBUTING.md and the current section of the CHANGELOG
  name no Python version below the floor, written plainly ("Python 3.9", "3.9–3.13") or as a matrix environment or
  container image ("py3.9", "linux3.9", "ts3.9", "python:3.9"). Left out: the 0.1.0 section and earlier sections of
  the CHANGELOG (history), and the "Removed" part of the current section, which names the version whose support ended.
- "supported through <month> <year>" names the same date wherever the GUIDE and the current CHANGELOG section say it.
- The current CHANGELOG section has a "Deprecated" part that gives that date for the floor version, and the GUIDE links
  to it (the first "Deprecated" heading of the CHANGELOG, so the #deprecated anchor reaches it).
- String literals of the package, docstrings included, name no Python version below the floor.
"""
import ast
import re
from pathlib import Path

import pytest

import _changelog

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "src" / "headrace"
DOCS = ["README.md", "docs/GUIDE.md", "CONFIG.md", "docs/API.md", "docs/TESTING.md", "docs/CONTRIBUTING.md"]
# A Python version written plainly, or as a matrix environment or container image name
VERSION = re.compile(r"(?:(?<![\w.])|(?<=python:)|(?<=linux)|(?<=py)|(?<=ts))3\.(\d+)(?!\w)")
THROUGH = re.compile(r"supported through ([A-Z][a-z]+ \d{4})")


def _floor_minor() -> int:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    m = re.search(r'^requires-python\s*=\s*">=3\.(\d+)"', text, re.MULTILINE)
    assert m, "requires-python should be a plain lower bound such as >=3.10"
    return int(m.group(1))


def _current_changelog_section() -> str:
    """The section of the newest release, read by name (tests/_changelog.py)"""
    return _changelog.section(_changelog.releases()[0])


def _subsection(heading: str) -> str:
    """The text under that heading of the newest release's section"""
    return _changelog.subsection(_changelog.releases()[0], heading)


def _below_floor(text: str):
    floor = _floor_minor()
    return [(text.count("\n", 0, m.start()) + 1, text[max(0, m.start() - 20):m.end() + 5])
            for m in VERSION.finditer(text) if int(m.group(1)) < floor]


def test_the_pattern_finds_every_form():
    found = [m.group(0) for m in VERSION.finditer("Python 3.9, py3.9, linux3.9, ts3.9, python:3.9-slim, 3.9–3.13")]
    assert found == ["3.9"] * 6 + ["3.13"]
    assert not list(VERSION.finditer("version 1.3.9 and v13.9 and 3.90x"))


@pytest.mark.parametrize("doc", DOCS)
def test_current_documents_name_no_python_below_the_floor(doc):
    assert _below_floor((ROOT / doc).read_text(encoding="utf-8")) == []


def test_the_current_changelog_section_names_no_python_below_the_floor_outside_removed():
    section = _current_changelog_section()
    removed = _subsection("Removed")
    assert _below_floor(section.replace(removed, "")) == []


def test_supported_through_names_one_date():
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    section = _current_changelog_section()
    in_readme, in_changelog = set(THROUGH.findall(readme)), set(THROUGH.findall(section))
    assert in_readme and in_changelog, (in_readme, in_changelog)
    assert len(in_readme | in_changelog) == 1, (in_readme, in_changelog)


def test_the_current_changelog_section_deprecates_the_floor_version():
    deprecated = _subsection("Deprecated")
    floor = f"3.{_floor_minor()}"
    assert f"Python {floor}" in deprecated, deprecated
    assert THROUGH.search(deprecated), deprecated


def test_the_readme_links_to_the_deprecated_section():
    """GUIDE's link reaches the Deprecated heading of the current version: the n-th heading "Deprecated" of the
    CHANGELOG has the anchor #deprecated, then #deprecated-1, #deprecated-2, ... (the heading of [Unreleased] comes
    first)"""
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    link = re.search(r"\[CHANGELOG\]\(CHANGELOG\.md#(deprecated(?:-(\d+))?)\)", readme)
    assert link, "GUIDE links to a Deprecated heading of the CHANGELOG"
    changelog = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    headings = [m.start() for m in re.finditer(r"^### Deprecated$", changelog, re.M)]
    target = headings[int(link[2] or 0)]
    section = _current_changelog_section()
    assert changelog.index(section) < target < changelog.index(section) + len(section), \
        "the Deprecated heading the link reaches belongs to the current section"


def _strings_below_floor(path: Path):
    floor = _floor_minor()
    tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
    return [(node.lineno, node.value[:80]) for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
            and any(int(minor) < floor for minor in VERSION.findall(node.value))]


def test_package_strings_name_no_python_below_the_floor():
    bad = {p.relative_to(PKG).as_posix(): _strings_below_floor(p) for p in sorted(PKG.rglob("*.py"))}
    assert {k: v for k, v in bad.items() if v} == {}
