"""The public documents describe the PHP support the way the code behaves.

- GUIDE.md: the "Supported languages" table gives the PHP extension and project marker (a `composer.json` with an
  `autoload` or `autoload-dev` table comes before the other build files, any other `composer.json` after them, and
  `vendor` alone marks no project), the parsing, family, detection and mixed-projects paragraphs name PHP, the overview,
  the install texts and the MCP paragraph name it; the "Features" rows give the PHP naming defaults, the test name,
  the dangerous calls and the skipped-check sentences; "Known limitations" has the PHP recognition item and names PHP
  in the dependency item, the scan scope names `vendor` and the framework output next to a `composer.json`, and the
  project layout lists the PHP modules;
- CONFIG.md: section 2 (resolution through the Composer autoload tables, `\\` prefixes for `forbidden_packages`),
  section 3 (the PHP defaults column, the magic and test methods, the phpcs suppressions, the generated-file rule),
  section 5 (fully qualified names, the exclusions, no common names, nested packages), section 6 (the test name, the
  test directories, the files that need no test) and section 11 (dangerous calls, the shadowing rule, the widening of
  custom patterns);
- docs/API.md: the PHP scan entry (`namespace`, `constants`, `exported_functions`, `exported_types`, the imports with
  `\\` and the `function:` and `const:` prefixes, the includes), `php_packages`, the checker parameters, the
  `skipped_checks` sentences and the recognizer;
- docs/CHANGELOG.md: the [Unreleased] section has one entry per PHP check, in the shape of the Rust entries, the
  detection-order change and the scan-scope change; docs/TESTING.md and docs/CONTRIBUTING.md name the PHP work.

Each statement is pinned literally, together with the obvious wrong variants it must not turn into, and the code it
describes is run where the code is already there (the foundation of the PHP milestone: detection, scan scope, the
recognizer, the scan entries, naming, the test-file check, generated files, the outside-project note, the template).

The statements about Composer resolution and `forbidden_packages`, function length, duplicate detection and
dangerous calls are pinned against the code as well: the messages, suggestions and skip sentences they quote are run.

This file keeps the GUIDE "Supported languages" part, the CHANGELOG, docs/TESTING.md and docs/CONTRIBUTING.md,
the guard itself, and the helpers that hold an assert; the other parts are in tests/test_php_docs_*.py, and the
shared header is in tests/_php_docs.py.
"""
import re

import pytest

from headrace.checkers.base import is_code_file, language_family
from headrace.checkers.naming import NamingChecker
from headrace.core import GENERATED_FILE_SKIPS
from headrace.languages import EXTENSION_MAP, PHP_SUFFIXES
from headrace.php_symbols import GENERATED_HEADER_LINES, php_symbols
from headrace.rule_ui import RuleUI
from headrace.utils import detect_language

from _php_docs import (ROOT, README, CONFIG, API, CHANGELOG, TESTING, CONTRIBUTING, OUTSIDE_NOTE, INSTALL_NOTE,
                       UNREADABLE_NOTE, COMPOSER, _section, _cells, _write, _unreleased, _readme_languages)


def _line(text, start):
    """The line (a list item, a table row or a paragraph) that starts with the given text"""
    found = [line for line in text.splitlines() if line.startswith(start)]
    assert len(found) == 1, (start, len(found))
    return found[0]


def _feature_row(name):
    return _cells(_line(_section(README, "## Features"), f"| {name} |"))


# ---------- GUIDE: Supported languages ----------

def test_language_row_gives_the_extension_and_the_marker(tmp_path):
    cells = _cells(_line(_readme_languages(), "| PHP |"))
    assert set(re.findall(r"`(\.[a-z]+)`", cells[1])) == EXTENSION_MAP["php"] == set(PHP_SUFFIXES) == {".php"}
    assert re.findall(r"`([^`]+)`", cells[2]) == ["composer.json", "autoload", "autoload-dev"]
    assert "`composer.json` (one with an `autoload` or `autoload-dev` table comes before the other build files)" == cells[2]
    _write(tmp_path / "library", {"composer.json": COMPOSER})
    _write(tmp_path / "tool", {"composer.json": '{"name": "acme/tool"}'})
    _write(tmp_path / "vendor-only", {"vendor/autoload.php": "<?php\n"})
    assert detect_language(tmp_path / "library", gitignore=None) == detect_language(tmp_path / "tool", gitignore=None) == "php"
    assert detect_language(tmp_path / "vendor-only", gitignore=None) != "php"
    assert language_family("php") == "php"


