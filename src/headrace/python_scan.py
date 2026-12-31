"""The Python part of the scan: the module-level functions of a module, the symbols of a Python source (functions,
classes, imports, nesting and lengths), the imports under TYPE_CHECKING, and the imports the scan results record
for a file once the modules of the project are known."""
import ast
from typing import Callable, Dict, Iterable, List, Set, Tuple

from . import utils
from .content_hash import python_function_ranges
from .checkers.size import python_function_nesting
from .file_info import repeated_definitions


def _import_from_targets(node: ast.ImportFrom) -> List[str]:
    """Module strings of a from import: relative imports keep their leading dots; from . import a, b is recorded as .a and .b"""
    dots = "." * (node.level or 0)
    if node.module:
        return [dots + node.module]
    if any(alias.name == "*" for alias in node.names):
        return [dots]
    return [dots + alias.name for alias in node.names]


def _add_from_import(node: ast.ImportFrom, imports: List[str], from_imports: List[list]) -> None:
    """Add the module strings of a from import to imports and, when it names what it imports (not *), its names to
    from_imports (see PythonSymbols.from_imports)"""
    targets = _import_from_targets(node)
    names = [alias.name for alias in node.names if alias.name != "*"]
    if names:
        from_imports.append([len(imports), len(targets), "." * (node.level or 0) + (node.module or ""), names])
    imports.extend(targets)


def _add_import(node, imports: List[str], from_imports: List[list], lines: List[int]) -> None:
    """Add the module strings of an import or from import to imports (and from_imports), and the line of the statement
    for each of them to lines"""
    if isinstance(node, ast.Import):
        imports.extend(alias.name for alias in node.names)
    else:
        _add_from_import(node, imports, from_imports)
    lines += [node.lineno] * (len(imports) - len(lines))


def recorded_imports(imports: Iterable[str], from_imports: Iterable[list],
                     is_module: Callable[[str], bool]) -> List[str]:
    """The imports the scan results record for a Python file, from what its parse gave (imports and from_imports,
    see PythonSymbols) and is_module, which says whether a module string of this file names a module or package of
    the project: from pkg import name is recorded as pkg.name when that is one (the file graph, the cycles and the
    layer edges then follow it to the submodule), and as pkg otherwise; of several names, each module is recorded,
    and pkg once for the others, in the order of the names; the relative imports likewise: from .sub import name
    as .sub.name or .sub, from . import name as .name or . (the package itself, its __init__.py). The other
    imports keep their strings and places."""
    imports = list(imports)
    recorded: List[str] = []
    done = 0
    for index, count, module, names in from_imports:  # in the order of their records
        recorded += imports[done:index] + _followed_names(module, names, is_module)
        done = index + count
    return recorded + imports[done:]


def recorded_import_lines(lines: Iterable[int], from_imports: Iterable[list],
                          is_module: Callable[[str], bool]) -> List[int]:
    """The lines of the imports recorded_imports gives, parallel to them: each record keeps the line of its statement,
    and the records a from import is recorded as all take the line of that from import (lines: parallel to the
    parse's imports)"""
    lines = list(lines)
    recorded: List[int] = []
    done = 0
    for index, count, module, names in from_imports:  # in the order of their records
        line = lines[index] if index < len(lines) else 0
        recorded += lines[done:index] + [line] * len(_followed_names(module, names, is_module))
        done = index + count
    return recorded + lines[done:]


def import_candidates(imports: Iterable[str], from_imports: Iterable[list]) -> List[List[str]]:
    """The candidate modules of every import of a Python file, from what its parse gave (imports and from_imports,
    see PythonSymbols), as the layer check builds them for its statements: [pkg.name, pkg] for each name of from pkg
    import name ([.name, .] for from . import name), and the module string alone for the other imports (import a.b,
    a star import), in the order of the statements"""
    imports = list(imports)
    found: List[List[str]] = []
    done = 0
    for index, count, module, names in from_imports:  # in the order of their records
        found += [[record] for record in imports[done:index]]
        dots = module[:len(module) - len(module.lstrip("."))]
        found += [[f"{module}.{name}" if module.strip(".") else dots + name, module] for name in names]
        done = index + count
    return found + [[record] for record in imports[done:]]


def _followed_names(module: str, names: Iterable[str], is_module: Callable[[str], bool]) -> List[str]:
    """What from module import names is recorded as: module.name for each name that is a module or package of the
    project, and module once (at its first such name) for the names that are not"""
    found: List[str] = []
    seen: Set[str] = set()
    for name in names:
        target = module + name if module.endswith(".") else f"{module}.{name}"
        target = target if is_module(target) else module
        if target not in seen:
            seen.add(target)
            found.append(target)
    return found


_COMPOUND_CHILDREN = (ast.stmt, ast.excepthandler) + ((ast.match_case,) if hasattr(ast, "match_case") else ())


def module_level_function_nodes(tree) -> List[ast.AST]:
    """Function nodes defined at module level (def / async def, in source order): including definitions inside module-level compound statements
    (if/elif/else, try/except/else/finally, with, for/while and their else, each case of match),
    but not definitions inside class bodies or function bodies (methods, closures).

    Both top_level_functions in scan results and the files checked for duplicates use this traversal, so both sides count the same way and the results are symmetric."""
    found: List[ast.AST] = []
    pending = list(reversed(tree.body)) if isinstance(tree, ast.Module) else []
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found.append(node)
        elif not isinstance(node, ast.ClassDef):
            children = [c for c in ast.iter_child_nodes(node) if isinstance(c, _COMPOUND_CHILDREN)]
            pending.extend(reversed(children))
    return found


