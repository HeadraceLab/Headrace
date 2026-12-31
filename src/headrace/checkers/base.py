import posixpath
import re
import sys
from dataclasses import dataclass
from typing import List, Optional, Tuple

from ..globs import (_ANY, _STAR, _CharSet, _Component, _char_set, _find_piece, _glob_tokens, _piece, _piece_at,  # noqa: F401
                     _NamePattern, _compile_name_glob, name_glob_match)
from ..js_masking import _mask_js_comments  # noqa: F401  (still offered by base)
# newline_offsets and line_at live in source_masking (which jvm_symbols uses without the checkers) and are
# re-exported from here
from ..source_masking import line_at, newline_offsets  # noqa: F401
from ..languages import (CPP_SUFFIXES, CSHARP_SUFFIXES, JAVASCRIPT_SUFFIXES, JS_TS_LANGUAGES, JVM_SUFFIXES, PHP_SUFFIXES,
                         PYTHON_SUFFIXES, R_SUFFIXES, RUST_SUFFIXES, SWIFT_SUFFIXES, TYPESCRIPT_SUFFIXES, family_language,
                         is_swift_manifest, language_family, language_names)
from ..language_table import EVERY_SCAN_FAMILIES, family_row_of_language_or_family, language_family_row
from ..parse_isolation import (FILE_TOTAL_ESTIMATE, IMPORT_STATEMENT, NESTED_TOO_DEEP, TOO_COMPLEX,  # noqa: F401  (still offered by base)
                               WORST_CASE_ESTIMATE)
from ..visible import counted_rest
from ..utils import NO_PARSE_THREAD_PREFIX, PARSE_THREAD_DIED_PREFIX, SOURCE_TOO_LARGE_PREFIX  # noqa: F401  (still offered by base)
from ..source_decoding import decode_as_declared, NOT_AS_DECLARED
from .path_globs import (normalize_rel_path, normalize_name, listed_slashes, normalize_listed_path, platform_slashes,  # noqa: F401  (re-exported)
                         directory_form,
                         non_directory_parent, _PathGlob, compile_glob, glob_match, path_in_scope, scope_parts,
                         name_matches, ignore_pattern_matches, split_patterns)
from .python_source import (_WORST_CASE_ESTIMATE,  # noqa: F401  (re-exported: moved to python_source)
                            _FILE_TOTAL_ESTIMATE, _IMPORT_STATEMENT, _PARSER_STACK_OVERFLOW, _SKIPPED_CHECKS,
                            _SYNTAX_ADVICE, _RAISE_LIMITS, _IGNORE_GENERATED, _NEWER_PYTHON, _memory_advice, _ADVICE,
                            _TOO_COMPLEX_KINDS, _memory_error_kind, _parse_error_kind, _advice_kind,
                            _hits_nesting_limit, source_encoding_problem, _first_two_lines,
                            declared_encoding)
from .js_source import (_NOT_NEWLINE, blank_out, mask_js,  # noqa: F401  (re-exported: moved to js_source)
                        blank_js_strings, _non_space_ranges, _JS_NAME_EXTRA, _JS_IDENT_START, _JS_IDENT_CHAR, _JS_IDENT,
                        _js_keyword, _JS_PARENS, _TS_GENERIC, _TS_ANNOTATION_MAX, _TS_VARIABLE_ANNOTATION,
                        _JS_FUNCTION_VALUE, JS_FUNCTION_DECL, JS_CLASS_DECL, JS_CONST_DECL, _declarations_in,
                        js_declarations, js_function_names, js_symbols, js_symbols_in)
from .family_test_rules import _is_jvm_test_path, _is_rust_test_path, is_r_test_path, is_test_dir_name


@dataclass
class Violation:
    """A code violation"""
    type: str
    severity: str
    message: str
    line: int = 0
    file: str = ""
    suggestion: str = ""


RULE = "_rule"  # the rule a checker states on its finding, as data: (key, the names of its entries)


