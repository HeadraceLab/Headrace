"""CONFIG.md sections 2 and 3 (layers and import resolution, forbidden packages, naming and generated files) describe
the PHP support the way the code behaves (split out of tests/test_php_docs.py, which keeps the GUIDE "Supported
languages" part)."""
import json

from headrace import Headrace
from headrace.checkers.naming import NamingChecker
from headrace.core import GENERATED_FILE_SKIPS
from headrace.php_symbols import GENERATED_HEADER_LINES, is_generated_php, php_symbols
from headrace.rule_ui import RuleUI

from _php_docs import CONFIG, _section, _cells, _write, _unreleased, _layers_section
from test_php_docs import _line


# ---------- CONFIG.md section 2 ----------

PHP_TARGET_PHRASES = (
                   "a class, interface, trait, or enum, a function (`use function`), or a constant (`use const`)",
                   "the Composer autoload tables of the project's `composer.json` files",
                   "the project root's and those of nested packages (a monorepo, or `path` repositories), found on the "
                   "way from each scanned `.php` file up to the project root",
                   "`vendor` is never read", "each directory of a table is relative to its `composer.json`",
                   "the autoload tables are tried as Composer's class loader tries them: the classmap, then the `psr-4` "
                   "prefixes longest first, then the `psr-0` prefixes, and the first file that exists and declares the "
                   "name wins",
                   "The classmap holds the fully qualified types that the scanned files of the `classmap` entries "
                   "(directories and files) and of the `files` tables declare, leaving out the files of the `classmap` "
                   "entries on or below a path of an `exclude-from-classmap` list (in either section, a path "
                   "relative to its `composer.json`, with or without a leading `/`, where `*` matches within one path "
                   "segment and `**` across segments, as Composer reads them; a path without wildcards is a path "
                   "prefix)",
                   "the `psr-4` prefixes of all the packages come first, the longest first and the empty prefix (`\"\": "
                   "\"src/\"`, the PSR-4 fallback) last among them, then the `psr-0` prefixes, the longest first; "
                   "prefixes of one standard and length are tried in package order and then as written",
                   "A name that reaches no file is the project's own when a scanned file declares its namespace `A\\B` "
                   "or a namespace below it (for a single-segment name `A`, the namespace `A` or one below it), or when "
                   "a prefix of the project's autoload tables that matches the name on a `\\` boundary (for a `psr-0` "
                   "prefix also on a `_` one) maps it into a directory that holds a scanned `.php` file",
                   "For a file that is not a test file, both rules count only the scanned files outside the "
                   "`autoload-dev` paths and only the prefixes of the `autoload` tables, so a name that only the "
                   "`autoload-dev` paths cover (through a prefix, a `classmap` path, or a `files` entry) is the "
                   "project's own for test files only.",
                   "with the prefix `Composer\\` on `src/Composer/`, `Composer\\Pcre\\Preg` is external while no "
                   "scanned file declares `Composer\\Pcre` or a namespace below it and `src/Composer/Pcre/` holds no "
                   "scanned file",
                   "A `psr-4` prefix maps the rest of the name to a file below its directory",
                   "`App\\Models\\User` to `src/Models/User.php`",
                   "a `psr-0` prefix maps the whole name below its directory (`src/App/Models/User.php`), with `_` in the "
                   "class name read as `\\`",
                   "The empty prefix resolves the files below its directory as any prefix does and maps no other name "
                   "into the project, so there a name is the project's own only when a scanned file declares its "
                   "namespace or a namespace below it.",
                   "a path is an `autoload-dev` one when the nearest path of the tables that holds it (the file itself, "
                   "or the closest directory above it) comes from an `autoload-dev` table only, so a directory that both "
                   "tables name is an `autoload` one",
                   "The file must be scanned and, when it declares a namespace, declare the namespace `A\\B` and a type "
                   "`C`, so that a stale path does not link to an unrelated file",
                   "A `use function` or `use const` import points to the scanned file of its namespace that declares that "
                   "free function or namespace-level constant",
                   "the files of the `files` tables are among them",
                   "it points to no file and belongs to no layer, so it gives no edge either",
                   "Every other name is external: a package of `vendor`, also one whose namespace lies below a prefix of "
                   "the project",
                   "or a global class such as `Exception` or `DateTimeImmutable`",
                   "A file that is not a test file never resolves into the `autoload-dev` directories, and a test file "
                   "sees both tables",
                   "A nested package is a package of its own, and the prefixes of all the packages of the project are "
                   "used together, whichever package the importing file belongs to",
                   "resolves to the file of exactly that path relative to the file, as PHP loads it: no extension is "
                   "added and no index file is tried",
                   "A type used without a `use` (one of the same namespace, or a fully qualified name written in the code) "
                   "is not a dependency")


