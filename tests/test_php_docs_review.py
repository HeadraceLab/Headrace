"""The statements that the two review rounds of the PHP support added to the documents hold (split out of
tests/test_php_docs.py, which keeps the GUIDE "Supported languages" part)."""
import json
from pathlib import Path

from headrace import Headrace
from headrace.php_symbols import php_symbols

from _php_docs import README, CONFIG, API, CHANGELOG, _section, _write, _unreleased, _layers_section
from test_php_docs import _line


# ---------- Integration of the review round: guard forms, phpcs lines, function lengths ----------

GUARD_FORMS = ("The guard counts in each of the forms the helper idiom is written in: the name as a string literal or as "
               "`__NAMESPACE__ . '\\name'`, each read in the namespace of the `if` statement (a bare literal such as "
               "`'format_money'` names the function of that name in that namespace, as the helper idiom intends it, "
               "while PHP itself looks the string up as a fully qualified name), `!function_exists(...)` as the "
               "whole condition or as one `&&` conjunct of it (`if (\\PHP_VERSION_ID < 80000 && "
               "!function_exists('str_starts_with'))`, the polyfill style), and a braced block, the alternative syntax "
               "`if (...): ... endif;` up to its matching `endif` (as WordPress writes pluggable "
               "functions), or the one statement after the condition.")


def test_config_duplicates_section_gives_the_guard_forms():
    rule = _line(_section(CONFIG, "## 5. Duplicate detection (`duplication`)"), "- PHP: ")
    assert GUARD_FORMS in rule
    assert rule.index("(the helper idiom, which declares a function only when no other file has)") < rule.index(GUARD_FORMS)
    guarded = {
        "<?php\nif (!function_exists('a')) {\n    function a() {}\n}\n": "a",
        "<?php\nnamespace App;\nif (!function_exists(__NAMESPACE__ . '\\b')) {\n    function b() {}\n}\n": "b",
        "<?php\nif (\\PHP_VERSION_ID < 80000 && !function_exists('c')) {\n    function c() {}\n}\n": "c",
        "<?php\nif (!function_exists('d')):\n    function d() {}\nendif;\n": "d",
        "<?php\nif (!function_exists('e'))\n    function e() {}\n": "e",
        # The matching endif: an alternative-syntax if inside the guard ends at its own endif
        "<?php\nif (!function_exists('f')):\n    if ($x):\n    endif;\n    function f() {}\nendif;\n": "f",
    }
    for code, name in guarded.items():
        functions = {function.name: function for function in php_symbols(code).functions}
        assert functions[name].guarded, code


def test_changelog_duplicates_entry_gives_the_guard_forms():
    entry = _line(_unreleased("Added"), "- PHP duplicate detection:")
    assert ("functions guarded by `if (!function_exists(...))` (braced, in the alternative syntax up to its matching "
            "`endif`, or "
            "around one statement, the name a literal or `__NAMESPACE__ . '\\name'`, the call alone or one `&&` "
            "conjunct)") in entry


def test_readme_php_bullet_gives_the_phpcs_line_rule():
    bullet = _line(_section(README, "## What Headrace checks"), "- **PHP**:")
    assert ("a `// phpcs:ignore` comment or `@codingStandardsIgnoreLine` exempts the names on its own line and, when "
            "the comment stands on a line of its own, those on the line directly below it") in bullet
    assert "on an item's line or the line above it" not in bullet
    exempt = [f.name for f in php_symbols("<?php\nclass Good {\n    // phpcs:ignore\n    public function bad_one() {}\n"
                                          "    public function x() {} // phpcs:ignore\n    public function bad_two() {}\n}\n"
                                          ).functions if f.allowed]
    assert exempt == ["bad_one", "x"]


def test_api_declared_function_lengths_names_php():
    assert ("or the Rust functions (as recognized by `rust_symbols.rust_symbols`), or the PHP functions with a body "
            "(as recognized by `php_symbols.php_symbols`), or the C# methods") in API


# ---------- Integration of review round 2: the pre-write index, guard literals, options, masking, section 10 ----------

