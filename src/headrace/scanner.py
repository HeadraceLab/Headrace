"""
ProjectScanner - project scanner

Scans the project structure and extracts files, functions, classes, imports and more; also holds the directory exclusion rules and the per-language parse functions.
"""

import os
import ast
import copy
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from .tree_sitter_parser import (FAILURE_WARNINGS, TOO_LARGE, UNREADABLE, declared_function_report,
                                 get_tree_sitter_parser, too_large_warning, unreadable_warning)
from .tree_sitter_parser import TREE_SITTER_MAX_KB_ENV, tree_sitter_max_bytes  # noqa: F401  (re-exported)
from . import utils
from .utils import write_log
# JS/TS masking lives in js_masking (which the checkers use too); _JS_REGEX_MAX is also re-exported from here
from .js_masking import _JS_REGEX_MAX, _mask_js_comments  # noqa: F401  (re-exported)
# Swift: the recognizer lives in swift_symbols, which the checks use too; parse_swift_source, its names-only form, is
# re-exported from here
from .swift_symbols import parse_swift_source  # noqa: F401  (re-exported)
from .content_hash import (CONTENT_DEFAULT_MIN_LINES, CONTENT_DEFAULT_MIN_TOKENS, function_hashes, is_test_code,
                           takes_no_part)
from .php_symbols import _PHP_FUNCTION, _PHP_INCLUDE, _PHP_TYPE, _PHP_USE, _php_use_paths  # noqa: F401  (re-exported)
# The masking of comments and literals lives in source_masking (which the symbol recognizers and the checkers use
# too) and is re-exported from here, with the lexical helpers the regex recognizers share
from .source_masking import (  # noqa: F401  (re-exported)
    _LEXICON_PATTERNS, _LEXICON_RUN_START_PATTERNS, _LEXICONS, _blank, _block_comment_end, _lexicon_next, _matching,
    _quoted_end, _word, mask_source)
# The declaration-level statement walker of Java, C# and C++ lives in c_family (which jvm_symbols uses too) and is
# re-exported from here, as are the Kotlin regexes of jvm_symbols
from .c_family import (  # noqa: F401  (re-exported)
    _CF_CLASS, _CF_NAME, _CF_NAME_WINDOW, _CPP_PREFIXES, _CSHARP_ATTRIBUTE, _JAVA_ANNOTATION, _JAVA_IMPORT, _cf_clean,
    _cf_function_name, _first_paren, _parse_c_family, _skip_spaces, _strip_balanced_prefix, _strip_trailing_generic)
from .jvm_symbols import (  # noqa: F401  (re-exported)
    _KOTLIN_FUN, _KOTLIN_IMPORT, _KOTLIN_TYPE, is_generated_jvm, jvm_symbols, kotlin_file_facade, kotlin_jvm_name,
    referenced_names, takes_part_in_duplicates)
from .language_table import OWN, language_row, read_by_ast
# The extension tables live in languages (which the checkers use too) and are re-exported from here
from .languages import (  # noqa: F401  (re-exported)
    EXTENSION_MAP, JS_TS_LANGUAGES, JS_TS_SUFFIXES, JVM_LANGUAGES, PYTHON_SUFFIXES, scan_extensions)
from .checkers.base import language_for_path, path_in_scope, undecodable_source_error
# The directory walk lives in source_walk (which language detection uses too) and is re-exported from here
from .source_walk import (  # noqa: F401  (re-exported)
    SKIP_DIR_NAMES, SKIP_DIR_NAMES_ANYWHERE, SKIP_DIR_NAMES_AT_ROOT, _report_unreadable, should_skip_dir,
    walk_source_files)
from .file_info import (  # noqa: F401  (re-exported: moved to file_info)
    _CONTENT_RANGES, _ContentRanges, clear_symbols, count_lines, describe_error, file_digest, FileInfo, _LINE_BREAK,
    _masked_source, nested_copy, _note_ranges, PARSE_ERRORS, R_FIELDS, RUST_NAME_FIELDS, record_definitions, repeated_definitions,
    unread_names)
from .python_scan import (  # noqa: F401  (re-exported: moved to python_scan)
    _COMPOUND_CHILDREN, _import_from_targets, _is_type_checking, _mark_type_checking_imports,
    module_level_function_nodes, _module_level_functions, parse_python_source, PythonSymbols)
