"""Import resolution: the context an import is resolved in (the project's package models and indexes of every
language family, built from the scan), the disk-index families, and the resolver that maps an import to the
project files it names."""
import posixpath
import threading
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple
from .cpp_projects import CppProjectIndex, cpp_manifest_signature, is_cpp_path, project_cpp_projects
from .csharp_projects import CSHARP_MANIFESTS, CsharpProjectIndex, csharp_manifest_signature, project_csharp_projects
from .languages import SWIFT_MANIFEST, SWIFT_MANIFEST_VARIANTS, XCODE_PROJECT_FILE
from .swift_packages import SwiftModuleIndex, project_swift_packages, swift_manifest_signature
from .go_modules import GO_MOD, GO_WORK, go_package_dir, project_go_links, project_go_modules
from .js_workspaces import (JS_INDEX_MANIFESTS, JsWorkspaceIndex, js_index_of_project, js_index_of_scan,
                            js_manifest_signature)
from .jvm_builds import GRADLE_BUILD_FILES, GRADLE_SETTINGS_FILES, MAVEN_BUILD_FILE, project_jvm_builds
from .project_paths import ancestor_manifest_signature  # noqa: F401  (offered here, as before)
from .php_packages import COMPOSER_MANIFEST, PhpPackageIndex, build_package_model, include_target, project_php_packages
from .python_places import PythonPlaces
from .r_packages import RPackageIndex, is_r_path, r_index_of_project, r_index_of_scan, r_manifest_signature
from .rust_crates import RustModuleIndex, build_crate_model, project_rust_crates
from .rust_symbols import CARGO_MANIFEST
from .source_walk import CPP_BUILD_FILES, R_MANIFESTS
from .languages import JVM_SUFFIXES, PYTHON_SUFFIXES, family_suffixes
from .jvm_packages import JvmPackageIndex


