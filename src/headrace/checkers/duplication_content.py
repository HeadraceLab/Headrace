"""The duplicate body check of the duplicate checker (a mixin of DuplicationChecker): which functions take part, the
test code a file holds, the index of the recorded body hashes, and the functions a file declares with their test
flags."""
import re
from typing import Dict, List, Optional, Tuple

from ..language_table import OWN, ROW, family_row_of_language_or_family
from ..languages import language_family
from ..result_notes import Cut
from .base import language_for_path, name_matches, normalize_rel_path


# A body hash: 32 lower-case hex digits (blake2b, 16 bytes)
_CONTENT_HASH = re.compile(r"[0-9a-f]{32}")


def _content_short_name(name: str) -> str:
    """The short name of a recorded function name: after the last :: or . (draw for app::Widget::draw, Name for
    Suite.Name, ~Widget for Widget::~Widget)"""
    return name.rsplit("::", 1)[-1].rsplit(".", 1)[-1]


def _valid_content_record(record) -> bool:
    """Whether a record of files[].content_hashes has the form the scan writes: [name, line, lines, tokens, hash]
    typed str, int, int, int, str with a 32-hex hash, and "test" as an optional sixth item; anything else is skipped"""
    if not isinstance(record, (list, tuple)) or len(record) not in (5, 6):
        return False
    name, line, lines, tokens, digest = record[:5]
    if not isinstance(name, str) or not isinstance(digest, str) or not _CONTENT_HASH.fullmatch(digest):
        return False
    if any(not isinstance(value, int) or isinstance(value, bool) for value in (line, lines, tokens)):
        return False
    return len(record) == 5 or record[5] == "test"


def _declared_with_tests(code: str, language: str, path: Optional[str] = None
                         ) -> Tuple[List[Tuple[str, int]], List[Tuple[str, int]], Dict[Tuple[str, int], str]]:
    """The functions [(name, line)] the regex rules of a file recognize (declared_functions), the (name, line) of
    those the recognizer knows are tests (Rust #[test] functions and the functions of #[cfg(test)] modules; C++ test
    heads, under the recognizer's name), and the name each C++ (key, line) is recorded under when the two differ (a
    C++ test is matched by (macro, line) and reported as Suite.Name, R38).

    The table of languages says who has a recognizer: a family whose languages are read by Headrace's own reader (the
    language rows' reader) has its _declared_<family> below, given the language as it came (the JVM recognizer reads
    Java and Kotlin apart) and the path; the family row is language_table.family_row_of_language_or_family's (the row
    of a language's family, or of a family's name), so a family's name given as the language takes the family's
    recognizer. Python (read by Python's ast) and a value outside the table recognize none"""
    row = family_row_of_language_or_family(language)
    if row is None or not all(ROW[name].reader == OWN for name in row.languages):
        return [], [], {}
    return globals()[f"_declared_{row.name}"](code, language, path)


def _declared_go(code: str, language: str, path: Optional[str] = None):
    """Go's functions and methods (go_symbols.go_functions)"""
    from ..go_symbols import go_functions
    return [(function.name, function.line) for function in go_functions(code)], [], {}


def _declared_jvm(code: str, language: str, path: Optional[str] = None):
    """Java's or Kotlin's functions, by the language given (jvm_symbols.jvm_functions)"""
    from ..jvm_symbols import jvm_functions
    return [(function.name, function.line) for function in jvm_functions(code, language)], [], {}


def _declared_rust(code: str, language: str, path: Optional[str] = None):
    """Rust's functions of every level, and as tests the #[test] functions and those of #[cfg(test)] modules"""
    from ..rust_symbols import rust_symbols
    functions = rust_symbols(code).functions
    return ([(function.name, function.line) for function in functions],
            [(function.name, function.line) for function in functions if function.test or function.in_test_module],
            {})


def _declared_php(code: str, language: str, path: Optional[str] = None):
    """PHP's named functions with a body"""
    from ..php_symbols import php_symbols
    return ([(function.name, function.line) for function in php_symbols(code).functions if function.has_body],
            [], {})


def _declared_csharp(code: str, language: str, path: Optional[str] = None):
    """C#'s functions with a body, no operator"""
    from ..csharp_symbols import csharp_symbols
    return [(function.name, function.line) for function in csharp_symbols(code).functions
            if function.has_body and function.kind != "operator"], [], {}


def _declared_swift(code: str, language: str, path: Optional[str] = None):
    """Swift's functions with a body by their base names, no operator"""
    from ..swift_symbols import swift_symbols
    return [(function.base, function.line) for function in swift_symbols(code).functions
            if function.has_body and function.kind != "operator"], [], {}


