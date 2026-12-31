"""docs/API.md describes the PHP scan entry, the skip sentences, the recognizer and the Composer model the way the
code behaves (split out of tests/test_php_docs.py, which keeps the GUIDE "Supported languages" part)."""
import ast
import json
import re

from headrace import Headrace

from _php_docs import API, OUTSIDE_NOTE, INSTALL_NOTE, UNREADABLE_NOTE, PHP_PACKAGES_KEYS, COMPOSER, _section, _write
from test_php_docs import _line


# ---------- docs/API.md ----------

def test_api_values_and_naming_name_php():
    assert ("| `language` | str or list, optional | Project language: `python`, `javascript`, `typescript`, `go`, `java`, "
            "`kotlin`, `rust`, `php`, `csharp`, `swift`, `cpp`, or `r`, or several of them") in API
    assert "a generated Java, Kotlin, Rust, PHP, C#, or Swift file (section 3 of CONFIG.md)" in _line(API, "- `check_naming(")
    assert ("in a PHP project the `.php` files, in a C# project the `.cs` files, and in a Swift project the `.swift` files "
            "(the package manifests left out);" in API)
    assert "project language; each file is parsed in the language its extension names" in API
    assert "`java`, `kotlin`, `rust`, `php`, `csharp`, or `swift`)." in _line(API, "The scan covers the Python and JS/TS files of every project")


def test_api_documents_the_php_scan_entry(tmp_path):
    structure = _section(API, "### Scanning and analysis")
    assert '{"path": "src/Models/User.php", "language": "php", "namespace": "App\\\\Models", "lines": 19,' in structure
    paragraph = _line(API, "In `function_lines`, 0 means the line count is unknown")
    for phrase in ("For PHP, `namespace` holds the file's namespace (the first `namespace` declaration, an empty string "
                   "without one)",
                   "`constants` lists the namespace-level `const` names, each `define` name as its fully qualified name "
                   "with a leading `\\` (`\\APP_VERSION`, `\\App\\DEBUG`), and the class constants as `Type::NAME`",
                   "`top_level_functions` lists the free functions (methods are none)",
                   "`exported_functions` and `exported_types` list the free functions and class-like types that take "
                   "part in duplicate detection, each as `[name, namespace]`",
                   "PHP imports keep `\\` (`App\\Services\\Mailer`), with a `use function` import recorded as "
                   "`function:App\\Support\\format_name`, a `use const` import as `const:App\\Support\\MAX_LEN`, and an "
                   "include as the path relative to the file (`./helpers.php`)"):
        assert phrase in paragraph, phrase
    _write(tmp_path, {
        "composer.json": json.dumps({"autoload": {"psr-4": {"App\\": "src/"}}}),
        "src/Models/User.php": ("<?php\nnamespace App\\Models;\n\nuse App\\Services\\Mailer;\n"
                                "use function App\\Support\\format_name;\nuse const App\\Support\\MAX_LEN;\n"
                                "require_once __DIR__ . '/helpers.php';\n\ndefine('APP_VERSION', '1.0');\n"
                                "const LIMIT = 10;\n\nfinal class User\n{\n    public const ROLE_ADMIN = 'admin';\n\n"
                                "    public function getName(): string { return ''; }\n}\n\n"
                                "function make_user(): User { return new User(); }\n"),
        "src/Models/helpers.php": "<?php\nnamespace App\\Models;\n\nfunction helper() {}\n"})
    project_map = Headrace(str(tmp_path)).scan_project()
    entries = {entry["path"]: entry for entry in project_map["files"]}
    user = entries["src/Models/User.php"]
    assert (user["language"], user["namespace"], user["lines"]) == ("php", "App\\Models", 19)
    assert user["constants"] == ["\\APP_VERSION", "LIMIT", "User::ROLE_ADMIN"]
    assert user["top_level_functions"] == ["make_user"] and user["functions"] == ["getName", "make_user"]
    assert user["exported_types"] == [["User", "App\\Models"]]
    assert user["exported_functions"] == [["make_user", "App\\Models"]] and user["generated"] is False
    assert project_map["imports"]["src/Models/User.php"] == [
        "App\\Services\\Mailer", "function:App\\Support\\format_name", "const:App\\Support\\MAX_LEN", "./helpers.php"]
    assert project_map["languages"] == {"php": 2}
    for line in ('        {"path": "src/Models/User.php", "language": "php", "namespace": "App\\\\Models", "lines": 19,',
                 '         "constants": ["\\\\APP_VERSION", "LIMIT", "User::ROLE_ADMIN"],',
                 '         "exported_types": [["User", "App\\\\Models"]], "exported_functions": [["make_user", '
                 '"App\\\\Models"]],'):
        assert line in structure, line


