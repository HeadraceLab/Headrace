"""
C++ projects - the project model of a project's C++ files and the index the checks resolve #include lines through

The model (cpp_project_model) is built per scan, never cached per file, and carried in the scan results as
cpp_projects (the empty model without C++ files):

    {"include_roots": [dir, ...],    # project-relative, in search order, "." for the root; every include kind
     "cmake_roots": [dir, ...],      # the other directories holding a CMakeLists.txt, sorted; "..." includes only
     "databases": {path: {"entries": n, "roots": [dir, ...], "too_large": bool}},   # the repository root's first,
                                     # then (with "root") the first of each other C++ sub-project root; at most 8
     "files": {path: [dir, ...]},    # per-file roots from the databases, only when they differ from the first's
     "inc_files": [path, ...],       # the project's .inc files, sorted; only when there is one
     "roots": [{"root", "manifest", "kind"}, ...],   # only when a C++ sub-project root other than "." exists
     "unchecked_headers": [path, ...]}               # headers the scan does not check; only when given

The compilation database (compile_commands.json) is looked for in the root, build/ and out/build/, then in each
directory directly below the root in sorted order, then in build/*/ and out/build/*/ (each sorted); the first found
is read (database_candidates, read_compile_database). Its include flags give the first include roots; the
conventional roots that exist follow (include, src, source, lib, the root). A C++ sub-project root (the outermost
directory of a chain of strong build files, cpp_subproject_roots) other than the repository root gets the first
database at the same places below it, and its files look at its conventional roots after their database roots.
CMake, Meson, Bazel and MSBuild files are not evaluated.

The index (CppProjectIndex) resolves each include as the scan entry records it (local:x for #include "x", system:x
for #include <x>) to the scanned file it names: see CppProjectIndex for the rules.
"""
import json
import os
import posixpath
import threading
from typing import Dict, Iterable, List, Optional, Set, Tuple

from .languages import CPP_SUFFIXES  # noqa: F401  (kept importable here: is_cpp_path, its reader, is in cpp_index)
from .gitignore import GitignoreIndex
from .log import write_log
from .project_place import contains
from .project_paths import _ancestors, _rel
from .repository_files import FILE_KINDS, TOO_LARGE, read_repository_file
from .build_file_patterns import matches_build_file, named_as_build_file
from .source_walk import CPP_BUILD_FILES, CPP_STRONG_BUILD_FILES, walk_source_files
from .source_walk import _skip_dir  # noqa: F401  (read in cpp_commands)
from .cpp_commands import (  # noqa: F401  (re-exported: moved to cpp_commands)
    _backslashes, _include_dirs, _JOINED_FLAGS, _POSIX_PLAIN, _POSIX_QUOTED, _POSIX_SPACE, _project_dir,
    _relative_inside, split_command, _split_posix, _split_windows, _WINDOWS_ABSOLUTE, _windows_compiler,
    _WINDOWS_COMPILERS, _within)
from .cpp_index import (  # noqa: F401  (re-exported: moved to cpp_index)
    CONVENTIONAL_ROOTS, CPP_STANDARD_HEADERS, CppProjectIndex, INC_SUFFIX, include_text, is_cpp_path, _join, LOCAL,
    parse_include, _plain, SYSTEM)
from .cpp_cycles import (  # noqa: F401  (re-exported: moved to cpp_cycles)
    _components, _cycle_outside_pairs, cycles_without_exclusive_pairs, exclusive_include_pairs, _rotated,
    _shortest_path)

# The compilation database: its name, and the most bytes read of it (a larger file is not read, too_large)
DATABASE = "compile_commands.json"
_MAX_DATABASE_BYTES = FILE_KINDS["compile_db"].cap
CMAKE_FILE = "CMakeLists.txt"
# The places below which the database is looked for after the root's direct subdirectories (CMake presets and
# Visual Studio write their build trees there)
_BUILD_PLACES = ("build", "out/build")
# The most compilation databases read in all (the repository root's first and the first of each other C++
# sub-project root), and the most bytes they may hold together (design section 6, M14)
_MAX_DATABASES = 8
_MAX_DATABASES_BYTES = 64 << 20

_LOGGED: Set[Tuple[str, str]] = set()
_LOGGED_LOCK = threading.Lock()


