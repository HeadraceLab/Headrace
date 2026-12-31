"""
Rust crates - the crate model of a project's Cargo.toml manifests, its module trees, and Rust import resolution

The model is read from the Cargo.toml files on the way from each .rs file up to the project root (find_cargo_manifests,
with a reader for the part of TOML that manifests use: tables, arrays of tables, dotted and quoted keys, strings,
arrays and inline tables), and built from the scan entries of the .rs files (build_crate_model):

- a package is the directory of a Cargo.toml (a .rs file belongs to the package of its nearest one; without any, to
  the project root); its crate name is the [package] name with - read as _ (the [lib] name for the library);
- the crate roots of a package: the library ([lib] path, otherwise src/lib.rs), src/main.rs, the [[bin]] targets
  (path, otherwise src/bin/<name>.rs or src/bin/<name>/main.rs), src/bin/*.rs and src/bin/*/main.rs, the [[test]],
  [[example]] and [[bench]] targets and the files tests/*.rs, examples/*.rs, benches/*.rs (and */main.rs below them),
  and build.rs; the files of a kind are not discovered when the manifest switches that off (autolib, autobins,
  autotests, autoexamples, autobenches = false), and the declared targets stay;
- the module tree of each crate root follows its mod name; declarations as rustc does: the child of a crate root, a
  mod.rs file or a file loaded through #[path] lives next to it (<dir>/name.rs or <dir>/name/mod.rs), the child of
  any other file x.rs below x/; #[path = "..."] names the file relative to the declaring file's directory; a file no
  declaration reaches (a declaration the recognizer cannot see, such as one a macro generates) joins the tree of its
  crate root at the module path of its place in the file layout (rust_symbols.module_path, crate_root_of);
- workspaces: a package belongs to the workspace of its nearest ancestor (or own) manifest with a [workspace] table
  when that table's members globs name it (or it is the workspace's own package, or a path dependency of a member
  below the workspace directory) and its exclude globs do not; otherwise it is a workspace of its own.

RustModuleIndex resolves the use paths the scan records (rust_symbols: groups expanded, :: kept, self and super
relative to the file's module) for an importer in a crate root's tree:
- crate::a::b::Item: the longest module prefix of a::b::Item in the importer's crate that is a file (a::b, or the
  crate root when no module matches), then the next segment in that file: the file when it declares the name (a
  type, function, constant, macro_rules! macro, inline module or mod declaration; a crate root also declares the
  #[macro_export] macros of its crate), holds an item-level macro invocation (it may declare any name), or is the
  root of a proc-macro crate (which exports only its macros, so a path from another crate into a proc-macro crate
  stays at its root, whatever modules the crate has); for a file that holds a glob use, the one file its globs reach
  that binds the name visibly, else the file itself (rust_globs); the file that defines the name when
  the file re-exports it with a use that is not a glob, under its last segment or its as alias (followed up to
  _MAX_HOPS re-exports; extern crate x as y re-exports the crate x as y; a re-export of another crate's item reaches
  no file, one the index cannot follow further stays at the re-exporting file); otherwise no file (unresolved);
- self:: and super:: relative to the importer's module (super above the crate root resolves to nothing; below an
  inline module, the file that holds the inline module); a bare path written inside an inline module whose first
  segment is a module declared in that inline module: the file of that module;
- a first segment that is a child module of the importer's module (use child::X, the 2018 uniform paths) as
  self::child::X;
- a first segment that names an item or module the importer declares itself: the importer;
- a first segment that is the last segment or the alias of any use of the importer that is not a glob, in any
  order (use crate::sys; use sys::Thing;), written in the same module as the path (rustc's rule: a use inside an
  inline module binds its name in that module only, and a use at file level at file level only): read through that
  use, internal or external as that path is;
- a first segment (or one after a leading ::) that an extern crate x as name; (or extern crate self as name;) at
  the root of the importer's crate binds, in every file of that crate (the extern prelude): read as the crate x
  (as crate:: for self); crate::name through the crate root reads the same way, and external_path gives the
  external path such a path names (tokio::net::TcpStream for tk::net::TcpStream);
- a first segment (or one after a leading ::) that names the library crate of the importer's own package, of one of
  its path dependencies, or of a member of its workspace that its package declares in a dependency table: that
  crate's root module and below (a target a manifest declares with a path belongs to the package that declares it);
- everything else is external: std, core, alloc, extern crates, the [dependencies] names, and a first segment the
  project's crates do not name;
- a path whose first segment is crate, self or super, or a name the importer declares itself, is never external:
  when it resolves to no other file it gives no edge.
An importer that is not in the model (a file being written) is placed by the file layout. A file whose use paths
the index is not given may re-export any name (the longest module prefix that is a file wins).

Depends only on the one load of repository files, the glob matcher of globs, the one judge of a path written in a file
(project_paths), rust_symbols and the two modules split out of it whose names it re-exports (cargo_toml,
rust_module_index), so the scanner, the import resolver and the dependency checker can all
use it.
"""

