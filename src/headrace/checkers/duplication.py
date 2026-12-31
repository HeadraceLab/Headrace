import bisect
from typing import Callable, Dict, FrozenSet, List, Optional, Set, Tuple
from .base import (Unmeasured, ruled,  # a note of functions the caps left out (rework B3-9)
    Violation,
    is_declaration_file,
    is_test_path,
    js_function_names,
    normalize_rel_path,
    parse_python,
)
from ..language_checks import CELLS
from ..language_table import AST, OWN, ROWS as LANGUAGE_ROWS, read_by_ast
from ..visible import count_noun, verb_for
from ..languages import language_family
from ..result_notes import Cut, cut
from ..subprojects import SUBPROJECT_FAMILIES, subproject_of
from .duplication_keys import (  # noqa: F401  (re-exported: moved to duplication_keys)
    _absent_on, _and_terms, _APPLE_PLATFORMS, _atom, _conditions_exclusive, _cpp_entry_records, _cpp_function_key,
    _cpp_type_key, _cpp_unqualified, _csharp_key, _negated_os, _normalized, _or_terms, _php_key, _RustCrates,
    _swift_entry_types, _SWIFT_FILE_SCOPED, swift_gates_exclusive, _SWIFT_VISIBLE, _unwrapped)
from .duplication_content import (  # noqa: F401  (re-exported: moved to duplication_content)
    _CONTENT_HASH, _content_short_name, declared_functions, _declared_with_tests, _valid_content_record)
from .duplication_content import _DuplicationContent
from .duplication_families import _DuplicationFamilies
from .duplication_tables import _DuplicationTables

# The check of the table of checks whose cell names the reader of the family's duplicate names (language_checks)
NAME_CHECK = "duplicate names"
# The duplicate body check (duplication.content, CONFIG section 5): its violation type is duplicate_content, which is
# its rule id (written as a literal where the violation is made, so explain_violation is guaranteed an entry)
CONTENT_SUGGESTION = ("extract the shared body into one function and call it from each place, or add the name to "
                      "duplication.content.ignore when the copies are intended")
# The language label of the skipped notes, by language (core.FUNCTION_LENGTH_LABELS is this table without Python): JS
# and TS share one label, and Java and Kotlin, one family, have one label each, so each file names its own language
LANGUAGE_LABELS = {row.name: row.label for row in LANGUAGE_ROWS}
# The skipped notes of a file whose functions take no part for the bounds of content_hash.function_hashes (its
# HashResult.skipped), with the file's LANGUAGE_LABELS label
CONTENT_SKIPS = {
    "nesting": "duplicate bodies for {label} (functions nested deeper than 4 levels take no part)",
    "budget": ("duplicate bodies for {label} (the file exceeds the token budget of 2,000,000; later functions take "
               "no part)"),
}


