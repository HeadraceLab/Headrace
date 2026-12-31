import os
import posixpath
import time
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from .base import (
    Violation, compile_glob, undecodable_source_error, file_extension, has_go_build_constraint, is_declaration_file,
    is_test_path, name_matches, normalize_rel_path, windows_file_name,
)
from .family_test_rules import TEST_DIR_NAMES, in_jvm_test_directory, main_code_whatever_its_name
from ..php_symbols import PHP_TEST_DIR_NAMES
from ..cpp_symbols import CppPairs
from ..language_table import EVERY_SCAN_FAMILIES, ROWS as LANGUAGE_ROWS
from ..languages import CPP_SOURCE_SUFFIXES, CPP_SUFFIXES, EXTENSION_MAP, R_SOURCE_SUFFIXES, language_family
from ..source_walk import ignores_file
from ..source_decoding import UndecodableSource
from ..utils import write_log
from .coverage_rules import (  # noqa: F401  (re-exported: moved to coverage_rules)
    CPP_DEFAULT_TEST_NAME, CPP_TEST_NAMES, CSHARP_EXEMPT_DIRECTORY, CSHARP_SOURCES, CSHARP_TEST_NAMES, EXEMPT_NAMES,
    GOARCH, GOOS, GO_SOURCES, JS_SOURCES, JS_TEST_EXTENSIONS, JVM_SOURCES, JVM_TEST_EXTENSIONS, JVM_TEST_NAMES,
    PATTERN_PLACEHOLDERS, PHP_EXEMPT_DIRECTORIES, PHP_EXEMPT_NAMES, PHP_SOURCES, PHP_TEST_NAMES, PYTHON_SOURCES,
    PYTHON_DEFAULT_TEST_NAME, python_test_form, python_test_style,
    RUST_EXEMPT_NAMES, RUST_SOURCES, RUST_TEST_NAMES, SWIFT_SOURCES, SWIFT_TEST_NAMES, _ABSENT_ERRNOS,
    _ABSENT_WINERRORS, _CSHARP_TESTED_CONTAINERS, _GLOB_SPECIAL, _GLOB_START, _SWIFT_BENCHMARKS,
    _SWIFT_MAIN_ATTRIBUTES, _SWIFT_UNTESTED_KINDS, _SortedIndex, _SwiftTests, _csharp_needs_no_test, _fill,
    _glob_literal, _is_regular_file, _literal_ends, _php_needs_no_test, _prefix_range, _probe_error,
    _rust_needs_no_test, _swift_bases, _swift_declares_main, _swift_declares_no_tested_code, code_read, cpp_test_name_form,
    go_custom_variant_stem, go_generic_stems, missing_test_violation, patterns_problem)
from .coverage_languages import (  # noqa: F401  (re-exported: moved to coverage_languages)
    _SWIFT_AT_MAIN, R_LOWER_SUFFIXES, R_TEST_NAMES)
from .coverage_languages import _CoverageLanguages
from .coverage_owner import TestOwners
from ..config_form import appended
from .coverage_walk import (  # noqa: F401  (re-exported: moved to coverage_walk)
    _gitignore_entered, _note_path_rule_files, _note_php_files, _note_test_directory_files)



def _patterns_cover(name: str, language: str) -> bool:
    """Whether test_presence.patterns applies to a source file name: the files of the primary language's family, and
    Python and JS/TS files; the files of the project's other families keep their default test names (design 7.1)"""
    suffix = posixpath.splitext(name)[1].lower()
    family = next((language_family(lang) for lang, suffixes in EXTENSION_MAP.items() if suffix in suffixes), None)
    return family in (language_family(language),) + EVERY_SCAN_FAMILIES


def _configured_patterns(config: Dict) -> Tuple[Optional[List[str]], bool]:
    """The test file patterns of the configuration and whether they add to the built-in lookup (the append form,
    config_lists.appended; the designer's answer 4.2), (None, False) without them or when they are malformed (logged;
    the default patterns are used) (part of TestCoverageChecker.__init__)"""
    value = config.get("patterns")
    if value is None:
        return None, False
    problem = patterns_problem(value)
    if problem is not None:
        write_log(f"test_presence.patterns {problem}, using the default patterns", "warning")
        return None, False
    entries = appended(value)
    if entries == []:  # an empty append adds nothing: as if the key were not written (TP-4)
        return None, False
    return [template.strip() for template in (value if entries is None else entries)], entries is not None