import posixpath
from collections import deque
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from .repository_files import FILE_KINDS, load_repository_file
from .globs import WHOLE, AnyChar, PathPattern, Star
from .project_paths import absolute_as_written, join_written
from .rust_symbols import CARGO_MANIFEST, crate_root_of, module_path
from .rust_symbols import normalize_crate_name  # noqa: F401  (kept from before the split)
from .cargo_toml import (  # noqa: F401  (re-exported: moved to cargo_toml)
    _BARE_KEY, _BARE_VALUE, _DEPENDENCY_TABLES, _DISCOVERY_KEYS, _INLINE_SPACE, _MAX_NESTING, _SPACE, _TomlError,
    _TomlReader, _strings, _text, parse_manifest)
from .rust_module_index import (  # noqa: F401  (re-exported: moved to rust_module_index)
    RUST_SUFFIX, RustModuleGates, RustModuleIndex, _FILE, _INTERNAL_FIRST, _MAX_HOPS, _normalize, _package_finder,
    empty_crate_model)

# A manifest is read up to this many bytes
_MAX_MANIFEST_BYTES = FILE_KINDS["cargo_manifest"].cap
# The kinds of the crate roots, in the order a package lists them
ROOT_KINDS = ("lib", "bin", "test", "example", "bench", "build")
# The directories of the test, example and bench targets
_TARGET_DIRS = {"test": "tests", "example": "examples", "bench": "benches"}
# The crates every Rust program can name without a dependency
STANDARD_CRATES = ("std", "core", "alloc", "proc_macro", "test")


# ---------- Reading the manifests ----------


def _read_manifest(root, prefix: str) -> Optional[Dict]:
    """The facts of <root>/<prefix>/Cargo.toml; None when there is none. One that is no regular file, is larger than
    the cap or cannot be read is said as a warning by the one reader (with its project-relative path only) and
    skipped; so is one whose facts cannot be made of it (the one load: line K4)."""
    return load_repository_file(root, posixpath.join(prefix, CARGO_MANIFEST) if prefix else CARGO_MANIFEST,
                                FILE_KINDS["cargo_manifest"], _manifest_facts, form="a Cargo manifest").value


def _manifest_facts(data: bytes) -> Dict:
    """The model of a Cargo.toml: parse_manifest of its text (UTF-8, an undecodable byte replaced)"""
    return parse_manifest(data.decode("utf-8", errors="replace"))


def find_cargo_manifests(root, files: Iterable[str]) -> Dict[str, Dict]:
    """The Cargo.toml files of a project's Rust files: {directory prefix ("" for the project root): parse_manifest
    facts}, for every directory on the way from each .rs file of files (project-relative paths) up to the project root
    (each directory once) that holds one. Empty when files hold no .rs file."""
    directories = set()
    for name in files or ():
        rel = _normalize(name)
        if not rel.endswith(RUST_SUFFIX) or rel.startswith("../"):
            continue
        directory = posixpath.dirname(rel)
        while directory not in directories:
            directories.add(directory)
            if not directory:
                break
            directory = posixpath.dirname(directory)
    manifests: Dict[str, Dict] = {}
    for prefix in sorted(directories):
        facts = _read_manifest(root, prefix)
        if facts is not None:
            manifests[prefix] = facts
    return manifests


# ---------- The crate model ----------


def _join(prefix: str, rel: str) -> Optional[str]:
    """A path written in a Cargo.toml or a #[path] value, relative to prefix (a directory, with or without its /),
    made project-relative by the one judge (project_paths.join_written; a backslash read as a separator, as before);
    None when it is absolute in any spelling or leaves the project (K2 line 3)"""
    return join_written(prefix.rstrip("/"), str(rel).replace("\\", "/"))