class DuplicationChecker(_DuplicationContent, _DuplicationFamilies, _DuplicationTables):
    """Duplicate code checker

    Semantics: top-level functions of the same name appearing in different files. Only top-level functions are compared:
    for Python, the functions defined at module level, including definitions inside module-level if/elif/else,
    try/except/else/finally, with, for/while and match (the checked file and files[].top_level_functions in the scan
    results use the same walk, scanner.module_level_function_nodes; when the old format lacks top_level_functions,
    files[].functions is used instead); methods and nested functions (such as the wrapper inside a decorator) do not take
    part; private names (starting with an underscore), dunders, test_* functions, names matching an ignore pattern
    (fnmatch, case-sensitive; such a name is neither a source of duplicates nor reported) and test files are skipped;
    comparisons are made only between files of the same language family (Python, JS/TS, or Go): the language each
    file's extension names decides (the same rule as files[].language in the scan results), and a file of any other
    language, or of no known language, is never a source of duplicates.
    For Go, only exported package-level functions take part (go_symbols.go_functions without a receiver, the same
    recognizer as files[].top_level_functions in the scan results): methods are not package-level functions
    (String, Error and Close on many types are ordinary Go), and an unexported name (lower-case first letter) is
    private to its package, as a Python name with a leading underscore is private to its module (so main and init
    never take part); New and Default (GO_COMMON_FUNCTION_NAMES) are skipped while skip_common_names is on. Only files in
    different directories are compared: the files of one directory are one package, and a name declared in two of
    them is a build-constraint variant (open_linux.go and open_darwin.go, or files with //go:build tags), of which
    Go compiles one at a time.
    For Java and Kotlin (the jvm family) two kinds of name take part: the top-level types a file declares (classes,
    interfaces, enums, records, annotation types and Kotlin objects that no other type encloses), reported as "class
    name '...'", and Kotlin top-level (package-level) functions (Java has none), reported as "function name '...'";
    each kind is compared with its own kind only. As Python leaves out _private names and Go unexported ones, only
    what other packages can see takes part (jvm_symbols.takes_part_in_duplicates, the rule of files[].exported_types
    and files[].exported_functions in the scan results): no Kotlin private or internal declaration, no Java type that
    is not public, no Kotlin type alias (it re-exports a type), and no type marked @Deprecated (usually the forwarding
    class a moved type left behind). A Kotlin extension function is compared with the extension functions on the same
    receiver (jvm_symbols.receiver_name) and with plain top-level functions of its name: calls resolve by receiver, so
    toDomain on UserEntity and on UserDto cannot clash. Entries without these fields (an earlier format) are read
    through top_level_types and top_level_functions. Nested types, methods and member functions take no part. Files are
    compared by the package they declare (files[].package), not by their directory, since Kotlin files need not sit in
    their package's directory: only files of other packages are reported (one package cannot declare a type twice,
    and two top-level functions of one name in it are overloads); files without a package declaration share the
    default package. Generated files (files[].generated, jvm_symbols.is_generated_jvm) take no part either way, nor do
    test files. While skip_common_names is on, the type names nearly every project declares somewhere
    (JVM_COMMON_TYPE_NAMES) and the Kotlin entry point main (JVM_COMMON_FUNCTION_NAMES) are skipped.
    For Rust two kinds of name take part, each compared with its own kind: the public free functions, reported as
    "function name '...'", and the public types (struct, enum, trait, union and type aliases), reported as "class name
    '...'". Public means pub, pub(crate) or pub(super) at module level (inline modules included), by the rule of
    files[].exported_functions and files[].exported_types (rust_symbols.takes_part_in_duplicates): no method, no
    function inside a function, no associated type, no private, pub(self) or pub(in path) item, no #[test] function
    and nothing inside a #[cfg(test)] module. Files are compared by their module and crate (files[].module and
    files[].crate; for a file the scan results do not hold, its place in the file layout, see
    rust_symbols.rust_locations), not by their directory: two files of one directory are two modules, and the
    library crates of one workspace (or of one package outside any workspace) are compared with each other, since a
    name in two crates is as ambiguous for a user of both; a binary-only package (no library) is compared within
    itself, and separate workspaces of one repository are not compared (see _RustCrates). Two files whose module paths
    part at sibling modules that #[cfg(...)] attributes with mutually exclusive predicates gate (sys/unix.rs under
    #[cfg(unix)] and sys/windows.rs under #[cfg(windows)]: two different values of one platform key, or X and not(X); see
    rust_symbols.cfg_mutually_exclusive) are not compared, since rustc compiles one of them; items
    under #[cfg(doctest)] and items inside an inline module that is not pub, pub(crate) or pub(super) take no part,
    and neither does a file that a mod declaration whose cfg requires test (its own or an ancestor's) puts in the
    tests only.
    Generated files (files[].generated) and test files take no part either way. While skip_common_names is on,
    the type names of RUST_COMMON_TYPE_NAMES and the function names of RUST_COMMON_FUNCTION_NAMES are skipped.
    For PHP two kinds of name take part, each compared with its own kind: the free functions (function name( outside
    every class-like type and function, inside if blocks too), reported as "function name '...'", and the class-like
    types (class, interface, trait, enum), reported as "class name '...'", by the rule of files[].exported_functions
    and files[].exported_types (php_symbols.takes_part_in_duplicates): no method, no method of an anonymous class
    and no anonymous class, no function inside a function or a closure, no function an if (!function_exists(...))
    guards (the helper idiom), nothing of a test file: a file the path names a test file, or a file in the
    autoload-dev paths of its Composer packages (php_packages.PhpPackageIndex.in_test_directories, the rule of the
    test-file check), the checked file included. Names are compared by their fully qualified name (the
    namespace each item is declared in plus its name; files[].exported_functions and files[].exported_types record
    [name, namespace]), without regard to case, as PHP resolves them: two free functions or two types of one fully
    qualified name clash when both are loaded, while App\\Models\\User and App\\Http\\Resources\\User are never
    compared. Every PHP file of the scan results is compared with every other, the nested Composer packages of one
    repository included (one autoloader at runtime). Generated files (files[].generated, php_symbols.is_generated_php)
    take no part either way. PHP_COMMON_TYPE_NAMES and PHP_COMMON_FUNCTION_NAMES are empty, since the namespace
    already tells the common names apart, so skip_common_names changes nothing for PHP; duplication.ignore applies
    to the names (without their namespace) on both sides, without regard to case as the names are compared: a
    matching name is neither a source of duplicates nor reported.
    For C# only types take part (C# has no free functions; extension methods are not compared), reported as "class
    name '...'" with the CLR name (Result`1 for a generic type with one type parameter), by the rule of
    files[].exported_types (csharp_symbols.takes_part_in_duplicates; each item [name, namespace, public or
    internal]): no nested type, no part of a partial type (every part of one type), no file-local type, nothing of a
    generated file (files[].generated, csharp_symbols.is_generated_csharp) and nothing of test code, either way:
    a file the C# path rule names a test file, or a file of a test project (the one test predicate of the resolver,
    duplicate detection and the test-file check, csharp_projects.CsharpProjectIndex.is_test over the scan results'
    csharp_projects). Types are compared by their fully qualified name and generic arity (namespace, name and the
    number of type parameters: Result and Result<T> are two types), case-sensitively as C# compares names, and only
    between files that compile together: two files of one project (a compile error; never two files under the folders
    of two different platforms, Platforms/<Android|iOS|MacCatalyst|Windows|Tizen>/, which compile for different
    targets), or files of two projects of
    which one references the other, directly or transitively, when the declaration in the referenced project is
    public (the compiler takes the referencing project's own and warns CS0436); internal types never clash across
    projects, and projects that do not reference each other are never compared. The project index decides
    (CsharpProjectIndex.project_of, compile_together for a pair of files of two projects, visible for which of the
    two the other references); without a project model in the scan results every file belongs to one implicit
    project. CSHARP_COMMON_TYPE_NAMES is empty, since the namespace tells the common names apart;
    duplication.ignore applies to the type names (without their arity) on both sides, case-sensitively: a matching
    name is neither a source of duplicates nor reported.
    For Swift only types take part, reported as "class name '...'": class, struct, enum, actor, protocol and
    typealias declared at file level, by the rule of files[].exported_types (swift_symbols.takes_part_in_duplicates;
    each item [name, access]): no extension (its name is the extended type, which many files extend), no nested type,
    no free function, method, overload or extension member, nothing of a generated file (files[].generated,
    swift_symbols.is_generated_swift) and nothing of test code, either way: a file the Swift path rule names test code,
    or a file of a test module (swift_packages.SwiftModuleIndex.is_test over the module model of the scan results,
    swift_packages.project_swift_packages). A private or fileprivate type is file-scoped and never takes part.
    Types are compared by name, case-sensitively. Within one module (the same module key, or
    SwiftModuleIndex.compile_together) the same name in two files is a duplicate, reported in both files; across
    modules only when the checked file's module sees the other's (SwiftModuleIndex.sees, which follows the
    dependencies transitively and the re-exports) and the declaration in the other file is open or public, or package
    when both files are targets of one manifest (SwiftModuleIndex.same_package; an app below a package is none, B-2):
    internal types never clash across modules, a module that does not see the other is never compared with it, and
    a file of an implicit module (an app folder, a package's loose files), whose visibility is an approximation
    (B-9), is compared across modules only with the modules it imports. Two declarations whose #if stacks are
    exclusive (swift_gates_exclusive: compiled for different platforms) are not compared; the stacks of the other
    files' declarations come from files[].gated_types. A group of k files declaring one name costs k visibility tests
    per checked file. Without a module model every file belongs to one implicit module. SWIFT_COMMON_TYPE_NAMES is
    empty; duplication.ignore applies to the type names on both sides, case-sensitively.
    For C++ types and functions take part, by the rule of files[].exported_types ([key, linkage]) and
    exported_functions ([key, parameter count, linkage]) (cpp_symbols.takes_part_in_duplicates): types by qualified
    name, case-sensitively, a class template with its parameter count (ns::Box<2>), aliases and concepts by their key
    without comparing the aliased text; free functions and out-of-line methods with a body and linkage external or C
    by qualified name and parameter count (an extern "C" function by its unqualified name), so overloads with
    different counts are no duplicates. Declarations, in-class definitions, inline, constexpr, template and static
    functions, an anonymous namespace, nested types, specializations, entry points (main, wmain, WinMain, wWinMain,
    DllMain), generated files, test code (the path rule, and the content rule: a test head or an include of a test
    framework), vendored files, parts and files below a sample, example or benchmark directory take no part. The same
    key in two files is a duplicate, reported in both with the unqualified name, unless the two #if stacks are
    exclusive (cpp_symbols.cpp_gates_exclusive); the stacks of the other files come from gated_types and
    gated_functions. A group of k files of one key costs k exclusivity tests per checked file. No common names are
    skipped; duplication.ignore applies to the unqualified names on both sides, case-sensitively.
    Type declaration and stub files (.d.ts, .d.mts, .d.cts, .pyi; see is_declaration_file) hold only declarations and no
    implementation, so they neither serve as a source of duplicates nor are checked for duplicates.
    The name -> set of files index comes from project_map["files"], so the result is symmetric.

    The duplicate body check (duplication.content, check_content; design 2026-11-06) compares code, not names: the
    normalised body hash of each function with a measured range (content_hash.function_hashes: comments and docstrings
    out, one-line literals as placeholders, local names renumbered) against files[].content_hashes of the scan results
    and the other functions of the checked file, within the language family. It runs whatever duplication.enabled
    says when content.enabled is set (content.enabled defaults to duplication.enabled), reports at content.severity
    (info by default, which carries no points, core.violation_points), one finding per function with a partner, at most
    content.max_findings per file. Files that content_hash.takes_no_part names (generated, vendored C++, declaration
    files, examples and the like) take part neither way; test files and the functions the recognizer marks as tests
    take part only with content.include_tests, and then only with each other; two functions of one short name in one
    file never pair (overloads, dispatch tables); a function below content.min_lines or content.min_tokens, or whose
    recorded or short name matches content.ignore, takes no part either way.
    """

    DEFAULT_CONFIG = {"enabled": True, "severity": "warning", "skip_common_names": True}
    COMMON_FUNCTION_NAMES = {"main", "setUp", "tearDown", "setUpClass", "tearDownClass", "setUpModule", "tearDownModule", "run_all_tests", "setup", "teardown", "get_name", "get_schema", "execute", "get_tool_name", "get_tool_schema", "execute_tool"}
    # Exported names nearly every Go package defines (New is the Go convention for a package's constructor, Default
    # for the one that returns the default instance or configuration); main and
    # init are unexported and take no part in any case
    GO_COMMON_FUNCTION_NAMES = {"New", "Default"}
    # Top-level type names nearly every JVM project declares in some package, and the Kotlin entry point
    JVM_COMMON_TYPE_NAMES = {"Main", "Application", "App", "Config", "Constants", "Utils", "Util", "Helper", "Helpers",
                             "Module", "Factory", "Builder", "Result", "Request", "Response", "Model", "Dto", "Entity",
                             "Package"}
    JVM_COMMON_FUNCTION_NAMES = {"main"}
    # Public type and function names nearly every Rust crate declares in some module
    RUST_COMMON_TYPE_NAMES = {"Error", "Config", "Builder", "Options", "Args", "Cli", "Result"}
    RUST_COMMON_FUNCTION_NAMES = {"new", "default", "main", "run", "build"}
    # PHP: none, since names are compared with their namespace (see the class docstring)
    PHP_COMMON_TYPE_NAMES: Set[str] = set()
    PHP_COMMON_FUNCTION_NAMES: Set[str] = set()
    # C#: none, since types are compared with their namespace (see the class docstring)
    CSHARP_COMMON_TYPE_NAMES: Set[str] = set()
    # Swift: none, since types are compared within a module and the modules it sees (see the class docstring)
    SWIFT_COMMON_TYPE_NAMES: Set[str] = set()
    MAX_LISTED_FILES = 3
    # duplication.content, the duplicate body check (CONFIG section 5): its defaults; content.enabled defaults to
    # duplication.enabled (design D12)
    CONTENT_DEFAULTS = {"severity": "info", "min_lines": 8, "min_tokens": 40, "max_findings": 10,
                        "include_tests": False, "ignore": []}

    def __init__(self, language: str = "python", config: Dict = None, project_root=None):
        self.language = language
        # The project root, from which the module and crate of a Rust file the scan results do not hold are worked out
        self.project_root = project_root
        self.config = {**self.DEFAULT_CONFIG, **(config or {})}
        self.enabled = self.config.get("enabled", True)
        self.severity = self.config.get("severity", "warning")
        self.skip_common_names = bool(self.config.get("skip_common_names", True))
        self.ignore = self._ignore_patterns(self.config.get("ignore"))
        self.content = self._content_config(self.config.get("content"), self.enabled)
        # The body index of the scan results: (the files list, its length, {(hash, test): (partners, their paths)})
        self._content_cache = None
        # Beside it: test -> [(path, the record of a cut that leaves its bodies short)] of the files it holds
        self._content_cuts: Dict[bool, List[Tuple[str, Cut]]] = {}
        # (path, code, whether the code is test code) of the last checked file read by the content rule of test code:
        # a file of a family whose row says test_code_by_content (C++ today), read by the family's own readers
        # (_DuplicationContent._test_code)
        self._content_test_memo = None
        self._index_cache = None
        # exempt_from(path, check): whether the rules exempt a file from a check (duplication, duplicate_content), set
        # by the core checker (W19, ruling D5: such a file is no partner of another); None: no file is exempt
        self.exempt_from: Optional[Callable[[str, str], bool]] = None
        # The scan results of the last check, which _report reads the sub-projects from
        self._shown_map: Optional[Dict] = None
        self._rust_crate_local: Set[Tuple[str, str, str]] = set()
        self._rust_scopes: Dict[Tuple[str, str, str], Set[Tuple[str, ...]]] = {}
        # Java and Kotlin: top-level function name -> [(file, receiver)] (set with the tables, see _tables)
        self._jvm_functions: Dict[str, List[Tuple[str, str]]] = {}
        # Rust: (the files list, its length, the _RustCrates of the scan results)
        self._rust_cache = None
        # PHP: (the files list, its length, the PhpPackageIndex of the scan results)
        self._php_cache = None
        # C#: (the project model of the scan results, its CsharpProjectIndex)
        self._csharp_cache = None
        # C#: the (fully qualified key, path) of the exported types that are public (set with the tables)
        self._csharp_public: Set[Tuple[str, str]] = set()
        # Swift: (the model, its SwiftModuleIndex), and the files list the model was worked out for when the scan
        # results carry none
        self._swift_cache = None
        # Swift: (name, path) -> (the access levels of the file's declarations of that name, their #if stacks), for
        # the exported types (set with the tables)
        self._swift_types: Dict[Tuple[str, str], Tuple[FrozenSet[str], Tuple]] = {}
        # C++: (key, path) -> the #if stacks of the file's exported records of that key (() for one without), for the
        # exported types and functions (set with the tables)
        self._cpp_gates: Dict[Tuple[str, str], Tuple] = {}

    def check(self, code: str, project_map: Dict, current_file: str = "", tree=None) -> List[Violation]:
        if not self.enabled:
            return []
        current = normalize_rel_path(current_file)
        if current and (is_test_path(current) or is_declaration_file(current)):
            return []
        # The scan results the messages name the other files' sub-projects from (subproject_suffix)
        self._shown_map = project_map
        # The family whose reader reads the file for duplicate names is the table's (language_checks, the cell's
        # reader; none for a value outside the table or where the check does not run), and its check is the method
        # named after it: _check_<family> (the JVM, Rust, PHP, C#, Swift, C++ and R checks of duplication_families;
        # Python's, JS/TS's and Go's below). Every family the check runs for has one
        # (tests/test_duplicate_names_ask_the_table.py), so a missing one is an error, not a file without findings.
        # A cell of Python's ast engine hands its check the syntax tree the caller parsed
        cell = CELLS.get((self.language, NAME_CHECK)) if isinstance(self.language, str) else None
        if cell is None or not cell.reader:
            return []
        family_check = getattr(self, f"_check_{cell.reader}")
        if cell.engine == AST:
            return family_check(code, project_map or {}, current, tree)
        return family_check(code, project_map or {}, current)

    def _check_python(self, code: str, project_map: Dict, current: str, tree=None) -> List[Violation]:
        """Python: the module-level functions of the checked file (_python_top_level over tree, parsed here when None;
        code that does not parse gives its parse error) against the shared function table"""
        if tree is None:
            tree, error = parse_python(code, current)
            if error is not None:
                return [error]
        return self._check_function_names(self._python_top_level(tree), project_map, current)

    def _check_js(self, code: str, project_map: Dict, current: str) -> List[Violation]:
        """JavaScript and TypeScript: the top-level functions of the checked file (js_function_names) against the
        shared function table"""
        return self._check_function_names(js_function_names(code), project_map, current)

    def _check_go(self, code: str, project_map: Dict, current: str) -> List[Violation]:
        """Go: the package-level functions of the checked file (go_symbols.go_functions without a receiver) against the
        shared function table"""
        from ..go_symbols import go_functions
        return self._check_function_names(
            [(function.name, function.line) for function in go_functions(code) if function.receiver is None],
            project_map, current)

    def _check_function_names(self, defs: List[Tuple[str, int]], project_map: Dict, current: str) -> List[Violation]:
        """The findings of the function names defs [(name, line)] of the checked file against the shared function
        table of its family (_index: Python, JS/TS and Go), by the shared name rules (_skip_name, _other_files)"""
        return self._report(defs, self._index(project_map), current, "function", self._skip_name, self._other_files)

    # ---------- The duplicate body check (duplication.content) ----------

    def content_applies(self, code: str, project_map: Dict, current_file: str, generated: bool = False) -> bool:
        """Whether the duplicate body check runs for the checked file: content.enabled, a file that
        content_hash.takes_no_part does not name, and, unless content.include_tests, no test file (_is_test_file)"""
        from ..content_hash import takes_no_part
        if not self.content["enabled"] or not LANGUAGE_LABELS.get(self.language):
            return False
        current = normalize_rel_path(current_file)
        if takes_no_part(current, generated, self._vendored(current)):
            return False
        return self.content["include_tests"] or not self._is_test_file(project_map or {}, current, code=code)

    def check_content(self, code: str, project_map: Dict, current_file: str = "", tree=None,
                      ranges: Optional[List[Tuple[str, int, int]]] = None, generated: bool = False,
                      tests: Optional[FrozenSet[Tuple[str, int]]] = None,
                      skipped: Optional[List[str]] = None) -> List[Violation]:
        """The duplicate body findings of the checked file (see the class docstring): ranges are (name, line, lines)
        of its functions with a measured range and tests the (name, line) of those the recognizer marks as tests
        (both worked out here when None: Python from tree, parsed when None, through content_hash.python_ranges, the
        other languages through measured_function_report); a skipped note (CONTENT_SKIPS) is added to skipped when
        the nesting cap or the token budget left functions out"""
        if not self.content_applies(code, project_map, current_file, generated):
            return []
        current = normalize_rel_path(current_file)
        project_map = project_map or {}
        result = self._content_records(code, current, tree, ranges, tests)
        if result is None:
            return []
        if result.skipped and skipped is not None:
            skipped.append(Unmeasured(CONTENT_SKIPS[result.skipped].format(label=LANGUAGE_LABELS[self.language])))
        own, mine = self._own_records(code, project_map, current, result)
        index = self._content_index(project_map)
        # A file compared here whose bodies were hashed from text its reader could not read: this file's answer can
        # differ for it, so the result names its cut
        partners = [item for test in sorted({key[1] for key, _ in mine}) for item in self._content_cuts.get(test, ())]
        for path, record in partners:
            if path != current:
                cut(record)
        found: List[Violation] = []
        heads: Dict[Tuple[str, bool], Tuple[List, Dict[str, int]]] = {}
        for key, record in mine:
            name, line, lines = record[0], record[1], record[2]
            short = _content_short_name(name)
            head, counts = heads[key] = heads.get(key) or _own_head(own[key], self.MAX_LISTED_FILES)
            entries, paths = index.get(key, ((), ()))
            start, end = bisect.bisect_left(paths, current), bisect.bisect_right(paths, current)
            total = len(entries) - (end - start) + len(own[key]) - counts[short]
            if total <= 0:
                continue
            mates = [item for item in head if _content_short_name(item[1]) != short][:self.MAX_LISTED_FILES]
            listed = (list(entries[:min(start, self.MAX_LISTED_FILES)]) + mates
                      + list(entries[end:end + self.MAX_LISTED_FILES]))[:self.MAX_LISTED_FILES]
            text = ", ".join(f"'{other}' in {path}:{other_line}" + subproject_suffix(path, current, self.language,
                                                                                       project_map)
                             for path, other, other_line in listed)
            if total > self.MAX_LISTED_FILES:
                text += f" and others ({total} in all)"
            found.append(ruled(Violation(
                type="duplicate_content", severity=self.content["severity"], line=line, file=current,
                message=f"function '{name}' (lines {line}-{line + lines - 1}, {lines} lines) has the same body as {text}",
                suggestion=CONTENT_SUGGESTION), "duplication.content.enabled"))
        cap = self.content["max_findings"]
        if len(found) > cap:
            more = len(found) - cap
            found = found[:cap]
            found[-1].message += more_same_body(more)
        return found

    def _own_records(self, code: str, project_map: Dict, current: str, result):
        """The records of the checked file that take part, by (hash, test) key, and each with its key (part of
        check_content)"""
        include_tests = self.content["include_tests"]
        test_file = self._is_test_file(project_map, current, code=code)
        own: Dict[Tuple[str, bool], List[Tuple[str, str, int]]] = {}
        mine: List[Tuple[Tuple[str, bool], list]] = []
        for record in result.records:
            test = test_file or len(record) == 6
            if (test and not include_tests) or not self._content_takes_part(record[0], record[2], record[3]):
                continue
            key = (record[4], test)
            own.setdefault(key, []).append((current, record[0], record[1]))
            mine.append((key, record))
        return own, mine

    def _content_records(self, code: str, current: str, tree, ranges, tests):
        """The HashResult of the checked file's functions (content_hash.function_hashes, with the bounds of the scan),
        or None when a Python file does not parse"""
        from ..content_hash import function_hashes, python_ranges
        docstrings: List[Tuple[int, int, int, int]] = []
        if read_by_ast(self.language):
            if tree is None:
                tree, error = parse_python(code, current)
                if error is not None:
                    return None
            found, docstrings = python_ranges(tree)
            ranges = found if ranges is None else ranges
        elif ranges is None:
            measured, _, _, measured_tests = measured_function_report(current, code, self.language)
            ranges = [(name, line, lines) for name, line, lines, *_ in measured]
            tests = measured_tests if tests is None else tests
        if self.language == "r" and ranges:  # a generic that only dispatches takes no part (Addendum 10 (6))
            from ..r_symbols import r_dispatchers, r_symbols
            dispatchers = r_dispatchers(code, r_symbols(code, current or None), current or None)
            ranges = [item for item in ranges if (item[0], item[1]) not in dispatchers]
        return function_hashes(code, self.language, ranges, docstrings, frozenset(tests or ()),
                               min_lines=self.content["min_lines"], min_tokens=self.content["min_tokens"],
                               path=current)

    def _report(self, defs: List[Tuple[str, int]], index: Dict[str, Set[str]], current: str, kind: str, skip,
                other_files) -> List[Violation]:
        """One violation for each name of defs [(name, line)] (the first line of a name) that other files declare:
        kind is function or class, skip(name) leaves a name out, other_files(files, current) gives the files a name of
        the checked file is reported against"""
        violations = []
        reported = set()
        for name, line in defs:
            if name in reported or skip(name):
                continue
            others = sorted(other for other in other_files(index.get(name, set()), current)
                            if self.exempt_from is None or not self.exempt_from(other, "duplication"))
            if not others:
                continue
            reported.add(name)
            listed = ", ".join(other + subproject_suffix(other, current, self.language, self._shown_map)
                               for other in others[:self.MAX_LISTED_FILES])
            if len(others) > self.MAX_LISTED_FILES:
                listed += f" and others ({len(others)} files in all)"
            violations.append(ruled(Violation(type="duplication", severity=self.severity, line=line, file=current,
                                              message=f"{kind} name '{name}' is already defined in other files: "
                                                      f"{listed}",
                                              suggestion=f"consider renaming it or reusing the existing {kind}"),
                                    "duplication.enabled"))
        return violations


