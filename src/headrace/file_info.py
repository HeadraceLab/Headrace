"""The scan record of one file: FileInfo and its scan-result entry, the line count and digest of a file, the text of a
parse error, and the content ranges the duplicate body check reads while a file is scanned."""
import hashlib
import re
import threading
import unicodedata
import zlib
from dataclasses import dataclass, field
from typing import Dict, FrozenSet, Iterable, List, NamedTuple, Optional, Set, Tuple

from .result_notes import Cut
from .source_masking import _LINE_BREAK, mask_source


# Exceptions recorded per file as parse_error when parsing fails (read, decode, syntax, nesting too deep, out of memory)
PARSE_ERRORS = (SyntaxError, ValueError, RecursionError, MemoryError, OSError, UnicodeError)

# The tree-sitter size limit (HEADRACE_TREE_SITTER_MAX_KB) lives in tree_sitter_parser, which the checks use too, and is
# re-exported from here


def count_lines(content: str) -> int:
    """Line count: only \\n, \\r\\n and \\r count as line breaks (consistent with how the Python interpreter and ast number lines).
    str.splitlines() also breaks at form feeds, \\x1c-\\x1e, \\x85 and U+2028/U+2029, so source containing page breaks would get an inflated line count."""
    if not content:
        return 0
    return len(_LINE_BREAK.findall(content)) + (0 if content.endswith(("\n", "\r")) else 1)


def file_digest(data: bytes) -> str:
    """Content fingerprint of a file (SHA-256). Signed cache entries rely on it to bind scan results to file content, so a digest open to crafted collisions is not used"""
    return hashlib.sha256(data).hexdigest()


def describe_error(error: BaseException) -> str:
    """parse_error text: exception type plus a short description; system errors carry no absolute paths"""
    if isinstance(error, OSError) and error.strerror:
        detail = error.strerror
    else:
        detail = str(error)
    return f"{type(error).__name__}: {detail}" if detail else type(error).__name__


# The most distinct words of a text that cannot be parsed whose numbers its entry keeps (unread_names)
MOST_UNREAD_NAMES = 20_000


def _word_number(word: str) -> int:
    return zlib.crc32(word.encode("ascii"))


def unread_names(*texts: str) -> Optional[List[int]]:
    """A number for each distinct ASCII word of the texts of a Python file that cannot be parsed (FileInfo.unread_names), the
    words read as Python reads a name (NFKC); sorted. None where the words are not all known: a NUL in a text (one of a wide
    encoding with no mark), no ASCII word in a text that is not empty (another encoding), more than MOST_UNREAD_NAMES, or no
    memory to read them. A number that two words share makes a word look present, never absent"""
    words: Set[str] = set()
    try:
        for text in texts:
            if "\x00" in text:
                return None
            for found in re.finditer(r"\w+", text if text.isascii() else unicodedata.normalize("NFKC", text)):
                if found.group().isascii():
                    words.add(found.group())
                    if len(words) > MOST_UNREAD_NAMES:
                        return None
    except MemoryError:
        return None
    return None if not words and any(text.strip() for text in texts) else sorted({_word_number(word) for word in words})


def names_word(names: Optional[Iterable[int]], word: str) -> bool:
    """Whether a text of which unread_names keeps names may hold the ASCII word: always where names is None"""
    return names is None or _word_number(word) in names


class UnreadOld(NamedTuple):
    """A file of the old side of a comparison whose content the scan cannot read (scan_cache.unread_old): the parse_error of
    its entry, whether that can pass the next time (FileInfo.transient), and its unread_names"""
    reason: str
    transient: bool
    names: Optional[FrozenSet[int]]


class InConflict(NamedTuple):
    """The old side of a write or of a commit where files of it hold a merge conflict (FileInfo.conflict), as the cycle step reads
    it for a cycle of files that hangs on one of them (the cycles between layers are judged as if no file were in conflict): these
    files, at a commit under the names of the new side, and the scan results and the unread files with each of them as one that the
    scan cannot read (scan_cache.old_side_infos)"""
    files: FrozenSet[str]
    before: Dict
    unread: Dict[str, UnreadOld]


