"""The walkers of the package and every function that reaches one, derived from the code (the lead's ruling 1 of brief
w76 at line R-E, option (C)): which functions can refuse a text as too heavy to walk, and which hand a text of their own
to one of them. tests/test_heavy_neighbour.py reads it; nothing in it is a list of walkers.

A ROOT is a function that builds a weight of budgets (a call of NameWeight or QualifiedWeight outside budgets.py): its
walk can raise NameTooHeavy. A function joins the closure when it hands a text it holds as a parameter (or a value made
from one, never from a read of a file) to a function of the closure, at the place where that function takes its text:
from then on it is a walker of that parameter. A READ is a call of a function that reads a file: the reader of
repository files, `open`, `.read_text`, `.read_bytes`, and by closure every function of the package that calls one.

A call of a walker whose text is made from a read (directly, through a local, through a parameter re-bound to one) is a
text of a file the function itself read, which is not the code handed to it: a reader of another file's symbols, which
must ask through the one place (budgets.symbols_of_another_file). The scan of a file reads the file in hand; its own
verdict of a refusal is the scan entry's (SCAN_OWN_VERDICT, where PARSE_ERRORS are caught and recorded as parse_error).

Calls are resolved by name: a function or class of the module or imported into it (re-exports followed), a method
through `self.` (any method of that name in the package, since the mixins of one class lie in several modules), and a
function of an imported module (`module.function`). A call through any other object is not followed: that is what
this guard cannot see, and why a test walks every reader of another file with a heavy neighbour besides it."""
import ast
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

WEIGHTS = ("NameWeight", "QualifiedWeight")
FILE_READS = ("read_repository_file", "open")
METHOD_READS = ("read_text", "read_bytes")
ONE_PLACE = "symbols_of_another_file"
# The one reading of the file in hand by a reader of symbols (checkers/coverage_languages._code_in_hand(root, rel,
# code)): not a read of another file when its rel is a parameter of the function around it that is never re-bound (the
# file the check was asked about, handed in by the caller)
IN_HAND = "_code_in_hand"
# Where the scan records the verdict of the file in hand (scanner._parse_file reads it, scan_data.parse_data records a
# refusal of its walk as parse_error): the file in hand's own reading, not another file's
SCAN_OWN_VERDICT = "parse_data"
READ = "a read"

Key = Tuple[str, str]  # (module, qualified name in it)


class _Function:
    __slots__ = ("key", "node", "params", "module")

    def __init__(self, key: Key, node, module: str):
        self.key, self.node, self.module = key, node, module
        arguments = node.args
        names = [a.arg for a in arguments.posonlyargs + arguments.args]
        if names and names[0] in ("self", "cls") and "." in key[1]:
            names = names[1:]
        self.params = names + [a.arg for a in arguments.kwonlyargs]