def _module_level_functions(tree: ast.Module) -> List[str]:
    """Names of functions defined at module level (in source order; see module_level_function_nodes)"""
    return [node.name for node in module_level_function_nodes(tree)]


class PythonSymbols(tuple):
    """What parse_python_source returns: unpacked as (functions, classes, imports, top_level_functions,
    function_lines), with the nested functions of the file's containers in nested_functions (function name -> the
    number of functions defined inside it at any depth) and their own lines in own_function_lines (function name ->
    its lines minus the lines its nested functions cover), and the lines of each definition of a name defined more
    than once in function_definition_lines (see FileInfo.function_definition_lines), and the names of the from
    imports in from_imports: for each from import that names what it imports, [the index of its first record in
    imports, the number of its records there, the module with its leading dots, the names] (from pkg import a, b:
    [i, 1, "pkg", ["a", "b"]]; from . import a, b, recorded as .a and .b: [i, 2, ".", ["a", "b"]]), from which
    recorded_imports works out what the scan results record once the modules of the project are known"""
    nested_functions: Dict[str, int]
    own_function_lines: Dict[str, int]
    function_definition_lines: Dict[str, List[int]]
    # {name: [(line, judged lines, lines in all)]} of every definition, for file_info.record_definitions
    definitions: Dict[str, List[Tuple[int, int, int]]]
    from_imports: List[list]
    import_lines: List[int]  # the line of the statement of each record of imports, parallel to it
    # The range of every def and async def and the docstring spans (content_hash.python_ranges), from the same walk
    function_ranges: List[Tuple[str, int, int]]
    docstring_spans: List[Tuple[int, int, int, int]]


def parse_python_source(content: str, filename: str = "<unknown>") -> tuple:
    """Parse Python source with the standard library ast.

    Returns (functions, classes, imports, top_level_functions, function_lines), a PythonSymbols whose
    nested_functions and own_function_lines name the containers among the functions;
    on failure it raises one of the exceptions in PARSE_ERRORS, which the caller records.
    Functions that share a name are judged by the longest one (of equally long ones, the first in walk order): its
    length is the name's line count, and its nested functions and own lines the name's.
    The syntax tree is walked only once (breadth first): a parent is always visited before its descendants, so on if TYPE_CHECKING: the imports in the branch are marked first
    and skipped when they are visited later. When the source does not contain the text TYPE_CHECKING (and is all ASCII, so NFKC normalization cannot turn anything into it), if statements are not checked.
    """
    tree = utils.parse_python_ast(content, filename)
    functions: List[str] = []
    classes: List[str] = []
    imports: List[str] = []
    from_imports: List[list] = []
    lines: List[int] = []  # the line of each record of imports (PythonSymbols.import_lines)
    function_lines: Dict[str, int] = {}
    function_nodes: List[ast.AST] = []
    check_ifs = "TYPE_CHECKING" in content or not content.isascii()
    type_only: Set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append(node.name)
            function_nodes.append(node)
        elif isinstance(node, ast.ClassDef):
            classes.append(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            if id(node) not in type_only:
                _add_import(node, imports, from_imports, lines)
        elif check_ifs and isinstance(node, ast.If):
            _mark_type_checking_imports(node, type_only)
    nesting = python_function_nesting(function_nodes)
    nesting_by_name: Dict[str, Tuple[int, int]] = {}
    definitions: Dict[str, List[Tuple[int, int]]] = {}
    for node in function_nodes:
        length = (getattr(node, "end_lineno", None) or node.lineno) - node.lineno + 1
        definitions.setdefault(node.name, []).append((node.lineno, nesting[node][1], length))
        if length > function_lines.get(node.name, 0):
            function_lines[node.name] = length
            nesting_by_name[node.name] = nesting[node]
    symbols = PythonSymbols((functions, classes, imports, _module_level_functions(tree), function_lines))
    symbols.nested_functions = {name: nested for name, (nested, _) in nesting_by_name.items() if nested}
    symbols.own_function_lines = {name: own for name, (nested, own) in nesting_by_name.items() if nested}
    symbols.function_definition_lines, symbols.definitions = repeated_definitions(definitions), definitions
    symbols.function_ranges, symbols.docstring_spans = python_function_ranges(function_nodes)
    symbols.from_imports, symbols.import_lines = from_imports, lines
    return symbols


def _is_type_checking(test: ast.AST) -> bool:
    """Whether the condition is exactly TYPE_CHECKING (typing.TYPE_CHECKING, t.TYPE_CHECKING and similar forms)"""
    if isinstance(test, ast.Name):
        return test.id == "TYPE_CHECKING"
    return isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"


def _mark_type_checking_imports(node: ast.If, found: Set[int]) -> None:
    """Record in found the node ids of imports that run only during type checking (under if TYPE_CHECKING:, or under the else of if not TYPE_CHECKING:).
    These imports do not exist at runtime and are not counted as dependencies, so mutual references used only in type annotations are not reported as circular dependencies. Only that branch's subtree is walked."""
    test = node.test
    if _is_type_checking(test):
        branch = node.body
    elif isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not) and _is_type_checking(test.operand):
        branch = node.orelse
    else:
        return
    for statement in branch:
        for inner in ast.walk(statement):
            if isinstance(inner, (ast.Import, ast.ImportFrom)):
                found.add(id(inner))