def ruled(violation: Violation, key: str, *entries: str) -> Violation:
    """A finding a rule makes: the key of the table of keys whose value makes it, an entry of a list written [] (such
    as layers[].forbidden_dependencies[]), and the name of each entry the key's [] stand for, in order. The statement
    travels as data (RULE); CoreChecker.name_rules writes rule_id from it and looks its source up (config_sources)"""
    violation.__dict__[RULE] = (key, entries)
    return violation


class Unmeasured(str):
    """A skipped_checks note that says something about this file could not be measured in this run (rework B3-9):
    function lengths tree-sitter could not measure (the extra missing, a limit, a failure, functions it could not
    read) and the duplicate-body caps. Equal to its text everywhere; the baseline's ratchet tells it apart by type,
    that is by where it was produced, and leaves the entries of such a file as they were"""
    __slots__ = ()


# The extension tables are defined once, in headrace.languages (which depends on nothing else)
PYTHON_EXTENSIONS = PYTHON_SUFFIXES
JAVASCRIPT_EXTENSIONS = JAVASCRIPT_SUFFIXES
TYPESCRIPT_EXTENSIONS = TYPESCRIPT_SUFFIXES
JS_FAMILY = JS_TS_LANGUAGES


# How NTFS spells the main data stream: 'a.py::$DATA' is a.py itself (the stream type is case-insensitive)
_MAIN_DATA_STREAM = "::$data"


def windows_file_name(path: str) -> str:
    """The name a file name actually refers to on Windows, with the main data stream suffix '::$DATA' and trailing dots and
    spaces removed ('a.py::$DATA', 'a.py.' and 'a.py ' are all a.py). Used only to classify by file name (language, test
    file, naming), never to access files."""
    name = posixpath.basename(normalize_rel_path(path))
    while True:
        stripped = name.rstrip(". ")
        if stripped.lower().endswith(_MAIN_DATA_STREAM):
            stripped = stripped[:-len(_MAIN_DATA_STREAM)]
        if stripped == name:
            return name
        name = stripped


def file_extension(path: str) -> str:
    """Lower-case extension, taken after windows_file_name has removed the main data stream suffix and trailing dots and
    spaces."""
    return posixpath.splitext(windows_file_name(path))[1].lower()


# TypeScript declaration files: .d.ts, .d.mts, .d.cts, plus declarations for any extension, <name>.d.<extension>.ts
# (such as styles.d.css.ts)
_TS_DECLARATION = re.compile(r"\.d\.(?:[mc]?ts|[^./]+\.ts)$")


def is_declaration_file(path: str) -> bool:
    """Whether this is a type declaration or stub file (TypeScript .d.ts / .d.mts / .d.cts, Python .pyi): it holds only
    declarations and no implementation, so it is the same thing as a function of the same name in the implementation file
    (not a duplicate), and it needs no matching test. The file name is normalized with windows_file_name and compared
    case-insensitively."""
    name = windows_file_name(path).lower()
    if not name:
        return False
    return name.endswith(".pyi") or bool(_TS_DECLARATION.search(name))


def language_for_path(path: str, project_language, cpp_roots=None) -> Optional[str]:
    """Choose the checking language from the target file's extension: .py/.pyi/.pyw is python, and the JS/TS extensions
    are javascript/typescript respectively; any other extension that belongs to the source files of the project language
    (a string), or of one language of the project's set (an iterable of names, the primary first), uses the language
    it names within that language's family (in a Java or Kotlin project .java is java and .kt is kotlin; see
    languages.family_language), which for the other languages is the language itself; all remaining files
    (documentation, configuration, Kotlin scripts, Cython, the Swift package manifests Package.swift and
    Package@swift-*.swift, the files of a family outside the set, etc.) return None and get no language-specific checks.
    The families every scan reads (EVERY_SCAN_FAMILIES) are named by their extensions alone, above.
    The .h rule: when a family whose row has root_only_suffixes is in the set but is not the primary's, a file of one
    of those extensions outside every root of cpp_roots (repository-relative POSIX directories, "." for the root; None
    or empty: no root) returns None, so a C or Objective-C header of another family's code is not checked as C++.
    cpp_roots holds the roots of every family of the rule as one tuple (project_map.cpp_header_roots): today C++ is
    the one such family, so they are C++'s roots exactly; a second family given the column needs the roots held per
    family first (queue row h-rule-roots-pooled-across-families)."""
    ext = file_extension(path)
    if ext in PYTHON_EXTENSIONS:
        return "python"
    if ext in JAVASCRIPT_EXTENSIONS:
        return "javascript"
    if ext in TYPESCRIPT_EXTENSIONS:
        return "typescript"
    names = language_names(project_language)
    others = tuple(name for name in names if language_family(name) not in EVERY_SCAN_FAMILIES)
    if not others or not ext or is_swift_manifest(path):
        return None
    language = family_language(ext, others)
    row = language_family_row(language)
    if (row is not None and ext in row.root_only_suffixes and language_family_row(names[0]) != row
            and not _in_cpp_root(path, cpp_roots)):
        return None
    return language