def _glob_regex(pattern: str) -> PathPattern:
    """A workspace glob as a matcher of a directory path (globs.PathPattern, the whole path): * and ? within one
    segment, ** any characters but a line feed, across segments; every other character stands for itself"""
    pattern = _normalize(pattern)
    tokens, index = [], 0
    while index < len(pattern):
        if pattern.startswith("**", index):
            tokens.append(Star(cross=True, newline=False))
            index += 2
        elif pattern[index] == "*":
            tokens.append(Star(cross=False, newline=True))
            index += 1
        elif pattern[index] == "?":
            tokens.append(AnyChar(cross=False, newline=True))
            index += 1
        else:
            tokens.append(pattern[index])
            index += 1
    return PathPattern(tokens, end=WHOLE)


def _workspace_globs(patterns: Iterable) -> List[PathPattern]:
    """The matchers of a workspace's members or exclude globs, relative to its directory; one that is absolute as
    written (project_paths.absolute_as_written) matches nothing, so it is left out"""
    return [_glob_regex(pattern) for pattern in patterns if not absolute_as_written(pattern)]


def package_finder(packages: Iterable[str]) -> Callable[[str], Optional[str]]:
    """A function from a project-relative path to the directory of its package among packages (the nearest one
    above it; "" for the project root; None when no package holds it)"""
    return _package_finder(packages)


def _discovered_targets(rels: List[str], prefix: str, undiscovered: set) -> Dict[str, List[Tuple[str, str]]]:
    """{kind: [(name, path)]} of the targets Cargo discovers by layout among rels (src/bin/<name>.rs or
    src/bin/<name>/main.rs, and tests/, examples/, benches/ alike), the kinds undiscovered names left out (part of
    _package_roots)"""
    auto: Dict[str, List[Tuple[str, str]]] = {kind: [] for kind in ("bin", "test", "example", "bench")}
    dirs = {"src/bin": "bin", "tests": "test", "examples": "example", "benches": "bench"}
    for rel in rels:
        parts = rel.split("/")
        if len(parts) >= 2:
            head = "/".join(parts[:2]) if parts[0] == "src" else parts[0]
            rest = parts[2:] if parts[0] == "src" else parts[1:]
            kind = dirs.get(head)
            if kind in undiscovered:
                continue
            if kind and len(rest) == 1:
                auto[kind].append((rest[0][:-len(RUST_SUFFIX)], prefix + rel))
            elif kind and len(rest) == 2 and rest[1] == "main.rs":
                auto[kind].append((rest[0], prefix + rel))
    return auto


def _package_roots(directory: str, facts: Dict, rels: List[str], exists: Callable[[str], bool]) -> List[List[str]]:
    """[kind, name, path] of the crate roots of the package at directory (facts: its manifest, empty without one;
    rels: its .rs files relative to directory, sorted), in the order ROOT_KINDS gives"""
    name = facts.get("name", "")
    prefix = directory + "/" if directory else ""
    roots: List[List[str]] = []
    taken = set()

    def add(kind: str, target: str, path: str) -> None:
        if path and path not in taken and exists(path):
            taken.add(path)
            roots.append([kind, target, path])

    undiscovered = set(facts.get("undiscovered", []))
    lib_path = facts.get("lib_path", "")
    if lib_path or "lib" not in undiscovered:
        add("lib", facts.get("lib_name") or name, _join(prefix, lib_path) if lib_path else prefix + "src/lib.rs")
    explicit = {kind: [] for kind in ("bin", "test", "example", "bench")}
    for kind, target, path in facts.get("targets", []):
        explicit.setdefault(kind, []).append((target, path))
    auto = _discovered_targets(rels, prefix, undiscovered)
    if "bin" not in undiscovered:
        add("bin", name, prefix + "src/main.rs")
    for kind in ("bin", "test", "example", "bench"):
        base = "src/bin" if kind == "bin" else _TARGET_DIRS[kind]
        for target, path in explicit[kind]:
            if path:
                add(kind, target, _join(prefix, path))
            elif target:
                for candidate in (f"{base}/{target}.rs", f"{base}/{target}/main.rs"):
                    if exists(prefix + candidate):
                        add(kind, target, prefix + candidate)
                        break
        for target, path in sorted(auto[kind], key=lambda item: item[1]):
            add(kind, target, path)
    build = facts.get("build", "")
    add("build", "build", _join(prefix, build) if build else prefix + "build.rs")
    return roots


