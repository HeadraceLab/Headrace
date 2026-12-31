"""The import classification of the dependency checker (a mixin of DependencyChecker): the resolution context of a
project (dependency_context), and whether an import is external or names project files, with the files it may name."""
import ast
import posixpath
from typing import Callable, Dict, FrozenSet, Iterable, List, Optional, Tuple

from .base import decode_python_source, normalize_rel_path, parse_python, Violation
from .package_names import (NOT_GIVEN, ModuleBindings, NamesNotGiven, PartOfNames, current_operation, module_bindings,
                            operation_memo, package_names, read_project_file)
from .dependency_context import LOADS, LOOKS_FOR, TAKES, OfferedContext, Place, _file_stamp, _ImportContext
from ..go_modules import go_package_dir, is_go_external
from ..language_table import DISK_INDEX_FAMILIES as TABLE_DISK_INDEX_FAMILIES, language_family_row
from ..languages import PYTHON_SUFFIXES, language_family


# The files of a project_map without any (one object, so the context cache below can recognize it)
_NO_FILES: tuple = ()
# Extensions tried when resolving JS/TS relative imports
JS_RESOLVE_EXTENSIONS = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts")


# The language families whose imports resolve through an index of the project's files and build files (the JVM
# package index, the Rust crate model, the PHP autoload index, the C# project index, the Swift module index, the C++
# project index, the R package index; sync.FAMILY_INDEXES says how each is built): with a scope, that index comes
# from the files on disk (the resolution given) and is built again whenever their disk signature changes (a subset the
# table of languages names)
DISK_INDEX_FAMILIES = TABLE_DISK_INDEX_FAMILIES


# The file of a Python package
PACKAGE_INIT = "__init__.py"