def test_detection_paragraph_gives_the_order_and_the_composer_rule(tmp_path):
    paragraph = next(p for p in _readme_languages().split("\n\n") if p.startswith("Auto-detection"))
    assert ("examines the detection basis for Python, then C# (a `*.csproj` at the project root, or a `*.sln` or `*.slnx` "
            "there that names a `.csproj`), then Swift (a `Package.swift` at the project root, or an `*.xcodeproj` or `*.xcworkspace` directory there with a `.swift` file within three directory levels of the root), "
            "then C++ (a `CMakeLists.txt`, `meson.build`, `vcpkg.json`, `conanfile.txt`, `conanfile.py`, "
            "`compile_commands.json`, or `*.vcxproj` at the project root, or a `*.sln` or `*.slnx` there that names a "
            "`.vcxproj`, with a C++ source within three directory levels of the root), then PHP when the project's `composer.json` holds an `autoload` or "
            "`autoload-dev` table, then R (a `DESCRIPTION` or `_targets.R` file at the "
            "project root with an `.R` or `.r` file within three directory levels of the root), then JavaScript (TypeScript when `tsconfig.json` is also present), then Go, then "
            "Kotlin, then Java, then Rust, then PHP for any other `composer.json`, then R for a `renv.lock` or "
            "`*.Rproj` file at the project root with such an R file, and then C++ for a `Makefile`") in paragraph
    for phrase in ("a project whose `composer.json` holds an `autoload` or `autoload-dev` table is identified as PHP, "
                   "also when a `package.json` (the assets of a Laravel or Symfony application), `go.mod`, a Gradle or "
                   "Maven build file, or `Cargo.toml` sits next to it",
                   "a `composer.json` without one (a tool manifest), one that is not valid JSON, and one larger than "
                   "1 MB mark PHP only when none of the other project marker files is present",
                   "a `vendor` directory alone marks no project",
                   "`kotlin`, `rust`, `php`, `csharp`, `swift`, `cpp`, and `r`"):
        assert phrase in paragraph, phrase
    # Wrong variants: Composer first of all, or always last
    assert "then JavaScript (TypeScript when `tsconfig.json` is also present), then Go, then Kotlin, then Java, and then " \
           "Rust, in that order" not in paragraph
    assert "PHP, then Python" not in paragraph
    cases = (("py", {"pyproject.toml": "\n", "composer.json": COMPOSER}, "python"),
             ("js", {"package.json": "{}\n", "composer.json": COMPOSER}, "php"),
             ("go", {"go.mod": "module m\n", "composer.json": COMPOSER}, "php"),
             ("java", {"pom.xml": "<project/>\n", "composer.json": COMPOSER}, "php"),
             ("rust", {"Cargo.toml": "[package]\nname = \"a\"\n", "composer.json": COMPOSER}, "php"),
             ("tool-js", {"package.json": "{}\n", "composer.json": '{"name": "acme/tool"}'}, "javascript"),
             ("tool-rust", {"Cargo.toml": "[package]\nname = \"a\"\n", "composer.json": '{"name": "a/b"}'}, "rust"),
             ("broken", {"package.json": "{}\n", "composer.json": '{"autoload": '}, "javascript"),
             ("large", {"package.json": "{}\n",
                        "composer.json": '{"autoload": {}, "x": "' + "a" * (1 << 20) + '"}'}, "javascript"))
    for name, files, language in cases:
        assert detect_language(_write(tmp_path / name, files), gitignore=None) == language, name


