"""The dangerous Python calls of the forbidden-pattern checker (checkers/patterns.py), found through the syntax tree:
the calls and their suggestions, the names each scope binds and receives, what a name holds, and the mixin with
_python_calls. Split out of checkers/patterns.py; checkers/patterns re-exports the names it moved.

A call is the call its callee is BOUND to (design K10, Line A1; the designer's answer 8 of 2026-12-19: "bind the name to
the call, not just the spelling"): in the scope that holds a read, the last binding of the name above it of another
form than an assignment says what the name is, and the assignments after it give a value when every one of them gives
it, a None excepted; a scope around a function is read by the same rule as it stands when its own body has been
built, at the end of that body (the designer's letter 4 (c) of 2026-12-23); a name another body binds in a scope
under global or nonlocal is read there in his three steps (his answer of 2026-12-23 to the sixth file,
_Binder._beside); a module named by a constant (__import__, importlib.import_module), an attribute named by a
constant (getattr), a star import and .__call__ are followed. A yaml.load whose Loader the check cannot name gives no
finding and a note in the result (the addendum, point 3)."""

import ast
from bisect import bisect_left, bisect_right
from typing import Dict, Iterable, Iterator, List, NamedTuple, Optional, Set, Tuple, Union

from ...python_syntax import mask_python
from ..base import Violation, parse_python


# Built-in Python calls: canonical dotted name -> suggestion
_PYTHON_CALLS = {
    "eval": "use ast.literal_eval for literals, or avoid evaluating strings as code",
    "exec": "avoid executing strings as code",
    "compile": "avoid compiling strings into code at run time",
    "os.system": "use subprocess.run with a list of arguments",
    "os.popen": "use subprocess.run with a list of arguments and capture_output=True",
    "pickle.load": "use a data format such as json for data that may come from outside",
    "pickle.loads": "use a data format such as json for bytes that may come from outside",
    "marshal.load": "use a data format such as json; marshal is meant for the interpreter's own files",
    "marshal.loads": "use a data format such as json; marshal is meant for the interpreter's own bytes",
}
_SHELL_SUGGESTION = "pass a list of arguments without shell=True"
_YAML_SUGGESTION = "use yaml.safe_load, or pass Loader=yaml.SafeLoader"
# The built-in functions above may also be called through the builtins module
_BUILTINS = ("eval", "exec", "compile")
# The loaders PyYAML ships, as read in its own source (PyYAML 6.0.3, yaml/loader.py and yaml/cyaml.py): those whose
# constructor makes instances of any class and imports any module (Constructor and UnsafeConstructor: the tags
# python/object, python/object/new, python/object/apply and python/module), and those whose constructor does not
# (BaseConstructor, SafeConstructor, and FullConstructor, which since PyYAML 5.4 names an attribute of a module already
# imported, python/name, and builds no instance); in the module yaml and in the modules that define them
_YAML_MODULES = ("yaml", "yaml.loader", "yaml.cyaml")
_YAML_UNSAFE_LOADERS = frozenset(f"{module}.{name}" for module in _YAML_MODULES
                                 for name in ("Loader", "UnsafeLoader", "CLoader", "CUnsafeLoader"))
_YAML_SAFE_LOADERS = frozenset(f"{module}.{name}" for module in _YAML_MODULES
                               for name in ("SafeLoader", "CSafeLoader", "BaseLoader", "CBaseLoader", "FullLoader",
                                            "CFullLoader"))
# The full loaders, safe as PyYAML 5.4 and later build them; before 5.4 they built instances: passed with a note
_YAML_FULL_LOADERS = frozenset(f"{module}.{name}" for module in _YAML_MODULES for name in ("FullLoader", "CFullLoader"))
# The rules of the notes of a yaml.load the check does not judge, and of one it passes on PyYAML's version
YAML_FULL_LOADER = "yaml FullLoader on PyYAML's version"
# The yaml calls that take a Loader, and those that always load with the unsafe one
_YAML_LOADS = ("yaml.load", "yaml.load_all")
_YAML_UNSAFE_LOADS = ("yaml.unsafe_load", "yaml.unsafe_load_all")
# The yaml calls that are a yaml.load with the full loader written another way, with the Loader each loads with (read
# in PyYAML 6.0.3, yaml/__init__.py: full_load(stream) is load(stream, FullLoader), and full_load_all(stream) is
# load_all(stream, FullLoader)): two spellings of one load get one answer, where the Loader of a call is read
# (_yaml_load; the lead's ruling of 2026-12-24 on the designer's note on Ruled 11)
_YAML_LOADS_WITH = {"yaml.full_load": "yaml.FullLoader", "yaml.full_load_all": "yaml.FullLoader"}
# The calls that give a module named by a constant (__import__ gives the top package of a dotted name), and getattr
_IMPORT_BY_NAME = ("__import__", "builtins.__import__")
_IMPORT_MODULE = ("importlib.import_module",)
_GETATTR = ("getattr", "builtins.getattr")
# The built-in names the check knows: the dangerous calls and the two the reader follows. The ONE place that says
# which names are "the built-in of that name" where the module's own body gives no binding: these answer as the
# built-in and every other name names nothing, for a name another body binds under global, read in the module above
# every binding the module's own body makes of it (_Binder._beside; the designer's reading of 2026-12-24, at the
# module anchor only), and for a name a function or a class body declares global that no body binds in the module
# (_Binder._name). A stated exception to "no name-based special case" (his condition 3 of 2026-12-23), justified as
# Python's own kind: they are the names the language resolves without a binding in the module; it is no second road
# that keeps the previous table for such names. The exception is by that kind of the language, not by whether
# another body binds the name (his answer of 2026-12-25, letter (a)): both sites ask this one place. And it answers
# "independently of what another body does" (his words), not of what the body that reads the name does itself:
# where that body declares the name global and binds it above the place, its own binding answers (_Binder._own;
# his letter (b) of that day)
_RESOLVED_BY_PYTHON = (*_BUILTINS, _IMPORT_BY_NAME[0], _GETATTR[0])
# The rule of the note of a yaml.load whose Loader the check cannot name (a record of a step that did not run, which
# the checker hands to the result: ForbiddenPatternChecker._say_step_not_run)
YAML_NOT_NAMED = "yaml Loader not named"


def _dotted_name(node: ast.AST) -> Optional[str]:
    """The dotted name of a name and its attributes; no longer read here (_Binder.named reads a callee), left in place
    for one join, and removed with the other replaced names by K10's Line E"""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    parts.append(node.id)
    return ".".join(reversed(parts))


_FUNCTION_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
_COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


# The table entry of a name a function or class body declares global: it is looked up in the module
GLOBAL = "<global>"
# Nodes that bind a name held in a string field (the node's name, or the rest of a mapping pattern)
_NAMED_BINDINGS = ((ast.ExceptHandler, "name"), (ast.MatchAs, "name"), (ast.MatchStar, "name"),
                   (ast.MatchMapping, "rest"))


# The forms of binding, as the reader classes them, the one table of them (CONFIG.md, section 11, lists both kinds in
# these words; tests/test_forbidden_patterns_bound_values.py holds the two in step): an ASSIGNMENT gives the name a
# value, followed where the value for the name is plain (a tuple of plain values element by element) and otherwise a
# value the reader cannot follow; ANOTHER FORM says what the name is from there on (the lead's rulings of 2026-12-23
# on the third look, point 3). A bare annotation (x: T) is neither: it binds nothing at module or class level and, in a
# function, makes the name local with no value (point 4)
BINDING_FORMS = (
    ("assignment", "an assignment with `=`, a tuple or starred target included",
     (ast.Assign,)),
    ("assignment", "an annotated assignment with a value", (ast.AnnAssign,)),
    ("assignment", "an augmented assignment such as `+=`", (ast.AugAssign,)),
    ("assignment", "an assignment expression `:=`", (ast.NamedExpr,)),
    ("other", "an import", (ast.Import, ast.ImportFrom)),
    ("other", "a `def`", (ast.FunctionDef, ast.AsyncFunctionDef)),
    ("other", "a `class`", (ast.ClassDef,)),
    ("other", "a loop target", (ast.For, ast.AsyncFor)),
    ("other", "a `with ... as` target", (ast.With, ast.AsyncWith)),
    ("other", "an `except ... as` name", (ast.ExceptHandler,)),
    ("other", "a parameter", (ast.arguments,)),
    ("other", "a `match` capture", (ast.MatchAs, ast.MatchStar, ast.MatchMapping)),
    ("other", "a `del` target, which leaves the name with no value from there on", (ast.Delete,)),
    ("other", "a `type` alias", tuple(node for node in (getattr(ast, "TypeAlias", None),) if node is not None)),
    ("other", "a comprehension's own target", (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)),
)
# The kind of each node of the table: the walk of a scope (_scope_bindings) asks it which statements are assignments
_KIND_OF = {node: kind for kind, _words, nodes in BINDING_FORMS for node in nodes}
# A value the reader cannot follow, given by an assignment it does not follow (an augmented assignment, a tuple whose
# value is no tuple of the same length): named() names nothing for it
_UNFOLLOWED = ast.Constant(value=Ellipsis)
# The value slot of a `del` target that is a statement of the scope's own body (_scope_bindings): such a `del` always
# runs where the body runs, so the scope binds the name no longer from there on (_State.gone, _SURELY). A `del` that
# is a statement of the `finally` block of such a statement counts as one too (_run_for_certain)
_DEL = object()
# The statements with a `finally` block
_TRY = tuple(node for node in (ast.Try, getattr(ast, "TryStar", None)) if node is not None)


