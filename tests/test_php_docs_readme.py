"""The GUIDE "Features" rows, the directory mode, the environment, the scan scope, the known limitations and the
project layout describe the PHP support the way the code behaves (split out of tests/test_php_docs.py, which keeps
the GUIDE "Supported languages" part)."""
import re

from headrace.checkers.naming import NamingChecker
from headrace.checkers.coverage import PHP_TEST_NAMES, TestCoverageChecker
from headrace.php_symbols import php_constant_entry, is_php_test_path, php_symbols
from headrace.source_walk import PHP_OUTPUT_DIRS, VENDOR_MARKERS, should_skip_dir

from _php_docs import ROOT, README, OUTSIDE_NOTE, UNREADABLE_NOTE, _section
from test_php_docs import _line, _feature_row


# ---------- GUIDE: Features ----------

def test_applies_to_cells_name_php():
    for row in ("Layer dependencies", "Naming", "Duplicate detection", "Test-file check", "Forbidden patterns",
                "Circular dependencies", "Skipped checks"):
        assert _feature_row(row)[-1] == "Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R", row
    assert _feature_row("Size limits")[-1] == (
        "File length (lines): Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R; function length (lines): Python and R, and JS/TS, Go, "
        "Java, Kotlin, Rust, PHP, C#, Swift, and C++ with the `tree-sitter` extra; "
        "methods per class: Python, and JS/TS, Java, Kotlin, PHP, C#, Swift, and C++ with the `tree-sitter` extra (off by default: set `size.max_class_methods`; test code left out)"
        "; nesting depth: Python and R, and JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ with the `tree-sitter` extra")


def test_naming_row_gives_the_php_defaults():
    defaults = NamingChecker.LANGUAGE_DEFAULTS["php"]
    assert defaults["files"] is None
    row = _feature_row("Naming")[1]
    assert (f"for PHP, class names (classes, interfaces, traits, and enums) in `{defaults['classes']}`, method names in "
            f"`{defaults['functions']}`, and constants (class constants, `const`, and `define`) in "
            f"`{defaults['constants']}` by default, enum cases in `{defaults['enum_cases']}`, with file names checked "
            f"only when configured") in row
    assert "a `phpcs:ignore` comment or a `phpcs:disable` range exempts a name" in row
    # Wrong variants: function names in general, or file names in PascalCase
    assert "for PHP, file names" not in row and "function and method names in `camelCase` by default; for PHP" not in row


def test_test_file_row_gives_the_php_rule():
    row = _feature_row("Test-file check")[1]
    assert ("for PHP, the default test name is `<Stem>Test.php`, in any test directory or next to the source, and a file "
            "that declares no class, interface, trait, enum, or function (configuration, routes, templates) needs no "
            "test") in row
    assert TestCoverageChecker.LANGUAGE_TEST_PATTERNS["php"] == ["{stem}Test.php"] == list(PHP_TEST_NAMES)


def test_skipped_checks_row_quotes_the_php_sentence():
    row = _feature_row("Skipped checks")[1]
    assert f'a `.php` file of a project whose language is not `php` lists `{OUTSIDE_NOTE}`' in row
    assert "(the Kotlin, Rust, PHP, C#, Swift, and C++ sentences name their language)" in row
    assert "a generated Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, or R file" in row
    assert OUTSIDE_NOTE == "all checks (the project language is <language>; set --language php to check PHP files)"


