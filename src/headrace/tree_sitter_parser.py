"""
TreeSitterParser - tree-sitter based code parser

Uses tree-sitter for more precise code parsing, extracting functions, classes, imports and similar information;
requires the optional dependency tree-sitter and the matching grammar packages.
"""

import re
import sys
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

from .js_masking import normalize_lone_cr
from .language_table import ROW, grammar_row
from .languages import CPP_SUFFIXES
from .ts_worker import (ANSWER_TOO_LARGE, GRAMMAR_MISSING, OVER_MEMORY, TIMED_OUT, WORKER_DISABLED, WORKER_FAILED,
                        TreeSitterFailure,
                        TreeSitterWorker, get_worker, positive_setting)
from .ts_languages import (  # noqa: F401  (re-exported: moved to ts_languages)
    _brace_pairs, _BRACES, counts_unread_functions, _JS_TS_LANGUAGES, _CPP_TRY_BODY, _CPP_WRAPPERS, _FIRST_LINE, _FUNCTION_BODIES,
    _JS_FUNCTION_VALUES, _JS_VARIABLE_DECLARATIONS, _HEADRACE_NAMES, _NAMED_FUNCTION_NODES, _SCOPE,
    _SPAN, _SWIFT_SUBSCRIPT_BODY, tree_sitter_language, _TREE_SITTER_NAMES, _TS_LANGUAGE_RULES,
    TSFileResult, TSNode)
from .ts_visit import (  # noqa: F401  (re-exported: moved to ts_visit)
    _count_nested_functions, _SWIFT_KEYWORD_NAMES, _TS_CONTAINER_TYPES, _TS_RECOVERY_STOPS)
from .ts_visit import _TreeSitterVisit
from .ts_report import (_bodiless, _declared_without_body, _drop_declared, _first_parse_details, _tsx_details,
                        _unread_count)
from .ts_extract import _TreeSitterExtract, carries_old_texts, fill_old_texts, source_text
from .ts_directives import directive_details
from .ts_class_walk import remember_parse, tree_facts
from .ts_nesting import nesting_asked

try:
    from tree_sitter import Language, Parser
    TREE_SITTER_AVAILABLE = True
except ImportError:
    TREE_SITTER_AVAILABLE = False


# Language mapping
LANGUAGE_MAP = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".mts": "typescript",
    ".cts": "typescript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".rs": "rust",
    ".go": "go",
    ".java": "java",
    ".swift": "swift",
    # Kotlin scripts (.kts, such as build.gradle.kts) are build scripts and configuration, not source files
    ".kt": "kotlin",
    ".cs": "c_sharp",
    ".php": "php",
}
# Every C++ suffix (languages.CPP_SUFFIXES: sources, headers, parts and module units) is parsed as C++; .h too, since the
# optional dependency installs only tree-sitter-cpp, which also reads C headers. A module unit's module lines are
# errors the per-function rule handles
LANGUAGE_MAP.update({suffix: "cpp" for suffix in CPP_SUFFIXES})

# Tree-sitter language package mapping: language -> (module name, language function names to try in order)
TS_LANGUAGE_PACKS = {
    "python": ("tree_sitter_python", ("language",)),
    "javascript": ("tree_sitter_javascript", ("language",)),
    "typescript": ("tree_sitter_typescript", ("language_typescript",)),
    "tsx": ("tree_sitter_typescript", ("language_tsx",)),
    "rust": ("tree_sitter_rust", ("language",)),
    "go": ("tree_sitter_go", ("language",)),
    "java": ("tree_sitter_java", ("language",)),
    "kotlin": ("tree_sitter_kotlin", ("language",)),
    "cpp": ("tree_sitter_cpp", ("language",)),
    "c_sharp": ("tree_sitter_c_sharp", ("language",)),
    "php": ("tree_sitter_php", ("language_php", "language")),
    "swift": ("tree_sitter_swift", ("language",)),
}


# The reason recorded for a grammar the installed tree-sitter refuses for its language version (the ABI): the grammars
# of the extra need ABI 15, which tree-sitter reads from 0.25 on (the extra's floor)
GRAMMAR_VERSION_REASON = "tree-sitter 0.25 or newer is required"
_INCOMPATIBLE_VERSION = re.compile(r"Incompatible Language version", re.IGNORECASE)