def _in_cpp_root(path: str, cpp_roots) -> bool:
    """Whether a project-relative path lies inside one of the C++ sub-project roots cpp_roots ("." holds every path)"""
    rel = normalize_rel_path(path)
    for root in cpp_roots or ():
        root = normalize_rel_path(root).strip("/")
        if root in ("", ".") or rel.startswith(root + "/"):
            return True
    return False


def is_code_file(path: str, project_language="python", cpp_roots=None) -> bool:
    """Whether this is a source code file (one that needs checking): language_for_path names a language for it, with
    the project language or set and the C++ roots. check_file, CLI check / pre-commit and the pre-commit hook share
    this rule."""
    return language_for_path(path, project_language, cpp_roots) is not None


def strip_bom(code: str) -> str:
    return code[1:] if code.startswith("\ufeff") else code


# The header line of generated Go code, as the Go tool prescribes it: the regular expression of the Go convention,
# matched against a whole line (the line ending left out), before the first non-comment, non-blank text of the file
_GO_GENERATED_HEADER = re.compile(r"^// Code generated .* DO NOT EDIT\.$")


def is_generated_go(code: str) -> bool:
    """Whether code is a generated Go file: one of the comment lines before the first non-comment, non-blank text
    (the package clause, usually) is the header line of generated code, "// Code generated ... DO NOT EDIT." as a whole
    line (_GO_GENERATED_HEADER). Blank lines, line comments and block comments may come before it; text inside a
    block comment is not the header. Such a file is not written by hand, so naming, file length, function length and
    the test-file check do not apply to it (core.GENERATED_FILE_SKIPS); the scan measures none of its functions."""
    return any(_GO_GENERATED_HEADER.match(line) for line in _go_header_line_comments(code))


# A build constraint line (go/build/constraint): //go:build followed by its expression
_GO_BUILD_CONSTRAINT = re.compile(r"^//go:build\s")


def has_go_build_constraint(code: str) -> bool:
    """Whether code is a Go file with a //go:build constraint line among the line comments before the first
    non-comment, non-blank text (where the Go tool reads it); text inside a block comment is no constraint"""
    return any(_GO_BUILD_CONSTRAINT.match(line) for line in _go_header_line_comments(code))


def _go_header_line_comments(code: str):
    """The line comments (each line as written) of a Go file before its first non-comment, non-blank text (the
    package clause, usually); blank lines and block comments may come between them, and the lines inside a block
    comment are not line comments"""
    in_block = False
    for line in strip_bom(code or "").splitlines():
        stripped = line.strip()
        if in_block:
            in_block = "*/" not in stripped
            continue
        if not stripped:
            continue
        if stripped.startswith("//"):
            yield line
            continue
        if stripped.startswith("/*"):
            in_block = "*/" not in stripped[2:]
            continue
        return


