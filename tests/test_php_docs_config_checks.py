"""CONFIG.md sections 4 to 6 and 11 (function length, duplicates, the test-file check and dangerous calls) describe
the PHP support the way the code behaves (split out of tests/test_php_docs.py, which keeps the GUIDE "Supported
languages" part)."""
import json
import re

from headrace import Headrace
from headrace.checkers.base import is_test_path
from headrace.checkers.coverage import PHP_EXEMPT_DIRECTORIES, PHP_EXEMPT_NAMES, TestCoverageChecker
from headrace.php_symbols import PHP_TEST_DIR_NAMES, PHP_TEST_SUFFIXES, php_symbols

from _php_docs import (CONFIG, CHANGELOG, OUTSIDE_NOTE, INSTALL_NOTE, UNREADABLE_NOTE, PHP_SHELL_CALLS, EVAL_SUGGESTION,
                       SHELL_SUGGESTION, UNSERIALIZE_SUGGESTION, CREATE_FUNCTION_SUGGESTION, COMPOSER, _section, _write)
from test_php_docs import _line


# ---------- CONFIG.md sections 4 to 6 ----------

def test_config_size_table_names_php():
    block = _section(CONFIG, "## 4. Size limits (`size`)")
    assert "| `max_file_lines` | the file's language family's (Built-in limits by language below) | Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R (the file's lines) |" in block
    assert "| `max_function_lines` | the file's language family's (Built-in limits by language below) | Python (Python's `ast`) and R (Headrace's own reader); JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ with the `tree-sitter` extra |" in block



def test_config_size_section_gives_the_php_function_length_rules():
    """The function length, container and refactoring bullets of section 4 give the rules of the PHP measurement:
    from the name line, closures and arrow functions toward the holder, a nested named function on its own, every PHP
    function a leaf, abstract and interface methods not measured; the quoted notes are the ones the code writes"""
    from headrace import core, tree_sitter_parser
    block = _section(CONFIG, "## 4. Size limits (`size`)")
    length = _line(block, "- **Function length (lines)**:")
    php = length[length.index(" For PHP, "):]
    for phrase in ("are measured with tree-sitter, from the line of their name to the closing brace, attributes and "
                   "docblocks excluded",
                   "a closure (`function (`) or an arrow function (`fn (`) is not a function of its own, and its lines "
                   "count toward the function that holds it, while a named function inside a function body is measured "
                   "on its own",
                   "abstract methods and interface methods have no body and are not measured",
                   f'list `{INSTALL_NOTE}` in `skipped_checks`',
                   "the other notes read as the Go ones with `PHP` in place of `Go`",
                   'a generated PHP file (section 3) lists "function length (generated file)" instead',
                   "a PHP file in which the PHP rules recognize no function with a body (one with only interface or "
                   "abstract methods, or with none) lists none of these",
                   f'and the file lists "{UNREADABLE_NOTE}".'):
        assert phrase in php, phrase
    for wrong in ("from the line of `function`", "a closure is a function of its own", "abstract methods are measured"):
        assert wrong not in php, wrong
    assert core.function_length_skip("PHP", tree_sitter_parser.NOT_INSTALLED) == INSTALL_NOTE
    containers = _line(block, "- **Container and leaf functions**:")
    assert ("Every PHP function is a leaf as well, on the same terms: a closure or an arrow function counts toward the "
            "function that holds it, and a named function inside a function body is measured on its own and counts "
            "toward the function that holds it.") in containers
    assert "A PHP function that defines" not in containers
    assert ("for PHP with tree-sitter installed, so do the functions the PHP rules recognize, every one of them a leaf;"
            in _line(block, "Refactoring suggestions (`suggest_refactoring`)"))