# Where a binding takes effect in the text: (line, column), compared with the place of a name that is read
_Place = Tuple[int, int]


class _MayDel(NamedTuple):
    """The value slot of a `del` that may or may not have run (_scope_bindings): a `del` inside an `if`, a loop, a
    `try` (its `finally` block excepted: _run_for_certain), a `with` or a `match` (a context manager can swallow an
    exception and skip the rest of its block, so nothing in a `with` is certain to have run), and the end of an
    `except ... as` clause, which deletes its name
    where the clause ran. since: the place before which the scope's bindings say what the name held before it: the
    del's own place, and for an except clause the place where the clause bound its name, past that binding and
    anything assigned inside the clause. What the name holds after it: _perhaps_deleted"""
    since: _Place


# Where the read of a name began: the scopes it can see, innermost last, and its place in the innermost
_Origin = Tuple[Tuple[ast.AST, ...], Optional[_Place]]
# A binding with its place: (place, name, kind, value); kind "import" (value: the dotted name, None for a relative
# import), "assign" (value: the expression assigned), "none" (an assignment of None) or "other" (any other binding)
_Placed = Tuple[_Place, str, str, object]
_Bindings = Tuple[Set[str], List[Tuple[int, int, str, Optional[str]]], Set[str], Set[str], Dict[str, List[ast.AST]],
                  List[_Placed]]


def _end(node: ast.AST) -> _Place:
    """The place a node ends at"""
    return node.end_lineno, node.end_col_offset


class Held(NamedTuple):
    """What a name holds in a scope's table (_scope_names): the values its assignments there give it, every one of
    them (a None left out); the name holds a call the check can name when all of them name the same one"""
    values: Tuple[ast.AST, ...]


def _pairs(target: ast.AST, value: Optional[ast.AST]) -> Iterator[Tuple[str, ast.AST]]:
    """(name, the value it is given) for every name a target binds: a plain name its value; a tuple or list of targets,
    element by element, where the value is a tuple or list of the same length with no starred element; any other name
    (starred, or a value that is no such tuple) _UNFOLLOWED. Attributes and subscripts bind no name. Walked
    iteratively"""
    stack = [(target, value)]
    while stack:
        target, value = stack.pop()
        if isinstance(target, ast.Name):
            yield target.id, value if value is not None else _UNFOLLOWED
        elif isinstance(target, (ast.Tuple, ast.List)):
            plain = isinstance(value, (ast.Tuple, ast.List)) and len(value.elts) == len(target.elts) and not any(
                isinstance(item, ast.Starred) for item in (*value.elts, *target.elts))
            stack.extend(zip(target.elts, value.elts if plain else [None] * len(target.elts)))
        elif isinstance(target, ast.Starred):
            stack.append((target.value, None))


def _assignment(node: ast.AST, others: Set[str], values: Dict[str, List[ast.AST]], nones: Set[str],
                stack: list, placed: List[_Placed], places: Dict[int, _Place]) -> None:
    """The names an assignment binds (BINDING_FORMS: =, an annotated assignment with a value, an augmented assignment,
    an assignment expression outside a comprehension): each name the value it is given (_pairs; a None in nones; an
    augmented assignment's value is one the reader cannot follow), taking effect where the statement ends; the value
    and what the targets read (attributes, subscripts) are walked as before"""
    if isinstance(node, ast.Assign):
        targets, value = node.targets, node.value
    elif isinstance(node, ast.AugAssign):
        targets, value = [node.target], _UNFOLLOWED
    else:
        targets, value = [node.target], node.value
    for target in targets:
        for name, given in _pairs(target, value):
            if isinstance(given, ast.Constant) and given.value is None:
                nones.add(name)
                placed.append((_end(node), name, "none", None))
            else:
                values.setdefault(name, []).append(given)
                placed.append((_end(node), name, "assign", given))
        stack.extend(item for item in ast.walk(target) if isinstance(item, (ast.Attribute, ast.Subscript)))
    stack.extend(child for child in (node.value, getattr(node, "annotation", None)) if child is not None)


def _scope_bindings(scope: ast.AST) -> _Bindings:
    """What a scope binds itself, as (names bound otherwise than by an import, imports as (line, column, local name,
    dotted name, None for a relative import), names declared global, names declared nonlocal, the names every binding
    of which is an assignment, with the values those give them, a None left out, and every binding with the place in
    the text where it takes effect: the end of an assignment, an augmented assignment, an assignment expression, an
    import, a definition; the end of the iterable for a loop target; the end of an except clause's type expression
    for its name, and the end of the clause for the `del` of that name; a parameter before everything): what a
    statement binds takes effect when its value has been made; see _scope_names and _scope_placed"""
    others: Set[str] = set()
    imports: List[Tuple[int, int, str, Optional[str]]] = []
    declared_global: Set[str] = set()
    declared_nonlocal: Set[str] = set()
    values: Dict[str, List[ast.AST]] = {}
    nones: Set[str] = set()
    placed: List[_Placed] = []
    places: Dict[int, _Place] = {}  # the place a Name target takes effect at, where it is not where it ends
    # Where the walk starts (_scope_stack): a function's parameters are bound before its body is read
    stack = _scope_stack(scope, others)
    placed.extend(((0, 0), name, "other", None) for name in others)
    # The names that a `del` among the statements that have run for certain deletes (_DEL)
    ended = {id(name) for node in _run_for_certain(stack) if isinstance(node, ast.Delete) for target in node.targets
             for name in ast.walk(target) if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Del)}
    # Nodes inside the comprehensions of the scope, where only assignment expressions bind in this scope
    in_comprehensions: List[ast.AST] = []
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            others.add(node.name)
            placed.append((_end(node), node.name, "other", None))
        elif isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            others.add(node.id)
            at = places.get(id(node), _end(node))
            gone = None if isinstance(node.ctx, ast.Store) else _DEL if id(node) in ended else _MayDel(at)
            placed.append((at, node.id, "other", gone))
        elif isinstance(node, ast.Global):
            declared_global.update(node.names)
        elif isinstance(node, ast.Nonlocal):
            declared_nonlocal.update(node.names)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.asname or alias.name.split(".", 1)[0]
                imports.append((node.lineno, node.col_offset, local, alias.name if alias.asname else local))
                placed.append((_end(node), local, "import", imports[-1][3]))
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "*":
                    continue
                if node.level or not node.module:
                    imports.append((node.lineno, node.col_offset, alias.asname or alias.name, None))
                else:
                    imports.append((node.lineno, node.col_offset, alias.asname or alias.name,
                                    f"{node.module}.{alias.name}"))
                placed.append((_end(node), imports[-1][2], "import", imports[-1][3]))
        elif isinstance(node, _COMPREHENSIONS):
            in_comprehensions.append(node)
        elif _KIND_OF.get(type(node)) == "assignment" and not (isinstance(node, ast.AnnAssign) and node.value is None):
            _assignment(node, others, values, nones, stack, placed, places)
        elif isinstance(node, ast.AnnAssign):
            # a bare annotation (x: T) gives the name no value: at module or class level it binds nothing; in a
            # function it makes the name local, with no value, as Python does (the third look's k10a1c-5)
            if isinstance(node.target, ast.Name) and isinstance(scope, _FUNCTION_SCOPES):
                nones.add(node.target.id)
                placed.append((_end(node), node.target.id, "none", None))
            stack.extend(child for child in (node.annotation, node.target) if not isinstance(child, ast.Name))
        elif not isinstance(node, ast.Lambda):
            _named_by_form(node, others, placed)
            _target_places(node, places)
            stack.extend(ast.iter_child_nodes(node))
    # The assignment expressions inside the scope's comprehensions (_comprehension_bindings)
    _comprehension_bindings(in_comprehensions, others, placed, values)
    held = {name: found for name, found in values.items() if name not in others}
    return others | set(values) | nones, imports, declared_global, declared_nonlocal, held, placed