class _ContentRanges:
    """The functions with a measured range that the extraction of one file noted: (name, line, lines), the Python
    docstring spans, and the (name, line) of the tests among them; and the text mask_source(content, language) gave
    the extraction, when it masked the file that way, which function_hashes then reads instead of masking again"""

    def __init__(self):
        self.ranges: List[Tuple[str, int, int]] = []
        self.docstring_spans: List[Tuple[int, int, int, int]] = []
        self.tests: Set[Tuple[str, int]] = set()
        self.masked: Optional[str] = None


# The ranges of the file the current thread extracts (ProjectScanner._extract_symbols; the parallel scan parses files
# in threads); None outside an extraction
_CONTENT_RANGES = threading.local()


def _masked_source(content: str, language: str) -> str:
    """mask_source(content, language), noted for the body hashes of the file being extracted (_ContentRanges.masked)"""
    masked = mask_source(content, language)
    found = getattr(_CONTENT_RANGES, "found", None)
    if found is not None:
        found.masked = masked
    return masked


def _note_ranges(ranges: Iterable[Tuple[str, int, int]], docstring_spans: Iterable[Tuple[int, int, int, int]] = (),
                 tests: Iterable[Tuple[str, int]] = ()) -> None:
    """Note the measured ranges of the file being extracted, for its body hashes"""
    found = getattr(_CONTENT_RANGES, "found", None)
    if found is None:
        return
    found.ranges.extend(ranges)
    found.docstring_spans.extend(docstring_spans)
    found.tests.update(tests)


def repeated_definitions(definitions: Dict[str, List[Tuple[int, ...]]]) -> Dict[str, List[int]]:
    """{name: [(line, judged lines, ...)] of its measured definitions} -> {name: judged lines in source order} for the
    names with more than one measured definition (see FileInfo.function_definition_lines)"""
    return {name: [item[1] for item in sorted(found)] for name, found in definitions.items() if len(found) > 1}


def record_definitions(info, definitions: Dict[str, List[Tuple[int, int, int]]]) -> None:
    """Record on info, from {name: [(line, judged lines, lines in all)] of its measured definitions, in the order the
    longest was chosen in}, function_definition_lines and function_definition_starts (see FileInfo) of the names
    with more than one measured definition. The definition described in full is the first of the longest in all, as
    the scan chooses it."""
    info.function_definition_lines = repeated_definitions(definitions)
    info.function_definition_starts = {
        name: {"starts": sorted(item[0] for item in found), "described": max(found, key=lambda item: item[2])[0]}
        for name, found in definitions.items() if len(found) > 1}


def nested_copy(value):
    """A copy of nested lists (and tuples, copied as lists) and dicts, the other values kept: the JSON shape of an
    entry field"""
    if isinstance(value, (list, tuple)):
        return [nested_copy(item) for item in value]
    if isinstance(value, dict):
        return {key: nested_copy(item) for key, item in value.items()}
    return value


# The fields an R entry records (see FileInfo)
R_FIELDS = ("r_defines", "r_free_names", "r_saves", "r_loads", "r_opaque_from", "r_document", "r_test_framework",
            "r_s3_registrations", "r_generics")
# The fields of a Rust entry that the glob, test-code and member rules read (see FileInfo), each recorded when it is
# not None, like the R fields
RUST_NAME_FIELDS = ("top_names", "public_imports", "test_imports")


