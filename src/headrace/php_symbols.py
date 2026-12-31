"""
PHP symbols - the regex recognizer for PHP declarations, imports, includes and namespaces

One recognizer serves the scan (the files entries of scanner.ProjectScanner) and the single-file checks (naming, the
test-file check, duplicate detection, generated files), with or without tree-sitter, so both always see the same
names, as go_symbols, jvm_symbols and rust_symbols do. Everything is matched on the masked source
(source_masking.mask_source: the text outside <?php ... ?> blanked, all of a file without an open tag, line and
block comments blanked, the contents of strings, heredocs, nowdocs and backtick strings blanked, #[...] attributes
kept, a lone CR read as a line break), so look-alike text in comments, strings and HTML is never a symbol.

The source is walked once, token by token, with a stack of the blocks it is in, so each item knows what holds it:

- functions: every named function (function name( and function &name(): free functions at namespace level (inside
  if blocks too), methods of classes, interfaces, traits, enums and anonymous classes, and named functions inside
  another function or a closure; the line recorded is the line of the name; closures (function () and arrow
  functions (fn () are no functions, but a closure body holds the functions declared inside it;
- types: class, interface, trait and enum declarations (anonymous classes new class are no types) with the
  abstract, final and readonly modifiers;
- constants: const NAME = at namespace level, class constants const NAME at every visibility (typed constants
  included), and define('NAME', ...) with a literal name (one string literal, the whole first argument) outside
  functions and classes; the enum cases (case Name; and case Name = value;) are listed with them, with the kind
  case: they are no constants and the naming check reads them with a key of their own (a case elsewhere is a switch
  label);
- imports: use declarations at namespace level only (never the trait use of a class body nor the use (...) of a
  closure), each path as written with \\ kept and the leading \\ dropped, {a, b as c} groups expanded to one path
  each, the alias dropped from the path and kept on the record, and the kind as a prefix: a class import as the bare
  path, use function A\\b as function:A\\b, use const A\\B as const:A\\B; and the includes: require and include
  (_once) with a literal path, __DIR__ . '/x.php' or dirname(__FILE__) . '/x.php' (dirname(__DIR__) and a levels
  argument too), recorded relative to the file as ./x.php or ../x.php (a bare literal lib/x.php as ./lib/x.php; a \\
  separator read as /, a single-quoted literal unescaped as PHP reads it, an absolute path such as /x, C:\\x or a
  UNC share dropped);
- namespaces: namespace X; and the braced namespace X { } (and namespace { }) blocks, each item recording the
  namespace it is declared in;
- the attributes written on each item (#[Test], #[DataProvider('cases')]), the if (!function_exists('name')) guard
  of a free function (see takes_part_in_duplicates for the forms), and whether a method is a test (#[Test], a @test
  docblock line directly above it, or a name starting with test);
- the phpcs suppressions, read from the comments: // phpcs:ignore (any sniff list after it) or
  @codingStandardsIgnoreLine on the item's line, or in a comment on a line of its own directly above it (a comment
  after code covers its own line only), an item inside a phpcs:disable ...
  phpcs:enable (or @codingStandardsIgnoreStart ... @codingStandardsIgnoreEnd) range (to the end of the file without
  an end), and phpcs:ignoreFile (or @codingStandardsIgnoreFile) for the whole file.

Keywords are matched as PHP code writes them in practice (lower case); a name after -> or :: and a name with a \\
next to it are never a keyword.
"""
import re
from typing import Iterable, List, Tuple

# Only source_masking and the PHP modules split out of this one: checkers.base asks this module whether a file is
# generated and whether a path is a test path, so it imports nothing from the checkers
from .language_table import PHP_TEST_DIR_NAMES  # (re-exported: moved to language_table)
from .source_masking import _head
from .source_masking import _word, line_at, mask_source, newline_offsets  # noqa: F401  (kept from before the split)
from .php_syntax import (  # noqa: F401  (re-exported: moved to php_syntax)
    PhpConstant, PhpFunction, PhpImport, PhpNamespace, PhpSymbols, PhpType, _ATTRIBUTE_NAME, _KIND_WORDS, _PHP_USE,
    _SINGLE_QUOTED_ESCAPE, _SUPPRESSION, _Suppressions, _TEST_ATTRIBUTE, _TEST_DOC, _USE_TOKEN,
    _WINDOWS_ABSOLUTE, _after_unbraced_else, _attribute_names, _closing_brackets, _closing_parentheses, _include_path,
    _is_test_attribute, _literal, _matching_bracket, _php_use_paths, _skip_to, _split_top_level, _string_value,
    php_lower, use_imports)
