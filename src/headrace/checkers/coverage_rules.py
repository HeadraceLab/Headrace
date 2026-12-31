"""
Test-file rules - the file-name tables and the rules that decide which source files need a test file

The default test-file names of each language, the files each language exempts (Rust, PHP, C# and Swift rules), the
Go platform suffixes, the validation of configured test-file patterns, and the sorted index the configured patterns
are matched against. Split out of checkers/coverage, which re-exports every name; at module level it imports
only checkers/base from the package (the PHP, C# and Swift rules import their recognizer when they run, as before).
"""
import bisect
import errno
import os
import posixpath
import re
import stat
import string
from typing import Any, FrozenSet, List, NamedTuple, Optional, Tuple

from .base import Violation, file_extension, ruled
from ..language_checks import BUILT_IN_NAMES, TEST_FILE_READS, CodeReading
# The default test-file names of each language are columns of the table of languages (re-exported here)
from ..language_table import ROWS as LANGUAGE_ROWS
from ..language_table import (CPP_TEST_NAMES, CSHARP_TEST_NAMES, JVM_TEST_EXTENSIONS,  # noqa: F401
                              JVM_TEST_NAMES, PHP_TEST_NAMES, SWIFT_TEST_NAMES)
# The source extensions of the languages whose rows say so (the table's extension constants)
from ..language_suffixes import (CSHARP_SUFFIXES, GO_SUFFIXES, JVM_SUFFIXES, PHP_SUFFIXES, RUST_SUFFIXES,
                                 SWIFT_SUFFIXES)

PYTHON_SOURCES = (".py", ".pyw")
JS_SOURCES = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts")
JS_TEST_EXTENSIONS = ("js", "jsx", "ts", "tsx", "mjs", "cjs", "mts", "cts")
GO_SOURCES = GO_SUFFIXES
JVM_SOURCES = JVM_SUFFIXES
RUST_SOURCES = RUST_SUFFIXES
# The test files named after a Rust source file <stem>.rs: tests/<stem>.rs (an integration test named after the
# module; it counts in any test directory), <stem>_test.rs and <stem>_tests.rs
RUST_TEST_NAMES = ("{stem}.rs", "{stem}_test.rs", "{stem}_tests.rs")
# Rust files that need no test: crate roots, module directories and the build script
RUST_EXEMPT_NAMES = frozenset({"lib.rs", "main.rs", "mod.rs", "build.rs"})
PHP_SOURCES = PHP_SUFFIXES
CSHARP_SOURCES = CSHARP_SUFFIXES
SWIFT_SOURCES = SWIFT_SUFFIXES
# The default form of the suggested C++ test name; the commonest form among the project's C++ test files replaces it
# (a tie keeps it: follow-up item 29)
CPP_DEFAULT_TEST_NAME = CPP_TEST_NAMES[0]


def cpp_test_name_form(stem: str) -> Optional[str]:
    """The form of CPP_TEST_NAMES (without its extension) a C++ test file's stem has, the first in that order, with a
    non-empty source stem; None for none"""
    for form in CPP_TEST_NAMES:
        before, _, after = form[:-len("{ext}")].partition("{stem}")
        if len(stem) > len(before) + len(after) and stem.startswith(before) and stem.endswith(after):
            return form
    return None


# The suggested Python test names: the first default pattern, and the other form, which replaces it when more of the
# project's Python test files have it (a tie or no test file keeps the default: ruling D5 of 2026-11-12)
PYTHON_DEFAULT_TEST_NAME, PYTHON_SUFFIX_TEST_NAME = "test_{stem}.py", "{stem}_test.py"


def python_test_form(name: str) -> Optional[str]:
    """The Python test-name form a file name has: PYTHON_DEFAULT_TEST_NAME for test_<x>.py, PYTHON_SUFFIX_TEST_NAME
    for <x>_test.py (both are test files wherever they lie, checkers.base.is_test_path); None for any other name and
    for one that has both forms, which has no say in the project's convention"""
    if not name.endswith(".py") or name.startswith("test_") == name[:-3].endswith("_test"):
        return None
    return PYTHON_DEFAULT_TEST_NAME if name.startswith("test_") else PYTHON_SUFFIX_TEST_NAME


def python_test_style(forms: List[str]) -> str:
    """The suggested Python test-name form for the forms of the project's Python test files (python_test_form)"""
    suffixed = forms.count(PYTHON_SUFFIX_TEST_NAME) > forms.count(PYTHON_DEFAULT_TEST_NAME)
    return PYTHON_SUFFIX_TEST_NAME if suffixed else PYTHON_DEFAULT_TEST_NAME