def _run_for_certain(statements: Iterable[ast.AST]) -> Iterator[ast.AST]:
    """The statements that have run for certain when the line after the last of statements is reached: each of them,
    and those of the `finally` block of a `try` among them, since a `finally` block has always run by then (the
    blocks of its `try`, `except` and `else` may have been left early or not been entered)"""
    stack = list(statements)
    while stack:
        node = stack.pop()
        yield node
        if isinstance(node, _TRY):
            stack.extend(node.finalbody)


def _named_by_form(node: ast.AST, others: Set[str], placed: List[_Placed]) -> None:
    """The names a node binds by its form (_NAMED_BINDINGS: the name of an except clause, the captures of a match
    pattern), each where the node ends; the name of an except clause where the clause's type expression ends (it is
    bound when the exception has been matched, so it does not answer a read inside that expression), and once more
    where the clause ends: the clause deletes its name there where it ran, a del that may have happened, which
    meets what the scope held before the clause bound it (_MayDel). That del is placed one column past the clause's
    end, so that it follows every binding inside the clause (an assignment that ends the clause takes effect at
    that very end) and stands before everything after it, which begins on a later line"""
    named = [getattr(node, field) for kind, field in _NAMED_BINDINGS if isinstance(node, kind) and getattr(node, field)]
    if not named:
        return
    others.update(named)
    at = _end(node.type) if isinstance(node, ast.ExceptHandler) else _end(node)
    placed.extend((at, name, "other", None) for name in named)
    if isinstance(node, ast.ExceptHandler):
        line, column = _end(node)
        placed.extend(((line, column + 1), name, "other", _MayDel(at)) for name in named)


def _target_places(node: ast.AST, places: Dict[int, _Place]) -> None:
    """The place the names of a loop's target take effect at: after its iterable"""
    if isinstance(node, (ast.For, ast.AsyncFor)):
        target, at = node.target, _end(node.iter)
    else:
        return
    places.update((id(name), at) for name in ast.walk(target) if isinstance(name, ast.Name))


def _scope_stack(scope: ast.AST, others: Set[str]) -> list:
    """The nodes the walk of a scope starts from (_scope_bindings), adding a function's parameters to others"""
    if isinstance(scope, _FUNCTION_SCOPES):
        args = scope.args
        others.update(arg.arg for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg)
                      if arg is not None)
        stack = list(scope.body) if isinstance(scope.body, list) else [scope.body]
    elif isinstance(scope, _COMPREHENSIONS):
        stack = [generator.target for generator in scope.generators]
    elif isinstance(scope, ast.ClassDef):
        stack = list(scope.body)
    else:
        stack = list(ast.iter_child_nodes(scope))
    return stack


def _comprehension_bindings(in_comprehensions: List[ast.AST], others: Set[str],
                            placed: Optional[List[_Placed]] = None,
                            values: Optional[Dict[str, List[ast.AST]]] = None) -> None:
    """The names that assignment expressions inside the scope's comprehensions bind in the scope (_scope_bindings): an
    assignment (BINDING_FORMS) with its value, at the end of the assignment expression (into values and placed; into
    others where no values are kept)"""
    while in_comprehensions:
        node = in_comprehensions.pop()
        if isinstance(node, ast.NamedExpr) and isinstance(node.target, ast.Name):
            if values is None:
                others.add(node.target.id)
            else:
                values.setdefault(node.target.id, []).append(node.value)
            if placed is not None:
                placed.append((_end(node), node.target.id, "assign", node.value))
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            in_comprehensions.extend(ast.iter_child_nodes(node))


_Imports = List[Tuple[int, int, str, Optional[str]]]
_DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def _in_source(entry: Tuple[int, int, str, Optional[str]]) -> tuple:
    """The key that puts imports (_Imports) in the order of the source, of which the last one counts: line, column,
    local name, dotted name"""
    return (*entry[:3], entry[3] or "")


def _nonlocal_target(name: str, functions: Tuple[ast.AST, ...], bindings) -> Optional[ast.AST]:
    """The function a nonlocal name of a body refers to: the nearest of the functions around the body (innermost
    last) that binds the name itself, passing over those that declare it nonlocal in turn; None when there is none"""
    for function in reversed(functions):
        others, imports, declared_global, declared_nonlocal, *_rest = bindings(function)
        if name in declared_nonlocal:
            continue
        if name in declared_global:
            return None
        if name in others or any(entry[2] == name for entry in imports):
            return function
    return None


# What other bodies bind in a scope (_received_bindings): the names they bind otherwise than by an import, their
# imports, and, by name, each binding of theirs that is no import as (kind as in _Placed, the value an assignment
# gives, the scopes of the body that makes it, innermost last, in which that value is read)
_Received = Tuple[Set[str], _Imports, Dict[str, List[Tuple[str, object, Tuple[ast.AST, ...]]]]]


def _received_bindings(tree: ast.AST) -> Dict[int, _Received]:
    """The bindings function and class bodies make for other scopes, by the id of the scope that receives them, as
    (names bound otherwise than by an import, imports as in _scope_bindings, and by name each binding that is no
    import, with its kind, its value and the scopes of the body that makes it): the bindings of a name
    a body declares global go to the module, and those of a name it declares nonlocal to the function _nonlocal_target
    finds (class bodies are not among the functions around a body). The tree is walked iteratively."""
    own: Dict[int, _Bindings] = {}

    def bindings(node: ast.AST) -> _Bindings:
        if id(node) not in own:
            own[id(node)] = _scope_bindings(node)
        return own[id(node)]

    received: Dict[int, _Received] = {}

    def receive(scope: ast.AST, names: Set[str], body: Tuple[ast.AST, ...]) -> None:
        others, imports, _global, _nonlocal, _held, placed = bindings(body[-1])
        entry = received.setdefault(id(scope), (set(), [], {}))
        entry[0].update(others & names)
        entry[1].extend(item for item in imports if item[2] in names)
        for _at, name, kind, value in placed:
            if name in names and kind != "import":
                entry[2].setdefault(name, []).append((kind, value, body))

    stack: List[Tuple[ast.AST, Tuple[ast.AST, ...]]] = [(tree, ())]
    while stack:
        node, functions = stack.pop()
        if isinstance(node, _DEFINITIONS):
            _others, _imports, declared_global, declared_nonlocal, *_rest = bindings(node)
            body = (tree, *functions, node)  # the scopes a read in the body sees (_inner: no class body around it)
            receive(tree, declared_global, body)
            targets: Dict[int, Tuple[ast.AST, Set[str]]] = {}  # each function that receives, with the names it gets
            for name in declared_nonlocal:
                target = _nonlocal_target(name, functions, bindings)
                if target is not None:
                    targets.setdefault(id(target), (target, set()))[1].add(name)
            for target, names in targets.values():
                receive(target, names, body)
            if not isinstance(node, ast.ClassDef):
                functions += (node,)
        stack.extend((child, functions) for child in ast.iter_child_nodes(node))
    return received


_Table = Dict[str, Union[None, str, Held]]


