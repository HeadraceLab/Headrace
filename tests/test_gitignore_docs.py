"""The documents of the .gitignore support (gitignore design, section 10; test 47 of section 11): the GUIDE
sentences and their numbers equal the constants, the security item with its measured bound, the pre-commit sentence,
the limitations bullet, the rules example, CONFIG sections 9 and 13 (the pattern table verified against the matcher,
the markers rule), the API rows, the CHANGELOG bullet and the note."""
import re
from pathlib import Path

import yaml

import _changelog
from headrace import core, gitignore
from headrace.cli_commands import GITIGNORE_EXEMPTION_HINT, GITIGNORE_OFF_INFO
from headrace.gitignore import GitignoreIndex
from headrace.source_walk import is_configuration_name

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    start = text.index(heading)
    end = text.find("\n## ", start + len(heading))
    return text[start:] if end < 0 else text[start:end]


def _subsection(text: str, heading: str) -> str:
    start = text.index(heading)
    end = text.find("\n### ", start + len(heading))
    return text[start:] if end < 0 else text[start:end]


def _caps_text():
    return (f"32 `.gitignore` files, {gitignore.MAX_PATTERNS} patterns, {gitignore.MAX_WILDCARD_CHARS // 1024} KB of "
            f"wildcard patterns, {gitignore.MAX_SET_TOKENS} `?` and character-set tokens, "
            f"{gitignore.MAX_PATTERN_CHARS} characters per pattern, and {gitignore.MAX_FILE_BYTES // 1024} KB per file")


def test_the_readme_scan_scope_states_the_feature_and_the_caps():
    readme = _read("docs/GUIDE.md")
    assert gitignore.MAX_CHAIN_FILES == 32
    scope = next(line for line in readme.splitlines() if line.startswith("- **Scan scope**"))
    assert "The repository's `.gitignore` files apply as well (`scan: {gitignore: true}`, the default)" in scope
    assert _caps_text() in scope
    assert "are read in every directory the scan enters, whatever `.gitignore` says" in scope
    assert "Names are matched case-sensitively" in scope
    assert "`scan: {gitignore: false}`" in scope and "section 13 of [CONFIG.md](../CONFIG.md)" in scope


def test_the_readme_security_item_states_the_measured_bound():
    readme = _read("docs/GUIDE.md")
    item = next(line for line in readme.splitlines() if line.startswith("5. **Bounded `.gitignore` reading**"))
    assert f"up to {gitignore.MAX_FILE_BYTES // 1024} KB" in item
    assert "without regular expressions" in item and "bounded" in item
    scope = next(line for line in readme.splitlines() if line.startswith("- **Scan scope**"))
    # re-measured after the review of b1799f2 (H1) on every shape of test 26, names of 255 characters included
    assert ("the worst case the caps admit takes about 35 ms per directory entry, for names of up to 255 characters "
            "and paths of up to 4,100 characters (measured on Python 3.10 and 3.12 under macOS, with the margin the "
            "Linux legs of the test matrix add)") in scope
    # the stated bound lies within the bound the tests assert, at the name and path lengths it names
    import test_gitignore_linear
    assert test_gitignore_linear.ADVERSARIAL_SECONDS_PER_ENTRY * 1000 >= 35
    assert 4100 in test_gitignore_linear.test_any_depth_shapes_stay_under_the_stated_bound_on_deep_paths.pytestmark[
        1].args[1]
    assert 4100 in test_gitignore_linear.test_any_depth_shapes_stay_under_the_stated_bound_on_long_names.pytestmark[
        1].args[1]
    assert "a ? piece" in test_gitignore_linear.ADVERSARIAL


def test_the_readme_pre_commit_and_directory_sentences():
    readme = _read("docs/GUIDE.md")
    hooks = _section(readme, "## Git hooks")
    assert "The files it receives from Git are checked whatever `.gitignore` says, as Git applies no pattern to a " \
           "tracked file." in hooks
    paths = _section(readme, "### Paths for `check` and `report`")
    assert "a directory argument that lies inside an ignored path lists every code file below it with " \
           f"\"{core.GITIGNORED_FILE_NOTE}\" in `skipped_checks`" in paths
    assert f"`skipped_checks` holds \"{core.GITIGNORED_FILE_NOTE}\"" in paths


def test_the_readme_limitations_bullet():
    limitations = _section(_read("docs/GUIDE.md"), "## Known limitations")
    bullet = next(line for line in limitations.splitlines() if line.startswith("- **`.gitignore` reading**"))
    for text in ("not Git's index", "`.git/info/exclude`", "`core.excludesFile`", "above the project root",
                 "symlinked `.gitignore` files", "`core.ignorecase`", "an escaped slash (`\\/`)",
                 "a `/` inside a character set match nothing"):
        assert text in bullet, text
    # review of b1799f2, finding L2: the state cache holds STATE_CACHE_SIZE directories
    assert gitignore.STATE_CACHE_SIZE == 256
    assert ("A single-file check (`check` or the pre-write check on one file) recomputes the match state of every "
            "directory on a path more than 256 directories deep, so on a path of thousands of directory levels it "
            "takes seconds; the scan's walk carries the state from each directory to the next and keeps the figure "
            "given under \"Scan scope\".") in bullet


def test_the_readme_rules_example_holds_the_scan_block():
    readme = _read("docs/GUIDE.md")
    example = _section(readme, "## Rules file").split("```yaml\n", 1)[1].split("```", 1)[0]
    assert yaml.safe_load(example)["scan"] == {"gitignore": True}


