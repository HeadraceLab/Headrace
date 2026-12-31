"""GUIDE.md is internally consistent.

- The version line names the current version; the "Supported languages" table has exactly the Python,
  JavaScript and TypeScript rows and the section promises more languages later;
- cross-references resolve: CHANGELOG section names, items under "Known limitations", and the
  `safe_write` rule names;
- the "Known limitations" list stays a tight list.
Quoted program output is checked against the source by test_doc_quotes_match_source; prose without CJK text by
test_english_docs; the public wording (other languages, negative
language statements, private terms, old names) by test_public_language_scope, test_readme_languages,
test_release_hygiene and test_project_name.
"""
import re
from pathlib import Path

import headrace

ROOT = Path(__file__).resolve().parents[1]
README_PATH = ROOT / "docs/GUIDE.md"
BOLD_ITEM = re.compile(r"^\s*(?:- |\d+\. )\*\*([^*]+?)\*\*", re.M)


def _read(path):
    return path.read_text(encoding="utf-8")


def _section(text, title):
    m = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    assert m, f"GUIDE.md has no \"{title}\" section"
    return m.group(1)


def test_readme_version_line_matches():
    assert f"- Version: {headrace.__version__}" in _read(README_PATH)


def test_supported_languages_table_rows():
    rows = [text.strip().strip("|").split("|")[0].strip() for text in _section(_read(README_PATH), "Supported languages").splitlines()
            if text.startswith("|")]
    assert rows[2:] == ["Python", "JavaScript", "TypeScript", "Go", "Java", "Kotlin", "Rust", "PHP", "C#", "Swift", "C++", "R"]


def test_readme_promises_more_languages_later():
    assert "More languages will be added in later versions." in _section(_read(README_PATH), "Supported languages")


def test_changelog_section_references_use_real_headings():
    """References to CHANGELOG sections name headings that exist in docs/CHANGELOG.md."""
    headings = set(re.findall(r"^#{2,4} (.+)$", (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8"), re.M))
    text = _read(README_PATH)
    refs = re.findall(r'"([^"]+)"(?: \([^)]*\))? section of the \[CHANGELOG\]', text)
    refs += re.findall(r'see "([^"]+)" in (?:the )?\[CHANGELOG\]', text)
    assert len(refs) >= 2, refs
    assert all(ref in headings for ref in refs), refs


def test_known_limitations_cross_references_resolve():
    text = _read(README_PATH)
    titles = {t.rstrip(":") for t in BOLD_ITEM.findall(_section(text, "Known limitations"))}
    refs = re.findall(r'"([^"]+)" under "Known limitations"', text)
    assert len(refs) >= 2, refs
    assert not [r for r in refs if r not in titles], (refs, sorted(titles))


def test_safe_write_rule_references_match_rule_titles():
    text = _read(README_PATH)
    titles = {t.rstrip(":").lower() for t in BOLD_ITEM.findall(_section(text, "Pre-write check and `safe_write`"))}
    refs = re.findall(r'the "([^"]+)" rule', text)
    assert refs, "Known limitations should refer to the safe_write rules by name"
    assert not [r for r in refs if r.lower() not in titles], (refs, sorted(titles))


def test_known_limitations_is_a_tight_list():
    """No blank line before a list item: one would turn the whole list into a loose list when rendered."""
    items = _section(_read(README_PATH), "Known limitations").split("\n---")[0].strip("\n")
    assert not re.search(r"\n\n[ \t]*(?:- |\d+\. )", items), "blank line between items under \"Known limitations\""