def test_config_layers_section_covers_php():
    block = _layers_section()
    assert "The layer dependency check applies to Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R files." in block
    target = _line(_section(block, "### Determining the target layer"), "   - PHP `use` imports name")
    for phrase in PHP_TARGET_PHRASES:
        assert phrase in target, phrase
    assert ("and a `use function` or `use const` import with its `function:` or `const:` prefix, as in "
            "`(function:App\\services\\send)`") in block
    assert "which the message shows with its prefix: `imported as 'function:GuzzleHttp\\json_encode'`" in block
    # Wrong variants: the first prefix wins, vendor is read, a stale path still links, the main-only view holds for one
    # clause only
    for wrong in ("autoload-dev ones included", "for a file that is not a test file, a file outside the "
                  "`autoload-dev` paths)", "the first `psr-4` prefix", "the shortest `psr-4` prefix", "`vendor` is read",
                  "as Composer tries them", "resolves as a `./` or `../` path does", "marks no name as the project's own",
                  "first segments match a prefix"):
        assert wrong not in target, wrong
    external = _line(block, "3. In Python, imports whose top-level name")
    assert ("In PHP, a name that is not the project's own (a package of `vendor`, also one under a prefix of the "
            "project, or a global class such as `Exception`; see above) is external and belongs to no layer.") in external
    assert ("the fifth from a Rust file, the sixth from a PHP file," in block)
    assert ("\ndependency from the 'views' layer on the 'repositories' layer is forbidden "
            "(App\\Repositories\\UserRepository)\n") in block


def test_config_forbidden_packages_cover_php():
    packages = _section(_layers_section(), "### Forbidden packages")
    assert "applies to every Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R file" in packages
    entry = _line(packages, "- PHP: ")
    for phrase in ("the entry is a namespace or a prefix of one, matched on `\\` segments",
                   "`Illuminate\\Support` matches `use Illuminate\\Support\\Str` and "
                   "`use Illuminate\\Support\\Facades\\{DB, Log}`, and leaves `Illuminate\\SupportX` to other entries",
                   "`Symfony` matches every Symfony component",
                   "a `use function` or `use const` import is matched on its path",
                   "one leading `\\` of an entry is dropped (`\\Illuminate\\Support` is read as "
                   "`Illuminate\\Support`)",
                   "Only external imports are matched: a name that is the project's own by the rules of \"Determining "
                   "the target layer\" above (a scanned file declares its namespace or a namespace below it, or a "
                   "prefix maps it into a directory that holds scanned `.php` files) is not, while a package of "
                   "`vendor`, also one under a prefix of the project (`Composer\\Pcre` under `Composer\\`), and a "
                   "global class such as `Exception` are external"):
        assert phrase in entry, phrase
    own = _line(packages, "The check covers imports that resolve outside the project")
    assert ("in PHP, a name counts as the project's own when it resolves to a project file, when a scanned file of "
            "the project declares its namespace or a namespace below it, or when a `psr-4` or `psr-0` prefix of the "
            "project's autoload tables that matches it on a segment boundary maps it into a directory that holds "
            "scanned `.php` files, and every other name, the packages of `vendor` (those under a prefix of the "
            "project included) and the global classes, is checked") in own
    assert "when its first segments match a `psr-4` or `psr-0` prefix" not in own
    assert "matched on `::` segments" not in entry and "matched on `.` segments" not in entry
    for line in ("layer 'views' must not import the package 'Illuminate\\Support' (imported as 'Illuminate\\Support\\Str')",
                 "no file may import the package 'Symfony' (imported as 'Symfony\\Component\\Process\\Process')"):
        assert f"\n{line}\n" in packages, line
    assert ("the fifth and the sixth come from a PHP file, whose `use Illuminate\\Support\\Str;` the `views` layer "
            "forbids and whose `use Symfony\\Component\\Process\\Process;` the top-level `Symfony` entry forbids") in packages