def test_config_duplicates_section_covers_php():
    block = _section(CONFIG, "## 5. Duplicate detection (`duplication`)")
    assert "(for Java, Kotlin, Rust, PHP, and C#, types as well; for Swift, types alone)" in block
    rule = _line(block, "- PHP: ")
    for phrase in ("free functions, the named functions declared outside classes and functions",
                   "class-like types, the classes, interfaces, traits, and enums",
                   "by their fully qualified names, the namespace and the name",
                   "so a type of one name in two namespaces (`App\\Models\\User` and `App\\Http\\Resources\\User`) is never "
                   "a duplicate",
                   "Methods, named functions inside other functions, anonymous classes (`new class`), and the free "
                   "functions guarded by `if (!function_exists('name'))`",
                   "and neither do test files (by their path, or in the `autoload-dev` paths of the project's Composer "
                   "packages, as section 6 counts them) and generated files",
                   "The nested Composer packages of one repository are compared with each other",
                   "`duplication.ignore` matches a PHP name without regard to case, as the names are compared, so a "
                   "matching name is neither a source of duplicates nor reported in any spelling"):
        assert phrase in rule, phrase
    assert "compares function names in different namespaces" not in rule
    assert "(Python, JS/TS, Go, Java and Kotlin, Rust, PHP, C#, or Swift)" in block
    assert "a Rust file with the other Rust files, a PHP file with the other PHP files" in block
    assert "for PHP: none, since the namespace tells apart the names the other languages list here" in _line(
        block, "| `skip_common_names` |")
    # The name check's ignore row (the duplicate body check's table below has its own)
    assert "(for Java, Kotlin, Rust, PHP, and C#, type names too; for Swift, type names alone)" in _line(
        block, "| `ignore` | String or list of strings | — | Function names (")
    assert "fnmatch wildcards (case-sensitive; PHP names without regard to the case of ASCII letters)" in _line(
        block, "| `ignore` | String or list of strings | — | Function names (")


def test_php_duplicate_fields_follow_the_documented_rule():
    """The scan entry fields the check reads (cluster A): free functions not guarded by function_exists and namespace-level
    types, with their namespace; methods, closures and anonymous classes are none, and test files hold none"""
    code = ("<?php\nnamespace App\\Support;\n\nif (!function_exists('money')) {\n    function money() {}\n}\n"
            "function format_name() {}\n\nclass Formatter {\n    public function format() {}\n}\n\n"
            "$x = new class {};\n")
    from headrace.php_symbols import takes_part_in_duplicates
    symbols = php_symbols(code)
    assert [f.name for f in symbols.functions if takes_part_in_duplicates(f)] == ["format_name"]
    assert [t.name for t in symbols.types if takes_part_in_duplicates(t)] == ["Formatter"]
    assert not any(takes_part_in_duplicates(f, "tests/Unit/HelperTest.php") for f in symbols.functions)


def test_php_duplicates_are_reported_by_fully_qualified_name(tmp_path):
    """The duplicate rule of section 5, run (PHP in DuplicationChecker)"""
    _write(tmp_path, {
        "composer.json": json.dumps({"autoload": {"psr-4": {"App\\": "src/"}}}),
        "src/Models/User.php": "<?php\nnamespace App\\Models;\n\nclass User {}\n",
        "src/Http/Resources/User.php": "<?php\nnamespace App\\Http\\Resources;\n\nclass User {}\n",
        "src/Support/a.php": "<?php\nnamespace App\\Support;\n\nfunction format_name() {}\n",
        "src/Legacy/b.php": "<?php\nnamespace App\\Support;\n\nfunction format_name() {}\n"})
    guard = Headrace(str(tmp_path), language="php")
    types = [v for v in guard.check_file("src/Models/User.php").violations if v.type == "duplication"]
    functions = [v for v in guard.check_file("src/Support/a.php").violations if v.type == "duplication"]
    assert types == [] and len(functions) == 1