def _log_once(key: Tuple[str, str], message: str, level: str = "warning") -> None:
    """Log a message the first time its key is seen in this process (a database is read on every build)"""
    with _LOGGED_LOCK:
        if key in _LOGGED:
            return
        _LOGGED.add(key)
    write_log(message, level)


def empty_cpp_project_model() -> Dict:
    return {"include_roots": [], "cmake_roots": [], "databases": {}, "files": {}}


def _cpp_paths(files: Iterable) -> List[str]:
    """The project-relative C++ paths of files (paths, or scan entries with a path), sorted, each once"""
    paths: Set[str] = set()
    for item in files or ():
        raw = item.get("path") if isinstance(item, dict) else item
        if isinstance(raw, (str, os.PathLike)):
            rel = _rel(raw)
            if rel and is_cpp_path(rel):
                paths.add(rel)
    return sorted(paths)


def _abs(root, rel: str) -> str:
    return os.path.join(os.fspath(root), *rel.split("/")) if rel else os.fspath(root)


def _subdirectories(root, rel: str) -> List[str]:
    try:
        with os.scandir(_abs(root, rel)) as entries:
            return sorted(entry.name for entry in entries if entry.is_dir())
    except OSError:
        return []


def database_candidates(root, at: str = "") -> List[str]:
    """The places a compilation database is looked for, in search order (decisions Addendum 3 item 2): the root,
    build/, out/build/, each directory directly below the root (sorted), then each directory below build/ and below
    out/build/ (each sorted); every place once, as the project-relative path of its compile_commands.json. With at (a
    project-relative directory, a C++ sub-project root), the same places below that directory."""
    at = "" if at in ("", ".") else at

    def under(place: str) -> str:
        return posixpath.join(at, place) if at and place else at or place
    places = [under(place) for place in ("", *_BUILD_PLACES)]
    places += [under(name) for name in _subdirectories(root, at)]
    for place in _BUILD_PLACES:
        places += [f"{under(place)}/{name}" for name in _subdirectories(root, under(place))]
    seen: Set[str] = set()
    candidates = []
    for place in places:
        if place not in seen:
            seen.add(place)
            candidates.append(f"{place}/{DATABASE}" if place else DATABASE)
    return candidates


def _existing_databases(root, at: str = "") -> List[str]:
    """The compilation databases that are there; one there that is no regular file is asked of the one reader, which
    refuses and names it (no lister passes an odd entry over: brief w73, ruling 1)"""
    found = []
    for rel in database_candidates(root, at):
        if os.path.isfile(_abs(root, rel)):
            found.append(rel)
        elif os.path.lexists(_abs(root, rel)):
            read_repository_file(root, rel, FILE_KINDS["compile_db"])
    return found


def _strong_build_file(root, directory: str) -> Optional[str]:
    """The first strong C++ build file of a directory, by name (source_walk.CPP_STRONG_BUILD_FILES; a solution only
    when it names a .vcxproj); None when it holds none"""
    try:
        with os.scandir(_abs(root, directory)) as entries:
            names = sorted(entry.name for entry in entries if named_as_build_file(entry, CPP_STRONG_BUILD_FILES))
    except OSError:
        return None
    from .detection import _cpp_build_file
    for name in names:
        if _cpp_build_file(root, os.path.join(_abs(root, directory), name)):
            return name
    return None


def cpp_root_build_file(root) -> Optional[str]:
    """The strong C++ build file that makes the repository root a C++ sub-project root (_strong_build_file of the
    root, decision F1 of the multi-language milestone); None without root or when the root holds none"""
    return None if root is None else _strong_build_file(root, "")


def _project_roots(root, paths: Iterable) -> Dict[str, str]:
    """{C++ sub-project root ("." for the repository root): the strong build file that makes it one}: for each path,
    the outermost directory on its ancestor chain that holds a strong C++ build file (_strong_build_file); one listing
    per ancestor directory"""
    if root is None:
        return {}
    rels = [rel for rel in (_rel(path) for path in paths or () if isinstance(path, (str, os.PathLike))) if rel]
    outer: Dict[str, Optional[Tuple[str, str]]] = {}
    for directory in _ancestors(rels):  # sorted: a directory before the directories below it
        above = outer.get(posixpath.dirname(directory)) if directory else None
        if above is not None:
            outer[directory] = above
            continue
        name = _strong_build_file(root, directory)
        outer[directory] = (directory or ".", posixpath.join(directory, name) if directory else name) if name else None
    found: Dict[str, str] = {}
    for rel in rels:
        hit = outer.get(posixpath.dirname(rel))
        if hit is not None:
            found[hit[0]] = hit[1]
    return found