def grammar_load_reason(error: BaseException) -> str:
    """The reason recorded for a grammar that is installed but could not be loaded: GRAMMAR_VERSION_REASON when the
    installed tree-sitter rejects the grammar's language version, else the error's text"""
    text = str(error)
    if _INCOMPATIBLE_VERSION.search(text):
        return GRAMMAR_VERSION_REASON
    return text or type(error).__name__


def _cpp_pre_parse(source: bytes) -> bytes:
    """C++: the macro words a grammar cannot read blanked (cpp_symbols.blank_macro_words: FMT_CONSTEXPR,
    ABSL_NAMESPACE_BEGIN, WINAPI, SAL annotations), then each test head's arguments blanked and each section head
    turned into if(1 ...) (cpp_symbols.rewrite_test_heads), so TEST(Suite, Name) { ... } reads as a function named
    TEST on the head's line; both keep every byte offset"""
    from .cpp_symbols import blank_macro_words, rewrite_test_heads
    return rewrite_test_heads(blank_macro_words(source))


# The per-language pre-parse hook: a function over the source bytes, applied before the grammar parses them, in this
# process and in the worker process alike (both run _parse_for_answer); each keeps every byte offset, so names and
# lines are read from the rewritten bytes as from the source. C++ only (_cpp_pre_parse)
_PRE_PARSE: Dict[str, Callable[[bytes], bytes]] = {"cpp": _cpp_pre_parse}