def test_api_skipped_checks_quote_the_php_sentences():
    block = _section(API, "### CheckResult")
    assert (f'- `{OUTSIDE_NOTE}`: the file is a `.php` file of a project whose language is not `php`, so no check ran, '
            "on the same terms as the Go sentence above; the file is checked once the project language is `php`;") in block
    assert ("or a PHP file with `@generated`, `DO NOT EDIT`, or `auto-generated` in a comment in its first 20 lines"
            in block)
    assert "and neither does a generated Rust, PHP, C#, or Swift file" in block
    assert f'- `{INSTALL_NOTE}`: a PHP file with functions that have a body, on the same terms as the Go sentences' \
        in block
    assert 'for example "function length for PHP (file larger than HEADRACE_TREE_SITTER_MAX_KB)"' in block
    assert f'- "{UNREADABLE_NOTE}": a PHP file' in block
    assert f'"{INSTALL_NOTE}"' not in block and f"`{UNREADABLE_NOTE}`" not in block
    for sentence in ("for a source file of a language other than Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R, one",
                     "a source file of a language other than Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R, when"):
        assert sentence in block, sentence
    assert "a `.php` file of a project whose language is not `php`, a `.cs` file of a project whose language is not " \
           "`csharp`, or a `.swift` file of a project whose language is not `swift`, which the third to the eighth " \
           "states" in block


def test_api_gives_the_php_function_lines_unreadable_and_body_sentences(tmp_path):
    """The function_lines paragraph and the suggest_refactoring row measure PHP and name it in the leaf lists, the
    unreadable sentences name PHP, and the install note depends on functions with a body (run)"""
    lines = _line(API, "In `function_lines`, 0 means the line count is unknown")
    assert ("For PHP with the `tree-sitter` extra, every function the PHP rules recognize that has a body has a line "
            "count on the same terms, from the line of its name to the closing brace (attributes and docblocks left "
            "out), a closure or an arrow function counting toward the function that holds it and a named function "
            "inside another measured on its own; abstract and interface methods have none, and the functions of a "
            "generated PHP file keep 0 as well.") in lines
    assert ("and every Rust function, since a closure counts toward the function that holds it, and every PHP function, "
            "since a closure or an arrow function counts toward the function that holds it.") in lines
    assert ("every Go function, every Java method, every Rust function, every PHP function, every C# function, and every Swift function is a leaf"
            in _line(API, "| `suggest_refactoring() -> List[Dict]` |"))
    assert "when tree-sitter could not read some functions of a Go, Java, Kotlin, Rust, PHP, C#, or Swift file" in API
    assert "For a Go, Java, Kotlin, Rust, PHP, C#, or Swift file, when some declarations match no tree-sitter record" in API
    assert "Kotlin or Rust file" not in API
    assert f'- `{INSTALL_NOTE}`: a PHP file with functions that have a body, on the same terms' in API
    # C# (c_sharp), Swift and C++ joined with their function length; the API sentences above name C# and Swift, and
    # name C++ once the documents of the C++ milestone do (cluster D)
    from headrace.language_table import GRAMMAR_ROWS
    assert {row.name for row in GRAMMAR_ROWS if row.error_functions_unread} == {"go", "java", "kotlin", "rust", "php",
                                                                                "c_sharp", "swift", "cpp"}
    root = _write(tmp_path, {"composer.json": COMPOSER})
    guard = Headrace(str(root))
    interface_only = "<?php\nnamespace App;\ninterface I { public function a(): void; }\n" \
                     "abstract class B { abstract public function b(); }\n"
    assert not any(note.startswith("function length") for note in guard.check_new_code("src/I.php", interface_only)
                   .skipped_checks)