def test_parsing_and_family_paragraphs_describe_php():
    section = _readme_languages()
    parsing = next(p for p in section.split("\n\n") if p.startswith("Python is always parsed"))
    for phrase in ("PHP is parsed the same way", "the text outside the PHP tags (before the first `<?php`, `<?=`, or `<?`, "
                   "and after each `?>` up to the next open tag)", "heredocs, and backtick strings around their interpolations",  # answer 5 of 2026-12-12
                  
                   "attributes (`#[...]`) are kept", "a file without an open tag is a template and has no symbols",
                   "(see \"PHP recognition is approximate\" under \"Known limitations\")",
                   "tree-sitter provides the function length (lines), the duplicate bodies, and the nesting depth of PHP functions and methods, and the methods per class of their types (off by default)"):
        assert phrase in parsing, phrase
    family = _line(section, "PHP is a language family of its own:")
    for phrase in ("a PHP project scans and checks its `.php` files, `.blade.php` templates included",
                   "each file records its namespace, the first `namespace` declaration it holds",
                   "a `vendor` directory next to a `composer.json`, at any depth",
                   "`var/cache`, `var/log`, `bootstrap/cache`, and `storage/framework` next to a `composer.json`"):
        assert phrase in family, phrase
    symbols = php_symbols("<p>Hello</p>\n<?php\nnamespace App;\nfunction f() {}\n?>\n<p>function g() {}</p>\n")
    assert symbols.namespace == "App" and [f.name for f in symbols.functions] == ["f"]
    assert php_symbols("<p>function template() {}</p>\n").functions == []


def test_mixed_projects_paragraph_covers_php_projects():
    paragraph = _line(README, "A project can hold Python and JavaScript/TypeScript side by side.")
    assert ("in a PHP project, the scan covers the `.php` files too, and its Python and JS/TS files are scanned and "
            "checked as well") in paragraph


def test_readme_names_php_in_the_overview_install_and_mcp_texts():
    assert "It supports Python, JavaScript/TypeScript, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R;" in README
    assert "(Python ast / JS-TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R pattern rules)" in README
    assert "JavaScript/TypeScript, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ function lengths come from a tree-sitter worker" in README
    assert "adds function length (lines), duplicate bodies, and nesting depth for JavaScript, TypeScript, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++, and methods per class (off by default) for JavaScript, TypeScript, Java, Kotlin, PHP, C#, Swift, and C++." in README
    paragraph = _line(README, "Five tools carry the everyday workflow:")
    assert ("its PHP files when PHP is a project language (detected from a `composer.json` with an `autoload` or "
            "`autoload-dev` table when the project root has no Python project marker, no C# project or solution file, "
            "no Swift package manifest or Xcode project, and no C++ build file other than a Make or Bazel file with C++ sources, "
            "from any other `composer.json` when it has none of the other markers, or found the same way in a sub-directory, or set with "
            "`HEADRACE_LANGUAGE=php`)") in paragraph
    assert ("(detected from `go.mod` or `go.work` when the project root has no Python project marker, no C# project or "
            "solution file, no Swift package manifest or Xcode project, no C++ build file other than a Make or Bazel file with "
            "C++ sources, no `composer.json` with autoloading, and no "
            "`package.json`") in paragraph
    assert "when the project root has no Python project marker and no `package.json`" not in paragraph


def test_conventions_bullet_for_php():
    bullet = _line(_section(README, "## What Headrace checks"), "- **PHP**:")
    for phrase in ("from the line of their name to the closing brace", "attributes and docblocks excluded",
                   "every PHP function is a leaf", "a closure or an arrow function counts toward the function that holds it",
                   "`skipped_checks`", "`<Stem>Test.php` in a test directory or next to the source",
                   "`// phpcs:ignore`", "`// phpcs:disable` ... `// phpcs:enable`", "`@codingStandardsIgnoreLine`",
                   "`// phpcs:ignoreFile`", "`@generated`, `DO NOT EDIT`, or `auto-generated`",
                   f"first {GENERATED_HEADER_LINES} lines", "skips naming, file length, function length and the test-file check"):
        assert phrase in bullet, phrase
    assert GENERATED_HEADER_LINES == 20 and len(GENERATED_FILE_SKIPS) == 4


# ---------- docs/CHANGELOG.md ----------

