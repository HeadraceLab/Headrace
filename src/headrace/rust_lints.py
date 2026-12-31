"""
Rust crate paths and lints - the module path of each Rust file, its crate, and the lints allowed for it

The module path a file has in its crate's file layout (module_path, crate_root_of), the package name of the nearest
Cargo.toml (cargo_package_name, rust_locations), and the lints a module allows through the #![allow(...)] of the
files on its way from the crate root (module_allowed_lints). Split out of rust_symbols, which re-exports every name;
it imports only rust_walk, budgets, repository_files, source_decoding and project_paths (the one judge of a path
written in a file) from the package.
"""
import os
import posixpath
import re
from typing import Callable, Dict, Iterable, List, Optional, Tuple, Union

from .budgets import NotUsed, symbols_of_another_file
from .project_paths import drive_on_this_host, join_written
from .repository_files import FILE_KINDS, as_text_mode, read_repository_file
from .source_decoding import read_source
from .rust_walk import rust_symbols

CARGO_MANIFEST = "Cargo.toml"
# The directories whose .rs files are crate roots of their own (tests/x.rs, examples/x.rs, benches/x.rs, and
# x/main.rs below them), as src/bin is inside src
_TARGET_DIRS = ("tests", "examples", "benches")


def _module_of(parts: List[str]) -> str:
    """The module path of the file at parts (relative to a crate root's directory): the extension dropped, a final
    mod dropped, segments joined with ::"""
    parts = list(parts)
    if parts:
        last = parts[-1]
        parts[-1] = last[:-3] if last.endswith(".rs") else last
        if parts[-1] == "mod":
            parts.pop()
    return "::".join(parts)


def _target_module(rest: List[str], prefix: str, has_file: Callable[[str], bool]) -> str:
    """The module path of a file at rest below a directory of crate roots (src/bin, tests, examples, benches, at
    prefix): x.rs and x/main.rs are crate roots; x/<more> is a module of the crate x/main.rs when that file exists,
    and of the x.rs crates (a shared module such as tests/common/mod.rs) otherwise"""
    if len(rest) == 1:
        return ""
    if rest[1:] == ["main.rs"]:
        return ""
    if has_file(prefix + rest[0] + "/main.rs"):
        return _module_of(rest[1:])
    return _module_of(rest)


def module_path(rel: str, has_file: Callable[[str], bool] = lambda path: False) -> str:
    """The module path of a .rs file from its crate root by the file layout, for rel relative to its package (the
    directory of its Cargo.toml): src/lib.rs, src/main.rs, src/bin/*.rs, tests/*.rs, examples/*.rs, benches/*.rs and
    build.rs are crate roots (an empty path), as is x/main.rs below src/bin, tests, examples and benches;
    src/a/b.rs and src/a/b/mod.rs are a::b; src/bin/x/a.rs is a when src/bin/x/main.rs exists (has_file tells,
    for paths relative to the package). A file outside these directories gets the path of its own place below the
    package (a/b.rs: a::b)."""
    parts = [part for part in rel.replace("\\", "/").split("/") if part and part != "."]
    if not parts:
        return ""
    if parts == ["build.rs"]:
        return ""
    if parts[0] == "src":
        rest = parts[1:]
        if rest in (["lib.rs"], ["main.rs"]):
            return ""
        if len(rest) > 1 and rest[0] == "bin":
            return _target_module(rest[1:], "src/bin/", has_file)
        return _module_of(rest)
    if parts[0] in _TARGET_DIRS and len(parts) > 1:
        return _target_module(parts[1:], parts[0] + "/", has_file)
    return _module_of(parts)


_TOML_SECTION = re.compile(r"^[ \t]*\[([^\[\]\n]*)\][ \t]*(?:#.*)?$", re.MULTILINE)
_TOML_NAME = re.compile(r"""^[ \t]*name[ \t]*=[ \t]*(?:"([^"\n]*)"|'([^'\n]*)')""", re.MULTILINE)


def normalize_crate_name(name: str) -> str:
    """A package name as a crate name: - and _ are alike (my-crate is the crate my_crate)"""
    return name.replace("-", "_")