def is_generated(code: str, language: Optional[str], path: str = "") -> bool:
    """Whether code is a generated file of its language family, by that family's rule. A generated file
    is not written by hand, so naming, file length, function length and the test-file check do not apply to it
    (core.GENERATED_FILE_SKIPS). Every caller passes the path, so the name rule applies in every check.
    The table decides: a family whose row has generated_rule asks its _generated_<family> below, which says which rule
    it is and passes it the arguments it reads (the code; the language; the path, for the rules that read the file
    name); a family without one, and a value outside the table, is never generated. The family row is
    language_table.family_row_of_language_or_family's (the row of a language's family, or of a family's name), so a
    family's name given as the language (jvm) takes the family's rule"""
    row = family_row_of_language_or_family(language)
    if row is None or not row.generated_rule:
        return False
    return globals()[f"_generated_{row.name}"](code, language, path)


def _generated_go(code: str, language, path: str) -> bool:
    """Go's generated-file rule (is_generated): is_generated_go, the header line of generated code"""
    return is_generated_go(code)


def _generated_jvm(code: str, language, path: str) -> bool:
    """Java's and Kotlin's generated-file rule (is_generated): jvm_symbols.is_generated_jvm, read in the language
    given"""
    from ..jvm_symbols import is_generated_jvm
    return is_generated_jvm(code, language)


def _generated_rust(code: str, language, path: str) -> bool:
    """Rust's generated-file rule (is_generated): rust_symbols.is_generated_rust"""
    from ..rust_symbols import is_generated_rust
    return is_generated_rust(code)


def _generated_php(code: str, language, path: str) -> bool:
    """PHP's generated-file rule (is_generated): php_symbols.is_generated_php"""
    from ..php_symbols import is_generated_php
    return is_generated_php(code)


def _generated_csharp(code: str, language, path: str) -> bool:
    """C#'s generated-file rule (is_generated): csharp_symbols.is_generated_csharp, which also reads the file name of
    path, the file's path: *.g.cs, *.Designer.cs and the like"""
    from ..csharp_symbols import is_generated_csharp
    return is_generated_csharp(code, path)


def _generated_swift(code: str, language, path: str) -> bool:
    """Swift's generated-file rule (is_generated): swift_symbols.is_generated_swift, with the file name too:
    *.generated.swift, *+Generated.swift, *.pb.swift, *.grpc.swift"""
    from ..swift_symbols import is_generated_swift
    return is_generated_swift(code, path)


def _generated_cpp(code: str, language, path: str) -> bool:
    """C++'s generated-file rule (is_generated): cpp_symbols.is_generated_cpp, with the file name and the amalgamation
    paths too"""
    from ..cpp_symbols import is_generated_cpp
    return is_generated_cpp(code, path)


def _generated_r(code: str, language, path: str) -> bool:
    """R's generated-file rule (is_generated): r_symbols.is_generated_r, with the file name too"""
    from ..r_symbols import is_generated_r
    return is_generated_r(code, path)


def python_parse_error(file_path: str, line: int, detail: str, transient: bool = False,
                       recursion: bool = False, memory: bool = False) -> Violation:
    """Error-level violation when Python code cannot be parsed (syntax, encoding, nesting too deep, code too complex, out
    of memory); transient, recursion and memory are as in _parse_error_kind and affect only the suggestion text"""
    version = "%d.%d" % sys.version_info[:2]
    advice = _ADVICE[_parse_error_kind(detail, transient, recursion, memory)]
    return Violation(
        type="parse_error", severity="error", line=line, file=file_path,
        message=f"cannot parse Python code (current interpreter Python {version}): {detail}",
        suggestion=f"{advice}; {_SKIPPED_CHECKS}",
    )


def undecodable_source_error(file_path: str, language: str, problem: str, line: int) -> Violation:
    """Error-level parse_error when a source file of a language other than Python cannot be decoded as its language
    reads it (source_decoding: an undecodable byte or a NUL left in code); the road of Python source that cannot be
    decoded (the designer's answer of 2026-12-12: "cannot be decoded", not "cannot be read")"""
    from ..language_table import ROW
    label = ROW[language].label if language in ROW else language
    return Violation(
        type="parse_error", severity="error", line=line, file=file_path,
        message=f"the file cannot be decoded as {label} reads it: {problem}",
        suggestion=("save the file as UTF-8, or as UTF-16 or UTF-32 with its byte-order mark; a file that is not "
                    f"source can be exempted with enforcement.ignore_patterns; {_SKIPPED_CHECKS}"),
    )