def more_same_body(more: int) -> str:
    """The tail of the last finding listed when a file has more than max_findings: " (2 more functions of this file
    have the same body as others)" (class K: counted through count_noun)"""
    return f" ({count_noun(more, 'more function', plural='more functions')} of this file {verb_for(more, 'has')} the same body as others)"


def subproject_suffix(other: str, current: str, language: str, project_map: Optional[Dict]) -> str:
    """What a duplicate message writes after the other file in a project of several languages (the scan's
    project_languages): " (sub-project <root>)" when it belongs to another sub-project of the family than the checked
    file (subprojects.subproject_of; design section 7.2), nothing otherwise (one sub-project, a loose file, a family
    without sub-projects); a project of one language keeps today's messages"""
    family = language_family(language)
    if family not in SUBPROJECT_FAMILIES or len((project_map or {}).get("project_languages") or ()) < 2:
        return ""
    theirs = subproject_of(other, family, project_map)
    if theirs is None or theirs == subproject_of(current, family, project_map):
        return ""
    return f" (sub-project {theirs})"


def _own_head(members: List[Tuple[str, str, int]], listed: int
              ) -> Tuple[List[Tuple[str, str, int]], Dict[str, int]]:
    """The leading functions of the checked file's group of one body (members in source order) that hold the first
    `listed` partners of every member, and the number of members of each short name: the head keeps at most `listed`
    functions of each short name (a function left out has `listed` earlier ones of its name, which come first as
    partners of every other name) and ends at 2 * listed of them, which hold `listed` of another name than any one
    (two functions of one short name never pair), so a group of k costs O(k) even when one short name fills it"""
    counts: Dict[str, int] = {}
    head: List[Tuple[str, str, int]] = []
    for member in members:
        short = _content_short_name(member[1])
        counts[short] = counts.get(short, 0) + 1
        if counts[short] <= listed and len(head) < 2 * listed:
            head.append(member)
    return head, counts