# The GOOS and GOARCH values the Go toolchain knows (go/build's knownOS and knownArch): a .go file whose stem ends in
# _<GOOS>, _<GOARCH> or _<GOOS>_<GOARCH> is a build-constraint variant of the stem before the suffix
GOOS = frozenset({
    "aix", "android", "darwin", "dragonfly", "freebsd", "hurd", "illumos", "ios", "js", "linux", "nacl", "netbsd",
    "openbsd", "plan9", "solaris", "wasip1", "windows", "zos"})
GOARCH = frozenset({
    "386", "amd64", "amd64p32", "arm", "armbe", "arm64", "arm64be", "loong64", "mips", "mipsle", "mips64",
    "mips64le", "mips64p32", "mips64p32le", "ppc", "ppc64", "ppc64le", "riscv", "riscv64", "s390", "s390x",
    "sparc", "sparc64", "wasm"})
# Source files that do not require a matching test: package markers and entry points (doc.go holds the package
# documentation, main.go the program entry point, like __main__.py; package-info.java and module-info.java hold the
# package's and the module's declarations)
EXEMPT_NAMES = frozenset({"__init__.py", "__main__.py", "conftest.py", "setup.py", "doc.go", "main.go",
                          "package-info.java", "module-info.java"})
# Errors treated as "does not exist" when probing for test files: the same ones as pathlib's is_file, plus file name too
# long (such a test file cannot exist; whether the source file itself is usable is decided by the check entry point);
# other errors (no permission on a directory, etc.) mean the path cannot be used and are reported as error-level
# violations
_ABSENT_ERRNOS = frozenset({errno.ENOENT, errno.ENOTDIR, errno.ELOOP, errno.EBADF, errno.ENAMETOOLONG})
_ABSENT_WINERRORS = frozenset({1921})  # Windows: too many levels of symbolic links (equivalent to ELOOP)


def _rust_needs_no_test(rel: str) -> bool:
    """Whether a Rust file lies where cargo keeps binaries and examples, which need no test: below src/bin, or below
    an examples directory outside src"""
    directories = rel.split("/")[:-1]
    for index, part in enumerate(directories):
        if part == "src":
            return index + 1 < len(directories) and directories[index + 1] == "bin"
        if part == "examples":
            return True
    return False


# PHP files that need no test: bootstrap.php, and the files below database/migrations (Laravel migrations)
PHP_EXEMPT_NAMES = frozenset({"bootstrap.php"})
PHP_EXEMPT_DIRECTORIES = ("database", "migrations")


def _php_needs_no_test(rel: str, name: str, code: Optional[str]) -> bool:
    """Whether a PHP file needs no test: bootstrap.php, a file below database/migrations, or, by its content (code,
    the content the check is given; without it this part of the rule does not apply, the disk is not read), a file
    that declares no class-like type and no function outside an anonymous class (configuration arrays, routes,
    templates, front controllers) or one whose types are all interfaces and that declares no free function"""
    if name in PHP_EXEMPT_NAMES:
        return True
    directories = rel.split("/")[:-1]
    if any(directories[i:i + 2] == list(PHP_EXEMPT_DIRECTORIES) for i in range(len(directories) - 1)):
        return True
    if code is None:
        return False
    from ..php_symbols import php_symbols
    symbols = php_symbols(code)
    functions = [function for function in symbols.functions if function.container != "anonymous"]
    if not symbols.types:
        return not functions
    return all(declared.kind == "interface" for declared in symbols.types) \
        and not any(function.container in ("", "function") for function in functions)


# The directory below which C# files need no test: the migrations Entity Framework Core writes
CSHARP_EXEMPT_DIRECTORY = "Migrations"
# The kinds of type whose methods a C# file has to test (an interface's default methods need none)
_CSHARP_TESTED_CONTAINERS = frozenset({"class", "struct", "record", "record struct", "extension"})


def _csharp_needs_no_test(rel: str, code: Optional[str]) -> bool:
    """Whether a C# file needs no test: a file below a Migrations directory, or, by its content (code, the content
    the check is given; without it this part of the rule does not apply, the disk is not read), a file that declares
    no method with a body in a class, struct, record or extension block: only interfaces, enums, delegates, records
    and classes without methods (properties are no methods), or nothing (GlobalUsings.cs, AssemblyInfo.cs, a
    Program.cs of top-level statements, whose local functions are no methods)"""
    if CSHARP_EXEMPT_DIRECTORY in rel.split("/")[:-1]:
        return True
    if code is None:
        return False
    from ..csharp_symbols import csharp_symbols
    return not any(function.kind == "method" and function.has_body and function.container in _CSHARP_TESTED_CONTAINERS
                   for function in csharp_symbols(code).functions)


