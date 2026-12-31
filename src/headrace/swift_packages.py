"""
Swift packages - the module model of a project's Swift files and the module index the checks read

The model (swift_package_model) maps each scanned .swift file to its module, read from the project's Package.swift
manifests; it is built per scan, never cached per file, and carried in the scan results as swift_packages:

    {"packages": {package dir: {"name": ..., "products": {product: [target, ...]},
                                "targets": {target: {"kind", "path", "dependencies", "test", "exported", "exclude",
                                                     "sources"}}}},
     "files": {path: module key},
     "projects": {project path: {"name": ..., "targets": {target: {"product_type", "test", "module_name", "folder",
                                                                  "folders", "additions", "dependencies"}}}}}

A package dir is relative to the project root, "." for the root. The module key of a target is
"<package dir>/<target>" (./App, Sub/Pkg/Core); the implicit module of a package is "<package dir>/", the module of an
Xcode-only top-level directory "<dir>/", and the module of the files directly in the root of an Xcode-only
repository "", and the module of a target of an Xcode project file "<project path>/<target>"
(Backyard Birds.xcodeproj/Backyard Birds, Example/iOS Example.xcodeproj/iOS Example). kind is target, executableTarget, testTarget, macro, plugin, systemLibrary, binaryTarget or
conventional; test is true for a test target; dependencies are the dependency strings as written ("Name" for a
target of the same package, product:<package>/<name> for a product); exported the module names its files
@_exported import; exclude and sources the target's exclude: and sources: paths, project-relative and sorted (sources
None when the manifest gives none), so a file not yet scanned is placed as the scan places it (SwiftModuleIndex.owner).
projects (present only when an Xcode project file gave targets; see swift_xcode.read_pbxproj) holds, per .xcodeproj
path, its name (the stem) and its targets: product_type, test (a unit-test or UI-testing bundle), module_name (from
the literal PRODUCT_MODULE_NAME or PRODUCT_NAME, else the target name), folder (the directory directly below the
project's directory that holds every file of the target, the module's second name; None when there is none), folders
(the owned synchronized folders with their exclusions, relative to the folder), additions (present only when an exception
set adds entries to the target: per synchronized folder it does not own, the entries added, relative to the folder; a
file being written there is placed as the scan places it) and dependencies (the targets of the project it depends on).

The module index (SwiftModuleIndex) answers the checks' questions about a file from such a model: its module, its
package, whether it is test code, which test modules test it.

The model is read from the manifests on the way from each .swift file up to the root (read_package_manifest, a
literal and linear read of Package.swift that never evaluates it; see swift_package_model for the rules that give
each file its module). The index (SwiftModuleIndex) also says which modules a file sees (visible, sees,
compile_together) and resolves each file's imports and referenced type names to the files they link to (links,
targets, implicit_targets, is_external, locate), as the import resolver, the layer check, cycles and graph.json read
them.
"""
import os
import posixpath
import re
import stat
from typing import Dict, FrozenSet, Iterable, List, NamedTuple, Optional, Set, Tuple

from .languages import SWIFT_MANIFEST, SWIFT_SUFFIXES, XCODE_PROJECT_FILE, is_swift_manifest  # noqa: F401
from .log import write_log  # noqa: F401 (still offered here)
from .project_paths import _ancestors, _rel, join_written
from .source_masking import mask_source, newline_offsets  # noqa: F401 (still offered here)
from .swift_symbols import is_swift_test_path  # noqa: F401 (still offered here)
from .swift_xcode import _MAX_PBXPROJ_BYTES, read_pbxproj  # noqa: F401 (still offered here)
# The manifest reader lives in swift_manifest; every name is re-exported from here
from .swift_manifest import (_CLOSERS, _DEPENDENCY_CALLS, _MANIFEST_TOKEN, _MAX_MANIFEST_BYTES,  # noqa: F401
                             _MAX_NESTING, _OPENERS, _VALUE_ENDS, PRODUCT_KINDS, TARGET_KINDS, _bindings,
                             _bracket_pairs, _empty_manifest, _Manifest, _manifest_tokens, _target_regions,
                             read_package_manifest)
