"""
Naming overrides - the Python methods whose names a listed base class fixes (naming.override_bases, design A9 of
2026-11-13)

A method (a function defined directly in a class body, as for the standard-library override names) of a class with a
base written on the class that matches a pattern of naming.override_bases is not name-checked. A base is matched by
its written dotted name, its last segment, the module path the file's own imports give its first segment, and that
path's last segment; only the bases written on the class count, never a class it derives from through another class.
"""
import ast
from typing import Dict, Iterable, List, Optional, Set

from .base import name_matches


def override_patterns(value) -> List[str]:
    """The patterns of a normalized naming.override_bases value (a string or a list of strings; none when absent)"""
    if not value:
        return []
    return [value] if isinstance(value, str) else [item for item in value if isinstance(item, str)]


def import_bindings(tree) -> Dict[str, Optional[str]]:
    """The names the file's imports bind (at any depth, the last binding in source order winning), each with the module
    path it stands for: import a.b binds a to a, import x.y as a binds a to x.y, from m import a binds a to m.a; a
    relative import binds its names to None (no resolved form), and a star import binds no name"""
    nodes = sorted((node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))),
                   key=lambda node: (node.lineno, node.col_offset))
    bindings: Dict[str, Optional[str]] = {}
    for node in nodes:
        for alias in node.names:
            if isinstance(node, ast.Import):
                first = alias.name.split(".")[0]
                bindings[alias.asname or first] = alias.name if alias.asname else first
            elif alias.name != "*":
                absolute = node.level == 0 and node.module
                bindings[alias.asname or alias.name] = f"{node.module}.{alias.name}" if absolute else None
    return bindings


def base_candidates(base, bindings: Dict[str, Optional[str]]) -> List[str]:
    """The names a base expression is matched by: its written dotted text, its last segment, the module path its
    first segment is bound to followed by the rest, and that path's last segment (QWidget for a base written W after
    from PyQt5.QtWidgets import QWidget as W); Base[T] counts as Base, and any other expression (a call, a
    starred list) gives none"""
    node = base.value if isinstance(base, ast.Subscript) else base
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return []
    parts.append(node.id)
    parts.reverse()
    candidates = [".".join(parts), parts[-1]]
    target = bindings.get(parts[0])
    if target is not None:
        resolved = ".".join([target] + parts[1:])
        # and the resolved path's last segment: an aliased class keeps its own name (ruling P1e)
        candidates += [resolved, resolved.rsplit(".", 1)[-1]]
    return candidates


def override_methods(tree, patterns: Iterable[str]) -> Set[int]:
    """The ids of the methods (functions directly in a class body) of the classes that have a base matching one of the
    patterns"""
    patterns = list(patterns)
    methods: Set[int] = set()
    if not patterns:
        return methods
    bindings = None
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef) or not node.bases:
            continue
        if bindings is None:
            bindings = import_bindings(tree)
        if any(name_matches(pattern, candidate) for base in node.bases
               for candidate in base_candidates(base, bindings) for pattern in patterns):
            methods.update(id(item) for item in node.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)))
    return methods