def open_conflict_error(file_path: str, conflicts: List[Tuple[int, int]]) -> Violation:
    """Error-level parse_error of a changed file whose code holds whole merge conflicts (conflicts:
    source_decoding.whole_conflicts, at least one), in any language: at a commit (the designer's P1 of 2026-12-28; ledger row
    N-459) and at check --base, one text for both. The other checks were made: the scan and the checks read such a file with
    both sides of each conflict. The message ends with the way out, the suggestion, since pre-commit prints no suggestion"""
    (first, last), rest = conflicts[0], len(conflicts) - 1
    way_out = ("resolve the conflict and stage the file; a sound file that shows such lines can be left out of every check with "
               "enforcement.ignore_patterns")
    return Violation(
        type="parse_error", severity="error", line=first, file=file_path,
        message=(f"a whole merge conflict stands in the file, lines {first} to {last}" + (f", {counted_rest(rest)}" if rest else "")
                 + f"; {way_out}"),
        suggestion=way_out,
    )


# The suggestion of a file whose names are too heavy to walk (budgets.NameWeight; repair line R-E, ruling 5)
HEAVY_SOURCE_NAME_ADVICE = ("a name of this file (a namespace, a type nested in other types, an import path, or the "
                            "qualified name of a C++ or Rust declaration) is abnormally long or deep, or the qualified "
                            "names of its declarations together are far longer than the file (real code contains no "
                            "such names), so the file was rejected outright: shorten the name, the nesting or the long "
                            "name of a scope, then check again, or exempt this file with enforcement.ignore_patterns")


def heavy_name_error(file_path: str, language: Optional[str], detail: str) -> Violation:
    """Error-level parse_error of a file of another language than Python whose names are too heavy to walk (detail:
    the NameTooHeavy's words, "code too complex: ..."), as Python's rule rejects a heavy import name"""
    from ..languages import LANGUAGE_TITLES
    label = LANGUAGE_TITLES.get(language, language) if language else "source"
    return Violation(type="parse_error", severity="error", line=0, file=file_path,
                     message=f"cannot read {label} code: {detail}",
                     suggestion=f"{HEAVY_SOURCE_NAME_ADVICE}; {_SKIPPED_CHECKS}")


def parse_error_recommendation(violation: Violation) -> str:
    """pre_flight_check's recommendation for a parse_error: for syntax and encoding problems, fix the syntax error first;
    for other reasons, give the violation's own remedy (code too complex and nesting too deep get an explanatory prefix;
    the "code too complex" advice for an unrecognized kind already starts with those words and gets none; out of memory,
    size limits and parse thread problems get "the code cannot be parsed: "). A non-empty suggestion that belongs to no _ADVICE kind (such as
    the suggestion from too_complex_violation when the check itself fails) is passed through unchanged, since it cannot be
    assumed to be a syntax problem; only an empty suggestion is treated as a syntax problem. The closing note shared by
    all kinds (_SKIPPED_CHECKS) is removed"""
    suggestion = violation.suggestion or ""
    kind = _advice_kind(suggestion)
    if kind == "syntax" or (kind is None and not suggestion.strip()):
        return "the code cannot be parsed; fix the syntax errors first"
    tail = "; " + _SKIPPED_CHECKS
    if suggestion.endswith(tail):
        suggestion = suggestion[:-len(tail)]
    if kind in _TOO_COMPLEX_KINDS:
        return f"{TOO_COMPLEX}: {suggestion}"
    if kind in ("general", None):
        return suggestion
    return f"the code cannot be parsed: {suggestion}"


def parse_python(code: str, file_path: str = ""):
    """Parse Python source and return (syntax tree, None) or (None, parse_error violation). A leading BOM is removed."""
    return parsed_python(code, file_path)[:2]