def _scope_names(scope: ast.AST, received: Optional[_Received] = None) -> _Table:
    """The names a scope (the module, a function, a lambda, a class body, or a comprehension) binds itself -> the dotted
    name an absolute import binds the name to (import os as o: o -> os; from os import system: system -> os.system),
    Held for a name every binding of which in the scope is an assignment (the values they give it, a None left out), or
    None for any other binding: functions and classes it defines, assignment, loop and del targets, except handler
    names, match capture names, the targets of assignment expressions written in its comprehensions (Python binds them
    in the scope around the comprehension), relative imports, and, for a function or lambda, its parameters. Where a
    scope both imports a name and binds it otherwise, the import counts; of several imports of a name, relative ones
    included, the last in the source. A name a function or class body declares nonlocal is not in its table, and one it
    declares global maps to GLOBAL (at module level, global changes nothing). received holds the bindings other bodies
    make in this scope (see _received_bindings): its other bindings join the scope's own, and its imports count for the
    names the scope does not import itself, absolutely or relatively, the last in the source among them. The bodies of
    nested functions, classes, lambdas and comprehensions are their own scopes and are not entered. A name another
    body binds here (received) holds nothing the check can name. The table says which names a scope holds and
    answers for the variables of a comprehension; a name read in a scope that places its bindings is answered in the
    order of the text (_Binder._as_built), a name another body binds there too (_Binder._beside)."""
    others, imports, declared_global, declared_nonlocal, held, _placed = _scope_bindings(scope)
    if received is not None:
        imported = {entry[2] for entry in imports}
        others = others | received[0]
        imports = imports + [entry for entry in received[1] if entry[2] not in imported]
    names: _Table = dict.fromkeys(others)
    elsewhere = received_names(received)
    names.update((name, Held(tuple(found))) for name, found in held.items() if name not in elsewhere)
    for _, _, local, target in sorted(imports, key=_in_source):
        names[local] = target
    if not isinstance(scope, ast.Module):
        for name in declared_nonlocal:
            names.pop(name, None)
        names.update(dict.fromkeys(declared_global, GLOBAL))
    return names


def received_names(received: Optional[_Received]) -> Set[str]:
    """The names other bodies bind in a scope (_received_bindings), by import or otherwise"""
    return set() if received is None else received[0] | {entry[2] for entry in received[1]}


# The scopes whose bindings are read in the order of the text for a name read in them (_Binder._as_built): a
# comprehension's own variables are bound before its element, which stands first in the text, so they are read by
# the comprehension's table, without regard to their place
_ORDERED_SCOPES = (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)


def _scope_placed(scope: ast.AST) -> Dict[str, List[Tuple[_Place, str, object]]]:
    """The bindings of each name a scope binds itself, with the place each takes effect at, in the order of the text
    (_scope_bindings): (place, kind, value). A name the scope declares nonlocal is left out (it is read in the
    function it names). The bindings a function or class body makes of a name it declares global are placed too:
    the name is read in the module (_Binder._name), and what the body's own bindings of it give above a place is
    asked where the built-in would answer (_Binder._own; the designer's answer of 2026-12-25). A name another body
    binds in the scope too is placed as any other: the scope's own bindings of it are read in the order of the
    text, and what the other body binds, which has no place in that order, is asked beside them (_Binder._beside;
    the designer's answer of 2026-12-23 to the sixth file, his condition 3: one helper, and no path of its own for
    such a name)"""
    _others, _imports, _declared_global, declared_nonlocal, _held, placed = _scope_bindings(scope)
    # at module level a declaration changes nothing (_scope_names)
    left_out = set() if isinstance(scope, ast.Module) else declared_nonlocal
    found: Dict[str, List[Tuple[_Place, str, object]]] = {}
    for at, name, kind, value in sorted(placed, key=lambda entry: entry[0]):
        if name not in left_out:
            found.setdefault(name, []).append((at, kind, value))
    return found


def _inner(scopes: Tuple[ast.AST, ...], node: ast.AST) -> Tuple[ast.AST, ...]:
    """The scopes a node that opens a scope gives its body: the scopes around it without class bodies (Python leaves
    a class body out of the scopes of the functions, lambdas, classes and comprehensions it holds), then the node"""
    return tuple(scope for scope in scopes if not isinstance(scope, ast.ClassDef)) + (node,)


def _in_scope(tree: ast.AST, kinds) -> Iterator[Tuple[ast.AST, Tuple[ast.AST, ...]]]:
    """Each node of the module that is of one of kinds, with the scopes it can see, innermost last: the module, then
    the functions, lambdas and comprehensions that enclose it, and the class body that holds it directly. Decorators,
    default values and annotations of a function, the decorators, base classes and keywords of a class, and the first
    iterable of a comprehension belong to the scope around it. The tree is walked iteratively."""
    stack: List[Tuple[ast.AST, Tuple[ast.AST, ...]]] = [(tree, (tree,))]
    while stack:
        node, scopes = stack.pop()
        if isinstance(node, kinds):
            yield node, scopes
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            inner = _inner(scopes, node)
            stack.extend((child, inner) for child in node.body)
            stack.extend((child, scopes) for child in (*node.decorator_list, node.args, node.returns,
                                                       *getattr(node, "type_params", ())) if child)
        elif isinstance(node, ast.Lambda):
            stack.append((node.body, _inner(scopes, node)))
            stack.append((node.args, scopes))
        elif isinstance(node, ast.ClassDef):
            inner = _inner(scopes, node)
            stack.extend((child, inner) for child in node.body)
            stack.extend((child, scopes) for child in (*node.decorator_list, *node.bases, *node.keywords,
                                                       *getattr(node, "type_params", ())))
        elif isinstance(node, _COMPREHENSIONS):
            inner = _inner(scopes, node)
            for index, generator in enumerate(node.generators):
                stack.append((generator.iter, scopes if index == 0 else inner))
                stack.extend((child, inner) for child in (generator.target, *generator.ifs))
            stack.extend((child, inner) for child in ((node.key, node.value) if isinstance(node, ast.DictComp)
                                                      else (node.elt,)))
        else:
            stack.extend((child, scopes) for child in ast.iter_child_nodes(node))


def _calls_in_scope(tree: ast.AST) -> Iterator[Tuple[ast.Call, Tuple[ast.AST, ...]]]:
    """Each call in the module with the scopes it can see, innermost last (_in_scope)"""
    return _in_scope(tree, ast.Call)


def _scopes_around(tree: ast.AST) -> Dict[int, Tuple[ast.AST, ...]]:
    """For each scope of the module but the module itself (a function, a lambda, a class body, a comprehension), by
    its id: the scopes of the place where it stands (_in_scope), the last of which holds it in the text. That holder
    may be a class body, which the scopes of a read from inside it leave out (_inner): the walk through the scopes
    that run in place goes this way (_Binder._own)"""
    return {id(node): scopes for node, scopes in _in_scope(tree, (*_FUNCTION_SCOPES, ast.ClassDef, *_COMPREHENSIONS))}


class _Named(NamedTuple):
    """A call or value the check can name: its dotted name, and, for a name bound in no scope (a built-in), the module
    of the module's last star import, whose name it may be (None when there is none)"""
    name: str
    star: Optional[str] = None


class _NotJudged(NamedTuple):
    """The verdict of a call the check does not judge: a yaml.load whose Loader it cannot name (call: its name)"""
    call: str


class _PassedOnVersion(NamedTuple):
    """The verdict of a yaml.load with FullLoader or CFullLoader: no finding, as PyYAML 5.4 and later build them, and a
    note that the PyYAML the project installs is not read (the designer's note on Ruled 11)"""
    call: str
    loader: str


def _constant_text(node: ast.AST) -> Optional[str]:
    """The text of a string constant, or of string constants joined by + (folded, left to right); None otherwise. The
    tree is walked iteratively"""
    parts: List[str] = []
    stack = [node]
    while stack:
        item = stack.pop()
        if isinstance(item, ast.BinOp) and isinstance(item.op, ast.Add):
            stack.extend((item.right, item.left))
        elif isinstance(item, ast.Constant) and isinstance(item.value, str):
            parts.append(item.value)
        else:
            return None
    return "".join(parts)


def _star_module(tree: ast.AST) -> Optional[Tuple[str, _Place]]:
    """The module of the last absolute star import of the module in the source (from os import *: os), which Python
    allows at module level only, and the place it takes effect at (its end); None when there is none"""
    stars = [(_end(node), node.module) for node in ast.walk(tree)
             if isinstance(node, ast.ImportFrom) and not node.level and node.module
             and any(alias.name == "*" for alias in node.names)]
    return (max(stars)[1], max(stars)[0]) if stars else None