def _declared_cpp(code: str, language: str, path: Optional[str] = None):
    """C++'s measured functions by their keys, the test heads under the recognizer's name, and the name each (key,
    line) is recorded under"""
    from ..cpp_symbols import cpp_symbols, measured_functions
    functions = cpp_symbols(code).functions
    measured = measured_functions(functions)
    return ([(measured_key, line) for measured_key, line, _ in measured],
            [(function.name, function.line) for function in functions if function.kind == "test"],
            {(measured_key, line): name for measured_key, line, name in measured})


def _declared_js(code: str, language: str, path: Optional[str] = None):
    """JS/TS's functions (scanner.parse_js_symbols)"""
    from ..scanner import parse_js_symbols
    return parse_js_symbols(code)[0], [], {}


def _declared_r(code: str, language: str, path: Optional[str] = None):
    """R's functions, by Headrace's own reader; a document (by path) is read in its R chunks"""
    from ..r_symbols import measured_r_functions
    return [(name, line) for name, line, *_ in measured_r_functions(code, path)], [], {}


def declared_functions(code: str, language: str, path: Optional[str] = None) -> List[Tuple[str, int]]:
    """The functions [(name, line)] the regex rules of a JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift or C++ file
    recognize:
    parse_js_symbols for JS/TS, go_symbols.go_functions (functions and methods) for Go, jvm_symbols.jvm_functions
    (each with the line of its name) for Java and Kotlin, rust_symbols (functions of every level, each with the
    line of fn) for Rust, php_symbols (named functions of every level with a body, each with the line of its
    name; no abstract or interface method) for PHP, csharp_symbols (methods, constructors, destructors as ~Name
    and local functions with a body, each with the line of its name; no operator) for C#, swift_symbols (the base
    names of funcs, inits, deinits, subscripts and local functions with a body, each with the line of its name or
    keyword; no operator, no protocol requirement) for Swift, cpp_symbols.measured_functions (each key with its
    line) for C++, r_symbols.measured_r_functions (each with the line of its name; path names a document, whose R
    chunks alone are read) for R; none for any other language"""
    return _declared_with_tests(code, language, path)[0]


def _test_facts_cpp(code: str) -> Tuple[List[str], int]:
    """C++'s test facts of a file's code, for the content rule of test code (_DuplicationContent._test_code finds it by
    the family's name, for a family whose row says test_code_by_content): the paths of its includes as the scan
    records them (local:x, system:x) and the number of its test heads (cpp_symbols)"""
    from ..cpp_symbols import cpp_symbols
    symbols = cpp_symbols(code)
    heads = sum(1 for function in symbols.functions if function.kind == "test")
    return [item.path for item in symbols.includes], heads


class _TestLocationIndexes:
    """The indexes of a project's own test locations that project_tests.in_project_test_location asks, one method per
    family whose row says declared_test_locations, named after the family (as ProjectTestLocations has them): the
    duplicate checker's own indexes over the scan results, each built once by the checker"""

    def __init__(self, checker, project_map: Dict):
        self._checker, self._project_map = checker, project_map

    def php(self):
        return self._checker._php_index(self._project_map or {})

    def csharp(self):
        return self._checker._csharp_index(self._project_map)

    def swift(self):
        return self._checker._swift_index(self._project_map)