def test_layer_size_duplicate_and_pattern_rows_describe_php():
    layers = _feature_row("Layer dependencies")[1]
    assert ("and by namespace prefix on `\\` segments in PHP, for example `Illuminate\\Support` or `Symfony`, where the "
            "Composer autoload tables (`psr-4`, `psr-0`, `classmap`, and `files`) map each `use` import to the file that "
            "declares what it names") in layers
    assert ("and so does PHP function length, for functions and methods from the line of their name to the closing "
            "brace, attributes and docblocks excluded, each a leaf") in _feature_row("Size limits")[1]
    duplicates = _feature_row("Duplicate detection")[1]
    for phrase in ("In PHP, the check compares free functions and class-like types (classes, interfaces, traits, and "
                   "enums) by their fully qualified names, namespace and name",
                   "so `App\\Models\\User` and `App\\Http\\Resources\\User` are never compared",
                   "across the nested Composer packages of one repository as well",
                   "methods, anonymous classes, and functions guarded by `if (!function_exists(...))` do not participate",
                   "and PHP has no common names",
                   "the PHP files in the `autoload-dev` paths of the project's Composer packages are test files",
                   "for PHP, `duplication.ignore` matches a name without regard to case and leaves it out on both "
                   "sides"):
        assert phrase in duplicates, phrase
    patterns = _feature_row("Forbidden patterns")[1]
    assert ("in PHP `eval`, `exec`, `shell_exec`, `system`, `passthru`, `popen`, `proc_open` (unless its first argument "
            "is an argument array), `pcntl_exec`, the backtick operator, `unserialize` without an `allowed_classes` option "
            "in the call itself (options in a variable are reported), and `create_function`, matched without regard to "
            "case, while a namespace-qualified call is never the global function and a function the file's namespace "
            "imports or declares shadows it (a declaration in the global namespace shadows nothing);") in patterns
    assert ("so `App\\Models\\User` and `App\\Http\\Resources\\User` are never compared, without regard to case,"
            in duplicates)
    overview = _line(_section(README, "## What Headrace checks"), "| **Forbidden patterns** |")
    assert ("in PHP `eval`, `exec`, `shell_exec`, `system`, the backtick operator, and `unserialize` without "
            "`allowed_classes`") in overview
    assert "every PHP function, every C# function, every Swift function, every C++ function, and every R function is a leaf" in _line(README, "| **Size limits** |")


# ---------- GUIDE: directory mode, environment, scan scope, known limitations, layout ----------

def test_directory_mode_and_language_variable_name_php_files():
    assert ("in a Rust project the `.rs` files, in a PHP project the `.php` files, in a C# project the `.cs` files, "
            "in a Swift project the `.swift` files (`check` lists the package manifests with their note alone, and "
            "`report` leaves them out), and in a C++ project the C++ files, headers and parts included; when they find "
            "no such file" in README)
    row = _line(README, "| `HEADRACE_LANGUAGE` |")
    assert "the `.rs` files when it is `rust`, the `.php` files when it is `php`" in row
    for name in ("| `HEADRACE_TREE_SITTER_MAX_KB` |", "| `HEADRACE_TREE_SITTER_TIMEOUT` |"):
        assert "function length (lines) for JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ is recorded as 0" in _line(README, name)


def test_scan_scope_names_vendor_and_the_framework_output(tmp_path):
    scope = _line(README, "- **Scan scope**:")
    assert ("a `vendor` directory next to a `go.mod`, a `Cargo.toml`, or a `composer.json` (the vendored dependencies of a "
            "nested Go module, Rust crate, or Composer package)") in scope
    assert ("Next to a `composer.json` (the project root's or a nested package's), `var/cache`, `var/log`, `bootstrap/cache`, "
            "and `storage/framework` (the cache, logs, and compiled files of Symfony and Laravel) are skipped at any depth, "
            "unless the directory holds a `composer.json` of its own; `var`, `bootstrap`, and `storage` themselves are "
            "scanned") in scope
    assert "a `vendor` directory next to a `go.mod` or a `Cargo.toml`" not in scope
    assert "composer.json" in VENDOR_MARKERS
    assert PHP_OUTPUT_DIRS == {name: ("composer.json",) for name in ("var/cache", "var/log", "bootstrap/cache",
                                                                     "storage/framework")}
    package = tmp_path / "packages" / "core"
    for directory in ("vendor", "var/cache", "storage/framework", "bootstrap/cache/nested"):
        (package / directory).mkdir(parents=True)
    (package / "composer.json").write_text("{}\n", encoding="utf-8")
    (package / "bootstrap" / "cache" / "nested" / "composer.json").write_text("{}\n", encoding="utf-8")
    root = str(tmp_path)
    assert should_skip_dir(str(package), "vendor", root=root, gitignore=None)
    assert should_skip_dir(str(package / "var"), "cache", root=root, gitignore=None)
    assert should_skip_dir(str(package / "storage"), "framework", root=root, gitignore=None)
    assert not should_skip_dir(str(package), "var", root=root, gitignore=None) and not should_skip_dir(str(package), "storage", root=root, gitignore=None)
    (tmp_path / "composer.json").write_text("{}\n", encoding="utf-8")
    (tmp_path / "var" / "log").mkdir(parents=True)
    assert should_skip_dir(str(tmp_path / "var"), "log", root=root, gitignore=None)
    (tmp_path / "var" / "cache" / "app").mkdir(parents=True)
    (tmp_path / "var" / "cache" / "composer.json").write_text("{}\n", encoding="utf-8")
    assert not should_skip_dir(str(tmp_path / "var"), "cache", root=root, gitignore=None)