def test_config_forbidden_packages_state_the_php_disk_index_without_a_scan(tmp_path):
    packages = _section(_layers_section(), "### Forbidden packages")
    own = _line(packages, "The check covers imports that resolve outside the project")
    assert ("in PHP, `Headrace` reads the project's `composer.json` files and `.php` files from disk, so a name is the "
            "project's own by the rules above without a scan") in own
    from headrace.core import CoreChecker
    root = _write(tmp_path, {"composer.json": json.dumps({"autoload": {"psr-4": {"App\\": "src/App/"}}}),
                             "src/App/Util/Http.php": "<?php\nnamespace App\\Util;\n\nclass Http {}\n"})
    checker = CoreChecker(root, "php", {"forbidden_packages": ["App\\Util", "Ext"]}, gitignore=None)
    code = "<?php\nnamespace App\\Core;\n\nuse App\\Util\\Http;\nuse App\\Util\\Missing;\nuse Ext\\Thing;\n"
    found = [v.message for v in checker.check_new_code("src/App/Core/New1.php", code, None).violations
             if v.type == "dependency"]
    assert found == ["no file may import the package 'Ext' (imported as 'Ext\\Thing')"]


def test_config_duplicates_section_reads_a_bare_guard_literal_in_the_namespace_of_the_if():
    rule = _line(_section(CONFIG, "## 5. Duplicate detection (`duplication`)"), "- PHP: ")
    assert ("the name as a string literal or as `__NAMESPACE__ . '\\name'`, each read in the namespace of the `if` "
            "statement (a bare literal such as `'format_money'` names the function of that name in that namespace, "
            "as the helper idiom intends it, while PHP itself looks the string up as a fully qualified name)") in rule
    code = "<?php\nnamespace App\\Support;\nif (!function_exists('format_money')) {\n    function format_money() {}\n}\n"
    assert [(f.name, f.namespace, f.guarded) for f in php_symbols(code).functions] == [
        ("format_money", "App\\Support", True)]


def _dangerous(code):
    from headrace.checkers.patterns import ForbiddenPatternChecker
    return [v.message for v in ForbiddenPatternChecker({"dangerous_calls": True}).check(code, "php")]


def test_config_patterns_section_says_where_the_options_array_counts():
    unserialize = _line(_section(CONFIG, "## 11. Forbidden patterns (`forbidden_patterns`)"), "- `unserialize(...)`")
    assert ("the option counts when `allowed_classes` is a quoted key of the options array that is the second "
            "argument or starts it (`unserialize($data, ['allowed_classes' => false])`, `=> true` included, and "
            "`unserialize($data, ['allowed_classes' => false] + $defaults)`), so `unserialize($data, $options)` with "
            "the options in a variable, `unserialize($data, $prefix + ['allowed_classes' => false])`, and "
            "`unserialize($data['allowed_classes'])` are reported;") in unserialize
    assert _dangerous("<?php\nunserialize($d, ['allowed_classes' => false] + $defaults);\n") == []
    reported = ["forbidden pattern 'unserialize': dangerous call"]
    assert _dangerous("<?php\nunserialize($d, $prefix + ['allowed_classes' => false]);\n") == reported


def test_config_patterns_section_names_every_masked_php_text():
    block = _section(CONFIG, "## 11. Forbidden patterns (`forbidden_patterns`)")
    calls = _line(block, "PHP calls are recognized with regular expressions")
    assert ("with the text outside the PHP tags, comments, and the contents of strings, heredocs, nowdocs, and backtick "
            "strings (the backtick operator itself is reported, see below; the code of an interpolation, `{$...}`, "
            "`${...}`, or a simple `$name`, `$a[0]`, `$a->b`, is read as code), and everything after a "
            "`__halt_compiler();` call masked") in calls
    assert "or a name inside an attribute (`#[Exec('x')]`)" in calls
    custom = _line(block, "Each custom pattern is matched line by line")
    assert ("for PHP, the text outside the PHP tags, comments, the contents of strings, heredocs, nowdocs, and "
            "backtick strings, apart from the code of their interpolations, and everything after a "
            "`__halt_compiler();` call,") in custom  # answer 5 of 2026-12-12
    assert _dangerous("<?php\n$a = `echo eval($x)`;\n") == ["forbidden pattern 'backtick operator': dangerous call"]
    from headrace.checkers.patterns import ForbiddenPatternChecker
    checker = ForbiddenPatternChecker({"custom": [{"id": "z", "regex": "zap"}]})
    assert [v.line for v in checker.check("<?php\n#[A(zap)] function f() {}\n$a = `zap`;\n__halt_compiler();\nzap\n",
                                          "php")] == [2]


