import posixpath
from typing import TYPE_CHECKING, Callable, Dict, Iterable, List, Optional, Tuple, Union

from ..language_checks import CELLS, languages_running
from ..language_table import language_family_row, read_by_ast
from ..languages import JVM_LANGUAGES  # noqa: F401  (re-exported, as on main)
from .base import (
    Violation,
    compile_glob,
    language_for_path,
    normalize_name,
    split_patterns,
)
from .dependency_languages import swift_import_text  # noqa: F401  (re-exported: moved to dependency_languages)
from .dependency_languages import _DependencyLanguages
from .dependency_packages import _PHP_KINDS  # noqa: F401  (re-exported: moved to dependency_packages)
from .dependency_packages import _DependencyPackages
from .dependency_classify import (  # noqa: F401  (re-exported: moved to dependency_classify)
    DISK_INDEX_FAMILIES, JS_RESOLVE_EXTENSIONS, _NO_FILES)
from .dependency_classify import _DependencyClassify
from .package_names import one_operation, operation_memo

if TYPE_CHECKING:  # the annotation of Resolution below
    from ..resolution import ResolutionContext


# Go modules of a project: {directory prefix: module path} (see go_modules.find_go_modules), or a callable without
# arguments that returns them
GoModules = Union[Dict[str, str], Callable[[], Dict[str, str]]]
# A project's resolution context (sync.ResolutionContext), or a callable without arguments that returns one
Resolution = Union["ResolutionContext", Callable[[], "ResolutionContext"]]


# The layer names the checker gives a meaning of its own: "unknown" is the layer of a file or import target that no
# layer's pattern matches, so a layer of that name would stand for every such file (rework A7R-1 of 2026-11-13)
RESERVED_LAYER_NAMES = ("unknown",)
# The check of the table (language_checks) whose cell says whether a language's imports are checked
LAYER_CHECK = "layer dependencies"


def target_choices(target: str) -> List[str]:
    """The candidate modules of a Python target given as one dotted string (layer_of_import, the check_dependency
    tool), read as from <module> import <name> with its last part as the name: [app.low.f, app.low], [.low.f, .low],
    [.f, .] (the importer's package); the target alone when nothing precedes its last part (low, ., ..) and for a
    path"""
    dots = target[:len(target) - len(target.lstrip("."))]
    rest = target[len(dots):]
    module = dots + rest.rpartition(".")[0]
    return [target, module] if rest and module and "/" not in target else [target]