ADDED_ENTRIES = ("- PHP support:", "- PHP naming rules:", "- PHP test-file check:", "- Generated PHP files:",
                 "- PHP layer dependencies and import resolution:", "- PHP function length:",
                 "- PHP duplicate detection:", "- PHP forbidden patterns:", "- PHP files in other projects:",
                 "- PHP modules:")
CHANGED_ENTRIES = ("- PHP scan entries", "- PHP imports keep `\\`", "- The `php_standard` template",
                   "- Detection of PHP projects:", "- PHP vendor and framework output in every project:")


def test_changelog_records_the_jvm_build_files_of_the_disk_index():
    entry = _line(_unreleased("Changed"), "- Java and Kotlin projects with a `scope`")
    assert ("- Java and Kotlin projects with a `scope`, and single-file checks without scan results, now rebuild the "
            "package index when a `settings.gradle`, `settings.gradle.kts`, `build.gradle`, `build.gradle.kts`, or "
            "`pom.xml` is added, removed, or changed, as `Cargo.toml` and `composer.json` are watched, so the imports "
            "of the checked files resolve against the builds on disk") in entry


@pytest.mark.parametrize("start", ADDED_ENTRIES)
def test_changelog_adds_one_entry_per_php_check(start):
    _line(_unreleased("Added"), start)


@pytest.mark.parametrize("start", CHANGED_ENTRIES)
def test_changelog_records_the_changed_php_behaviour(start):
    _line(_unreleased("Changed"), start)


def _the_duplicates_and_patterns_entries_quote_the_php_sentences(added):
    duplicates = _line(added, "- PHP duplicate detection:")
    for phrase in ("by fully qualified name", "`if (!function_exists(...))`", "`skip_common_names` skips no PHP name",
                   "the nested Composer packages of one repository are compared with each other",
                   "test files (the files in the `autoload-dev` paths of the Composer packages included)",
                   "`duplication.ignore` applies to both sides, without regard to case"):
        assert phrase in duplicates, phrase
    patterns = _line(added, "- PHP forbidden patterns:")
    assert "`forbidden pattern 'eval': dangerous call`" in patterns
    assert "A custom pattern without `languages` now applies to the `.php` files of a PHP project as well" in patterns
    assert "and `languages` accepts `php`" in patterns
    for phrase in ("`unserialize` without an `allowed_classes` key in the options array of its second argument",
                   "an instantiation (`new \\System(`), a name inside an attribute (`#[Exec('x')]`)",
                   "a function the file binds with `use function` from another namespace",
                   "an import of the global function itself (`use function exec;`) shadows nothing, and its alias "
                   "(`use function exec as run;`) is reported as the global function",
                   "the data after `__halt_compiler();` is no code"):
        assert phrase in patterns, phrase


def _the_resolution_and_modules_entries_quote_the_php_sentences(added):
    resolution = _line(added, "- PHP layer dependencies and import resolution:")
    for phrase in ("`psr-4`, `psr-0`, `classmap`, `files`, and `exclude-from-classmap`", "on `\\` segments",
                   "`autoload-dev`", "the classmap leaves out the files on or below the paths of `exclude-from-classmap`",
                   "unresolved", "`check_dependency`",
                   "in the order Composer's class loader tries them: the classmap and the classes of the `files` "
                   "tables, then the `psr-4` prefixes longest first (the empty prefix last among them), then the "
                   "`psr-0` prefixes longest first",
                   "which must be scanned and, when it declares a namespace, declare its namespace and type",
                   "when it is the project's own, that is, when a scanned file declares its namespace or a namespace "
                   "below it, or a prefix that matches it on a segment boundary maps it into a directory that holds "
                   "scanned `.php` files",
                   "also one under a prefix of the project such as `Composer\\Pcre` under `Composer\\`",
                   "An include with a literal path links to the file of exactly that path relative to the file",
                   "one leading `\\` of an entry is dropped",
                   "the warning about dropped entries shows each one as written"):
        assert phrase in resolution, phrase
    assert "the longest `psr-4` or `psr-0` prefix maps" not in resolution
    assert "Includes with a literal path link as `./` and `../` paths do" not in resolution
    modules = _line(added, "- PHP modules:")
    for phrase in ("`headrace.php_symbols`", "`headrace.php_packages`", "`headrace.languages.PHP_SUFFIXES`",
                   "`checkers.base.is_generated(code, \"php\")`", "scan results of every project carry `php_packages`",
                   "`ResolutionContext.php_packages`", "`PhpPackageIndex`", "`source_walk.PHP_OUTPUT_DIRS`"):
        assert phrase in modules, phrase