from .python_syntax import MASKED_CODE, masked as python_masked, unlexed_cut
from .project_map import cpp_header_roots, split_unchecked_headers
from .source_extensions import unread_collector
from .source_links import WalkedLinks
from .repository_files import (FILE_KINDS, TOO_LARGE as REFUSED_TOO_LARGE, as_text_mode, not_held_record,
                               over_cap_message, raise_unless_caused_by_text, read_repository_file)
from .source_decoding import Source, UndecodableSource, read_source, whole_conflict
from .project_map import (  # noqa: F401  (re-exported: moved to project_map)
    build_project_map, _drop_cpp_test_exports, _drop_csharp_test_exports, _drop_php_test_exports,
    _drop_swift_test_exports, _extension_family, function_count, file_function_count,
    function_definitions_by_file,
    FUNCTION_LENGTH_FAMILIES, function_lengths_by_file, function_sizes_by_file, functions_by_family,
    _locate_rust_files, report_parse_errors, scan_warnings)
from .scan_entries.go import (  # noqa: F401  (re-exported: moved to go)
    _at_line_start, _blank_nested, _GO_FUNC, _GO_GROUP_IMPORT, _GO_GROUP_SPEC, _go_group_specs, _GO_IMPORT,
    _GO_IMPORT_GROUP, _go_imports, _go_struct_and_interface_types, _GO_TYPE, _GO_TYPE_GROUP, _go_type_groups,
    _GO_TYPE_PARAMS, _NON_BLANK_LINE, _ordered, parse_go_source, _Positions)
from .scan_entries.go import _GoEntries
from .scan_entries.jvm import parse_kotlin_source  # noqa: F401  (re-exported: moved to jvm)
from .scan_entries.jvm import _JvmEntries
from .scan_entries.rust import (  # noqa: F401  (re-exported: moved to rust)
    gated_rust_modules, parse_rust_source, _rust_classes)
from .scan_entries.rust import _RustEntries
from .scan_entries.php import parse_php_source  # noqa: F401  (re-exported: moved to php)
from .scan_entries.php import _PhpEntries
from .scan_entries.csharp import _CsharpEntries
from .scan_entries.swift import _SwiftEntries
from .scan_entries.cpp import _CppEntries
from .scan_entries.r import _RScan
from .js_scan import (  # noqa: F401  (re-exported: moved to js_scan)
    extract_js_imports, _JS_EXPORT_BRACE_START, _JS_EXPORT_STAR, _JS_IMPORT_CLAUSE, _JS_IMPORT_CLAUSE_START,
    _js_import_matches, _JS_IMPORT_PATTERNS, _js_imports_in, _js_keyword, _js_type_only, _JS_TYPE_ONLY_EXPORT,
    _JS_TYPE_ONLY_IMPORT, _js_type_only_require, parse_js_symbols, _space_before)


# --- Rust ---
# The Rust recognizer lives in rust_symbols (shared with the single-file checks); parse_rust_source gives its names in
# the (functions, classes, imports) form of the other regex parsers


def parse_each(parse_path: Callable[[str], Optional["FileInfo"]], rel_paths: Iterable[str],
               progress: Optional[Callable[[int, int], None]] = None) -> List["FileInfo"]:
    """Parse the given files with parse_path (those deleted after the walk, None, are skipped); progress, when given,
    is called with (0, the number of files) before the first and with (files parsed, the number) after each; a
    failing progress is logged once and not called again, and never stops the parse"""
    paths = list(rel_paths)
    report = _guarded(progress)
    report(0, len(paths))
    infos = []
    for done, rel_path in enumerate(paths, 1):
        info = parse_path(rel_path)
        if info is not None:
            infos.append(info)
        report(done, len(paths))
    return infos


def _guarded(progress: Optional[Callable[[int, int], None]]) -> Callable[[int, int], None]:
    """progress made safe for a parse loop: its first failure is logged and it is not called again"""
    state = {"on": progress is not None}

    def report(done: int, total: int) -> None:
        if not state["on"]:
            return
        try:
            progress(done, total)
        except Exception as e:
            state["on"] = False
            write_log(f"cannot report the scan's progress: {type(e).__name__}: {e}", "warning")
    return report