# The Swift target kinds whose files need no test (programs, build plugins and macro implementations), and the word
# that marks a benchmark package
_SWIFT_UNTESTED_KINDS = frozenset({"executableTarget", "plugin", "macro"})
_SWIFT_BENCHMARKS = "Benchmarks"
# The entry-point attributes: @main, and the older @UIApplicationMain and @NSApplicationMain of UIKit and AppKit apps
_SWIFT_MAIN_ATTRIBUTES = frozenset({"main", "UIApplicationMain", "NSApplicationMain"})


def _swift_bases(stem: str) -> List[str]:
    """The stems a Swift source file is tested under: its stem, the part before its first + (Type+Category), and the
    part before its first . (a dotted stem), each once"""
    bases = [stem]
    for mark in ("+", "."):
        if mark in stem and not stem.startswith(mark):
            bases.append(stem.split(mark, 1)[0])
    return list(dict.fromkeys(bases))


class _SwiftTests(NamedTuple):
    """The test modules that test a Swift file's module (modules, SwiftModuleIndex.tested_by) and the index: where
    the test-file check also looks for the file's tests (see TestCoverageChecker._csharp_project_test)"""
    index: Any
    modules: FrozenSet[str]


def _swift_declares_main(symbols) -> bool:
    """Whether a Swift file, by its symbols (swift_symbols), declares a type with an entry-point attribute (@main,
    @UIApplicationMain, @NSApplicationMain)"""
    return any(_SWIFT_MAIN_ATTRIBUTES.intersection(declared.attributes) for declared in symbols.types)


def _swift_declares_no_tested_code(code: str) -> bool:
    """Whether a Swift file declares no func with a body anywhere (in a type, an extension or at the top level;
    initializers, subscripts and computed properties are no funcs) or declares an entry-point type (@main,
    @UIApplicationMain, @NSApplicationMain)"""
    from ..swift_symbols import swift_symbols
    symbols = swift_symbols(code)
    if any(_SWIFT_MAIN_ATTRIBUTES.intersection(declared.attributes) for declared in symbols.types):
        return True
    return not any(function.has_body and function.kind in ("func", "local", "operator")
                   for function in symbols.functions)


def _is_regular_file(path) -> bool:
    """Whether this is a regular file (following symlinks). False when it does not exist (including file name too long);
    any other probe failure raises OSError. Path.is_file is not used: Python versions handle these errors differently
    (some raise, others always return False)."""
    try:
        return stat.S_ISREG(os.stat(path).st_mode)
    except OSError as e:
        if e.errno in _ABSENT_ERRNOS or getattr(e, "winerror", None) in _ABSENT_WINERRORS:
            return False
        raise


# Placeholders allowed in test_presence.patterns: {stem} (file name without extension), {name} (file name with
# extension), {ext} (extension without the dot), {dir} (the source file's directory relative to the project root, in a
# path pattern only)
PATTERN_PLACEHOLDERS = ("stem", "name", "ext", "dir")
_GLOB_SPECIAL = re.compile(r"([*?\[])")
_GLOB_START = re.compile(r"[*?\[]")


def patterns_problem(value: Any) -> Optional[str]:
    """Why a test_presence.patterns value is invalid (None when it is valid): it must be a non-empty list of non-empty
    strings, or the append form {append: <such a list>} and no other key (config_form.appended; answer 4.2), and each
    template may use only the placeholders {stem}, {name}, {ext} and {dir}, {dir} only in a path pattern (one with a
    /) (no conversion or format spec; literal braces are written {{ and }})"""
    if isinstance(value, dict):
        from ..config_form import appended
        value = appended(value)
        if value is None:
            return "should be a non-empty list of strings or {append: [...]}"
        if value == []:  # an empty append adds nothing: as if the line were not written (queue row TP-4)
            return None
    if not isinstance(value, list) or not value:
        return "should be a non-empty list of strings"
    for item in value:
        if not isinstance(item, str) or not item.strip():
            return "should be a non-empty list of strings"
        from ..visible import shown_value  # class E: a value as written, one escape (visible) where it is printed
        shown = shown_value(item)
        try:
            fields = [(field, conversion, spec) for _text, field, spec, conversion in string.Formatter().parse(item)
                      if field is not None]
        except ValueError:
            return f"has a pattern with an unmatched brace ({shown}; write a literal brace as {{{{ or }}}})"
        for field, conversion, spec in fields:
            if field not in PATTERN_PLACEHOLDERS or conversion or spec:
                return (f"has a pattern with an unknown placeholder ({shown}; the placeholders are "
                        f"{', '.join('{' + p + '}' for p in PATTERN_PLACEHOLDERS)})")
        if "/" not in item and any(field == "dir" for field, _conversion, _spec in fields):
            return f"has a pattern with the placeholder {{dir}} but no / ({shown}; {{dir}} needs a path pattern, one with a /)"
    return None