@dataclass
class FileInfo:
    """Scan result of a single file"""
    path: str
    language: str = ""  # The language the file was parsed in (by its extension, see ProjectScanner.file_language)
    lines: int = 0
    functions: List[str] = field(default_factory=list)
    classes: List[str] = field(default_factory=list)
    imports: List[str] = field(default_factory=list)
    # Python only (None for the other languages, and for a file without one): the names of the file's from imports,
    # each as [the index of its first record in imports, the number of its records there, the module with its
    # leading dots, the names] (python_scan.PythonSymbols.from_imports). The scan caches keep them beside imports,
    # and the scan results are built from both (python_scan.recorded_imports); no files entry carries them
    from_imports: Optional[List[list]] = None
    # The line of the statement each record of imports came from, a list parallel to imports (every reader keeps it;
    # None for a file whose reader gives none, a test stand-in language, and after a parse error). The scan caches
    # keep it beside imports, and the scan results carry it as the table import_lines; no files entry carries it
    import_lines: Optional[List[int]] = None
    function_lines: Dict[str, int] = field(default_factory=dict)  # Function name -> line count, 0 means unknown
    top_level_functions: List[str] = field(default_factory=list)
    # Function name -> the number of named functions defined inside it at any depth, for the containers among the
    # functions (Python, and JS/TS measured with tree-sitter); a function not listed is a leaf
    nested_functions: Dict[str, int] = field(default_factory=dict)
    # Function name -> its own lines (its line count minus the lines its nested functions cover), for the same
    # containers
    own_function_lines: Dict[str, int] = field(default_factory=dict)
    # Function name -> the lines each of its measured definitions is judged by, in source order (a leaf's lines, a
    # container's own lines, or its lines in all when no own lines are known), for the names the file defines more
    # than once (Python, and the languages measured with tree-sitter); the scan trend counts every definition
    function_definition_lines: Dict[str, List[int]] = field(default_factory=dict)
    # Function name -> {"starts": the first line of each of those definitions, in source order, "described": the first
    # line of the one function_lines, nested_functions and own_function_lines describe}, for the same names
    function_definition_starts: Dict[str, Dict] = field(default_factory=dict)
    # The package the file declares (Java and Kotlin; empty when it declares none); None for the languages whose
    # entries record no package
    package: Optional[str] = None
    # The package-level properties the file declares (Kotlin; empty for Java); None for the languages whose entries
    # record none
    top_level_properties: Optional[List[str]] = None
    # The top-level types the file declares, in source order (Java and Kotlin: the types no other type encloses,
    # Kotlin type aliases included; C#: the qualified names, Namespace.Name, of the types no other type holds,
    # partial ones included; Swift: each as [name, access level] for every type kind but extension that no type or
    # function holds); None for the languages whose entries record none
    top_level_types: Optional[List] = None
    # The top-level types that take part in duplicate detection (Java and Kotlin, jvm_symbols.takes_part_in_duplicates:
    # no Kotlin type alias, private or internal type, no Java type that is not public, no @Deprecated type); None for
    # the languages whose entries record none; for Rust (rust_symbols.takes_part_in_duplicates) each as [name, the
    # inline modules that hold it joined by ::, its visibility class: pub when other crates can name it, crate
    # otherwise]
    exported_types: Optional[List] = None
    # The Kotlin top-level functions that take part in duplicate detection, each as [name, receiver] (the receiver of
    # an extension function as jvm_symbols.receiver_name gives it, empty for a plain function; no private or internal
    # function); empty for Java; for Rust each as [name, its inline modules, its visibility class]; None for the
    # languages whose
    # entries record none
    exported_functions: Optional[List[List[str]]] = None
    # The class Kotlin compiles the file's top-level functions and properties into (jvm_symbols.kotlin_file_facade),
    # empty when it declares none and for Java; None for the languages whose entries record none
    file_facade: Optional[str] = None
    # Whether the file is generated (Go, Java, Kotlin, Rust, PHP, C#, Swift and C++; see is_generated in
    # checkers/base.py); None for the languages whose entries record nothing about it (Python and JS/TS)
    generated: Optional[bool] = None
    # The distinct simple names a Java or Kotlin file with a wildcard import uses (jvm_symbols.referenced_names), through
    # which its wildcard imports link only to the files that declare one of them; None for every other file, and for
    # a file over the bound. For C# the upper-case names every file uses (csharp_symbols.referenced_names), through
    # which its usings link to the files that declare one of them; None for a file over the bound, whose usings
    # then link to nothing. For Swift the upper-case names every file uses outside its import directives and #if
    # lines, not after ., @ or # (swift_symbols.referenced_names), minus the types it declares
    referenced_names: Optional[List[str]] = None
    # Swift only (None for the other languages, and absent from their entries): the [qualifier, name] pairs of Q.N
    # with an upper-case N the file uses (swift_symbols.qualified_references), which the module index reads at build
    # time; None for a file over the bound (and then referenced_names is None too)
    qualified_references: Optional[List[List[str]]] = None
    # Swift only (None for the other languages, and absent from their entries): the lower-case names the file calls
    # as .name( and as name(, and the names it writes as implicit members (.fast), each sorted
    # (swift_symbols.member_references; None, and absent, above the bound), and the members it declares by name
    # (swift_symbols.declared_members: [name, access, extension, func or method] and [Enum.case, access, case])
    member_calls: Optional[List[str]] = None
    function_calls: Optional[List[str]] = None
    implicit_members: Optional[List[str]] = None
    declared_members: Optional[List[List[str]]] = None
    # Swift only (None for the other languages, and absent from their entries when empty): the types that take part
    # in duplicate detection and are declared under #if, each as [name, line, the #if stack as [[if line, branch,
    # condition], ...]]
    gated_types: Optional[List[list]] = None
    # Rust only (None for the other languages, and absent from their entries): the file's module path from its crate
    # root (rust_symbols.module_path; empty for a crate root) and its crate (the [package] name of its nearest
    # Cargo.toml, - read as _; empty without one), both set by build_project_map from the file layout and the
    # manifests on every build; the constants (const and static items at every level); the modules it declares, each
    # as [name, "file" or "inline", the #[path] value or ""] (name relative to the file's module: a::b for mod b
    # inside the inline mod a); whether it holds tests (a #[test] function or a #[cfg(test)] module)
    module: Optional[str] = None
    crate: Optional[str] = None
    constants: Optional[List[str]] = None
    modules: Optional[List[List[str]]] = None
    has_tests: Optional[bool] = None
    # Rust only: the mod name; declarations under #[cfg(...)], each as [name, the non-test predicate
    # (RustModule.cfg, empty for none), whether the declaration or an inline module that holds it is #[cfg(test)]];
    # None (and absent from the entry) when the file has none
    gated_modules: Optional[List[list]] = None
    # Rust only, each None (and absent from the entry) when the file has none: the imports with an alias, each as
    # [path, alias] (the path as in imports, use a::b as c; and extern crate x as y;); the macro_rules! definitions,
    # each as [name, whether #[macro_export] puts it at the crate root]; item_macros True when the file holds a macro
    # invocation at item level (rust_symbols.RustSymbols.has_item_macros), which may declare any name; import_scopes
    # the imports written inside inline modules, each as [its index in imports, the inline modules that hold it
    # joined by ::], whose names a use binds in that module only; extern_crates the extern crate statements at file
    # level, each as [crate (self for extern crate self as y;), the name it binds], which a crate root adds to the
    # extern prelude of its crate. C# entries record use_aliases too: the using aliases whose target is a name, each as
    # [path as in imports, alias]; and import_scopes: the usings written inside a namespace block, each as [its index
    # in imports, the enclosing namespace]
    use_aliases: Optional[List[List[str]]] = None
    extern_crates: Optional[List[List[str]]] = None
    import_scopes: Optional[List[list]] = None
    macros: Optional[List[list]] = None
    item_macros: Optional[bool] = None
    # Rust only (None for the other languages, and absent from their entries): top_names the names the file binds at
    # its top level, each once as [name, visibility as written ("" for a private one)], in source order: its free
    # functions, types, const and static items and modules (mod declarations and inline modules), never an item of
    # an inline module, an impl or trait block or a function body; recorded for every Rust file, an empty list too.
    # public_imports and test_imports the indexes in imports of the pub (pub(...)) uses and of the uses only test
    # builds compile (rust_syntax.RustImport.test), each None (and absent) when the file has none (a use tree that
    # expands past its budget and records nothing is a cut of the file: cuts below)
    top_names: Optional[List[list]] = None
    public_imports: Optional[List[int]] = None
    test_imports: Optional[List[int]] = None
    # PHP and C# only (None for the other languages, and absent from their entries): the file's namespace (the first
    # namespace it declares, empty for the global namespace). PHP entries also record constants (each namespace-level
    # const as its name, each define as its fully qualified name with a leading \\, each class constant as
    # Type::NAME, see php_symbols.php_constant_entry), exported_types and exported_functions (each as [name, namespace],
    # php_symbols.takes_part_in_duplicates) and generated (php_symbols.is_generated_php). C# entries record
    # constants (each const field as Type.Name, csharp_symbols.csharp_constant_entry), exported_types (each as [the CLR
    # name with the arity suffix of a generic type, namespace], csharp_symbols.takes_part_in_duplicates),
    # exported_functions (empty), generated (csharp_symbols.is_generated_csharp) and referenced_names
    namespace: Optional[str] = None
    # C# only (None for the other languages, and absent from the entries of the files that declare no enum): the
    # members of each enum the file declares, each as [the qualified name (namespace, then the type holding a nested
    # enum), [member names]], through which a project-wide using static of the enum links a file using a bare member
    enum_members: Optional[List[list]] = None
    # C++ only (None for the other languages, and absent from their entries): per include, in imports order, [kind
    # (local or system), line, the #if stack as [[if line, branch, condition], ...]]; the functions of
    # exported_functions declared under #if, each as [qualified name, parameter count, line, the #if stack] (absent
    # when there is none); whether the file is a header (by its extension); the stem of the header a part belongs to
    # (foo for foo-inl.h and foo.ipp, else ""); the number of test heads (TEST, TEST_CASE and the like; sections are
    # not counted); whether the file is vendored (source_walk.is_cpp_vendored_path). C++ entries also record
    # namespace (the first namespace path the file opens, "" without one, the unit name of a module unit),
    # constants (cpp_symbols.cpp_constant_entry), exported_types ([qualified name, linkage], a class template's name
    # with <its parameter count>), exported_functions ([qualified name, parameter count, linkage], an extern "C"
    # function by its unqualified name), gated_types and generated (cpp_symbols.is_generated_cpp)
    include_kinds: Optional[List[list]] = None
    gated_functions: Optional[List[list]] = None
    is_header: Optional[bool] = None
    part_of: Optional[str] = None
    test_macros: Optional[int] = None
    vendored: Optional[bool] = None
    # R only (None for the other languages, and absent from their entries when None), from r_symbols: r_defines the
    # top-level assignments, each as [name, line, value kind (function, literal, alias, value)]; r_free_names the
    # names the file uses free, each as [name, first line] (None above the bound of 4,000); r_saves each literal
    # save, saveRDS or write_rds as [kind, path or None, [names], line]; r_loads each load or readRDS as [kind, path
    # or None, line]; r_opaque_from the line from which the file's names are unknown (a load of a dynamic path,
    # attach, list2env, sys.source with envir, eval(parse())), None when none; r_document whether the file is an R
    # Markdown or Quarto document (its R chunks alone are read); r_test_framework testthat or tinytest (None for
    # neither); r_s3_registrations each literal registerS3method, .S3method or s3_register as [generic, class, line];
    # r_generics the names of the top-level generics (r_symbols.r_generic_names: a body of a single UseMethod or
    # standardGeneric call, or setGeneric), sorted
    r_defines: Optional[List[list]] = None
    r_free_names: Optional[List[list]] = None
    r_saves: Optional[List[list]] = None
    r_loads: Optional[List[list]] = None
    r_opaque_from: Optional[int] = None
    r_document: Optional[bool] = None
    r_test_framework: Optional[str] = None
    r_s3_registrations: Optional[List[list]] = None
    r_generics: Optional[List[str]] = None
    # The normalised body hash of each function with a measured range (content_hash.function_hashes), each as
    # [name, line, lines, tokens, hash] in source order with "test" as a sixth element for a function the recognizer
    # knows is a test (Rust #[test] and #[cfg(test)] modules, C++ test heads); None (and absent from the entry) when
    # there is none: no measured function, a file that takes no part (content_hash.takes_no_part), or a language
    # without ranges (every language but Python without tree-sitter). content_hashes_truncated is True (and absent
    # otherwise) when the record bound or the token budget cut the records
    content_hashes: Optional[List[list]] = None
    content_hashes_truncated: Optional[bool] = None
    # Whether the file is test code for the duplicate body check by what the file itself says
    # (content_hash.is_test_code: the path rule, and for C++ a test head or an include of a test framework), so the
    # check reads the same answer for a partner as it works out for the checked file; recorded (True or False) only
    # next to content_hashes, None (and absent from the entry) otherwise
    test_code: Optional[bool] = None
    # Every language (None, and absent from the entry, when the file has none): what the readers of the file's own
    # content read less of than it holds, each the record of a cut (result_notes.Cut) as its list (Cut.as_entry; read
    # back with cut_records), so that it survives the parallel scan's threads and the disk scan caches and a check of
    # the file names it (design K3, the record of a cut: its first way in). A parse error clears it, as every symbol
    cuts: Optional[List[list]] = None
    parse_error: Optional[str] = None
    # Python only, and only beside a parse_error or a conflict: the words of the text that could not be parsed, or that holds a
    # merge conflict (without them every import of such a file would count as possible), as numbers (unread_names);
    # None where the text was not had whole (over the cap, not readable, and the cases unread_names names) or does not decode
    # as Python itself reads it (source_decoding.Source.lenient), and for every
    # other file. Kept in the scan caches, and in no entry of the scan results: the cycle step alone asks it, of the old
    # side of a comparison (scan_cache.unread_old)
    unread_names: Optional[List[int]] = None
    # Every language: the first and the last line of the first whole conflict of an unfinished merge in a text that was parsed
    # (source_decoding.whole_conflict), and in a Python text that was decoded and could not be parsed, beside its parse_error;
    # None where there is none, and beside every other parse_error. Kept as unread_names is: in the scan caches, and in no entry
    # of the scan results
    conflict: Optional[List[int]] = None
    # What the scan has to say about a file it did parse: the tree-sitter worker process could not parse it within
    # its limits, so the regex path was used and function lengths are 0 (tree_sitter_parser.FAILURE_WARNINGS); such an
    # entry is transient (not written to the disk caches), and the scan results list it under warnings as "<path>: <warning>"
    warning: Optional[str] = None
    # parse_error is an inconclusive verdict that depends on machine load or limit settings (the exception carries transient=True, for example a trial parse timeout or exceeded memory limit):
    # this scan's result still carries parse_error, but it is not written to the persistent cache, and the next scan parses again; not included in files entries
    # It can be True with no parse_error: a limit stopped the parse of a Python file's text by its declared encoding, and
    # the text read as UTF-8 was parsed (scanner.parse_data)
    transient: bool = False
    # File status taken before reading and the content fingerprint of what was read (empty string when unreadable), used by the incremental cache to detect changes; not included in files entries
    mtime: float = 0.0
    size: int = -1
    inode: int = 0
    ctime: float = 0.0
    file_hash: str = ""

    def to_entry(self) -> Dict:
        """An entry of project_map["files"]"""
        entry = {
            "path": self.path,
            "language": self.language,
            "lines": self.lines,
            "functions": list(self.functions),
            "classes": list(self.classes),
            "top_level_functions": list(self.top_level_functions),
            "function_lines": dict(self.function_lines),
            "nested_functions": dict(self.nested_functions),
            "own_function_lines": dict(self.own_function_lines),
        }
        # Only a file that defines a name more than once records it, so the other entries keep their keys
        if self.function_definition_lines:
            entry["function_definition_lines"] = dict(self.function_definition_lines)
            entry["function_definition_starts"] = nested_copy(self.function_definition_starts)
        # The fields of the regex-recognized families: packages, types, references and members
        self._add_symbol_fields(entry)
        # The fields of modules, crates, namespaces, includes and gates
        self._add_module_fields(entry)
        for name in R_FIELDS + RUST_NAME_FIELDS:  # The R fields and these Rust fields, each when it is not None
            value = getattr(self, name)
            if value is not None:
                entry[name] = nested_copy(value)
        if self.content_hashes:
            entry["content_hashes"] = nested_copy(self.content_hashes)
        if self.content_hashes_truncated:
            entry["content_hashes_truncated"] = True
        if self.test_code is not None:
            entry["test_code"] = self.test_code
        if self.cuts:
            entry["cuts"] = nested_copy(self.cuts)
        if self.parse_error:
            entry["parse_error"] = self.parse_error
        if self.warning:
            entry["warning"] = self.warning
        return entry

    def cut_records(self) -> Tuple[Cut, ...]:
        """The records of the cuts the entry keeps (cuts), in its order"""
        return tuple(Cut.from_entry(values) for values in self.cuts or ())

    def _add_symbol_fields(self, entry: Dict) -> None:
        """Add the package, type, reference and member fields a family records to entry (part of to_entry)"""
        if self.package is not None:
            entry["package"] = self.package
        if self.top_level_properties is not None:
            entry["top_level_properties"] = list(self.top_level_properties)
        if self.top_level_types is not None:
            entry["top_level_types"] = [list(item) if isinstance(item, (list, tuple)) else item
                                        for item in self.top_level_types]
        if self.exported_types is not None:
            entry["exported_types"] = [list(item) if isinstance(item, (list, tuple)) else item
                                       for item in self.exported_types]
        if self.exported_functions is not None:
            entry["exported_functions"] = [list(item) for item in self.exported_functions]
        if self.file_facade is not None:
            entry["file_facade"] = self.file_facade
        if self.generated is not None:
            entry["generated"] = self.generated
        if self.referenced_names is not None:
            entry["referenced_names"] = list(self.referenced_names)
        if self.qualified_references is not None:
            entry["qualified_references"] = [list(item) for item in self.qualified_references]
        if self.member_calls is not None:
            entry["member_calls"] = list(self.member_calls)
        if self.function_calls is not None:
            entry["function_calls"] = list(self.function_calls)
        if self.implicit_members is not None:
            entry["implicit_members"] = list(self.implicit_members)
        if self.declared_members is not None:
            entry["declared_members"] = [list(item) for item in self.declared_members]
        if self.gated_types:
            entry["gated_types"] = nested_copy(self.gated_types)

    def _add_module_fields(self, entry: Dict) -> None:
        """Add the module, crate, namespace, include and gate fields a family records to entry (part of to_entry)"""
        if self.module is not None:
            entry["module"] = self.module
        if self.crate is not None:
            entry["crate"] = self.crate
        if self.constants is not None:
            entry["constants"] = list(self.constants)
        if self.modules is not None:
            entry["modules"] = [list(item) for item in self.modules]
        if self.has_tests is not None:
            entry["has_tests"] = self.has_tests
        if self.gated_modules:
            entry["gated_modules"] = [list(item) for item in self.gated_modules]
        if self.use_aliases:
            entry["use_aliases"] = [list(item) for item in self.use_aliases]
        if self.import_scopes:
            entry["import_scopes"] = [list(item) for item in self.import_scopes]
        if self.macros:
            entry["macros"] = [list(item) for item in self.macros]
        if self.extern_crates:
            entry["extern_crates"] = [list(item) for item in self.extern_crates]
        if self.item_macros:
            entry["item_macros"] = True
        if self.namespace is not None:
            entry["namespace"] = self.namespace
        if self.enum_members:
            entry["enum_members"] = nested_copy(self.enum_members)
        if self.include_kinds is not None:
            entry["include_kinds"] = nested_copy(self.include_kinds)
        if self.gated_functions:
            entry["gated_functions"] = nested_copy(self.gated_functions)
        if self.is_header is not None:
            entry["is_header"] = self.is_header
        if self.part_of is not None:
            entry["part_of"] = self.part_of
        if self.test_macros is not None:
            entry["test_macros"] = self.test_macros
        if self.vendored is not None:
            entry["vendored"] = self.vendored