def parsed_python(code: str, file_path: str = "") -> Tuple[object, Optional[Violation], str]:
    """parse_python's pair, and the words of the parser where the error is a SyntaxError of its own ("SyntaxError: <reason>, line
    <n>", without the line where the parser gives none), "" for every other error (a limit, the nesting, no memory) and where there is none: the type of the error tells the
    two apart, never its words"""
    from ..utils import parse_python_ast
    transient = recursion = memory = False
    try:
        return parse_python_ast(strip_bom(code)), None, ""
    except SyntaxError as e:
        line, detail = e.lineno or 0, e.msg or str(e)
        return None, python_parse_error(file_path, line, detail), f"SyntaxError: {detail}" + (f", line {line}" if line else "")
    except (ValueError, RecursionError, MemoryError) as e:
        line, detail = 0, str(e) or type(e).__name__
        transient = bool(getattr(e, "transient", False))
        recursion = _hits_nesting_limit(e)
        memory = isinstance(e, MemoryError)
    return None, python_parse_error(file_path, line, detail, transient, recursion, memory), ""


def decode_python_source(data: bytes, file_path: str = ""):
    """Decode a Python source file per PEP 263 (as the interpreter does): UTF-8 BOM, a coding declaration in the first two
    lines, and UTF-8 when there is no declaration.

    Returns (text, None) or (None, parse_error violation): when the declared encoding does not exist, conflicts with the
    BOM, cannot be used for source (source_encoding_problem), or the content cannot be decoded with that encoding, the
    interpreter cannot compile the file.
    """
    try:
        return decode_as_declared(data), None
    except SyntaxError as e:
        line, detail = 0, e.msg or str(e)
    except UnicodeDecodeError as e:
        line, detail = data.count(b"\n", 0, e.start) + 1, f"content is not valid {e.encoding} ({e.reason})"
    except NOT_AS_DECLARED as e:
        # Other decoding failures (e.g. on an empty label idna raises UnicodeError itself, not UnicodeDecodeError)
        line, detail = 0, str(e) or type(e).__name__
    return None, python_parse_error(file_path, line, f"invalid source file encoding: {detail}")


def coding_cookie_error(code: str, file_path: str = "") -> Optional[Violation]:
    """The coding declaration in the first two lines of new code (text): when the declared encoding does not exist,
    conflicts with a leading BOM, or cannot be used for Python source (not a text encoding, or not ASCII-compatible; see
    source_encoding_problem), the interpreter cannot read the file whatever encoding the code is written in, so a
    parse_error violation is returned; otherwise None."""
    head = _first_two_lines(code)
    if "coding" not in head:
        return None
    try:
        encoding = declared_encoding(head.encode("utf-8", "surrogatepass"), utf8_lines=True)
    except SyntaxError as e:
        return python_parse_error(file_path, 0, f"invalid coding declaration: {e.msg or e}")
    problem = source_encoding_problem(encoding)
    if problem is not None:
        return python_parse_error(file_path, 0, f"invalid coding declaration: {problem}")
    return None


def decode_new_python_code(code: str, file_path: str = ""):
    """Read new code (text) the way safe_write puts it on disk: the code is written to the file as UTF-8, and the
    interpreter then decodes the bytes back to text per PEP 263 (BOM, coding declaration in the first two lines). Returns
    (the text the interpreter reads, None) or (code, parse_error violation).

    If the declaration itself is invalid (coding_cookie_error), or the body cannot be decoded with the declared encoding
    (e.g. an ascii declaration with a non-ASCII body), the interpreter cannot read the file once it is on disk; when
    decoding succeeds, all later checks run on the text the interpreter reads (consistent with check_file after the write).
    If the first two lines do not contain the word coding, code is returned unchanged.
    """
    if "coding" not in _first_two_lines(code):
        return code, None
    error = coding_cookie_error(code, file_path)
    if error is not None:
        return code, error
    text, error = decode_python_source(code.encode("utf-8", "surrogatepass"), file_path)
    if error is not None:
        return code, error
    return text, None


def over_cap_violation(file_path: str, message: str, suggestion: str) -> Violation:
    """The parse_error of a source file over the cap on a source file, in any language: the file is not read
    (core_skips' over-cap result gives the words)"""
    return Violation(type="parse_error", severity="error", file=file_path, message=message, suggestion=suggestion)