def _glob_literal(text: str) -> str:
    """Escape text so that it matches only itself in an fnmatch pattern or a path glob"""
    return _GLOB_SPECIAL.sub(r"[\1]", text)


def _fill(template: str, filename: str, literal: bool = True, directory: str = "") -> str:
    """Fill in a pattern template for a source file name and its directory (project-relative, POSIX, without a trailing
    slash; empty in the root, where the / after {dir} is dropped); with literal, the values are escaped for glob
    matching, the directory component by component"""
    stem, ext = posixpath.splitext(filename)
    values = {"stem": stem, "name": filename, "ext": ext[1:], "dir": directory}
    if literal:
        values = {key: _glob_literal(value) for key, value in values.items()}
        values["dir"] = "/".join(_glob_literal(part) for part in directory.split("/"))
    filled, drop_slash = [], False
    for text, field, _spec, _conversion in string.Formatter().parse(template):
        filled.append(text[1:] if drop_slash and text.startswith("/") else text)
        drop_slash = field == "dir" and not directory
        if field is not None:
            filled.append(values[field])
    return "".join(filled)


def _literal_ends(pattern: str) -> Tuple[str, str]:
    """(prefix, suffix): the literal text before the first wildcard and after the last one, which every match starts
    and ends with. A pattern without wildcards has no suffix (a path glob without wildcards also matches below it), and
    the / before a leading ** is left out of the prefix (in a path glob, "a/**" also matches "a" itself)."""
    first = _GLOB_START.search(pattern)
    if first is None:
        return pattern, ""
    prefix = pattern[:first.start()]
    if pattern.startswith("**", first.start()) and prefix.endswith("/"):
        prefix = prefix[:-1]
    last = max(pattern.rfind(ch) for ch in "*?]")
    return prefix, pattern[last + 1:] if last >= first.start() else ""


def _prefix_range(items: List[str], prefix: str) -> Tuple[int, int]:
    """Index range of the items of a sorted list that start with prefix (a superset when prefix ends with the
    largest code point)"""
    if not prefix or prefix[-1] == "\U0010ffff":
        return 0, len(items)
    low = bisect.bisect_left(items, prefix)
    return low, bisect.bisect_left(items, prefix[:-1] + chr(ord(prefix[-1]) + 1), low)


class _SortedIndex:
    """Strings sorted forwards and backwards, so the candidates for a glob can be narrowed down by its literal prefix
    or suffix before the glob itself is matched"""

    def __init__(self, items):
        self.forward = sorted(items)
        self.backward = sorted(item[::-1] for item in self.forward)

    def candidates(self, pattern: str):
        prefix, suffix = _literal_ends(pattern)
        low, high = _prefix_range(self.forward, prefix)
        if suffix:
            back_low, back_high = _prefix_range(self.backward, suffix[::-1])
            if back_high - back_low < high - low:
                return (self.backward[i][::-1] for i in range(back_low, back_high))
        return (self.forward[i] for i in range(low, high))


def go_generic_stems(stem: str) -> List[str]:
    """The stems a Go build-constraint variant stands for, without its GOOS and GOARCH suffixes: ["foo"] for
    foo_linux and foo_amd64, ["foo_linux", "foo"] for foo_linux_amd64. The suffixes are read as the Go toolchain
    reads them (go/build's goodOSArchFile): on the part of the stem before its first dot, so foo_linux.pb gives
    foo.pb, and the part before the first underscore is never a suffix, so linux.go has none and linux_amd64.go is
    constrained by amd64 alone (its generic stem is linux). Empty when the stem has no such suffix."""
    head, dot, tail = stem.partition(".")
    parts = head.split("_")
    tags = parts[1:]
    stems = []
    if len(tags) >= 2 and tags[-2] in GOOS and tags[-1] in GOARCH:
        stems = ["_".join(parts[:-1]), "_".join(parts[:-2])]
    elif len(tags) >= 1 and (tags[-1] in GOOS or tags[-1] in GOARCH):
        stems = ["_".join(parts[:-1])]
    return [base + dot + tail for base in stems]