def test_changelog_entries_quote_the_php_sentences():
    added = _unreleased("Added")
    support = _line(added, "- PHP support:")
    for phrase in ("PHP joins Python, JavaScript/TypeScript, Go, Java, Kotlin, and Rust, as a language family of its own",
                   "a `composer.json` with an `autoload` or `autoload-dev` table", "`--language php` (whose help now "
                   "lists it)", "`HEADRACE_LANGUAGE=php`", "`.php` files (`.blade.php` templates included)",
                   "a `vendor` directory alone marks no project", "(for example `{\"php\": 52}`)"):
        assert phrase in support, phrase
    naming = _line(added, "- PHP naming rules:")
    for phrase in ("PSR-1 and PSR-12", "methods in `camelCase`", "reported as `class name '...'`, `function name '...'`, "
                   "`constant name '...'`, and `file name '...'`", "`// phpcs:ignore`", "`@codingStandardsIgnoreLine`",
                   "Magic methods", "test methods",
                   "on an item's line, or in a comment on a line of its own directly above the item",
                   "enum cases: the PHP enum cases entry below"):
        assert phrase in naming, phrase
    tests = _line(added, "- PHP test-file check:")
    for phrase in ("`<Stem>Test.php`", "`tests`, `test`, `Tests`, `Test`, `spec`, or `__tests__` at any depth",
                   "`*Test.php` or `*.test.php`", "`bootstrap.php`", "`database/migrations`",
                   "the suggestion names `tests/<Stem>Test.php`"):
        assert phrase in tests, phrase
    generated = _line(added, "- Generated PHP files:")
    for note in GENERATED_FILE_SKIPS:  # the entry of 0.1.2: file length joined the notes later ([Unreleased], Changed)
        assert f'"{note}"' in generated or note.startswith("file length"), note
    assert "`@generated`, `DO NOT EDIT`, or `auto-generated` (in any case) in a comment within its first 20 lines" in generated
    assert f'`{OUTSIDE_NOTE}`' in _line(added, "- PHP files in other projects:")
    length = _line(added, "- PHP function length:")
    assert "`tree-sitter-php`" in length and f'"{UNREADABLE_NOTE}"' in length and f'`{INSTALL_NOTE}`' in length
    _the_duplicates_and_patterns_entries_quote_the_php_sentences(added)
    _the_resolution_and_modules_entries_quote_the_php_sentences(added)


def test_changelog_changed_entries_give_the_php_rules():
    changed = _unreleased("Changed")
    entries = _line(changed, "- PHP scan entries")
    for field in ("namespace", "constants", "exported_types", "exported_functions", "generated", "top_level_functions"):
        assert f"`{field}`" in entries, field
    assert "The scan cache formats moved on, so the first scan after the upgrade parses every file again." in entries
    assert "cache formats move to" not in entries
    imports = _line(changed, "- PHP imports keep `\\`")
    for phrase in ("`App\\Models\\User`", "where it was recorded with `/`", "`function:`", "`const:`", "`./x.php`"):
        assert phrase in imports, phrase
    template = _line(changed, "- The `php_standard` template")
    assert '"PHP standard - follows PSR-1 and PSR-12"' in template and "reads the PHP naming defaults" in template
    assert RuleUI(".").get_template_config("php_standard")["naming"] == NamingChecker.default_naming("php")
    detection = _line(changed, "- Detection of PHP projects:")
    for phrase in ("now comes before `package.json`, `go.mod`, the Gradle and Maven files, and `Cargo.toml`",
                   "a Laravel or Symfony application, which ships a `package.json` for its assets, is detected as PHP "
                   "where it was detected as JavaScript", "any other `composer.json` stays last"):
        assert phrase in detection, phrase
    scope = _line(changed, "- PHP vendor and framework output in every project:")
    for phrase in ("scans of a project of any language now also skip a `vendor` directory next to a `composer.json` "
                   "below the project root", "`var/cache`, `var/log`, `bootstrap/cache`, and `storage/framework` next to a "
                   "`composer.json`", "unless the directory holds a `composer.json` of its own"):
        assert phrase in scope, phrase