def cargo_package_name(manifest: str) -> str:
    """The [package] name of a Cargo.toml (with - read as _), empty when it has none (a virtual workspace)"""
    sections = list(_TOML_SECTION.finditer(manifest))
    for index, section in enumerate(sections):
        if section.group(1).strip() != "package":
            continue
        end = sections[index + 1].start() if index + 1 < len(sections) else len(manifest)
        found = _TOML_NAME.search(manifest, section.end(), end)
        if found:
            return normalize_crate_name(found.group(1) if found.group(1) is not None else found.group(2))
    return ""


def crate_root_of(rel: str, has_file: Callable[[str], bool]) -> str:
    """The crate root file of the .rs file at rel (relative to its package, as for module_path) whose module is not
    itself a crate root: src/lib.rs (or src/main.rs without a library) for a module below src, src/bin/x/main.rs for
    one below src/bin/x, and x/main.rs below tests, examples and benches; empty for a crate root and for a module
    no single crate root owns (a shared module such as tests/common/mod.rs)"""
    if not module_path(rel, has_file):
        return ""
    parts = [part for part in rel.replace("\\", "/").split("/") if part and part != "."]
    if parts[0] == "src":
        if len(parts) > 3 and parts[1] == "bin":
            candidate = "src/bin/" + parts[2] + "/main.rs"
            return candidate if has_file(candidate) else ""
        for candidate in ("src/lib.rs", "src/main.rs"):
            if has_file(candidate):
                return candidate
        return ""
    if parts[0] in _TARGET_DIRS and len(parts) > 2:
        candidate = parts[0] + "/" + parts[1] + "/main.rs"
        return candidate if has_file(candidate) else ""
    return ""


# The lints of the Rust files module_allowed_lints read: absolute path -> (mtime_ns, size, the file's top-level
# lints, its out-of-line mod declarations as (name segments, allowed lints, #[path] value or ""))
_FILE_LINTS: Dict[str, Tuple[int, int, Union[Tuple[str, ...], NotUsed],
                            Tuple[Tuple[Tuple[str, ...], Tuple[str, ...], str], ...]]] = {}
_FILE_LINTS_LIMIT = 4096
# How many files module_allowed_lints reads from one crate root on its way to a file
_LINT_WALK_LIMIT = 4096


def _file_lints(base: str, rel: str) -> Optional[Tuple[Tuple[str, ...], Tuple[Tuple[Tuple[str, ...], Tuple[str, ...], str], ...]]]:
    """(the #![allow(...)] lints at the top of the file rel below base, its mod name; declarations with their lints
    and #[path] values), read from disk again only when its size or modification time changes; None when it cannot be
    read, or is too heavy to walk (the memo keeps that refusal with its words while the file is unchanged, and a later
    asking says them again to its check in hand without a second walk: every check that does not use the file names
    it; the file's own check refuses it)"""
    full = os.path.join(base, rel)
    try:
        status = os.stat(full)
    except OSError:
        return None
    cached = _FILE_LINTS.get(full)
    if cached is not None and cached[:2] == (status.st_mtime_ns, status.st_size):
        if isinstance(cached[2], NotUsed):
            cached[2].say()
            return None
        return cached[2], cached[3]
    data = read_repository_file(base, rel, FILE_KINDS["source"]).data
    if data is None:
        return None
    source = read_source(data, "rust", full)
    if source.problem is not None:  # cannot be decoded as Rust reads it
        return None
    text = as_text_mode(source.text)  # its line ends as a text-mode open gave them
    # Another file's symbols, through the one place: a file too heavy to walk gives no lints, and is said
    symbols = symbols_of_another_file(rust_symbols, text, rel,
                                      "its lint attributes are not used for the Rust files its modules reach",
                                      checks=("naming",))  # the lints a module allows are read by the naming check
    if len(_FILE_LINTS) >= _FILE_LINTS_LIMIT:
        _FILE_LINTS.clear()
    if isinstance(symbols, NotUsed):
        _FILE_LINTS[full] = (status.st_mtime_ns, status.st_size, symbols, ())
        return None
    declarations = tuple((tuple(module.name.split("::")), module.allowed, module.path)
                         for module in symbols.modules if not module.inline)
    _FILE_LINTS[full] = (status.st_mtime_ns, status.st_size, symbols.file_allowed, declarations)
    return symbols.file_allowed, declarations