# The reading of the manifests and the Xcode project files, the Xcode targets, and the path helpers the model and the
# module index share live in swift_package_files; every name is re-exported from here
from .swift_package_files import (_MAX_FOLDER_SETS, _MODEL_OUTPUT_FACTOR, _PBXPROJ_MEMO,  # noqa: F401
                                  _PBXPROJ_MEMO_CHARACTERS, _PBXPROJ_MEMO_SIZE, _XCODE_PROJECT_SUFFIX, _below,
                                  _Directory, _FolderOwners, _at_or_under_one, _holds, _in_project, _is_swift_source,
                                  _join, _note_local_dependencies, _over_budget_warning, _package_key,
                                  _read_manifest, _read_manifests,
                                  _read_pbxproj, _relative_entries, _remember_pbxproj, _result_characters, _under,
                                  _xcode_targets)
# The import directives and links, and the module index with its two mixins, live in swift_index_links,
# swift_index_modules and swift_index; every name is re-exported from here (core, sync and the checkers read
# swift_packages.SwiftModuleIndex)
from .swift_index_links import (_ALL, _DECLARATION_IMPORT_KINDS, _FILE_SCOPED, _FUNCTION_IMPORT_KIND,  # noqa: F401
                                _PACKAGE, _PUBLIC, _PUBLIC_ONLY, _TYPE_IMPORT_KINDS, _WITH_PACKAGE, SwiftImport,
                                SwiftLink, _declared_names, _normalize, _type_items, parse_import)
from .swift_index import SwiftModuleIndex  # noqa: F401


def empty_swift_package_model() -> Dict:
    """The module model of a project without Swift packages"""
    return {"packages": {}, "files": {}}


# ---------- the module model ----------

# SwiftPM's predefined directories (PackageBuilder): the sources of a target, of a test target and of a plugin
SOURCE_DIRECTORIES = ("Sources", "Source", "src", "srcs")
TEST_DIRECTORIES = ("Tests",) + SOURCE_DIRECTORIES
PLUGIN_DIRECTORIES = ("Plugins",)
# The directories of an Xcode project or workspace: below a package, the files of no target around one are one
# application (one implicit module)
XCODE_SUFFIXES = (".xcodeproj", ".xcworkspace")
# The kinds of the targets that share Sources for the single-target layout (a test target lives in Tests, a plugin
# in Plugins, a binary target nowhere)
_SOURCE_KINDS = frozenset({"target", "executableTarget", "macro", "systemLibrary"})


_NOTHING = _Directory((), False, False, ())


def _directory_facts(root, directories: Iterable[str]) -> Dict[str, _Directory]:
    """The facts of each directory (_Directory), one listing per directory; a directory that cannot be listed holds
    nothing"""
    facts: Dict[str, _Directory] = {}
    base = os.fspath(root)
    for directory in directories:
        try:
            with os.scandir(os.path.join(base, *directory.split("/")) if directory else base) as entries:
                listed = [(entry.name, entry.is_file(), entry.is_dir()) for entry in entries]
        except OSError:
            facts[directory] = _NOTHING
            continue
        manifests = _manifest_order(name for name, is_file, _ in listed if is_file and is_swift_manifest(name))
        for name, is_file, _ in listed:  # an odd manifest is asked of the one reader, which refuses and names it
            if not is_file and is_swift_manifest(name):
                _read_manifest(root, f"{directory}/{name}" if directory else name)
        facts[directory] = _Directory(tuple(manifests), SWIFT_MANIFEST in manifests,
                                      any(is_dir and name.endswith(XCODE_SUFFIXES) for name, _, is_dir in listed),
                                      tuple(sorted(name for name, _, is_dir in listed
                                                   if is_dir and name.endswith(_XCODE_PROJECT_SUFFIX))))
    return facts


_VARIANT_VERSION = re.compile(r"Package@swift-(\d{1,9}(?:\.\d{1,9}){0,3})\.swift")


def _manifest_order(names: Iterable[str]) -> List[str]:
    """The manifests of one directory in the order they are read: Package.swift first, then the
    Package@swift-*.swift variants by descending numeric version (5.10 before 5.9), a variant whose version is no
    dotted number last, by name"""
    def key(name: str):
        if name == SWIFT_MANIFEST:
            return (0, (), name)
        match = _VARIANT_VERSION.fullmatch(name)
        if match is None:
            return (2, (), name)
        return (1, tuple(-int(part) for part in match.group(1).split(".")), name)
    return sorted(set(names), key=key)


