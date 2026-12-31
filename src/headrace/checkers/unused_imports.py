"""
Unused imports - names a Python module imports and never references

Every name an import statement binds (the name after "as" when there is one) must be referenced somewhere in the
module: as a name, the leftmost name of an attribute, in a decorator, an annotation, a default value, and so on. The
syntax tree is walked iteratively, so the check needs no recursion however deep the module is nested.
"""

import ast
import posixpath
import re
from typing import Dict, Iterator, List, Optional, Set

from .base import Violation, parse_python, ruled
from ..source_masking import _LINE_BREAK
from ..utils import ParserFaults

DEFAULT_SEVERITY = "info"
SUGGESTION = "remove it or use it"
# Exceptions whose handler marks the imports of a try statement as probing for an optional dependency
IMPORT_ERRORS = frozenset({"ImportError", "ModuleNotFoundError"})
# A noqa comment: bare (every code) or with a list of codes, of which F401 (unused import) keeps the line quiet
NOQA = re.compile(r"#\s*noqa\b(?::\s*(?P<codes>[A-Z]+[0-9]+(?:[,\s]+[A-Z]+[0-9]+)*))?", re.IGNORECASE)
NOQA_CODE = "F401"
# A string annotation longer than this is not parsed (real annotations are short)
STRING_ANNOTATION_MAX = 1000
# Subscripts whose string arguments are values, not annotations: the name -> the index of the first such argument
# (every argument of Literal[...], and the metadata of Annotated[...] after its first argument)
VALUE_SUBSCRIPTS = {"Literal": 0, "Annotated": 1}


def _noqa_lines(lines: List[str], numbers) -> Set[int]:
    """The line numbers (1-based) among numbers whose line carries a noqa comment for unused imports"""
    quiet = set()
    for number in numbers:
        if 0 < number <= len(lines):
            for match in NOQA.finditer(lines[number - 1]):
                codes = match.group("codes")
                if codes is None or NOQA_CODE in re.split(r"[,\s]+", codes.upper()):
                    quiet.add(number)
                    break
    return quiet


def _value_arguments_from(node: ast.AST) -> Optional[int]:
    """For a subscript of Literal or Annotated (by name or as an attribute, such as typing.Literal), the index of
    its first argument whose strings are values (see VALUE_SUBSCRIPTS); None for any other node"""
    if not isinstance(node, ast.Subscript):
        return None
    head = node.value
    name = head.id if isinstance(head, ast.Name) else head.attr if isinstance(head, ast.Attribute) else None
    return VALUE_SUBSCRIPTS.get(name)


def _string_annotation_names(annotation: ast.AST) -> Iterator[str]:
    """The names read inside the string literals of an annotation ('Path', Optional['Path'], 'List[Path]'), each
    string parsed as an expression; a string that does not parse is ignored. The strings found inside a parsed
    string are read too. The strings of Literal[...], and those from the second argument of Annotated[...] on, are
    values and are not parsed (the names around them still count)."""
    pending = [annotation]
    while pending:
        stack = [(pending.pop(), False)]
        while stack:
            node, values = stack.pop()
            if isinstance(node, ast.Name):
                yield node.id
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                text = node.value.strip()
                if values or not text or len(text) > STRING_ANNOTATION_MAX:
                    continue
                try:
                    with ParserFaults():
                        pending.append(ast.parse(text, mode="eval").body)
                except (SyntaxError, ValueError, RecursionError, MemoryError):
                    continue
            first = _value_arguments_from(node)
            if first is None:
                stack.extend((child, values) for child in ast.iter_child_nodes(node))
                continue
            arguments = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
            stack.append((node.value, values))
            stack.extend((argument, values or index >= first) for index, argument in enumerate(arguments))


def _annotations(node: ast.AST) -> List[ast.AST]:
    """The annotations a node holds: of an argument, the return annotation of a function, or of an annotated
    assignment"""
    if isinstance(node, ast.arg):
        return [node.annotation] if node.annotation is not None else []
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return [node.returns] if node.returns is not None else []
    if isinstance(node, ast.AnnAssign):
        return [node.annotation]
    return []


def _catches_import_error(handler: ast.ExceptHandler) -> bool:
    caught = handler.type
    names = caught.elts if isinstance(caught, ast.Tuple) else [caught] if caught is not None else []
    for name in names:
        text = name.id if isinstance(name, ast.Name) else name.attr if isinstance(name, ast.Attribute) else None
        if text in IMPORT_ERRORS:
            return True
    return False