def _package_of(base: str, path: str) -> str:
    """The package prefix of the .rs file at path: the directory of its nearest Cargo.toml with a trailing /, or
    empty"""
    directory = posixpath.dirname(path)
    while True:
        manifest = posixpath.join(directory, CARGO_MANIFEST) if directory else CARGO_MANIFEST
        if os.path.isfile(os.path.join(base, manifest)) or not directory:
            break
        directory = posixpath.dirname(directory)
    return directory + "/" if directory else ""


def _crate_of(base: str, path: str) -> Tuple[str, str]:
    """(the package prefix of the .rs file at path: the directory of its nearest Cargo.toml with a trailing /, or
    empty; its crate root file relative to that directory by the file layout, empty when none is found)"""
    prefix = _package_of(base, path)
    return prefix, crate_root_of(path[len(prefix):], lambda rel: os.path.isfile(os.path.join(base, prefix + rel)))


_TOML_TABLE = re.compile(r"^[ \t]*(\[\[?)[ \t]*([A-Za-z0-9_.-]+)[ \t]*\]\]?[ \t]*(?:#.*)?$", re.MULTILINE)
_TOML_PATH = re.compile(r"""^[ \t]*path[ \t]*=[ \t]*(?:"([^"\n]*)"|'([^'\n]*)')""", re.MULTILINE)


def _manifest_targets(manifest: str) -> Tuple[str, List[Tuple[str, str, str]]]:
    """(the [lib] path, [(kind, name, path)] of the [[bin]], [[test]], [[example]] and [[bench]] targets) of a
    Cargo.toml, read line by line (the tables and their name and path keys; empty strings for what is missing)"""
    tables = list(_TOML_TABLE.finditer(manifest))
    lib_path, targets = "", []
    for index, table in enumerate(tables):
        end = tables[index + 1].start() if index + 1 < len(tables) else len(manifest)
        array, header = table.group(1) == "[[", table.group(2)

        def value(pattern: "re.Pattern") -> str:
            found = pattern.search(manifest, table.end(), end)
            return "" if found is None else (found.group(1) if found.group(1) is not None else found.group(2))

        if header == "lib" and not array:
            lib_path = value(_TOML_PATH)
        elif array and header in ("bin", "test", "example", "bench"):
            targets.append((header, value(_TOML_NAME), value(_TOML_PATH)))
    return lib_path, targets


def _candidate_roots(base: str, prefix: str, rel: str) -> List[str]:
    """The crate roots (project-relative) whose mod chain may reach the file at rel (relative to its package at
    prefix), in the order they are tried: the library ([lib] path, otherwise src/lib.rs), src/main.rs, the targets
    the manifest lists, and for a file below src/bin/x, tests/x, examples/x or benches/x the roots x.rs and
    x/main.rs there"""
    lib_path, targets = _manifest_targets(_read_manifest(os.path.join(base, prefix + CARGO_MANIFEST), base))
    roots = [lib_path or "src/lib.rs", "src/main.rs"]
    for kind, name, target in targets:
        if target:
            roots.append(target)
        elif name:
            directory = "src/bin" if kind == "bin" else {"test": "tests", "example": "examples",
                                                          "bench": "benches"}.get(kind, "")
            roots.extend((f"{directory}/{name}.rs", f"{directory}/{name}/main.rs") if directory else ())
    parts = rel.split("/")
    if len(parts) > 3 and parts[:2] == ["src", "bin"]:
        roots.extend((f"src/bin/{parts[2]}.rs", f"src/bin/{parts[2]}/main.rs"))
    elif len(parts) > 2 and parts[0] in _TARGET_DIRS:
        roots.extend((f"{parts[0]}/{parts[1]}.rs", f"{parts[0]}/{parts[1]}/main.rs"))
    found: List[str] = []
    for root in roots:
        full = _in_project(prefix.rstrip("/"), root)
        if full and full not in found and os.path.isfile(os.path.join(base, full)):
            found.append(full)
    return found