class TreeSitterParser(_TreeSitterVisit, _TreeSitterExtract):
    """Tree-sitter parser. Every file is parsed in the worker process (ts_worker), under the time and memory limits;
    use_worker=False parses in this process instead, which is how the worker itself runs."""
    
    def __init__(self, use_worker: bool = True):
        self._parsers: Dict[str, Parser] = {}
        self._languages: Dict[str, Language] = {}
        # The grammars that are installed but could not be loaded, with the reason (see _init_languages)
        self._load_failures: Dict[str, str] = {}
        self._use_worker = use_worker
        self._worker: Optional[TreeSitterWorker] = None  # the process-wide worker unless one is given
        
        if TREE_SITTER_AVAILABLE:
            self._init_languages()
    
    def _init_languages(self):
        """Initialize language support: every grammar package of TS_LANGUAGE_PACKS that can be imported is loaded; one
        that is installed but cannot be loaded is recorded in _load_failures with the reason (grammar_load_reason)
        instead of being left out silently, so its files say why their functions are not measured"""
        import importlib
        failure = None
        try:
            for lang_name, (pack_name, factories) in TS_LANGUAGE_PACKS.items():
                try:
                    module = importlib.import_module(pack_name)
                except ImportError:
                    continue
                failure = None
                for factory in factories:
                    if not hasattr(module, factory):
                        continue
                    try:
                        self._languages[lang_name] = Language(getattr(module, factory)())
                        self._parsers[lang_name] = Parser(self._languages[lang_name])
                    except Exception as error:
                        self._languages.pop(lang_name, None)
                        failure = error
                        continue
                    failure = None
                    break
                if failure is not None and lang_name not in self._parsers:
                    self._load_failures[lang_name] = grammar_load_reason(failure)
        finally:
            del failure  # the last load error: this frame gives it up as it leaves (no traceback cycle)

    def load_failures(self) -> Dict[str, str]:
        """{tree-sitter language name: reason} of the grammars installed in this process that could not be loaded"""
        return dict(self._load_failures)

    def load_failure(self, file_path: str) -> Optional[str]:
        """Why the grammar for this file's extension could not be loaded, in this process or (when parsing in the
        worker process) in the worker, which reports its load failures at the handshake; None when it was loaded
        or is not installed"""
        lang_name = LANGUAGE_MAP.get(Path(file_path).suffix.lower())
        if lang_name is None:
            return None
        if lang_name in self._load_failures:
            return self._load_failures[lang_name]
        if not self._use_worker or lang_name not in self._parsers:
            return None
        reported = getattr(self._worker or get_worker(), "load_failures", None)
        return (reported() or {}).get(lang_name) if reported is not None else None

    def is_available(self) -> bool:
        """Check whether Tree-sitter is available in this process (the worker process is not consulted)"""
        return TREE_SITTER_AVAILABLE and len(self._parsers) > 0

    def _worker_languages(self) -> Optional[Set[str]]:
        """The grammars the worker process reports at its handshake (starting it when needed); None when it reports
        no list, when it cannot be started (the next parse raises the failure), or when parsing in this process"""
        if not self._use_worker:
            return None
        return (self._worker or get_worker()).languages()

    def _has_grammar(self, lang_name: Optional[str]) -> bool:
        """Whether the grammar is loaded on both sides: in this process and, when parsing in the worker process, in
        the worker (a worker that reports no list is taken to have what this process has)"""
        if lang_name not in self._parsers:
            return False
        reported = self._worker_languages()
        return reported is None or lang_name in reported
    
    def get_supported_languages(self) -> List[str]:
        """The languages whose grammar is loaded in this process and in the worker process"""
        return [name for name in self._parsers if self._has_grammar(name)]

    def supports_file(self, file_path: str) -> bool:
        """Whether the grammar for this file's extension is loaded in this process and in the worker process (the
        extension is compared in lower case)"""
        return self._has_grammar(LANGUAGE_MAP.get(Path(file_path).suffix.lower()))

    def grammar_installed(self, file_path: str) -> bool:
        """Whether this process has the grammar for the file's extension, whatever the worker process reports"""
        return LANGUAGE_MAP.get(Path(file_path).suffix.lower()) in self._parsers
    
    def parse_file(self, file_path: str, content: str, nesting: bool = False) -> Optional[TSFileResult]:
        """Parse a file: None when the grammar for its extension is not loaded on both sides (see supports_file) or,
        in this process, when the parse fails in an ordinary way. The parse runs in the worker process, and raises
        TreeSitterFailure when the worker exceeds its time or memory limit, fails, or gives no result for the file
        (the caller takes the regex path). No size limit is applied here: HEADRACE_TREE_SITTER_MAX_KB is asked
        before the call, by function_lengths_unavailable, by every caller of the package; a larger file is still
        under the worker's limits. Made with use_worker=False, the parser parses in this process with no limit at
        all: in the package only the worker process does (C11-9, the design K8 of 2026-12-22).
        
        Args:
            file_path: file path
            content: file content
            nesting: whether the walk measures the nesting depth of each function (ts_nesting; off by default)
            
        Returns:
            Parse result
        """
        # Detect the language
        ext = Path(file_path).suffix
        lang_name = LANGUAGE_MAP.get(ext)
        
        if not lang_name or not self._has_grammar(lang_name):
            return None
        if self._use_worker:
            result = self._parse_in_worker(file_path, content, **nesting_asked(nesting))
            # the old texts the answer carries as offsets, from the source the worker read: only for an answer that
            # carries some (the bytes are made again only then: a C++ file's pre-parse walks it, once a check)
            if result is not None and carries_old_texts(result):
                fill_old_texts(result, self._source_bytes(lang_name, content))
        else:
            result = self._parse_in_process(file_path, content, **nesting_asked(nesting))
        if result is not None:  # its kinds of function (ts_kinds) and class records (ts_class_walk), for the notes
            remember_parse(lang_name, content, result)
        return result

    def _parse_in_worker(self, file_path: str, content: str, nesting: bool = False) -> TSFileResult:
        data = (self._worker or get_worker()).parse(file_path, content, **nesting_asked(nesting))
        return TSFileResult.from_answer(file_path, data)

    def _parse_in_process(self, file_path: str, content: str, nesting: bool = False) -> Optional[TSFileResult]:
        """parse_in_process with the in-process contract of parse_file: None when the parse fails"""
        try:
            return self.parse_in_process(file_path, content, **nesting_asked(nesting))
        except Exception:
            return None

    def parse_in_process(self, file_path: str, content: str, nesting: bool = False) -> Optional[TSFileResult]:
        """Parse the file in this process: None when this process has no grammar for its extension; an ordinary
        parse error propagates. The worker process runs the same parse without giving the old texts of the records
        added first back (_parse_for_answer, ts_worker.WORKER_SCRIPT), so that such an error reaches the parent as an
        error answer (WORKER_FAILED) rather than as no result (GRAMMAR_MISSING); here they are given back
        (ts_extract.fill_old_texts)"""
        result = self._parse_for_answer(file_path, content, nesting)
        if result is not None and carries_old_texts(result):
            fill_old_texts(result, self._source_bytes(result.language, content))
        return result

    def _parse_for_answer(self, file_path: str, content: str, nesting: bool = False) -> Optional[TSFileResult]:
        """The parse the worker runs: parse_in_process without giving the old texts of the records added first back;
        their places stay with the records, for TSFileResult.answer (the worker's answer carries them as numbers)"""
        lang_name = LANGUAGE_MAP.get(Path(file_path).suffix)
        parser = self._parsers.get(lang_name)
        if parser is None:
            return None
        source = self._source_bytes(lang_name, content)
        tree = parser.parse(source)
        result = TSFileResult(path=file_path, language=lang_name, has_error=bool(getattr(tree.root_node, "has_error", False)))
        self._walk_tree(tree.root_node, result, source, nesting)
        tree_facts(result, tree.root_node, source)  # the kinds of function it does not measure, the class records
        return result

    @staticmethod
    def _source_bytes(lang_name: str, content: str) -> bytes:
        """The bytes the grammar of lang_name reads for content: tree-sitter positions are byte offsets, so names are
        always sliced from the encoded bytes and then decoded. The grammars do not end a line at a lone \r, so it is
        handed over as \n (the same number of bytes): lines are then numbered as count_lines counts them; a language's
        pre-parse rewrite keeps every byte offset (see _PRE_PARSE)"""
        source = normalize_lone_cr(content).encode("utf-8", "replace")
        hook = _PRE_PARSE.get(lang_name)
        return hook(source) if hook is not None else source

    @staticmethod
    def _text(source: bytes, node) -> str:
        """Source text of the node"""
        return source_text(source, node.start_byte, node.end_byte)
    
    # ---------- Dependencies per language ----------