def test_api_quotes_the_php_skip_sentences_of_the_code():
    """The PHP function length sentences are written out in core.FUNCTION_LENGTH_SKIPS"""
    from headrace import core, tree_sitter_parser
    assert core.function_length_skip("PHP", tree_sitter_parser.NOT_INSTALLED) == INSTALL_NOTE
    assert core.function_length_skip("PHP", tree_sitter_parser.UNREADABLE, 2).replace("2", "N") == UNREADABLE_NOTE
    assert '`core.FUNCTION_LENGTH_SKIPS["PHP"]`' in API


def test_api_documents_the_php_recognizer():
    paragraph = _line(API, "`headrace.php_symbols` holds the PHP recognizer.")
    for phrase in ("`php_symbols(code)` returns a `PhpSymbols`", "`namespace`, `namespaces`, `functions`, `types`, "
                   "`constants`, `imports`, and `file_allowed`", "`PhpFunction`", "`PhpType`", "`PhpConstant`",
                   "`PhpImport`", "`is_php_test_path(directories, name)`", "`takes_part_in_duplicates(item, path)`",
                   "`is_generated_php(code)`", "`checkers.base.is_generated(code, \"php\")`"):
        assert phrase in paragraph, phrase
    # line K16 Qt: the records of the use statements past the limit of a statement, documented in their own sentence
    assert ("`PhpSymbols.cuts` holds the records of the `use` statements longer than the limit of a statement, which "
            "record no import (rule `php statements` of `headrace.budgets.TABLE`") in paragraph
    block = API[API.index("`headrace.php_symbols` holds the PHP recognizer."):]
    block = block[block.index("```python"):block.index("```", block.index("```python") + 9)]
    namespace = {}
    exec(compile(block.replace("```python", ""), "API.md", "exec"), namespace)
    symbols = namespace["symbols"]
    assert symbols.namespace == "App\\Models"
    assert [imported.path for imported in symbols.imports] == ["App\\Services\\Mailer", "function:App\\Support\\format_name"]
    assert [(f.name, f.container, f.owner) for f in symbols.functions] == [("getName", "class", "User")]
    for line in ('symbols.namespace                          # "App\\\\Models"',
                 '[i.path for i in symbols.imports]          # ["App\\\\Services\\\\Mailer", '
                 '"function:App\\\\Support\\\\format_name"]',
                 '[(f.name, f.container, f.owner) for f in symbols.functions]   # [("getName", "class", "User")]',
                 'is_php_test_path(["tests", "Unit"], "UserTest.php")         # True'):
        assert line in block, line
    assert namespace["is_php_test_path"](["tests", "Unit"], "UserTest.php") is True