class _DuplicationContent:
    """The body check methods of DuplicationChecker: taking part, test code and the index of body hashes"""

    def _content_takes_part(self, name: str, lines: int, tokens: int) -> bool:
        """Whether a function of this length and token count takes part (content.min_lines, content.min_tokens) and
        its recorded or short name matches no content.ignore pattern (for PHP without regard to the case of ASCII
        letters, php_lower)"""
        content = self.content
        if lines < content["min_lines"] or tokens < content["min_tokens"]:
            return False
        patterns = content["ignore"]
        if not patterns:
            return True
        names = (name, _content_short_name(name))
        if language_family(self.language) == "php":
            from ..php_syntax import php_lower  # lazy (tests/test_split_d.py)
            names = tuple(php_lower(item) for item in names)
            patterns = [php_lower(pattern) for pattern in patterns]
        return not any(name_matches(pattern, item) for pattern in patterns for item in names)

    def _vendored(self, path: str) -> bool:
        """Whether a file of a family with vendored paths (the family row's vendored_paths: C++) is vendored
        (source_walk.is_cpp_vendored_path); False for every other family"""
        row = family_row_of_language_or_family(language_for_path(path, self.language))
        if row is None or not row.vendored_paths:
            return False
        from .. import source_walk
        return source_walk.is_cpp_vendored_path(path)

    def _is_test_file(self, project_map: Dict, path: str, entry: Optional[Dict] = None,
                      code: Optional[str] = None) -> bool:
        """Whether a file is test code for the duplicate body check: what the file itself says
        (content_hash.is_test_code: the path rule, and for C++ a test head or an include of a test framework), read
        from the scan entry's test_code for a partner and worked out from the code for the checked file, by the same
        rule; then the project's own test locations (project_tests.in_project_test_location: for PHP the autoload-dev
        paths of its Composer packages, for C# a file of a test project, and for Swift a file of a test module, each
        asked of the checker's own index, _TestLocationIndexes)"""
        if not path:
            return False
        if self._test_code(project_map, path, entry, code):
            return True
        from .project_tests import in_project_test_location  # the project's own test locations, stated once (L7)
        return in_project_test_location(path, self.language, _TestLocationIndexes(self, project_map))

    def _test_code(self, project_map: Dict, path: str, entry: Optional[Dict], code: Optional[str]) -> bool:
        """content_hash.is_test_code for a file: a partner's entry records it as test_code (an entry without it, such
        as a hand-built one, is judged by the rule over its test_macros and its imports, read from the scan results'
        imports table when the entry has none); the checked file's content, for a family whose row says
        test_code_by_content (C++), is read by the family's own reader _test_facts_<family>, once per check
        (content_applies and check_content both ask)"""
        from ..content_hash import is_test_code
        language = language_for_path(path, self.language)
        if entry is not None:
            flag = entry.get("test_code")
            if isinstance(flag, bool):
                return flag
            imports = entry.get("imports")
            if imports is None:
                table = project_map.get("imports") if isinstance(project_map, dict) else None
                imports = table.get(path, ()) if isinstance(table, dict) else ()
            return is_test_code(path, language, imports or (), int(entry.get("test_macros") or 0))
        row = family_row_of_language_or_family(language)
        if code is None or row is None or not row.test_code_by_content:
            return is_test_code(path, language)
        memo = self._content_test_memo
        if memo is not None and memo[0] == path and memo[1] is code:
            return memo[2]
        imports, heads = globals()[f"_test_facts_{row.name}"](code)
        found = is_test_code(path, language, imports, heads)
        self._content_test_memo = (path, code, found)
        return found

    def _content_index(self, project_map: Dict) -> Dict[Tuple[str, bool], Tuple[List[Tuple[str, str, int]], List[str]]]:
        """(hash, test) -> (the functions of the scan results with that body, as (path, name, line) sorted by path and
        line, and their paths), built once per files list: the files of the checked file's family that take part
        (not content_hash.takes_no_part; test files only with content.include_tests, then marked test), the valid
        records of files[].content_hashes (_valid_content_record) that take part (_content_takes_part), of the files
        not exempt from duplicate_content (exempt_from). The checked
        file's own entry is in it; check_content leaves it out by its path. Beside it, _content_cuts: by test, the
        records of the cuts those files' entries keep that leave this check short"""
        files = project_map.get("files") if isinstance(project_map, dict) else None
        files = files if isinstance(files, list) else []
        cached = self._content_cache
        if cached is not None and cached[0] is files and cached[1] == len(files):
            return cached[2]
        from ..content_hash import takes_no_part
        family = language_family(self.language)
        include_tests = self.content["include_tests"]
        groups: Dict[Tuple[str, bool], List[Tuple[str, str, int]]] = {}
        cuts: Dict[bool, List[Tuple[str, Cut]]] = {}
        for entry in files:
            if not isinstance(entry, dict):
                continue
            records = entry.get("content_hashes")
            path = normalize_rel_path(entry.get("path") or "")
            if not path or not isinstance(records, (list, tuple)) or not records:
                continue
            if language_family(language_for_path(path, self.language)) != family:
                continue
            if takes_no_part(path, entry.get("generated"), entry.get("vendored") or self._vendored(path)):
                continue
            if self.exempt_from is not None and self.exempt_from(path, "duplicate_content"):
                continue  # no partner of another file (W19, ruling D5)
            test_file = self._is_test_file(project_map, path, entry)
            if test_file and not include_tests:
                continue
            taken = set()
            for record in records:
                if not _valid_content_record(record):
                    continue
                test = test_file or len(record) == 6
                if (test and not include_tests) or not self._content_takes_part(record[0], record[2], record[3]):
                    continue
                groups.setdefault((record[4], test), []).append((path, record[0], record[1]))
                taken.add(test)
            for made in map(Cut.from_entry, entry.get("cuts") or ()):
                if "duplicate_content" in made.checks:
                    for test in taken:
                        cuts.setdefault(test, []).append((path, made))
        index = {}
        for key, members in groups.items():
            members.sort(key=lambda item: (item[0], item[2]))
            index[key] = (members, [item[0] for item in members])
        self._content_cache, self._content_cuts = (files, len(files), index), cuts
        return index