def cpp_subproject_roots(root, paths: Iterable) -> Tuple[str, ...]:
    """The C++ sub-project roots of the listed paths (project-relative), sorted, "." for the repository root: for each
    path the outermost directory of its ancestor chain that holds a strong C++ build file (CMakeLists.txt, meson.build,
    vcpkg.json, conanfile.txt, conanfile.py, compile_commands.json, a *.vcxproj, or a solution naming a .vcxproj);
    Make and Bazel files make no root. Empty without root."""
    return tuple(sorted(_project_roots(root, paths)))


def read_compile_database(root, rel: str) -> Dict:
    """What a compilation database says: {"entries": the number of entries read, "roots": the include directories of
    every entry in order of first appearance, "too_large": whether the file is larger than 16 MB and was not read,
    "files": {project-relative file: its own include directories}}. The file is read as UTF-8 with replacement and
    json.loads; a malformed file or entry reads as empty (logged once). From each entry: directory (read against the
    database's directory when relative), file, and arguments (a list) or command (split_command); every include
    flag (_include_dirs) is read against directory, kept when it lies under the project root and in no skipped
    directory, made project-relative. An entry whose directory lies outside the project root is logged once."""
    found = {"entries": 0, "roots": [], "too_large": False, "files": {}}
    path = _abs(root, rel)
    kind = FILE_KINDS["compile_db"]._replace(cap=_MAX_DATABASE_BYTES)  # the module's cap, read at the call
    read = read_repository_file(root, rel, kind)  # a refusal is said by the one reader, once
    if read.refusal is not None:
        found["too_large"] = read.refusal.kind == TOO_LARGE
        return found
    data = read.data
    try:
        entries = json.loads(data.decode("utf-8", errors="replace"))
    except (ValueError, RecursionError, MemoryError):
        # RecursionError: a deeply nested file; MemoryError: one the reader cannot hold (robustness round 1, finding 1)
        _log_once((path, "malformed"), f"{rel} is not valid JSON; its include directories are not used to resolve "
                                       f"C++ includes")
        return found
    if not isinstance(entries, list):
        _log_once((path, "malformed"), f"{rel} holds no list of entries; its include directories are not used to "
                                       f"resolve C++ includes")
        return found
    # The entries (_read_entries): each entry's directory, include flags and file, read against the project root
    roots, files = _read_entries(root, rel, path, entries, found)
    found["roots"] = list(roots)
    found["files"] = {name: list(held) for name, held in files.items()}
    return found


def _read_entries(root, rel: str, path: str, entries: list, found: Dict
                  ) -> Tuple[Dict[str, None], Dict[str, Dict[str, None]]]:
    """The include roots of the entries of a database (read_compile_database) in order of first appearance and each
    file's own, counting the entries read in found["entries"]"""
    root_abs = os.path.abspath(os.fspath(root))
    root_real = os.path.realpath(root_abs)
    base = os.path.dirname(os.path.abspath(path))
    roots: Dict[str, None] = {}
    files: Dict[str, Dict[str, None]] = {}
    # (directory, flag value) -> its project-relative form: the entries of a database repeat their flags, and each
    # form costs a skip test per path component
    known: Dict[Tuple[str, str], Optional[str]] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        found["entries"] += 1
        directory = entry.get("directory")
        directory = os.path.normpath(os.path.join(base, directory)) if isinstance(directory, str) else base
        if not _within(root_abs, directory) and not _really_within(root_real, directory):
            _log_once((path, "outside"), f"{rel} names directories outside the project ({directory}); include "
                                         f"directories outside the project are not used")
        arguments = entry.get("arguments")
        if isinstance(arguments, list):
            arguments = [item for item in arguments if isinstance(item, str)]
        elif isinstance(entry.get("command"), str):
            arguments = split_command(entry["command"])
        else:
            arguments = []
        own: Dict[str, None] = {}
        for value in _include_dirs(arguments):
            key = (directory, value)
            held = known[key] if key in known else known.setdefault(key, _project_dir(root_abs, directory, value, root_real))
            if held is not None:
                own.setdefault(held, None)
                roots.setdefault(held, None)
        source = entry.get("file")
        if isinstance(source, str):
            held = _project_dir(root_abs, directory, source, root_real)
            if held is not None and held != ".":
                files.setdefault(held, {}).update(own)
    return roots, files