def test_config_test_file_section_covers_php(tmp_path):
    block = _section(CONFIG, "## 6. Test-file check (`test_presence`)")
    assert "`.rs` for Rust; `.php` for PHP;" in _line(block, "- **Which files are checked**")
    exempt = _line(block, "- **Files that do not require tests**")
    for phrase in ("a PHP file that declares no class, interface, trait, enum, or function (configuration arrays, routes, "
                   "templates such as `.blade.php` files, and front controllers such as `index.php`)",
                   "a PHP file whose types are all interfaces and that declares no free function",
                   "the PHP files under `database/migrations` (Laravel migrations)"):
        assert phrase in exempt, phrase
    assert all(f"`{name}`" in exempt for name in sorted(PHP_EXEMPT_NAMES))
    assert "/".join(PHP_EXEMPT_DIRECTORIES) == "database/migrations"
    test_files = _line(block, "- **What counts as a test file**")
    assert ("A PHP file counts when it lies below a directory named `tests`, `test`, `Tests`, `Test`, `spec`, or "
            "`__tests__` at any depth (matched as written, so the PHP files below `TESTS` or `testdata` are no test "
            "files), or is named `*Test.php` or `*.test.php`.") in test_files
    assert sorted(re.findall(r"`([^`]+)`", test_files.split("A PHP file counts when", 1)[1].split("at any depth")[0])) \
        == sorted(PHP_TEST_DIR_NAMES)
    assert PHP_TEST_SUFFIXES == ("Test.php", ".test.php")
    names = _line(block, "  - PHP: ")
    assert ("`<Stem>Test.php` (the PHPUnit name), in any test directory or next to the source: `src/Http/Controller.php` "
            "is tested by `tests/Unit/Http/ControllerTest.php` or `src/Http/ControllerTest.php`") in names
    assert "`tests/ControllerTest.php` for `Controller.php`" in _line(block, "- **Suggested test file**")
    assert TestCoverageChecker.example_test_name("Controller.php") == "tests/ControllerTest.php"
    assert "for Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R source files" in block
    # Behaviour: a mirrored PHPUnit test, a configuration file, an interface, a migration, bootstrap.php, and an
    # untested class
    _write(tmp_path, {
        "composer.json": COMPOSER,
        "src/Http/Controller.php": "<?php\nnamespace App\\Http;\n\nclass Controller {}\n",
        "tests/Unit/Http/ControllerTest.php": "<?php\nclass ControllerTest {}\n",
        "config/app.php": "<?php\nreturn ['name' => 'app'];\n",
        "src/Contracts/Repository.php": "<?php\nnamespace App\\Contracts;\n\ninterface Repository {}\n",
        "database/migrations/2024_01_01_create_users.php": "<?php\nreturn new class { public function up() {} };\n",
        "bootstrap.php": "<?php\nfunction boot() {}\n",
        "src/Service.php": "<?php\nnamespace App;\n\nclass Service {}\n"})
    checker = TestCoverageChecker(tmp_path, "php", {"enabled": True}, gitignore=None)
    files = ("src/Http/Controller.php", "config/app.php", "src/Contracts/Repository.php",
             "database/migrations/2024_01_01_create_users.php", "bootstrap.php", "src/Service.php")
    flagged = [rel for rel in files if checker.check(rel, code=(tmp_path / rel).read_text(encoding="utf-8"))]
    assert flagged == ["src/Service.php"]
    assert [v.suggestion for v in checker.check("src/Service.php", code="<?php\nclass Service {}\n")] == [
        "consider adding a test file (for example tests/ServiceTest.php), or name the project's test files in test_presence.patterns"]
    assert is_test_path("tests/Unit/Http/ControllerTest.php") and is_test_path("src/ControllerTest.php")
    assert is_test_path("spec/a.test.php") and not is_test_path("TESTS/a.php") and not is_test_path("testdata/a.php")



