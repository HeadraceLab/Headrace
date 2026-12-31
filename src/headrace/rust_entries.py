"""
Rust scan entries - what the module index reads from the scan entries of the .rs files

The names each file declares, its use paths with the names they bind and the inline modules they are written in,
whether it may declare any name (a glob use or an item-level macro), its #[macro_export] macros and its extern crate
statements, read into the tables of RustModuleIndex (see rust_module_index, which re-exports every name). It imports
nothing from the package.
"""
import posixpath
from collections import deque
from typing import Dict, Iterable, List, Optional, Tuple

RUST_SUFFIX = ".rs"


def _normalize(path: str) -> str:
    text = posixpath.normpath(str(path).replace("\\", "/"))
    return "" if text in (".", "/") else text.lstrip("/")


def _entry_names(entry: Dict, path: str, exported: Dict[str, List[str]]) -> Tuple[List, set]:
    """The names a scan entry declares (types, functions, constants, macro_rules! macros, its modules) and its inline
    modules; its #[macro_export] macros are added to exported (part of _index_entries)"""
    names = list(entry.get("classes") or []) + list(entry.get("top_level_functions") or []) + \
        list(entry.get("constants") or [])
    for macro in entry.get("macros") or ():
        if isinstance(macro, (list, tuple)) and macro:
            names.append(str(macro[0]))
            if len(macro) > 1 and macro[1]:
                exported.setdefault(path, []).append(str(macro[0]))
    inline = set()
    for module in entry.get("modules") or ():
        if isinstance(module, (list, tuple)) and len(module) > 1:
            names.append(str(module[0]).split("::")[0])
            if module[1] == "inline":
                inline.add(str(module[0]).split("::")[0])
    return names, inline


def _aliases_and_scopes(entry: Dict) -> Tuple[Dict[str, deque], Dict[int, str]]:
    """The aliases of a scan entry's use paths (use path -> the names it binds, in order) and the inline module
    each use path is written in, by its index (part of _index_entries)"""
    aliases: Dict[str, deque] = {}
    for item in entry.get("use_aliases") or ():
        if isinstance(item, (list, tuple)) and len(item) > 1:
            aliases.setdefault(str(item[0]), deque()).append(str(item[1]))
    scopes: Dict[int, str] = {}
    for item in entry.get("import_scopes") or ():
        if isinstance(item, (list, tuple)) and len(item) > 1 and isinstance(item[0], int):
            scopes[item[0]] = str(item[1])
    return aliases, scopes


def _index_entries(entries: Iterable, imports: Optional[Dict[str, Iterable[str]]], declared: Dict[str, frozenset],
                   uses_of: Dict[str, List[Tuple[Tuple[str, ...], str, str]]], opened: Dict[str, bool],
                   path_scopes_of: Dict[str, Dict[str, set]], exported: Dict[str, List[str]],
                   extern_crates: Dict[str, List[Tuple[str, str]]], extern_names: set) -> None:
    """From the scan entries of the .rs files: the names each file declares, its use paths with the names they bind
    and the inline modules they are written in, whether it may declare any name, its #[macro_export] macros and its
    extern crate statements (part of RustModuleIndex.__init__)"""
    for entry in entries or ():
        if not isinstance(entry, dict) or not str(entry.get("path", "")).endswith(RUST_SUFFIX):
            continue
        path = _normalize(entry["path"])
        names, inline = _entry_names(entry, path, exported)
        declared[path] = frozenset(str(name) for name in names)
        recorded = (imports or {}).get(entry["path"], entry.get("imports"))
        if recorded is None:
            # No use paths known for the file: it may re-export any name
            uses_of[path], opened[path] = [], True
            continue
        aliases, scopes = _aliases_and_scopes(entry)
        uses, glob, path_scopes = [], bool(entry.get("item_macros")), {}
        for item in entry.get("extern_crates") or ():
            if isinstance(item, (list, tuple)) and len(item) > 1:
                extern_crates.setdefault(path, []).append((str(item[0]), str(item[1])))
                if item[0] == "self":
                    # extern crate self as name;: name is the crate itself
                    uses.append((("crate",), str(item[1]), ""))
                else:
                    extern_names.add((path, str(item[1])))
        for number, imported in enumerate(recorded):
            scope = scopes.get(number, "")
            path_scopes.setdefault(str(imported), set()).add(scope)
            segments = tuple(str(imported).split("::"))
            if segments[-1] == "*":
                # A glob of the file's own module (use super::* in its inline tests module) brings in no name
                if not (segments[0] == "self" and all(segment in inline for segment in segments[1:-1])):
                    glob = True
            elif segments[-1]:
                pending = aliases.get(str(imported))
                bound = pending.popleft() if pending else segments[-1]
                bound = bound[2:] if bound.startswith("r#") else bound  # use x::r#name; binds name
                if bound != "_":
                    uses.append((segments, bound, scope))
        uses_of[path], opened[path] = uses, glob
        path_scopes_of[path] = path_scopes


def _declare_exported_macros(exported: Dict[str, List[str]], locations: Dict[str, List[Tuple[str, Tuple[str, ...]]]],
                             declared: Dict[str, frozenset]) -> None:
    """The #[macro_export] macros of a crate, declared at its crate root (part of RustModuleIndex.__init__)"""
    declared_at_roots: Dict[str, set] = {}
    for path, names in exported.items():
        for root, _ in locations.get(path, ()):
            declared_at_roots.setdefault(root, set()).update(names)
    for root, names in declared_at_roots.items():
        declared[root] = declared.get(root, frozenset()) | frozenset(names)
