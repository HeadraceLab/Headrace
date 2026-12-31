"""
Test-file checks per language - the project models the test-file check reads for Rust, PHP, C#, Swift and C++

The mixin of TestCoverageChecker (checkers/coverage) that reads each language's project model: Rust's
test-only modules and inline tests, PHP's dev autoload directories, C#'s test projects, Swift's test targets,
programs and benchmarks, and C++'s source/test pairs. Split out of checkers/coverage, which re-exports every
name; at module level it imports only checkers/coverage_rules, cpp_symbols and languages from the package (each
language's model is imported when its method runs, as before).
"""
import posixpath
import re
from typing import Dict, Iterable, List, Optional, Tuple

from ..repository_files import FILE_KINDS, as_text_mode
from ..source_decoding import read_source_file
from ..source_walk import is_configuration_name
from ..cpp_symbols import CppPairs
from ..languages import CPP_SOURCE_SUFFIXES, R_SOURCE_SUFFIXES, R_SUFFIXES, language_family
# R (design 7): the test files of a package's R/<stem>.R (a column of the table of languages, re-exported here)
from ..language_table import R_TEST_NAMES
from .coverage_r import RProjectFacts, file_s3_facts, needs_no_test, prefix_paired, s3_generics, test_stems
from .coverage_rules import (CPP_DEFAULT_TEST_NAME, _SWIFT_BENCHMARKS, _SWIFT_UNTESTED_KINDS, _SwiftTests,
                             _is_regular_file, _probe_error, _swift_declares_main, _swift_declares_no_tested_code,
                             missing_test_violation)

# A Swift file of a module is read for its @main only up to 1 MB (a larger one is not read), as before the one reader
_SWIFT_MODULE_FILE = FILE_KINDS["source"]._replace(cap=1 << 20)


def _source_text(root, rel: str, language: str) -> str:
    """The text of a source file of language, read by the one reader of repository files and decoded as its language
    reads it (source_decoding), its line ends as a text-mode open gave them; raises OSError or ValueError for a file it
    refuses (none, no regular file, unreadable) or cannot decode"""
    return as_text_mode(read_source_file(root, rel, language))


def _code_in_hand(root, rel: str, code: Optional[str], language: str) -> str:
    """The code of the file in hand, rel (the file the check was asked about): code, as the check is given it, or the
    file read from disk when the caller gave none, decoded as language reads it (raises as _source_text). The one
    reading of the file in hand by a reader of symbols, which the guard of the readers of another file's symbols tells
    from a read of another file (tests/_walker_closure.py, IN_HAND)"""
    return _source_text(root, rel, language) if code is None else code


_SWIFT_AT_MAIN = re.compile(r"(?<![\w@])@(?:main|UIApplicationMain|NSApplicationMain)\b")
R_LOWER_SUFFIXES = frozenset(suffix.lower() for suffix in R_SUFFIXES)
# The files of a package's R/ that need no test: the load hooks, the internal data, the package documentation
_R_EXEMPT_NAMES = ("zzz.R", "sysdata.R")