def test_config_test_file_section_names_the_autoload_dev_directories(tmp_path):
    """The autoload-dev paths of the Composer packages are test directories (section 6 and the CHANGELOG), run"""
    block = _section(CONFIG, "## 6. Test-file check (`test_presence`)")
    test_files = _line(block, "- **What counts as a test file**")
    for phrase in ("A PHP file also counts when it lies in a path that the `autoload-dev` table of a Composer package of "
                   "the project names (a `psr-4` or `psr-0` directory, a `classmap` path, or a `files` entry), read from the "
                   "scan results "
                   "or, without them, from the `composer.json` files on disk, unless a nearer path of an `autoload` table "
                   "holds it",
                   "the files below `qa` are test files, and `qa/Unit/Http/ControllerTest.php` tests "
                   "`src/Http/Controller.php` as a file below `tests` does; a path that both tables name is main code, "
                   "a file that the `files` tables of both name included."):
        assert phrase in test_files, phrase
    assert ("the `autoload-dev` directories of the Composer packages are test directories as well, and the source file "
            "never counts as its own test.") in _line(block, "  - PHP: ")
    assert ("and the files in the `autoload-dev` paths of the project's Composer packages (unless a nearer `autoload` "
            "path holds them) are test files, and a test in an `autoload-dev` directory tests the source as one below "
            "`tests` does.") in _line(CHANGELOG, "- PHP test-file check:")
    example = re.search(r"with `(\{\"autoload-dev\"[^`]*)`", test_files).group(1)
    _write(tmp_path, {"composer.json": json.dumps({**json.loads(example), "autoload": {"psr-4": {"App\\": "src/"}}}),
                      "src/Http/Controller.php": "<?php\nnamespace App\\Http;\n\nclass Controller {}\n",
                      "qa/Unit/Http/ControllerTest.php": "<?php\nclass ControllerTest {}\n",
                      "qa/Support/Factory.php": "<?php\nnamespace App\\Tests\\Support;\n\nclass Factory {}\n"})
    guard = Headrace(str(tmp_path), language="php")
    for rel in ("src/Http/Controller.php", "qa/Support/Factory.php"):
        assert [v for v in guard.check_file(rel).violations if v.type == "test_presence"] == [], rel

# ---------- CONFIG.md section 11 ----------

def _patterns_section():
    return _section(CONFIG, "## 11. Forbidden patterns (`forbidden_patterns`)")


def test_config_patterns_section_covers_php():
    block = _patterns_section()
    assert "It covers Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R files" in block
    languages = _line(block, "| `languages` |")
    assert "`kotlin`, `rust`, `php`, `csharp`, `swift`, `cpp`, `r`, or a list of them" in languages
    assert "`php` covers `.php` in a PHP project;" in languages
    assert f'`{OUTSIDE_NOTE}`' in block
    calls = block[block.index("PHP calls are recognized"):block.index("The message names the call")]
    for phrase in ("in any case, as PHP function names are (`EVAL(` and `Shell_Exec(` included)",
                   "that are not a method call (`$pdo->exec(`), a static call (`Process::exec(`), a declaration "
                   "(`function exec(`), an instantiation (`new System(` or `new \\System(`), or a name inside an "
                   "attribute (`#[Exec('x')]`)",
                   "and everything after a `__halt_compiler();` call masked",
                   f'- `eval(...)`: reported as `eval`, with the suggestion "{EVAL_SUGGESTION}"',
                   "- " + ", ".join(f"`{name}`" for name in PHP_SHELL_CALLS[:-1]) + f", and `{PHP_SHELL_CALLS[-1]}`",
                   f'each reported under its name in lower case (`SHELL_EXEC(` as `shell_exec`), with the suggestion '
                   f'"{SHELL_SUGGESTION}"',
                   "a `proc_open` whose first argument is an argument array (`proc_open(['ls', '-l'], $spec, $pipes)`, or "
                   "`array(...)`), which runs the program without a shell, is not reported",
                   "reported as `backtick operator`, with the same suggestion",
                   "the option counts when `allowed_classes` is a quoted key of the options array that is the second "
                   "argument or starts it (`unserialize($data, ['allowed_classes' => false])`, `=> true` included",
                   "An import of the global function itself (`use function exec;` or `use function \\exec;`, as "
                   "PHP-CS-Fixer's `global_namespace_import` writes it) shadows nothing, so its calls are reported, and "
                   "an alias of one is the global function: after `use function exec as run;`, `run(` is reported as "
                   "`exec`",
                   "a function declared in the global namespace shadows nothing, since it would redeclare the global "
                   "function",
                   "- the backtick operator", "a backtick pair outside strings and comments", "the same suggestion",
                   "- `unserialize(...)` without an `allowed_classes` option in the same call",
                   f'reported as `unserialize`, with the suggestion "{UNSERIALIZE_SUGGESTION}"',
                   "- `create_function(...)`, removed in PHP 8", f'with the suggestion "{CREATE_FUNCTION_SUGGESTION}"',
                   "after `use function App\\Shell\\exec;`, or in a file that declares `function exec(` in its namespace, "
                   "an unqualified `exec(` is that function and is not reported, while `\\exec(` names the global "
                   "function and always is",
                   "A call qualified with a namespace (`App\\Shell\\exec(`, `\\App\\Shell\\exec(`, or "
                   "`namespace\\exec(`) is never the global function and is no dangerous call"):
        assert phrase in calls, phrase
    assert "`forbidden pattern 'exec': dangerous call`" in block
    custom = _line(block, "A custom pattern without `languages` applies to every language the section covers")
    assert "the `.rs` files of a Rust project, the `.php` files of a PHP project" in custom


