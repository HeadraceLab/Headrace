"""The one reader of docs/CHANGELOG.md for the tests (tests/_changelog.py): a section by its version, a subsection by
its heading, an entry by its first words, never by position. A stream that adds a section or a subsection above
another reader's entry (an `### Added` or a `### Fixed` under [Unreleased], a new release heading) leaves what the
reader gets unchanged (queue row changelog-readers-first-subsection)."""
import pytest

import _changelog

DOC = """# Changelog

Intro.

## [Unreleased]

### Changed

- New change one.

## [0.1.3] - 2026-12-08

Summary of 0.1.3.

### Added

- Added in three.
  continued on a second line.
- Second addition of three.

### Changed

- Changed in three.

### Fixed

- Fixed in three.

## [0.1.2] - 2026-11-17

### Added

- Added in two.

#### A group

- Grouped addition of two.

### Deprecated

- Deprecated in two.

## [0.1.1] - 2026-11-03

### Added

- Added in one.
"""

INJECTED = DOC.replace("## [Unreleased]\n\n", "## [Unreleased]\n\n### Added\n\n- Injected addition.\n\n").replace(
    "- New change one.\n", "- New change one.\n\n### Fixed\n\n- Injected fix.\n")


@pytest.fixture
def doc(tmp_path):
    path = tmp_path / "CHANGELOG.md"
    path.write_text(DOC, encoding="utf-8")
    return path


@pytest.fixture
def injected(tmp_path):
    path = tmp_path / "INJECTED.md"
    path.write_text(INJECTED, encoding="utf-8")
    return path


def test_the_default_path_is_the_repository_s_changelog():
    assert _changelog.PATH.parts[-2:] == ("docs", "CHANGELOG.md")
    assert _changelog.text() == _changelog.PATH.read_text(encoding="utf-8")
    assert "Unreleased" in _changelog.versions()


def test_versions_are_the_section_headings_in_order(doc):
    assert _changelog.versions(doc) == ["Unreleased", "0.1.3", "0.1.2", "0.1.1"]


def test_releases_are_the_versions_but_unreleased_newest_first(doc, injected):
    assert _changelog.releases(doc) == ["0.1.3", "0.1.2", "0.1.1"] == _changelog.releases(injected)
    without = doc.parent / "WITHOUT.md"
    without.write_text(DOC.replace("## [Unreleased]\n\n### Changed\n\n- New change one.\n\n", ""), encoding="utf-8")
    assert _changelog.releases(without) == ["0.1.3", "0.1.2", "0.1.1"]


def test_a_section_is_read_by_its_version_up_to_the_next_section(doc):
    three = _changelog.section("0.1.3", path=doc)
    assert three.startswith("## [0.1.3] - 2026-12-08\n") and "Fixed in three." in three
    assert "Added in two." not in three and "New change one." not in three
    assert "Added in one." in _changelog.section("0.1.1", path=doc)
    with pytest.raises(KeyError):
        _changelog.section("9.9.9", path=doc)


def test_a_subsection_is_read_by_its_heading_and_holds_its_groups(doc):
    assert _changelog.subsection("0.1.3", "Changed", path=doc) == "- Changed in three."
    added = _changelog.subsection("0.1.2", "Added", path=doc)
    assert "Added in two." in added and "Grouped addition of two." in added and "Deprecated" not in added
    assert _changelog.subsection("Unreleased", "Fixed", path=doc) == ""


def test_since_joins_the_sections_above_a_release_whole_or_by_subsection(doc):
    whole = _changelog.since("0.1.2", path=doc)
    assert "New change one." in whole and "Fixed in three." in whole and "Added in two." not in whole
    changed = _changelog.since("0.1.2", "Changed", path=doc)
    assert "New change one." in changed and "Changed in three." in changed and "Added in three." not in changed
    with pytest.raises(KeyError):
        _changelog.since("9.9.9", path=doc)