def test_readme_gives_the_include_separator_rule_a_sentence_of_its_own():
    item = _line(_section(README, "## Known limitations"), "- **PHP recognition is approximate**:")
    assert ("recorded relative to the file (`./x.php`, `../x.php`). An include path reads a `\\` separator as `/`, "
            "and an include whose path is computed (`require $path;`) is not followed.") in item
    assert "`../x.php`), a `\\` separator" not in item


def test_config_scope_section_states_the_disk_index_of_the_build_files():
    bullet = _line(_section(CONFIG, "## 10."), "- Layers keep their meaning")
    assert ("For Java and Kotlin, Rust, PHP, C#, Swift, and C++, the imports resolve through an index of every source file of the "
            "language family in the project and of its build files on disk (`settings.gradle`, `settings.gradle.kts`, "
            "`build.gradle`, `build.gradle.kts`, and `pom.xml`; `Cargo.toml`; `composer.json`; the `*.csproj`, `*.sln`, "
            "`*.slnx`, and `Directory.Build.props` files; `Package.swift` and `Package@swift-*.swift`), whatever the "
            "scope, and "
            "the index is rebuilt when one of these files is added, removed, or changed, also for single-file checks "
            "without scan results.") in bullet
    assert "(see section 10 of CONFIG.md)" in _line(CHANGELOG, "- Java and Kotlin projects with a `scope`")


def test_changelog_states_the_wildcards_of_exclude_from_classmap():
    entry = _line(_unreleased("Changed"), "- PHP `exclude-from-classmap`:")
    assert "`*` matches within one path segment and `**` across segments" in entry, entry


def test_api_names_the_enum_cases_among_the_php_constants():
    """Review round 1, docs L1: the scan entry's constants hold the enum cases as Enum::Case"""
    from headrace.php_symbols import php_symbols
    api = (Path(__file__).resolve().parents[1] / "docs" / "API.md").read_text(encoding="utf-8")
    assert "and the cases of an enum as `Enum::Case` (kind `case` in `PhpConstant`)" in api
    assert "`PhpConstant` (its `kind` is `const`, `define`, or `case` for an enum case)" in api
    constants = php_symbols("<?php\nenum Suit { case Hearts; const X = 1; }\n").constants
    assert sorted(c.kind for c in constants) == ["case", "const"]


def test_api_names_the_path_repositories_of_the_composer_model(tmp_path):
    # rework R1, review M3: the keys the multi-language milestone added to php_packages
    paragraph = _line(API, "`php_packages` is the Composer model of the scanned `.php` files")
    assert ('a manifest with a `"type": "path"` repository also records their urls as written in '
            "`path_repositories`, and its entry in `packages` the package directories they name in "
            "`path_repositories` (each url relative to the package's directory, a `*` matching within one path "
            "component, one leading outside the project naming none), each only when there is one: a file sees its "
            "own package, the packages enclosing it, and their path-repository packages, transitively") in paragraph
    root = _write(tmp_path, {
        "composer.json": json.dumps({"name": "a/root", "repositories": [{"type": "path", "url": "libs/*"},
                                                                         {"type": "path", "url": "../outside"}]}),
        "libs/one/composer.json": json.dumps({"name": "a/one", "autoload": {"psr-4": {"One\\": "src/"}}}),
        "libs/one/src/A.php": "<?php\nnamespace One;\nclass A {}\n", "x.php": "<?php\n"})
    model = Headrace(str(root), language="php").project_map["php_packages"]
    assert model["manifests"][""]["path_repositories"] == ["libs/*", "../outside"]
    assert model["packages"][""]["path_repositories"] == ["libs/one"]
    assert "path_repositories" not in model["packages"]["libs/one"]