def _cmake_dirs(root, paths: List[str]) -> List[str]:
    """The directories on the way from each C++ file up to the root that hold a CMakeLists.txt (only such a
    directory can serve as a root an include resolves through to a scanned file), sorted, "" for the root"""
    return [directory for directory in _ancestors(paths)
            if os.path.isfile(os.path.join(_abs(root, directory), CMAKE_FILE))]


def cpp_project_model(root, files: Iterable, *, gitignore=None, unchecked_headers: Iterable[str] = ()) -> Dict:
    """The project model of a project's C++ files (project-relative paths, or scan entries with a path; see the module
    docstring) over the build files under root; the empty model without root or without C++ files.

    include_roots: the roots of the first compilation database found (database_candidates, read_compile_database),
    in flag order, then the conventional roots that exist (include, src, source, lib, the root "."), each once.
    cmake_roots: every other directory holding a CMakeLists.txt on the way from a C++ file up to the root, sorted by
    path; they serve quoted includes only. databases: the database read with its entry count, roots and whether it
    was too large; files: each file's own roots from the database when they differ from the database's roots.
    inc_files (only when there is one): the project's .inc files (source_walk.walk_source_files: the directories a scan
    skips left out, and the files the .gitignore index gitignore ignores, as for any source file; None for the
    hard-coded rules only), sorted; they are not scanned, but the index resolves an include of one like a header's
    (follow-up item 25).

    C++ sub-projects (design section 6): when a C++ sub-project root other than the repository root exists
    (cpp_subproject_roots), roots lists them ({"root", "manifest", "kind": "project", "include_roots": the
    conventional roots that exist below it}, sorted) and the directory of every database read ({"root", "manifest",
    "kind": "database"}); after the repository root's database, the first database of each such root is read (the
    shallowest root first; at most _MAX_DATABASES databases and _MAX_DATABASES_BYTES bytes in all), each with the
    root it was found for, and a file takes its own roots from the database of its root when that one lists it, else
    from the first. unchecked_headers (only when given): headers the scan does not check (the .h rule), known to the
    index like inc_files."""
    paths = _cpp_paths(files)
    if root is None or not paths:
        return empty_cpp_project_model()
    model = empty_cpp_project_model()
    primary, own = _first_database(root, model)
    roots: Dict[str, None] = dict.fromkeys(primary)
    projects = {key: value for key, value in _project_roots(root, paths).items() if key != "."}
    if projects:
        _sub_databases(root, model, sorted(projects, key=lambda item: (item.count("/"), item)), own)
    model["files"] = {path: held for path, held in sorted(own.items()) if held != primary}
    for name in CONVENTIONAL_ROOTS:
        if name == "." or os.path.isdir(_abs(root, name)):
            roots.setdefault(name, None)
    model["include_roots"] = list(roots)
    model["cmake_roots"] = [directory for directory in _cmake_dirs(root, paths)
                            if (directory or ".") not in roots]
    inc_files = walk_source_files(root, (INC_SUFFIX,), gitignore=gitignore)
    if inc_files:
        model["inc_files"] = inc_files
    if projects:
        model["roots"] = _root_entries(root, projects, model["databases"])
    headers = sorted({rel for rel in (_rel(item) for item in unchecked_headers or ()) if rel} - set(paths))
    if headers:
        model["unchecked_headers"] = headers
    return model


def _root_entries(root, projects: Dict[str, str], databases: Dict) -> List[Dict]:
    """The roots of the model (cpp_project_model): every C++ sub-project root with its conventional roots that exist,
    sorted, then the directory of every database read, in the order read"""
    entries = [{"root": key, "manifest": projects[key], "kind": "project",
                "include_roots": [_join(key, name) for name in CONVENTIONAL_ROOTS
                                  if name == "." or os.path.isdir(_abs(root, _join(key, name)))]}
               for key in sorted(projects)]
    return entries + [{"root": posixpath.dirname(rel) or ".", "manifest": rel, "kind": "database"} for rel in databases]


