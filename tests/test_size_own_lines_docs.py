"""Documentation of the own lines of container functions and of function_kind: CONFIG section 4 and the GUIDE
describe containers held to the function limits by their own lines (with the message the check gives), docs/API.md
documents own_function_lines, own_lines, function_kind and the longer tuples, and the CHANGELOG lists them."""
import re
from pathlib import Path

import _changelog
from headrace.checkers.size import SizeChecker

ROOT = Path(__file__).resolve().parent.parent
OWN_EXAMPLE = ("runReport", 1, 80, 1, 78)


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _section(text, heading):
    start = text.index(heading)
    end = text.find("\n## ", start + len(heading))
    return text[start:end if end >= 0 else len(text)]


def _own_message():
    return SizeChecker({"max_function_lines": 50}).check_function_lengths([OWN_EXAMPLE])[0].message


def _containers_paragraph(text):
    return next(line for line in text.splitlines() if line.startswith("- **Container and leaf functions**"))


def test_own_message_is_the_one_the_check_gives():
    assert _own_message() == ("function 'runReport' has 78 lines of its own (80 lines in all, 1 nested function) "
                              "and exceeds 50 lines")


def test_config_size_section_describes_own_lines():
    section = _section(_read("CONFIG.md"), "## 4. Size limits (`size`)")
    paragraph = _containers_paragraph(section)
    for phrase in (f"`{_own_message()}`", "own lines", "`own_function_lines`", "`own_lines`", "`function_kind`",
                   "decorators"):
        assert phrase in paragraph, phrase
    assert "apply to leaf functions" not in paragraph
    assert "`kind`" not in paragraph
    row = next(line for line in section.splitlines() if line.startswith("| `container_severity` |"))
    assert "in all" in row, row


def test_readme_describes_own_lines():
    text = _read("docs/GUIDE.md")
    size_row = next(line for line in _section(text, "## Features").splitlines() if line.startswith("| Size limits |"))
    assert "own lines" in size_row and "apply to leaf functions" not in size_row
    limitation = _containers_paragraph(_section(text, "## Known limitations"))
    assert "own lines" in limitation and "whatever the size of what it defines" not in limitation
    tool_row = next(line for line in text.splitlines() if line.startswith("| `suggest_refactoring` |"))
    assert "`function_kind`" in tool_row and "`own_lines`" in tool_row


def test_api_documents_own_lines_and_function_kind():
    text = _read("docs/API.md")
    for phrase in ('"own_function_lines": {"name": 2}', '"function_kind": "container"', "`function_kind`",
                   "`own_lines`", "`own_function_lines`", "(path, name, lines, nested functions, own lines)",
                   "(lines, nested functions, own lines)", '[("runReport", 1, 80, 1, 78)]'):
        assert phrase in text, phrase
    assert '"kind": "container"' not in text
    row = next(line for line in text.splitlines() if line.startswith("| `suggest_refactoring() -> List[Dict]` |"))
    assert "`function_kind`" in row and not re.search(r"also carry `kind`", row), row


def test_changelog_lists_own_lines_and_function_kind():
    added = _changelog.subsection("internal 0.1.1", "Added")
    paragraph = next(line for line in added.splitlines() if line.startswith("- Container and leaf functions"))
    for phrase in (f"`{_own_message()}`", "own lines", "`own_function_lines`", "`own_lines`", "`function_kind`"):
        assert phrase in paragraph, phrase
    assert "apply to leaf functions" not in paragraph and "records `kind`" not in paragraph
    changed = _changelog.subsection("internal 0.1.1", "Changed")
    assert "own lines" in changed.split("The cache formats", 1)[1].split("\n", 1)[0]
