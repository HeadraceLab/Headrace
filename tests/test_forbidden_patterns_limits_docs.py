"""The documents describe the limits on custom forbidden-pattern regexes the way the code behaves: CONFIG.md section
11, the GUIDE feature table row and "Known limitations", and the CHANGELOG give the regex length cap, the line
length cap, and the load-time probe (its budget, time limit, and the rules check finding)."""
from pathlib import Path

from headrace.checkers import patterns

import _changelog

ROOT = Path(__file__).resolve().parent.parent


def _line(text, start):
    """The line of text that begins with start (an entry named by its opening words)"""
    return next(line for line in text.splitlines() if line.startswith(start))
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
HEADING = "## 11. Forbidden patterns (`forbidden_patterns`)"
REGEX_CAP = f"{patterns.MAX_CUSTOM_REGEX_CHARS:,} characters"
LINE_CAP = f"{patterns.MAX_CUSTOM_LINE_CHARS:,} characters"
BUDGET = f"{patterns.PROBE_BUDGET_SECONDS * 1000:g} ms"
PATTERN_LIMIT = f"{patterns.PROBE_PATTERN_SECONDS:g} seconds"


def _config_section():
    start = CONFIG.index(HEADING)
    return CONFIG[start:CONFIG.index("\n## ", start + len(HEADING))]


def test_config_section_11_gives_the_limits():
    section = _config_section()
    for text in (REGEX_CAP, LINE_CAP, BUDGET, PATTERN_LIMIT, f"{patterns.PROBE_LINE_CHARS} characters",
                 "regex backtracks too much", "headrace rules check", "(a+)+$"):
        assert text in section, text


def test_the_readme_feature_row_and_the_limitation():
    row = next(line for line in README.splitlines() if line.startswith("| Forbidden patterns |"))
    assert "backtrack" in row and REGEX_CAP in row and LINE_CAP in row
    limitations = README[README.index("## Known limitations"):]
    bullet = next(line for line in limitations.splitlines() if line.startswith("- **Custom pattern regexes**"))
    assert BUDGET in bullet and PATTERN_LIMIT in bullet and LINE_CAP in bullet


def test_the_changelog_records_the_limits():
    entry = _line(_changelog.since("internal 0.1.1"), "- `forbidden_patterns.custom` regexes are bounded:")
    assert REGEX_CAP in entry and LINE_CAP in entry and BUDGET in entry and "20 custom patterns" in entry


def test_no_document_says_that_every_nested_repetition_is_skipped():
    """The refusal is of the repetitions one text can be cut in many ways (the designer's reading (a) of 2026-12-17:
    the honest ones are kept), and every document says it with that condition; ^import \\w+(\\.\\w+)*;$ repeats a
    group holding another repetition and is kept"""
    from headrace.repository_regex import admitted_regex
    assert admitted_regex(r"^import \w+(\.\w+)*;$")[0] is not None
    api = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    for name, text in (("docs/GUIDE.md", README), ("CONFIG.md", CONFIG), ("docs/CHANGELOG.md", CHANGELOG),
                       ("docs/API.md", api)):
        start = 0
        while True:
            start = text.find("repeats a group holding another repetition", start)
            if start < 0:
                break
            after = text[start:start + 160]
            assert "many ways" in after or "in the way section 11 describes" in after, (name, after)
            start += 1