def _first_database(root, model: Dict) -> Tuple[List[str], Dict[str, List[str]]]:
    """Read the first database of the repository root's search into the model, as before the sub-projects
    (cpp_project_model): (its include roots, each file's own roots); empty without one"""
    existing = _existing_databases(root)
    if not existing:
        return [], {}
    read = read_compile_database(root, existing[0])
    model["databases"][existing[0]] = {"entries": read["entries"], "roots": list(read["roots"]),
                                       "too_large": read["too_large"]}
    return list(read["roots"]), dict(read["files"])


def _sub_databases(root, model: Dict, projects: List[str], own: Dict[str, List[str]]) -> None:
    """Read the first database of each C++ sub-project root into the model (cpp_project_model): every root's
    database_candidates, the first that exists and was not read yet, within _MAX_DATABASES and _MAX_DATABASES_BYTES
    (the repository root's database counted); its files' own roots go into own, a file below that root replacing
    what an earlier database gave it"""
    spent = sum(_size(root, rel) for rel, held in model["databases"].items() if not held["too_large"])
    for project in projects:
        if len(model["databases"]) >= _MAX_DATABASES:
            break
        rel = next(iter(_existing_databases(root, project)), None)
        if rel is None or rel in model["databases"]:
            continue
        size = _size(root, rel)
        if spent + size > _MAX_DATABASES_BYTES:
            _log_once((rel, "budget"), f"{rel} is not read: the compilation databases read already hold "
                                       f"{spent} bytes of at most {_MAX_DATABASES_BYTES}", "info")
            continue
        read = read_compile_database(root, rel)
        spent += 0 if read["too_large"] else size
        model["databases"][rel] = {"entries": read["entries"], "roots": list(read["roots"]),
                                   "too_large": read["too_large"], "root": project}
        for path, held in read["files"].items():
            if path not in own or path.startswith(project + "/"):
                own[path] = list(held)


def _size(root, rel: str) -> int:
    try:
        return os.path.getsize(_abs(root, rel))
    except OSError:
        return 0


def cpp_manifest_signature(root, paths: Iterable) -> Tuple[Tuple[str, int, int], ...]:
    """(path, size, mtime_ns) of the build files the model of these C++ files (project-relative) reads or depends on:
    every compilation database present at a searched place (decisions Addendum 3 item 3: one appearing before the
    one read rebuilds the results), the build files of source_walk.CPP_BUILD_FILES in the root, and the
    CMakeLists.txt of every directory on the way from a file up to the root (the CMake-directory roots, R18); empty
    without C++ files"""
    sources = _cpp_paths(paths)
    if root is None or not sources:
        return ()
    names = set(_existing_databases(root))
    try:
        with os.scandir(os.fspath(root)) as entries:
            names.update(entry.name for entry in entries
                         if matches_build_file(entry.name, CPP_BUILD_FILES) and entry.is_file())
    except OSError:
        pass
    names.update(posixpath.join(directory, CMAKE_FILE) if directory else CMAKE_FILE
                 for directory in _cmake_dirs(root, sources))
    # Each C++ sub-project root: its strong build file and every database at its searched places
    for project, manifest in _project_roots(root, sources).items():
        names.add(manifest)
        if project != ".":
            names.update(_existing_databases(root, project))
    signature = []
    for rel in sorted(names):
        try:
            status = os.stat(_abs(root, rel))
        except OSError:
            continue
        signature.append((rel, status.st_size, status.st_mtime_ns))
    return tuple(signature)


def project_cpp_projects(project_map: Optional[Dict], root) -> Dict:
    """The project model of scan results: their cpp_projects when present; otherwise the model of their entries over
    the build files on disk under root, walked with the root's .gitignore files as the scan walks"""
    project_map = project_map or {}
    model = project_map.get("cpp_projects")
    if isinstance(model, dict):
        return model
    return cpp_project_model(root, project_map.get("files") or [], gitignore=GitignoreIndex(root))


def _really_within(root_real: str, directory: str) -> bool:
    """Whether directory's real path lies in the project whose real path is root_real (project_place.contains, K2)"""
    try:
        return contains(root_real, os.path.realpath(directory)).inside
    except (OSError, ValueError):
        return False
