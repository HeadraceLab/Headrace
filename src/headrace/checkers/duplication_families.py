"""The per-family checks of the duplicate checker (a mixin of DuplicationChecker): the JVM, Rust, PHP, C#, Swift, C++
and R name checks and the indexes they read."""
from typing import Dict, List, Set, Tuple

from .base import is_generated, is_test_path, name_matches, normalize_rel_path, Violation
from .duplication_keys import (_cpp_function_key, _cpp_type_key, _csharp_key, _php_key, _RustCrates, _SWIFT_FILE_SCOPED,
                               parted_by_the_limit, swift_gates_exclusive, _SWIFT_GATES_TRUNCATED, _SWIFT_VISIBLE)


class _DuplicationFamilies:
    """The per-family name checks of DuplicationChecker and the indexes they read"""

    def _check_jvm(self, code: str, project_map: Dict, current: str) -> List[Violation]:
        """Java and Kotlin: the top-level types and the Kotlin top-level functions of the checked file against the
        files of other packages (see the class docstring); a generated file takes no part"""
        if is_generated(code, self.language, current):
            return []
        from ..jvm_symbols import jvm_symbols, takes_part_in_duplicates
        symbols = jvm_symbols(code, self.language)
        _, types, packages = self._tables(project_map)
        functions = self._jvm_functions

        def other_packages(files: Set[str], checked: str) -> Set[str]:
            return {path for path in files if path != checked and packages.get(path, "") != symbols.package}

        found = self._report([(t.name, t.line) for t in symbols.types if takes_part_in_duplicates(t, self.language)],
                             types, current, "class",
                             lambda name: self._skip_listed_name(name, self.JVM_COMMON_TYPE_NAMES), other_packages)
        reported: Set[str] = set()
        for function in symbols.functions:
            if function.name in reported or not takes_part_in_duplicates(function, self.language):
                continue
            # An extension function meets the plain functions of its name and those on the same receiver; a plain
            # function meets every one
            files = {path for path, receiver in functions.get(function.name, ())
                     if not function.receiver or not receiver or receiver == function.receiver}
            violations = self._report([(function.name, function.line)], {function.name: files}, current, "function",
                                      lambda name: self._skip_listed_name(name, self.JVM_COMMON_FUNCTION_NAMES),
                                      other_packages)
            if violations:
                reported.add(function.name)
                found += violations
        return sorted(found, key=lambda violation: violation.line or 0)

    def _check_rust(self, code: str, project_map: Dict, current: str) -> List[Violation]:
        """Rust: the public free functions and types of the checked file against the files of other modules or crates
        (see the class docstring); a generated file takes no part"""
        if is_generated(code, self.language, current):
            return []
        from ..rust_symbols import crate_visibility, module_verdicts, rust_symbols, takes_part_in_duplicates
        symbols = rust_symbols(code)
        functions, types, locations = self._tables(project_map)
        crate_local, item_scopes = self._rust_crate_local, self._rust_scopes
        own = _rust_location(locations, current, self.project_root)
        crates = self._rust_crates(project_map)
        if crates.test_only(current):
            return []

        # The verdicts of the file's inline modules, decided once for the file (rust_symbols.module_verdicts)
        verdicts = module_verdicts(symbols.modules)
        type_items = [t for t in symbols.types if takes_part_in_duplicates(t, verdicts)]
        function_items = [f for f in symbols.functions if takes_part_in_duplicates(f, verdicts)]
        # The names of the checked file whose items all stay within its crate (pub(crate), pub(super)): compared with
        # the files of its own package only, as are the names of another package's file that stay within that crate
        visible = {("class", t.name) for t in type_items if crate_visibility(t, verdicts) == "pub"} | \
            {("function", f.name) for f in function_items if crate_visibility(f, verdicts) == "pub"}
        local = ({("class", t.name) for t in type_items} | {("function", f.name) for f in function_items}) - visible

        def other_modules(files: Set[str], checked: str) -> Set[str]:
            return {path for path in files if path != checked and locations.get(path) != own
                    and crates.comparable(checked, path)}

        def table(kind: str, items) -> Dict[str, Set[str]]:
            """The files of each name of items, without those of other packages when either side stays within its
            crate, and without those whose items of the name sit only in modules (inline ones included) that part
            from the checked file's under mutually exclusive cfg predicates"""
            mine: Dict[str, Set[Tuple[str, ...]]] = {}
            for item in items:
                mine.setdefault(item.name, set()).add(tuple(item.scope))
            return {name: {path for path in index_of[kind].get(name, set())
                           if (not ((kind, name) in local or (kind, name, path) in crate_local)
                               or not crates.other_package(current, path))
                           and not crates.split_items(current, scopes, path,
                                                      item_scopes.get((kind, name, path), {()}))}
                    for name, scopes in mine.items()}

        index_of = {"class": types, "function": functions}
        found = self._report([(t.name, t.line) for t in type_items], table("class", type_items), current, "class",
                             lambda name: self._skip_listed_name(name, self.RUST_COMMON_TYPE_NAMES), other_modules)
        found += self._report([(f.name, f.line) for f in function_items], table("function", function_items), current,
                              "function", lambda name: self._skip_listed_name(name, self.RUST_COMMON_FUNCTION_NAMES),
                              other_modules)
        return sorted(found, key=lambda violation: violation.line or 0)

    def _check_php(self, code: str, project_map: Dict, current: str) -> List[Violation]:
        """PHP: the free functions and class-like types of the checked file against the other files that declare the
        same fully qualified name (see the class docstring); a generated file takes no part"""
        if is_generated(code, self.language, current) or self._php_test_file(project_map, current):
            return []
        from ..php_symbols import php_symbols, takes_part_in_duplicates
        symbols = php_symbols(code)
        functions, types, _ = self._tables(project_map)
        found: List[Violation] = []
        for items, index, kind, common in ((symbols.types, types, "class", self.PHP_COMMON_TYPE_NAMES),
                                           (symbols.functions, functions, "function", self.PHP_COMMON_FUNCTION_NAMES)):
            reported: Set[str] = set()
            for item in items:
                key = _php_key(item.namespace, item.name)
                if key in reported or not takes_part_in_duplicates(item, current):
                    continue
                violations = self._report([(item.name, item.line)], {item.name: index.get(key, set())}, current,
                                          kind, lambda name, common=common: (self._php_ignored(name)
                                                                             or self._skip_listed_name(name, common)),
                                          lambda files, checked: files - {checked})
                if violations:
                    reported.add(key)
                    found += violations
        return sorted(found, key=lambda violation: violation.line or 0)

    def _check_csharp(self, code: str, project_map: Dict, current: str) -> List[Violation]:
        """C#: the types of the checked file against the other files that declare the same fully qualified name and
        arity and compile together with it (see the class docstring); a generated file and test code take no part"""
        if is_generated(code, self.language, current):
            return []
        index = self._csharp_index(project_map)
        if current and index.is_test(current):
            return []
        from ..csharp_projects import different_platforms
        from ..csharp_symbols import clr_name, csharp_symbols, takes_part_in_duplicates, type_visibility
        _, types, _ = self._tables(project_map)
        public = self._csharp_public
        mine = index.project_of(current) if current else None
        seen: List = []  # the checked file's visible projects, worked out once on the first pair of two projects

        def clash(other: str, mine_public: bool, key: str) -> bool:
            """Whether the checked file's type and the other file's of one key clash: one project, or two projects of
            which one references the other with a public declaration in the referenced one"""
            theirs = index.project_of(other)
            if theirs == mine:
                # One project, unless the files lie under the folders of two different platforms (MAUI, Xamarin)
                return not different_platforms(current, other)
            if not index.compile_together(current, other):
                return False
            if not seen:
                seen.append(index.visible(current))
            # The other file's project is referenced by the checked file's, or the other way round
            return (key, other) in public if theirs in seen[0] else mine_public

        found: List[Violation] = []
        reported: Set[str] = set()
        for declared in csharp_symbols(code).types:
            if not takes_part_in_duplicates(declared, False, current):
                continue
            name = clr_name(declared)
            key = _csharp_key(declared.namespace, name)
            if key in reported or self._csharp_ignored(declared.name):
                continue
            mine_public = type_visibility(declared) == "public"
            others = {path for path in types.get(key, ()) if path != current and clash(path, mine_public, key)}
            violations = self._report([(name, declared.line)], {name: others}, current, "class",
                                      lambda _: False, lambda files, checked: files)
            if violations:
                reported.add(key)
                found += violations
        return sorted(found, key=lambda violation: violation.line or 0)

    def _check_swift(self, code: str, project_map: Dict, current: str) -> List[Violation]:
        """Swift: the file-level types of the checked file against the other files that declare the same name in the
        same module, or in a module the checked file's sees with an open, public or same-package package declaration,
        unless the #if stacks are exclusive (see the class docstring); a generated file and test code take no part. A
        file whose declaration only the limit of #if nesting parts from the checked one's has its cut named
        (_name_the_cuts_of)"""
        if is_generated(code, self.language, current):
            return []
        index = self._swift_index(project_map)
        if current and index.is_test(current):
            return []
        from ..swift_symbols import swift_symbols, takes_part_in_duplicates
        _, types, _ = self._tables(project_map)
        declarations = self._swift_types
        mine = index.module_of(current) if current else None
        symbols = swift_symbols(code)
        approximate, imported = _swift_approximate(index, current, symbols)

        not_compared: Set[str] = set()  # the files a declaration of which the limit of #if nesting alone parts

        def exclusive(first, second) -> bool:
            return swift_gates_exclusive(first, second, False)

        def clash(other: str, name: str, gates) -> bool:
            """Whether the checked file's declaration of name (with its #if stack) and the other file's clash"""
            accesses, stacks = declarations.get((name, other), (frozenset(), ()))
            if stacks and all(exclusive(gates, theirs) for theirs in stacks):
                if parted_by_the_limit(gates, stacks, _SWIFT_GATES_TRUNCATED, exclusive) and meets(other, accesses):
                    not_compared.add(other)
                return False
            return meets(other, accesses)

        def meets(other: str, accesses) -> bool:
            """Whether the checked file sees a declaration of the other file with these access levels"""
            if index.module_of(other) == mine or index.compile_together(current, other):
                return True
            if not index.sees(current, other):
                return False
            if approximate and index.module_name(index.owner(other)) not in imported:
                return False
            if accesses & _SWIFT_VISIBLE:
                return True
            if "package" not in accesses:
                return False
            return index.same_package(current, other)

        found: List[Violation] = []
        reported: Set[str] = set()
        for declared in symbols.types:
            if not takes_part_in_duplicates(declared, False, current) or declared.access in _SWIFT_FILE_SCOPED:
                continue
            name = declared.name
            if name in reported or self._swift_ignored(name):
                continue
            others = {path for path in types.get(name, ()) if path != current and clash(path, name, declared.gates)}
            violations = self._report([(name, declared.line)], {name: others}, current, "class",
                                      lambda _: False, lambda files, checked: files)
            if violations:
                reported.add(name)
                found += violations
        self._name_the_cuts_of(not_compared, project_map)
        return sorted(found, key=lambda violation: violation.line or 0)

    def _name_the_cuts_of(self, others: Set[str], project_map: Dict) -> None:
        """Hand the check in hand the record of the cut at the limit of #if nesting that each of others keeps on its scan
        entry (FileInfo.cuts; the row "#if depth" of budgets.TABLE): the checked file's declaration of the same name was
        not compared with the one there, and a budget reached is named in the result that omits the comparison (the
        designer's objection of 2026-12-24 to Told 11). The one record of the cut, in its own words, so a result that
        names it already names it once. A file exempt from this check is no partner, limit or not"""
        others = {path for path in others if self.exempt_from is None or not self.exempt_from(path, "duplication")}
        if not others:
            return
        from ..result_notes import Cut, cut  # lazy, as the family readers of this module
        for entry in project_map.get("files") or []:
            if isinstance(entry, dict) and normalize_rel_path(entry.get("path", "")) in others:
                for record in map(Cut.from_entry, entry.get("cuts") or ()):
                    if record.rule == "#if depth":
                        cut(record)

    def _check_cpp(self, code: str, project_map: Dict, current: str) -> List[Violation]:
        """C++: the types, free functions and out-of-line methods of the checked file that take part
        (cpp_symbols.takes_part_in_duplicates) against the other files that define the same key (a type's qualified
        name, a class template's with its parameter count; a function's qualified name, or an extern "C" function's
        unqualified one, with its parameter count), unless the two #if stacks are exclusive
        (cpp_symbols.cpp_gates_exclusive); reported with the unqualified name (see the class docstring). A generated
        file, a vendored file (source_walk.is_cpp_vendored_path, read here rather than through a copy of the list)
        and test code (by its path or its content: a test head or an include of a test framework) take no part. A file
        whose records of a key only the limit of #if nesting parts from the checked one has its cut named
        (_name_the_cuts_of)"""
        from .. import source_walk
        if is_generated(code, self.language, current) or source_walk.is_cpp_vendored_path(current):
            return []
        from ..cpp_symbols import (GATES_TRUNCATED, cpp_gates_exclusive, cpp_symbols, includes_test_framework,
                                   takes_part_in_duplicates)
        symbols = cpp_symbols(code)
        if any(function.kind == "test" for function in symbols.functions) or includes_test_framework(
                f"{item.kind}:{item.path}" for item in symbols.includes):
            return []
        _, types, _ = self._tables(project_map)
        functions = self._index(project_map)
        stacks = self._cpp_gates
        not_compared: Set[str] = set()  # the files a record of which the limit of #if nesting alone parts

        def clash(other: str, key: str, gates) -> bool:
            """Whether the checked file's record of key (with its #if stack) and the other file's clash: not when
            every #if stack of the other file's records of key is exclusive with it"""
            theirs = stacks.get((key, other), ((),))
            if not all(cpp_gates_exclusive(gates, stack) for stack in theirs):
                return True
            if parted_by_the_limit(gates, theirs, GATES_TRUNCATED, cpp_gates_exclusive):
                not_compared.add(other)
            return False

        candidates: List[Tuple[int, str, str, str, object]] = []
        for declared in symbols.types:
            if takes_part_in_duplicates(declared, False, current):
                candidates.append((declared.line, "class", _cpp_type_key(declared), declared.name, declared.gates))
        for function in symbols.functions:
            if takes_part_in_duplicates(function, False, current):
                candidates.append((function.line, "function", _cpp_function_key(function), function.name,
                                   function.gates))
        found: List[Violation] = []
        reported: Set[Tuple[str, str]] = set()
        for line, kind, key, name, gates in sorted(candidates, key=lambda item: item[0]):
            if (kind, key) in reported or self._cpp_ignored(name):
                continue
            table = types if kind == "class" else functions
            others = {path for path in table.get(key, ()) if path != current and clash(path, key, gates)}
            violations = self._report([(name, line)], {name: others}, current, kind, lambda _: False,
                                      lambda files, checked: files)
            if violations:
                reported.add((kind, key))
                found += violations
        self._name_the_cuts_of(not_compared, project_map)
        return found

    def _check_r(self, code: str, project_map: Dict, current: str) -> List[Violation]:
        """R: the top-level functions (kinds function and generic) of the checked file against the other R files of
        its namespace: its sub-project (a package's R/ files are one namespace, a later definition replacing the
        first, and the package's other files another) or, for a file in no sub-project, the loose set (design 8); a
        standalone Shiny application (r_shiny_app) is a namespace of its own outside a package's R/. Test files,
        generated files and the files a package's .Rbuildignore leaves out take no part; duplication.ignore
        applies"""
        if is_generated(code, self.language, current):
            return []
        from ..r_symbols import r_symbols
        groups, index, ignored = self._r_namespaces(project_map)
        if current in ignored:
            return []
        own = groups(current)
        defs = [(f.name, f.line) for f in r_symbols(code, current).functions
                if f.top_level and f.kind in ("function", "generic")]
        table = {name: {path for path in index.get(name, ()) if path != current and groups(path) == own}
                 for name, _ in defs}
        return self._report(defs, table, current, "function", self._cpp_ignored, lambda files, checked: files)

    def _r_namespaces(self, project_map: Dict):
        """(the namespace of a path: its sub-project, None for the loose set, with whether it is package code and,
        outside a package's R/, its Shiny application directory; top-level function name -> the R files defining it
        that take part; the build-ignored paths), built once per files list"""
        from ..r_packages import RPackageIndex, is_r_path, project_r_packages
        files = project_map.get("files") or []
        cached = getattr(self, "_r_cache", None)
        if cached is not None and cached[0] is files and cached[1] == len(files):
            return cached[2]
        model = project_r_packages(project_map, self.project_root)
        packages = RPackageIndex(model, files)
        ignored = {str(path) for record in (model.get("subprojects") or {}).values()
                   for path in record.get("build_ignored") or ()}
        index: Dict[str, Set[str]] = {}
        apps = r_shiny_apps(normalize_rel_path(str(entry.get("path", ""))) for entry in files if isinstance(entry, dict))
        for entry in files:
            path = normalize_rel_path(str(entry.get("path", ""))) if isinstance(entry, dict) else ""
            if not path or not is_r_path(path) or entry.get("generated") or path in ignored or is_test_path(path):
                continue
            for name in entry.get("top_level_functions") or ():
                index.setdefault(str(name), set()).add(path)
        def namespace(path: str):
            code = packages.is_package_code(path)
            return packages.subproject_of(path), code, None if code else r_shiny_app(path, apps)

        result = (namespace, index, ignored)
        self._r_cache = (files, len(files), result)
        return result

    def _cpp_ignored(self, name: str) -> bool:
        """Whether a C++ unqualified name matches a duplication.ignore pattern, case-sensitively"""
        return any(name_matches(pattern, name) for pattern in self.ignore)

    def _swift_ignored(self, name: str) -> bool:
        """Whether a Swift type name matches a duplication.ignore pattern, case-sensitively"""
        return any(name_matches(pattern, name) for pattern in self.ignore)

    def _swift_index(self, project_map: Dict):
        """The SwiftModuleIndex of the scan results' module model (swift_packages.project_swift_packages: their
        swift_packages, or the model over the manifests on disk under the project root; built once per model, or per
        files list when the model comes from disk); without a project root and a model, an index of no module, in
        which every file belongs to one implicit module and only the Swift path rule makes a file test code"""
        from .. import swift_packages
        model = project_map.get("swift_packages") if isinstance(project_map, dict) else None
        files = (project_map.get("files") if isinstance(project_map, dict) else None) or []
        key = model if isinstance(model, dict) else files
        cached = self._swift_cache
        if cached is not None and cached[0] is key and (key is model or cached[1] == len(files)):
            return cached[2]
        if not isinstance(model, dict):
            model = swift_packages.project_swift_packages(project_map, self.project_root) \
                if self.project_root is not None else swift_packages.empty_swift_package_model()
        index = swift_packages.SwiftModuleIndex(model, files, project_map.get("imports"))
        self._swift_cache = (key, len(files), index)
        return index

    def _csharp_ignored(self, name: str) -> bool:
        """Whether a C# type name (without its arity) matches a duplication.ignore pattern, case-sensitively"""
        return any(name_matches(pattern, name) for pattern in self.ignore)

    def _csharp_index(self, project_map: Dict):
        """The CsharpProjectIndex of the scan results' csharp_projects (built once per model); without them an index
        of no project, in which every file belongs to one implicit project and only the C# path rule makes a file
        test code"""
        from .. import csharp_projects
        model = project_map.get("csharp_projects") if isinstance(project_map, dict) else None
        cached = self._csharp_cache
        if cached is None or cached[0] is not model:
            cached = self._csharp_cache = (model, csharp_projects.CsharpProjectIndex(model))
        return cached[1]

    def _php_ignored(self, name: str) -> bool:
        """Whether a PHP name matches a duplication.ignore pattern, without regard to the case of ASCII letters (as
        PHP names are compared, php_lower)"""
        from ..php_syntax import php_lower  # lazy (tests/test_split_d.py)
        lowered = php_lower(str(name))
        return any(name_matches(php_lower(pattern), lowered) for pattern in self.ignore)

    def _php_index(self, project_map: Dict):
        """The autoload index of the scan results' Composer packages, for their autoload-dev paths: over their
        php_packages, or the composer.json files on disk under the project root when they carry none (built once per
        project_map)"""
        from ..php_packages import PhpPackageIndex, project_php_packages
        files = project_map.get("files") or []
        cached = self._php_cache
        if cached is not None and cached[0] is files and cached[1] == len(files):
            return cached[2]
        index = PhpPackageIndex(project_php_packages(project_map, self.project_root))
        self._php_cache = (files, len(files), index)
        return index

    def _php_test_file(self, project_map: Dict, path: str) -> bool:
        """Whether a PHP file lies in the autoload-dev paths of its Composer packages (a test file, see the class
        docstring)"""
        return bool(path) and self._php_index(project_map or {}).in_test_directories(normalize_rel_path(path))

    def _rust_crates(self, project_map: Dict) -> "_RustCrates":
        """The crates of the scan results for Rust duplicate detection (built once per project_map, see _RustCrates)"""
        files = project_map.get("files") or []
        cached = self._rust_cache
        if cached is not None and cached[0] is files and cached[1] == len(files):
            return cached[2]
        crates = _RustCrates(project_map, self.project_root)
        self._rust_cache = (files, len(files), crates)
        return crates

    def _skip_listed_name(self, name: str, common: Set[str]) -> bool:
        """Whether a name is left out: it matches a duplication.ignore pattern, or skip_common_names is on and it is
        one of common (the Java and Kotlin, Rust and PHP checks)"""
        if any(name_matches(pattern, name) for pattern in self.ignore):
            return True
        return self.skip_common_names and name in common


