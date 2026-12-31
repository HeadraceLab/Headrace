"""The documents of size.overrides (design A6 ruling 20): CONFIG.md section 4 has the key in its table and a section
of its own whose example the loader reads without a warning, section 1 lists what rules check says about it, the
GUIDE shows an override for a test directory, docs/API.md documents SizeChecker.for_path and the fields, and
explain_violation names the key."""
import logging
import re
from pathlib import Path


from headrace.config import ConfigManager
from headrace.tools.explain_tools import ExplainViolationTool

ROOT = Path(__file__).resolve().parents[1]
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")


def _section(text, heading):
    start = text.index(heading)
    end = re.compile(r"^#{2,3} ", re.M).search(text, start + len(heading))
    return text[start:end.start() if end else len(text)]


def _loaded(tmp_path, caplog, text):
    rules = tmp_path / "rules.yaml"
    rules.write_text(text, encoding="utf-8")
    with caplog.at_level("WARNING", logger="headrace"):
        size = ConfigManager(tmp_path, config_path=str(rules)).get_size_config()
    return size, [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


def test_section_4_has_the_key_and_a_section_of_its_own(tmp_path, caplog):
    assert "| `overrides` | none | Per-path limits:" in _section(CONFIG, "## 4. Size limits")
    section = _section(CONFIG, "### Per-path limits (`size.overrides`)")
    example = re.search(r"```yaml\n(.*?)```", section, re.S).group(1)
    size, messages = _loaded(tmp_path, caplog, example)
    assert messages == []
    assert [entry["pattern"] for entry in size["overrides"]] == ["tests/**", "**/__tests__/**"]
    for phrase in ("first one whose pattern matches", "`override`", "`overrides`", "`size_override`",
                   "`size_overrides`", "set by size.overrides 'tests/**'", "2 size overrides"):
        assert phrase in section, phrase


def test_section_1_lists_what_rules_check_says(tmp_path):
    section = _section(CONFIG, "### Checking the rules file")
    for phrase in ("size.overrides '<pattern>' matches no scanned file",
                   "every file it matches is matched by an earlier override, so it has no effect",
                   "sets no size key (its files keep the limits of `size`, and no later entry applies to them)",
                   "unknown key '<key>' in size.overrides item '<pattern>' of <rules file> has no effect"):
        assert phrase in section, phrase
    assert "`size.overrides` is not a list" in _section(CONFIG, "### Error handling")


def test_the_readme_example_shows_an_override_for_a_test_directory(tmp_path, caplog):
    example = next(block for block in re.findall(r"```yaml\n(.*?)```", README, re.S) if "overrides:" in block)
    size, messages = _loaded(tmp_path, caplog, example)
    assert size["overrides"] == [{"pattern": "tests/**", "max_file_lines": 1000, "max_function_lines": 80}]
    assert [m for m in messages if "size" in m] == []


def test_the_api_documents_for_path_and_the_fields():
    for phrase in ('size.for_path("tests/test_a.py")', "`for_path(rel)`", "`override`", "`size_override`",
                   "`size_overrides`", "limits_of"):
        assert phrase in API, phrase


def test_explain_violation_names_the_key():
    explained = ExplainViolationTool().execute_tool(None, {"violation_type": "size", "message": ""})
    text = str(explained)
    assert "overrides gives the files a glob matches their own limits" in text  # the top-level list (answer 41)
    assert "size.overrides" not in text


def test_the_init_header_names_the_overrides_in_a_row_of_their_own():
    """Ruling 18 (written by the integrator of batch 2), moved by the designer's answer 41: the header `headrace init`
    writes names the per-path list in the row overrides, not in the size row (whose one sentence says where the limits
    are written since design D; the soft thresholds are named in the comment above the families' limits)"""
    from headrace.cli_init import RULES_YAML_HEADER
    from headrace.cli_init_header import ROWS
    lines = RULES_YAML_HEADER.splitlines()
    soft = lines.index("#                  " + ROWS["size"][-1])
    assert "overrides" not in lines[soft + 1] and "overrides" not in " ".join(ROWS["size"])
    row = lines.index("#   overrides      optional: the files a glob matches get their own size limits and naming styles; "
                      "the first")
    assert lines[row + 1] == "#                  matching entry that sets a key of a group applies (CONFIG.md, section 17)"
