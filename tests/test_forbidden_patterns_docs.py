"""Documentation of forbidden_patterns: CONFIG has its own section with a field table (defaults included) and the error
handling rows, the violation type pattern is listed wherever violation types are listed, and the GUIDE feature table,
docs/API.md and the CHANGELOG describe the option."""
import re
from pathlib import Path

import _changelog

ROOT = Path(__file__).resolve().parent.parent
HEADING = "## 11. Forbidden patterns (`forbidden_patterns`)"


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _section(text, heading):
    start = text.index(heading)
    end = text.find("\n## ", start + len(heading))
    return text[start:end if end >= 0 else len(text)]


def _field_rows(section):
    return {m.group(1): m.group(0) for m in re.finditer(r"^\| `([a-z_]+)` \|.*$", section, re.M)}


def test_config_has_section_11_in_the_numbered_sequence():
    text = _read("CONFIG.md")
    assert HEADING in text
    numbers = [int(n) for n in re.findall(r"^## (\d+)\. ", text, re.M)]
    assert numbers == list(range(1, len(numbers) + 1)) and 11 in numbers, numbers


def test_config_field_table_lists_every_key_with_its_default():
    rows = _field_rows(_section(_read("CONFIG.md"), HEADING))
    assert "`false`" in rows["dangerous_calls"]
    assert "`warning`" in rows["severity"]
    assert "Empty" in rows["custom"]
    for key in ("id", "languages", "regex", "message"):
        assert key in rows, key
    assert "`python`" in rows["languages"] and "`javascript`" in rows["languages"] and "`typescript`" in rows["languages"]


def test_config_section_lists_every_built_in_call_and_gives_an_example():
    section = _section(_read("CONFIG.md"), HEADING)
    for name in ("eval", "exec", "compile", "os.system", "os.popen", "shell=True", "pickle.load", "pickle.loads",
                 "marshal.load", "marshal.loads", "yaml.load", "new Function", "child_process", "execSync",
                 "setTimeout", "setInterval"):
        assert f"`{name}" in section, name
    assert "```yaml\nforbidden_patterns:\n" in section
    assert "`forbidden pattern 'os.system': dangerous call`" in section
    assert '"remove or replace it"' in section


def test_config_error_table_and_file_table_mention_the_section():
    text = _read("CONFIG.md")
    assert "`forbidden_patterns`" in text.split("\n---\n", 1)[0]
    errors = _section(text, "### Error handling")
    assert "`forbidden_patterns`" in errors and "`forbidden_patterns.custom`" in errors


def test_config_violation_type_table_has_pattern():
    section = _section(_read("CONFIG.md"), "## 7. Risk score and passing")
    assert re.search(r"^\| `pattern` \|.*`forbidden_patterns\.severity`", section, re.M), section


def test_readme_feature_table_and_explain_tool_mention_patterns():
    text = _read("docs/GUIDE.md")
    features = _section(text, "## Features")
    assert re.search(r"^\| Forbidden patterns \|.*`forbidden_patterns`", features, re.M)
    row = next(line for line in text.splitlines() if line.startswith("| `explain_violation` |"))
    assert "`pattern`" in row


def test_api_lists_the_pattern_type():
    text = _read("docs/API.md")
    line = next(line for line in text.splitlines() if line.strip().startswith("type: str"))
    assert "pattern" in line.split("#", 1)[1]
    assert '`forbidden patterns (not checked for <language>)`' in text


def test_changelog_records_the_option():
    current = _changelog.section("internal 0.1.1")
    assert "`forbidden_patterns`" in current