def _in_project(directory: str, written: str) -> Optional[str]:
    """A path written in the project (a #[path] value, a target path of Cargo.toml), relative to directory, made
    project-relative by the one judge (project_paths.join_written; a backslash read as a separator, as before); None
    when it is absolute as written or climbs out (docs/GUIDE.md: a #[path] "is honoured when it names a scanned file
    inside the project"; finding 14-6; K2 line 3), and when this system reads a part of it as a drive: a file is looked
    for at the name, and Windows would look on that disk, which can be another than the project's
    (project_paths.drive_on_this_host)"""
    name = join_written(directory, written.replace("\\", "/"))
    return None if name is None or drive_on_this_host(name) else name


def _chain_lints(base: str, root: str, target: str) -> Optional[Tuple[str, ...]]:
    """The lints that reach target (project-relative) along the mod declarations from the crate root root, which the
    module tree places as rust_crates does (a child of a crate root, a mod.rs or a file loaded through #[path] next to
    it, of any other file x.rs below x/; #[path] relative to the declaring file's directory, inside the project): the
    root's #![allow(...)] and the lints of each declaration on the way; None when no chain reaches target. A
    declaration is followed when its file is target, when its module directory holds target, or when its file
    declares a module through #[path] (which may lead anywhere)."""
    found = _file_lints(base, root)
    if found is None:
        return None
    root_allowed = found[0]
    stack = [(root, posixpath.dirname(root), ())]
    seen = {root}
    while stack and len(seen) <= _LINT_WALK_LIMIT:
        file, child_dir, lints = stack.pop()
        found = _file_lints(base, file)
        if found is None:
            continue
        for parts, allowed, attribute in found[1]:
            if attribute:
                where = posixpath.dirname(file) if len(parts) == 1 else posixpath.join(child_dir, *parts[:-1])
                candidates = [_in_project(where, attribute)]
            else:
                where = posixpath.join(child_dir, *parts[:-1])
                candidates = [_in_project(where, parts[-1] + ".rs"), _in_project(where, parts[-1] + "/mod.rs")]
            child = next((candidate for candidate in candidates if candidate
                          and os.path.isfile(os.path.join(base, candidate))), None)
            if child is None:
                continue
            reached = lints + tuple(allowed)
            if child == target:
                return tuple(dict.fromkeys(root_allowed + reached))
            if child in seen:
                continue
            next_dir = posixpath.dirname(child) if attribute or posixpath.basename(child) == "mod.rs" \
                else child[:-len(".rs")]
            child_found = _file_lints(base, child) if not target.startswith(next_dir + "/") else None
            if target.startswith(next_dir + "/") or (child_found is not None and any(d[2] for d in child_found[1])):
                seen.add(child)
                stack.append((child, next_dir, reached))
    return None


def module_allowed_lints(root, path: str) -> Tuple[str, ...]:
    """The lints that reach the .rs file at path (project-relative) from the module tree, as rustc applies them:
    from the crate root whose chain of mod name; declarations reaches the file (src/lib.rs first, then src/main.rs,
    then the targets the manifest lists and the src/bin, tests, examples and benches roots that may own it; see
    _candidate_roots), that root's #![allow(...)] and the lints allowed on each declaration of the chain, which hold
    those of its enclosing inline modules and the #![allow(...)] at the top of its file (a parent mod.rs), a
    #[path = "..."] declaration leading to the file it names. A file no chain reaches (a file no declaration names
    yet) takes the #![allow(...)] of the crate root the file layout gives it and the lints of the declarations that
    lead to its place in the layout (the chain stops where a declaration or a file is missing). The files are read
    from disk under root (again only when their size or modification time changes). The file's own lints are not
    included. Empty for a crate root itself, without root, or when no crate root is found."""
    if root is None or not path.endswith(".rs"):
        return ()
    base = os.fspath(root)
    path = posixpath.normpath(path.replace("\\", "/"))
    prefix, crate_root = _crate_of(base, path)
    rel = path[len(prefix):]
    if not module_path(rel, lambda inner: os.path.isfile(os.path.join(base, prefix + inner))):
        return ()
    for candidate in _candidate_roots(base, prefix, rel):
        if candidate == path:
            return ()
        lints = _chain_lints(base, candidate, path)
        if lints is not None:
            return lints
    if not crate_root:
        return ()
    return _layout_lints(base, prefix, crate_root, rel)


