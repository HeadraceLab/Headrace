"""Documentation of container and leaf functions: CONFIG section 4 defines both kinds and documents
size.container_severity with its default, the error table of section 1 covers it, the GUIDE features, rules example
and known limitations describe it, docs/API.md documents the new fields of the scan results and suggestions and the
new functions, and the CHANGELOG lists the change; the quoted messages match the code. The functions table and the
suggestions name the classification in function_kind."""
import re
from pathlib import Path

import _changelog
from headrace.checkers.size import DEFAULT_CONTAINER_SEVERITY, FUNCTION_LIMIT_SUGGESTION, SizeChecker

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ("createArchiveCore", 1, 374, 16, 10)


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _section(text, heading):
    start = text.index(heading)
    end = text.find("\n## ", start + len(heading))
    return text[start:end if end >= 0 else len(text)]


def _size_section():
    return _section(_read("CONFIG.md"), "## 4. Size limits (`size`)")


def _example_message():
    return SizeChecker({"max_function_lines": 50}).check_function_lengths([EXAMPLE])[0].message


def test_example_message_is_the_one_the_check_gives():
    assert _example_message() == "container function 'createArchiveCore' spans 374 lines and defines 16 nested functions"


def test_config_size_table_has_a_container_severity_row_with_its_default():
    rows = {m.group(1): m.group(0) for m in re.finditer(r"^\| `([a-z_]+)` \|.*$", _size_section(), re.M)}
    row = rows.get("container_severity")
    assert row, sorted(rows)
    assert f"| `{DEFAULT_CONTAINER_SEVERITY}` |" in row and "`error` / `warning` / `info`" in row, row


def test_config_size_section_defines_container_and_leaf_functions():
    section = _size_section()
    for phrase in ("**Container and leaf functions**", "`FunctionDef`", "`AsyncFunctionDef`", "lambda",
                   "named function expressions", "class methods", f"`{_example_message()}`",
                   f"`{FUNCTION_LIMIT_SUGGESTION}`", "`warn_function_lines`", "`function_kind`"):
        assert phrase in section, phrase
    assert re.search(r"container_severity: \w+", section), "the YAML example sets container_severity"


def test_config_error_table_covers_container_severity():
    assert "`size.container_severity`" in _section(_read("CONFIG.md"), "### Error handling")


def test_readme_describes_containers_in_features_example_and_limitations():
    text = _read("docs/GUIDE.md")
    features = _section(text, "## Features")
    size_row = next(line for line in features.splitlines() if line.startswith("| Size limits |"))
    assert "`size.container_severity`" in size_row and "container" in size_row
    refactoring_row = next(line for line in features.splitlines() if line.startswith("| Refactoring suggestions |"))
    assert "container" in refactoring_row
    rules = _section(text, "## Rules file")
    assert re.search(r"^  container_severity: info +# ", rules, re.M), rules
    limitations = _section(text, "## Known limitations")
    assert "**Container and leaf functions**" in limitations


def test_api_documents_the_new_fields_and_functions():
    text = _read("docs/API.md")
    for phrase in ('"nested_functions": {"name": 3}', '"function_kind": "container"', "`function_kind`",
                   "`nested_functions`",
                   "`scanner.function_sizes_by_file(project_map)`", "`declared_function_details(",
                   "`size.container_severity`", '("createArchiveCore", 1, 374, 16, 10)'):
        assert phrase in text, phrase


def test_changelog_lists_containers_in_the_current_release():
    added = _changelog.subsection("internal 0.1.1", "Added")
    changed = _changelog.subsection("internal 0.1.1", "Changed")
    assert "`size.container_severity`" in added and f"`{_example_message()}`" in added
    assert "`function_kind`" in added and "`nested_functions`" in added
    assert "nested functions" in changed.split("The cache formats", 1)[1].split("\n", 1)[0]