def test_config_layer_and_package_messages_are_real(tmp_path):
    """The two PHP lines of the forbidden-packages example and the dependency message, as the checker writes them"""
    block = _section(CONFIG, "### Forbidden packages")
    examples = [line for line in block.splitlines()
                if line.startswith(("layer 'views' must not import the package 'Illuminate",
                                    "no file may import the package 'Symfony'"))]
    assert len(examples) == 2
    _write(tmp_path, {
        "composer.json": json.dumps({"autoload": {"psr-4": {"App\\": "src/"}}}),
        ".headrace/rules.yaml": ("forbidden_packages: [Symfony]\nlayers:\n  - name: views\n    pattern: \"src/Views/**\"\n"
                               "    forbidden_dependencies: [repositories]\n    forbidden_packages: [Illuminate\\Support]\n"
                               "  - name: repositories\n    pattern: \"src/Repositories/**\"\n"),
        "src/Repositories/UserRepository.php": "<?php\nnamespace App\\Repositories;\n\nclass UserRepository {}\n",
        "src/Views/Page.php": ("<?php\nnamespace App\\Views;\n\nuse Illuminate\\Support\\Str;\n"
                               "use Symfony\\Component\\Process\\Process;\nuse App\\Repositories\\UserRepository;\n\n"
                               "class Page {}\n")})
    result = Headrace(str(tmp_path), language="php").check_file("src/Views/Page.php")
    messages = [v.message for v in result.violations if v.type == "dependency"]
    # The layer violations come first, then the package violations, each in line order
    assert messages == [
        "dependency from the 'views' layer on the 'repositories' layer is forbidden (App\\Repositories\\UserRepository)"
    ] + examples


# ---------- CONFIG.md section 3 ----------

def _naming_section():
    return _section(CONFIG, "## 3. Naming (`naming`)")


def test_config_naming_fields_and_defaults_have_php():
    block = _naming_section()
    assert "The naming check applies to Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R files." in block
    fields = _section(block, "### Fields")
    assert "for PHP, classes, interfaces, traits, and enums;" in _line(fields, "| `classes` |")
    assert ("for PHP, methods only: free functions and named functions inside functions are not checked;"
            in _line(fields, "| `functions` |"))
    assert ("for PHP, class constants, namespace-level `const` declarations, and `define` with a literal name;"
            in _line(fields, "| `constants` |"))
    lines = block[block.index("| Item |"):].splitlines()
    header = _cells(lines[0])
    column = header.index("PHP projects")
    assert column == len(header) - 3 and header[-2:] == ["C# projects", "Swift projects"]
    rows = {}
    for line in lines[2:]:
        if not line.startswith("|"):
            break
        rows[_cells(line)[0].strip("`")] = _cells(line)[column]
    for item, style in NamingChecker.LANGUAGE_DEFAULTS["php"].items():
        if style is None:
            assert rows[item] == "Not checked (checked only when configured)", item
        else:
            assert rows[item].startswith(f"`{style}`"), (item, rows[item])
    assert rows["functions"] == "`camelCase` (methods)"
    assert RuleUI(".").get_template_config("php_standard")["naming"] == NamingChecker.default_naming("php")


def test_config_naming_gives_the_enum_cases_key():
    fields = _section(_naming_section(), "### Fields")
    assert ("| `enum_cases` | For PHP, the cases of an enum (`case Hearts;` and, in a backed enum, `case Hearts = 'H';`) "
            "| info |") in fields
    assert NamingChecker.LANGUAGE_DEFAULTS["php"]["enum_cases"] == "PascalCase"
    assert all("enum_cases" not in defaults for language, defaults in NamingChecker.LANGUAGE_DEFAULTS.items()
               if language != "php")


def test_changelog_gives_the_enum_cases_and_the_unclosed_attribute():
    changed = _unreleased("Changed")
    cases = _line(changed, "- PHP enum cases:")
    for phrase in ("`Suit::Hearts` in the scan entry's `constants`", "the new key `naming.enum_cases`, `PascalCase` by "
                   "default (PER-CS 2.0, section 9), reported as `enum case name '...'`",
                   "`headrace rules check` lints its value as it lints the other keys"):
        assert phrase in cases, phrase
    assert "goes on after an `#[` that no `]` closes, which records no attribute" in _line(changed, "- PHP attributes:")
    symbols = php_symbols("<?php\n#[A(\nfunction f() {}\n")
    assert [f.name for f in symbols.functions] == ["f"] and symbols.functions[0].attributes == ()