class _DependencyClassify:
    """The classification methods of DependencyChecker: external imports, the context and the candidate files"""

    def _is_external(self, ctx: _ImportContext, importer: str, names: List[str], language: str,
                     own_package: str = "", aliases: Optional[List[List[str]]] = None) -> bool:
        """Whether an import resolves outside the project (when the project's files are unknown, every such import
        counts as external). Python: it resolves to no project file, and its top-level name is not a directory or
        module at the project root or directly under src/. JS/TS: it reaches no project file, neither through the
        resolver nor as a path under the project root or src/ (the candidates of a bare specifier); a project directory
        that merely shares the package's name does not make the import the project's own. Go: the import path lies under
        none of the project's module paths (whether or not the project's files are known). Java and Kotlin: the import
        lies under no package of the project (the importer's own package, own_package, counts as one) or under the
        standard library (sync.JvmPackageIndex.is_external). Rust: the path is none of the project's own (crate::,
        self::, super::, a child module, a name the file declares, or a crate of the project; see
        rust_crates.RustModuleIndex.is_external). PHP: the name lies under no prefix of the project's Composer packages
        and reaches no project file (php_packages.PhpPackageIndex.is_external). C#: the using's namespace is declared
        exactly by no file the importer sees and is neither the RootNamespace or AssemblyName of a project it sees nor a
        .-segment prefix of one (a using static or an alias: resolution finds no file of its type and no such file
        declares the type's namespace exactly; csharp_projects.CsharpProjectIndex.is_external). Swift: no target of a
        scanned package and no Xcode-only directory module of exactly the module's name holds a .swift file
        (swift_packages.SwiftModuleIndex.is_external). R: the package (names[0], the compared name) is no package
        sub-project of the repository (r_packages.RPackageIndex.is_external). A JS/TS import that a workspace name
        or an alias gives a path (js_workspaces, js_aliases) is judged as written, by the rule above without them:
        forbidden_packages keeps holding for it, beside the layer rule. The family's index answers where the table
        says so (imports_by_own_index: _is_external_<family>), the path rule is the families' whose imports are paths
        (imports_as_paths)."""
        family = language_family_row(language)
        if family is not None and family.imports_by_own_index:
            return getattr(self, f"_is_external_{family.name}")(ctx, importer, names, own_package, aliases)
        if not ctx.known:
            return True
        declared = ctx.resolution.js_workspaces.reads
        python = importer.endswith(PYTHON_SUFFIXES)
        for name in names:
            # forbidden_packages does not read what the rules file states of Python's start: an absolute Python import is
            # judged by the answer without it (row C07-5, K3)
            found = (ctx.python_places.own(importer, name) if python and not name.startswith(".")
                     else ctx.resolver.resolve(importer, name))
            if not declared(name, importer) and found in ctx.files:
                return False
        if family is not None and family.imports_as_paths:
            return not any(candidate in ctx.files for name in names
                           for candidate in self._js_candidates(ctx, importer, name, workspaces=False))
        return not ctx.python_places.at_the_top(names[-1].split(".")[0])

    # Each family's index of what is external (_is_external, for the families whose row has imports_by_own_index):
    # the compared name names[0], with the arguments the family's index takes

    @staticmethod
    def _is_external_go(ctx: _ImportContext, importer: str, names: List[str], own_package: str, aliases) -> bool:
        return is_go_external(names[0], ctx.go_modules, importer, ctx.resolution.go_links)

    @staticmethod
    def _is_external_jvm(ctx: _ImportContext, importer: str, names: List[str], own_package: str, aliases) -> bool:
        return ctx.resolution.jvm_packages.is_external(names[0], own_package, importer)

    @staticmethod
    def _is_external_rust(ctx: _ImportContext, importer: str, names: List[str], own_package: str, aliases) -> bool:
        return ctx.resolution.rust_crates.is_external(names[0], importer)

    @staticmethod
    def _is_external_php(ctx: _ImportContext, importer: str, names: List[str], own_package: str, aliases) -> bool:
        return ctx.resolution.php_packages.is_external(names[0], importer)

    @staticmethod
    def _is_external_csharp(ctx: _ImportContext, importer: str, names: List[str], own_package: str, aliases) -> bool:
        return ctx.resolution.csharp_projects.is_external(names[0], importer, aliases)

    @staticmethod
    def _is_external_swift(ctx: _ImportContext, importer: str, names: List[str], own_package: str, aliases) -> bool:
        return ctx.resolution.swift_packages.is_external(names[0], importer)

    @staticmethod
    def _is_external_r(ctx: _ImportContext, importer: str, names: List[str], own_package: str, aliases) -> bool:
        # R's index takes a package reference in the form the scan records it (package:<name>)
        return ctx.resolution.r_packages.is_external(f"package:{names[0]}", importer)

    @staticmethod
    def _is_external_cpp(ctx: _ImportContext, importer: str, names: List[str], own_package: str = "",
                         aliases=None) -> bool:
        # The C++ index's answer for names[0]: DependencyChecker.forbidden_package passes the include as given (local:x,
        # system:x, "x", <x>); _is_external passes the first name it was given. _package_violations asks it through this
        # function too (_import_names_cpp: the include as given, the importer)
        return ctx.resolution.cpp_projects.is_external(names[0], importer)

    # ---------- Resolution and classification ----------

    def _violations(self, file_path, current_layer, forbidden, found) -> List[Violation]:
        from .layer_pair import layer_violation  # the finding with its pair of layers (W8, B1)
        violations, seen = [], set()
        for line, layer, module, *tail in found:
            if layer not in forbidden or (line, layer) in seen:
                continue
            seen.add((line, layer))
            violations.append(layer_violation(file_path, line, current_layer, layer, module, *tail))
        return violations

    def _context(self, project_map: Optional[Dict], importer: Optional[str] = None, tree: Optional[ast.Module] = None):
        """The resolution context of the scan results. importer: the file whose imports are asked about; it counts as a file of
        the project, at its path, whether or not it is on the disk yet, so a file that the scan does not list has a context of
        its own, used for this check operation alone. tree: the syntax tree of the text that is checked at that path (Python);
        the names the file gives are read from it (OfferedContext). Scan results without files (nothing is known of the
        project) stay as they are"""
        ctx = self._context_of_scan(project_map)
        if not importer or not ctx.known:
            return ctx
        path = importer if importer in ctx.files else normalize_rel_path(importer)
        if path and path not in ctx.files:
            memo = operation_memo(ctx, "offered")
            held = memo.get(path) if memo is not None else None
            if held is None:
                held = _ImportContext(ctx.files | {path}, ctx.resolution)
                if memo is not None:
                    memo.clear()  # one at a time: each holds the list of the project's files
                    memo[path] = held
            ctx = held
        return ctx if tree is None or not path else OfferedContext(ctx, path, tree)

    def _context_of_scan(self, project_map: Optional[Dict]) -> _ImportContext:
        files = (project_map or {}).get("files") or _NO_FILES
        modules = (project_map or {}).get("go_modules")
        if not isinstance(modules, dict):
            modules = None
        # A scope leaves files out of the scan results: the index of a disk-index family (the JVM package index, the
        # Rust crate model, the PHP autoload index) then comes from the context given, which covers every source and
        # build file of that family in the project (every Java and Kotlin file, every Rust file and Cargo.toml, every
        # PHP file and composer.json), and is built again when those files change on disk (paths alone cannot extend
        # the index, so without a resolution the index of the scan results is kept). The families of the set (and the
        # checker's): with a scope, each disk-index one takes the given index (7.1)
        families = {language_family(name) for name in self.languages} | {language_family(self.language)}
        # (and the JS workspaces, whose packages outside the scope the scan results do not know)
        scoped = (set(families) & (set(DISK_INDEX_FAMILIES) | {"js"})
                  if self.project_files is not None and self.resolution is not None else set())
        signature = self.disk_signature() if scoped and self.disk_signature is not None else None
        cached = self._context_cache
        if (cached is not None and cached[0] is files and cached[1] == len(files) and cached[3] is modules
                and cached[4] == signature):
            return cached[2]
        paths = [f.get("path", "") for f in files if isinstance(f, dict)]
        if self.project_files is not None:
            paths.extend(self.project_files())
        from ..sync import ResolutionContext
        fallback = []

        def given() -> ResolutionContext:
            """The resolution context given to the checker (built once per call, only when it is needed)"""
            if not fallback:
                resolution = self.resolution() if callable(self.resolution) else self.resolution
                fallback.append(resolution if resolution is not None else ResolutionContext())
            return fallback[0]

        resolution = self._resolution(project_map or {}, files, families, scoped, given)
        ctx = _ImportContext(paths, resolution)
        # Hold a reference to the files list (and the Go modules) itself, so the identity comparison cannot hit a
        # recycled object that reuses the id
        self._context_cache = (files, len(files), ctx, modules, signature)
        return ctx

    def _as_git_holds(self, ctx: _ImportContext) -> _ImportContext:
        """The context by which the layers of a Python file's imports are judged: ctx, and in the check of a commit ctx
        without the project's files that git neither tracks nor lists (on_no_side). Such a file is no part of the commit, and
        check <directory>, which reads .gitignore, does not know it either"""
        if isinstance(ctx, OfferedContext):  # asked once for all files; the text that is checked goes with it
            held = self._as_git_holds(ctx.kept)
            return ctx if held is ctx.kept else OfferedContext(held, ctx.path, ctx.tree)
        if ctx.as_git_holds is None:
            left = self.on_no_side(ctx.files) if self.on_no_side is not None else frozenset()
            held = ctx
            if left and left != ctx.files:
                held = _ImportContext(ctx.files - left, ctx.resolution)
            ctx.as_git_holds = held
        return ctx.as_git_holds

    def _resolution(self, project_map: Dict, files, families, scoped, given: Callable):
        """The resolution context of _context_of_scan, every index built through sync.RESOLUTION_INDEXES: a disk-index family
        from the scan results (their model, otherwise, for a family of the project's languages, the build files of the
        context given), or, without files or for a scoped family, the context given's own; the Go modules from the
        scan results, otherwise from _fallback_go_modules (GO_INDEX); the JS workspaces as a disk-index family's index
        (js_workspaces.js_index_of_scan). go_links: the scan results' declared Go links,
        otherwise, for Go modules the scan results do not carry, those of the context given"""
        from ..go_modules import project_go_links
        from ..sync import RESOLUTION_INDEXES, ResolutionContext
        fields = {}
        for family, index in RESOLUTION_INDEXES.items():
            if family == "go":
                fields[index.field] = index.of_scan(
                    project_map, files, lambda: ResolutionContext(go_modules=self._fallback_go_modules(given)))
            elif files and family not in scoped:
                fields[index.field] = index.of_scan(
                    project_map, files,
                    (lambda field=index.field: getattr(given(), field)) if family in families else None)
            else:
                fields[index.field] = getattr(given(), index.field)
        links = project_go_links(project_map, None)
        if links is None and fields["go_modules"] and not isinstance(project_map.get("go_modules"), dict):
            links = given().go_links
        # what the rules file states: the scan results' (none stated: no such key), else the context's given
        start = project_map.get("python_start") if files else given().python_start
        return ResolutionContext(go_links=links, python_start=start, **fields)

    def _fallback_go_modules(self, given: Callable) -> Dict[str, str]:
        """The Go modules given to the checker (go_modules, otherwise those of the resolution context given), for scan
        results that carry none (a checker whose project languages hold Go reads them)"""
        if "go" not in {language_family(name) for name in self.languages} | {language_family(self.language)}:
            return {}
        if self.go_modules is None:
            return dict(given().go_modules)
        modules = self.go_modules() if callable(self.go_modules) else self.go_modules
        return dict(modules or {})

    def _classify_choices(self, ctx, importer, choices, language) -> str:
        """The layer of a Python import with candidate modules, the preferred one first (from pkg import name:
        pkg.name, then pkg; one candidate for import pkg and for a star import):
        a. pkg.name resolves to a project file: that file decides (its layer, unknown when it is in no layer);
        b. otherwise pkg resolves to a module file (pkg.py): that file decides, name can only be a member of it;
        c. otherwise pkg resolves to a package (pkg/__init__.py): when pkg/name/ is a directory that holds project
           files, its directory form pkg/name/__init__.py (built from the package's own path) decides; when the name
           is a member of that file (_is_package_member), the file decides; when it is a module that is not written
           yet, the derived path of pkg.name does; the file decides when no layer pattern matches either path; when
           git did not give the package's file (a check of staged content) and the two lie in different layers, the
           layer is unknown: no finding rests on names that were not read;
        d. otherwise (no candidate resolves): the candidate paths derived from the candidates, in their order; for a
           candidate that names an existing directory without __init__.py, its directory form only."""
        member = choices[0]
        target = self._project_file(ctx, importer, member)
        if target is not None:
            return self._get_layer(target)
        for module in choices[1:]:
            holder = self._project_file(ctx, importer, module)
            if holder is None:
                continue
            if posixpath.basename(holder) == PACKAGE_INIT:
                name = member.rpartition(".")[2]
                directory = posixpath.join(posixpath.dirname(holder), name)
                if directory in ctx.directories:
                    # c.1: a sub-package directory, judged by its directory form (D1.5, RL6)
                    layer = self._get_layer(f"{directory}/{PACKAGE_INIT}")
                else:
                    given = self._is_package_member(ctx, holder, name)
                    layer = "unknown" if given else self._derived_layer(ctx, importer, member, language)
                    if given is None and layer not in ("unknown", self._get_layer(holder)):
                        return "unknown"
                if layer != "unknown":
                    return layer
            return self._get_layer(holder)
        for module in choices:
            # d: an existing directory without __init__.py is judged by its directory form (Addendum 11)
            directories = self._directory_forms(ctx, importer, module)
            layer = (next((found for found in map(self._get_layer, directories) if found != "unknown"), "unknown")
                     if directories else self._derived_layer(ctx, importer, module, language))
            if layer != "unknown":
                return layer
        return "unknown"

    def _places_above(self, ctx: _ImportContext, importer: str, choices: List[str], target: bool = False) -> List[Place]:
        """The places that the directories above the importing file give an absolute Python import, beside the answer of
        _classify_choices, which stays (the designer, 2026-12-28: without a statement, a directory above the importing file is
        where Python itself starts): one for each start (PythonPlaces.starts) that holds a file of a reading, judged within
        that start alone as _classify_choices judges it, or else the directory that the first reading names. The file that
        main's own answer judged is not judged again, and the importing file is no import of its own. Where neither main nor a
        start gives a file or such a directory, the module is not written: one for each start in which its first name stands
        (starts_of_unwritten), but for a start in which that name is the importing file and nothing else. target: the readings
        are those of a dotted target given to check_dependency (target_choices); a start in which it names a directory without
        an __init__.py reads it as the import of that directory
        (_names_a_directory)"""
        places = ctx.python_places
        if not ctx.known or not places.asks_above(importer, choices):
            return []
        main = next((file for file in (self._project_file(ctx, importer, module) for module in choices) if file is not None), None)
        found, written = [], main is not None
        for start in places.starts(importer):
            file, place = self._written_at(ctx, start, choices, target)
            written = written or place is not None
            if place is not None and (file is None or file not in (main, importer)):
                found.append(place)
        if written:
            return found
        return [self._place_of_unwritten(ctx, start, choices) for start in places.starts_of_unwritten(importer, choices)]

    def _written_at(self, ctx: _ImportContext, start: str, choices: List[str],
                    target: bool = False) -> Tuple[Optional[str], Optional[Place]]:
        """The file that one start gives an import, None for a directory alone, and the place it is judged by; no place where
        the start gives neither"""
        number, file = next(((number, file) for number, module in enumerate(choices)
                             for file in [ctx.python_places.file_in(start, module)] if file is not None), (0, None))
        directory = posixpath.join(start, choices[0].replace(".", "/"))
        if file is not None and not (target and number and directory in ctx.directories):
            return file, self._place_of_file(ctx, start, file, directory if number else None)
        if directory in ctx.directories:
            return None, Place(start, TAKES, directory, self._get_layer(f"{directory}/{PACKAGE_INIT}"))
        return None, None

    def _place_gone(self, ctx: _ImportContext, importer: str, choices: List[str], named: Iterable[str]) -> Optional[Place]:
        """The first place above the importing file that is judged where nothing is stated (_places_above; one that is not
        written only where it has a layer) and that the statement of the rules file, which decides this import, does not
        give; None where there is none. named: files that are not looked for, since the line names them"""
        kept = set(named)
        for root in ctx.python_places.decided_roots(importer, choices):
            place = self._written_at(ctx, root, choices)[1] or self._place_of_unwritten(ctx, root, choices)
            kept.add(place.path)
        return next((place for place in self._judged_above(ctx, importer, choices) if place.path not in kept), None)

    def _judged_above(self, ctx: _ImportContext, importer: str, choices: List[str]) -> List[Place]:
        """The places above the importing file that are judged with nothing stated"""
        return [place for place in self._places_above(ctx.without_statement, importer, choices)
                if place.does != LOOKS_FOR or place.layer != "unknown"]

    def _place_of_unwritten(self, ctx: _ImportContext, start: str, choices: List[str]) -> Place:
        """The place, below one start, of an import that no file is written for: step d of _classify_choices, the first reading
        with a layer. The path is that of the module as the import writes it, where that lies in the same layer"""
        places = []
        for module in choices:
            path = posixpath.join(start, module.replace(".", "/"))
            places.append(Place(start, TAKES, path, self._get_layer(f"{path}/{PACKAGE_INIT}")) if path in ctx.directories
                          else self._unwritten_place(start, path))
        place = next((each for each in places if each.layer != "unknown"), places[-1])
        written = places[-1]
        return written if written.does == LOOKS_FOR and written.layer == place.layer else place

    def _place_of_file(self, ctx: _ImportContext, start: str, file: str, member: Optional[str]) -> Place:
        """The place of a file that a start gives an import; member: the path (without extension) of the name imported from
        the module file, None where the file is that name's own. Steps a to c of _classify_choices, within the start"""
        own = Place(start, LOADS, file, self._get_layer(file))
        if member is None or posixpath.basename(file) != PACKAGE_INIT:
            return own
        if member in ctx.directories:
            place = Place(start, TAKES, member, self._get_layer(f"{member}/{PACKAGE_INIT}"))
        else:
            given = self._is_package_member(ctx, file, posixpath.basename(member))
            place = own if given else self._unwritten_place(start, member)
            if given is None and place.layer not in ("unknown", own.layer):
                return own._replace(layer="unknown")  # git did not give the package's file: no finding rests on it
        return place if place.layer != "unknown" else own

    def _unwritten_place(self, start: str, path: str) -> Place:
        """The place of a module that is not written at path (without extension): the first of its two files that a layer
        pattern matches"""
        files = [f"{path}.py", f"{path}/{PACKAGE_INIT}"]
        file = next((each for each in files if self._get_layer(each) != "unknown"), files[0])
        return Place(start, LOOKS_FOR, file, self._get_layer(file))

    @staticmethod
    def _tail(ctx: _ImportContext, importer: str, module: str, place: Place) -> str:
        """The tail of the message of a finding that rests on a place above the importing file"""
        from .layer_pair import started
        name = module.split(".")[0]
        why, with_roots = ctx.python_places.undecided(importer, name)
        return started(place.start, place.does, place.path, name, with_roots, why)

    def _directory_forms(self, ctx: _ImportContext, importer: str, module: str) -> List[str]:
        """The directory forms (<dir>/__init__.py) among the paths derived from a Python module whose directory holds
        project files: the module names an existing directory without an __init__.py of its own"""
        return [path for path in self._candidates(ctx, importer, module, "python")
                if path.endswith("/" + PACKAGE_INIT) and posixpath.dirname(path) in ctx.directories]

    def _names_a_directory(self, ctx: _ImportContext, importer: str, choices: List[str]) -> bool:
        """Whether a dotted Python target given to check_dependency (choices: target_choices) names a directory that
        holds project files and has no __init__.py of its own: the directory below the package the part before its
        last name resolves to, or a directory of the target's derived paths. The target is then answered as the
        import of it (import <target>), not as a from import (RL6)"""
        if len(choices) < 2 or self._project_file(ctx, importer, choices[0]) is not None:
            return False
        holder = self._project_file(ctx, importer, choices[1])
        if holder is not None and posixpath.basename(holder) == PACKAGE_INIT:
            return posixpath.join(posixpath.dirname(holder), choices[0].rpartition(".")[2]) in ctx.directories
        return bool(self._directory_forms(ctx, importer, choices[0]))

    def _is_package_member(self, ctx: _ImportContext, init_path: str, name: str) -> Optional[bool]:
        """Whether a name imported from a package is one its __init__.py gives, so that this file is what the import
        depends on (asked when <package>/<name>/ is no directory that holds project files): True when the package
        gives the name (package_names: __init__.py binds it at module level other than by importing its own submodule
        of that name, or a star import of a project module gives it) or can give any name (a module-level
        __getattr__, a star import that leaves the project, a file that cannot be read or parsed), and False when it
        gives no such name (a module or sub-package that is not written yet), when the checker has no project root, or
        when the __init__.py no longer exists. None when it is not known, since git did not give a file of the package in
        a check of staged content (package_names.PartOfNames). Each file is read once per context, and the files read are
        checked for change once per check operation (RF9); one git did not give is asked for again in the next"""
        if self.project_root is None:
            # No root, no file to read: the name counts as not bound (RL4)
            return False
        names = self._names_given(ctx, init_path)
        if names is None or name in names:
            return True
        return None if isinstance(names, PartOfNames) else False

    def _names_given(self, ctx, init_path: str) -> Optional[FrozenSet[str]]:
        """The names a package gives (package_names), kept with the context of the project's files. Where the text that is
        checked (OfferedContext) is that of a file these names are read from, and it binds other names than the disk's, they are
        worked out again from the text, for this check alone"""
        reads, names, _ = self._names_kept(ctx.kept, init_path)
        if not isinstance(ctx, OfferedContext) or all(path != ctx.path for path, _ in reads):
            return names
        if init_path not in ctx.package_names:
            held = ctx.kept.module_bindings.get(ctx.path)
            same = held is not None and held[0] is not None and held[1] == ctx.bindings

            def bindings_of(path: str):
                try:
                    return ctx.bindings if path == ctx.path else self._module_bindings(ctx.kept, path)
                except NamesNotGiven:
                    return NOT_GIVEN
            ctx.package_names[init_path] = names if same else package_names(
                init_path, bindings_of, lambda importer, module: self._project_file(ctx, importer, module), ctx.files)
        return ctx.package_names[init_path]

    def _names_kept(self, ctx: _ImportContext, init_path: str) -> tuple:
        """(the files read with their stamps, the names, the operation they were last checked for change in) of a package, from
        the files alone"""
        cached, operation = ctx.package_names.get(init_path), current_operation()
        if cached is not None and (operation is None or cached[2] is not operation):
            changed = any(self._stamp(ctx, path) != stamp for path, stamp in cached[0])
            ctx.package_names[init_path] = cached = None if changed else cached[:2] + (operation,)
        if cached is None:
            reads = []

            def bindings_of(path: str):
                try:
                    found = self._module_bindings(ctx, path)
                except NamesNotGiven:
                    reads.append((path, object()))  # a stamp no file has: the failure outlives no operation
                    return NOT_GIVEN
                reads.append((path, ctx.module_bindings[path][0]))
                return found

            names = package_names(init_path, bindings_of,
                                  lambda importer, module: self._project_file(ctx, importer, module), ctx.files)
            # An __init__.py that no longer exists gives no names (A3), as the package of a new process gives none
            names = frozenset() if reads[0][1] is None else names
            ctx.package_names[init_path] = cached = (tuple(reads), names, operation)
        return cached

    def _stamp(self, ctx: _ImportContext, path: str):
        """_file_stamp of a project file, taken once per check operation (every time outside one)"""
        operation = current_operation()
        if ctx.stamps[0] is not operation or operation is None:
            ctx.stamps = (operation, {})
        held = ctx.stamps[1]
        if path not in held:
            held[path] = _file_stamp(self.project_root, path)
        return held[path]

    def _module_bindings(self, ctx: _ImportContext, path: str) -> Optional["ModuleBindings"]:
        """The module-level bindings of the Python file at path (project-relative), read from the file on disk under
        the project root once per context and again when its size or modification time changes (RL3); None when the
        root is not known or the file cannot be read, decoded or parsed; NamesNotGiven where git did not give it"""
        stamp = self._stamp(ctx, path)
        held = ctx.module_bindings.get(path)
        if held is None or held[0] != stamp:
            found = None
            if stamp is not None:
                data = read_project_file(self.project_root, path, stamp)
                code, error = decode_python_source(data, path) if data is not None else (None, True)
                tree = parse_python(code, path)[0] if error is None else None
                found = module_bindings(tree) if tree is not None else None
            ctx.module_bindings[path] = held = (stamp, found)
        return held[1]

    def _classify(self, ctx: _ImportContext, importer: str, module: str, language: str) -> Tuple[str, bool]:
        """Returns (layer, whether it resolved to a project file): through the family's index where the table says so
        (imports_by_own_index: _classify_<family>), otherwise the project file the resolver gives, else the layer
        of the candidate paths derived"""
        family = language_family_row(language)
        if family is not None and family.imports_by_own_index:
            return getattr(self, f"_classify_{family.name}")(ctx, importer, module)
        target = self._project_file(ctx, importer, module)
        if target is not None:
            return self._get_layer(target), True
        return self._derived_layer(ctx, importer, module, language), False

    @staticmethod
    def _project_file(ctx: _ImportContext, importer: str, module: str) -> Optional[str]:
        """The project file a Python or JS/TS import resolves to; None when it resolves to none (or the importer or
        the project's files are unknown); a Python importer resolves from its directory alone, so once per (directory,
        module) and check operation (P1)"""
        if not ctx.known or not importer:
            return None
        memo = operation_memo(ctx.kept, "resolved") if importer.endswith(ctx.resolver.PYTHON_SUFFIXES) else None
        memo, key = {} if memo is None else memo, (posixpath.dirname(importer.replace("\\", "/")), module)
        if key not in memo:
            target = ctx.resolver.resolve(importer, module)
            memo[key] = target if target in ctx.files else None
        return memo[key]

    def _derived_layer(self, ctx: _ImportContext, importer: str, module: str, language: str) -> str:
        """The layer of the first candidate path derived from a Python or JS/TS import (_candidates) that a layer
        pattern matches; unknown when none does"""
        for candidate in self._candidates(ctx, importer, module, language):
            layer = self._get_layer(candidate)
            if layer != "unknown":
                return layer
        return "unknown"

    def _classify_go(self, ctx: _ImportContext, importer: str, module: str) -> Tuple[str, bool]:
        """A Go import: the layer of the first non-test .go file of the package (in path order) that belongs to a
        layer; when the project files hold none, the layer that the package directory itself matches"""
        targets = ctx.resolver.go_package_targets(module, importer)
        for target in targets:
            layer = self._get_layer(target)
            if layer != "unknown":
                return layer, True
        if targets:
            return "unknown", True
        directory = go_package_dir(module, ctx.go_modules, importer, ctx.resolution.go_links)
        return (self._get_layer(directory) if directory else "unknown"), False

    def _classify_jvm(self, ctx: _ImportContext, importer: str, module: str) -> Tuple[str, bool]:
        """A Java or Kotlin import: the layer of the first file it resolves to (in path order) that belongs to a layer"""
        targets = ctx.resolution.jvm_packages.targets(module, importer)
        for target in targets:
            layer = self._get_layer(target)
            if layer != "unknown":
                return layer, True
        return "unknown", bool(targets)

    def _classify_rust(self, ctx: _ImportContext, importer: str, module: str,
                       scope: Optional[str] = None) -> Tuple[str, bool]:
        """A Rust use path: the layer of the file it resolves to (scope: the inline module it is written in, when
        known)"""
        targets = ctx.resolution.rust_crates.targets(module, importer, scope)
        for target in targets:
            layer = self._get_layer(target)
            if layer != "unknown":
                return layer, True
        return "unknown", bool(targets)

    def _classify_php(self, ctx: _ImportContext, importer: str, module: str) -> Tuple[str, bool]:
        """A PHP use import or include: the layer of the first file it resolves to (in path order) that belongs to a
        layer (a use import through the autoload index, an include to exactly the path it names relative to the
        importer: among the files of the index first or, when it reaches none there, the files the resolver knows)"""
        if not importer:
            return "unknown", False
        targets = (ctx.resolution.php_packages.targets(module, importer)
                   or ctx.resolver.resolve_targets(importer, module))
        for target in targets:
            layer = self._get_layer(target)
            if layer != "unknown":
                return layer, True
        return "unknown", bool(targets)

    def _classify_csharp(self, ctx: _ImportContext, importer: str, module: str) -> Tuple[str, bool]:
        """A C# using or type name: the layer of the first file declaring it (in path order) that belongs to a layer"""
        targets = ctx.resolution.csharp_projects.locate(module, importer)
        return self._first_layer(targets), bool(targets)

    def _classify_swift(self, ctx: _ImportContext, importer: str, module: str) -> Tuple[str, bool]:
        """A Swift import or type name: the layer of the first file declaring it (in path order) that belongs to a
        layer"""
        targets = ctx.resolution.swift_packages.locate(module, importer)
        return self._first_layer(targets), bool(targets)

    def _classify_cpp(self, ctx: _ImportContext, importer: str, module: str) -> Tuple[str, bool]:
        """A C++ include: the layer of the scanned file it names"""
        targets = ctx.resolution.cpp_projects.locate(module, importer)
        return self._first_layer(targets), bool(targets)

    def _classify_r(self, ctx: _ImportContext, importer: str, module: str) -> Tuple[str, bool]:
        """An R reference: the layer of the first file it links (in path order) that belongs to a layer"""
        targets = ctx.resolution.r_packages.targets(module, importer)
        return self._first_layer(targets), bool(targets)

    def _candidates(self, ctx: _ImportContext, importer: str, module: str, language: str) -> List[str]:
        """Candidate paths derived when an import does not resolve to a project file: the path candidates for a family
        whose imports are paths (imports_as_paths) and for an import written with a /, else a Python module's"""
        if not module:
            return []
        family = language_family_row(language)
        if (family is not None and family.imports_as_paths) or "/" in module:
            return self._js_candidates(ctx, importer, module)
        if module.startswith("."):
            level = len(module) - len(module.lstrip("."))
            rest = module[level:]
            base = posixpath.dirname(importer)
            for _ in range(level - 1):
                base = posixpath.dirname(base)
            target = posixpath.join(base, rest.replace(".", "/")) if rest else base
            target = normalize_rel_path(target)
            return [target + ".py", target + "/__init__.py"] if target and not target.startswith("..") else []
        return ctx.python_places.paths(importer, module)

    @staticmethod
    def _js_candidates(ctx: _ImportContext, importer: str, module: str, workspaces: bool = True) -> List[str]:
        # The paths of the aliases, then of a workspace name (no other for one), each read as the resolver reads it
        index = ctx.resolution.js_workspaces
        candidates = [candidate for base in (index.layer_bases(module, importer, ctx.files if ctx.known else None,
                                                                ctx.directories) if workspaces else ())
                      for candidate in ctx.resolver.js_candidates(base.rstrip("/"), base.endswith("/"))]
        if workspaces and index.package_of(module, importer) is not None:
            return candidates
        if module in (".", "..") or module.startswith("./") or module.startswith("../"):
            base = normalize_rel_path(posixpath.join(posixpath.dirname(importer), module))
            if not base or base.startswith(".."):
                return candidates
            bases = [base]
        else:
            # Bare module name: treated as a project path only when its top-level directory really belongs to this
            # project (or the project files are unknown)
            if module.startswith(("/", "@")) or ":" in module:
                return candidates
            top = module.split("/")[0]
            bases = []
            if not ctx.known or top in ctx.top_names:
                bases.append(module)
            if not ctx.known or top in ctx.src_names:
                bases.append("src/" + module)
        for base in bases:
            candidates.append(base)
            candidates.extend(base + ext for ext in JS_RESOLVE_EXTENSIONS)
            candidates.extend(f"{base}/index{ext}" for ext in JS_RESOLVE_EXTENSIONS)
        return candidates