# ---------- docs/TESTING.md and docs/CONTRIBUTING.md ----------

def test_testing_names_php_function_lengths_and_timing_tests():
    group = _line(TESTING, "- **tree-sitter (")
    assert "(JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ function lengths," in group
    paragraph = _line(TESTING, "The timing tests (")
    assert ("The PHP timing tests follow the Rust ones: `tests/test_php_symbols.py::test_recognizer_is_linear` takes "
            "the fastest of 5 runs and compares 64K with 256K at a ratio of at most 8 (with the baseline counted as "
            "at least 100 milliseconds), and `test_generated_check_is_linear` in the same file compares 16,384 "
            "repetitions of a line with 65,536 on the same terms; "
            "`tests/test_php_masking.py::test_php_masking_is_linear` takes the fastest of 5 runs and compares 64K "
            "with 256K on the same terms; and `tests/test_php_packages.py::test_the_package_model_and_resolution_take"
            "_linear_time_in_the_number_of_files` takes the fastest of 5 runs, compares 3,000 files with 750 on the "
            "same terms, and bounds 3,000 files at 2 seconds; none of them has another absolute bound.") in paragraph
    for wrong in ("median of 3", "bounds 512 KB", "at least 20 milliseconds), and `test_generated"):
        assert wrong not in paragraph[paragraph.index("The PHP timing tests"):], wrong
    symbols = (ROOT / "tests" / "test_php_symbols.py").read_text(encoding="utf-8")
    assert "from _timing import" in symbols and "_median" not in symbols
    assert symbols.count("large < 8 * max(small, 0.1)") == 2 and "make(1 << 19)" not in symbols
    assert '"<?php\\n" + unit * (1 << 14)' in symbols and '"<?php\\n" + unit * (1 << 16)' in symbols
    masking = (ROOT / "tests" / "test_php_masking.py").read_text(encoding="utf-8")
    assert "from _timing import" in masking and "large < 8 * max(small, 0.1)" in masking
    packages = (ROOT / "tests" / "test_php_packages.py").read_text(encoding="utf-8")
    assert "best < 8 * max(small, 0.1)" in packages and "_best_time(750)" in packages and "_best_time(3000)" in packages
    assert "LARGE[kind](1 << 16)" in masking and "LARGE[kind](1 << 18)" in masking


def test_contributing_names_the_php_modules():
    section = _section(CONTRIBUTING, "## Adding or changing language support")
    for phrase in ("`PHP_SUFFIXES`", "`php_symbols.py`", "`php_packages.py`", "`PHP_OUTPUT_DIRS`",
                   "`rust_symbols.py`, `php_symbols.py`, `csharp_symbols.py`, and `swift_symbols.py` only `source_masking.py`",
                   "as `jvm_symbols.py`, `rust_symbols.py`, `php_symbols.py`, `csharp_symbols.py`, and `swift_symbols.py` do",
                   "as Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ files get theirs",
                   "`vendor` next to a `go.mod`, a `Cargo.toml`, or a `composer.json`",
                   "the framework output next to a `composer.json`",
                   "the Composer packages in `php_packages.py`", "`go_standard`, `jvm_standard`, `rust_standard`, "
                   "`php_standard`"):
        assert phrase in section, phrase
    assert not is_code_file("composer.json", "php") and is_code_file("src/User.php", "php")


# ---------- the guard itself ----------

@pytest.mark.parametrize("wrong", [
    "PHP is detected from `vendor`", "`.phtml`", "free functions in `camelCase`", "PSR-2",
])
def test_wrong_variants_are_absent(wrong):
    """Statements the PHP support does not make: vendor/ alone is no marker, .phtml is no PHP source extension here,
    free functions are not checked, and the style guides are PSR-1 and PSR-12"""
    for text in (README, CONFIG, API, CHANGELOG):
        assert wrong not in text, wrong