def _source_paths(files: Iterable) -> Tuple[List[str], Dict[str, Dict]]:
    """(the Swift source paths of files, sorted, each once; {path: scan entry} for those given as entries)"""
    paths: Set[str] = set()
    entries: Dict[str, Dict] = {}
    for item in files or ():
        raw = item.get("path") if isinstance(item, dict) else item
        if not isinstance(raw, (str, os.PathLike)):
            continue
        rel = _rel(raw)
        if _is_swift_source(rel):
            paths.add(rel)
            if isinstance(item, dict):
                entries[rel] = item
    return sorted(paths), entries


def swift_manifest_signature(root, paths: Iterable) -> Tuple[Tuple[str, int, int], ...]:
    """(path, size, mtime_ns) of every Package.swift and Package@swift-*.swift, and of the project.pbxproj of every
    .xcodeproj directory (when it is a regular file), on the way from each Swift file of paths (project-relative) up to
    the root: the files the model of these files reads (Package.swift and, with it, its variants; the Xcode project
    files), so an edit, addition or removal of one alone rebuilds the scan results"""
    sources, _ = _source_paths(paths)
    if root is None or not sources:
        return ()
    signature = []
    for directory, held in sorted(_directory_facts(root, _ancestors(sources)).items()):
        names = list(held.manifests) + [_join(project, XCODE_PROJECT_FILE) for project in held.projects]
        for name in names:
            rel = _join(directory, name)
            try:
                status = os.stat(os.path.join(os.fspath(root), *rel.split("/")))
            except OSError:
                continue
            if stat.S_ISREG(status.st_mode):
                signature.append((rel, status.st_size, status.st_mtime_ns))
    return tuple(sorted(signature))


def _second_names(projects: Dict, files: Dict[str, str]) -> None:
    """Fill each Xcode target's folder (H5): the directory directly below the project's directory that holds every
    file of the target, None when there is none or the target holds no file"""
    # Module key -> (project, target): a target name may hold a / (L4), so the key is never split
    parts = {f"{project}/{target}": (project, target) for project, record in projects.items()
             for target in record["targets"]}
    common: Dict[str, Optional[str]] = {}
    for path, key in files.items():
        if key not in parts:
            continue
        project = parts[key][0]
        directory = posixpath.dirname(project)
        rest = path[len(directory) + 1:] if directory else path
        first = _join(directory, rest.split("/", 1)[0]) if "/" in rest and _under(path, directory) else None
        common[key] = first if key not in common or common[key] == first else None
    for key, first in common.items():
        project, target = parts[key]
        projects[project]["targets"][target]["folder"] = first


def _is_dir(root, rel: str) -> bool:
    return os.path.isdir(os.path.join(os.fspath(root), *rel.split("/")) if rel else os.fspath(root))


def _subdirectories(root, rel: str) -> List[str]:
    try:
        with os.scandir(os.path.join(os.fspath(root), *rel.split("/"))) as entries:
            return sorted(entry.name for entry in entries if entry.is_dir() and not entry.name.startswith("."))
    except OSError:
        return []


def _predefined(root, directory: str, kind: str) -> str:
    """The predefined directory of a target kind in a package: the first of SwiftPM's list that exists (Tests first
    for a test target, Plugins for a plugin), else the first of the list"""
    choices = TEST_DIRECTORIES if kind == "testTarget" else PLUGIN_DIRECTORIES if kind == "plugin" \
        else SOURCE_DIRECTORIES
    for name in choices:
        if _is_dir(root, _join(directory, name)):
            return _join(directory, name)
    return _join(directory, choices[0])


class _Target(NamedTuple):
    """A target as the model builder holds it: the model record, and its exclude and sources paths (project-relative,
    sources None when not given) as sets"""
    record: Dict
    exclude: FrozenSet[str]
    sources: Optional[FrozenSet[str]]


def _new_target(record: Dict, exclude: Iterable[str] = (), sources: Optional[Iterable[str]] = None) -> _Target:
    """A target of the model builder; the record gets exclude (sorted) and sources (sorted, None when not given)"""
    record["exclude"] = sorted(set(exclude))
    record["sources"] = None if sources is None else sorted(set(sources))
    return _Target(record, frozenset(record["exclude"]),
                   None if record["sources"] is None else frozenset(record["sources"]))