class TestCoverageChecker(_CoverageLanguages):
    """Test coverage checker

    A source file <stem>.<ext> counts as tested when there is a file named test_<stem>.py / <stem>_test.py (Python),
    <stem>.test.<ext> / <stem>.spec.<ext> (JS/TS, where ext is js, jsx, ts, tsx, mjs, cjs, mts or cts) or
    <stem>_test.go (Go) under a test directory (tests, test, __tests__, spec, testdata; case-insensitive) at any depth,
    or in the same directory as the source file. A Go build-constraint variant (store_linux.go, store_amd64.go,
    store_linux_amd64.go) is also tested by the test file of the stem without the suffix (store_test.go, and
    store_linux_test.go for the GOOS and GOARCH variant; see go_generic_stems), and a file with a //go:build
    constraint whose stem ends in a custom suffix (command_win.go, binding_nomsgpack.go) by the test file of the stem
    without that last suffix (command_test.go, binding_test.go; see go_custom_variant_stem).
    The index of file names in test directories is built only once per instance (the walk skips virtual environment,
    dependency and build directories) and rebuilt by refresh(); it is also rebuilt once when it is older than
    INDEX_MAX_AGE seconds and no test was found.

    config["patterns"] (test_presence.patterns) replaces these defaults for the source files of the project language's
    family and for Python and JS/TS files (_patterns_cover; the project's other families keep their defaults) with the
    project's own conventions, or, in the form {append: [...]}, adds them to these defaults (adds_to_lookup): templates
    with the placeholders {stem}, {name}, {ext} and {dir} (path patterns only) and fnmatch wildcards (see
    patterns_problem). A pattern containing
    "/" is a path glob (the layer pattern syntax) matched against the project-relative POSIX path of every file in the
    project; a pattern without "/" is matched against file names in test directories and in the source file's
    directory. The source file itself never counts. An invalid value is ignored with a warning and the defaults apply.
    """
    
    __test__ = False  # not a pytest test class
    # The default test-file names of each language (the table of languages, row.test_patterns)
    LANGUAGE_TEST_PATTERNS = {row.name: list(row.test_patterns) for row in LANGUAGE_ROWS}
    DEFAULT_CONFIG = {"enabled": True, "severity": "info"}
    INDEX_MAX_AGE = 10.0
    _python_test_style = PYTHON_DEFAULT_TEST_NAME  # the project's own form once the test file index is built
    
    def __init__(self, project_path: Path, language: str = "python", config: Dict = None, *, gitignore):
        self.project_path = Path(project_path)
        # The project's .gitignore index, or None: a test file the repository's .gitignore files ignore (or one in an
        # ignored directory) does not satisfy the check (_build_index, _directory_names)
        self.gitignore = gitignore
        self.language = language
        self.config = {**self.DEFAULT_CONFIG, **(config or {})}
        self.enabled = self.config.get("enabled", True)  # R files: only when turned on (r_enabled, Addendum 15)
        self.r_enabled = (config or {}).get("enabled") is True
        self.severity = self.config.get("severity", "info")
        self.test_dirs = sorted(TEST_DIR_NAMES)
        # Empty for a language without test file patterns (its source files are not checked for tests)
        self.test_patterns = list(self.LANGUAGE_TEST_PATTERNS.get(language, []))
        # adds_to_lookup: the patterns are the append form, the built-in lookup is kept (answer 4.2)
        self.patterns, self.adds_to_lookup = _configured_patterns(self.config)
        self._index: Optional[Set[str]] = None
        self._names = _SortedIndex(())
        self._paths = _SortedIndex(())
        self._index_time = 0.0
        # Rust: (the files list of the scan results, its length, its RustModuleGates), see _rust_test_only
        self._rust_gates = None
        # R: (the files list of the scan results, its length, its coverage_r.RProjectFacts), see _r_check
        self._r_index = None
        # PHP: the files outside the PHP test directories by name (name -> project-relative paths), filled with the
        # test file index, for the autoload-dev directories of the Composer packages (see _php_dev_test); and (the
        # package model of the scan results, its PhpPackageIndex), see _php_packages
        self._php_paths: Dict[str, List[str]] = {}
        self._php_names = _SortedIndex(())
        self._php_index = None
        # C#: the C# files that are no test by the path rule, by name (name -> project-relative paths), filled with
        # the test file index, for the test projects of the project index (see _csharp_project_test); and (the
        # project model of the scan results, its CsharpProjectIndex), see _csharp_projects
        self._csharp_paths: Dict[str, List[str]] = {}
        self._csharp_names = _SortedIndex(())
        self._csharp_index = None
        # Swift: the Swift files that are no test by the path rule, by name, for the test modules of the module index
        # (see _swift_module_test); (the module model of the scan results, its SwiftModuleIndex), see _swift_modules;
        # and whether each module holds an executable (see _swift_needs_no_test)
        self._swift_paths: Dict[str, List[str]] = {}
        self._swift_names = _SortedIndex(())
        self._swift_index = None
        self._swift_programs: Dict[str, Tuple[bool, Tuple]] = {}  # module -> (a program, the files not used)
        # C++: the C++ files that are no test by the path rule (for the pairs, the parts and the majority source
        # extension), and the test stems of the index by style (_test or Test), filled with the test file index
        self._cpp_paths: List[str] = []
        self._cpp_pairs: Optional[CppPairs] = None
        self._cpp_parts: Dict[Tuple[str, str], List[str]] = {}
        self._cpp_extension = ".cpp"
        self._cpp_test_style = CPP_DEFAULT_TEST_NAME
    
    @classmethod
    def has_patterns(cls, language: str) -> bool:
        """Whether source files of this language are checked for a corresponding test file (Python, JS/TS, Go, Java,
        Kotlin, Rust, PHP, C# and Swift)"""
        return language in cls.LANGUAGE_TEST_PATTERNS
    
    def refresh(self):
        """Drop the test file index (and the project file index used by path patterns); they are rebuilt on the next
        check"""
        self._index = None
    
    def _leaves_out_as_test_code(self, file_path: str, code: Optional[str] = None,
                                 project_map: Optional[Dict] = None) -> bool:
        """Whether the test-file check leaves a file out as test code (its predicate, language_checks.TEST_CODE's row
        of the check), which the note of a check that reads code that does not close asks too (core_unclosed): code
        and project_map as check takes them"""
        rel = normalize_rel_path(file_path)
        name = windows_file_name(rel)
        return self._is_test_code(rel, name, code if code_read(name) else None, project_map, {})

    def _is_test_code(self, rel: str, name: str, code: Optional[str], project_map: Optional[Dict],
                      built: Dict[str, object]) -> bool:
        """The predicate of _leaves_out_as_test_code: the path rule (checkers.base.is_test_path); a test location the
        project declares (the autoload-dev directories of PHP's Composer packages, a C# test project, a Swift test
        module; the index asked for is put in built by its family, for check's lookup); and, where the language gives
        a rule of content (CONTENT_RULE), a C++ file with a test head or an include of a test framework, or a Rust
        file that only a #[cfg(test)] mod declaration compiles (the scan results)"""
        if is_test_path(rel):
            return True
        if name.endswith(PHP_SOURCES):
            built["php"] = self._php_packages(rel, project_map)
            return built["php"].in_test_directories(rel)
        if name.endswith(CSHARP_SOURCES):
            built["csharp"] = self._csharp_projects(rel, project_map)
            return built["csharp"].is_test(rel)
        if name.endswith(SWIFT_SOURCES):
            built["swift"] = self._swift_modules(rel, project_map)
            return built["swift"].is_test(rel)
        if name.endswith(RUST_SOURCES):
            return self._rust_test_only(rel, project_map)
        return file_extension(name) in CPP_SUFFIXES and self._cpp_test_content(rel, code)

    def check(self, file_path: str, code: Optional[str] = None, project_map: Optional[Dict] = None) -> List[Violation]:
        """The test-file violation of a source file, if any. code is the file's content (when known): a Go file
        with a //go:build constraint whose stem ends in a custom suffix (command_win.go) is also tested by the test
        file of the stem without that suffix (command_test.go; see go_custom_variant_stem); a Rust file that holds
        tests itself (a #[test] function or a #[cfg(test)] module, rust_symbols.has_tests) is tested (without code
        the file is read from disk), and a Rust file that only a #[cfg(test)] mod declaration compiles (its own or an
        ancestor's, read from the scan results project_map) is test code and needs no test"""
        if not self.enabled:
            return []
        rel = normalize_rel_path(file_path)
        name = windows_file_name(rel)  # 'a.py::$DATA' and 'a.py.' are a.py on Windows, so the matching test is test_a.py too
        if not name or name in EXEMPT_NAMES or is_declaration_file(name):  # .d.ts: declarations
            return []
        code = code if code_read(name) else None  # the code of the languages of TEST_FILE_READS alone is read
        built: Dict[str, object] = {}  # the project indexes the predicate builds, which the lookup reads too
        if self._is_test_code(rel, name, code, project_map, built):
            return []
        php, csharp, swift = built.get("php"), built.get("csharp"), built.get("swift")
        if file_extension(name) in R_LOWER_SUFFIXES:  # A package's R/ files only (_r_check), when turned on
            return self._r_check(rel, name, code, project_map) if self.r_enabled else []
        expected = self.expected_test_names(name)
        if not expected:
            return []
        if name.endswith(RUST_SOURCES):
            if name in RUST_EXEMPT_NAMES or _rust_needs_no_test(rel) or self._rust_inline_tests(rel, code):
                return []
        if php is not None and _php_needs_no_test(rel, name, code):
            return []
        if csharp is not None and _csharp_needs_no_test(rel, code):
            return []
        if swift is not None:
            if self._swift_needs_no_test(rel, name, code, swift):
                return []
            # The test modules that test the file's module, whose files hold its tests too
            csharp = _SwiftTests(swift, swift.tested_by(rel))
        pair = None
        if file_extension(name) in CPP_SUFFIXES:
            try:
                self._test_index()
                if self._cpp_needs_no_test(rel, name, code):
                    return []
            except UndecodableSource as e:  # read, but not decodable as C++ reads it: the check's parse_error
                return [undecodable_source_error(rel, "cpp", str(e), e.line)]
            except (OSError, ValueError) as e:  # ValueError: a file the one reader refuses (no regular file)
                return [_probe_error(rel, e)]
            pair = self._cpp_pairs.pair_of(rel) if self._cpp_pairs is not None else None
        if code is not None and name.endswith(GO_SOURCES) and has_go_build_constraint(code):
            variant = go_custom_variant_stem(posixpath.splitext(name)[0])
            if variant is not None:
                expected = expected | {f"{variant}_test.go"}
        # The lookup: the test file itself, or the reason it could not be looked for
        return self._lookup(rel, name, expected, php, csharp, pair, swift)

    def _lookup(self, rel: str, name: str, expected: Set[str], php, csharp, pair: Optional[str],
                swift, example: Optional[str] = None) -> List[Violation]:
        """The tail of check, which every path of it ends: no violation when a test file is found, the violation
        that names an example test file otherwise, or the error of a failed probe. example: the default name an R
        file's own lookup, which has already failed, names (the append form)"""
        configured = self.patterns is not None and _patterns_cover(name, self.language)
        try:
            found = False
            if example is None and (not configured or self.adds_to_lookup):  # the built-in lookup, alone or first
                found = self._has_test(rel, expected, php, csharp)
                if not found and pair is not None:  # next to the pair (the header of a source)
                    beside = posixpath.dirname(pair)
                    directory = self.project_path / beside
                    found = any(_is_regular_file(directory / test) and not ignores_file(self.gitignore, beside, test)
                                for test in sorted(expected))
                example = self.example_test_name(name, self._python_test_style)
                if file_extension(name) in CPP_SUFFIXES:
                    stem = posixpath.splitext(name)[0]
                    example = "tests/" + self._cpp_test_style.format(stem=stem, ext=self._cpp_extension)
                target = swift.target_of(rel) if swift is not None else None
                if target:
                    example = f"Tests/{target}Tests/{example[len('Tests/'):]}"
            if configured and not found:
                found = self._has_configured_test(rel, name, php, csharp)
                if not self.adds_to_lookup:  # with the append form the default name comes first
                    example = _fill(self.patterns[0], name, literal=False, directory=posixpath.dirname(rel))
        except (OSError, ValueError) as e:
            return [_probe_error(rel, e)]
        if found:
            return []
        return [missing_test_violation(rel, self.severity, example, patterns=configured,
                                       appended=configured and self.adds_to_lookup)]
    
    @staticmethod
    def expected_test_names(filename: str) -> Set[str]:
        """The set of test file names the built-in lookup looks for by name for a source file, in every family of the
        language table (R: the names of R_TEST_NAMES, either suffix; its prefix pairing is no name); an empty set for
        any other file. The one function of the default names: the check's lookup and the owner rule under append
        (coverage_owner) read it"""
        stem, ext = posixpath.splitext(filename)
        if ext.lower() in R_LOWER_SUFFIXES:
            return {posixpath.basename(name.format(stem=stem))[:-2] + suffix for name in R_TEST_NAMES
                    for suffix in R_SOURCE_SUFFIXES}
        if ext in PYTHON_SOURCES:
            return {f"test_{stem}.py", f"{stem}_test.py"}
        if ext in JS_SOURCES:
            return {f"{stem}.{kind}.{test_ext}" for kind in ("test", "spec") for test_ext in JS_TEST_EXTENSIONS}
        if ext in GO_SOURCES:
            return {f"{base}_test.go" for base in [stem] + go_generic_stems(stem)}
        if ext in JVM_SOURCES:
            return {f"{name.format(stem=stem)}.{test_ext}" for name in JVM_TEST_NAMES for test_ext in JVM_TEST_EXTENSIONS}
        if ext in RUST_SOURCES:
            return {name.format(stem=stem) for name in RUST_TEST_NAMES}
        if ext in PHP_SOURCES:
            return {name.format(stem=stem) for name in PHP_TEST_NAMES}
        if ext in CSHARP_SOURCES:
            stems = {stem, stem.split(".", 1)[0]} if "." in stem and not stem.startswith(".") else {stem}
            return {name.format(stem=base) for base in stems for name in CSHARP_TEST_NAMES}
        if ext in SWIFT_SOURCES:
            return {name.format(stem=base) for base in _swift_bases(stem) for name in SWIFT_TEST_NAMES}
        if ext.lower() in CPP_SUFFIXES:
            return {name.format(stem=stem, ext=test_ext) for name in CPP_TEST_NAMES for test_ext in CPP_SOURCE_SUFFIXES}
        return set()

    @staticmethod
    def example_test_name(filename: str, python_style: str = PYTHON_DEFAULT_TEST_NAME) -> str:
        """The test file name a violation suggests without test_presence.patterns: <stem>.test.<ext> with the source
        file's own extension for JS/TS (routes.js -> routes.test.js); <stem>_test.go with the whole stem for Go
        (store_linux.go -> store_linux_test.go); tests/<Stem>Tests.cs for C#, with the stem before its first . for a
        dotted one (Checkout.cshtml.cs -> tests/CheckoutTests.cs); Tests/<Base>Tests.swift for Swift, with the stem
        before its first + or . (Request+Alamofire.swift -> Tests/RequestTests.swift; the check names the module's
        test directory, Tests/<Module>Tests/<Base>Tests.swift, for a file of a target); python_style filled in for
        Python (the check passes the form most of the project's Python test files have); empty for any other file"""
        stem, ext = posixpath.splitext(filename)
        if ext in JS_SOURCES:
            return f"{stem}.test{ext}"
        if ext in GO_SOURCES:
            return f"{stem}_test.go"
        if ext in JVM_SOURCES:
            return f"{stem}Test{ext}"
        if ext in RUST_SOURCES:
            return f"tests/{stem}.rs"
        if ext in PHP_SOURCES:
            return f"tests/{stem}Test.php"
        if ext in CSHARP_SOURCES:
            # A dotted stem (Checkout.cshtml.cs) is tested under the name before its first .
            base = stem.split(".", 1)[0] if "." in stem and not stem.startswith(".") else stem
            return f"tests/{base}Tests.cs"
        if ext in SWIFT_SOURCES:
            return f"Tests/{min(_swift_bases(stem), key=len)}Tests.swift"  # The part before the first + or .
        if ext.lower() in CPP_SUFFIXES:
            # The check itself names the project's majority source extension and test-name style
            return f"tests/{stem}_test.cpp"
        return python_style.format(stem=stem) if ext in PYTHON_SOURCES else ""

    def _has_test(self, rel: str, expected: Set[str], php=None, csharp=None) -> bool:
        # A file of the source's own directory counts when it is a test file: below a JVM main source set a file
        # named like a test is main code (Guava's CacheBuilderSpec is no test of CacheBuilder)
        parent = posixpath.dirname(rel)
        directory = self.project_path / parent
        # a file .gitignore names is no test file (repair 1 of test-file-salvage: the probe by name asks it, as the
        # pattern lookup and the index do)
        if any(_is_regular_file(directory / name) and not ignores_file(self.gitignore, parent, name)
               and is_test_path(posixpath.join(parent, name)) for name in sorted(expected)):
            return True

        def indexed() -> bool:
            # PHP: also a file of the autoload-dev directories of the Composer packages; C#: also a file of a test
            # project
            return bool(expected & self._test_index()) or (php is not None and self._php_dev_test(rel, expected, php)) \
                or (csharp is not None and self._csharp_project_test(rel, expected, csharp))
        if indexed():
            return True
        if time.time() - self._index_time > self.INDEX_MAX_AGE:
            self.refresh()
            return indexed()
        return False
    
    def _has_configured_test(self, rel: str, name: str, php=None, csharp=None) -> bool:
        """Whether a file matching one of the configured patterns exists (see the class docstring)"""
        if self._configured_match(rel, name, php, csharp):
            return True
        if time.time() - self._index_time > self.INDEX_MAX_AGE:
            self.refresh()
            return self._configured_match(rel, name, php, csharp)
        return False
    
    def _configured_match(self, rel: str, name: str, php=None, csharp=None) -> bool:
        globs = [_fill(t, name, directory=posixpath.dirname(rel)) for t in self.patterns]
        name_globs = [g for t, g in zip(self.patterns, globs) if "/" not in t]
        path_globs = [normalize_rel_path(g).strip("/") for t, g in zip(self.patterns, globs) if "/" in t]
        self._test_index()
        if name_globs:
            neighbours = self._directory_names(posixpath.dirname(rel))
            directory = self.project_path / posixpath.dirname(rel)
            for pattern in name_globs:
                for candidate in neighbours:
                    if (candidate != name and name_matches(pattern, candidate)
                            and not main_code_whatever_its_name(posixpath.join(posixpath.dirname(rel), candidate))
                            and _is_regular_file(directory / candidate) and self._owns(rel, name, candidate)):
                        return True
                if any(name_matches(pattern, candidate) and self._owns(rel, name, candidate)
                       for candidate in self._names.candidates(pattern)):
                    return True
                # PHP: the files of the autoload-dev directories of the Composer packages are in test directories
                if php is not None and self._php_dev_test(
                        rel, [candidate for candidate in self._php_names.candidates(pattern)
                              if name_matches(pattern, candidate) and self._owns(rel, name, candidate)], php):
                    return True
                # C#: the files of the test projects; Swift: the files of the test modules that test the module
                names = self._swift_names if isinstance(csharp, _SwiftTests) else self._csharp_names
                if csharp is not None and self._csharp_project_test(
                        rel, [candidate for candidate in names.candidates(pattern)
                              if name_matches(pattern, candidate) and self._owns(rel, name, candidate)], csharp):
                    return True
        for text in path_globs:
            compiled = compile_glob(text)
            if compiled is None:
                continue
            own = "/" + rel
            if any(path != own and compiled.match(path) and not main_code_whatever_its_name(path[1:])
                   for path in self._paths.candidates("/" + text)):
                return True
        return False
    
    def _owns(self, rel: str, name: str, test_name: str) -> bool:
        """Whether a test file a pattern names for rel belongs to it (coverage_owner: the longest stem that names it)"""
        return self._owners.owns(rel, name, test_name, self.patterns, with_defaults=self.adds_to_lookup)

    def _directory_names(self, directory: str) -> List[str]:
        """Sorted names of the entries in a project directory; empty when the directory does not exist"""
        try:
            with os.scandir(self.project_path / directory) as entries:
                return sorted(entry.name for entry in entries
                              if not ignores_file(self.gitignore, directory.strip("/"), entry.name))
        except OSError as e:
            if e.errno in _ABSENT_ERRNOS or getattr(e, "winerror", None) in _ABSENT_WINERRORS:
                return []
            raise
    
    def _test_index(self) -> Set[str]:
        if self._index is None:
            self._index, paths = self._build_index(with_paths=self.patterns is not None)
            if self.patterns is not None:
                self._owners = TestOwners(paths or (), self.expected_test_names)
                self._names = _SortedIndex(self._index)
                self._php_names = _SortedIndex(self._php_paths)
                self._csharp_names = _SortedIndex(self._csharp_paths)
                self._swift_names = _SortedIndex(self._swift_paths)
                self._paths = _SortedIndex("/" + path for path in paths or ())
            self._index_time = time.time()
        return self._index
    
    def _build_index(self, with_paths: bool = False) -> Tuple[Set[str], Optional[List[str]]]:
        """All file names under test directories (at any depth); with with_paths, also the project-relative POSIX paths
        of every file. The Go files below a directory the go tool ignores (source_walk.in_go_ignored_dir) are left
        out. The PHP files outside the PHP test directories go to self._php_paths by name, for the autoload-dev
        directories of the Composer packages, which the scan results name (see _php_dev_test). The C# files count by
        the C# path rule (csharp_symbols.is_csharp_test_path, never the generic one); the others go to
        self._csharp_paths by name, for the test projects of the project index (see _csharp_project_test)."""
        from ..scanner import should_skip_dir
        from ..source_walk import begin_gitignore_listing, enter_directory, enters_go_ignored_dir, is_go_ignored_file
        names: Set[str] = set()
        paths: Optional[List[str]] = [] if with_paths else None
        root = str(self.project_path)
        # The directories at or below one whose Go files the go tool ignores (a name starting with _ inside a Go
        # module): their Go files are left out, as in a scan
        go_ignored: Set[str] = set()
        php_paths: Dict[str, List[str]] = {}
        csharp_paths: Dict[str, List[str]] = {}
        swift_paths: Dict[str, List[str]] = {}
        cpp_paths: List[str] = []
        cpp_test_styles: Dict[str, int] = {}  # the CPP_TEST_NAMES form of each C++ test file's stem -> its count
        python_forms: List[str] = []  # the form of each Python test file named in one (python_test_form)
        gitignore = self.gitignore
        listing = begin_gitignore_listing(gitignore)
        for current, dirs, files in os.walk(root):
            inside = current in go_ignored
            files = _gitignore_entered(gitignore, listing, root, current, files, enter_directory)
            # a symbolic link that leads nowhere (or in a loop) names no file, as the same-directory lookup reads it
            # (C08-9); one whose place cannot be told is kept, for the lookups to say why
            files = [f for f in files if not _leads_nowhere(os.path.join(current, f))]
            dirs[:] = sorted(d for d in dirs if not should_skip_dir(current, d, root=root, gitignore=gitignore))
            go_ignored.update(os.path.join(current, d) for d in dirs if enters_go_ignored_dir(current, d, inside, root))
            if inside:
                files = [f for f in files if not is_go_ignored_file(f, True)]
            rel_parts = Path(os.path.relpath(current, root)).parts
            # Java and Kotlin files by the source-set rule (below src/integrationTest or src/androidTest, but not in
            # a package directory named test below src/main); Rust files by the Rust rule (below tests, benches or
            # testdata outside src: a module directory named tests below src is main code); PHP files below a PHP test
            # directory (tests, test, Tests, Test, spec, __tests__); the other files below any test directory
            # PHP files below a PHP test directory (a PHP file below testdata, or below TESTS, is no test)
            jvm_tests = in_jvm_test_directory(rel_parts)
            php_tests = any(part in PHP_TEST_DIR_NAMES for part in rel_parts)
            _note_php_files(php_tests, rel_parts, files, php_paths)
            # C# files by the C# path rule and Swift files by the Swift path rule, wherever they lie
            _note_path_rule_files(rel_parts, files, names, csharp_paths, swift_paths, cpp_paths, cpp_test_styles)
            _note_test_directory_files(rel_parts, files, jvm_tests, php_tests, names)
            python_forms.extend(filter(None, map(python_test_form, files)))
            if paths is not None:
                prefix = "/".join(rel_parts) + "/" if rel_parts else ""
                paths.extend(prefix + f for f in files)
        self._php_paths, self._csharp_paths, self._swift_paths = php_paths, csharp_paths, swift_paths
        self._cpp_index(cpp_paths, cpp_test_styles)
        self._python_test_style = python_test_style(python_forms)
        return names, paths


def _leads_nowhere(path: str) -> bool:
    """Whether the listed name path has nothing behind it, the one function asked "is there something to read"
    (unsearchable.presence, follow True): a symbolic link that leads nowhere or in a loop (not there, the rule of
    2026-12-05); a place that cannot be told is kept, for the lookups to say why"""
    from ..unsearchable import ABSENT, presence
    return presence(path, follow=True).answer == ABSENT