def _final(named: _Named) -> _Named:
    """The name of a callee as the table of dangerous calls holds it: without .__call__ (os.system.__call__ is
    os.system), and builtins.eval as eval"""
    name = named.name
    while name.endswith(".__call__"):
        name = name[:-len(".__call__")]
    if name.startswith("builtins.") and name[len("builtins."):] in _BUILTINS:
        name = name[len("builtins."):]
    return named._replace(name=name)


class _State(NamedTuple):
    """What a name holds after some of its bindings in a scope read in the order of the text (_Order): the last binding
    among them of another form than an assignment (BINDING_FORMS) says what the name is from there on (imported: an
    import's target, _UNSET for none or for a binding of any other form, which names nothing), and the assignments
    after it give one call or value (agreed: _UNSET when none stands after it, None when they disagree or one names
    nothing; an assignment of None is left out). Where no assignment stands after it, that binding answers (the lead's
    ruling of 2026-12-23 09:40 on the second look's k10a1b-1; the designer's sentence for the
    assignments). gone: the last of them is a `del`. _SURELY: one that always runs (_DEL), or one that may have run
    after such a one: the scope binds the name no longer. _PERHAPS: one that may or may not have run (_MayDel): the
    bindings before it stand as they were (a value the check can name, or none of the scope's own), and the name is
    perhaps deleted (_perhaps_deleted). Either way the name names nothing in the scope itself (result), as after
    any binding of another form; for a name the scope declares global, what a call through it reaches is asked
    where the built-in would answer (reaches; _Binder._own, _Binder._beside)"""
    imported: object = None
    agreed: object = None
    gone: int = 0

    def held(self) -> Optional["_Named"]:
        """What the bindings give, a `del` left aside"""
        if self.agreed is not _UNSET:
            return self.agreed
        if self.imported is not _UNSET:
            return None if self.imported is None else _Named(self.imported)
        return None

    def result(self) -> Optional["_Named"]:
        """What the name stands for in the scope itself: nothing where a `del` has run or may have run"""
        return None if self.gone else self.held()

    def reaches(self, unbound: "_Named") -> Optional["_Named"]:
        """What a call through the name reaches, where unbound is what it reaches when the name is not bound: what
        the bindings give; and where a `del` may have run after them, that value where the call reaches it either
        way (the value is what the unbound name is: `eval = eval`), else nothing the check can name"""
        held = self.held()
        return held if not self.gone or held == unbound else None


# No binding of the kind yet (_State)
_UNSET = object()
_START = _State(_UNSET, _UNSET)
# What _State.gone says of a `del`: the name is gone for certain; nothing of the scope's own, perhaps deleted
_SURELY, _PERHAPS = 1, 2
_ENDED = _State(_UNSET, _UNSET, _SURELY)
_PERHAPS_GONE = _State(_UNSET, _UNSET, _PERHAPS)


def _perhaps_deleted(held: Optional[_State]) -> _State:
    """What a name holds after a `del` that may or may not have run, where held is what it held before (None: nothing
    of the scope's own): the ONE rule for every such del (_Binder._order) and for the walk outwards through the
    scopes that run in place (_Binder._own), where a scope that holds nothing of its own and may have deleted the
    name meets what a body around it holds. Unbound with unbound is unbound: nothing before it stays nothing,
    perhaps deleted (_PERHAPS_GONE), and what was gone stays as it was. A value with unbound is the value, perhaps
    deleted: it names nothing in the scope itself, and a call through it is reported only where it reaches the same
    call either way (_State.reaches); a binding the check cannot name stays one (_START)"""
    if held is None:
        return _PERHAPS_GONE
    if held.gone:
        return held
    return held._replace(gone=_PERHAPS) if held.held() is not None else _START


class _Order:
    """A scope's bindings in the order of the text (_scope_placed), and what each name holds after each of its bindings
    (states, filled once, in that order, by _Binder._order): a name read at a place is found by a search of the places
    of its bindings (bisect), so the work is linear in the bindings of the scope. first_import holds, for each name
    the scope's own body imports, the place of the first of those imports, worked out once: the designer's step 2
    asks whether the body imports the name above the place that is read (_Binder._beside)"""

    def __init__(self, found: Dict[str, List[Tuple[_Place, str, object]]]) -> None:
        self.places = {name: [entry[0] for entry in entries] for name, entries in found.items()}
        self.states: Dict[str, List[_State]] = {name: [] for name in found}
        self.first_import: Dict[str, _Place] = {}
        for name, entries in found.items():
            imports = [entry[0] for entry in entries if entry[1] == "import"]
            if imports:
                self.first_import[name] = min(imports)


# The scopes a scope around them runs with, where they stand (a class body when its class statement runs, an eager
# comprehension where it is evaluated): a name they do not bind is read in the scope around them at their place. A
# function, a lambda and a generator expression run later: the scopes around them are read as built, at the end of
# their bodies
_EAGER = (ast.ClassDef, ast.ListComp, ast.SetComp, ast.DictComp)


def _eager_place(scope: ast.AST) -> _Place:
    """The place in the scope around it at which an eager scope reads a name it does not bind: a class body at its class
    statement (it runs before the class name is bound); a comprehension at its closing bracket. That is after every
    assignment expression inside it, which binds in the scope around it and so counts among the bindings read (the
    second look's k10a1b-5), and before whatever the statement that holds the comprehension binds: what a statement
    binds takes effect when its value has been made, so it never answers a read inside that statement, and a
    comprehension that ends its statement ends at the very place the statement's own binding stands at (an
    assignment, a loop's iterable, an assignment expression whose value it is, a class statement: the look
    k10a1k-1). A read inside the value of an assignment expression of the comprehension itself keeps its own place
    (_Binder._leaving)"""
    if isinstance(scope, ast.ClassDef):
        return scope.lineno, scope.col_offset
    line, column = _end(scope)
    return line, column - 1


