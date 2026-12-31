"""The documents follow the fixes of the wishlist batch review:

- Go scan scope: inside a Go module only the Go files below a directory whose name starts with _ are left out; the
  GUIDE, CONFIG.md and the CHANGELOG say that the other files there are scanned, and CONFIG.md no longer gives an
  _examples module as a nested Go module that import resolution finds;
- the custom regex probe is described as a heuristic for the common backtracking shapes, with the lines it builds for
  each repeated group, and no document says that custom regexes stay fast on any input;
- minified JavaScript: the GUIDE and the CHANGELOG speak of minified bundles, and say that a generated site that
  keeps plain .js names takes an exemptions entry;
- the CHANGELOG names no number of a scan cache format after 0.1.2, whose entry gives what it shipped;
- report, analyze_architecture and the trend count functions as graph.json has function nodes;
- CONFIG.md describes the inferred layer rules and the JVM subprojects as the code builds them, and docs/API.md gives
  the whole signature of DependencyChecker.forbidden_package.
"""
import inspect
import re
from pathlib import Path

from headrace.checkers.dependency import DependencyChecker

import _changelog

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
UNRELEASED = _changelog.since("internal 0.1.1")


# The opening words of the CHANGELOG entry of the limits of the custom patterns (the entry is named by what it is, not
# by two words another entry may hold too)
LIMITS_ENTRY = "- `forbidden_patterns.custom` regexes are bounded:"


def _line(text, start):
    return next(line for line in text.splitlines() if line.startswith(start))


def test_the_go_scan_scope_drops_only_go_files():
    scope = _line(README, "- **Scan scope**")
    assert ("Inside a Go module (at any depth below a `go.mod`), the Go files below a directory whose name starts with "
            "`_`, such as `_examples`, which the go tool ignores, are left out; the other files there, such as a Python "
            "`_internal` package or a JavaScript `__tests__` directory, are scanned, checked, and found as test files "
            "as usual") in scope
    assert "a directory whose name starts with `_` inside a Go module (at any depth" not in scope
    entry = _line(UNRELEASED, "- Go scan scope:")
    assert "the Go files below a directory whose name starts with `_`" in entry and "`__tests__`" in entry
    assert "are skipped at any depth" not in entry
    assert "the Python and JS/TS files of such a directory, a JavaScript `__tests__` directory included" in CONFIG
    assert "Files in directories whose names start with `_` inside a Go module are not scanned" not in CONFIG


def test_config_no_longer_names_an_examples_module_among_the_nested_go_modules():
    bullet = _line(CONFIG, "   - Go imports name a package directory")
    assert "an `_examples` module" not in bullet
    assert ("A `go.mod` below a directory whose name starts with `_` inside a Go module (such as "
            "`_examples/rest/go.mod`) is not read, since the Go files there are not scanned.") in bullet


def test_the_probe_is_described_as_a_heuristic():
    for text in (README, CONFIG, CHANGELOG):
        assert "stay fast on any input" not in text
    assert "The test is a heuristic that catches the common backtracking shapes" in CONFIG
    assert "for each repeated group, a shortest match of what precedes the group" in CONFIG
    entry = _line(UNRELEASED, LIMITS_ENTRY)
    assert "heuristic that catches the common backtracking shapes, not a guarantee" in entry
    assert "for each repeated group, a shortest match of what precedes it" in entry
    assert "also after a literal prefix" in _line(README, "- **Custom pattern regexes**")


def test_minified_javascript_claims_name_minified_bundles():
    for text in (_line(README, "- **Scan scope**"), _line(UNRELEASED, "- Minified JavaScript:")):
        assert "generated documentation sites" not in text and "bundled libraries" not in text
        assert "minified bundles" in text and "Dokka" in text and "`exemptions` entry" in text


def test_the_changelog_names_no_number_of_a_cache_format_that_is_gone():
    """The key of a cached entry is made from the program's own code (derived), so no release after 0.1.3 gives a number,
    and one entry says what replaced the retired ones; an entry of a released version keeps its own (the Go scan
    entries' of 0.1.2; tests/test_changelog_dated_sections.py)"""
    unreleased = _changelog.since("internal 0.1.3")
    assert not re.search(r"cache formats move to \d", unreleased)
    entry = _line(unreleased, "- A cached scan entry is kept under a key made from Headrace's own code")
    assert "`PARALLEL_CACHE_FORMAT`" in entry and "`SCAN_RECORD_FORMAT`" in entry and "`CONTENT_HASH_VERSION`" in entry


def test_the_changelog_says_the_function_counts_match_graph_json():
    entry = _line(UNRELEASED, "- graph.json export: each function of each file is one function node")
    assert ("`report`, `analyze_architecture` (`function_count`), and the `functions` metric of the size trend count "
            "the same way, one function for each (file, function) pair within each language family") in entry


def test_config_describes_the_inferred_layer_rules_as_built():
    paragraph = _line(CONFIG, "The inferred `layers` come from directory names")
    assert "each layer forbids the layers above it" not in paragraph
    assert ("`services` and `repositories` may not depend on the layers above them, and `presentation` may not skip "
            "the service layer to reach `repositories`") in paragraph


def test_config_names_maven_modules_as_subprojects():
    assert ("its nearest ancestor directory inside the build that holds `build.gradle`, `build.gradle.kts`, or the "
            "`pom.xml` of a module, in a Maven build or a Gradle build, or else the build's root directory") in CONFIG


def test_api_gives_the_whole_forbidden_package_signature():
    parameters = list(inspect.signature(DependencyChecker.forbidden_package).parameters)
    assert parameters == ["self", "importer", "module", "project_map", "own_package"]
    entry = _line(API, "- `DependencyChecker.forbidden_package(")
    assert entry.startswith('- `DependencyChecker.forbidden_package(importer, module, project_map=None, own_package="")`')
    assert "`own_package` is the package a Java or Kotlin importer declares" in entry