# The files that make a directory a standalone Shiny application: app.R, or server.R and ui.R together
SHINY_APP_FILE, SHINY_SPLIT_FILES = "app.R", ("server.R", "ui.R")


def r_shiny_apps(paths) -> Set[str]:
    """The directories ("" for the root) of the paths that are standalone Shiny applications: those holding app.R,
    or both server.R and ui.R"""
    import posixpath
    held: Dict[str, Set[str]] = {}
    for path in paths:
        directory, name = posixpath.split(path)
        if name == SHINY_APP_FILE or name in SHINY_SPLIT_FILES:
            held.setdefault(directory, set()).add(name)
    return {directory for directory, names in held.items()
            if SHINY_APP_FILE in names or names.issuperset(SHINY_SPLIT_FILES)}


def r_shiny_app(path: str, apps: Set[str]):
    """The nearest directory above path that is a Shiny application of apps, None for none"""
    import posixpath
    if not apps:
        return None
    directory = posixpath.dirname(path)
    while True:
        if directory in apps:
            return directory
        if not directory:
            return None
        directory = posixpath.dirname(directory)


def _rust_location(locations: Dict, current: str, project_root) -> Tuple[str, str]:
    """The (crate, module) of the checked Rust file: from the tables, else worked out from project_root, else the
    module its path gives (part of _check_rust)"""
    own = locations.get(current)
    if own is None:
        from ..rust_symbols import module_path, rust_locations
        own = (rust_locations(project_root, [current]).get(current) if project_root is not None
               else None) or ("", module_path(current))
    return own


def _swift_approximate(index, current: str, symbols) -> Tuple[bool, Set[str]]:
    """(whether the checked Swift file's module visibility is an approximation, the modules it imports) (part of
    _check_swift)"""
    # An implicit module's visibility is an approximation (B-9), and so is an Xcode target's below a package (it
    # sees what an app folder of its place sees): across modules it is compared only with the modules its file
    # imports. An Xcode target of an Xcode-only repository is compared with every module it sees, as the
    # Xcode-only folder modules are (parity with them, design 2026-11-06)
    kind = index.module_kind(index.owner(current)) if current else ""
    approximate = kind == "implicit" or (kind == "xcode_target" and index.package_of(current) is not None)
    return approximate, {item.module for item in symbols.imports}
