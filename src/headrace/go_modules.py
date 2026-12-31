"""
Go modules - map Go import paths to project directories through go.mod

A Go import names a package, and a package is a directory: the module path declared in go.mod stands for the directory
that holds the go.mod, and the rest of the import path is the package directory below it. A project may hold several
modules (a nested go.mod, as in a go.work workspace or a tools module); the module whose path matches the import on
the longest "/" boundary owns it. An import under no module of the project (the standard library such as fmt or
net/http, cgo's "C", and third-party modules such as github.com/x/y) is external. A go.mod below a directory whose name
starts with _ inside a Go module (such as _examples/rest/go.mod) is not read, since the walk leaves out the Go files
there (source_walk.in_go_ignored_dir).

Across modules, an import resolves only where Go declares the link (find_go_links: the use and replace directives of
go.work, and the local replace directives of go.mod); go_package_dir with an importer and those links applies the
visibility rule, and without them the global rule above.

Depends only on the one reader of repository files and the one judge of a path written in a file (project_paths), so
the scanner, the import resolver and the dependency checker can all use it.
"""

import os
import posixpath
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from .project_paths import join_written
from .repository_files import FILE_KINDS, read_repository_file

GO_MOD = "go.mod"
GO_WORK = "go.work"
GO_SUFFIX = ".go"
# A module directive sits at the top of go.mod; a larger file is read up to this many bytes
_MAX_GO_MOD_BYTES = FILE_KINDS["go_mod"].cap


def _unquote(text: str) -> str:
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"`":
        return text[1:-1]
    return text


def _strip_comment(line: str) -> str:
    """The line without a // comment (a // inside a quoted module path is kept)"""
    quote = None
    for index, char in enumerate(line):
        if quote:
            if char == quote:
                quote = None
        elif char in "\"`":
            quote = char
        elif line.startswith("//", index):
            return line[:index]
    return line


def parse_module_path(text: str) -> Optional[str]:
    """The module path of the first module directive in go.mod text (quotes and comments removed; the block form
    module ( path ) is accepted); None when there is none"""
    in_block = False
    for raw in text.lstrip("\ufeff").splitlines():
        line = _strip_comment(raw).strip()
        if not line:
            continue
        if in_block:
            return _unquote(line.split()[0]) if line != ")" else None
        words = line.split(None, 1)
        if words[0] == "module" and len(words) == 2:
            rest = words[1].strip()
            if rest == "(":
                in_block = True
                continue
            return _unquote(rest.split()[0]) or None
        if words[0] == "module(":
            in_block = True
    return None


def _read_module_path(root: Path, prefix: str) -> Optional[str]:
    """The module path of <root>/<prefix>/go.mod; None when the file does not exist or declares no module. A go.mod
    that cannot be read is logged as a warning (with its project-relative path only) and skipped."""
    data = read_repository_file(root, posixpath.join(prefix, GO_MOD) if prefix else GO_MOD, FILE_KINDS["go_mod"]).data
    if data is None:
        return None
    return parse_module_path(data.decode("utf-8", errors="replace"))


def _normalize(path: str) -> str:
    text = posixpath.normpath(str(path).replace("\\", "/"))
    return "" if text in (".", "/") else text.lstrip("/")


def find_go_modules(root, files: Iterable[str]) -> Dict[str, str]:
    """The Go modules of a project: {directory prefix ("" for the project root): module path}.

    The go.mod of the project root is always tried; so is the go.mod of every directory on the way from each .go file
    of files (project-relative paths) up to the root (each directory once). Directories without a go.mod, or whose
    go.mod declares no module, are left out."""
    directories = {""}
    for name in files or ():
        rel = _normalize(name)
        if not rel.endswith(GO_SUFFIX) or rel.startswith("../"):
            continue
        directory = posixpath.dirname(rel)
        while directory and directory not in directories:
            directories.add(directory)
            directory = posixpath.dirname(directory)
    modules: Dict[str, str] = {}
    for prefix in sorted(directories):
        module = _read_module_path(Path(os.fspath(root)), prefix)
        if module:
            modules[prefix] = module
    return modules


def _directives(text: str, names) -> List[Tuple[str, List[str]]]:
    """(directive, its words) of each directive of go.mod or go.work text named in names, in the order written: the
    one-line form (use ./a) and every line of the block form (use ( ... )); quotes and comments removed"""
    found: List[Tuple[str, List[str]]] = []
    block = None
    for raw in text.lstrip("\ufeff").splitlines():
        words = [_unquote(word) for word in _strip_comment(raw).split()]
        if not words:
            continue
        if block is not None:
            if words == [")"]:
                block = None
            elif block in names:
                found.append((block, words))
            continue
        if len(words) == 2 and words[1] == "(" or words[0].endswith("(") and len(words) == 1:
            block = words[0].rstrip("(")
            continue
        if words[0] in names and len(words) > 1:
            found.append((words[0], words[1:]))
    return found