# Global parser instance
_global_parser: Optional[TreeSitterParser] = None


def get_tree_sitter_parser() -> TreeSitterParser:
    """Get the global Tree-sitter parser"""
    global _global_parser
    if _global_parser is None:
        _global_parser = TreeSitterParser()
    return _global_parser


def parse_with_tree_sitter(file_path: str, content: str) -> Optional[TSFileResult]:
    """Parse a file with Tree-sitter; None when it cannot be parsed: a file whose grammar is not loaded on both
    sides, an ordinary parse failure, and every reason of TreeSitterFailure alike (a limit of the worker passed, the
    worker failed or disabled, no result for the file), which parse_file raises. No size limit is applied
    (HEADRACE_TREE_SITTER_MAX_KB is asked by function_lengths_unavailable, which this call does not ask); the
    worker's limits apply (C11-9)
    
    Args:
        file_path: file path
        content: file content
        
    Returns:
        Parse result
    """
    parser = get_tree_sitter_parser()
    try:
        return parser.parse_file(file_path, content)
    except TreeSitterFailure:
        return None


# With tree-sitter installed, source files larger than this size once encoded as UTF-8 are not handed to it and go straight to the regex path (same result as without tree-sitter).
# The grammars themselves are quadratic: a long run of crafted tokens takes 0.5–2 seconds at 4 KB (repeated ?$- in PHP about 2 seconds, repeated ?&! in C# about 1.5 seconds with tree-sitter-c-sharp 0.23.5, repeated && ! in Swift about 1.6 seconds, repeated ?&! in C++ about 0.55 seconds, measured in the worker),
# 2–6 seconds at 8 KB, and tens of seconds to minutes at 256 KB. (tree-sitter-c-sharp 0.24.0 reads repeated ?&! in linear time: milliseconds at 16 KB, about 1.7 seconds at 256 KB.) Newer py-tree-sitter versions dropped the parse timeout, and any exception in the progress callback (for example Ctrl-C)
# makes the interpreter segfault, so a parse cannot be stopped inside this process: every file is parsed in the worker process (ts_worker), where each parse has a time limit
# (HEADRACE_TREE_SITTER_TIMEOUT, default 2 seconds), so a crafted file costs at most that long, and the size limit can be 256 KB by default. The round trip to the worker costs
# about a tenth of the parse time (200 JS files of 2–8 KB: 499 ms in process, 549 ms through the worker; a 2 KB file 0.84 ms against 0.92 ms)
TREE_SITTER_MAX_KB_ENV = "HEADRACE_TREE_SITTER_MAX_KB"
DEFAULT_TREE_SITTER_MAX_KB = 256