def clear_symbols(info: FileInfo) -> None:
    """Take from a file's scan entry everything that its text gave: the one list of these fields, for a parse that failed
    (scanner.parse_data) and for a file in conflict on the old side of a comparison (scan_cache.old_side_infos). unread_names,
    parse_error and transient, which say of the reading itself, are the caller's"""
    info.functions, info.classes, info.imports = [], [], []
    info.top_level_functions, info.function_lines, info.nested_functions = [], {}, {}
    info.own_function_lines, info.function_definition_lines, info.function_definition_starts = {}, {}, {}
    info.package = info.top_level_properties = info.top_level_types = info.file_facade = None
    info.exported_types = info.exported_functions = None
    info.generated = info.referenced_names = info.qualified_references = info.gated_types = None
    info.member_calls = info.function_calls = info.implicit_members = info.declared_members = None
    info.module = info.crate = info.constants = info.modules = info.has_tests = None
    info.gated_modules = info.use_aliases = info.import_scopes = info.macros = info.item_macros = None
    info.namespace = info.from_imports = info.import_lines = None
    info.enum_members = None
    info.extern_crates = None
    info.include_kinds = info.gated_functions = info.is_header = info.part_of = None
    info.test_macros = info.vendored = None
    info.content_hashes = info.content_hashes_truncated = info.test_code = None
    info.cuts = info.conflict = None
    for name in R_FIELDS + RUST_NAME_FIELDS:
        setattr(info, name, None)
