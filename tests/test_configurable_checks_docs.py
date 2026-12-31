"""Documentation of size.severity, duplication.ignore and test_presence.patterns, and of the repository's own .mcp.json:
the reference documents describe each option where its section is described, and the descriptions match the code."""
import json
import re
from pathlib import Path

import yaml

from headrace.checkers.duplication import DuplicationChecker
from headrace.checkers.size import SizeChecker
from headrace.checkers.coverage import PATTERN_PLACEHOLDERS, TestCoverageChecker
from headrace.config import ConfigManager

import _changelog

ROOT = Path(__file__).resolve().parent.parent


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _section(text, heading):
    start = text.index(heading)
    end = text.find("\n## ", start + len(heading))
    return text[start:end if end >= 0 else len(text)]


def _field_rows(section):
    return {m.group(1): m.group(0) for m in re.finditer(r"^\| `([a-z_]+)` \|.*$", section, re.M)}


def test_config_size_section_documents_severity():
    section = _section(_read("CONFIG.md"), "## 4. Size limits (`size`)")
    row = _field_rows(section).get("severity")
    assert row and "`warning`" in row and "`error` / `warning` / `info`" in row, row
    assert "warning-level `size` violation" not in section


def test_config_duplication_section_documents_ignore():
    section = _section(_read("CONFIG.md"), "## 5. Duplicate detection (`duplication`)")
    row = _field_rows(section).get("ignore")
    assert row and "fnmatch" in row and "case-sensitive" in row, row
    assert "register" in section


def test_config_test_coverage_section_documents_patterns():
    section = _section(_read("CONFIG.md"), "## 6. Test-file check (`test_presence`)")
    row = _field_rows(section).get("patterns")
    assert row, section
    for placeholder in PATTERN_PLACEHOLDERS:
        assert "{" + placeholder + "}" in section
    assert '"tests/grade_{stem}_*.py"' in section
    assert "replaces" in section


def test_config_violation_table_names_size_severity():
    assert ("| `size` | Exceeds a size limit | Set by `size.severity`; `info` within the range above the limit "
            "(`within_range: true`, section 4) |") in _read("CONFIG.md")


def test_config_error_table_mentions_the_new_list_rules():
    text = _section(_read("CONFIG.md"), "### Error handling")
    assert "`duplication.ignore`" in text
    assert "`test_presence.patterns`" in text


def _yaml_blocks(text):
    return [yaml.safe_load(block) for block in re.findall(r"```yaml\n(.*?)```", text, re.S)]


def test_config_examples_are_accepted_without_warnings(tmp_path, caplog):
    blocks = [b for b in _yaml_blocks(_read("CONFIG.md")) + _yaml_blocks(_read("docs/GUIDE.md"))
              if isinstance(b, dict) and ({"size", "duplication", "test_presence"} & set(b))]
    used = {key for block in blocks for section in ("size", "duplication", "test_presence")
            for key in (block.get(section) or {})}
    assert {"severity", "ignore", "patterns"} <= used, used
    for block in blocks:
        rules = tmp_path / "rules.yaml"
        rules.write_text(yaml.safe_dump(block), encoding="utf-8")
        with caplog.at_level("WARNING", logger="headrace"):
            config = ConfigManager(tmp_path, config_path=str(rules)).config
        assert not [r for r in caplog.records if r.levelno >= 30], block
        SizeChecker(config.get("size", {}))
        DuplicationChecker("python", config.get("duplication", {}))
        assert TestCoverageChecker(tmp_path, "python", config.get("test_presence", {}), gitignore=None).patterns == \
            (config.get("test_presence") or {}).get("patterns")


def test_readme_features_and_rules_example_mention_the_options():
    text = _read("docs/GUIDE.md")
    features = _section(text, "## Features")
    assert "`duplication.ignore`" in features
    assert "`test_presence.patterns`" in features
    assert "`size.severity`" in features
    rules = _section(text, "## Rules file")
    assert "tests/grade_{stem}_*.py" in rules


def test_readme_says_the_repository_mcp_json_is_for_a_source_checkout():
    section = _section(_read("docs/GUIDE.md"), "## MCP server\n")
    assert "project root" in section and "source checkout" in section
    assert 'install Headrace as in "1. Install"' in section and "`headrace-mcp`" in section   # review R10
    assert "absolute path" in section


def test_repository_mcp_json_description_says_the_same():
    description = json.loads(_read(".mcp.json"))["mcpServers"]["headrace"]["description"]
    assert "source checkout" in description and "project root" in description
    assert "headrace-mcp" in description and "absolute path" in description


def test_repository_mcp_json_description_points_to_the_install_step():
    """A bare `pip install .` is refused by a Python managed by the operating system or Homebrew (E2E P-008); the
    description points to the GUIDE's Install step, as the GUIDE's MCP reference does (review R10; review leftover
    1). Mutant: the description keeps "run pip install ." (the text at ca72096f)"""
    description = json.loads(_read(".mcp.json"))["mcpServers"]["headrace"]["description"]
    assert "pip install ." not in description
    assert ("For everyday use, install Headrace as in '1. Install' under 'Quick start' in the README (pipx, uv tool, "
            "or pip in a virtual environment)") in description
    unreleased = _changelog.since("internal 0.1.1")
    assert ("the MCP server reference and the description of the repository's own `.mcp.json` point to that step for "
            "everyday use") in unreleased


def test_api_doc_mentions_the_new_checker_options():
    text = _read("docs/API.md")
    for key in ("size.severity", "duplication.ignore", "test_presence.patterns"):
        assert f"`{key}`" in text, key


def test_changelog_has_the_part_of_the_internal_0_1_1_above_0_1_0():
    assert _changelog.internal_versions()[-2:] == ["0.1.1", "0.1.0"]
    section = _changelog.section("internal 0.1.1")
    for key in ("size.severity", "duplication.ignore", "test_coverage.patterns"):  # the history (q32)
        assert f"`{key}`" in section, key