# The largest size limit (bytes): a larger HEADRACE_TREE_SITTER_MAX_KB, such as 1e308, whose size in bytes is no longer
# a finite number, and an infinite one, such as 1e309 or inf, are read as this one
MAX_TREE_SITTER_BYTES = sys.maxsize


def tree_sitter_max_bytes() -> int:
    """Size limit for tree-sitter (bytes): the environment variable HEADRACE_TREE_SITTER_MAX_KB (in KB, decimals allowed);
    the default is used, with a warning logged once, when it is not a positive number (as for the worker's
    variables, ts_worker.positive_setting), and a limit above MAX_TREE_SITTER_BYTES, an infinite one included, is
    capped to it"""
    limit = positive_setting(TREE_SITTER_MAX_KB_ENV, DEFAULT_TREE_SITTER_MAX_KB, infinite_ok=True) * 1024
    return int(limit) if limit < MAX_TREE_SITTER_BYTES else MAX_TREE_SITTER_BYTES


def _within(content: str, limit: int) -> bool:
    """Whether content, encoded as UTF-8, is within limit bytes (a rough check on the character count first: 1 to 4 bytes per character)"""
    if len(content) > limit:
        return False
    if len(content) * 4 <= limit:
        return True
    return len(content.encode("utf-8", "replace")) <= limit


def _tree_sitter_allowed(content: str) -> bool:
    """Whether content, encoded as UTF-8, is within the tree-sitter size limit"""
    return _within(content, tree_sitter_max_bytes())


# Why tree-sitter cannot measure the function lengths of a file (see function_lengths_unavailable); the worker
# process's reasons TIMED_OUT, OVER_MEMORY, WORKER_FAILED and WORKER_DISABLED (ts_worker) are known only after
# parsing, and GRAMMAR_MISSING either before (the worker reported no grammar for the file at its handshake) or after
# (no result)
NOT_INSTALLED = "not_installed"  # tree-sitter or the grammar for the file's extension is not installed
# The grammar for the file's extension is installed but could not be loaded (TreeSitterParser.load_failure gives the
# reason, for example GRAMMAR_VERSION_REASON)
GRAMMAR_LOAD_FAILED = "grammar_load_failed"
TOO_LARGE = "too_large"  # the file is larger than HEADRACE_TREE_SITTER_MAX_KB after UTF-8 encoding
# Some declared functions of a Go, Java, Kotlin, Rust, PHP, C#, Swift or C++ file have no record (they lie in an
# error node, hold one, or are read as an expression), or of a JS/TS file (see _unread_count): those functions are
# not measured, the others are (see declared_function_details)
UNREADABLE = "unreadable"
# What the scan results record about a file the worker process could not parse (FileInfo.warning): the file was
# parsed with the regex path, and its function lengths are 0
FAILURE_WARNINGS = {
    TIMED_OUT: ("tree-sitter timed out on this file (HEADRACE_TREE_SITTER_TIMEOUT); the regex path was used and "
                "function lengths are 0"),
    OVER_MEMORY: ("tree-sitter exceeded its memory limit on this file (HEADRACE_TREE_SITTER_MEMORY_MB); the regex path "
                  "was used and function lengths are 0"),
    ANSWER_TOO_LARGE: ("the tree-sitter worker's answer for this file came to more than its limit; the regex path was "
                       "used and function lengths are 0"),
    WORKER_FAILED: ("the tree-sitter worker process failed on this file; the regex path was used and function "
                    "lengths are 0"),
    GRAMMAR_MISSING: ("the tree-sitter worker process has no usable grammar for this file; the regex path was used "
                      "and function lengths are 0"),
    WORKER_DISABLED: ("tree-sitter worker disabled after repeated failures; the regex path was used and function "
                      "lengths are 0"),
}