class DependencyChecker(_DependencyLanguages, _DependencyPackages, _DependencyClassify):
    """Dependency direction checker

    How the target layer is determined: the import is first resolved to a file in the project (ImportResolver) and then
    classified with the layer globs; when it does not resolve to a project file, candidate paths are derived (for Python,
    a.b.c maps to a/b/c.py or a/b/c/__init__.py under the project root and under src/; a JS relative path is joined to the
    importer's directory) and then classified. A Python from pkg import name names two candidates, pkg.name and pkg:
    pkg.name decides when it resolves to a project file, else the module file pkg.py, else, for a package, its
    __init__.py when that file gives the name, and the derived path of pkg.name for a sub-package directory or a
    module that is not written yet (_classify_choices); paths are derived from both only when neither resolves.
    Layer names are no longer matched as substrings.

    Go: an import path names a package directory through the project's Go modules (go_modules: the go_modules of the
    scan results first, then the mapping or callable given here, then the Go modules of resolution); its layer is the
    layer of the package's non-test .go files, or, when the project files hold none, the layer the directory itself
    matches.

    Java and Kotlin: an import resolves through the package index of the project's Java and Kotlin files (see
    sync.JvmPackageIndex: from the scan results, or from resolution when they hold no files or when project_files is
    set together with a resolution) to the files that declare what it names; its layer is the layer of the first of
    them (in path order) that belongs to a layer.

    Rust: a use path (a mod name; declaration builds the module tree and is no dependency) resolves through the module index of the project's
    crates (see rust_crates.RustModuleIndex: from the crate model of the scan results, or from resolution when they
    hold no files or when project_files is set together with a resolution) to the file of the module it names; its
    layer is that file's layer.

    PHP: a use import resolves through the autoload index of the project's Composer packages (see
    php_packages.PhpPackageIndex: from the package model of the scan results, or from resolution when they hold no
    files or when project_files is set together with a resolution) to the file its PSR-4 or PSR-0 prefix or the
    classmap gives a class, or to the files that declare a function or constant; an include to the file relative to
    the importer; its layer is the layer of the first of those files that belongs to a layer.

    C#: the usings and the type names a file references resolve through the project index of the project's C# files
    (see csharp_projects.CsharpProjectIndex: from the project model of the scan results, or from resolution when they
    hold no files or when project_files is set together with a resolution) to the files declaring the types the file
    references; a using's layer is the layer of the first of those files (in path order) that belongs to a layer,
    reported on the using's line as the scan records it (a using written inside a namespace block in its resolved
    form, App.Models for using Models; in namespace App, see CsharpProjectIndex.resolve_using, which forbidden_packages
    compares too); a type the file reaches through no using of its own (its enclosing namespaces, the global
    namespace, its project's global usings) is reported on the first line that names it, as Namespace.Name.

    Swift: the imports and the type names a file references resolve through the module index of the project's Swift
    files (see swift_packages.SwiftModuleIndex: from the module model of the scan results, or from resolution when
    they hold no files or when project_files is set together with a resolution) to the files declaring the types the
    file references, among the modules it sees (through re-exports too, so a facade import is judged by the layer
    that declares the type), and, for an import of a target, to the files declaring an open, public or package free
    function the file calls bare (name(, follow-up items 12 and 16) when exactly one visible module declares a free
    function of that name, no visible module declares the name in another kind (an extension member, a method, an
    enum case), and that module is neither the file's own nor declares the name in the file itself; member calls
    (.name() and implicit members (.case) link nothing; an import's layer is the layer of the first of those files
    (in path order) that belongs to a layer, or, for an own import that links to no file (a module used through
    extensions, enum cases, macros or property wrappers), of the first file of the module it names (RR-2,
    SwiftModuleIndex.unlinked_import_files), reported on the import's line in the form it is written (import M,
    @testable import M, @_exported import M, import struct M.T); a type of the file's own module, which it reaches
    through no import, is reported on the first line that names it, as Module.Type (the type alone in a module
    without a name). forbidden_packages matches external imports only, decided from the file's content (an
    Xcode-only or app folder module is own only through a type the file references, B-3).

    C++: the includes of a file, read from its content with their lines, resolve through the project index of the
    project's C++ files (see cpp_projects.CppProjectIndex: from the project model of the scan results, or from
    resolution when they hold no files or when project_files is set together with a resolution) to the scanned file
    each names; an include's layer is the layer of that file, reported on the include's line in the form it is
    written ("app/x.h", <app/x.h>); includes under #if are judged like any other. forbidden_packages matches the
    external includes only (an include that resolves to no scanned file or to a vendored one), compared by their
    first / component, or a bare header's name without extension (<boost/asio.hpp> and "boost/x.h" as boost,
    <windows.h> as windows), exactly.

    R: the source() references and package references of a file, read from its content (r_symbols) in the forms the
    scan records (source:<path>, source:<dir>/, source:?, package:<name>, package:<pkg>::<member>, package:<pkg>:::<member>), resolve through
    the package index of the project's R files (see r_packages.RPackageIndex: from the package model of the scan
    results, or from resolution when they hold no files or when project_files is set together with a resolution) to
    the file a source names, every script below a directory source, or the defining file of a pkg::member of a
    declared, exporting package of the repository; a reference is judged by the layer of each of those files (a
    directory source by every file it links, decisions Addendum 12 B3). forbidden_packages matches package names exactly, external packages only
    (library(x) and x::name alike; a package of the repository never matches). Whatever the rules, an R file of a
    sub-project (a DESCRIPTION or renv.lock, see r_packages) gets a warning for each package it uses without
    declaring it, and a file of a package's R/ one for each library() or require() (design section 5).
    """

    def __init__(self, layers: List[Dict], language: str = "python",
                 forbidden_packages: Optional[List[str]] = None, go_modules: Optional[GoModules] = None,
                 resolution: Optional[Resolution] = None, languages: Optional[Iterable[str]] = None):
        self.language = language
        # The project's languages, primary first (the set of language when not given): each importer is labelled
        # with the language its suffix names within them, and the families of the set decide the indexes built
        self.languages: Tuple[str, ...] = tuple(languages) if languages else (language,)
        # Go modules used when the scan results carry none (a mapping, or a callable that reads them on demand)
        self.go_modules = go_modules
        # The resolution context used for what the scan results lack (a ResolutionContext, or a callable that builds
        # one on demand): its Go modules when they carry none and go_modules is not given, its JVM package index when
        # they hold no files
        self.resolution = resolution
        self.layers = layers or []
        # External packages no file may import (the top-level forbidden_packages of the rules file)
        self.forbidden_packages = list(forbidden_packages or [])
        # layer_map keeps the original pattern -> layer name (for compatibility with the old interface); matching uses
        # globs on component boundaries
        self.layer_map = {}
        self._layer_globs = []
        for layer in self.layers:
            for pattern in split_patterns(layer.get("pattern", "")):
                self.layer_map[pattern] = layer["name"]
                compiled = compile_glob(pattern)
                if compiled is not None:
                    self._layer_globs.append((compiled, layer["name"]))
        self._context_cache = None
        # Optional: a callable that lists every source file of the project (project-relative paths), whatever the
        # scope. Imports then resolve against those files as well as the scanned ones, so a scope that leaves some
        # files unchecked does not hide the layer of a file an import reaches (set by CoreChecker when a scope is set)
        self.project_files = None
        # Optional, with project_files: a callable that returns a value that changes whenever the project's Java and
        # Kotlin files on disk change (CoreChecker gives their paths, sizes and mtimes), so the package index of the
        # files outside the scope follows the disk (set by CoreChecker when a scope is set)
        self.disk_signature = None
        # Optional: the project root, where the R manifests above a file no scan has seen are read, and the names a
        # Python package's __init__.py binds (without it, a name imported from a package counts as not bound; set
        # by CoreChecker)
        self.project_root = None
        # Optional: which of the project's files are on no side of the commit that is checked, so that the layer check of a
        # Python file does not read them (_as_git_holds; set by CoreChecker)
        self.on_no_side = None

    # ---------- Public interface ----------

    @staticmethod
    def supports(language: str) -> bool:
        """Whether imports of this language are checked against the layer rules: the table's cell of layer
        dependencies runs for it (Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++ and R). The one answer:
        check checks no file of a language it does not support, and the skipped checks' note says so (core_skips);
        with no layers configured, no file is checked (an R file still gets the warnings of its manifests)"""
        return language in languages_running(LAYER_CHECK)

    @one_operation
    def check(self, file_path: str, code: str, project_map: Dict, tree=None,
              skipped: Optional[List[str]] = None) -> List[Violation]:
        """The layer dependency and forbidden package violations of code as the content of file_path; skipped, a
        list, receives the note of a look-up of this check whose search through glob uses stopped at its limit
        (rust_globs.GLOB_SEARCH_NOTE, finding 14-1): decided by the look-ups this check made, never by what earlier
        look-ups of the shared index recorded (the second look's M1)"""
        if skipped is None:
            return self._check_content(file_path, code, project_map, tree)
        from ..rust_globs import cut_notes, searches_cut
        with searches_cut() as cut:
            violations = self._check_content(file_path, code, project_map, tree)
        skipped.extend(cut_notes(cut))
        return violations

    def _check_content(self, file_path: str, code: str, project_map: Dict, tree=None) -> List[Violation]:
        """check without the note of a cut search"""
        if not self.supports(self.language):
            return []
        file_path = normalize_name(file_path)
        if read_by_ast(self.language):
            return self._check_python(file_path, code, project_map, tree)
        # The check of the family whose reader reads the file, as the table's cell of layer dependencies names it
        # (language_checks, the cell's reader; dependency_languages, _check_<reader>)
        # (a value outside the table, of no hash too, has no cell and gets no check, as main's comparisons answered it)
        cell = CELLS.get((self.language, LAYER_CHECK)) if isinstance(self.language, str) else None
        if cell is None:
            return []
        return getattr(self, f"_check_{cell.reader}")(file_path, code, project_map)

    @one_operation
    def layer_of_import(self, importer: str, module: str, project_map: Optional[Dict] = None) -> str:
        """Which layer an import in the importer file (a module name or JS path) points at; unknown when it cannot be
        determined. A dotted Python name is read as from <module> import <name>, its last part being the name
        (app.low.f as from app.low import f), and points at the layer the check gives that import
        (_classify_choices); an absolute name of a directory without __init__.py (a namespace package) is read as
        the import of it (import app.core), a relative one, which has no import form, as the from form (.core as
        from . import core, RF11)."""
        importer = normalize_name(importer)
        language = language_for_path(importer, self.languages) or self.language
        if read_by_ast(language):
            ctx, choices = self._context(project_map, importer), target_choices(str(module))
            if not str(module).startswith(".") and self._names_a_directory(ctx, importer, choices):
                choices = choices[:1]
            return self._classify_choices(ctx, importer, choices, language)
        return self._classify(self._context(project_map, importer), importer, str(module), language)[0]

    @one_operation
    def names_workspace_package(self, importer: str, module: str, project_map: Optional[Dict] = None) -> bool:
        """Whether module, as the JS/TS file importer imports it, names a package of the importer's workspace
        (js_workspaces.JsWorkspaceIndex.package_of), with or without a subpath"""
        importer = normalize_name(importer)
        index = self._context(project_map, importer).resolution.js_workspaces
        return index.package_of(str(module), importer) is not None

    @one_operation
    def names_by_declaration(self, importer: str, module: str, project_map: Optional[Dict] = None) -> bool:
        """Whether module, as the JS/TS file importer imports it, is read by what the project declares: the name of a
        workspace package (names_workspace_package), an import a paths key or a package.json imports key matches, or
        one that baseUrl or a paths key that is * alone gives a scanned file (js_aliases)"""
        importer, module = normalize_name(importer), str(module)
        ctx = self._context(project_map, importer)
        index = ctx.resolution.js_workspaces
        if index.package_of(module, importer) is not None or any(
                guard is None for _, guard in index.aliases.steps(module, importer)):
            return True
        return index.reads(module, importer) and ctx.resolver.resolve(importer, module) in ctx.files

    @one_operation
    def layers_of_import(self, importer: str, module: str, project_map: Optional[Dict] = None) -> List[str]:
        """The layers an import points at: for an R reference, the layer of every file it links (a directory source
        links several), in path order, each once; for a Python import layer_of_import's first, then those of the places that
        the directories above the importing file give it (_places_above), each once; for the other languages,
        layer_of_import's; ["unknown"] for none"""
        importer = normalize_name(importer)
        language = language_for_path(importer, self.languages) or self.language
        family = language_family_row(language)
        if family is None or not family.import_links_several:
            layers = [self.layer_of_import(importer, module, project_map)]
            if read_by_ast(language):
                places = self._places_above(self._context(project_map, importer), importer, target_choices(str(module)), target=True)
                layers += [place.layer for place in places if place.layer != "unknown"]
            return list(dict.fromkeys(layers))
        # Every file the family's index gives the import (the table's import_links_several; R: a directory source)
        from ..sync import RESOLUTION_INDEXES
        index = getattr(self._context(project_map, importer).resolution, RESOLUTION_INDEXES[family.name].field)
        return self._layers(index.targets(str(module), importer))

    @one_operation
    def include_index(self, project_map: Optional[Dict]):
        """The index that gives a C++ include its layer (layer_edges; cpp_index.CppProjectIndex), only read by the caller: over the
        scan results, or, with a scope, over every C++ file of the project"""
        return self._context(project_map).resolution.cpp_projects

    @one_operation
    def package_index(self, project_map: Optional[Dict]):
        """The index that gives an R reference its layer (layer_edges; r_packages.RPackageIndex), only read by the caller: over the
        scan results, or, with a scope, over every R file of the project"""
        return self._context(project_map).resolution.r_packages

    @one_operation
    def detect_cycles(self, project_map: Dict) -> List[List[str]]:
        """Circular dependencies between layers (each cycle without repeating its first node)"""
        from ..cycle_search import find_cycles
        return find_cycles(self.layer_edges(project_map))

    @one_operation
    def layer_edges(self, project_map: Dict) -> List[Tuple[str, str]]:
        """Cross-layer import edges in project_map (source layer, target layer); a Python import has the layer the
        check gives it (_classify_choices over the candidates of each imported name); a Rust use path resolves in the inline
        module it is written in (the import_scopes of its scan entry), as for the file edges; a C# or Swift file also
        links to the files it reaches through no import of its own (ImportResolver.implicit_targets). The layer of the
        same Python candidates from the same directory is judged once per call (it depends on the importer's
        directory only)"""
        from ..sync import rust_import_scopes
        ctx = self._context(project_map)
        scopes = rust_import_scopes(project_map)
        edges = set()
        judged: Dict[Tuple[str, Tuple[str, ...]], str] = {}
        for importer, imports in (project_map or {}).get("imports", {}).items():
            importer = normalize_name(importer)
            source_layer = self._get_layer(importer)
            if source_layer == "unknown":
                continue
            language = language_for_path(importer, self.languages) or self.language
            held = scopes.get(importer)
            if language in ("csharp", "swift"):
                # Every file a C# or Swift file links to: through its usings or imports and through none of its own
                targets = [target for imp in imports or [] for target in ctx.resolver.resolve_targets(importer, imp)]
                for target in targets + ctx.resolver.implicit_targets(importer):
                    target_layer = self._get_layer(target)
                    if target_layer not in ("unknown", source_layer):
                        edges.add((source_layer, target_layer))
                continue
            if read_by_ast(language):
                edges.update((source_layer, target_layer) for target_layer
                             in self._python_target_layers(ctx, importer, imports, project_map, judged)
                             if target_layer not in ("unknown", source_layer))
                continue
            for number, imp in enumerate(imports or []):
                if language == "rust":
                    scope = None if held is None else held.get(number, "")
                    target_layer = self._classify_rust(ctx, importer, str(imp), scope)[0]
                elif self._links_several(language):
                    # Every file the import links (an R directory source links several; the table's
                    # import_links_several)
                    for target_layer in self.layers_of_import(importer, str(imp), project_map):
                        if target_layer not in ("unknown", source_layer):
                            edges.add((source_layer, target_layer))
                    continue
                else:
                    target_layer = self._classify(ctx, importer, str(imp), language)[0]
                if target_layer not in ("unknown", source_layer):
                    edges.add((source_layer, target_layer))
        return sorted(edges)

    @staticmethod
    def _links_several(language) -> bool:
        """Whether an import of the language links several files (its family row's import_links_several)"""
        family = language_family_row(language)
        return family is not None and family.import_links_several

    def _python_target_layers(self, ctx, importer: str, imports, project_map: Dict,
                              judged: Dict[Tuple[str, Tuple[str, ...]], str]) -> List[str]:
        """The layers of a Python file's imports by the rule of the check (_classify_choices) for each imported name:
        over the candidates the scan results give a file with from imports (python_import_candidates), the recorded
        imports of any other; judged keeps the layer of each (directory, candidates) of one layer_edges call (RF10)"""
        candidates = ((project_map or {}).get("python_import_candidates") or {}).get(importer)
        directory, layers = posixpath.dirname(importer), []
        for choices in candidates if candidates is not None else [[str(imp)] for imp in imports or []]:
            key = (directory, tuple(map(str, choices)))
            if key not in judged:
                judged[key] = self._classify_choices(ctx, importer, list(choices), "python")
            layers.append(judged[key])
        return layers

    def unmatched_layers(self, project_map: Dict) -> List[str]:
        """Layers that match none of the scanned files (in configuration order)."""
        paths = [f.get("path", "") for f in (project_map or {}).get("files", []) if isinstance(f, dict)]
        matched = {self._get_layer(p) for p in paths}
        names = {}  # each once, in configuration order (a dict, not a list search: repair line R-E)
        for layer in self.layers:
            name = layer.get("name")
            if name and name not in matched:
                names.setdefault(name, None)
        return list(names)

    def layer_of(self, file_path: str) -> str:
        """The layer a file (project-relative path) belongs to: the first matching glob in configuration order; unknown if
        none matches."""
        return self._get_layer(file_path)

    def forbidden_package(self, importer: str, module: str, project_map: Optional[Dict] = None,
                          own_package: str = "") -> Optional[Violation]:
        """The violation an import of module (as written in the importer's language) in the importer file gives under
        forbidden_packages, the importer's layer's entries first, then the top-level ones (line 0); None when the import
        is the project's own or no entry names it. own_package is the package a Java or Kotlin importer declares."""
        importer = normalize_name(importer)
        language = language_for_path(importer, self.languages) or self.language
        layer = self._get_layer(importer)
        layer_packages = self._get_forbidden_packages(layer) if layer != "unknown" else []
        ctx = self._context(project_map, importer)
        imports = [(0, [str(module)])]
        if language == "cpp":
            # A C++ include is shown as it is given, in every form (review round 1, docs H1): bare, delimited, or as
            # the scan records it (local:x stays local:x)
            imports = [(0, [str(module)], self._is_external_cpp(ctx, importer, [str(module)]), str(module).strip())]
        violations = self._package_violations(ctx, importer, layer, layer_packages, imports, language,
                                              own_package=own_package)
        return violations[0] if violations else None

    def forbidden_layers(self, layer: str, file_path: Optional[str] = None) -> List[str]:
        """Names of the layers this layer must not depend on (an empty list for an unconfigured layer); for file_path,
        without those the layer's allowed_dependencies let that file depend on"""
        return list(self._get_forbidden_deps(layer, file_path))

    def allowance(self, file_path: str, target_layer: str) -> Optional[Dict]:
        """The allowed_dependencies entry of the file's layer that lets it depend on target_layer, or None"""
        rel, layer = normalize_name(file_path).strip("/"), self._get_layer(file_path)
        entry = next((entry for entry in self.layers if entry["name"] == layer), None) or {}
        return next((allowance for allowance in entry.get("allowed_dependencies") or ()
                     if allowance["from"] == rel and allowance["to"] == target_layer), None)

    def _get_layer(self, file_path: str) -> str:
        """The layer a file belongs to: the first matching glob in configuration order; unknown if none matches. Each
        path is matched once per check operation (P1)"""
        memo = operation_memo(self, "_layer_memo")
        if memo is None:
            return self._match_layer(file_path)
        layer = memo.get(file_path)
        if layer is None:
            layer = memo[file_path] = self._match_layer(file_path)
        return layer

    def _match_layer(self, file_path: str) -> str:
        rel = normalize_name(file_path).strip("/")
        if not rel:
            return "unknown"
        target = "/" + rel
        for compiled, layer_name in self._layer_globs:
            if compiled.match(target):
                return layer_name
        return "unknown"

    def _get_layer_from_module(self, module: str) -> str:
        """For compatibility with the old interface: when the importer and the project files are unknown, the module's
        layer is judged from candidate paths alone."""
        return self.layer_of_import("", module, None)

    def _get_forbidden_deps(self, layer: str, file_path: Optional[str] = None) -> List[str]:
        """The layer's forbidden_dependencies; for file_path, without the layers its allowances let the file depend on
        (looked up before the forbidden pair is judged; config_layers)"""
        for entry in self.layers:
            if entry["name"] == layer:
                forbidden = entry.get("forbidden_dependencies", []) or []
                if file_path is None or not entry.get("allowed_dependencies"):
                    return forbidden
                rel = normalize_name(file_path).strip("/")
                allowed = [allowance["to"] for allowance in entry["allowed_dependencies"] if allowance["from"] == rel]
                return [name for name in forbidden if name not in allowed]
        return []

    def _get_forbidden_packages(self, layer: str) -> List[str]:
        for entry in self.layers:
            if entry["name"] == layer:
                return entry.get("forbidden_packages", []) or []
        return []

    # ---------- Python ----------