def parse_data(scanner: "ProjectScanner", info: FileInfo, data: bytes, source: Optional[Source] = None) -> FileInfo:
    """Parse the bytes of a file into info (a FileInfo with its path and language) with scanner, as
    ProjectScanner._parse_file does with what it reads; a file the program writes is parsed this way before it is
    written (ProjectScanning.map_with, for core_cycles). A Python file whose text by its declared encoding cannot be
    parsed is parsed once more as UTF-8, and that entry is the file's (Source.otherwise; the lead's ruling L11a of
    2026-12-26: its names and edges are those of a scan that knows no declaration). Where a limit stopped the
    first parse, that limit is the parse_error of a text the second cannot parse either (the looks enc1, x2, and enc1b,
    1): one marked transient (of the machine or of a setting) and one with no mark (such as the interpreter's bound on
    nesting, or a budget on names) alike, told by the error's type, MemoryError or RecursionError. A bound that Python
    itself words as a SyntaxError (its count of nested parentheses, the digits of a number) is not told from any other
    syntax error. The second parse has the whole limit of time again, so such a file can take it twice"""
    info.file_hash = file_digest(data)
    if source is None:
        source = read_source(data, info.language, info.path)  # by the file's mark, as its language reads it
    unparsed = copy.copy(info) if source.otherwise is not None else None
    content = source.text
    info.lines = count_lines(content)
    try:
        if source.problem is not None:  # recorded as a file that cannot be parsed, with no symbols
            raise UndecodableSource(undecodable_source_error(info.path, info.language, source.problem,
                                                             source.line).message)
        scanner._extract_symbols(info, content)
        stands = whole_conflict(content, info.language, info.path, js_imports=extract_js_imports)
        if stands is not None:
            info.conflict = list(stands)
            info.unread_names = unread_names(content) if read_by_ast(info.language) and not source.lenient else None
    except Exception as e:  # every error of one file's parse is that file's parse_error, on every road (C10-12)
        if not isinstance(e, PARSE_ERRORS):  # under the test suite, a fault of a recognizer's own code is raised
            raise_unless_caused_by_text(e)
        clear_symbols(info)
        info.parse_error = describe_error(e)
        info.transient = bool(getattr(e, "transient", False))
        info.unread_names = unread_names(content) if read_by_ast(info.language) and not source.lenient else None
        if read_by_ast(info.language) and source.problem is None:  # the marks are what a parser of Python stops at
            stands = whole_conflict(content, info.language, info.path, js_imports=extract_js_imports)
            info.conflict = list(stands) if stands is not None else None
        if unparsed is not None:
            as_utf_8 = parse_data(scanner, unparsed, data, Source(source.otherwise))
            if info.transient:  # a limit of the machine met by the first parse says nothing of the file: not cached
                as_utf_8.transient = True
            if isinstance(e, (MemoryError, RecursionError)) and as_utf_8.parse_error is not None:
                as_utf_8.parse_error = info.parse_error  # a limit, marked or not, is the reason
            # A name of either text may be one that the file imports
            if as_utf_8.parse_error is not None or as_utf_8.conflict is not None:
                as_utf_8.unread_names = unread_names(content, source.otherwise)
            return as_utf_8
    return info



def outside_by_family(paths: List[str], language_of) -> Dict[str, int]:
    """family -> the number of paths of that language family (language_of gives each path's language)"""
    from .languages import language_family
    counts: Dict[str, int] = {}
    for rel in paths:
        family = language_family(language_of(rel))
        counts[family] = counts.get(family, 0) + 1
    return counts