def _read_text(root: Path, prefix: str, name: str) -> Optional[str]:
    """The text of <root>/<prefix>/<name> (a go.work or a go.mod); None when there is none or the one reader refuses
    it (no regular file, larger than the cap, unreadable), which it says as a warning"""
    kind = FILE_KINDS["go_work" if name == GO_WORK else "go_mod"]
    data = read_repository_file(root, posixpath.join(prefix, name) if prefix else name, kind).data
    return data.decode("utf-8", errors="replace") if data is not None else None


def _local_dir(base: str, target: str, modules: Dict[str, str]) -> Optional[str]:
    """The module directory (a project-relative prefix) a local path of a use or replace directive names: ./ or ../
    (or . and ..), joined to the directory of the file that writes it; None when it leaves the repository, is no
    local path or names no module directory of the project"""
    target = target.replace("\\", "/")
    if target not in (".", "..") and not target.startswith(("./", "../")):
        return None
    joined = join_written(base, target)
    return joined if joined is not None and joined in modules else None


def _replaces(text: str, base: str, modules: Dict[str, str]) -> Dict[str, str]:
    """{import prefix (the left-hand path): target module directory} of the local replace directives of a go.mod or
    go.work text written in the directory base"""
    found: Dict[str, str] = {}
    for _, words in _directives(text, ("replace",)):
        if "=>" not in words:
            continue
        arrow = words.index("=>")
        if arrow == 0 or arrow + 1 >= len(words):
            continue
        target = _local_dir(base, words[arrow + 1], modules)
        if target is not None:
            found[words[0]] = target
    return found


def find_go_links(root, modules: Dict[str, str], files: Iterable[str] = ()) -> Dict[str, Dict]:
    """The declared links between the Go modules of a project (design section 6): {"workspaces": {go.work directory:
    [the module directories its use directives list, sorted]}, "replaces": {module directory: {import prefix: target
    module directory}}}, directories as the prefixes of modules ("" for the root).

    The go.work files are read in the project root and on the way from each .go file of files up to it; a use or
    local replace (./, ../) counts only when it stays inside the repository and names a module directory of modules.
    The replaces of a module are the local replace directives of its go.mod, then those of the nearest go.work that
    lists it (go.work wins for one prefix, as in Go)."""
    root = Path(os.fspath(root))
    directories = {""} | {posixpath.dirname(prefix) for prefix in modules if prefix}
    for name in files or ():
        rel = _normalize(name)
        directory = posixpath.dirname(rel) if rel.endswith(GO_SUFFIX) and not rel.startswith("../") else ""
        while directory and directory not in directories:
            directories.add(directory)
            directory = posixpath.dirname(directory)
    workspaces: Dict[str, List[str]] = {}
    work_replaces: Dict[str, Dict[str, str]] = {}
    for prefix in sorted(directories | set(modules)):
        text = _read_text(root, prefix, GO_WORK)
        if text is None:
            continue
        used = {_local_dir(prefix, words[0], modules) for _, words in _directives(text, ("use",))}
        workspaces[prefix] = sorted(used - {None})
        work_replaces[prefix] = _replaces(text, prefix, modules)
    replaces: Dict[str, Dict[str, str]] = {}
    sets = {key: set(value) for key, value in workspaces.items()}
    for prefix in sorted(modules):
        text = _read_text(root, prefix, GO_MOD)
        own = _replaces(text, prefix, modules) if text is not None else {}
        work = _nearest_workspace(prefix, sets)
        if work is not None:
            own.update(work_replaces.get(work) or {})
        if own:
            replaces[prefix] = own
    return {"workspaces": {key: value for key, value in workspaces.items() if value}, "replaces": replaces}


def _nearest_workspace(module: str, workspaces: Dict[str, Iterable[str]]) -> Optional[str]:
    """The directory of the nearest go.work at or above a module directory whose use list holds it (workspaces:
    {go.work directory: its use list, best a set})"""
    place = module
    while True:
        used = workspaces.get(place)
        if used is not None and module in used:
            return place
        if not place:
            return None
        place = posixpath.dirname(place)


def _own_module(importer: str, modules: Dict[str, str]) -> Optional[str]:
    """The directory of the module that holds a file: the nearest directory above it with a module"""
    directory = posixpath.dirname(_normalize(importer))
    while True:
        if directory in modules:
            return directory
        if not directory:
            return None
        directory = posixpath.dirname(directory)


# One-slot memos of the last module map and the last links resolved through (each held with the object itself, so an
# identity check cannot hit a recycled id): {module path: its directories, sorted}, and per links the use lists as
# sets and the nearest go.work of each module, so that each import costs the depth of its path
_MODULE_MEMO: tuple = (None, -1, {})
_LINKS_MEMO: tuple = (None, {}, {})