class Package:
    """The modules of the package below root (its directory), parsed once"""

    def __init__(self, root: Path, name: str = "headrace"):
        self.root, self.name = root, name
        self.trees: Dict[str, ast.Module] = {}
        for path in sorted(root.rglob("*.py")):
            parts = path.relative_to(root).with_suffix("").parts
            module = ".".join((name,) + (parts[:-1] if parts[-1] == "__init__" else parts))
            self.trees[module] = ast.parse(path.read_text(encoding="utf-8"))
        self.functions: Dict[Key, _Function] = {}
        self.classes: Dict[Key, ast.ClassDef] = {}
        self.methods: Dict[str, List[Key]] = {}
        for module, tree in self.trees.items():
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    self.functions[(module, node.name)] = _Function((module, node.name), node, module)
                elif isinstance(node, ast.ClassDef):
                    self.classes[(module, node.name)] = node
                    for item in node.body:
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            key = (module, f"{node.name}.{item.name}")
                            self.functions[key] = _Function(key, item, module)
                            self.methods.setdefault(item.name, []).append(key)
        self._imports = {module: self._imported(module, tree) for module, tree in self.trees.items()}
        # {(module, name): the functions} of each module-level mapping whose values are functions of the package (a
        # table of hooks: _PRE_PARSE = {"cpp": _cpp_pre_parse}), so that a call of one of its items is followed
        self.tables: Dict[Key, List[Key]] = {}
        for module, tree in self.trees.items():
            for node in tree.body:
                targets = node.targets if isinstance(node, ast.Assign) else [node.target] \
                    if isinstance(node, ast.AnnAssign) and node.value is not None else []
                if len(targets) == 1 and isinstance(targets[0], ast.Name) and isinstance(node.value, ast.Dict):
                    found = [self.resolve(module, value.id) for value in node.value.values if isinstance(value, ast.Name)]
                    if found and all(key in self.functions for key in found):
                        self.tables[(module, targets[0].id)] = found

    def _absolute(self, module: str, level: int, target: Optional[str]) -> str:
        if not level:
            return target or ""
        package = module.split(".")
        is_package = (self.root / Path(*package[1:]) / "__init__.py").exists() if len(package) > 1 else True
        base = package if is_package else package[:-1]
        base = base[:len(base) - (level - 1)] if level > 1 else base
        return ".".join(base + ([target] if target else []))

    def _imported(self, module: str, tree: ast.Module) -> Dict[str, Tuple[str, Optional[str]]]:
        """{local name: (module, name in it or None for the module itself)} of every import of the module, at any
        depth (an import inside a function binds the same name)"""
        found: Dict[str, Tuple[str, Optional[str]]] = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                source = self._absolute(module, node.level, node.module)
                for alias in node.names:
                    if f"{source}.{alias.name}" in self.trees:
                        found[alias.asname or alias.name] = (f"{source}.{alias.name}", None)
                    else:
                        found[alias.asname or alias.name] = (source, alias.name)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.asname:
                        found[alias.asname] = (alias.name, None)
        return found

    def resolve(self, module: str, name: str, depth: int = 0) -> Optional[Key]:
        """The function (or class's __init__, or class) a name of the module stands for, re-exports followed"""
        if depth > 20:
            return None
        if (module, name) in self.functions:
            return (module, name)
        if (module, name) in self.classes:
            return self._constructor(module, name, depth)
        imported = self._imports.get(module, {}).get(name)
        if imported is not None and imported[1] is not None and imported[0] in self.trees:
            return self.resolve(imported[0], imported[1], depth + 1)
        return None

    def _constructor(self, module: str, name: str, depth: int) -> Optional[Key]:
        """The __init__ a class's call runs: its own, or the first one among its bases (resolved by name)"""
        if (module, f"{name}.__init__") in self.functions:
            return (module, f"{name}.__init__")
        for base in self.classes[(module, name)].bases:
            if isinstance(base, ast.Name):
                found = self.resolve(module, base.id, depth + 1)
                if found is not None and found[1].endswith(".__init__"):
                    return found
        return None

    def module_named(self, module: str, name: str) -> Optional[str]:
        imported = self._imports.get(module, {}).get(name)
        return imported[0] if imported is not None and imported[1] is None and imported[0] in self.trees else None

    def _table(self, function: _Function, expression) -> List[Key]:
        """The functions of a table of hooks an expression takes an item of (TABLE[key], TABLE.get(key))"""
        if isinstance(expression, ast.Subscript):
            expression = expression.value
        elif isinstance(expression, ast.Call) and isinstance(expression.func, ast.Attribute) \
                and expression.func.attr == "get":
            expression = expression.func.value
        else:
            return []
        if isinstance(expression, ast.Name):
            key = self._table_key(function.module, expression.id)
            return list(self.tables.get(key, ())) if key is not None else []
        return []

    def _table_key(self, module: str, name: str) -> Optional[Key]:
        if (module, name) in self.tables:
            return (module, name)
        imported = self._imports.get(module, {}).get(name)
        return (imported[0], imported[1]) if imported is not None and imported[1] is not None else None

    def callees(self, function: _Function, call: ast.Call) -> List[Key]:
        """The functions of the package a call may reach (an item of a table of hooks included, called directly or
        through a local it was taken into)"""
        func = call.func
        table = self._table(function, func)
        if table:
            return table
        if isinstance(func, ast.Name):
            found = self.resolve(function.module, func.id)
            if found is not None:
                return [found]
            return [key for value in assigned_values(function, func.id) for key in self._table(function, value)]
        if isinstance(func, ast.Attribute):
            if isinstance(func.value, ast.Name) and func.value.id in ("self", "cls"):
                return list(self.methods.get(func.attr, ()))
            if isinstance(func.value, ast.Name):
                module = self.module_named(function.module, func.value.id)
                if module is not None:
                    found = self.resolve(module, func.attr)
                    return [found] if found is not None else []
        return []

    def name_of(self, function: _Function, call: ast.Call) -> str:
        func = call.func
        return func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""