def test_entries_are_the_bullets_whole_and_an_entry_is_found_by_its_first_words(doc):
    assert _changelog.entries(_changelog.subsection("0.1.3", "Added", path=doc)) == [
        "- Added in three.\n  continued on a second line.", "- Second addition of three."]
    assert _changelog.entry("Second addition", path=doc) == "- Second addition of three."
    assert _changelog.entry("Added in", version="0.1.2", path=doc) == "- Added in two."
    assert _changelog.entry("Added in", version="0.1.3", heading="Added", path=doc).startswith("- Added in three.")
    with pytest.raises(LookupError):
        _changelog.entry("Added in", path=doc)  # three entries begin so: not one
    with pytest.raises(LookupError):
        _changelog.entry("Nothing begins so", path=doc)


def test_a_blank_line_ends_an_entry():
    assert _changelog.entries("- One.\n  its second line.\n\n  A paragraph after a blank line.\n- Two.") == [
        "- One.\n  its second line.", "- Two."]


def test_a_heading_and_a_version_are_matched_whole(doc, tmp_path):
    longer = tmp_path / "LONGER.md"
    longer.write_text(DOC.replace("### Changed\n\n- Changed in three.", "### Changed in the API\n\n- Changed in three."),
                      encoding="utf-8")
    assert _changelog.subsection("0.1.3", "Changed", path=longer) == ""
    assert "Changed in three." not in _changelog.since("0.1.2", "Changed", path=longer)
    with pytest.raises(KeyError):
        _changelog.section("0.1", path=doc)
    with pytest.raises(KeyError):
        _changelog.since("0.1", path=doc)


@pytest.mark.parametrize("call", [
    lambda path: _changelog.section("0.1.3", path=path),
    lambda path: _changelog.subsection("0.1.3", "Changed", path=path),
    lambda path: _changelog.since("0.1.2", "Added", path=path).replace("- Injected addition.\n", ""),
    lambda path: _changelog.since("0.1.2", "Changed", path=path),
    lambda path: _changelog.since("0.1.2", "Fixed", path=path).replace("- Injected fix.\n", ""),
    lambda path: _changelog.entry("Second addition", path=path),
])
def test_an_added_or_a_fixed_subsection_under_unreleased_moves_no_reading(doc, injected, call):
    assert call(injected) == call(doc)


def test_a_part_of_an_internal_version_is_read_by_its_own_name(tmp_path):
    """The first public release holds the entries of the versions that were never published, each under a line that names
    the internal version: the release's name gives its own entries alone, "internal <version>" gives such a part, and
    the span above one reaches down to its line; an internal version of the release's own number is told apart"""
    path = tmp_path / "PARTS.md"
    path.write_text(DOC.replace("## [0.1.3] - 2026-12-08", "## [0.1.0] - 2026-12-31")
                    .replace("## [0.1.2] - 2026-11-17", "**Internal version 0.1.2, 2026-11-17** (not published)")
                    .replace("## [0.1.1] - 2026-11-03", "**Internal version 0.1.0, 2026-11-03** (not published)"),
                    encoding="utf-8")
    assert _changelog.versions(path) == ["Unreleased", "0.1.0"] and _changelog.releases(path) == ["0.1.0"]
    assert _changelog.internal_versions(path) == ["0.1.2", "0.1.0"]
    own = _changelog.section("0.1.0", path=path)
    assert "Fixed in three." in own and "Added in two." not in own and "Added in one." not in own
    assert _changelog.subsection("internal 0.1.2", "Deprecated", path=path) == "- Deprecated in two."
    assert "Added in one." in _changelog.section("internal 0.1.0", path=path)
    above = _changelog.since("internal 0.1.0", "Added", path=path)
    assert "Added in three." in above and "Added in two." in above and "Added in one." not in above
    with pytest.raises(KeyError):
        _changelog.section("0.1.2", path=path)