def _module_index(modules: Dict[str, str]) -> Dict[str, List[str]]:
    global _MODULE_MEMO
    held, size, index = _MODULE_MEMO
    if held is modules and size == len(modules):
        return index
    index = {}
    for prefix, module in sorted(modules.items()):
        if module:
            index.setdefault(module, []).append(prefix)
    _MODULE_MEMO = (modules, len(modules), index)
    return index


def _visible(directory: str, own: str, links: Dict) -> bool:
    """Whether a module directory is visible from the module own (design section 6): its own module, one of the use
    list of the nearest go.work that lists own, or one of own's local replace targets"""
    global _LINKS_MEMO
    if directory == own:
        return True
    held, sets, nearest = _LINKS_MEMO
    if held is not links:
        sets = {key: frozenset(value) for key, value in (links.get("workspaces") or {}).items()}
        nearest = {}
        _LINKS_MEMO = (links, sets, nearest)
    if own not in nearest:
        nearest[own] = _nearest_workspace(own, sets)
    work = nearest[own]
    return (work is not None and directory in sets[work]) or \
        directory in ((links.get("replaces") or {}).get(own) or {}).values()


def _package_below(prefix: str, module: str, path: str) -> Optional[str]:
    rest = path[len(module):].strip("/")
    if rest and any(part in ("", ".", "..") for part in rest.split("/")):
        return None
    return "/".join(part for part in (prefix, rest) if part)


def go_package_dir(import_path: str, modules: Optional[Dict[str, str]], importer: Optional[str] = None,
                   links: Optional[Dict] = None) -> Optional[str]:
    """The project directory (project-relative POSIX path, "" for the root) of the package an import path names;
    None when no module of the project owns the import (an external package).

    Without an importer or without links (find_go_links), the global rule: the module whose path matches the import
    on the longest "/" boundary (a nested module wins over the module around it; of two with one path, the first in
    path order). With both, the visibility rule (design section 6): the longest match over every module and the
    importer's local replace prefixes (a replace maps its left-hand path to its target); of equal-length matches the
    importer's own module, then a visible one (_visible); the match counts only when it is visible, else the import
    is external. An importer in no module keeps the global rule. Each call costs the depth of the import path."""
    path = str(import_path or "")
    modules = modules or {}
    index = _module_index(modules)
    own = _own_module(importer, modules) if importer is not None and links is not None else None
    replaces = ((links.get("replaces") or {}).get(own) or {}) if own is not None else {}
    prefix = path
    while prefix:
        found = index.get(prefix, [])
        if prefix in replaces:
            found = found + [replaces[prefix]]
        if found:
            if own is None:
                return _package_below(found[0], prefix, path)
            chosen = min(found, key=lambda item: (item != own, not _visible(item, own, links), item))
            return _package_below(chosen, prefix, path) if _visible(chosen, own, links) else None
        prefix = prefix.rpartition("/")[0]
    return None


def is_go_external(import_path: str, modules: Optional[Dict[str, str]], importer: Optional[str] = None,
                   links: Optional[Dict] = None) -> bool:
    """Whether a Go import lies outside the project's modules (the standard library, cgo's "C" and third-party
    modules), or, for an importer with links, in a module it does not see (go_package_dir); an import under a module
    of the project is the project's own even when its directory does not exist"""
    return go_package_dir(import_path, modules, importer, links) is None


def project_go_modules(project_map: Optional[Dict], root) -> Dict[str, str]:
    """The Go modules of scan results: their go_modules when present; otherwise, when they hold .go files and the
    project root is known, the go.mod files on disk are read (find_go_modules)"""
    project_map = project_map or {}
    modules = project_map.get("go_modules")
    if isinstance(modules, dict):
        return modules
    paths = [str(entry.get("path", "")) for entry in project_map.get("files") or [] if isinstance(entry, dict)]
    if root is None or not any(path.endswith(GO_SUFFIX) for path in paths):
        return {}
    return find_go_modules(root, paths)


def project_go_links(project_map: Optional[Dict], root, modules: Optional[Dict[str, str]] = None) -> Optional[Dict]:
    """The declared links of the Go modules of scan results (find_go_links): their go_links when present (a copy);
    otherwise, when the project root is known, the go.mod and go.work files on disk; None when neither is at hand
    (go_package_dir then keeps the global rule)"""
    project_map = project_map or {}
    links = project_map.get("go_links")
    if isinstance(links, dict):
        return {"workspaces": {key: list(value) for key, value in (links.get("workspaces") or {}).items()},
                "replaces": {key: dict(value) for key, value in (links.get("replaces") or {}).items()}}
    if root is None:
        return None
    paths = [str(entry.get("path", "")) for entry in project_map.get("files") or [] if isinstance(entry, dict)]
    if modules is None:
        modules = project_go_modules(project_map, root)
    return find_go_links(root, modules, paths)
