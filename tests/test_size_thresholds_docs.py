"""Documentation of the size soft thresholds (warn_file_lines, warn_function_lines), the per-kind size.severity
mapping, and the thresholds that check results report: each is described where its section is, and the documented
defaults, keys and output match the code."""
import re
from pathlib import Path

import _changelog
from headrace.checkers.size import SIZE_KINDS, SizeChecker
from headrace.config import BUILT_IN_RULES, ConfigManager
from headrace.core import CheckResult

ROOT = Path(__file__).resolve().parent.parent
SOFT_KEYS = ("warn_file_lines", "warn_function_lines")
THRESHOLD_KEYS = ("max_file_lines", "max_function_lines", "max_class_methods", "warn_file_lines",
                  "warn_function_lines", "source")


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _section(text, heading):
    start = text.index(heading)
    end = text.find("\n## ", start + len(heading))
    return text[start:end if end >= 0 else len(text)]


def _field_rows(section):
    return {m.group(1): m.group(0) for m in re.finditer(r"^\| `([a-z_]+)` \|.*$", section, re.M)}


def _size_section():
    return _section(_read("CONFIG.md"), "## 4. Size limits (`size`)")


def test_config_size_table_has_a_row_per_soft_threshold_with_no_default():
    rows = _field_rows(_size_section())
    for key, limit in zip(SOFT_KEYS, ("max_file_lines", "max_function_lines")):
        row = rows.get(key)
        assert row, key
        assert "| none |" in row and f"`{limit}`" in row and "`info`" in row, row
    assert "warn_class_methods" not in _size_section()


def test_config_size_section_gives_the_soft_threshold_message():
    checker = SizeChecker({"max_file_lines": 500, "warn_file_lines": 400})
    message = checker.check_file_lines("x\n" * 430, "a.py")[0].message
    assert message == "file exceeds 400 lines (430 lines); the limit is 500"
    # Shown as inline code: the quote check of test_doc_quotes_match_source cannot match words that count_noun adds
    assert f"`{message}`" in _size_section()


def test_config_size_severity_row_documents_the_mapping():
    row = _field_rows(_size_section())["severity"]
    for kind in SIZE_KINDS:
        assert f"`{kind}`" in row, row
    assert "`warning`" in row and "`error` / `warning` / `info`" in row


def test_config_size_section_has_an_example_with_soft_thresholds_and_a_severity_mapping():
    section = _size_section()
    assert "warn_file_lines: 400" in section and "warn_function_lines: 40" in section
    assert re.search(r"severity:[^\n]*\n\s+file: ", section), section


def test_config_error_table_covers_soft_thresholds_and_severity_kinds():
    text = _section(_read("CONFIG.md"), "### Error handling")
    assert "`size.warn_file_lines`" in text and "`size.warn_function_lines`" in text
    assert "`size.severity`" in text


def test_config_size_section_describes_the_reported_thresholds():
    section = _size_section()
    assert "`thresholds`" in section
    assert f'"{BUILT_IN_RULES}"' in section
    from _size_limits import CLASS, FILE, FUNCTION, limit  # Python's built-in limits (design A)
    assert (f"`Thresholds: file {limit('python', FILE)} lines, function {limit('python', FUNCTION)} lines, class "
            f"{limit('python', CLASS)} methods, range 10 % (built-in defaults)` for a Python file") in section


def test_readme_features_rules_example_and_outputs_mention_the_options():
    text = _read("docs/GUIDE.md")
    features = _section(text, "## Features")
    assert "`size.warn_file_lines`" in features and "`size.warn_function_lines`" in features
    rules = _section(text, "## Rules file")
    assert "warn_file_lines:" in rules and "warn_function_lines:" in rules
    paths = _section(text, "### Paths for `check` and `report`")
    assert "Thresholds: " in paths and "`thresholds`" in paths
    tools = _section(text, "### Tool list")
    assert "`thresholds`" in tools


def test_api_doc_lists_the_thresholds_field_and_its_keys():
    text = _read("docs/API.md")
    block = _section(text, "### CheckResult")
    assert "thresholds: Dict[str, Any] = field(default_factory=dict)" in block
    for key in THRESHOLD_KEYS:
        assert f"`{key}`" in block, key
    assert "thresholds" in CheckResult.__dataclass_fields__
    assert "`thresholds`" in _section(text, "### Attributes")
    assert "manager.rules_source" in _section(text, "## Configuration (`headrace.config`)")
    assert "size.thresholds()" in _section(text, "## Checkers")
    assert hasattr(ConfigManager, "rules_source") and hasattr(SizeChecker, "thresholds")


def test_changelog_unreleased_lists_the_new_options():
    """size.severity itself is new since 0.1.0, so its mapping form joins its Added entry; the text output of check,
    which 0.1.0 already had, gains its closing line under Changed"""
    added = _changelog.subsection("internal 0.1.1", "Added")
    for key in ("size.warn_file_lines", "size.warn_function_lines", "thresholds"):
        assert f"`{key}`" in added, key
    severity_entry = next(line for line in added.splitlines() if line.startswith("- `size.severity`"))
    # the kinds of 0.1.1 (nesting joined with size.max_nesting, under [Unreleased])
    assert "mapping" in severity_entry and all(f"`{kind}`" in severity_entry for kind in SIZE_KINDS[:3])
    changed = _changelog.subsection("internal 0.1.1", "Changed")
    assert "`Thresholds: " in changed