def test_config_naming_section_gives_the_php_rules():
    rules = _line(_naming_section(), "- PHP names are taken from the source")
    for phrase in ("reported as `class name '...'`", "as `function name '...'`", "as `constant name '...'`",
                   "free functions and named functions inside functions are not checked",
                   "Magic methods (names starting with `__`, such as `__construct` and `__toString`) are not checked",
                   "a method with the `#[Test]` attribute, a `@test` docblock line directly above it, or a name starting "
                   "with `test`",
                   "a `// phpcs:ignore` comment (with or without a list of sniffs after it) or `@codingStandardsIgnoreLine` "
                   "exempts the items on its own line and, when the comment stands on a line of its own, the items on "
                   "the line directly below it",
                   "Enum cases (`case Hearts`) are no constants: they are checked with the `enum_cases` style, "
                   "`PascalCase` by default as PER-CS 2.0 (section 9) writes them, and reported as "
                   "`enum case name '...'`",
                   "between `// phpcs:disable` and `// phpcs:enable` (or `@codingStandardsIgnoreStart` and "
                   "`@codingStandardsIgnoreEnd`), to the end of the file when the range is not closed",
                   "`// phpcs:ignoreFile` (or `@codingStandardsIgnoreFile`) exempts the whole file, its name included",
                   "The methods of anonymous classes are checked like any other"):
        assert phrase in rules, phrase
    code = ("<?php\nclass bad_name {\n    const lower = 1;\n    public function Bad_Method() {}\n"
            "    public function __construct() {}\n    public function test_it_works() {}\n    #[Test]\n"
            "    public function Attribute_Test() {}\n    /** @test */\n    public function Doc_Test() {}\n"
            "    // phpcs:ignore PSR1.Methods.CamelCapsMethodName\n    public function Ignored_One() {}\n"
            "    public function Same_Line() {} // phpcs:ignore\n    public function Below_Trailing() {}\n"
            "    // phpcs:disable\n    public function In_Range() {}\n"
            "    // phpcs:enable\n    public function After_Range() {}\n    case lower_case;\n    public function m() {\n"
            "        return new class { public function Anon_Bad() {} };\n    }\n}\nfunction snake_helper() {}\n"
            "define('lower_define', 1);\n")
    found = [(v.message, v.suggestion) for v in NamingChecker({}, "php").check(code, "src/x.php")]
    assert found == [
        ("class name 'bad_name' does not follow the naming convention", "use PascalCase naming"),
        ("constant name 'lower' does not follow the naming convention",
         "use UPPER_SNAKE_CASE naming for constants (class constants, const and define)"),
        ("function name 'Bad_Method' does not follow the naming convention", "use camelCase naming for methods"),
        ("function name 'Below_Trailing' does not follow the naming convention", "use camelCase naming for methods"),
        ("function name 'After_Range' does not follow the naming convention", "use camelCase naming for methods"),
        ("function name 'Anon_Bad' does not follow the naming convention", "use camelCase naming for methods"),
        ("constant name 'lower_define' does not follow the naming convention",
         "use UPPER_SNAKE_CASE naming for constants (class constants, const and define)")]
    whole_file = "<?php\n// phpcs:ignoreFile\nclass bad_name {}\n"
    assert NamingChecker({"files": "PascalCase"}, "php").check(whole_file, "src/bad_file.php") == []
    assert [v.message for v in NamingChecker({"files": "PascalCase"}, "php").check("<?php\n", "src/bad_file.php")] == [
        "file name 'bad_file.php' does not follow the naming convention"]


def test_config_file_name_rules_cover_php():
    rule = _line(_naming_section(), "- For Python, the stem is the part before the extension;")
    assert "for JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++, it is the part before the first dot" in rule
    assert "of `welcome.blade.php` is `welcome`" in rule
    checker = NamingChecker({"files": "snake_case"}, "php")
    assert checker.check("<?php\n", "resources/views/welcome.blade.php") == []


def test_config_describes_generated_php_files():
    block = _section(CONFIG, "### Generated PHP files")
    for phrase in (f"`@generated`, `DO NOT EDIT`, or `auto-generated` (in any case) in a comment within its first "
                   f"{GENERATED_HEADER_LINES} lines", "Doctrine proxies, Symfony container dumps, and the protobuf "
                   "metadata classes", "Text in strings and in the HTML outside the PHP tags is no marker",
                   "layer dependencies and forbidden patterns still run",
                   "a generated PHP file takes no part in duplicate detection (section 5)",
                   "`check_naming` reports no name of such a file"):
        assert phrase in block, phrase
    for note in GENERATED_FILE_SKIPS:
        assert f'"{note}"' in block, note
    assert is_generated_php("<?php\n/**\n * THIS CLASS WAS GENERATED BY THE DOCTRINE ORM. DO NOT EDIT THIS FILE.\n */\n")
    assert is_generated_php("<?php\n// This file has been auto-generated by the Symfony Dependency Injection Component\n")
    assert is_generated_php("<?php\n# Generated by the protocol buffer compiler.  DO NOT EDIT!\n")
    assert not is_generated_php("<?php\n$s = 'DO NOT EDIT';\n")
    assert not is_generated_php("<p>@generated</p>\n<?php\nfunction f() {}\n")
    assert not is_generated_php("<?php\n" + "\n" * GENERATED_HEADER_LINES + "// @generated\n")