def test_regex_bullet_names_php_with_the_measured_languages():
    bullet = _line(README, "- **Regex-based parsing is approximate**")
    assert "a Go, Java, Kotlin, Rust, PHP, C#, Swift, or C++ file lists the same sentences" in bullet
    assert "the function length (lines) of JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ functions is likewise recorded as 0" in bullet


def test_known_limitations_give_the_php_rules():
    item = _line(_section(README, "## Known limitations"), "- **PHP recognition is approximate**:")
    for phrase in ("scan results, naming, duplicate detection, the test-file check, and the function length check share "
                   "the same set of regex rules, with or without tree-sitter",
                   "a lone CR counts as a line break",
                   "a file without an open tag, such as a template written as HTML, is masked as a whole and has no "
                   "functions, classes, or imports",
                   "closures (`function (`) and arrow functions (`fn (`) are part of the function that holds them",
                   "an anonymous class (`new class`) is no class",
                   "`define('NAME', ...)` with a literal name",
                   "a trait `use` inside a class body and the `use (...)` of a closure are none",
                   "with `\\` kept, the leading `\\` dropped, `{a, b as c}` groups expanded to one path each",
                   "recorded with a `function:` or `const:` prefix",
                   "recorded relative to the file (`./x.php`, `../x.php`)",
                   "an include whose path is computed (`require $path;`) is not followed",
                   "a type used without a `use`", "is not a dependency",
                   "a main namespace whose directory is named like a test directory (`App\\Test`",
                   "the test directory names are matched as written, so the PHP files below `TESTS` are no test files",
                   "the `classmap` entries of a `composer.json` that lie outside the scan resolve no import",
                   "every PHP function is a leaf", "abstract and interface methods have no body and no length",
                   f'"{UNREADABLE_NOTE}"',
                   "the empty PSR-4 prefix (`\"\": \"src/\"`) resolves the files below its directory and maps no other "
                   "name into the project, so a name under it is the project's own only when a scanned file declares its "
                   "namespace or a namespace below it, and external otherwise"):
        assert phrase in item, phrase
    assert "marks no name as the project's own" not in item
    assert f"`{UNREADABLE_NOTE}`" not in item
    assert "written in upper case is not recognized" not in item
    symbols = php_symbols("<?php\nuse A\\{B, C as D};\nuse function A\\f;\nuse const A\\X;\nrequire __DIR__ . '/x.php';\n"
                          "require $path;\nclass K {\n    use T;\n    public function m() { $g = function () use ($x) {}; "
                          "$h = fn () => 1; return new class {}; }\n}\nFUNCTION upper() {}\ndefine('NAME', 1);\n")
    assert [imported.path for imported in symbols.imports] == ["A\\B", "A\\C", "function:A\\f", "const:A\\X", "./x.php"]
    assert [function.name for function in symbols.functions] == ["m", "upper"]  # Keywords in any case (row 20)
    assert [declared.name for declared in symbols.types] == ["K"]
    assert [constant.name for constant in symbols.constants] == ["NAME"]
    assert [f.line for f in php_symbols("<?php\rfunction a() {}\rfunction b() {}\r").functions] == [2, 3]
    assert is_php_test_path(["src", "Test"], "Helper.php") and not is_php_test_path(["TESTS"], "Helper.php")