from .php_guards import (  # noqa: F401  (re-exported: moved to php_guards)
    _ALTERNATIVE_COLON, _GUARD, _GUARD_CONJUNCT, _IF_CONDITION)
from .php_walk import (  # noqa: F401  (re-exported: moved to php_walk)
    _AFTER_DEFINED_NAME, _AFTER_KEYWORD, _CASE_NAME, _CLOSURE, _CONSTANT_MODIFIERS, _CONSTANT_NAME, _DEFINE,
    _DEFINED_NAME, _FUNCTION_MODIFIERS, _Frame, _GUARD_FORMS, _MARKER_HINT, _NAMESPACE, _NEW_CLASS, _PHP_FUNCTION,
    _PHP_INCLUDE, _PHP_INCLUDE_DIR, _PHP_TYPE, _STATEMENT_LIMIT, _TYPE_KINDS, _TYPE_MODIFIERS, _WALK, php_symbols)


# ---------- the walk ----------


def php_constant_entry(constant: PhpConstant) -> str:
    """How the constants field of a scan entry records a constant: a namespace-level const as its name (it lives in
    the namespace the entry records), a define as its fully qualified name with a leading \\ (\\APP_STARTED,
    \\App\\DEBUG: define ignores the file's namespace), a class constant as Type::NAME (class@anonymous::NAME for an
    anonymous class), an enum case as Enum::Name (as code reads it)"""
    if constant.container:
        return f"{constant.owner or 'class@anonymous'}::{constant.name}"
    if constant.kind == "define":
        return "\\" + (f"{constant.namespace}\\{constant.name}" if constant.namespace else constant.name)
    return constant.name


# ---------- duplicate detection and test paths ----------

# The directory names below which a PHP file is a test file, at any depth (matched as written), PHP_TEST_DIR_NAMES: the
# table of languages holds them, as init proposes them for the family (FamilyRow.test_dir_names), and this module
# re-exports them
# The file name endings of PHP test files: PHPUnit's *Test.php and *.test.php
PHP_TEST_SUFFIXES = ("Test.php", ".test.php")


def is_php_test_path(directories: Iterable[str], name: str) -> bool:
    """Whether a PHP file is a test file by its path: it lies below a directory named tests, test, Tests, Test, spec
    or __tests__ at any depth, or its name ends in Test.php or .test.php (directories are the path's directory
    components, name its file name)"""
    return any(part in PHP_TEST_DIR_NAMES for part in directories) or name.endswith(PHP_TEST_SUFFIXES)


def takes_part_in_duplicates(item, path: str = "") -> bool:
    """Whether a PhpFunction or PhpType takes part in duplicate detection (the one rule of files[].exported_functions,
    files[].exported_types and the check): a free function (not a method, not inside another function) that no
    if (!function_exists(...)) guards, or a class-like type at namespace level; never an item of a test file (path,
    the file's project-relative path, see is_php_test_path) and never a constant.

    The guard names the function as a string literal ('name', its namespace optional) or as __NAMESPACE__ . '\\name'
    (read in the namespace the if statement is in), negated with !, as the whole condition or as one && conjunct of it
    (if (\\PHP_VERSION_ID < 80000 && !function_exists('name'))), and it holds a braced block, the alternative syntax
    if (...): ... endif; (up to its matching endif: every alternative-syntax if (...): ends at its own endif, else:,
    elseif (...): and else if open and close nothing), or the one statement after the condition."""
    if path:
        parts = path.replace("\\", "/").split("/")
        if is_php_test_path(parts[:-1], parts[-1]):
            return False
    if isinstance(item, PhpFunction):
        return item.container == "" and not item.guarded
    if isinstance(item, PhpType):
        return item.container == ""
    return False


# ---------- generated files ----------

# The marker comments of generated files within the first GENERATED_HEADER_LINES lines: @generated, DO NOT EDIT
# and auto-generated, in any case (Doctrine proxies, Symfony container dumps, protobuf GPBMetadata)
GENERATED_HEADER_LINES = 20
_GENERATED_MARKER = re.compile(r"@generated\b|do\s+not\s+edit|auto-generated", re.IGNORECASE)


def is_generated_php(code: str) -> bool:
    """Whether a PHP file is generated: a comment within its first 20 lines holds @generated, DO NOT EDIT or
    auto-generated (any case). Text in strings and HTML is no marker. Such a file is not written by hand, so naming,
    file length, function length and the test-file check do not apply to it (core.GENERATED_FILE_SKIPS), and it takes no
    part in duplicate detection."""
    head = _head(code or "", GENERATED_HEADER_LINES)
    comments: List[Tuple[int, int]] = []
    mask_source(head, "php", comments)
    return any(_GENERATED_MARKER.search(head, start, end) for start, end in comments)