def _walk(root: str, declarations: Dict[str, list], exists: Callable[[str], bool]) -> Dict[str, str]:
    """The module tree {module path: file} of a crate root, by its mod declarations (see the module docstring)"""
    tree = {"": root}
    seen = {root}
    queue = deque([(root, "", posixpath.dirname(root))])
    while queue:
        file, module, child_dir = queue.popleft()
        for declared in declarations.get(file) or ():
            if not isinstance(declared, (list, tuple)) or len(declared) < 3 or declared[1] != "file":
                continue
            name, attribute = str(declared[0]), str(declared[2] or "")
            parts = name.split("::")
            child = f"{module}::{name}" if module else name
            if child in tree:
                continue
            if attribute:
                base = posixpath.dirname(file) if len(parts) == 1 else posixpath.join(child_dir, *parts[:-1])
                candidates = [_join(base, attribute.replace("\\", "/"))]
            else:
                base = posixpath.join(child_dir, *parts[:-1]) if len(parts) > 1 else child_dir
                last = parts[-1]
                candidates = [_join(base, last + RUST_SUFFIX), _join(base, last + "/mod.rs")]
            for candidate in candidates:
                if candidate is None or candidate in seen or not exists(candidate):
                    continue
                seen.add(candidate)
                tree[child] = candidate
                if attribute or posixpath.basename(candidate) == "mod.rs":
                    next_dir = posixpath.dirname(candidate)
                else:
                    next_dir = candidate[:-len(RUST_SUFFIX)]
                queue.append((candidate, child, next_dir))
                break
    return tree


def _workspaces(manifests: Dict[str, Dict], packages: List[str]) -> Dict[str, str]:
    """{package directory: the directory of its workspace} (see the module docstring)"""
    finder = _package_finder([directory for directory, facts in manifests.items() if facts.get("workspace")])
    result: Dict[str, str] = {}
    candidates: Dict[str, List[str]] = {}
    for directory in packages:
        result[directory] = directory
        if manifests.get(directory, {}).get("workspace"):
            candidates.setdefault(directory, [])
            continue
        # The nearest manifest with a [workspace] table above the package's directory
        root = finder(directory) if directory else None
        if root is not None:
            candidates.setdefault(root, []).append(directory)
    for root, directories in candidates.items():
        facts = manifests[root]
        members, excluded = _workspace_globs(facts.get("members", [])), _workspace_globs(facts.get("exclude", []))
        offset = len(root) + 1 if root else 0

        def is_excluded(rel: str) -> bool:
            return any(pattern.match(rel) for pattern in excluded)

        pending = deque()
        for directory in directories:
            rel = directory[offset:]
            if not is_excluded(rel) and any(pattern.match(rel) for pattern in members):
                result[directory] = root
                pending.append(directory)
        if facts.get("name"):
            pending.append(root)
        # Path dependencies of members below the workspace directory are members too
        inside = set(directories)
        while pending:
            directory = pending.popleft()
            for path in manifests.get(directory, {}).get("path_dependencies", {}).values():
                target = _join(directory, path)
                if target in inside and result[target] != root and not is_excluded(target[offset:]):
                    result[target] = root
                    pending.append(target)
    return result


def _declarations(entries: Iterable) -> Dict:
    """The mod declarations of each scan entry that has some, by path (part of build_crate_model)"""
    declarations = {}
    for entry in entries:
        if isinstance(entry, dict) and entry.get("modules"):
            declarations[_normalize(entry.get("path", ""))] = entry["modules"]
    return declarations


def _files_by_package(files: List[str], finder: Callable[[str], Optional[str]]) -> Dict[str, List[str]]:
    """The files of each package directory ("" for the files of no package) (part of build_crate_model)"""
    by_package: Dict[str, List[str]] = {}
    for path in files:
        package = finder(path)
        by_package.setdefault("" if package is None else package, []).append(path)
    return by_package


def _path_dependencies(directory: str, facts: Dict, manifests: Dict[str, Dict], workspace: str) -> Dict[str, str]:
    """{name: package directory} of a package's path dependencies, its workspace's inherited ones included (part of
    build_crate_model)"""
    path_dependencies = {}
    for name, path in facts.get("path_dependencies", {}).items():
        path_dependencies[name] = _join(directory, path)
    inherited = manifests.get(workspace, {}).get("workspace_path_dependencies", {})
    for name in facts.get("inherited_dependencies", []):
        if name in inherited:
            path_dependencies[name] = _join(workspace, inherited[name])
    return path_dependencies