def measured_function_report(rel: str, code: str, language: str, nesting: bool = False
                             ) -> Tuple[List[Tuple], Optional[str], int, FrozenSet[Tuple[str, int]]]:
    """JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++ or R functions with a measured length [(name, line, lines,
    nested functions, own lines)], with nesting the nesting depth after them (R from Headrace's own reader, r_symbols.measured_r_functions, with no reason and no
    tests), why tree-sitter could not measure them (None when it could, or when the rules
    recognize no function, so there is nothing to measure), the number of declared functions tree-sitter could not
    read (reason UNREADABLE; see tree_sitter_parser.declared_function_report), and the (name, line) of the tests among
    the declared functions (_declared_with_tests). The function length check and the duplicate body check share
    this one measurement; the scan measures the same declarations (scanner.ProjectScanner._measure)"""
    cell = CELLS.get((language, "function length"))  # a name outside the table: tree-sitter's measurement, as before
    if cell is not None and cell.engine == OWN:  # the table's engine: R's own reader (decision 6), no tree-sitter, so
        from ..r_symbols import measured_r_functions  # never a reason
        return measured_r_functions(code, rel, nesting), None, 0, frozenset()
    from .. import tree_sitter_parser
    declared, tests, names = _declared_with_tests(code, language)
    details, reason, unread = tree_sitter_parser.declared_function_report(rel, code, declared, nesting=nesting)
    return ([(names.get((name, line), name), line) + details[(name, line)] for name, line in declared
             if (name, line) in details], reason, unread, frozenset(tests))

