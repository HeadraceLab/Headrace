"""Shared helpers for the tests of the size-debt split, where oversized modules are split into smaller ones with no
change of behaviour: what a module defines at module level, which modules of its package it imports, and the proof
that names moved from an old module to a new one that the old one re-exports.

Module names are written as tests/test_decoupling.py writes them: the path below the package root without the suffix,
with slashes ("utils", "checkers/base", "checkers/__init__", "__init__" for the package itself)."""
import ast
import importlib
from pathlib import Path
from types import ModuleType
from typing import Iterable, List, Set, Union


_DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)


def _source(path) -> str:
    return Path(path).read_text(encoding="utf-8")


def _module_statements(body: list):
    """The statements that run when the module is loaded: the module body and, recursively, the bodies of its
    module-level if, try, with, for and while blocks (not function or class bodies)"""
    for node in body:
        yield node
        if isinstance(node, _DEFINITIONS):
            continue
        for field in ("body", "orelse", "finalbody", "handlers"):
            inner = getattr(node, field, None)
            if isinstance(inner, list):
                yield from _module_statements([n for n in inner if isinstance(n, ast.AST)])
        for case in getattr(node, "cases", ()):  # match statements (Python 3.10+)
            yield from _module_statements(case.body)


def _target_names(target: ast.AST) -> Set[str]:
    if isinstance(target, ast.Name):
        return {target.id}
    if isinstance(target, (ast.Tuple, ast.List)):
        return set().union(*(_target_names(element) for element in target.elts)) if target.elts else set()
    if isinstance(target, ast.Starred):
        return _target_names(target.value)
    return set()


def defined_names(path) -> Set[str]:
    """The names the module at path defines at module level: functions, classes and assigned names, those inside
    module-level if/try/with blocks included. Imported names are not definitions (a re-export is not one)."""
    names: Set[str] = set()
    for node in _module_statements(ast.parse(_source(path)).body):
        if isinstance(node, _DEFINITIONS):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                names |= _target_names(target)
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
            names |= _target_names(node.target)
    return names


def _package_root(path: Path) -> Path:
    """The outermost directory above path that is a package (holds an __init__.py)"""
    root = path.parent
    while (root.parent / "__init__.py").is_file():
        root = root.parent
    return root


def _module_of(root: Path, dotted: str) -> str:
    """The module name of a dotted path below the package root ("" is the package), or "" when no module is there"""
    base = root.joinpath(*dotted.split(".")) if dotted else root
    if (base / "__init__.py").is_file():
        return (base.relative_to(root) / "__init__").as_posix()
    if base.with_suffix(".py").is_file():
        return base.relative_to(root).as_posix()
    return ""


def _imported(root: Path, here: List[str], node: ast.AST) -> Set[str]:
    """The package modules an import statement loads, for a module in the package whose dotted package is here"""
    found = set()
    if isinstance(node, ast.Import):
        for alias in node.names:
            parts = alias.name.split(".")
            if parts[0] == root.name:
                found.add(_module_of(root, ".".join(parts[1:])))
        return found - {""}
    if node.level:
        if node.level - 1 > len(here):
            return set()
        package = here[:len(here) - (node.level - 1)]
        target = ".".join(package + ([node.module] if node.module else []))
    elif (node.module or "").split(".")[0] == root.name:
        target = ".".join(node.module.split(".")[1:])
    else:
        return set()
    for alias in node.names:
        submodule = _module_of(root, f"{target}.{alias.name}" if target else alias.name)
        found.add(submodule or _module_of(root, target))
    return found - {""}


def headrace_imports(path, top_level_only: bool = False) -> Set[str]:
    """The modules of the package that the module at path imports (relative and absolute imports, resolved to module
    names). top_level_only keeps the imports that run when the module is loaded (module level, its if/try/with
    blocks, class bodies) and leaves out those inside functions. Importing a module of a subpackage counts as importing
    that module (its package's __init__ is not added)."""
    path = Path(path).resolve()
    root = _package_root(path)
    relative = path.relative_to(root).with_suffix("")
    here = list(relative.parts[:-1])
    tree = ast.parse(_source(path))
    if top_level_only:
        nodes = []
        pending = list(tree.body)
        while pending:
            node = pending.pop()
            if isinstance(node, _FUNCTIONS):
                continue
            nodes.append(node)
            pending.extend(ast.iter_child_nodes(node))
    else:
        nodes = list(ast.walk(tree))
    found = set()
    for node in nodes:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            found |= _imported(root, here, node)
    return found


def import_graph(package: Path) -> dict:
    """module -> the modules of the same package it imports at import time (module names as tests/test_decoupling.py writes them)"""
    graph = {}
    for path in sorted(package.rglob("*.py")):
        module = path.relative_to(package).with_suffix("").as_posix()
        graph[module] = headrace_imports(path, top_level_only=True) - {module}
    return graph


def outside_boundary(graph: dict, hub: str, module: str, split_outs: Set[str]) -> Set[str]:
    """The modules module imports at load time that lie outside its hub's dependency boundary: neither reached by the
    hub (directly or through other modules) on paths that pass through none of the modules split out of it, nor one
    of those split-out modules, nor the hub"""
    reached: Set[str] = set()
    pending = [target for target in graph.get(hub, ()) if target not in split_outs]
    while pending:
        node = pending.pop()
        if node not in reached and node not in split_outs:
            reached.add(node)
            pending.extend(graph.get(node, ()))
    return graph.get(module, set()) - reached - split_outs - {hub}


def _module(module: Union[str, ModuleType]) -> ModuleType:
    return importlib.import_module(module) if isinstance(module, str) else module


def assert_moved(old: Union[str, ModuleType], new: Union[str, ModuleType], names: Iterable[str]) -> None:
    """Each name was moved from old to new unchanged: the new module defines it, the old module no longer defines it
    and still offers the very same object under the same name (a re-export)"""
    old, new = _module(old), _module(new)
    old_defined, new_defined = defined_names(old.__file__), defined_names(new.__file__)
    for name in names:
        assert name in new_defined, f"{new.__name__} does not define {name}"
        assert name not in old_defined, f"{old.__name__} still defines {name}"
        assert hasattr(old, name), f"{old.__name__} does not re-export {name}"
        assert getattr(old, name) is getattr(new, name), f"{old.__name__}.{name} is not {new.__name__}.{name}"