def unreadable_warning(unread: int) -> str:
    """What the scan results record about a file (of a grammar whose unread functions are counted: the grammar row's
    unread_functions_counted) of which tree-sitter could not read unread
    functions (UNREADABLE): those functions are not measured, and function_lines, keyed by name, shows 0 for each of their
    names unless a measured function shares it (that function's length is kept)"""
    if unread == 1:
        return ("tree-sitter could not read 1 function of this file; it is not measured (a name shared with a "
                "measured function keeps that function's length in function_lines)")
    return (f"tree-sitter could not read {unread} functions of this file; they are not measured (a name shared with a "
            "measured function keeps that function's length in function_lines)")


def too_large_warning(language: str, bodies: bool) -> str:
    """The scan's warning for a file with functions larger than HEADRACE_TREE_SITTER_MAX_KB (TOO_LARGE; queue row
    AZL-23), in the words of the check of the file (skip_notes): its function length note and, when the scan hashes
    bodies (bodies: the duplicate body check is on), its duplicate body note, joined by "; ". JS and TS share the
    label JavaScript/TypeScript, as in the check's notes (tests/test_scan_size_limit_warning.py holds the two equal):
    the row's label in the table of languages"""
    label = ROW[language].label
    reason = f"(file larger than {TREE_SITTER_MAX_KB_ENV})"
    return f"function length for {label} {reason}" + (f"; duplicate bodies for {label} {reason}" if bodies else "")


def function_lengths_unavailable(file_path: str, content: str, parser: Optional[TreeSitterParser] = None) -> Optional[str]:
    """Why tree-sitter cannot measure the function lengths of this file: GRAMMAR_LOAD_FAILED (the grammar is installed
    but could not be loaded, here or in the worker process; TreeSitterParser.load_failure gives the reason),
    NOT_INSTALLED, GRAMMAR_MISSING (this process has the grammar, the worker process reported none for it) or
    TOO_LARGE; None when it can. The size limit is
    tree_sitter_max_bytes, the one the scanner applies, so checks and scans hand the same files to tree-sitter.
    parser is the global parser unless one is given (the scanner passes its own); a stand-in without
    grammar_installed reports NOT_INSTALLED for every file it does not support."""
    return unreadable_here(file_path, parser) or (None if _tree_sitter_allowed(content) else TOO_LARGE)


def unreadable_here(file_path: str, parser: Optional[TreeSitterParser] = None) -> Optional[str]:
    """Why tree-sitter can read no file of this file's kind here, whatever its content: GRAMMAR_LOAD_FAILED,
    GRAMMAR_MISSING or NOT_INSTALLED; None when it can (core_analysis_mode.function_length_unmeasured_here asks it)"""
    parser = parser or get_tree_sitter_parser()
    if parser.supports_file(file_path):
        return None
    load_failure = getattr(parser, "load_failure", None)
    if load_failure is not None and load_failure(file_path) is not None:
        return GRAMMAR_LOAD_FAILED
    installed_here = getattr(parser, "grammar_installed", None)
    return GRAMMAR_MISSING if installed_here is not None and installed_here(file_path) else NOT_INSTALLED


def declared_function_lengths(file_path: str, content: str, declared: Iterable[Tuple[str, int]],
                              parser: Optional[TreeSitterParser] = None) -> Tuple[Dict[Tuple[str, int], int], Optional[str]]:
    """Function lengths (lines) measured with tree-sitter for the declared functions [(name, line)] of a JS/TS file, as
    recognized by the regex rules (scanner.parse_js_symbols). This is the one matching rule shared by the scan results
    (function_lines) and the function length check: a tree-sitter function counts only when both its name and its
    line match a declaration, and functions tree-sitter gives no length for are left out. With tree-sitter, every
    kind of function the regex rules recognize has a length: function and generator declarations, arrow functions,
    function expressions and generators assigned to const / let / var, and named function expressions used as values.

    Returns ({(name, line): lines}, None), or ({}, reason) when tree-sitter cannot be used for this file (see
    function_lengths_unavailable), or ({}, ts_worker.TIMED_OUT / OVER_MEMORY / WORKER_FAILED / GRAMMAR_MISSING /
    WORKER_DISABLED) when the worker process could not parse it. With no declared functions there is nothing to measure: ({}, None), and the file is not
    parsed. parser is the global parser unless one is given (the scanner passes its own)."""
    details, reason = declared_function_details(file_path, content, declared, parser)
    return {key: length for key, (length, *_) in details.items()}, reason