class ProjectScanner(_GoEntries, _JvmEntries, _RustEntries, _PhpEntries, _CsharpEntries, _SwiftEntries, _CppEntries,
                     _RScan):
    """Project scanner: extracts functions, classes and imports file by file.

    The scan covers the Python and JS/TS files of the project whatever the project language, plus the own extensions of each language of the project's set (languages, the primary first; see languages.scan_extensions);
    with cpp in the set but not primary, a .h outside every C++ root (cpp_roots) is left out (the .h rule; unchecked_headers lists it).
    Each file is parsed by its own extension, the same rule as single-file checks (checkers.base.language_for_path): Python always uses the standard library ast,
    JS/TS uses parse_js_symbols, Go uses the regex rules of parse_go_source and Java and Kotlin those of jvm_symbols (with tree-sitter only for
    line counts), and the project language's other files use tree-sitter when it is installed, and regexes otherwise.
    """
    
    # The extensions of each project language's own source files (defined in languages.EXTENSION_MAP)
    EXTENSION_MAP = EXTENSION_MAP

    def __init__(self, project_path: Path, language: str = "python", *, gitignore, languages=None, cpp_roots=None):
        from .unsearchable import project_or_refused
        # a project whose contents cannot be told: refused (IT-2); else the project made absolute once (C06-2, N-123),
        # the place every read of a source row "in its project" is judged against (a relative root joined to a path
        # that already carries it would name no file: the look's k2scan-1)
        self.project_path = project_or_refused(project_path)
        # The project's languages, the primary first (one language: the set of it), and the primary
        self.languages = tuple(languages) if languages else (language,)
        self.language = self.languages[0]
        # The C++ roots of the .h rule (project_map.cpp_header_roots), worked out here when not given
        self.cpp_roots: Tuple[str, ...] = (tuple(cpp_roots) if cpp_roots is not None
                                           else cpp_header_roots(project_path, self.languages, gitignore))
        # The .h files the last listing left out by the .h rule (project_map.split_unchecked_headers)
        self.unchecked_headers: List[str] = []
        # scan.js_workspaces: whether the scan results carry the JS/TS workspace model (Headrace sets it from the rules)
        self.js_workspaces = True
        # scan.js_aliases: whether the scan results carry the JS/TS alias model (Headrace sets it from the rules)
        self.js_aliases = True
        # What the rules file states of the start of Python imports, which the scan results carry (Headrace sets it)
        self.python_start: Optional[Dict] = None
        # The project's .gitignore index (headrace.gitignore.GitignoreIndex), or None for the hard-coded rules only:
        # the files the repository's .gitignore files ignore are not listed (source_walk.walk_source_files)
        self.gitignore = gitignore
        # (path, size, digest) of every .gitignore the last listing read (GitignoreIndex.signature)
        self.gitignore_files: List[tuple] = []
        self.supported_extensions = scan_extensions(self.languages)
        # The scope of the rules file (globs); None: every file is scanned. Set by Headrace once the rules are read
        self.scope: Optional[List[str]] = None
        # The (min_lines, min_tokens) of duplication.content the body hashes are recorded at (functions below either
        # get no record); None when the body check is off, and then no file is hashed (Headrace sets it from the rules
        # file; the key of a cached entry carries it, see scanning._content_hash_suffix)
        self.content_thresholds: Optional[Tuple[int, int]] = (CONTENT_DEFAULT_MIN_LINES, CONTENT_DEFAULT_MIN_TOKENS)
        self._functions: Dict[str, Dict] = {}
        # Directories that could not be read the last time files were listed (relative POSIX paths; the root itself is ".")
        self.unreadable_dirs: List[str] = []
        # The links the last listing did not enter and the directories it entered (scan_links.scanned_links reads them)
        self.walked_links = WalkedLinks()
        # The source files the last listing walked past because no language of the project reads them, inside scope
        # (relative POSIX paths, sorted, refilled in place; follow-up ruling S1)
        self.unread_files: List[str] = []
        # The source files the last listing found that the scope leaves out, by language family (project_map.
        # scan_warnings says it, each family of its own files; report's Files count takes their sum)
        self.outside_by_family: Dict[str, int] = {}
        
        # Tree-sitter parser
        self._ts_parser = get_tree_sitter_parser()
        self._use_tree_sitter = self._ts_parser.is_available()
    
    def scan(self) -> Dict:
        """Full scan of the project"""
        infos = self.scan_files()
        result = build_project_map(infos, self.language, self.project_path, gitignore=self.gitignore,
                                   outside_scope=self.outside_by_family,
                                   languages=self.languages, unchecked_headers=self.unchecked_headers,
                                   js_workspaces=self.js_workspaces, js_aliases=self.js_aliases,
                                   python_start=self.python_start)
        self._functions = result["functions"]
        return result

    def file_language(self, rel_path: str) -> str:
        """The language a file is parsed and checked in: chosen by its extension within the project's set
        (checkers.base.language_for_path); a file whose extension names no language is parsed in the primary"""
        return language_for_path(rel_path, self.languages, self.cpp_roots) or self.language

    def keep_checked(self, files: List[str]) -> List[str]:
        """files without the .h files the .h rule leaves out, which unchecked_headers then lists"""
        files, self.unchecked_headers = split_unchecked_headers(files, self.languages, self.cpp_roots)
        return files

    def list_files(self) -> List[str]:
        """All source files the scan covers (relative POSIX paths, sorted): those inside scope when one is set;
        unreadable directories are recorded in unreadable_dirs, and the source files of no project language the walk
        passed over in unread_files (inside scope), with the .h files the .h rule leaves unread (ruling S1c)"""
        unreadable: List[str] = []
        read: List[tuple] = []
        unread: List[str] = []
        files = walk_source_files(self.project_path, self.supported_extensions, unreadable=unreadable,
                                  gitignore=self.gitignore, gitignore_files=read, links=(links := WalkedLinks()),
                                  passed=unread_collector(unread, self.gitignore))
        self.unreadable_dirs = unreadable
        self.walked_links = links
        self.gitignore_files = read
        files = self.keep_checked(files)
        # in place: ProjectScanning holds this list
        self.unread_files[:] = self.within_scope(sorted(unread + self.unchecked_headers))
        kept = self.within_scope(files)
        self.outside_by_family = outside_by_family(sorted(set(files) - set(kept)), self.file_language)
        return kept

    def within_scope(self, files: List[str]) -> List[str]:
        """The files (relative POSIX paths) inside scope; all of them without a scope"""
        if not self.scope:
            return files
        return [rel for rel in files if path_in_scope(self.scope, rel)]

    def scan_files(self, rel_paths: Optional[Iterable[str]] = None,
                   progress: Optional[Callable[[int, int], None]] = None) -> List[FileInfo]:
        """Parse the given (by default all) source files; files deleted after the walk are skipped. Files that fail to parse carry parse_error."""
        infos = parse_each(self.parse_path, self.list_files() if rel_paths is None else rel_paths, progress)
        report_parse_errors(infos)
        return infos

    def parse_path(self, rel_path: str) -> Optional[FileInfo]:
        """Parse one relative path; returns None when the file no longer exists"""
        try:
            return self._parse_file(Path(self.project_path) / rel_path, rel_path)
        except (FileNotFoundError, NotADirectoryError):
            return None
    
    def _parse_file(self, file_path: Path, rel_path: str) -> FileInfo:
        """Parse a single file. Raises FileNotFoundError when the file does not exist; other read or parse failures are recorded in parse_error."""
        try:
            st = os.stat(file_path)  # Take the status before reading the content: any modification after the read is sure to be caught by incremental detection
        except (FileNotFoundError, NotADirectoryError):
            raise
        except OSError as e:
            return FileInfo(path=rel_path, language=self.file_language(rel_path), parse_error=describe_error(e))
        info = FileInfo(path=rel_path, language=self.file_language(rel_path), mtime=st.st_mtime, size=st.st_size, inode=st.st_ino,
                        ctime=st.st_ctime)
        # a link whose real path leaves the project is not read (the row's link rule, INSIDE)
        read = read_repository_file(self.project_path, file_path, FILE_KINDS["source"])
        if read.absent:
            raise read.refusal.error
        not_held = not_held_record(read.refusal)
        if not_held is not None:  # a file the project does not hold: named as a link not read, nothing of it taken
            info.cuts = [not_held.as_entry()]  # said with every build of the results (project_map._say_edge_cuts)
            return info
        if read.refusal is not None:  # not checked, as a file that cannot be read, with the reason in plain words
            refusal = read.refusal
            info.parse_error = over_cap_message(rel_path, refusal.size, refusal.cap) if refusal.kind == REFUSED_TOO_LARGE \
                else describe_error(refusal.error)
            return info
        return parse_data(self, info, read.data)

    def _extract_symbols(self, info: FileInfo, content: str) -> None:
        """Extract functions, classes and imports in the file's own language (info.language), and the normalised body
        hashes of the functions with a measured range (content_hashes); on failure raises one of the exceptions in
        PARSE_ERRORS"""
        found = _ContentRanges()
        _CONTENT_RANGES.found = found
        try:
            self._extract_language_symbols(info, content)
        finally:
            _CONTENT_RANGES.found = None
        info.content_hashes = info.content_hashes_truncated = info.test_code = None
        thresholds = self.content_thresholds
        if thresholds is None or not found.ranges or takes_no_part(info.path, info.generated, info.vendored):
            return
        language = info.language or self.file_language(info.path)
        masked = found.masked
        if masked is None and read_by_ast(language):
            # Python's one lexer: what it could not read is kept with the entry, and the duplicate body check of a file
            # compared with this one names it (DuplicationChecker.check_content; design K13, line L1)
            read = python_masked(content)
            masked = read.text
            if read.failure is not None:
                info.cuts = [unlexed_cut(read.failure, info.path, MASKED_CODE).as_entry()]
        result = function_hashes(content, language, found.ranges, found.docstring_spans, frozenset(found.tests),
                                 masked=masked, min_lines=thresholds[0], min_tokens=thresholds[1])
        info.content_hashes = result.records or None
        info.content_hashes_truncated = result.truncated or None
        if info.content_hashes:
            info.test_code = is_test_code(info.path, language, info.imports or (), info.test_macros or 0)

    def _extract_language_symbols(self, info: FileInfo, content: str) -> None:
        """The symbols of _extract_symbols in the file's own language; the functions with a measured range are
        noted in _CONTENT_RANGES"""
        language = info.language or self.file_language(info.path)
        if read_by_ast(language):
            symbols = parse_python_source(content, info.path)
            (info.functions, info.classes, info.imports, info.top_level_functions, info.function_lines) = symbols
            info.from_imports = symbols.from_imports or None
            info.import_lines = symbols.import_lines
            info.nested_functions = symbols.nested_functions
            info.own_function_lines = symbols.own_function_lines
            record_definitions(info, symbols.definitions)
            _note_ranges(symbols.function_ranges, symbols.docstring_spans)
            return
        row = language_row(language)  # a language of the table, not a family name
        if row is not None and row.reader == OWN:
            # The scan entry of the family (scan_entries/<family>.py, and _extract_js below, _extract_<family>): its
            # recognizer, whatever grammar is installed (tree-sitter only measures the lengths), and for R Headrace's
            # own reader, lengths included (no tree-sitter grammar)
            getattr(self, f"_extract_{row.family}")(info, content)
            return
        # A language without a recognizer of its own (none of the twelve languages; a test stand-in): the regex
        # parser of the language, without line counts
        info.functions, info.classes, info.imports = self._parse_by_language(content, language)
        info.top_level_functions = list(info.functions)
        info.function_lines = {name: 0 for name in info.functions}

    def _extract_js(self, info: FileInfo, content: str) -> None:
        """JS/TS: functions, classes and dependencies always come from parse_js_symbols (comments and strings are masked before declarations are matched; an arrow function must contain =>;
        exactly the functions and classes the naming and duplicate checks recognize, and the dependencies of extract_js_imports without the type-only imports).
        The recognized symbols are the same with or without tree-sitter: tree-sitter only supplies function line counts, through declared_function_lengths (the matching rule
        the function length check uses too: name and line number must both match a declaration); every other function has a line count of 0 (unknown)."""
        functions, classes, imports = parse_js_symbols(content)
        info.functions = [name for name, _ in functions]
        info.classes = [name for name, _ in classes]
        info.imports = [module for module, _ in imports]
        info.import_lines = [line for _, line in imports]
        info.top_level_functions = list(info.functions)
        info.function_lines = {name: 0 for name in info.functions}
        if not self._use_tree_sitter or not functions:
            return
        self._measure(info, content, functions)

    def _measure(self, info: FileInfo, content: str, declared: List[Tuple[str, int]],
                 names: Optional[Dict[Tuple[str, int], str]] = None,
                 tests: Iterable[Tuple[str, int]] = ()) -> None:
        """The function line counts tree-sitter gives the declared functions [(name, line)] of a JS/TS, Java, Kotlin,
        Rust, PHP, C#, Swift or C++ file (declared_function_report: name and line must both match), with the nesting
        of the containers among them; names maps a declared (key, line) to the name its length is recorded under when
        the two differ (a C++ test, matched by (macro, line), is recorded as Suite.Name); what tree-sitter did not
        measure is recorded on the entry (_note_unmeasured). The range of each measured function is noted for the
        body hashes, tests ((name, line) as recorded) with their mark."""
        details, reason, unread = declared_function_report(info.path, content, declared, parser=self._ts_parser)
        if names:
            details = {(names.get(key, key[0]), key[1]): value for key, value in details.items()}
        _note_ranges([(name, line, length) for (name, line), (length, *_) in details.items()], tests=tests)
        self._note_unmeasured(info, reason, unread)
        definitions: Dict[str, List[Tuple[int, int, int]]] = {}
        for (name, line), (length, nested, own, *_) in details.items():
            definitions.setdefault(name, []).append((line, own if nested and own is not None else length, length))
            # A name declared more than once is judged by its longest function, as for Python
            if length > info.function_lines[name]:
                info.function_lines[name] = length
                info.nested_functions.pop(name, None)
                info.own_function_lines.pop(name, None)
                if nested:
                    info.nested_functions[name] = nested
                    if own is not None:
                        info.own_function_lines[name] = own
        record_definitions(info, definitions)

    def _note_unmeasured(self, info: FileInfo, reason: Optional[str], unread: int = 0) -> None:
        """Record why tree-sitter measured none or not all of the file's functions: a worker failure (FAILURE_WARNINGS:
        lengths 0, entry kept out of the disk caches, logged); unread functions (unreadable_warning) or a file over the
        size limit (AZL-23), which the content and the limit in the key of a cached entry decide, cached with the entry"""
        if reason in FAILURE_WARNINGS:
            info.warning, info.transient = FAILURE_WARNINGS[reason], True
            write_log(f"{info.path}: {info.warning}", "warning")
        elif reason == UNREADABLE:
            info.warning = unreadable_warning(unread)
        elif reason == TOO_LARGE:
            info.warning = too_large_warning(info.language, self.content_thresholds is not None)

    def _parse_by_language(self, content: str, language: Optional[str] = None) -> tuple:
        """Parse the file with the regex parser of language (by default the project language): the file's own
        language, which its extension names (see file_language)"""
        parsers = {
            "python": self._parse_python, "javascript": self._parse_js_ts, "typescript": self._parse_js_ts,
            "rust": self._parse_rust, "go": self._parse_go, "java": self._parse_java,
            "swift": self._parse_swift, "kotlin": self._parse_kotlin, "csharp": self._parse_csharp,
            "cpp": self._parse_cpp, "php": self._parse_php,
        }
        parser = parsers.get(language or self.language)
        return parser(content) if parser else ([], [], [])
    
    def _parse_python(self, content: str) -> tuple:
        """Parse Python source and return (functions, classes, imports); returns an empty result on parse failure"""
        try:
            functions, classes, imports, _, _ = parse_python_source(content)
        except PARSE_ERRORS:
            return [], [], []
        return functions, classes, imports
    
    def _parse_js_ts(self, content: str) -> tuple:
        """JavaScript/TypeScript, returns (functions, classes, imports); see parse_js_symbols"""
        functions, classes, imports = parse_js_symbols(content)
        return [name for name, _ in functions], [name for name, _ in classes], [module for module, _ in imports]
    
    def get_function_body(self, file_path: Path, function_name: str) -> str:
        """Return the function body"""
        try:
            content = as_text_mode(read_repository_file(self.project_path, file_path, FILE_KINDS["source"])
                                   .raise_for_refusal())
            
            tree = utils.parse_python_ast(content)
            
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.name == function_name:
                    # Line range of the function body
                    start = node.lineno
                    end = node.end_lineno if hasattr(node, 'end_lineno') else start + 50
                    lines = content.split('\n')[start-1:end]
                    return '\n'.join(lines)
        except Exception:
            pass
        
        return ""
    
    def find_similar_functions(self, func_name: str, threshold: float = 0.8) -> List[Dict]:
        """Find similar function names"""
        similar = []
        
        for name, info in self._functions.items():
            if name == func_name:
                continue
            
            # Simple similarity: based on the common prefix
            common_prefix = self._common_prefix(func_name, name)
            similarity = len(common_prefix) / max(len(func_name), len(name))
            
            if similarity >= threshold:
                similar.append({
                    "name": name,
                    "file": info["file"],
                    "similarity": similarity,
                })
        
        return sorted(similar, key=lambda x: -x["similarity"])
    
    @staticmethod
    def _common_prefix(s1: str, s2: str) -> str:
        """Return the common prefix"""
        for i, (c1, c2) in enumerate(zip(s1, s2)):
            if c1 != c2:
                return s1[:i]
        return s1 if len(s1) < len(s2) else s2