def _written(directory: str, text) -> Optional[str]:
    """A path: , exclude: or sources: item of a manifest, written in directory, made project-relative by the one judge
    (project_paths.join_written; a backslash read as a separator, as before); None for an absolute one or one that
    leads outside the project root, which is read as absent (docs/GUIDE.md; row 15-9)"""
    return join_written(directory, str(text).replace("\\", "/"))


def _package_targets(root, directory: str, read: Dict, swift_dirs: Set[str]) -> Dict[str, _Target]:
    """The targets of a package: those its manifest declares, each in its path: or default directory (with the
    single-target layout), or, when it declares none, those of the conventions"""
    declared = read.get("targets") or {}
    if not declared:
        return _conventional_targets(root, directory, swift_dirs)
    groups = {"testTarget": 0, "plugin": 0, "source": 0}
    for target in declared.values():
        kind = target["kind"]
        group = kind if kind in ("testTarget", "plugin") else "source" if kind in _SOURCE_KINDS else None
        if group:
            groups[group] += 1
    targets: Dict[str, _Target] = {}
    for name, target in declared.items():
        kind = target["kind"]
        path = _written(directory, target["path"]) if target.get("path") is not None else None
        if path is None:
            predefined = _predefined(root, directory, kind)
            path = _join(predefined, name)
            group = kind if kind in ("testTarget", "plugin") else "source" if kind in _SOURCE_KINDS else None
            # The single-target layout: the only target of its kind owns the predefined directory itself
            if group and groups[group] == 1 and not _is_dir(root, path) and predefined in swift_dirs:
                path = predefined
        exclude = [rel for rel in (_written(path, item) for item in target.get("exclude") or ()) if rel is not None]
        sources = None if target.get("sources") is None else [
            rel for rel in (_written(path, item) for item in target["sources"]) if rel is not None]
        targets[name] = _new_target({"kind": kind, "path": path or ".", "dependencies": list(target["dependencies"]),
                                     "test": kind == "testTarget", "exported": []}, exclude, sources)
    return targets


def _conventional_targets(root, directory: str, swift_dirs: Set[str]) -> Dict[str, _Target]:
    """The targets of a package whose manifest declares none (D3): each directory directly under the first of Sources,
    Source, src and srcs that exists is a target named after it, and each directly under Tests a test target; a
    sources directory that holds .swift files and no directory is one target named after the package directory"""
    targets: Dict[str, _Target] = {}
    for name in SOURCE_DIRECTORIES:
        sources = _join(directory, name)
        if not _is_dir(root, sources):
            continue
        children = _subdirectories(root, sources)
        for child in children:
            targets[child] = _new_target(_conventional(_join(sources, child), False))
        if not children and sources in swift_dirs:
            own = posixpath.basename(directory) or os.path.basename(os.path.abspath(os.fspath(root)))
            targets[own] = _new_target(_conventional(sources, False))
        break
    tests = _join(directory, "Tests")
    for child in _subdirectories(root, tests) if _is_dir(root, tests) else ():
        if child not in targets:
            targets[child] = _new_target(_conventional(_join(tests, child), True))
    return targets


def _conventional(path: str, test: bool) -> Dict:
    return {"kind": "conventional", "path": path, "dependencies": [], "test": test, "exported": []}