def _layout_lints(base: str, prefix: str, crate_root: str, rel: str) -> Tuple[str, ...]:
    """module_allowed_lints for a file no chain of declarations reaches: the crate root's #![allow(...)] and the
    lints of the declarations that lead to the file's place in the file layout"""
    target = tuple(module_path(rel, lambda inner: os.path.isfile(os.path.join(base, prefix + inner))).split("::"))
    directory = posixpath.dirname(crate_root)
    lints: Dict[str, None] = {}
    current: Tuple[str, ...] = ()
    current_file = prefix + crate_root
    while True:
        found = _file_lints(base, current_file)
        if found is None:
            break
        file_allowed, declarations = found
        if not current:  # The crate root's lints reach every file of the crate, declared or not
            lints.update(dict.fromkeys(file_allowed))
        rest = target[len(current):]
        leading = [(segments, allowed) for segments, allowed, _ in declarations if rest[:len(segments)] == segments]
        if not leading:
            break
        segments, allowed = max(leading, key=lambda item: len(item[0]))
        lints.update(dict.fromkeys(allowed))
        current = current + segments
        if current == target:
            break
        stem = prefix + posixpath.join(directory, *current)
        current_file = next((candidate for candidate in (stem + ".rs", stem + "/mod.rs")
                             if os.path.isfile(os.path.join(base, candidate))), "")
        if not current_file:
            break
    return tuple(lints)


def _read_manifest(path: str, root=None) -> str:
    """The text of the Cargo.toml at path (in the project at root, which the warning names it from); "" when there
    is none or the one reader refuses it (and says why)"""
    data = read_repository_file(root, path, FILE_KINDS["cargo_manifest"]).data
    return as_text_mode(data, "utf-8", "replace") if data is not None else ""


def rust_locations(root, paths: Iterable[str], has_file: Optional[Callable[[str], bool]] = None
                   ) -> Dict[str, Tuple[str, str]]:
    """{path: (crate, module)} for the .rs files among paths (project-relative POSIX paths): the package of a file
    is the directory of its nearest Cargo.toml at or below root (the project root itself when there is none), its
    crate that manifest's [package] name (cargo_package_name; empty for a virtual workspace or without a manifest),
    its module module_path of the file relative to that directory. has_file answers for project-relative paths
    (by default: whether the file exists under root). The manifests are read once per call."""
    base = os.fspath(root) if root is not None else None
    exists = has_file if has_file is not None else (
        (lambda rel: base is not None and os.path.isfile(os.path.join(base, rel))))
    packages: Dict[str, Optional[str]] = {}  # directory -> crate name, or None when it holds no Cargo.toml

    def package_of(directory: str) -> Tuple[str, str]:
        current = directory
        while True:
            if current in packages:
                found = packages[current]
                if found is not None:
                    break
            else:
                manifest = posixpath.join(current, CARGO_MANIFEST) if current else CARGO_MANIFEST
                if base is not None and os.path.isfile(os.path.join(base, manifest)):
                    packages[current] = cargo_package_name(_read_manifest(os.path.join(base, manifest), base))
                    break
                packages[current] = None
            if not current:
                return "", ""
            current = posixpath.dirname(current)
        return current, packages[current] or ""

    result: Dict[str, Tuple[str, str]] = {}
    for path in paths:
        if not path.endswith(".rs"):
            continue
        package, crate = package_of(posixpath.dirname(path))
        prefix = package + "/" if package else ""
        rel = path[len(prefix):]
        result[path] = (crate, module_path(rel, lambda inner, prefix=prefix: exists(prefix + inner)))
    return result