class _CoverageLanguages:
    """The per-language project models of TestCoverageChecker (checkers/coverage): Rust, PHP, C#, Swift, C++
    and R"""

    def _r_check(self, rel: str, name: str, code: Optional[str], project_map: Optional[Dict]) -> list:
        """The test-file check of an R file (design 7): only package code needs a test (below a package's R/, not
        build-ignored; r_packages.RPackageIndex.is_package_code, the index built once per files list), and not
        zzz.R, sysdata.R, <pkg>-package.R, a file that defines no function, or a file coverage_r.needs_no_test
        exempts. It is tested by an R_TEST_NAMES file of its package (either suffix), by a test file whose stem pairs
        with its own by prefix, or, for a file of S3 methods of known generics only, by a generic's test file
        (coverage_r); with test_presence.patterns for the R family, by those patterns instead"""
        from ..r_packages import RPackageIndex, r_package_model
        from ..r_symbols import r_symbols
        files = (project_map or {}).get("files") if isinstance(project_map, dict) else None
        if files:
            cached = self._r_index
            if cached is None or cached[0] is not files or cached[1] != len(files):
                entries = [entry for entry in files if isinstance(entry, dict)]
                cached = self._r_index = (files, len(files), RProjectFacts(project_map, entries, self.project_path))
            facts = cached[2]
            model, index = facts.model, facts.index
        else:
            facts = None
            model = r_package_model(self.project_path, [rel])
            index = RPackageIndex(model, ())
        if not index.is_package_code(rel):
            return []
        owner = index.subproject_of(rel)
        package = str(model["subprojects"][owner].get("name") or "")
        if name in _R_EXEMPT_NAMES or name in (f"{package}-package.R", f"{package}-package.r"):
            return []
        try:
            code = _code_in_hand(self.project_path, rel, code, "r")
        except (OSError, ValueError):
            code = ""
        symbols = r_symbols(code, rel)
        if not symbols.functions or needs_no_test(name, symbols):
            return []
        configured = self.patterns is not None and language_family(self.language) == "r"  # they cover the R family
        if configured and not self.adds_to_lookup:
            return self._lookup(rel, name, set(), None, None, None, None)
        try:
            if self._r_built_in(rel, name, code, symbols, owner, (facts, model, index)):
                return []
        except OSError as error:  # a probe refused (a test directory that cannot be searched): the path finding, as
            return [_probe_error(rel, error)]  # every other family's lookup gives it (repair 2 of test-file-salvage)
        example = (f"{owner}/" if owner else "") + R_TEST_NAMES[0].format(stem=posixpath.splitext(name)[0])
        # the append form: the patterns besides the built-in lookup (answer 4.2)
        return self._lookup(rel, name, set(), None, None, None, None, example=example) if configured else \
            [missing_test_violation(rel, self.severity, example)]

    def _r_built_in(self, rel: str, name: str, code: str, symbols, owner: str, package_facts) -> bool:
        """Whether the built-in lookup finds an R file's test file (part of _r_check): an R_TEST_NAMES file of its
        package, a test file whose stem pairs with its own by prefix, or a generic's test file for a file of S3
        methods; package_facts: (the project's RProjectFacts or None, the package model, its RPackageIndex)"""
        stem = posixpath.splitext(name)[0]
        base = self.project_path / owner if owner else self.project_path
        prefix = owner + "/" if owner else ""
        for template in R_TEST_NAMES:
            test = template.format(stem=stem)
            if any(_is_regular_file(base / (test[:-2] + suffix)) and not self._r_ignored(prefix + test[:-2] + suffix)
                   for suffix in R_SOURCE_SUFFIXES):
                return True
        # read for this check (repair 4 of test-file-salvage): a stem kept across calls outlived a test file written
        tests = test_stems(base, {}, lambda rel: self._r_ignored(prefix + rel))
        generics = s3_generics(symbols, *file_s3_facts(code, symbols, rel, *package_facts))
        return prefix_paired(stem, tests) or (generics is not None and bool(generics & tests))

    def _r_ignored(self, rel: str) -> bool:
        """Whether .gitignore leaves out an R test file (a project-relative path), by its own name or by a directory on
        its way, as the walk the patterns read never enters an ignored directory: no test file then (repair 1 of
        test-file-salvage and the look's MEDIUM-1)"""
        name = rel.rpartition("/")[2]
        return self.gitignore is not None and self.gitignore.ignores_path(rel) and not is_configuration_name(name)

    def _rust_test_only(self, rel: str, project_map: Optional[Dict]) -> bool:
        """Whether the scan results put a Rust file in the tests only (rust_crates.RustModuleGates.test_only); the
        gates are built once per files list"""
        files = (project_map or {}).get("files") if isinstance(project_map, dict) else None
        if not files:
            return False
        cached = self._rust_gates
        if cached is None or cached[0] is not files or cached[1] != len(files):
            from ..rust_crates import RustModuleGates, RustModuleIndex, project_rust_crates
            index = RustModuleIndex(project_rust_crates(project_map, self.project_path))
            cached = self._rust_gates = (files, len(files), RustModuleGates(index, files))
        return cached[2].test_only(rel)

    def _php_packages(self, rel: str, project_map: Optional[Dict]):
        """The PhpPackageIndex of a PHP file's project, for its autoload-dev directories: over the php_packages of the
        scan results (built once per model), or, without them, over the composer.json files on disk on the way from
        the scan entries and the file up to the project root"""
        from ..php_packages import PhpPackageIndex, php_package_model
        model = project_map.get("php_packages") if isinstance(project_map, dict) else None
        if isinstance(model, dict):
            cached = self._php_index
            if cached is None or cached[0] is not model:
                cached = self._php_index = (model, PhpPackageIndex(model))
            return cached[1]
        entries = [entry for entry in ((project_map or {}).get("files") or []) if isinstance(entry, dict)]
        return PhpPackageIndex(php_package_model(self.project_path, entries + [{"path": rel}]))

    def _csharp_projects(self, rel: str, project_map: Optional[Dict]):
        """The CsharpProjectIndex of a C# file's project, for its test projects: over the csharp_projects of the scan
        results (built once per model), or, without them, over the project files on disk on the way from the scan
        entries, the C# files of the test file index and the file up to the project root (a file the model does not
        hold belongs to the nearest project directory above it)"""
        from ..csharp_projects import CsharpProjectIndex, csharp_project_model
        model = project_map.get("csharp_projects") if isinstance(project_map, dict) else None
        if isinstance(model, dict):
            cached = self._csharp_index
            if cached is None or cached[0] is not model:
                cached = self._csharp_index = (model, CsharpProjectIndex(model))
            return cached[1]
        entries = [entry for entry in ((project_map or {}).get("files") or []) if isinstance(entry, dict)]
        self._test_index()
        indexed = [{"path": path} for paths in self._csharp_paths.values() for path in paths]
        return CsharpProjectIndex(csharp_project_model(self.project_path, entries + indexed + [{"path": rel}]))

    def _swift_modules(self, rel: str, project_map: Optional[Dict]):
        """The SwiftModuleIndex of a Swift file's project: over the swift_packages of the scan results (built once per
        model, with their entries for the @testable imports), or, without them, over the manifests on disk for the
        scan entries, the Swift files of the test file index and the file"""
        from ..swift_packages import SwiftModuleIndex, swift_package_model
        entries = [entry for entry in ((project_map or {}).get("files") or []) if isinstance(entry, dict)]
        model = project_map.get("swift_packages") if isinstance(project_map, dict) else None
        if isinstance(model, dict):
            cached = self._swift_index
            if cached is None or cached[0] is not model:
                cached = self._swift_index = (model, SwiftModuleIndex(model, entries, project_map.get("imports")))
            return cached[1]
        self._test_index()
        indexed = [{"path": path} for paths in self._swift_paths.values() for path in paths]
        return SwiftModuleIndex(swift_package_model(self.project_path, entries + indexed + [{"path": rel}]))

    def _swift_needs_no_test(self, rel: str, name: str, code: Optional[str], swift) -> bool:
        """Whether a Swift file needs no test: main.swift; a file of an executable, plugin or macro target (the
        model's kind), or, for a file of no target or of a target of the conventions (whose kind is unknown), of a
        module (the one the index gives: a top-level directory of an Xcode-only repository, an app folder, a
        package's implicit module, a target of the conventions; A-1) one of whose files is main.swift or declares an
        @main type; a file of a
        package whose directory or manifest name holds Benchmarks; or, by its content (code; without it this part
        does not apply, the disk is not read for the file itself), a file that declares no func with a body anywhere
        or declares an @main type"""
        if name == "main.swift":
            return True
        kind = swift.target_kind(rel)
        if kind in _SWIFT_UNTESTED_KINDS:
            return True
        if kind in (None, "conventional") and self._swift_program_module(rel, swift):
            return True
        if self._swift_benchmarks(rel, swift):
            return True
        return code is not None and _swift_declares_no_tested_code(code)

    def _cpp_needs_no_test(self, rel: str, name: str, code: Optional[str]) -> bool:
        """Whether a C++ file needs no test: a part (.ipp, .inl, .tpp, .tcc, or a stem ending in -inl); a vendored or
        generated file, or one below benchmark, benchmarks, bench, examples, example, fuzz or samples; a file whose
        stem is main, or whose function bodies are all entry points (main, wmain, WinMain, wWinMain, DllMain);
        a file without a function body (declarations-only headers, version.h, config.h; = default is no body),
        except a base header one of whose parts (foo-inl.h, foo.ipp beside foo.h) has one (a part too heavy to walk is
        not used, and said); a header with a pair
        (its source is checked). A file that is test code by its content is left out before (_cpp_test_content, part
        of the check's predicate of test code, TestCoverageChecker._leaves_out_as_test_code)"""
        from ..budgets import NotUsed, symbols_of_another_file
        from ..cpp_symbols import CPP_ENTRY_POINTS, cpp_symbols, is_cpp_untested_path, is_generated_cpp
        from ..languages import is_cpp_header, is_cpp_part
        from ..source_walk import is_cpp_vendored_path
        stem = posixpath.splitext(name)[0]
        if is_cpp_part(name) or stem.endswith("-inl") or is_cpp_vendored_path(rel) or is_cpp_untested_path(rel):
            return True
        code = _code_in_hand(self.project_path, rel, code, "cpp")
        if is_generated_cpp(code, rel):
            return True
        symbols = cpp_symbols(code)
        if stem == "main":
            return True
        if is_cpp_header(name) and self._cpp_pairs is not None and self._cpp_pairs.pair_of(rel) is not None:
            return True
        bodies = [f for f in symbols.functions if f.has_body and f.kind != "section"]
        if bodies:
            return all(f.name in CPP_ENTRY_POINTS for f in bodies)
        if not is_cpp_header(name):
            return True
        for part in self._cpp_parts.get((posixpath.dirname(rel), stem), ()):
            try:
                text = _source_text(self.project_path, part, "cpp")
            except (OSError, ValueError):
                continue
            # Another file's symbols, through the one place: a part too heavy to walk is not used (no body known)
            symbols = symbols_of_another_file(cpp_symbols, text, part,
                                              f"its function bodies are not used to tell whether {rel} needs a test",
                                              checks=("test_presence",))
            if not isinstance(symbols, NotUsed) and any(f.has_body and f.kind != "section" for f in symbols.functions):
                return False
        return True

    def _cpp_test_content(self, rel: str, code: Optional[str]) -> bool:
        """Whether a C++ file is test code by its content (language_checks.CONTENT_RULE): a test head or an include of
        a test framework, read from code, or from the file on disk when code is None (an unreadable file is not: the
        rest of the check reads it again and says why it could not)"""
        from ..cpp_symbols import cpp_symbols, includes_test_framework
        try:
            code = _code_in_hand(self.project_path, rel, code, "cpp")
        except (OSError, ValueError):
            return False
        symbols = cpp_symbols(code)
        return any(f.kind == "test" for f in symbols.functions) or includes_test_framework(
            item.path for item in symbols.includes)

    def _swift_program_module(self, rel: str, swift) -> bool:
        """Whether the module of a Swift file (swift.owner) holds main.swift or a file that declares an @main type,
        among the module's files the index knows (the files of at most 1 MB read, once per module). Another file's
        types are asked for through the one place: a file too heavy to walk is not used to tell it, and said, at every
        asking (the memo keeps the refusals with the answer; the third look at line R-E, F2)"""
        from ..budgets import NotUsed, symbols_of_another_file
        from ..swift_symbols import swift_symbols
        key = swift.owner(rel)
        known = self._swift_programs.get(key)
        if known is not None:
            for refused in known[1]:
                refused.say()
            return known[0]
        found, refusals = False, []
        for path in swift.module_files(key):
            if posixpath.basename(path) == "main.swift":
                found = True
                break
            try:
                # a file over 1 MB, or no regular file, or one that cannot be decoded as Swift, is not read
                text = as_text_mode(read_source_file(self.project_path, path, "swift", _SWIFT_MODULE_FILE))
            except (OSError, ValueError):
                continue
            if not _SWIFT_AT_MAIN.search(text):
                continue
            symbols = symbols_of_another_file(swift_symbols, text, path, "its types are not used to tell whether the "
                                              f"module of {rel} is a program (an @main type)",
                                              checks=("test_presence",))
            if isinstance(symbols, NotUsed):
                refusals.append(symbols)
            elif _swift_declares_main(symbols):
                found = True
                break
        self._swift_programs[key] = (found, tuple(refusals))
        return found

    def _swift_benchmarks(self, rel: str, swift) -> bool:
        """Whether a Swift file belongs to a benchmark package: the package of its module (the model) has a name or
        directory holding Benchmarks, or, without a model, a directory above it holding Benchmarks holds a
        Package.swift"""
        package = swift.package_of(rel)
        if package is not None:
            record = swift.packages.get(package) or {}
            return _SWIFT_BENCHMARKS in package or _SWIFT_BENCHMARKS in str(record.get("name") or "")
        parts = rel.split("/")[:-1]
        for index, part in enumerate(parts):
            if _SWIFT_BENCHMARKS in part and _is_regular_file(self.project_path.joinpath(*parts[:index + 1],
                                                                                        "Package.swift")):
                return True
        return False

    def _csharp_project_test(self, rel: str, names: Iterable[str], csharp) -> bool:
        """Whether one of the C# files of these names that no path rule makes a test lies in a test project
        (CsharpProjectIndex.is_test), the source file left out; for a Swift file (csharp a _SwiftTests), one of the
        Swift files of these names that no path rule makes a test lies in a test module that tests its module"""
        if isinstance(csharp, _SwiftTests):
            return any(path != rel and csharp.index.module_of(path) in csharp.modules
                       for name in names for path in self._swift_paths.get(name, ()))
        return any(path != rel and csharp.is_test(path)
                   for name in names for path in self._csharp_paths.get(name, ()))

    def _php_dev_test(self, rel: str, names: Iterable[str], php) -> bool:
        """Whether one of the PHP files of these names outside the PHP test directories lies in the autoload-dev
        directories of the Composer packages (PhpPackageIndex.in_test_directories), the source file left out"""
        return any(path != rel and php.in_test_directories(path)
                   for name in names for path in self._php_paths.get(name, ()))

    def _rust_inline_tests(self, rel: str, code: Optional[str]) -> bool:
        """Whether a Rust file holds tests itself (rust_symbols.has_tests), from code, or from the file on disk when
        code is None (an unreadable file holds none)"""
        from ..rust_symbols import rust_symbols
        try:
            code = _code_in_hand(self.project_path, rel, code, "rust")
        except (OSError, ValueError):
            return False
        return rust_symbols(code).has_tests

    def _cpp_index(self, cpp_paths: List[str], test_styles: Dict[str, int]) -> None:
        """The C++ facts the test file index gives: the pairs of the C++ files (CppPairs), the parts of each base
        header by (directory, base stem), the majority source extension (.cpp by default and on a tie), and the
        commonest test-name form of the C++ test files (test_styles: form -> count; <stem>_test by default and on a
        tie, follow-up item 29)"""
        from ..languages import is_cpp_header, is_cpp_part
        self._cpp_paths = cpp_paths
        self._cpp_pairs = CppPairs(cpp_paths)
        parts: Dict[Tuple[str, str], List[str]] = {}
        counts: Dict[str, int] = {}
        for path in cpp_paths:
            directory, name = posixpath.split(path)
            stem, ext = posixpath.splitext(name)
            if is_cpp_part(name):
                parts.setdefault((directory, stem), []).append(path)
            elif stem.endswith("-inl") and is_cpp_header(name):
                parts.setdefault((directory, stem[:-4]), []).append(path)
            elif ext.lower() in CPP_SOURCE_SUFFIXES:
                counts[ext.lower()] = counts.get(ext.lower(), 0) + 1
        self._cpp_parts = parts
        top = max(counts.values(), default=0)
        leaders = [ext for ext, count in counts.items() if count == top]
        self._cpp_extension = leaders[0] if len(leaders) == 1 else ".cpp"
        top = max(test_styles.values(), default=0)
        leaders = [form for form, count in test_styles.items() if count == top]
        self._cpp_test_style = leaders[0] if len(leaders) == 1 else CPP_DEFAULT_TEST_NAME