class _Binder:
    """What the expressions of one module name (the one place a Python callee is bound to a call): names(scope) gives a
    scope's table (_scope_names), star the module of the last star import and its place (_star_module), placed(scope)
    the bindings of a scope in the order of the text (_scope_placed; None: every scope read by its table), and
    received(scope) what other bodies bind in a scope under global or nonlocal (_received_bindings). A name is read in
    each scope as that scope is built at the place it is read at (_as_built: up to the read in its own scope, up to an
    eager scope's place, at the end of a scope around a function), from the states _Order works out once per scope;
    where another body binds the name in that scope too, that state is read beside what the body binds (_beside); a
    table entry and what several values agree on are worked out once (memo). Every walk is a loop, or as deep as the
    scopes nest, or (the first argument of getattr) as deep as the parser nests parentheses"""

    def __init__(self, names, star: Optional[Tuple[str, _Place]], placed=None, received=None, around=None) -> None:
        self.names = names
        self.star = star
        self.placed = placed
        # received(scope): the bindings other bodies make in a scope under global or nonlocal (_Received), or None
        self.received = received or (lambda scope: None)
        # around(scope): the scopes of the place where a scope stands, the last of which holds it (_scopes_around)
        self.around = around
        self.memo: Dict[tuple, Optional[_Named]] = {}
        self.orders: Dict[int, _Order] = {}
        # by scope, what other bodies bind each name to there (_elsewhere), worked out once per scope
        self.bodies: Dict[int, Dict[str, list]] = {}
        # by comprehension, the assignment expressions inside it (_bound_inside), worked out once per comprehension
        self.inside: Dict[int, Dict[str, List[Tuple[_Place, _Place]]]] = {}
        # how many assigned values are being read (_order, _beside): while one is, the assignments other bodies make
        # of a name are not judged (_beside)
        self.reading = 0

    def named(self, node: ast.AST, scopes: Tuple[ast.AST, ...]) -> Optional[_Named]:
        """The dotted name an expression names: a name read where it stands and its attributes, a module named by a
        constant (__import__("os"), importlib.import_module("os")) and an attribute named by a constant
        (getattr(builtins, "eval")) and theirs; None for any other expression, a name computed at run time, a value in a
        container, or the result of any other call. A chain of attributes and calls is read in one loop"""
        steps: List[object] = []
        while isinstance(node, (ast.Attribute, ast.Call)):
            steps.append(node.attr if isinstance(node, ast.Attribute) else node)
            node = node.value if isinstance(node, ast.Attribute) else node.func
        if not isinstance(node, ast.Name):
            return None
        value = self._name(node.id, scopes, (node.lineno, node.col_offset))
        for step in reversed(steps):
            if value is None:
                return None
            value = value._replace(name=f"{value.name}.{step}") if isinstance(step, str) else \
                self._call(step, value, scopes)
        return value

    def _star_at(self, place: Optional[_Place]) -> Optional[str]:
        """The module of the star import a name bound in no scope may come from, read at place in the module (None: the
        module as built, at the end of its body): the last star import, where it stands above the place"""
        if self.star is None or (place is not None and self.star[1] > place):
            return None
        return self.star[0]

    def _name(self, head: str, scopes: Tuple[ast.AST, ...], at: Optional[_Place],
              origin: Optional[_Origin] = None) -> Optional[_Named]:
        """The name head, read at the place at of the last of scopes, stands for: in each scope that places its
        bindings (a module, a function, a lambda, a class body), the scope as built at the place it is read at
        (_as_built): up to the read in the scope that holds it, and at the end of its body in a scope around a function
        (the designer's letter 4 (c) of 2026-12-23: one rule at two places), a name another body binds there under
        global or nonlocal by that same state beside what the body binds (_beside); a variable of a comprehension by
        the comprehension's table (_whole); bound in no scope, itself.
        Going out of an eager scope (_EAGER) the place is the eager scope's own; going out of a function, a lambda or a
        generator expression it is the end of the scope around. origin: the scopes and the place the read began at;
        it goes with the read wherever the read comes to the module (through a name declared global, through a
        class body that has not yet bound the name, or past scopes that do not bind it), since the built-in at the
        module anchor asks what ran in place around the read (_beside, _own)"""
        place, origin = at, origin or (scopes, at)
        for index in range(len(scopes) - 1, -1, -1):
            scope = scopes[index]
            table = self.names(scope)
            if self.placed is not None and isinstance(scope, _ORDERED_SCOPES):
                found = self._as_built(head, scopes[:index + 1], place, origin)
                if found is not _UNSET:
                    return found
            if table.get(head) == GLOBAL:
                # a name declared global is read in the module: at the class statement for a class body, which runs
                # there, and as built for a function. Where no body binds it in the module, it is the built-in of
                # that name for the names Python resolves without a binding, and names nothing otherwise
                at_class = place is not None and isinstance(scope, ast.ClassDef) and index == 1
                read_at = (scope.lineno, scope.col_offset) if at_class else None
                if head not in self.names(scopes[0]):
                    return _Named(head, self._star_at(read_at)) if head in _RESOLVED_BY_PYTHON else None
                return self._name(head, scopes[:1], read_at, origin)
            if head in table:
                return self._whole(head, table[head], scopes[:index + 1])
            if index:
                place = self._leaving(scope, head, place) if place is not None and isinstance(scope, _EAGER) else None
        return _Named(head, self._star_at(place))

    def _own(self, head: str, scopes: Tuple[ast.AST, ...], at: Optional[_Place]) -> Optional[_State]:
        """What the bodies that run in place around a read last bound of a name of the module, under global, above
        the read (the designer's answer of 2026-12-25, his letter (b): "Where the calling body itself binds the name
        above the call, that binding answers"). scopes and at are those the read began at. The walk goes outwards
        from the scope that holds the read and asks every scope that runs in place: the ONE place of this
        clause. A scope that declares the name global and binds it above the place answers by the state of its own
        bindings there, read by the one helper (_order), so by the value an assignment gives. A class body and a
        list, set or dict comprehension run where they stand (_EAGER): past them the walk goes on in the scope
        that holds them in the text (around: a class body too, though a read from inside does not see its names),
        at the place where they stand. A function, a lambda and a generator expression run when they are called:
        there the walk ends, and what lies around them is another body, for which the built-in answers
        independently of what it does. None where no such scope bound the name above the read: the road goes on
        as before the clause. None also where what was bound is gone for certain (_State.gone, _SURELY). A scope
        that holds nothing of its own and may have deleted the name (_PERHAPS, no value) answers nothing itself:
        the walk goes on, and what a body around it holds meets that del by the one rule (_perhaps_deleted): a
        value is that value, perhaps deleted, and nothing stays nothing. A value that is perhaps deleted is
        returned as such: what a call through it reaches is said where the built-in is known (_State.reaches,
        _beside). A binding under a condition stands above the read in the text and answers whether or not its
        branch ran: a stated limit (CONFIG.md)"""
        place, perhaps = at, False
        while self.placed is not None and place is not None and len(scopes) > 1:
            scope = scopes[-1]
            if self.names(scope).get(head) == GLOBAL:
                order = self._order(scopes)
                count = bisect_right(order.places.get(head, ()), place)
                if count:
                    states = order.states.get(head, ())
                    state = states[count - 1] if count <= len(states) else _State(_UNSET, None)  # not worked out
                    if perhaps:
                        state = _perhaps_deleted(state)
                    if state.gone == _SURELY:
                        return None
                    if state.gone != _PERHAPS or state.held() is not None:
                        return state
                    perhaps = True
            if self.around is None or not isinstance(scope, _EAGER):
                return None
            place, scopes = self._leaving(scope, head, place), self.around(scope)
        return None

    def _leaving(self, scope: ast.AST, head: str, place: _Place) -> _Place:
        """The place in the scope around it at which a read of head that stands at place inside an eager scope is
        read on outwards (_name, _own): the eager scope's own place (_eager_place). One read keeps the place it
        stands at: a read inside the value of an assignment expression of a comprehension that binds head itself.
        What a statement binds takes effect when its value has been made, and so does what an assignment expression
        binds: it does not answer a read inside its own value, which Python reads on the first pass before the
        expression has bound anything (the designer's answer E3 (c) of 2026-12-25, row 22). At the closing bracket
        that binding would count; at the read's own place it does not, and every binding above it does. That is
        the same reading with the one binding left out only where no other assignment expression of the name ends
        below the read in the comprehension: one that does may have run before the read (a condition runs before
        the element), so there the read leaves at the closing bracket as any other, and all of them count. An
        assignment expression that ends above the read in the text counts as any binding above a read does, also
        where it runs after the read (one in the element, for a read in the condition): the order of the text is
        the reader's order, and CONFIG.md states that case"""
        if not isinstance(scope, ast.ClassDef):
            below = [start for start, end in self._bound_inside(scope).get(head, ()) if end > place]
            if len(below) == 1 and below[0] <= place:
                return place
        return _eager_place(scope)

    def _bound_inside(self, comprehension: ast.AST) -> Dict[str, List[Tuple[_Place, _Place]]]:
        """The assignment expressions inside a comprehension, by the name each binds in the scope around it: (where
        its value begins, where it ends), those of the comprehensions inside it too, none of a function, a lambda
        or a class inside it. Worked out once per comprehension (inside)"""
        found = self.inside.get(id(comprehension))
        if found is None:
            found = self.inside[id(comprehension)] = {}
            stack = list(ast.iter_child_nodes(comprehension))
            while stack:
                node = stack.pop()
                if isinstance(node, ast.NamedExpr) and isinstance(node.target, ast.Name):
                    found.setdefault(node.target.id, []).append(
                        ((node.value.lineno, node.value.col_offset), _end(node)))
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                    stack.extend(ast.iter_child_nodes(node))
        return found

    def _as_built(self, head: str, scopes: Tuple[ast.AST, ...], place: Optional[_Place],
                  origin: Optional[_Origin] = None) -> object:
        """The one helper of both places: what head stands for in the last of scopes as built at place, in the order of
        the text (None: at the end of its body, for a read from a function around which the scope stands, which runs
        after the scope was built): _State.result of its bindings up to there; _UNSET when that scope binds no such
        name and no other body binds it there (it is read on outwards). Where another body binds the name in that
        scope under global or nonlocal, the same state is read beside what that body binds (_beside), at either place,
        and that reading answers for the name whether or not a binding of the scope's own body stands above the place.
        No binding up to the place, for a name no other body binds: in a function a local not yet bound (no scope
        around it is read, as Python reads it), at module level the name itself (the built-in of that name, or a name
        of the last star import above the place), in a class body the module's (at the class statement where the
        module holds it). At the end of a body, a `del` last leaves the name with no value (no finding), and a bare
        annotation last changes nothing (in a function the name is local and keeps the value of the assignments
        before it). A name the scope declares global is not read here but in the module (_UNSET; _name). origin:
        where the read began (_name), for the read of the module (_beside)"""
        scope = scopes[-1]
        if self.names(scope).get(head) == GLOBAL:
            return _UNSET
        order = self._order(scopes)
        elsewhere = self._elsewhere(scope, head)
        places = order.places.get(head, ())
        if not places and elsewhere is None:
            return _UNSET
        count = len(places) if place is None else bisect_right(places, place)
        states = order.states.get(head, ())
        if count > len(states):
            return None  # a state not yet worked out names nothing (_order)
        state = states[count - 1] if count else None
        if elsewhere is not None:
            return self._beside(head, scope, state, order, place, elsewhere, origin)
        if state is None:
            if isinstance(scope, ast.Module):
                return _Named(head, self._star_at(place))
            if isinstance(scope, ast.ClassDef):
                return self._name(head, scopes[:1], (scope.lineno, scope.col_offset) if len(scopes) == 2 else None,
                                  origin)
            return None
        return state.result()

    def _elsewhere(self, scope: ast.AST, head: str) -> Optional[list]:
        """What other bodies bind head to in scope under global or nonlocal (_received_bindings), None where none
        does: [the last of their imports of it in the source as (its dotted name,), None where they import it nowhere;
        what their other bindings of it give, each as (a value, the scopes of the body it is read in), an assignment
        of None left out]. Worked out once per scope"""
        found = self.bodies.get(id(scope))
        if found is None:
            found = self.bodies[id(scope)] = {}
            received = self.received(scope)
            if received is not None:
                for name in received[0]:
                    # The designer's letter 11 of 2026-12-24, (a), which widens the assignments of his step 3 to
                    # any other binding: one another body makes in another form than an import or an assignment (a
                    # def, a class, a loop target, a with or except name, a match capture, a del) is a binding of
                    # the scope whose value the reader does not follow
                    found[name] = [None, [(value if kind == "assign" else _UNFOLLOWED, body)
                                          for kind, value, body in received[2].get(name, ()) if kind != "none"]]
                for entry in sorted(received[1], key=_in_source):
                    found.setdefault(entry[2], [None, []])[0] = (entry[3],)
        return found.get(head)

    def _beside(self, head: str, scope: ast.AST, state: Optional[_State], order: _Order, place: Optional[_Place],
                elsewhere: list, origin: Optional[_Origin] = None) -> Optional[_Named]:
        """What a name another body binds in scope under global or nonlocal stands for, where the scope's own bindings
        of it, in the order of the text (order), give state at the place read (None: no binding of its own body stands
        above that place): the designer's three steps, in order (his answer of 2026-12-23 to the sixth file, as he
        read it on thirteen rows on 2026-12-24). 1. A state that is an import answers: the scope's own import keeps
        its precedence over what another body assigns. 2. Else, where the scope's own body imports the name nowhere
        above the place (order.first_import; the step is read at the anchor, as steps 1 and 3 are) and another body
        imports it, the last of those imports answers, whether or not that body ran and whatever an import of the
        scope's own body below the place binds the name to. 3. Else the state answers: a value its assignments give
        stands when every binding other bodies make of the name that is no import gives that value too (a None left
        out; a binding of another form gives none, _elsewhere), and any other state names nothing. Where no binding of
        the scope's own body stands above the place: in the module the built-in answers for a name Python resolves
        without a binding (_RESOLVED_BY_PYTHON) and any other name names nothing, whether or not the module binds the
        name below the place and whatever other bodies assign (a star import is no binding of a name: a name that
        is none of these is not looked for in it here); in a function the name is a local not yet bound and names
        nothing. That built-in answers independently of what ANOTHER body does: where a body that runs in place
        around the read (origin: where the read began) declares the name global and binds it above the read, that
        binding answers in its stead (_own; the designer's answer of 2026-12-25, his letter (b), which narrows the
        built-in alone: the steps above are read as before, and the binding of the calling body is not asked there)"""
        imported, givings = elsewhere
        if state is not None and state.gone:
            state = _START  # in the scope itself a name that is gone, or perhaps gone, names nothing (_State.result)
        if state is not None and state.agreed is _UNSET and state.imported is not _UNSET:
            return state.result()
        first = order.first_import.get(head)
        if imported is not None and (first is None or (place is not None and first > place)):
            return None if imported[0] is None else _Named(imported[0])
        if state is None:
            if isinstance(scope, ast.Module) and head in _RESOLVED_BY_PYTHON:
                unbound = _Named(head, self._star_at(place))
                own = self._own(head, *origin) if origin else None
                return unbound if own is None else own.reaches(unbound)
            return None
        if not isinstance(state.agreed, _Named):
            return None
        if not givings:
            return state.agreed
        if self.reading:
            # a stated limit (CONFIG.md): what other bodies assign is judged where the name is read at a call, not
            # while the value of an assignment is being read (a scope may not yet be worked out to its end there, and
            # names that refer to one another through other bodies would be followed without a bound)
            return None
        self.reading += 1  # what another body assigns is the value of an assignment too, read under the same limit
        given = self._every((id(scope), head, "elsewhere"), givings)
        self.reading -= 1
        return state.agreed if given == state.agreed else None

    def _order(self, scopes: Tuple[ast.AST, ...]) -> _Order:
        """The bindings of the last of scopes in the order of the text, with what each name holds after each of them,
        worked out once in that order (each assigned value read at its own place, where every binding above it is
        already worked out; a read of a state not yet worked out names nothing, _as_built)"""
        scope = scopes[-1]
        if id(scope) in self.orders:
            return self.orders[id(scope)]
        found = self.placed(scope)
        order = self.orders[id(scope)] = _Order(found)
        every = sorted(((entry[0], name, entry[1], entry[2]) for name, entries in found.items() for entry in entries),
                       key=lambda entry: entry[0])
        for _, name, kind, value in every:
            states = order.states[name]
            # what a binding builds on: a name that is gone, or perhaps gone, is bound anew
            state = states[-1] if states and not states[-1].gone else _START
            if kind == "import":
                state = _State(value, _UNSET)
            elif kind == "other" and isinstance(value, _MayDel):
                before = bisect_left(order.places[name], value.since)
                state = _perhaps_deleted(states[before - 1] if before else None)
            elif kind == "other":
                state = _ENDED if value is _DEL else _START
            elif kind == "assign" and state.agreed is not None:
                self.reading += 1
                given = self.named(value, scopes)
                self.reading -= 1
                state = _State(state.imported, given if state.agreed in (_UNSET, given) else None)
            states.append(state)
        return order

    def _whole(self, head: str, target, scopes: Tuple[ast.AST, ...]) -> Optional[_Named]:
        """What a name stands for in the last of scopes read by its table (_scope_names): an import's dotted name; for
        Held, the one call or value every assignment of it there names (_every); None for any other binding"""
        if not isinstance(target, Held):
            return None if target is None else _Named(target)
        return self._every((id(scopes[-1]), head), [(value, scopes) for value in target.values])

    def _every(self, key: tuple, givings: Iterable[Tuple[ast.AST, Tuple[ast.AST, ...]]]) -> Optional[_Named]:
        """The one call or value every one of givings names, each (a value, the scopes it is read in) read at its own
        place; None when they name more than one, or one names nothing (the designer's sentence: a
        call through a name is reported when every assignment the reader sees gives the value). Worked out once per
        key (memo); a name met again in its own value names nothing"""
        if key in self.memo:
            return self.memo[key]
        self.memo[key] = None  # while it is worked out
        agreed: object = _UNSET
        for value, scopes in givings:
            given = self.named(value, scopes)
            if given is None or agreed not in (_UNSET, given):
                agreed = None
                break
            agreed = given
        self.memo[key] = None if agreed is _UNSET else agreed
        return self.memo[key]

    def _call(self, call: ast.Call, callee: "_Named", scopes: Tuple[ast.AST, ...]) -> Optional[_Named]:
        """The module or attribute a call of callee gives when its arguments name it by a constant: __import__ (the top
        package of the name), importlib.import_module (an absolute name) and getattr with two arguments; None
        otherwise"""
        if call.keywords:
            return None
        if callee.name in _IMPORT_BY_NAME + _IMPORT_MODULE and len(call.args) == 1:
            text = _constant_text(call.args[0])
            if not text or text.startswith("."):
                return None
            return _Named(text.split(".", 1)[0] if callee.name in _IMPORT_BY_NAME else text)
        if callee.name in _GETATTR and len(call.args) == 2:
            attribute = _constant_text(call.args[1])
            base = self.named(call.args[0], scopes) if attribute and attribute.isidentifier() else None
            return None if base is None else base._replace(name=f"{base.name}.{attribute}")
        return None

    def callee(self, func: ast.AST, scopes: Tuple[ast.AST, ...]) -> Optional[_Named]:
        """The call a callee is bound to (_final), None when the check cannot name it"""
        named = self.named(func, scopes)
        return None if named is None else _final(named)

    def loader(self, node: ast.AST, scopes: Tuple[ast.AST, ...]) -> Optional[str]:
        """The Loader of PyYAML a yaml.load argument names (_YAML_UNSAFE_LOADERS, _YAML_SAFE_LOADERS), through a star
        import too; None for any other value"""
        named = self.named(node, scopes)
        if named is None:
            return None
        known = _YAML_UNSAFE_LOADERS | _YAML_SAFE_LOADERS
        if named.name in known:
            return named.name
        candidate = f"{named.star}.{named.name}" if named.star else None
        return candidate if candidate in known else None