def _calls(node) -> Iterable[ast.Call]:
    """The calls of a function's own body (not of the functions and lambdas defined in it, which are walked as their own
    scopes only where they are module members)"""
    stack = list(ast.iter_child_nodes(node))
    while stack:
        child = stack.pop()
        if isinstance(child, ast.Call):
            yield child
        stack.extend(ast.iter_child_nodes(child))


class Closure:
    """The walkers (key -> the place of the text among its parameters) and the readers of files of a package"""

    def __init__(self, package: Package):
        self.package = package
        self.readers = self._readers()
        self.walkers: Dict[Key, int] = {}
        for key, function in package.functions.items():
            if function.module.endswith(".budgets"):
                continue
            if any(package.name_of(function, call) in WEIGHTS and isinstance(call.func, ast.Name)
                   for call in _calls(function.node)):
                self.walkers[key] = 0
        changed = True
        while changed:
            changed = False
            for key, function in package.functions.items():
                if key in self.walkers or function.module.endswith(".budgets"):
                    continue
                for call, callee, text in self._walker_calls(function):
                    sources = self.sources(function, text)
                    params = [p for p in sources if p in function.params]
                    if params and READ not in sources:
                        self.walkers[key] = function.params.index(params[0])
                        changed = True
                        break

    def _readers(self) -> Set[Key]:
        package = self.package
        readers: Set[Key] = set()
        changed = True
        while changed:
            changed = False
            for key, function in package.functions.items():
                if key in readers:
                    continue
                for call in _calls(function.node):
                    if self.is_read(function, call, readers):
                        readers.add(key)
                        changed = True
                        break
        return readers

    def is_read(self, function, call: ast.Call, readers: Set[Key]) -> bool:
        name = self.package.name_of(function, call)
        if isinstance(call.func, ast.Name) and name in FILE_READS:
            return True
        if isinstance(call.func, ast.Attribute) and name in METHOD_READS:
            return True
        return any(callee in readers for callee in self.package.callees(function, call))

    def _walker_calls(self, function: _Function):
        """(call, the walker it reaches, the expression of the text handed to it) of every call of a walker"""
        for call in _calls(function.node):
            for callee in self.package.callees(function, call):
                if callee in self.walkers:
                    text = self._argument(call, self.walkers[callee], self.package.functions[callee])
                    if text is not None:
                        yield call, callee, text
                    break

    @staticmethod
    def _argument(call: ast.Call, place: int, callee: _Function):
        if place < len(call.args) and not any(isinstance(a, ast.Starred) for a in call.args[:place + 1]):
            return call.args[place]
        name = callee.params[place] if place < len(callee.params) else None
        for keyword in call.keywords:
            if keyword.arg == name:
                return keyword.value
        return None

    def sources(self, function: _Function, expression, seen: Optional[Set[str]] = None) -> Set[str]:
        """Where a value of the function comes from: the names of its parameters it is made from, and READ when a read
        of a file is among what makes it (a local or a parameter followed through every assignment to it)"""
        seen = set() if seen is None else seen
        found: Set[str] = set()
        for node in ast.walk(expression):
            if isinstance(node, ast.Call) and self.package.name_of(function, node) == IN_HAND:
                if not self._in_hand(function, node):
                    found.add(READ)
            elif isinstance(node, ast.Call) and self.is_read(function, node, self.readers):
                found.add(READ)
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id not in seen:
                seen.add(node.id)
                values = list(self._assigned(function, node.id))
                if node.id in function.params:
                    found.add(node.id)
                for value in values:
                    found |= self.sources(function, value, seen)
        return found

    def _in_hand(self, function: _Function, call: ast.Call) -> bool:
        """Whether a reading of the file in hand reads the file the function was asked about: its rel (the second
        argument) a parameter of the function never re-bound in it"""
        rel = call.args[1] if len(call.args) > 1 else next((k.value for k in call.keywords if k.arg == "rel"), None)
        return isinstance(rel, ast.Name) and rel.id in function.params and not list(self._assigned(function, rel.id))

    @staticmethod
    def _assigned(function: "_Function", name: str):
        return assigned_values(function, name)


    def strays(self) -> List[str]:
        """'<module>:<line>: why' of every call of a walker whose text is made from a read of a file outside the one
        place and the scan's own verdict, and of every walker taken as a value but by the one place (the analysis
        cannot follow a walker handed on as a value)"""
        found = []
        for key, function in self.package.functions.items():
            if key[1].split(".")[-1] in (ONE_PLACE, SCAN_OWN_VERDICT):
                continue
            for call, callee, text in self._walker_calls(function):
                if READ in self.sources(function, text):
                    found.append(f"{function.module}:{call.lineno}: {callee[1]}() of a text read in {key[1]}")
            found += [f"{function.module}:{line}: {why}" for line, why in self._value_uses(function)]
        for module, tree in self.package.trees.items():
            found += [f"{module}:{line}: {why}" for line, why in self._module_value_uses(module, tree)]
        return sorted(set(found))

    def _module_value_uses(self, module: str, tree: ast.Module):
        """A walker taken as a value in a module's own statements (outside its functions and classes)"""
        for statement in tree.body:
            if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom)):
                continue
            targets = getattr(statement, "targets", None) or [getattr(statement, "target", None)]
            if len(targets) == 1 and isinstance(targets[0], ast.Name) and (module, targets[0].id) in self.package.tables:
                continue  # a table of hooks: its items are followed where they are called
            parents = {child: node for node in ast.walk(statement) for child in ast.iter_child_nodes(node)}
            for node in ast.walk(statement):
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                    walker = self.package.resolve(module, node.id)
                    parent = parents.get(node)
                    if walker in self.walkers and not walker[1].endswith(".__init__") and not (
                            isinstance(parent, ast.Call) and parent.func is node) and not isinstance(parent, ast.Attribute):
                        yield node.lineno, f"{node.id} used as a value"

    def _value_uses(self, function: _Function):
        parents = {child: node for node in ast.walk(function.node) for child in ast.iter_child_nodes(node)}
        for node in ast.walk(function.node):
            if not (isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)):
                continue
            walker = self.package.resolve(function.module, node.id)
            if walker not in self.walkers or walker[1].endswith(".__init__") or node.id in function.params:
                continue  # a class is taken as a type (annotations, isinstance); its call is followed as its __init__
            parent = parents.get(node)
            if isinstance(parent, ast.Attribute):
                continue  # an attribute of the walker (cache_clear of a memoized one), not the walker handed on
            if isinstance(parent, ast.Call) and (parent.func is node or (
                    getattr(parent.func, "id", getattr(parent.func, "attr", "")) == ONE_PLACE
                    and parent.args and parent.args[0] is node)):
                continue
            yield node.lineno, f"{node.id} used as a value"


def assigned_values(function: "_Function", name: str):
    """The values assigned to name in the function's body (a = ..., a: T = ..., a += ..., for a in ..., with ... as
    a, a := ...)"""
    for node in ast.walk(function.node):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if any(isinstance(t, ast.Name) and t.id == name for t in ast.walk(target)):
                    yield node.value
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.NamedExpr)) and node.value is not None \
                and isinstance(node.target, ast.Name) and node.target.id == name:
            yield node.value
        elif isinstance(node, (ast.For, ast.comprehension)) and any(
                isinstance(t, ast.Name) and t.id == name for t in ast.walk(node.target)):
            yield node.iter
        elif isinstance(node, ast.withitem) and node.optional_vars is not None and any(
                isinstance(t, ast.Name) and t.id == name for t in ast.walk(node.optional_vars)):
            yield node.context_expr