def test_api_documents_php_packages_and_resolution():
    structure = _section(API, "### Scanning and analysis")
    assert ('"php_packages": {"manifests": {...}, "packages": {...}, "prefixes": [...], "classmap": [...], "files": [...],\n'
            '                     "exclude-from-classmap": [...]},') in structure
    assert "# PHP: the Composer model (see headrace.php_packages below); its six parts are empty when the scan holds no .php file" \
        in structure
    paragraph = _line(API, "`php_packages` is the Composer model of the scanned `.php` files")
    for phrase in ("`manifests`, `packages`, `prefixes`, `classmap`, `files`, and `exclude-from-classmap`",
                   "read from the `composer.json` files found on the way from each scanned `.php` file up to the project "
                   "root (`vendor` is never read)", "every scan result carries it, read again on every scan",
                   "the empty model, its six parts empty, when the scan holds no `.php` file"):
        assert phrase in paragraph, phrase
    index = _line(API, "`headrace.php_packages` holds the PHP project model.")
    for phrase in ("`PhpPackageIndex`", "`ResolutionContext.php_packages`", "the rules of section 2 of CONFIG.md",
                   "the `psr-4`, `psr-0`, `classmap`, `files`, and `exclude-from-classmap` entries of its `autoload` and "
                   "`autoload-dev` tables", "`{manifests, packages, prefixes, classmap, files, exclude-from-classmap}`",
                   "and `exclude-from-classmap` lists `[path, dev, package]` for every path whose files the "
                   "classmap leaves out (a leading `/` read as relative to the `composer.json`; `*` matches within "
                   "one path segment and `**` across segments)",
                   "a test file sees the `autoload-dev` directories as well"):
        assert phrase in index, phrase
    resolve = _line(API, "`resolve_targets(importer, imp)` returns every project file an import reaches")
    assert ("for a PHP importer, the file the `use` import reaches through the Composer index of "
            "`ResolutionContext.php_packages` (`PhpPackageIndex`, see `headrace.php_packages` below), or the file of exactly "
            "the path an include names") in resolve
    checker = _line(API, '- `DependencyChecker(layers, language="php", resolution=...)`')
    for phrase in ("`php_packages` (a `headrace.php_packages.PhpPackageIndex`", "the `use` imports and includes",
                   "read from the content of the file, so a file being written is checked by what it says",
                   "`dependency from the 'views' layer on the 'repositories' layer is forbidden "
                   "(App\\Repositories\\UserRepository)`"):
        assert phrase in checker, phrase
    context = _line(API, "`resolve_targets(importer, imp)` returns every project file an import reaches")
    assert ("and the module index of their Rust crates (`rust_crates`, over their `rust_crates` and `imports`), and the "
            "autoload index of their PHP entries (`php_packages`, a `headrace.php_packages.PhpPackageIndex`, over their "
            "`php_packages`, or, when they carry none and `root` is given, the `composer.json` files on disk)") in context
    assert "or the file of exactly the path an include names (no extension is added)" in context
    assert "as `headrace.php_packages.php_package_model` builds it" in _line(
        API, "`php_packages` is the Composer model of the scanned `.php` files")
    for phrase in ("`parse_manifest(text)`", "`find_composer_manifests(root, files)`", "`build_package_model(manifests)`",
                   "`php_package_model(root, entries)`", "`project_php_packages(project_map, root)`",
                   "`PhpPackageIndex(model, entries, imports)`", "`resolve(path, importer)`",
                   "`targets(path, importer)`", "`is_external(path, importer)`", "`locations(path)`",
                   "`include_target(path, importer)`", "`split_import(path)`",
                   "in the order Composer's class loader tries them: every `psr-4` prefix, the longest first and the "
                   "empty prefix last among them, then every `psr-0` prefix, the longest first"):
        assert phrase in index, phrase
    assert "longest prefix first, with `standard`" not in index
    dup = _line(API, '- `DuplicationChecker(language="python", config=None, project_root=None)`')
    assert "The names of a PHP file are compared by their fully qualified names, read from its content" in dup


def test_api_php_packages_example_runs():
    """The headrace.php_packages example of docs/API.md, run: each commented line gives the value in its comment"""
    start = API.index("`headrace.php_packages` holds the PHP project model.")
    block = re.search(r"```python\n(.*?)```", API[start:], re.S).group(1)
    assert block.startswith("from headrace.php_packages import") and API[start:].index("```python") < API[start:].index(
        "`headrace.php_symbols` holds")
    namespace: dict = {}
    checked, pending = 0, []
    for line in block.splitlines():
        code, _, comment = line.partition("  # ")
        if not comment:
            pending.append(code)
            continue
        exec("\n".join(pending), namespace)
        pending = []
        expected = comment.split(": ")[0] if not comment.startswith("[") else comment
        assert eval(code.strip(), namespace) == ast.literal_eval(expected), line
        checked += 1
    assert checked >= 4


def test_api_php_packages_are_in_every_scan(tmp_path):
    """Every scan result carries php_packages, the empty model without .php files"""
    (tmp_path / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    model = Headrace(str(tmp_path)).scan_project()["php_packages"]
    assert tuple(model) == PHP_PACKAGES_KEYS and not any(model.values())
    from headrace.php_packages import PhpPackageIndex  # noqa: F401
    from headrace.sync import ResolutionContext
    assert ResolutionContext(php_packages=None).php_packages is None


def test_api_should_skip_dir_names_composer():
    sentence = _line(API, "When `root` is not given, `should_skip_dir` behaves conservatively:")
    assert ("A `vendor` directory next to a `go.mod`, a `Cargo.toml`, or a `composer.json` (the vendored dependencies of a "
            "nested Go module, Rust crate, or Composer package)") in sentence
    assert ("`var/cache`, `var/log`, `bootstrap/cache`, and `storage/framework` next to a `composer.json` (the output of "
            "Symfony and Laravel)") in sentence