def test_config_section_13():
    config = _read("CONFIG.md")
    section = _section(config, "## 13. Scan settings (`scan`)")
    assert "`scan`, section 13" in config.split("\n---\n", 1)[0]
    # a scan that is no mapping and a wrong scan.gitignore are refusals since design K1, line A1, as the program does
    assert ("a `scan` that is not a mapping, and another value of `scan.gitignore` or `scan.detect_by_files`, is a "
            "refusal") in " ".join(section.split())
    for message in (GITIGNORE_OFF_INFO, GITIGNORE_EXEMPTION_HINT.strip(), core.GITIGNORED_FILE_NOTE):
        assert message in section, message
    caps = _subsection(section, "### Caps")
    for number in ("| 32 |", f"| {gitignore.MAX_PATTERNS} |", f"| {gitignore.MAX_WILDCARD_CHARS // 1024} KB |",
                   f"| {gitignore.MAX_SET_TOKENS} |", f"| {gitignore.MAX_PATTERN_CHARS} |",
                   f"| {gitignore.MAX_FILE_BYTES // 1024} KB |"):
        assert number in caps, number
    # review of 3544dd3, H1: every range of a set counts toward the token cap
    assert (f"A character set counts one token per range it holds, at least one, and a range wider than "
            f"{gitignore.MAX_EXPANDED_RANGE} code points counts {gitignore.WIDE_RANGE_TOKENS}; a set matches a "
            f"character in constant time.") in caps


def test_config_states_that_the_cpp_inc_files_follow_the_index():
    # review of 3544dd3, L4 (decisions Addendum 5)
    section = _subsection(_section(_read("CONFIG.md"), "## 13. Scan settings (`scan`)"), "### Markers and configuration files")
    assert ("The `.inc` files that C++ includes can name are source fragments, not configuration: an ignored `.inc` "
            "file is left out of the C++ project model, as an ignored header is.") in section


def test_config_pattern_table_agrees_with_the_matcher():
    section = _section(_read("CONFIG.md"), "## 13. Scan settings (`scan`)")
    syntax = _subsection(section, "### Pattern syntax")
    rows = [line for line in syntax.splitlines() if line.startswith("| `") and not line.startswith("| `.gitignore`")]
    assert len(rows) == 8
    for row in rows:
        patterns_cell, ignores_cell, keeps_cell = [cell.strip() for cell in row.strip("|").split("|")]
        text = "".join(item + "\n" for item in re.findall(r"`([^`]+)`", patterns_cell))
        index = GitignoreIndex.from_texts({"": text})
        for path in re.findall(r"`([^`]+)`", ignores_cell):
            assert index.ignores_path(path), (row, path)
        for path in re.findall(r"`([^`]+)`", keeps_cell):
            assert not index.ignores_path(path), (row, path)
    star = GitignoreIndex.from_texts({"": "**\n"})
    assert star.ignores_path("Makefile") and star.ignores_path("build", is_dir=True)


def test_config_markers_rule_names_configuration_names():
    section = _section(_read("CONFIG.md"), "## 13. Scan settings (`scan`)")
    markers = _subsection(section, "### Markers and configuration files")
    names = [name for name in re.findall(r"`([^`]+)`", markers) if name not in (".gitignore", ".headrace/", ".inc")]   # .inc: named as not configuration
    assert len(names) >= 25
    for name in names:
        assert is_configuration_name(name.replace("*", "App", 1)), name


def test_config_section_9_and_10():
    config = _read("CONFIG.md")
    nine = _section(config, "## 9. Python API configuration parameters")
    assert "gitignore=None," in nine and "| `gitignore` | `None` |" in nine
    ten = _section(config, "## 10. Scope and exemptions")
    assert "left out before `scope` and `exemptions` apply (section 13)" in ten


def test_api_rows():
    api = _read("docs/API.md")
    assert ("guard = Headrace(project_path, config_path=None, language=None, gitignore=None, baseline=True, tracked_paths=False,\n"
            "               external_commands=False)") in api
    assert "| `gitignore` | bool, optional |" in api
    assert "- `is_gitignored(file_path) -> bool`:" in api
    assert f"- \"{core.GITIGNORED_FILE_NOTE}\": the repository's `.gitignore` files ignore the file" in api
    assert "A file the repository's `.gitignore` files ignore, source or not, lists only the last sentence" in api
    # review of 3544dd3, L1: the sentence is about resolving the path, not about every file the call reads
    assert ("resolving `file_path` reads nothing but the `.gitignore` files of its ancestors that are real "
            "directories") in api
    assert "the only files it reads are" not in api
    doc = " ".join(core.CoreChecker.check_bytes.__doc__.split())
    assert "resolving file_path reads nothing but the .gitignore files of its ancestors that are real directories" in doc
    assert "manager.get_scan_config()" in api
    assert "## gitignore (`headrace.gitignore`)" in api
    for name in ("MAX_CHAIN_FILES", "MAX_PATTERNS", "MAX_WILDCARD_CHARS", "MAX_SET_TOKENS", "MAX_PATTERN_CHARS",
                 "MAX_FILE_BYTES"):
        assert f"`{name}` ({getattr(gitignore, name)})" in api, name


def test_the_changelog_bullet():
    unreleased = _changelog.section("internal 0.1.2")
    bullet = next(line for line in unreleased.splitlines() if line.startswith("- `.gitignore` support:"))
    assert f"\"{core.GITIGNORED_FILE_NOTE}\"" in bullet and "`scan: {gitignore: false}`" in bullet
    assert "`Headrace.is_gitignored(file_path)`" in bullet


def test_the_note():
    assert core.GITIGNORED_FILE_NOTE == "file ignored by .gitignore"


def test_testing_names_the_clone_variable():
    assert "`HEADRACE_GITIGNORE_CLONES`" in _read("docs/TESTING.md")