def _place_unreached(rels: List[str], prefix: str, reached: set, exists: Callable[[str], bool], lib: str,
                     modules: Dict[str, Dict[str, str]]) -> None:
    """The files of a package no mod declaration reaches, placed by the file layout in the module tree of their
    crate root (part of build_crate_model)"""
    for rel in rels:
        path = prefix + rel
        if path in reached:
            continue
        def inner(r, prefix=prefix):
            return exists(prefix + r)
        module = module_path(rel, inner)
        if not module:
            continue
        owner = crate_root_of(rel, inner)
        owner = prefix + owner if owner else (lib if rel.startswith("src/") and not rel.startswith("src/bin/")
                                              else "")
        tree = modules.get(owner)
        if tree is not None and module not in tree:
            tree[module] = path


def build_crate_model(entries: Iterable, manifests: Optional[Dict[str, Dict]] = None) -> Dict:
    """The crate model of the .rs files among scan entries (each a dict with path and modules, the [name, "file" or
    "inline", #[path] value] its mod declarations), over the manifests ({directory: parse_manifest facts}, see
    find_cargo_manifests), as a JSON-ready dict:
    - manifests: the manifests given;
    - packages: {package directory: {name (its crate name, "" without one), lib (the library's crate root, "" without
      one), lib_name, roots ([kind, name, path] of its crate roots), workspace (the directory of its workspace),
      dependencies, path_dependencies ({name: package directory} of those that are packages of the project, the
      workspace's inherited ones included)}};
    - crates: {library crate name: [the package directories whose library has that name]};
    - modules: {crate root: {module path: file}} (the crate root itself is module "").
    See the module docstring for the rules."""
    manifests = dict(manifests or {})
    files = sorted({_normalize(entry.get("path", "")) for entry in entries or ()
                    if isinstance(entry, dict) and str(entry.get("path", "")).endswith(RUST_SUFFIX)})
    if not files:
        return {**empty_crate_model(), "manifests": manifests}
    declarations = _declarations(entries)
    exists = set(files).__contains__
    finder = _package_finder(manifests)
    by_package = _files_by_package(files, finder)
    directories = sorted(set(by_package) | set(manifests))
    workspaces = _workspaces(manifests, directories)
    packages, crates, modules = {}, {}, {}
    reached = set()
    for directory in directories:
        facts = manifests.get(directory, {})
        prefix = directory + "/" if directory else ""
        rels = [path[len(prefix):] for path in by_package.get(directory, [])]
        roots = _package_roots(directory, facts, rels, exists)
        lib = next((path for kind, _, path in roots if kind == "lib"), "")
        lib_name = (facts.get("lib_name") or facts.get("name", "")) if lib else ""
        workspace = workspaces.get(directory, directory)
        path_dependencies = _path_dependencies(directory, facts, manifests, workspace)
        packages[directory] = {
            "name": facts.get("name", ""), "lib": lib, "lib_name": lib_name, "roots": roots,
            "workspace": workspace, "dependencies": list(facts.get("dependencies", [])),
            "path_dependencies": {name: target for name, target in sorted(path_dependencies.items())
                                  if target in manifests or target in by_package}}
        if lib and lib_name:
            crates.setdefault(lib_name, []).append(directory)
        for _, _, root in roots:
            tree = _walk(root, declarations, exists)
            modules[root] = tree
            reached.update(tree.values())
        # The files no declaration reaches: by the file layout, in the tree of their crate root
        _place_unreached(rels, prefix, reached, exists, lib, modules)
    return {"manifests": manifests, "packages": packages, "crates": dict(sorted(crates.items())),
            "modules": modules}


def rust_crate_model(root, entries: Iterable) -> Dict:
    """The crate model of scan entries, over the Cargo.toml files on disk under root (find_cargo_manifests); the
    empty model when the entries hold no .rs file"""
    entries = [entry for entry in entries or () if isinstance(entry, dict)]
    paths = [str(entry.get("path", "")) for entry in entries]
    if not any(path.endswith(RUST_SUFFIX) for path in paths):
        return empty_crate_model()
    return build_crate_model(entries, find_cargo_manifests(root, paths) if root is not None else {})


def project_rust_crates(project_map: Optional[Dict], root) -> Dict:
    """The crate model of scan results: their rust_crates when present; otherwise the model of their entries, over the
    Cargo.toml files on disk when the project root is known (without it, by the file layout alone)"""
    project_map = project_map or {}
    model = project_map.get("rust_crates")
    if isinstance(model, dict):
        return model
    return rust_crate_model(root, project_map.get("files") or [])


# ---------- Resolution ----------