def _canonical(func: ast.AST, scopes: Tuple[ast.AST, ...], names) -> Optional[str]:
    """The dotted name a call refers to, its head looked up from the innermost scope outwards (names(scope) gives a
    scope's table, see _scope_names; a name declared global is looked up in the module, scopes[0], only: when the
    module does not bind it, it is the built-in of that name, never a binding of the functions around the scope);
    a name every assignment of which in its scope gives one call or value names that one (e = eval: eval); None when
    the head is bound in a scope otherwise, is declared global and is neither bound in the module nor a built-in, or the
    callee names nothing the check can name (_Binder.named). A star import is not read here (_Binder.callee), and every
    scope is read whole, not in the order of the text: no longer read here (_PythonCalls._python_calls asks the binder
    with the order), left in place for one join and removed with the other replaced names by K10's Line E"""
    named = _Binder(names, None).callee(func, scopes)
    return None if named is None else named.name


Verdict = Union[None, Tuple[str, str], _NotJudged, _PassedOnVersion]


def _python_dangerous(call: ast.Call, name: str, loader=lambda node: None) -> Verdict:
    """(pattern name, suggestion) when the call is one of the built-in dangerous calls; _NotJudged for a yaml.load
    whose Loader the check cannot name (loader(node) names a Loader of PyYAML, see _Binder.loader); _PassedOnVersion
    for a load with the full loader, however it is written; None otherwise"""
    if name in _PYTHON_CALLS:
        return name, _PYTHON_CALLS[name]
    if name.startswith("subprocess.") and any(
            kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True
            for kw in call.keywords):
        return f"{name} with shell=True", _SHELL_SUGGESTION
    if name in _YAML_UNSAFE_LOADS:
        return name, _YAML_SUGGESTION
    if name in _YAML_LOADS or name in _YAML_LOADS_WITH:
        return _yaml_load(call, name, loader)
    return None