def test_config_php_dangerous_calls_are_real():
    """The calls, messages and suggestions of section 11, run (PHP in ForbiddenPatternChecker)"""
    from headrace.checkers.patterns import PATTERN_LANGUAGES, ForbiddenPatternChecker
    assert "php" in PATTERN_LANGUAGES
    code = ("<?php\nnamespace App;\n\neval($code);\nSHELL_EXEC($cmd);\n$out = `ls $dir`;\nunserialize($data);\n"
            "unserialize($data, ['allowed_classes' => false]);\ncreate_function('$a', 'return $a;');\n"
            "$pdo->exec($sql);\nProcess::exec($x);\n\\exec($cmd);\n")
    found = {(v.line, v.message, v.suggestion) for v in
             ForbiddenPatternChecker({"dangerous_calls": True}).check(code, "php")}
    assert (4, "forbidden pattern 'eval': dangerous call", EVAL_SUGGESTION) in found
    assert (5, "forbidden pattern 'shell_exec': dangerous call", SHELL_SUGGESTION) in found
    assert (7, "forbidden pattern 'unserialize': dangerous call", UNSERIALIZE_SUGGESTION) in found
    assert (9, "forbidden pattern 'create_function': dangerous call", CREATE_FUNCTION_SUGGESTION) in found
    assert (12, "forbidden pattern 'exec': dangerous call", SHELL_SUGGESTION) in found
    assert {line for line, _, _ in found} == {4, 5, 6, 7, 9, 12}
    shadowed = "<?php\nnamespace App;\n\nuse function App\\Shell\\exec;\n\nexec($cmd);\n\\exec($cmd);\n"
    assert [v.line for v in ForbiddenPatternChecker({"dangerous_calls": True}).check(shadowed, "php")] == [7]
    imported = ("<?php\nnamespace App;\nuse function exec;\nuse function \\exec as run;\nexec($a);\nrun($b);\n"
                "$s = new \\System();\n#[Exec('x')]\nfunction f() {}\nunserialize($d['allowed_classes']);\n"
                "unserialize($d, ['allowed_classes' => true]);\n__halt_compiler();\neval($x);\n")
    assert [(v.line, v.message) for v in ForbiddenPatternChecker({"dangerous_calls": True}).check(imported, "php")] == [
        (5, "forbidden pattern 'exec': dangerous call"), (6, "forbidden pattern 'exec': dangerous call"),
        (10, "forbidden pattern 'unserialize': dangerous call")]