def declared_function_details(file_path: str, content: str, declared: Iterable[Tuple[str, int]],
                              parser: Optional[TreeSitterParser] = None
                              ) -> Tuple[Dict[Tuple[str, int], Tuple[int, int, Optional[int]]], Optional[str]]:
    """declared_function_report without the number of unread functions"""
    details, reason, _ = declared_function_report(file_path, content, declared, parser)
    return details, reason


def declared_function_report(file_path: str, content: str, declared: Iterable[Tuple[str, int]],
                             parser: Optional[TreeSitterParser] = None, nesting: bool = False
                             ) -> Tuple[Dict[Tuple[str, int], Tuple[int, int, Optional[int]]], Optional[str], int]:
    """declared_function_lengths with the nesting of each function: ({(name, line): (lines, nested functions, own
    lines)}, None), where nested functions counts the named functions defined inside it at any depth (0 for a leaf
    function) and own lines are its lines minus the lines its nested functions cover (a leaf's lines; None for a
    container whose record gives none), or ({}, reason) when tree-sitter cannot be used for this file or the worker
    process could not parse it. When several tree-sitter functions match one declaration, the longest one counts
    (the first of equally long ones). For a file of a grammar whose unread functions are counted (the grammar row's
    unread_functions_counted), when some declarations match no record (a
    function in or holding an error node, which gets no record, one the grammar reads as an expression, such as an
    annotated Kotlin local function after another statement, or a JS/TS function with a Flow signature the JavaScript
    grammar cannot read), the details of the others come with reason UNREADABLE: the declarations missing from them
    are the functions tree-sitter could not read (of a C# file, after the second parse of ts_directives). A Rust
    declaration on a line of a macro invocation or definition (TSFileResult.token_tree_lines: cfg_if! { ... } and the
    like) has no record either, and is not measured, but is no function the grammar could not read. The third value
    is the number of unread functions (0 unless the reason is UNREADABLE). With nesting, each detail ends with the
    function's nesting depth (ts_nesting)."""
    wanted = set(declared)
    if not wanted:
        return {}, None, 0
    parser = parser or get_tree_sitter_parser()
    reason = function_lengths_unavailable(file_path, content, parser)
    if reason is not None:
        return {}, reason, 0
    path = Path(file_path)
    parse_path = str(path.with_suffix(path.suffix.lower()))  # the grammar of the lower-case extension (A.JS is JS)
    try:
        result = parser.parse_file(parse_path, content, **nesting_asked(nesting))
    except TreeSitterFailure as failure:
        return {}, failure.reason, 0
    bodiless = _bodiless(result, wanted)
    details, fallback, starts = _first_parse_details(result, wanted - bodiless)
    tsx_errors: List[List[int]] = []
    grammar = grammar_row(result.language) if result is not None else None
    if grammar is not None and grammar.tsx_second_parse and len(details) + len(bodiless) < len(wanted):
        try:
            tsx_details, tsx_bodiless, tsx_errors = _tsx_details(parser, path, content, wanted - bodiless - set(details),
                                                                 starts, nesting)
        except TreeSitterFailure as failure:
            return {}, failure.reason, 0
        details.update(tsx_details)
        bodiless |= tsx_bodiless - set(fallback)  # a length of the first parse stays rather than leave (RJ-2)
        details.update((key, value) for key, value in fallback.items() if key not in details)
    if grammar is not None and grammar.bodiless_by_text:
        bodiless |= _drop_declared(content, details)
    details.update(directive_details(parser, parse_path, content, result, wanted - bodiless - set(details), nesting))
    return _with_unread(result, content, wanted, details, bodiless, tsx_errors)


def _with_unread(result, content: str, wanted, details, bodiless, tsx_errors):
    """declared_function_report's answer for the merged details: with reason UNREADABLE and the number of unread
    functions when the file's grammar counts them (the grammar row's unread_functions_counted) and some are unread"""
    grammar = grammar_row(result.language) if result is not None else None
    if grammar is not None and grammar.unread_functions_counted and len(details) + len(bodiless) < len(wanted):
        if grammar.bodiless_by_text:
            bodiless |= _declared_without_body(content, wanted - set(details) - bodiless)
        unread = _unread_count(result, wanted - set(details) - bodiless, tsx_errors, content)
        if unread:
            return details, UNREADABLE, unread
    return details, None, 0