def _is_import_probe(node: ast.AST) -> bool:
    """A try statement (try/except* included) with a handler for ImportError or ModuleNotFoundError"""
    return type(node).__name__ in ("Try", "TryStar") and any(_catches_import_error(h) for h in node.handlers)


def _all_names(value: ast.AST) -> Iterator[str]:
    """String items of the list and tuple literals inside a value assigned to __all__"""
    for node in ast.walk(value):
        if isinstance(node, (ast.List, ast.Tuple)):
            for item in node.elts:
                if isinstance(item, ast.Constant) and isinstance(item.value, str):
                    yield item.value


def _assigns_all(node: ast.AST) -> Optional[ast.AST]:
    """The value of an assignment to __all__ (=, +=, or annotated), or None"""
    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
        targets = [node.target]
    else:
        return None
    if node.value is not None and any(isinstance(t, ast.Name) and t.id == "__all__" for t in targets):
        return node.value
    return None


class UnusedImportsChecker:
    """Reports each name a Python import binds that the module never references (Violation type unused_import). The
    check is opt-in: it runs when the configuration sets enabled to True.

    Not reported: imports in __init__.py and in stub files (.pyi); names listed in __all__; from x import *; aliases
    starting with an underscore (import x as _); same-name aliases (import x as x, from m import y as y), the
    explicit re-export form; names removed with del; imports inside a try statement that handles ImportError or
    ModuleNotFoundError (probing for an optional dependency); __future__ imports; names on a line with a noqa
    comment that is bare or names F401 (or on the first line of the import statement). import x.y counts as used
    when x is referenced. Names inside string annotations count as references (each string is parsed as an
    expression; one that does not parse is ignored, and the strings of Literal[...] and of the metadata of
    Annotated[...] are values); under from __future__ import annotations, annotations remain expressions and count
    as well. Without a tree, check parses the code with checkers.base.parse_python, and code that does not parse
    yields no finding (the parse_error comes from the other checks)."""

    def __init__(self, config: Optional[Dict] = None):
        config = config or {}
        self.enabled = config.get("enabled", False) is True
        self.severity = config.get("severity") or DEFAULT_SEVERITY

    def check(self, code: str, file_path: str, tree: Optional[ast.AST] = None) -> List[Violation]:
        name = posixpath.basename(str(file_path).replace("\\", "/"))
        if not self.enabled or name == "__init__.py" or name.endswith(".pyi"):
            return []
        if tree is None:
            tree = parse_python(code, file_path)[0]
            if tree is None:
                return []
        used: Set[str] = set()
        imports = []
        # Iterative walk that carries whether the node lies inside a try statement probing for an import
        stack = [(tree, False)]
        while stack:
            node, in_probe = stack.pop()
            if isinstance(node, ast.Name):
                # Load and Del: a name that is read, or removed with del, is not reported
                if not isinstance(node.ctx, ast.Store):
                    used.add(node.id)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                if not in_probe:
                    imports.append(node)
            else:
                value = _assigns_all(node)
                if value is not None:
                    used.update(_all_names(value))
                for annotation in _annotations(node):
                    used.update(_string_annotation_names(annotation))
            in_probe = in_probe or _is_import_probe(node)
            stack.extend((child, in_probe) for child in ast.iter_child_nodes(node))
        violations, lines = [], None
        for node in sorted(imports, key=lambda n: (n.lineno, n.col_offset)):
            found = self._unused_names(node, used, file_path)
            if found:
                # Physical lines, numbered as the interpreter numbers them
                lines = lines if lines is not None else _LINE_BREAK.split(code)
                quiet = _noqa_lines(lines, {node.lineno, *(v.line for v in found)})
                violations.extend(v for v in found if node.lineno not in quiet and v.line not in quiet)
        return violations

    def _unused_names(self, node, used: Set[str], file_path: str) -> List[Violation]:
        if isinstance(node, ast.ImportFrom):
            module = "." * (node.level or 0) + (node.module or "")
            if module == "__future__":
                return []
        result = []
        for alias in node.names:
            if alias.name == "*" or (alias.asname is not None and (alias.asname.startswith("_")
                                                                 or alias.asname == alias.name)):
                continue
            bound = alias.asname or alias.name.split(".", 1)[0]
            if bound in used:
                continue
            shown = alias.asname or alias.name
            message = (f"unused import '{shown}' from '{module}'" if isinstance(node, ast.ImportFrom)
                       else f"unused import '{shown}'")
            result.append(ruled(Violation(type="unused_import", severity=self.severity, message=message,
                                          line=getattr(alias, "lineno", node.lineno), file=file_path,
                                          suggestion=SUGGESTION), "unused_imports.enabled"))
        return result