def test_known_limitations_give_the_halt_enum_and_separator_rules():
    """The GUIDE item names what the round-one review found the code doing: the data after __halt_compiler, enum
    cases, backslash separators in includes; each is run"""
    item = _line(_section(README, "## Known limitations"), "- **PHP recognition is approximate**:")
    for phrase in ("everything after a `__halt_compiler();` call (in any case, ended by `;` or `?>`) is data, masked "
                   "like the text outside the tags",
                   "the enum cases (`case Hearts`) are recorded with their enum (`Suit::Hearts`) and named with a style "
                   "of their own",
                   "An include path reads a `\\` separator as `/`"):
        assert phrase in item, phrase
    symbols = php_symbols("<?php\nnamespace App;\nenum Suit { case Hearts; case spades; const WILD = 1; }\n"
                          "require __DIR__ . '\\lib\\x.php';\n__HALT_COMPILER();\nfunction after() {}\n")
    assert [(c.name, c.kind) for c in symbols.constants] == [("Hearts", "case"), ("spades", "case"), ("WILD", "const")]
    assert php_constant_entry(symbols.constants[0]) == "Suit::Hearts" and symbols.functions == []
    assert [i.path for i in symbols.imports] == ["./lib/x.php"]
    assert [v.message for v in NamingChecker({}, "php").check("<?php\nenum Suit { case spades; }\n", "src/Suit.php")] \
        == ["enum case name 'spades' does not follow the naming convention"]


def test_dependency_and_container_items_cover_php():
    limitations = _section(README, "## Known limitations")
    dependencies = _line(limitations, "- **Recognition of dependencies between files**:")
    for phrase in ("Rust `use` paths, PHP `use` imports and includes, C# `using` directives",
                   "A PHP `use` import resolves through the Composer autoload tables of the project's `composer.json` "
                   "files (the project root's and those of nested packages, found on the way from each scanned `.php` "
                   "file up to the project root; `vendor` is never read)",
                   "as Composer's class loader tries them: the classes of the `classmap` entries and the `files` "
                   "tables, then the `psr-4` prefixes of all the project's packages longest first, then the `psr-0` "
                   "prefixes longest first, each prefix mapping the name to a file",
                   "and the first file that is scanned and, when it declares a namespace, declares the namespace `A\\B` "
                   "and a type `C` (for `use A\\B\\C`) wins",
                   "a `use function` or `use const` import links to the file of its namespace that declares the function "
                   "or constant",
                   "a name that names nothing found links to no file when it is the project's own: a scanned file "
                   "declares its namespace or a namespace below it, or a prefix maps it into a directory that holds "
                   "scanned `.php` files",
                   "the other names (the packages of `vendor`, also one under a prefix of the project, and global "
                   "classes such as `Exception`) are external",
                   "only a test file links into the `autoload-dev` directories",
                   "an include links to the file of exactly its relative path"):
        assert phrase in dependencies, phrase
    # The old wording required the namespace and the type of every file
    assert "is scanned and declares the namespace and the type the import names wins" not in dependencies
    assert "tried longest first, as Composer tries them" not in dependencies
    containers = _line(limitations, "- **Container and leaf functions**:")
    assert "every Go function, Java method, Rust function, PHP function, C# function, Swift function, and R function is a leaf" in containers


def test_project_layout_lists_the_php_modules():
    layout = re.search(r"^## Project layout\n+```\n(.*?)```", README, re.S | re.M).group(1)
    assert ("php_symbols.py         # PHP functions, types, constants, imports, includes, and namespaces, with lines"
            in layout)
    assert ("php_packages.py        # PHP packages from composer.json files, and the file each PHP import names"
            in layout)
    assert "# Functions, types, constants, use imports, includes, and namespaces, with lines" not in layout
    assert (ROOT / "src" / "headrace" / "php_symbols.py").is_file()


def test_project_layout_module_php_packages_exists():
    """The layout line names the Composer module"""
    assert (ROOT / "src" / "headrace" / "php_packages.py").is_file()
