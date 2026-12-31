"""Documentation of the unused_imports check: CONFIG.md has its own section with a field table, the GUIDE feature
table, docs/API.md, explain_violation and the CHANGELOG describe it, and the examples load without warnings."""
import re
from pathlib import Path

import yaml

import _changelog
from headrace.cli_commands import RULES_TOP_LEVEL_KEYS, RULES_YAML_HEADER
from headrace.config import ConfigManager
from headrace.tools.explain_tools import ExplainViolationTool

ROOT = Path(__file__).resolve().parent.parent
HEADING = "## 12. Unused imports (`unused_imports`)"


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _section(text, heading):
    start = text.index(heading)
    end = text.find("\n## ", start + len(heading))
    return text[start:end if end >= 0 else len(text)]


def _field_rows(section):
    return {m.group(1): m.group(0) for m in re.finditer(r"^\| `([a-z_]+)` \|.*$", section, re.M)}


def test_config_has_a_section_with_a_field_table():
    section = _section(_read("CONFIG.md"), HEADING)
    rows = _field_rows(section)
    assert "`false`" in rows.get("enabled", ""), rows
    assert "`info`" in rows.get("severity", "") and "`error` / `warning` / `info`" in rows["severity"], rows
    for text in ("unused import 'os'", "unused import 'path' from 'os'", "remove it or use it", "__init__.py",
                 "__all__", "ImportError", "del", "from __future__ import annotations", "import x as _"):
        assert text in section, text
    assert "Python" in section


def test_config_lists_the_section_in_the_file_table_defaults_and_violation_types():
    text = _read("CONFIG.md")
    assert "unused imports (`unused_imports`)" in text.split("\n---\n", 1)[0]
    defaults = _section(text, "### Built-in default rules")
    assert "unused_imports:\n  enabled: false\n  severity: info" in defaults
    assert "| `unused_import` | An imported name is never used (Python; see section 12) | Set by " \
           "`unused_imports.severity` |" in text
    errors = _section(text, "### Error handling")
    assert "`unused_imports`" in errors


def test_config_example_loads_without_warnings(tmp_path, caplog):
    section = _section(_read("CONFIG.md"), HEADING)
    [block] = [yaml.safe_load(b) for b in re.findall(r"```yaml\n(.*?)```", section, re.S)]
    rules = tmp_path / "rules.yaml"
    rules.write_text(yaml.safe_dump(block), encoding="utf-8")
    with caplog.at_level("WARNING", logger="headrace"):
        config = ConfigManager(tmp_path, config_path=str(rules)).config
    assert not [r for r in caplog.records if r.levelno >= 30]
    assert config["unused_imports"] == block["unused_imports"]


def test_readme_feature_table_has_a_row():
    features = _section(_read("docs/GUIDE.md"), "## Features")
    row = next(line for line in features.splitlines() if line.startswith("| Unused imports |"))
    assert "`unused_imports`" in row and "info" in row and row.endswith("| Python |"), row


def test_api_doc_lists_the_violation_type():
    text = _read("docs/API.md")
    assert re.search(r"type: str +# naming, dependency, size, duplication, test_presence, unused_import, ", text)
    assert "`unused_imports.enabled`" in text and "`unused_imports.severity`" in text


def test_explain_violation_knows_the_type():
    entry = ExplainViolationTool.VIOLATION_EXPLANATIONS.get("unused_import")
    assert entry and "import" in entry["description"] and len(entry["common_fixes"]) >= 2
    assert "`unused_import`" in _read("docs/GUIDE.md")


def test_rules_file_header_and_known_keys_include_the_section():
    assert "unused_imports" in RULES_TOP_LEVEL_KEYS
    assert "#   unused_imports " in RULES_YAML_HEADER and "(CONFIG.md, section 12)" in RULES_YAML_HEADER


def test_changelog_adds_the_check():
    added = _changelog.subsection("internal 0.1.1", "Added")
    assert "`unused_imports`" in added and "`unused_import`" in added
    entry = next(line for line in added.splitlines() if "`unused_import`" in line)
    assert "`unused_imports.enabled` (default `false`)" in entry and "`enabled: true`" in entry, entry


def test_readme_example_turns_the_check_on():
    text = _read("docs/GUIDE.md")
    assert "unused_imports:\n  enabled: true " in text
    row = next(line for line in _section(text, "## Features").splitlines() if line.startswith("| Unused imports |"))
    assert "`unused_imports.enabled: true`" in row, row


def test_api_doc_gives_the_default():
    assert "`unused_imports.enabled` (default `false`)" in _read("docs/API.md")