def _yaml_load(call: ast.Call, name: str, loader) -> Verdict:
    """The verdict of a yaml load by the Loader it loads with, which is read here and nowhere else: the Loader a call
    loads with by its own name (_YAML_LOADS_WITH: yaml.full_load and yaml.full_load_all load with FullLoader), else,
    for yaml.load and yaml.load_all, the keyword, else the second positional argument. None given, reported; one
    PyYAML builds arbitrary objects with, reported; a full loader, passed with a note (_PassedOnVersion); one it
    builds none with, none; any other (a value the check cannot name, **options, *arguments), not judged"""
    named = _YAML_LOADS_WITH.get(name)
    if named is None:
        given = next((kw.value for kw in call.keywords if kw.arg == "Loader"), None)
        if given is None and len(call.args) >= 2:
            given = call.args[1]
        if given is None:
            if any(kw.arg is None for kw in call.keywords):
                return _NotJudged(name)
            return f"{name} without Loader", _YAML_SUGGESTION
        named = None if isinstance(given, ast.Starred) else loader(given)
    if named in _YAML_UNSAFE_LOADERS:
        return f"{name} with an unsafe Loader", _YAML_SUGGESTION
    if named in _YAML_FULL_LOADERS:
        return _PassedOnVersion(name, named.rsplit(".", 1)[1])
    if named in _YAML_SAFE_LOADERS:
        return None
    return _NotJudged(name)


class _PythonCalls:
    """The dangerous Python calls of ForbiddenPatternChecker (split out of the class body)"""

    def _python_calls(self, tree: ast.AST, file_path: str) -> Iterable[Tuple[int, Tuple[int, int], Violation]]:
        """Each call the binder names (_Binder.callee) judged by _python_dangerous, first by its name and, for a name
        bound in no scope, as a name of the module's last star import; a finding names the bound call at the line of
        the call, and a call not judged is said in the result (_say_not_judged)"""
        tables: Dict[int, _Table] = {}
        orders: Dict[int, Dict] = {}
        received = _received_bindings(tree)

        def names(scope: ast.AST) -> _Table:
            if id(scope) not in tables:
                tables[id(scope)] = _scope_names(scope, received.get(id(scope)))
            return tables[id(scope)]

        def placed(scope: ast.AST) -> Dict:
            if id(scope) not in orders:
                orders[id(scope)] = _scope_placed(scope)
            return orders[id(scope)]

        around: Dict[int, Tuple[ast.AST, ...]] = {}

        def holder(scope: ast.AST) -> Tuple[ast.AST, ...]:
            if not around:
                around.update(_scopes_around(tree))
            return around[id(scope)]

        binder = _Binder(names, _star_module(tree), placed, lambda scope: received.get(id(scope)), holder)
        for node, scopes in _calls_in_scope(tree):
            named = binder.callee(node.func, scopes)
            if named is None:
                continue
            loader = lambda value, scopes=scopes: binder.loader(value, scopes)  # noqa: E731
            hit = _python_dangerous(node, named.name, loader)
            if hit is None and named.star:
                hit = _python_dangerous(node, f"{named.star}.{named.name}", loader)
            if isinstance(hit, _NotJudged):
                self._say_not_judged(hit.call, node.lineno, file_path)
            elif isinstance(hit, _PassedOnVersion):
                self._say_passed_on_version(hit, node.lineno, file_path)
            elif hit is not None:
                yield node.lineno, (0, node.col_offset), self._violation(hit[0], node.lineno, file_path, hit[1])

    def _say_passed_on_version(self, hit: "_PassedOnVersion", line: int, file_path: str) -> None:
        """Name in the result of the check in hand a load at line with a full loader of PyYAML (yaml.load or
        yaml.load_all with FullLoader or CFullLoader, yaml.full_load, yaml.full_load_all), which passes as PyYAML 5.4
        and later build it: the record of a step of the check that did not run (the PyYAML the project installs is
        not read; the designer's note on Ruled 11), said by the checker (_say_step_not_run), which leaves it out
        where ignore_names names the call"""
        self._say_step_not_run(
            YAML_FULL_LOADER, hit.call, line, file_path,
            f"the Loader of {hit.call} at line {line} is {hit.loader}, passed as PyYAML 5.4 and later build "
            f"it; the PyYAML the project installs is not read, and before 5.4 it built instances")

    def _say_not_judged(self, call: str, line: int, file_path: str) -> None:
        """Name in the result of the check in hand a yaml.load at line whose Loader the check cannot name: no finding,
        and the record of a step of the check that did not run (the lead's addendum of 2026-12-22, point 3), said by
        the checker (_say_step_not_run), which leaves it out where ignore_names names the call"""
        self._say_step_not_run(
            YAML_NOT_NAMED, call, line, file_path,
            f"the Loader of {call} at line {line} is not one the check can name, so the call is not judged")

    def _found_python(self, code: str, language: str, file_path: str, project_map: Optional[Dict], customs: list,
                      tree=None) -> Tuple[List[tuple], List[str]]:
        """check for Python: the dangerous calls (when they are switched on) and the masked lines the custom patterns
        read"""
        found: List[tuple] = []
        if self.dangerous_calls:
            if tree is None:
                tree = parse_python(code, file_path)[0]
            if tree is not None:
                found.extend(self._python_calls(tree, file_path))
        lines = mask_python(code, file_path) if customs else []
        return found, lines