def swift_package_model(root, files: Iterable, imports: Optional[Dict[str, Iterable[str]]] = None) -> Dict:
    """The module model of a project's Swift files (project-relative paths, or scan entries with a path; see the
    module docstring) over the manifests under root; the empty model without root or without .swift files.

    Every directory holding Package.swift on the way from a file up to the root is a package (read by
    read_package_manifest together with its Package@swift-*.swift variants, as one union: _read_manifests). A file belongs to a target of its nearest
    package whose path holds it (the longest path; a binary target holds no file; an enclosing package never holds a
    file of a nested one), unless an exclude: path of that target holds it or its sources: paths do not. A file no
    target holds belongs, below the nearest directory strictly below its package directory (between it and the
    file) that holds an .xcodeproj or .xcworkspace directory, to the module of its app folder "<dir>/<folder>/" (the
    folder directly below that directory; one module per app folder, approximate because the project file is not
    read), or to "<dir>/" for a file directly in that directory; else to its package's implicit module
    "<package dir>/" ("./" for the root package). A file with no package above it (a repository without a root
    manifest) is placed by the same .xcodeproj rule below the root (an .xcodeproj inside a top-level directory splits
    it by app folders), else belongs to the module "<dir>/" of its top-level directory, or to "" in the root. A target's exported lists the modules its files @_exported import: from imports (the
    scan results' imports map, {path: [import as recorded]}), else from each scan entry's own imports (B-6). xcode
    (present only when there is one) lists the directories on the way from the files up to the root, the root left
    out, that hold an .xcodeproj or .xcworkspace directory, so owner() places a new file as this rule does.

    A file no target of a manifest holds belongs, before the folder rules, to the target of an Xcode project file
    (the project.pbxproj of each .xcodeproj on the way from the files up to the root, _xcode_targets) that compiles it:
    listed by a target's Sources phases or exception-set additions, or held by a synchronized folder a target owns
    (less its exclusions) or by a directory an exception set adds to a target; a deeper project first, the non-test
    targets of a project first. projects (present only when a project file gave targets) lists them."""
    paths, entries = _source_paths(files)
    if root is None or not paths:
        return empty_swift_package_model()
    given = {_rel(key): value for key, value in (imports or {}).items() if isinstance(key, str)}
    facts = _directory_facts(root, _ancestors(paths))
    swift_dirs = {posixpath.dirname(path) for path in paths}
    targets, model = _package_records(root, facts, swift_dirs)
    by_path = _target_paths(targets)
    projects, claims = _xcode_targets(root, facts, paths)
    _place_files(paths, claims, targets, by_path, facts, model)
    _xcode_facts(projects, facts, model)
    _exported_modules(model, given, entries)
    return model


def _package_records(root, facts: Dict[str, _Directory], swift_dirs: Set[str]
                     ) -> Tuple[Dict[str, Dict[str, _Target]], Dict]:
    """(the targets of each package directory, the model with its packages entered and no file yet): every
    directory holding Package.swift, its manifests read as one (swift_package_model, first phase)"""
    targets: Dict[str, Dict[str, _Target]] = {}
    model = {"packages": {}, "files": {}}
    packages = sorted(directory for directory, held in facts.items() if held.package)
    for directory in packages:
        read = _read_manifests(root, directory, facts[directory].manifests)
        held_targets = targets[directory] = _package_targets(root, directory, read, swift_dirs)
        name = read.get("name") or posixpath.basename(directory) or \
            os.path.basename(os.path.abspath(os.fspath(root)))
        model["packages"][_package_key(directory)] = {
            "name": name, "products": {product: list(names) for product, names in (read.get("products") or {}).items()},
            "targets": {target: held.record for target, held in held_targets.items()}}
        _note_local_dependencies(model["packages"][_package_key(directory)], directory, read, packages)
    return targets, model


def _target_paths(targets: Dict[str, Dict[str, _Target]]) -> Dict[str, Dict[str, List[str]]]:
    """Per package directory, the targets by the path that holds their files (swift_package_model)"""
    # Package directory -> {target path: [target names]} (binary targets hold no file)
    by_path: Dict[str, Dict[str, List[str]]] = {}
    for directory, held_targets in targets.items():
        table = by_path[directory] = {}
        for name, target in held_targets.items():
            if target.record["kind"] != "binaryTarget":
                table.setdefault("" if target.record["path"] == "." else target.record["path"], []).append(name)
    return by_path


def _packages_above(directory: str, chains: Dict[str, Tuple[str, ...]], facts: Dict[str, _Directory]
                    ) -> Tuple[str, ...]:
    """The package directories above a directory, the nearest first; chains remembers every directory on the way up"""
    known = chains.get(directory)
    if known is not None:
        return known
    pending = []
    place = directory
    while place not in chains:
        pending.append(place)
        if not place:
            break
        place = posixpath.dirname(place)
    above = chains.get(place, ()) if place in chains else ()
    for place in reversed(pending):
        above = ((place,) if facts.get(place, _NOTHING).package else ()) + above
        chains[place] = above
    return chains[directory]