JS_EXTENSIONS = ("", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs", ".mts", ".cts")
# TypeScript ESM code customarily writes import "./foo.js" when the actual source file is foo.ts
TS_SOURCE_FOR = {".js": (".ts", ".tsx"), ".jsx": (".tsx",), ".mjs": (".mts",), ".cjs": (".cts",)}


@dataclass
class ResolutionContext:
    """What the imports of one project resolve through, built once per project from its scan results
    (from_project_map) and given to the import resolver and the checks that follow imports to files: go_modules,
    {directory prefix: module path} (see go_modules.find_go_modules), and jvm_packages, the package index of the
    project's Java and Kotlin files, which keeps each file's imports within its own build (see jvm_builds),
    rust_crates, the module index of the project's crates (see rust_crates.RustModuleIndex), and php_packages, the
    autoload index of the project's Composer packages (see php_packages.PhpPackageIndex), csharp_projects, the
    project index of the project's C# files (see csharp_projects.CsharpProjectIndex), and swift_packages, the module
    index of the project's Swift files (see swift_packages.SwiftModuleIndex), and cpp_projects, the project index of
    the project's C++ files (see cpp_projects.CppProjectIndex), and r_packages, the package index of the project's R
    files (r_packages.RPackageIndex), and js_workspaces, the index of the workspaces and the aliases the project's
    JS/TS files declare (js_workspaces.JsWorkspaceIndex). The indexes other than the Go modules and the JS workspaces are the
    ones of FAMILY_INDEXES, one per disk-index family; RESOLUTION_INDEXES adds those two (MANIFEST_INDEXES). go_links
    holds the declared links between the Go modules (go_modules.find_go_links), None when they are not known (the
    global rule of go_modules.go_package_dir then applies)."""
    go_modules: Dict[str, str] = field(default_factory=dict)
    go_links: Optional[Dict] = None
    jvm_packages: JvmPackageIndex = field(default_factory=JvmPackageIndex)
    rust_crates: RustModuleIndex = field(default_factory=RustModuleIndex)
    php_packages: PhpPackageIndex = field(default_factory=PhpPackageIndex)
    csharp_projects: CsharpProjectIndex = field(default_factory=CsharpProjectIndex)
    swift_packages: SwiftModuleIndex = field(default_factory=SwiftModuleIndex)
    cpp_projects: CppProjectIndex = field(default_factory=CppProjectIndex)
    r_packages: RPackageIndex = field(default_factory=RPackageIndex)
    js_workspaces: JsWorkspaceIndex = field(default_factory=JsWorkspaceIndex)
    # What the rules file states of the start of Python imports (config_python_start.stated_start), None for nothing;
    # python_places alone reads what it holds
    python_start: Optional[Dict] = None

    @classmethod
    def from_project_map(cls, project_map: Optional[Dict], root=None) -> "ResolutionContext":
        """The context of scan results: their go_modules (or, when they carry none and root is given, the go.mod files
        on disk; see go_modules.project_go_modules) and the index of each family of FAMILY_INDEXES (FamilyIndex.
        of_project): the index of the family's entries over the model the results carry (jvm_builds, rust_crates,
        php_packages, csharp_projects, swift_packages, cpp_projects, r_packages) or, when they carry none and root
        is given, over the family's build files on disk under root (each family's project_* reader: jvm_builds,
        rust_crates, php_packages, csharp_projects, swift_packages, cpp_projects, r_packages)"""
        project_map = project_map or {}
        fields = {index.field: index.of_project(project_map, root) for index in RESOLUTION_INDEXES.values()}
        return cls(go_links=project_go_links(project_map, root, fields["go_modules"]),
                   python_start=project_map.get("python_start"), **fields)


@dataclass(frozen=True)
class FamilyIndex:
    """How the import index of a disk-index family (checkers.dependency.DISK_INDEX_FAMILIES) is built:
    - field: the attribute of ResolutionContext that holds it;
    - manifests: the build files it reads besides the family's source files, each a file name, a *.suffix pattern or a glob
      (build_file_patterns.matches_build_file; the scoped mode watches them, core.CoreChecker._family_files);
    - of_project(project_map, root): the index of scan results, reading from disk under root what they lack (with
      project_map {"files": entries}, the index of scan entries read from disk);
    - of_scan(project_map, files, given): the index of the scan results' files, whose model (jvm_builds, rust_crates,
      php_packages) is missing from them, over the build files of the index given (a callable that returns the index
      of the resolution context given to a checker of the family; None for a checker of another family);
    - signature(root, paths): (path, size, mtime_ns) of every build file the model of these source files of the family
      reads, so that an edit of one alone rebuilds the scan results (scanning.ProjectScanning._read_manifest_signature
      asks each family whose source suffixes the scanned paths carry); empty by default."""
    field: str
    manifests: Tuple[str, ...]
    of_project: Callable[[Dict, object], object]
    of_scan: Callable[[Dict, list, Optional[Callable[[], object]]], object]
    signature: Callable[[object, list], tuple] = lambda root, paths: ()
    # whether a look-up through the index searches the glob uses of the family's code and can be cut at its limit:
    # edge_cut_files reads the rows so marked (and only those), whose index offers targets(path, importer, scope) and
    # glob_search_cuts() (only such a family's importers can leave an edge out)
    searches_globs: bool = False
    # for a row marked searches_globs: the key of the scan results that holds the family's model (the crate model
    # under rust_crates), which the digest of edge_cut_files' kept answer reads; a marked row without one is refused
    scan_model: Optional[str] = None


def _files(project_map: Dict) -> list:
    return list(project_map.get("files") or ())


def _jvm_of_scan(project_map: Dict, files: list, given: Optional[Callable]) -> JvmPackageIndex:
    builds = project_map.get("jvm_builds")
    if not isinstance(builds, dict):
        builds = given().builds if given is not None else {}
    return JvmPackageIndex(files, builds=builds)


def _rust_of_scan(project_map: Dict, files: list, given: Optional[Callable]) -> RustModuleIndex:
    model = project_map.get("rust_crates")
    if not isinstance(model, dict):
        model = build_crate_model(files, (given().model.get("manifests") if given is not None else {}) or {})
    return RustModuleIndex(model, files, project_map.get("imports"))


def _php_of_scan(project_map: Dict, files: list, given: Optional[Callable]) -> PhpPackageIndex:
    model = project_map.get("php_packages")
    if not isinstance(model, dict):
        model = build_package_model((given().model.get("manifests") if given is not None else {}) or {})
    return PhpPackageIndex(model, files, project_map.get("imports"))


def _swift_of_scan(project_map: Dict, files: list, given: Optional[Callable]) -> SwiftModuleIndex:
    model = project_map.get("swift_packages")
    if not isinstance(model, dict):
        model = given().model if given is not None else {}
    return SwiftModuleIndex(model, files, project_map.get("imports"))


def _csharp_of_scan(project_map: Dict, files: list, given: Optional[Callable]) -> CsharpProjectIndex:
    model = project_map.get("csharp_projects")
    if not isinstance(model, dict):
        model = given().model if given is not None else {}
    return CsharpProjectIndex(model, files, project_map.get("imports"))


def _go_of_scan(project_map: Dict, given: Optional[Callable]) -> Dict[str, str]:
    modules = project_map.get("go_modules")
    if isinstance(modules, dict):
        return dict(modules)
    return dict(given().go_modules) if given is not None else {}


def _cpp_of_scan(project_map: Dict, files: list, given: Optional[Callable]) -> CppProjectIndex:
    model = project_map.get("cpp_projects")
    if not isinstance(model, dict):
        model = given().model if given is not None else {}
    return CppProjectIndex(model, files, project_map.get("imports"))


# The build files the C++ project model reads or depends on: the compilation database, the CMakeLists.txt files of
# the CMake-directory roots and the other C++ build files (source_walk.CPP_BUILD_FILES, which hold both)
CPP_MANIFESTS = tuple(dict.fromkeys(("compile_commands.json", "CMakeLists.txt") + CPP_BUILD_FILES))

# The disk-index families, by family name (languages.language_family)
FAMILY_INDEXES: Dict[str, FamilyIndex] = {
    "jvm": FamilyIndex(
        "jvm_packages", GRADLE_SETTINGS_FILES + GRADLE_BUILD_FILES + (MAVEN_BUILD_FILE,),
        lambda project_map, root: JvmPackageIndex(_files(project_map),
                                                  builds=project_jvm_builds(project_map, root)),
        _jvm_of_scan, lambda root, paths: ancestor_manifest_signature(
            root, paths, GRADLE_SETTINGS_FILES + GRADLE_BUILD_FILES + (MAVEN_BUILD_FILE,))),
    "rust": FamilyIndex(
        "rust_crates", (CARGO_MANIFEST,),
        lambda project_map, root: RustModuleIndex(project_rust_crates(project_map, root), _files(project_map),
                                                  project_map.get("imports")),
        _rust_of_scan, lambda root, paths: ancestor_manifest_signature(root, paths, (CARGO_MANIFEST,)),
        searches_globs=True, scan_model="rust_crates"),
    "php": FamilyIndex(
        "php_packages", (COMPOSER_MANIFEST,),
        lambda project_map, root: PhpPackageIndex(project_php_packages(project_map, root), _files(project_map),
                                                  project_map.get("imports")),
        _php_of_scan, lambda root, paths: ancestor_manifest_signature(root, paths, (COMPOSER_MANIFEST,))),
    "csharp": FamilyIndex(
        "csharp_projects", CSHARP_MANIFESTS,
        lambda project_map, root: CsharpProjectIndex(project_csharp_projects(project_map, root), _files(project_map),
                                                     project_map.get("imports")),
        _csharp_of_scan, csharp_manifest_signature),
    "swift": FamilyIndex(
        "swift_packages", (SWIFT_MANIFEST, SWIFT_MANIFEST_VARIANTS, XCODE_PROJECT_FILE),
        lambda project_map, root: SwiftModuleIndex(project_swift_packages(project_map, root), _files(project_map),
                                                   project_map.get("imports")),
        _swift_of_scan, swift_manifest_signature),
    "cpp": FamilyIndex(
        "cpp_projects", CPP_MANIFESTS,
        lambda project_map, root: CppProjectIndex(project_cpp_projects(project_map, root), _files(project_map),
                                                  project_map.get("imports")),
        _cpp_of_scan, cpp_manifest_signature),
    "r": FamilyIndex("r_packages", R_MANIFESTS, r_index_of_project, r_index_of_scan, r_manifest_signature),
}

# The Go modules (go_modules.find_go_modules) and the JS workspaces (js_workspaces) as family indexes of the resolution
# context: the families whose model the scan results carry, read from manifests alone (the table's
# MANIFEST_INDEX_FAMILIES). They are no disk-index families (core keeps FAMILY_INDEXES for those), so they sit in a
# table of their own, and RESOLUTION_INDEXES is every family index the resolution context is built from
# (ResolutionContext.from_project_map); the declared links between the Go modules are its go_links field
GO_INDEX = FamilyIndex(
    "go_modules", (GO_MOD, GO_WORK),
    lambda project_map, root: dict(project_go_modules(project_map, root)),
    lambda project_map, files, given: _go_of_scan(project_map, given),
    lambda root, paths: ancestor_manifest_signature(root, paths, (GO_MOD, GO_WORK)))
JS_INDEX = FamilyIndex("js_workspaces", JS_INDEX_MANIFESTS, js_index_of_project, js_index_of_scan, js_manifest_signature)
MANIFEST_INDEXES: Dict[str, FamilyIndex] = {"go": GO_INDEX, "js": JS_INDEX}
RESOLUTION_INDEXES: Dict[str, FamilyIndex] = {**FAMILY_INDEXES, **MANIFEST_INDEXES}


def rust_import_scopes(project_map: Optional[Dict]) -> Dict[str, Dict[int, str]]:
    """{Rust file (a normalized project-relative path): {import index: the inline module it is written in}} from the
    import_scopes of scan entries; an index a file does not list is written at file level ("")"""
    return import_scopes_of(project_map, (".rs",))


def import_scopes_of(project_map: Optional[Dict], suffixes: Tuple[str, ...]) -> Dict[str, Dict[int, str]]:
    """rust_import_scopes for the files with one of suffixes"""
    scopes: Dict[str, Dict[int, str]] = {}
    for entry in (project_map or {}).get("files") or ():
        if isinstance(entry, dict) and str(entry.get("path", "")).endswith(suffixes):
            scopes[posixpath.normpath(str(entry["path"]).replace("\\", "/"))] = {
                item[0]: str(item[1]) for item in entry.get("import_scopes") or ()
                if isinstance(item, (list, tuple)) and len(item) > 1 and isinstance(item[0], int)}
    return scopes


# The answers of edge_cut_files last given: (the digest of what the answer is read from, the importers cut), at most
# EDGE_CUTS_HELD, the newest last; the digest (_edge_digest) stands for the scan results, which are not held (a
# long-lived server would otherwise keep old scans of a large project alive: the second look's L1)
EDGE_CUTS_HELD = 4
_edge_cuts: List[Tuple[bytes, frozenset]] = []
_edge_cuts_lock = threading.Lock()


def edge_cut_files(project_map: Optional[Dict], root=None) -> frozenset:
    """The one place that finds the searches through glob uses cut on the way to a dependency edge of scan results (the
    independent look of 2026-12-12, H2): the importers (project-relative paths) a look-up of whose use paths had its search through glob
    uses cut at its limit (rust_globs.GLOB_SEARCH_BUDGET; the index's glob_search_cuts), so that an edge it would have
    given, and every cycle through it, may be missing; empty when every look-up ran to its end. Every reader of the
    edges (the cycles, the layer edges, the diagrams, graph.json, the trend) takes its note from edge_cut, which asks here
    for these cuts and the scan entries for theirs. The families read are the rows of FAMILY_INDEXES whose look-ups search glob uses (the column
    searches_globs), their files those with the family's suffixes (the table of languages). Computed once a load:
    every use path of those files resolved once, in the inline module it is written in, through an index of the scan
    results (the one the row gives every reader), the answer kept for these scan results; scan results without such
    an importer build nothing"""
    project_map = project_map or {}
    imports = project_map.get("imports") or {}
    families = [(name, row, tuple(family_suffixes(name))) for name, row in FAMILY_INDEXES.items() if row.searches_globs]
    read = [(row, suffixes, [(posixpath.normpath(str(path).replace("\\", "/")), held)
                             for path, held in imports.items() if str(path).endswith(suffixes)])
            for name, row, suffixes in families]
    read = [item for item in read if item[2]]
    if not read:
        return frozenset()
    key = _edge_digest(project_map, root, [(row, suffixes) for row, suffixes, _ in read])
    with _edge_cuts_lock:
        for held, cuts in _edge_cuts:
            if held == key:
                return cuts
    cuts = frozenset()
    for row, suffixes, importers in read:
        index = row.of_project(project_map, root)
        scopes = import_scopes_of(project_map, suffixes)
        for importer, held in importers:
            numbered = scopes.get(importer)
            for number, imp in enumerate(held or ()):
                index.targets(str(imp), importer, None if numbered is None else numbered.get(number, ""))
        cuts |= index.glob_search_cuts()
    with _edge_cuts_lock:
        _edge_cuts.append((key, cuts))
        del _edge_cuts[:-EDGE_CUTS_HELD]
    return cuts


def _edge_digest(project_map: Dict, root, families) -> bytes:
    """A digest of everything edge_cut_files reads of scan results for these (row, suffixes): the root, the limit of
    the glob search, the scan entries and the imports of the files with the suffixes, and the model the scan results
    hold for the row (under its scan_model), so that equal digests give the same answer without the scan results
    being held"""
    import hashlib
    import json
    from .rust_globs import GLOB_SEARCH_BUDGET  # the limit the searches were cut at is part of the answer
    digest = hashlib.blake2b(f"{root}\0{GLOB_SEARCH_BUDGET}".encode("utf-8", "replace"), digest_size=32)
    imports = project_map.get("imports") or {}
    for row, suffixes in families:
        if not row.scan_model:
            raise ValueError(f"the row {row.field} is marked searches_globs but names no scan_model: the answer kept "
                             f"for its scan results could not be told apart by its model")
        entries = [entry for entry in project_map.get("files") or ()
                   if isinstance(entry, dict) and str(entry.get("path", "")).endswith(suffixes)]
        held = {str(path): value for path, value in imports.items() if str(path).endswith(suffixes)}
        for part in (row.field, entries, held, project_map.get(row.scan_model)):
            digest.update(json.dumps(part, sort_keys=True, default=repr).encode("utf-8", "replace"))
            digest.update(b"\0")
    return digest.digest()


# The rule of the cut of the edges: the limit of the glob search of one look-up, rust_globs.GLOB_SEARCH_BUDGET (a
# number of that module, not yet a row of budgets.TABLE)
EDGE_CUT_RULE = "rust glob search"
# The checks a record made here leaves short: the cycles found on the edges
EDGE_CUT_CHECKS = ("dependency_cycle",)
# The rule of the record of cuts of several rules, which has no one limit
EDGES_CUT_RULE = "dependency edges"
# The sentence of the record of several cuts of the edges: {files} counts the files, always; {names} names some of
# them (visible.bounded_names, the one holder of the width and of the count of the rest), or the one file whole;
# {kinds} names each limit reached and the number of its cuts, then the cuts of every other cause; {before} says which
# stand only on the side compared with
EDGES_CUT_NOTE = ("dependency edges and the dependency cycles found on them: {files} ({names}) {are} cut ({kinds}){before}"
                  ", so an edge, and a cycle through it, may be missing")
LIMITS_REACHED = "limits reached: {limits}"
# What {before} says when every cut, or some of the cuts, stand only on the side a comparison starts from (the project
# before a write, the revision of check --base, the last commit)
ONLY_BEFORE = ", only in the state before the change"
SOME_BEFORE = ", {count} of these cuts only in the state before the change"


def edge_cut(project_map: Optional[Dict], root=None, also: Optional[Dict] = None, shown=None,
             renames: Optional[Dict[str, str]] = None):
    """The one place that decides and says whether the dependency edges of scan results are whole: the one record
    (result_notes.Cut) of every cut that leaves them short, the glob search's and the scan entries' alike
    (_cuts_by_file), None when every edge is whole. Its note is the one note of every output that reads the edges, the
    cycle step of a check included (the designer's answer 9 (c) of 2026-12-20 and his word of 2026-12-23 on ledger row
    N-258: "if several files are cut, the note names some and ends 'and N more'"); the names it shows go through shown.
    One cut is said in its own words (its record as it is); several, or one of also alone, as one record that counts
    their files (_counted_cut), whose files is the whole list. also, the other side of
    a comparison (what stood before the change), is not added up with project_map: a cut of it counts only for a file
    and a rule project_map has no cut of, so a cut statement that moved by a line is one cut, and it is said to stand
    before the change, for the project as it is holds no such statement; a file the change renamed (renames, {old path:
    new path}, as the comparison pairs them: core_cycles.CommitChange) is one file, under its new path, where project_map
    holds a file of that path; a file moved out of the project (its new path None) or to a name the scan does not read
    keeps its old name, and its cut stands before the change alone"""
    now = _cuts_by_file(project_map, root, shown)
    held = {(file, record.rule) for file, record in now}
    scanned = {str(entry.get("path", "")) for entry in (project_map or {}).get("files") or () if isinstance(entry, dict)}
    renamed = {old: new for old, new in (renames or {}).items() if new in scanned}.get
    before = [] if also is None else [(renamed(file, file), record) for file, record in _cuts_by_file(also, root, shown)
                                      if (renamed(file, file), record.rule) not in held]
    if not now and not before:
        return None
    return now[0][1] if len(now) == 1 and not before else _counted_cut(now, before, shown)


def _cuts_by_file(project_map: Optional[Dict], root, shown) -> List[Tuple[str, object]]:
    """(file, record) of every cut that leaves the edges of scan results short: one for each importer whose search
    through glob uses was cut (edge_cut_files), its words naming it through shown, then each record of the scan entries
    (_entry_records)"""
    from . import rust_globs
    from .result_notes import Cut
    return [(file, Cut(cause="budget", rule=EDGE_CUT_RULE, words=rust_globs.edge_search_note(file, shown),
                       checks=EDGE_CUT_CHECKS, limit=rust_globs.GLOB_SEARCH_BUDGET))
            for file in sorted(edge_cut_files(project_map, root))] + _entry_records(project_map)


def _counted_cut(now: List[Tuple[str, object]], before: List[Tuple[str, object]], shown):
    """The one record of several cuts of the edges (or of cuts only the side compared with has): EDGES_CUT_NOTE, with the
    whole list of the files in files. Its rule and limit are the cuts' own when they share one, else EDGES_CUT_RULE and no
    limit (the sentence names each); its cause the first of CAUSES among theirs"""
    from .result_notes import CAUSES, Cut
    from .visible import bounded_names, count_noun, verb_for, visible
    files = sorted({file for file, _ in now + before})
    records = [record for _, record in now + before]
    since = "" if not before else SOME_BEFORE.format(count=len(before)) if now else ONLY_BEFORE
    alike = len({record.rule for record in records}) == 1
    # the width is counted on the names as they are shown (the designer's answer 3 of 2026-12-23: "48 characters on the
    # transformed value, before the quotes"): escaped here, so that the escape of the whole line adds nothing, but for a
    # shown that writes one character for each itself (visible.repository_name); str, the Python API's in generate_rules,
    # writes none
    names = [visible(file) for file in files] if shown in (None, str) else files
    # one file, however many cuts it has: its path stands whole at any length, "the only locator of the one cut file" in a
    # text (the designer's letter 8 (a) of 2026-12-24); the width is for a list of names
    named = (shown or str)(names[0]) if len(names) == 1 else bounded_names(names, shown or str)
    return Cut(cause=min({record.cause for record in records}, key=CAUSES.index),
               rule=records[0].rule if alike else EDGES_CUT_RULE,
               words=EDGES_CUT_NOTE.format(files=count_noun(len(files), "file"), names=named,
                                           are=verb_for(len(files), "is"), kinds=_kinds_of(records), before=since),
               checks=EDGE_CUT_CHECKS, limit=records[0].limit if alike else None, files=tuple(files))


def _kinds_of(records: List) -> str:
    """The kinds of the cuts of records, each with its number: the budgets reached by their rows' names, in the order of
    the names, then every other cause ("limits reached: rust glob search 2, rust use trees 48; not read 3")"""
    from collections import Counter
    limits = Counter(record.rule for record in records if record.cause == "budget")
    others = Counter(record.cause.replace("_", " ") for record in records if record.cause != "budget")

    def counted(numbers) -> str:
        return ", ".join(f"{name} {number}" for name, number in sorted(numbers.items()))
    return "; ".join(([LIMITS_REACHED.format(limits=counted(limits))] if limits else [])
                     + ([counted(others)] if others else []))


def edge_cut_value(project_map: Optional[Dict], root=None) -> Optional[Dict]:
    """The value of the key edges_cut, the whole of the cut of the edges of scan results for a program, in the one form it
    has in every output that has it (the designer's letter 7 (a) of 2026-12-24): the one record as an answer gives it
    (result_notes.Cut.as_object); files, "every cut file, including cuts with no record of their own, such as a Rust glob
    search"; and records, "one per recorded cut, with file, line, rule and limit", those four alone (the whole record stands
    in skips, where the line is named at). None when every edge is whole"""
    record = edge_cut(project_map, root)
    if record is None:
        return None
    return {**record.as_object(), "files": sorted({file for file, _ in _cuts_by_file(project_map, root, None)}),
            "records": [{"file": file, "line": kept.at, "rule": kept.rule, "limit": kept.limit}
                        for file, kept in _entry_records(project_map)]}


def _entry_records(project_map: Optional[Dict]) -> List[Tuple[str, object]]:
    """(file, record) of each record the scan entries of scan results keep that leaves the edges short
    (Cut.leaves_edges_short: a link not read, a Rust use tree past its budget), each once, in the entries' order; the
    file is the one the record names (its file, or its source for a file not read), else its entry's"""
    from .result_notes import Cut
    found: Dict = {}
    for entry in (project_map or {}).get("files") or ():
        for values in (entry.get("cuts") or ()) if isinstance(entry, dict) else ():
            record = Cut.from_entry(values)
            if record.leaves_edges_short():
                found.setdefault((record.file or record.source or str(entry.get("path", "")), record))
    return list(found)


def edge_cut_notes(project_map: Optional[Dict], root=None, also: Optional[Dict] = None, shown=None) -> List[str]:
    """The note every output that reads the dependency edges of scan results gives: [the note of edge_cut], one
    however many files are cut, [] when every edge is whole; with also, one for the two sides of a comparison; with
    shown (the notes of generate_rules: design K12, line Q), each name of the repository it shows written through
    shown, but for the path of a single link not read, which stands inside its record's own words
    (result_notes.NAMED_IN_THE_WORDS). The string is the record's own line (result_notes.Cut.line), the note of the
    key edges_cut byte for byte"""
    record = edge_cut(project_map, root, also, shown)
    return [record.line(shown)] if record is not None else []


class ImportResolver:
    """Resolve import strings to file paths inside the project; keep the original string when no unique match
    exists.

    - Python absolute imports: to the one project file python_places.PythonPlaces.file gives, which says where it is
      looked up (from pkg import name is recorded as pkg.name when that is a module or package of the project,
      python_scan.recorded_imports, else as pkg);
    - Python relative imports: .mod, ..pkg.mod, . (the package itself); not resolved when they go above the
      project root;
    - Relative paths starting with ./ or ../ (JS/TS, and any other importer without a branch of its own, such as a
      PHP require): ./x and ../x try files first (the file name as written, the common JS/TS extensions, and the
      TS source file for .js -> .ts), then an index in the directory; ".", ".." and paths ending in / try only
      the index (js_candidates); another import of a JS/TS importer resolves to the first scanned file among the
      paths its aliases (tsconfig.json or jsconfig.json paths and baseUrl, package.json imports; js_aliases) and then
      the workspace packages of its workspace give it (the js_workspaces of the context, JsWorkspaceIndex.steps),
      each read the same way; other non-relative paths, such as the names of installed packages, are not resolved;
    - Go imports (from a .go importer): the import path names a package directory through the project's Go
      modules (go_modules, {directory prefix: module path}, see go_modules.find_go_modules), and resolves to every
      non-test .go file directly in that directory (resolve_targets; resolve returns the first of them). Imports
      under no module of the project (the standard library, third-party modules) are not resolved;
    - Java and Kotlin imports (from a .java or .kt importer): resolved through the package index of the project's Java
      and Kotlin files (the jvm_packages of the context, see JvmPackageIndex) to every file that declares what the
      import names (resolve_targets; resolve returns the first of them); a wildcard import of a package reaches only
      the files that declare a name the importer uses, when its entry records those names (referenced_names);
    - Rust use paths (from a .rs importer): resolved through the module index of the project's crates (the
      rust_crates of the context, see rust_crates.RustModuleIndex) to the file of the module they name (crate::,
      self::, super::, a child module, or a crate of the project), or to none for an external path;
    - PHP use imports (from a .php importer): resolved through the autoload index of the project's Composer packages
      (the php_packages of the context, see php_packages.PhpPackageIndex) to the file a PSR-4 or PSR-0 prefix or the
      classmap gives a class, or to the files that declare a function or constant, or to none for an external name;
      a PHP include (./x.php, ../x.php) to the file of exactly that path relative to the importer
      (php_packages.include_target: no extension is added and no index file tried, as PHP loads it);
    - C# usings (from a .cs importer): resolved through the project index of the project's C# files (the
      csharp_projects of the context, see csharp_projects.CsharpProjectIndex) to the files declaring a type the
      importer references in the namespace the using names (using static and type aliases: the files of the type),
      or to none for an external using; the files the enclosing namespaces and the project's global usings give,
      which no import of the file names, come from implicit_targets;
    - Swift imports (from a .swift importer): resolved through the module index of the project's Swift files (the
      swift_packages of the context, see swift_packages.SwiftModuleIndex) to the files of the module the import names
      (among the modules the importer sees) that declare a type the importer references (a declaration import: the
      files declaring its name), or to none for an external module; the files of the importer's own module declaring
      a type it references come from implicit_targets;
    - C++ includes (from a C++ importer, languages.CPP_SUFFIXES: local:x for #include "x", system:x for #include <x>):
      resolved through the project index of the project's C++ files (the cpp_projects of the context, see
      cpp_projects.CppProjectIndex) to the one scanned file the includer's directory, the include roots and the
      suffix match give, or to none; every include that reaches no file is kept by the graph.json export;
    - R references (from an R importer, languages.R_SUFFIXES in any case): resolved through the package index of
      the project's R files (the r_packages of the context, r_packages.RPackageIndex: a source to its file or every
      script below its directory, pkg::member to its defining file; the rest kept as strings, see external_name).
    The Go modules and the package index come from the project's resolution context (context, see
    ResolutionContext.from_project_map); go_modules alone stands for a context with only those Go modules.
    """

    # Matches the code file rule (checkers.base.PYTHON_EXTENSIONS); Cython's .pyx is not a code file
    PYTHON_SUFFIXES = PYTHON_SUFFIXES

    @classmethod
    def stdlib_modules(cls) -> frozenset:
        """Top-level module names of the standard library, as the interpreter lists them (sys.stdlib_module_names)"""
        import sys
        return frozenset(sys.stdlib_module_names)

    GO_SUFFIX = ".go"
    GO_TEST_SUFFIX = "_test.go"

    def __init__(self, file_paths, go_modules: Optional[Dict[str, str]] = None,
                 context: Optional[ResolutionContext] = None):
        self.files = {posixpath.normpath(str(p).replace("\\", "/")) for p in file_paths if p}
        # The project's resolution context; go_modules alone stands for a context with only those Go modules
        self.context = context if context is not None else ResolutionContext(go_modules=dict(go_modules or {}))
        self.python_places = PythonPlaces(self.files, self.stdlib_modules(), self.context.python_start)
        self.go_modules: Dict[str, str] = self.context.go_modules
        # Package directory -> its non-test .go files (sorted by path)
        self._go_packages: Dict[str, List[str]] = {}
        for path in sorted(self.files):
            if path.endswith(self.GO_SUFFIX) and not path.endswith(self.GO_TEST_SUFFIX):
                self._go_packages.setdefault(posixpath.dirname(path), []).append(path)

    def _python_relative(self, importer: str, imp: str) -> Optional[str]:
        level = len(imp) - len(imp.lstrip("."))
        rest = imp[level:]
        base_dir = posixpath.dirname(importer)
        for _ in range(level - 1):
            if not base_dir:
                return None  # above the project root
            base_dir = posixpath.dirname(base_dir)
        if rest:
            module_path = rest.replace(".", "/")
            return self.python_places.file_of(posixpath.join(base_dir, module_path))
        return self.python_places.file_of(base_dir)

    @staticmethod
    def js_candidates(base: str, index_only: bool = False) -> List[str]:
        """The paths a JS/TS import of base (a project-relative path, "" for the root) is tried as, in order: the
        name as written, the JS/TS extensions, the TS source of a .js name, then an index in the directory (the
        index alone with index_only)"""
        candidates = []
        if not index_only and base:
            candidates += [base + ext for ext in JS_EXTENSIONS]
            stem, suffix = posixpath.splitext(base)
            candidates += [stem + ts for ts in TS_SOURCE_FOR.get(suffix, ())]
        index = base + "/index" if base else "index"
        return candidates + [index + ext for ext in JS_EXTENSIONS[1:]]

    def _js_relative(self, importer: str, imp: str) -> Optional[str]:
        base = posixpath.normpath(posixpath.join(posixpath.dirname(importer), imp))
        if base == ".." or base.startswith("../"):
            return None  # above the project root
        candidates = self.js_candidates("" if base == "." else base, imp in (".", "..") or imp.endswith("/"))
        return next((candidate for candidate in candidates if candidate in self.files), None)

    def _js_workspace(self, importer: str, imp: str) -> Optional[str]:
        """The first scanned file among the paths an alias or a workspace name gives the import, in the rule's order
        (JsWorkspaceIndex.steps); None when no step names a scanned file"""
        for base, _ in self.context.js_workspaces.steps(imp, importer):
            for candidate in self.js_candidates(base.rstrip("/"), base.endswith("/")):  # /: a directory's index
                if candidate in self.files:
                    return candidate
        return None

    def go_package_targets(self, imp: str, importer: str = "") -> List[str]:
        """The non-test .go files of the package directory a Go import path names (sorted, importer left out); empty
        when the import lies outside the project's Go modules or the directory holds no such file"""
        links = self.context.go_links
        directory = go_package_dir(str(imp), self.go_modules, importer or None if links is not None else None, links)
        if directory is None:
            return []
        importer = posixpath.normpath(str(importer).replace("\\", "/")) if importer else ""
        return [path for path in self._go_packages.get(directory, ()) if path != importer]

    RUST_SUFFIX = ".rs"
    PHP_SUFFIX = ".php"
    CSHARP_SUFFIX = ".cs"
    SWIFT_SUFFIX = ".swift"

    @staticmethod
    def _is_jvm(importer: str) -> bool:
        return posixpath.splitext(importer)[1].lower() in JVM_SUFFIXES

    def _is_php_use(self, importer: str, imp: str) -> bool:
        """Whether an import of a .php importer is a use import (not an include: ./x.php, ../x.php)"""
        text = str(imp)
        return importer.endswith(self.PHP_SUFFIX) and text not in (".", "..") and not text.startswith(("./", "../"))

    def _php_targets(self, importer: str, imp: str) -> List[str]:
        """The project files an import of a .php importer reaches: through the autoload index for a use import, the
        file of exactly the path an include names otherwise"""
        if self._is_php_use(importer, imp):
            return self.context.php_packages.targets(str(imp), importer)
        target = include_target(str(imp), importer)
        return [target] if target is not None and target in self.files and target != importer else []

    def resolve_targets(self, importer: str, imp: str, scope: Optional[str] = None) -> List[str]:
        """Every project file an import reaches: for a Go importer, the non-test .go files of the imported package
        (see go_package_targets); for a Java or Kotlin importer, the files the package index gives
        (JvmPackageIndex.targets); for a Rust importer, the file the module index gives (RustModuleIndex.targets, with
        scope the inline module the path is written in when known);
        for a PHP importer, the files the autoload index gives a use import (PhpPackageIndex.targets) and the file of
        exactly the path an include names (php_packages.include_target); for an R importer, the files the package
        index gives (RPackageIndex.targets); for other importers, the one file resolve finds, or none"""
        importer = posixpath.normpath(str(importer).replace("\\", "/"))
        if is_r_path(importer):
            return self.context.r_packages.targets(str(imp), importer)
        if importer.endswith(self.GO_SUFFIX):
            return self.go_package_targets(imp, importer)
        if importer.endswith(self.RUST_SUFFIX):
            return self.context.rust_crates.targets(str(imp), importer, scope)
        if importer.endswith(self.PHP_SUFFIX):
            return self._php_targets(importer, imp)
        if importer.endswith(self.CSHARP_SUFFIX):
            return self.context.csharp_projects.targets(str(imp), importer)
        if importer.endswith(self.SWIFT_SUFFIX):
            return self.context.swift_packages.targets(str(imp), importer)
        if is_cpp_path(importer):
            return self.context.cpp_projects.targets(str(imp), importer)
        if self._is_jvm(importer):
            index = self.context.jvm_packages
            return index.targets(imp, importer, index.referenced_names(importer))
        target = self.resolve(importer, imp)
        return [target] if target in self.files else []

    def keeps_unresolved(self, importer: str, imp: str, scope: Optional[str] = None) -> bool:
        """Whether graph.json links an import reaching no project file to its string: every Python,
        JavaScript/TypeScript and Go import, the project's own too; in Java, Kotlin, Rust, PHP, C# and Swift only an
        external one, so not a Java or Kotlin import under a package of the project (JvmPackageIndex.is_external says
        no, as for a wildcard whose package declares no name the importer uses), nor a Rust path that is the project's
        own (RustModuleIndex.is_external is false: crate::, self::, super:: and the project's crates) and names nothing
        found, nor a PHP use import that is the project's own (PhpPackageIndex.is_external is false: a scanned file the
        importer sees declares its namespace or one below it, or a project prefix the importer sees maps it into a
        directory with scanned PHP files the importer sees; a name merely under a project prefix, such as
        Composer\\Pcre\\Preg under Composer\\, is external) nor a PHP include, nor a C# using that is the project's own
        (CsharpProjectIndex.is_external is false: a file the importer sees declares its namespace exactly, or it is the
        RootNamespace or AssemblyName of a project the importer sees or a .-segment prefix of one; a using static or an
        alias whose type resolution finds or whose type's namespace such a file declares exactly), nor a Swift import of
        the project's own module (SwiftModuleIndex.is_external is false: a target of a scanned package or an Xcode-only
        directory module of exactly that name holds a .swift file), whether or not the importer sees it; every C++
        include is kept (P10: a missing config.h stays visible), and an R one as RPackageIndex.keeps_unresolved says"""
        importer = posixpath.normpath(str(importer).replace("\\", "/"))
        if importer.endswith(self.RUST_SUFFIX):
            return self.context.rust_crates.is_external(str(imp), importer, scope)
        if importer.endswith(self.PHP_SUFFIX):
            return self._is_php_use(importer, imp) and self.context.php_packages.is_external(str(imp), importer)
        if importer.endswith(self.CSHARP_SUFFIX):
            return self.context.csharp_projects.is_external(str(imp), importer)
        if importer.endswith(self.SWIFT_SUFFIX):
            return self.context.swift_packages.is_external(str(imp), importer)
        if is_cpp_path(importer) or is_r_path(importer):  # P10: a C++ include keeps its string, an R one as the index says
            return not is_r_path(importer) or self.context.r_packages.keeps_unresolved(str(imp), importer)
        if self._is_jvm(importer):
            return self.context.jvm_packages.is_external(str(imp), importer=importer)
        return True

    def external_name(self, importer: str, imp: str) -> str:
        """The string graph.json links to for an import that reaches no file and keeps its string: for an R importer
        package:<pkg> for a pkg::member reference (RPackageIndex.external_name), else the import itself"""
        return self.context.r_packages.external_name(str(imp)) if is_r_path(str(importer)) else str(imp)

    def implicit_targets(self, importer: str) -> List[str]:
        """The project files a file links to through no import of its own: for a C# importer, the files the
        enclosing namespaces, the global namespace and its project's global usings declared elsewhere give
        (CsharpProjectIndex.implicit_targets); for a Swift importer, the files of its own module declaring a type it
        references (SwiftModuleIndex.implicit_targets); none for every other importer (a C++ file reaches other files
        through its includes only, CppProjectIndex.implicit_targets)"""
        importer = posixpath.normpath(str(importer).replace("\\", "/"))
        if importer.endswith(self.CSHARP_SUFFIX):
            return self.context.csharp_projects.implicit_targets(importer)
        if importer.endswith(self.SWIFT_SUFFIX):
            return self.context.swift_packages.implicit_targets(importer)
        if is_cpp_path(importer):
            return self.context.cpp_projects.implicit_targets(importer)
        return []

    def resolve(self, importer: str, imp: str) -> str:
        importer = posixpath.normpath(str(importer).replace("\\", "/"))
        imp = str(imp)
        if importer.endswith((self.GO_SUFFIX, self.RUST_SUFFIX, self.PHP_SUFFIX, self.CSHARP_SUFFIX, self.SWIFT_SUFFIX)) \
                or self._is_jvm(importer) or is_cpp_path(importer) or is_r_path(importer):
            targets = self.resolve_targets(importer, imp)
            return targets[0] if targets else imp
        if importer.endswith(self.PYTHON_SUFFIXES):
            if imp.startswith("."):
                return self._python_relative(importer, imp) or imp
            return self.python_places.file(importer, imp) or imp
        if imp in (".", "..") or imp.startswith(("./", "../")):
            return self._js_relative(importer, imp) or imp
        return self._js_workspace(importer, imp) or imp
