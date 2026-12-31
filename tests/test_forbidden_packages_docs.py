"""The documents describe forbidden_packages: the layer field and the top-level key in section 2 of CONFIG.md (with
the error handling of section 1), the Layer dependencies row of the GUIDE feature table, the DependencyChecker
example of docs/API.md, and the 0.1.1 section of the changelog."""
import re
from pathlib import Path

import _changelog

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _section(text, start, end):
    begin = text.index(start)
    return text[begin:text.index(end, begin + len(start))]


def test_config_section_2_field_table_lists_forbidden_packages_with_its_default():
    section = _section(_read("CONFIG.md"), "## 2. Layers", "## 3. Naming")
    row = next(line for line in section.splitlines() if line.startswith("| `forbidden_packages` |"))
    assert "default" in row.lower()
    assert "@scope/name" in section
    assert "lodash/fp" in section


def test_config_section_2_documents_the_top_level_key_and_the_messages():
    section = _section(_read("CONFIG.md"), "## 2. Layers", "## 3. Naming")
    assert "top-level `forbidden_packages`" in section
    assert "layer 'views' must not import the package 'sqlalchemy' (imported as 'sqlalchemy.orm')" in section
    assert "no file may import the package 'requests' (imported as 'requests')" in section
    assert "forbidden_packages: [sqlalchemy]" in section


def test_config_section_1_lists_the_key_and_its_error_handling():
    text = _read("CONFIG.md")
    files_table = text[:text.index("## 1.")]
    assert "forbidden packages (`forbidden_packages`)" in files_table
    section = _section(text, "## 1.", "## 2. Layers")
    assert "`forbidden_packages`" in section


def test_readme_layer_dependencies_row_mentions_forbidden_packages():
    row = next(line for line in _read("docs/GUIDE.md").splitlines() if line.startswith("| Layer dependencies |"))
    assert "`forbidden_packages`" in row


def test_api_doc_shows_the_forbidden_packages_parameter():
    assert re.search(r"DependencyChecker\(config\.get\(\"layers\", \[\]\), language=\"python\",\s*"
                     r"forbidden_packages=config\.get\(\"forbidden_packages\"\)\)", _read("docs/API.md"))


def test_changelog_0_1_1_added_mentions_forbidden_packages():
    section = _changelog.subsection("internal 0.1.1", "Added")
    assert "`layers[].forbidden_packages`" in section
    assert "top-level `forbidden_packages`" in section