def _place_files(paths: List[str], claims: Dict[str, str], targets: Dict[str, Dict[str, _Target]],
                 by_path: Dict[str, Dict[str, List[str]]], facts: Dict[str, _Directory], model: Dict) -> None:
    """Enter the module of each file into the model: the target of its nearest package that holds it, else the
    Xcode target that claims it, else the module its place gives (swift_package_model)"""
    chains: Dict[str, Tuple[str, ...]] = {}
    for path in paths:
        directory = posixpath.dirname(path)
        packages = _packages_above(directory, chains, facts)
        if not packages:
            model["files"][path] = claims.get(path) or \
                _implicit_module(path, None, lambda place: facts.get(place, _NOTHING).xcode)
            continue
        key = _owning_target(path, directory, packages, targets, by_path) or claims.get(path)
        if key is None:
            key = _implicit_module(path, packages[0], lambda place: facts.get(place, _NOTHING).xcode)
        model["files"][path] = key


def _xcode_facts(projects: Dict, facts: Dict[str, _Directory], model: Dict) -> None:
    """Enter the targets of the Xcode project files and the directories that hold an Xcode project or workspace
    into the model, each left out when there is none (swift_package_model)"""
    # The targets of the Xcode project files, left out when no project file gave targets
    if projects:
        _second_names(projects, model["files"])
        model["projects"] = projects
    # The directories below the root that hold an Xcode project or workspace, for owner() to split a new app folder
    # as the scan does (R2B-6); left out when there is none
    xcode = sorted(directory for directory, held in facts.items() if directory and held.xcode)
    if xcode:
        model["xcode"] = xcode


def _exported_modules(model: Dict, given: Dict, entries: Dict[str, Dict]) -> None:
    """Enter into each target of the model the modules its files @_exported import, sorted (swift_package_model,
    last phase)"""
    for path, key in model["files"].items():
        package, _, name = key.rpartition("/")
        target = model["packages"].get(package, {}).get("targets", {}).get(name) if name else None
        if target is None:
            continue
        held = given.get(path) if path in given else (entries.get(path) or {}).get("imports")
        for item in held or ():
            if isinstance(item, str) and item.startswith("exported:"):
                module = item[len("exported:"):].split(".", 1)[0]
                if module and module not in target["exported"]:
                    target["exported"].append(module)
    for package in model["packages"].values():
        for target in package["targets"].values():
            target["exported"].sort()


def _owning_target(path: str, directory: str, packages: Tuple[str, ...], targets: Dict[str, Dict[str, _Target]],
                   by_path: Dict[str, Dict[str, List[str]]]) -> Optional[str]:
    """The module key of the target that holds a file: of its nearest package (packages[0]; an enclosing package
    never holds a file of a nested one, B-8), the longest path that holds it"""
    for package in packages[:1]:
        table = by_path.get(package) or {}
        if not table:
            continue
        place = path
        while True:
            for name in table.get(place, ()):
                target = targets[package][name]
                if _holds(target.exclude, target.sources, path):
                    return f"{_package_key(package)}/{name}"
            if not place:
                break
            place = posixpath.dirname(place)
    return None


def _implicit_module(path: str, package: Optional[str], xcode) -> str:
    """The module of a file of no target: below the nearest directory strictly below its package directory (the
    root without a package) that holds an Xcode project or workspace (xcode(directory) says), the folder of the file
    directly below that directory, "<dir>/<folder>/" (one module per app folder, C-1 = RR-5; approximate: the
    project file is not read), or "<dir>/" for a file directly in it; else, in a package, the package's own
    "<package dir>/", and without one the top-level directory's module "<dir>/" ("" in the root)"""
    directory = posixpath.dirname(path)
    base = package or ""
    place = directory
    while place and place != base and _under(place, base):
        if xcode(place):
            rest = path[len(place) + 1:]
            return place + "/" + (rest.split("/", 1)[0] + "/" if "/" in rest else "")
        place = posixpath.dirname(place)
    if package is not None:
        return _package_key(package) + "/"
    return path.split("/", 1)[0] + "/" if "/" in path else ""


def project_swift_packages(project_map: Optional[Dict], root) -> Dict:
    """The module model of scan results: their swift_packages when present; otherwise the model of their entries over
    the manifests on disk under root"""
    project_map = project_map or {}
    model = project_map.get("swift_packages")
    if isinstance(model, dict):
        return model
    return swift_package_model(root, project_map.get("files") or [], project_map.get("imports"))
