"""The documents describe scope, exemptions and the project root without markers as the code behaves.

- CONFIG.md has a section on scope and exemptions, with a field table and defaults, the warning for an exemption
  without a reason, the notes in skipped_checks, and how exemptions differ from enforcement.ignore_patterns; the
  error-handling table of section 1 lists the new keys;
- docs/API.md lists the two notes among the skipped_checks sentences and the new ConfigManager and Headrace methods;
- the GUIDE rules file example shows both keys, and "Paths for check and report" gives the root without markers: a
  directory argument uses itself as the root, a file argument inside the current directory the current directory, with
  the note on standard error, which rules check prints too;
- the [Unreleased] section of the CHANGELOG records all three.
"""
import re
from pathlib import Path

import _changelog

ROOT = Path(__file__).resolve().parents[1]
NOTE = "note: no project marker found; using the current directory as the project root"


def _read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def _section(text, heading):
    start = text.index(heading)
    following = re.search(r"^#{1,2} ", text[start + len(heading):], re.M)
    return text[start:start + len(heading) + following.start()] if following else text[start:]


def _unreleased():
    return _changelog.section("internal 0.1.1")


def test_config_has_a_scope_and_exemptions_section():
    section = _section(_read("CONFIG.md"), "## 10. Scope and exemptions (`scope`, `exemptions`)")
    for row in ("| `scope` |", "| `exemptions` |", "| `pattern` |", "| `reason` |"):
        assert row in section
    assert '`exemption <pattern> has no reason, skipped`' in section
    assert '"file outside scope"' in section
    assert '`file exempt: <reason>`' in section
    assert "`enforcement.ignore_patterns`" in section


def test_config_error_table_lists_the_new_keys():
    table = _section(_read("CONFIG.md"), "### Error handling")
    assert "`exemptions`" in table
    assert "`scope`" in table


def test_config_intro_names_the_new_keys():
    intro = _read("CONFIG.md").split("\n---\n", 1)[0]
    assert "scope (`scope`)" in intro
    assert "exemptions (`exemptions`)" in intro


def test_ignore_patterns_points_to_the_exemptions():
    section = _section(_read("CONFIG.md"), "### Exempt files (`enforcement.ignore_patterns`)")
    assert "section 10" in section


def test_api_lists_the_notes_and_methods():
    api = _read("docs/API.md")
    check_result = _section(api, "### CheckResult")
    assert '"file outside scope"' in check_result
    assert '`file exempt: <reason>`' in check_result
    config = _section(api, "## Configuration (`headrace.config`)")
    assert "manager.get_scope()" in config
    assert "manager.get_exemptions()" in config
    assert "`in_scope(file_path) -> bool`" in _section(api, "### Checks")


def test_readme_rules_example_shows_scope_and_exemptions():
    example = _section(_read("docs/GUIDE.md"), "## Rules file")
    assert "\nscope:" in example
    assert "\nexemptions:" in example
    assert "reason:" in example


def test_readme_gives_the_root_without_markers():
    paths = _section(_read("docs/GUIDE.md"), "### Paths for `check` and `report`")
    assert f'"{NOTE}"' in paths
    assert "a directory argument uses itself as the root" in paths
    assert "a file argument inside the current directory uses the current directory" in paths
    assert "`rules check`" in paths


def test_changelog_gives_the_root_without_markers():
    unreleased = _unreleased()
    assert "a directory argument is its own project root" in unreleased
    assert "a file argument inside the current directory uses the current directory" in unreleased


def test_changelog_records_the_three_changes():
    unreleased = _unreleased()
    assert "`scope`" in unreleased
    assert "`exemptions`" in unreleased
    assert f'"{NOTE}"' in unreleased