def too_complex_violation(file_path: str, error: BaseException) -> Violation:
    """Violation when the check itself fails because the syntax tree is too deep (treated as a parse failure; no
    go-ahead)."""
    return Violation(type="parse_error", severity="error", file=file_path,
                     message=f"code structure too complex to complete the check: {type(error).__name__}",
                     suggestion="split up overly long or deeply nested expressions")


_JS_TEST_NAME = re.compile(r"\.(?:test|spec)\.[^./]+$")
_R_LOWER = frozenset(suffix.lower() for suffix in R_SUFFIXES)


def is_test_path(path: str) -> bool:
    """Whether this is a test file: a Java or Kotlin file by its source set first (see _is_jvm_test_path: below a test
    source set, see in_jvm_test_source_set; never below a main source set, see jvm_main_source_set_end; elsewhere under
    a test directory or named like a test, <X>Test, <X>Tests, <X>IT, Test<X>, <X>Spec); a Rust file by its own rule (see
    _is_rust_test_path: below tests, benches or testdata outside src, or named <stem>_test.rs or <stem>_tests.rs); a PHP
    file by its own rule (see php_symbols.is_php_test_path: below a directory named tests, test, Tests, Test, spec or
    __tests__ at any depth, or named <X>Test.php or <x>.test.php); a C# file by its own rule (see
    csharp_symbols.is_csharp_test_path: below a directory named tests, test, Tests or Test, or one whose name ends in
    Tests, Test or Specs, at any depth, or named <X>Tests.cs, <X>Test.cs or <X>Specs.cs); a Swift file by its own rule
    (see swift_symbols.is_swift_test_path, case-sensitive: below a directory named Tests, Test, UITests, tests or test,
    or one whose name ends in Tests, Test or Specs, at any depth, or named <X>Tests.swift, <X>Test.swift, <X>Spec.swift
    or <X>Specs.swift); a C++ file by its own rule (see cpp_symbols.is_cpp_test_path: below a directory named test,
    tests, testing, unittest, unittests or gtest in any case, or named <stem>_test, <stem>Test, <stem>_tests,
    <stem>Tests, test_<stem>, <stem>_unittest, <stem>-test or unit-<stem>); an R file by its own rule (see
    is_r_test_path); any other file when it lies
    under a directory named tests/test/__tests__/spec/testdata (matched by whole path component, case-insensitively, at
    any depth) or its file name looks like a test (test_*.py, *_test.py, conftest.py, *_test.go, *.test.*, *.spec.*; the
    file name is normalized with windows_file_name)."""
    parts = normalize_rel_path(path).split("/")
    name = windows_file_name(path)
    if file_extension(path) in JVM_SUFFIXES:
        return _is_jvm_test_path(parts[:-1], name)
    if file_extension(path) in RUST_SUFFIXES:
        return _is_rust_test_path(parts[:-1], name)
    if file_extension(path) in PHP_SUFFIXES:
        from ..php_symbols import is_php_test_path
        return is_php_test_path(parts[:-1], name)
    if file_extension(path) in CSHARP_SUFFIXES:
        from ..csharp_symbols import is_csharp_test_path
        return is_csharp_test_path(parts[:-1], name)
    if file_extension(path) in SWIFT_SUFFIXES:
        from ..swift_symbols import is_swift_test_path
        return is_swift_test_path("/".join(parts[:-1] + [name]))
    if file_extension(path) in CPP_SUFFIXES:
        from ..cpp_symbols import is_cpp_test_path
        return is_cpp_test_path("/".join(parts[:-1] + [name]))
    if file_extension(path) in _R_LOWER:
        return is_r_test_path(parts[:-1], name)
    if any(is_test_dir_name(part) for part in parts[:-1]):
        return True
    if name.endswith(".py"):
        stem = name[:-3]
        return stem.startswith("test_") or stem.endswith("_test") or stem == "conftest"
    if name.endswith("_test.go"):
        return True
    return bool(_JS_TEST_NAME.search(name))