def go_custom_variant_stem(stem: str) -> Optional[str]:
    """The stem a Go file with a //go:build constraint and a custom suffix stands for: the stem without its last
    _suffix (command_win -> command, binding_nomsgpack -> binding), read on the part before the first dot as
    go_generic_stems reads it; None when the stem has no underscore after its first character"""
    head, dot, tail = stem.partition(".")
    base, underscore, _suffix = head.rpartition("_")
    if not underscore or not base:
        return None
    return base + dot + tail


def _probe_error(rel: str, error: BaseException) -> Violation:
    """Error-level violation when probing a path fails (no permission on a directory, contains NUL, etc.); the reason
    carries no absolute path"""
    if isinstance(error, OSError):
        reason = error.strerror or type(error).__name__
    else:
        reason = str(error) or type(error).__name__
    return Violation(type="path", severity="error", file=rel,
                     message=f"cannot access the path, so the corresponding test file cannot be checked: {reason}",
                     suggestion="make sure the path is valid (the directory is accessible), then check again")


# The finding of the test-file check, the same in every family (W14a): the message has no file-specific part; the
# example test file is in the suggestion. With a pattern list in effect for the file, the finding names the patterns
# (rework RW7), since a pattern such as {dir}/tests/test_*.py does not look by file name
NO_TEST_FILE_MESSAGE = "no test file named after this file was found (the check goes by file name)"
# The finding of a file whose code the check reads as well (language_checks.TEST_FILE_READS; review of engine-matrix, N7)
NO_TEST_FILE_READING_MESSAGE = ("no test file named after this file was found (the check goes by file name and reads "
                                "{words})")


def code_read(path: str) -> Optional[CodeReading]:
    """What the test-file check reads of the code of a file at path (language_checks.TEST_FILE_READS: the words of the
    file's language, by its extension), None where the file's name alone decides"""
    suffix = file_extension(path)
    return next((TEST_FILE_READS[row.name] for row in LANGUAGE_ROWS if row.name in TEST_FILE_READS
                 and suffix in {extension.lower() for extension in row.extensions}), None)
NO_PATTERN_MATCH_MESSAGE = "no test file matching test_presence.patterns was found"
# With a plain list: a reading that decides whether the file needs a test (a reading of the built-in names is none)
NO_PATTERN_MATCH_READING_MESSAGE = NO_PATTERN_MATCH_MESSAGE + " (the check reads {words})"
# With the append form: the default names and the patterns were looked for, main's two phrases joined
NO_APPENDED_MATCH_MESSAGE = ("no test file named after this file or matching test_presence.patterns was found (the "
                             "check goes by file name and by test_presence.patterns)")
NO_APPENDED_MATCH_READING_MESSAGE = NO_APPENDED_MATCH_MESSAGE[:-1] + " and reads {words})"


def finding_words(rel: str, patterns: bool = False, appended: bool = False) -> str:
    """The message of the test-file finding of rel: what was looked for (the default names, a plain list of
    test_presence.patterns, or both under the append form) and what was read of the code (code_read; under a plain
    list a reading that serves the built-in names alone is none)"""
    words = code_read(rel)
    if appended:
        return NO_APPENDED_MATCH_READING_MESSAGE.format(words=words) if words else NO_APPENDED_MATCH_MESSAGE
    if patterns:
        read = words is not None and words.serves != BUILT_IN_NAMES
        return NO_PATTERN_MATCH_READING_MESSAGE.format(words=words) if read else NO_PATTERN_MATCH_MESSAGE
    return NO_TEST_FILE_READING_MESSAGE.format(words=words) if words else NO_TEST_FILE_MESSAGE


def missing_test_violation(rel: str, severity: str, example: str, patterns: bool = False,
                           appended: bool = False) -> Violation:
    """The test-file finding of a source file for which no test file was found, with an example test file name;
    patterns: whether test_presence.patterns is in effect for the file; appended: in the append form (its words:
    finding_words)"""
    message = finding_words(rel, patterns, appended)
    if patterns:
        return ruled(Violation(type="test_presence", severity=severity, message=message, file=rel,
                               suggestion=f"consider adding a test file (for example {example}), or adjust "
                                          "test_presence.patterns"), "test_presence.patterns")
    return ruled(Violation(type="test_presence", severity=severity, message=message, file=rel,
                           suggestion=f"consider adding a test file (for example {example}), or name the project's "
                                      "test files in test_presence.patterns"), "test_presence.enabled")
