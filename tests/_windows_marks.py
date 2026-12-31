"""The scan of tests/ that tests/test_windows_skip_marks.py runs (queue rows WM-1 and WM-2): which tests rely on
symbolic links, on shebangs or on POSIX modes, and whether each carries a Windows mark. It reads the syntax tree,
never the text: a call is what its name resolves to, a mark is the mark's own node.

What a call names: the imports of the module, under any alias (`import os as o`, `from os import chmod as c`,
`from pathlib import Path as P`, `from stat import S_IREAD`, `__import__("os")`), resolved to a dotted name
(`os.chmod`); a method of an object the scan cannot name (`p.chmod(...)`) by its attribute. The mode of a call is
its positional argument or its `mode=` keyword.

A test relies on POSIX modes (kind MODE) when it, or what it follows (below), takes away any of the owner's read,
write or search bits: `os.chmod`, `os.lchmod`, `os.fchmod`, `Path.chmod`, `Path.lchmod` with such a mode (`0`,
`0o111`, `0o444`, `0o555`, `stat.S_IREAD`, `mode & ~stat.S_IWRITE`; a mode that keeps read and write and takes the
search bit, `0o600` or `0o644`, only when the same function also gives a mode that keeps all three, a directory
locked and given back: such a mode alone does not tell a directory from a file, so a directory left at `0o600` is not
seen; a mode the scan cannot evaluate, such as a parameter, counts as a lock, while `st_mode | stat.S_IXUSR`, which
only adds bits, does not); a directory made with such a mode (`os.mkdir`, `os.makedirs`, `Path.mkdir`); a file made
without the owner's read or write (`Path.touch`, `os.open` with a mode); `os.umask` taking any of the owner's bits (a
mask read back from `os.umask` and given back, by a name or in one call, `os.umask(os.umask(0))`, is not one); a mode
copied from another file (`shutil.copymode`,
`shutil.copystat`); `os.access` beside a chmod; or `os.geteuid`/`os.getuid` (which Windows does not have).

A test relies on symbolic links (kind LINK) when it makes one: `os.symlink`, `Path.symlink_to`, or
`shutil.copytree(..., symlinks=True)` (or `True` by position); on a shebang (kind SHEBANG) when it writes a text that starts with `#!` and
calls a chmod.

What a test follows: a function it calls by name (of its own module, or imported from a module of tests/, under any
alias, or as `<module>.<name>`), a fixture it takes as a parameter or names in `@pytest.mark.usefixtures(...)` (of
its own module, imported from a module of tests/, or of tests/conftest.py), to any depth. A lock under
`if <parameter>:` is passed to the callers that pass that parameter a value that may be true.

A Windows mark is a node: `pytest.mark.skipif(<condition>, ...)` whose condition is true on Windows (`sys.platform
== "win32"`, `os.name == "nt"`, `os.name != "posix"`, `not hasattr(os, "geteuid")`, a name the module binds to such
a condition, `or` of one of them), on the test, on its class, as the module's `pytestmark` (or in its list), or as a
case's `pytest.param(..., marks=...)` of the test's parametrize; or a name bound to such a mark, in the module or
imported from a module of tests/. Nothing else counts: no word in a decorator's text, no comment, no capability mark
of its own (`skipif(not hasattr(os, "symlink"))`: Windows has `os.symlink`).

A guard, one reading (guard_stands, WM-3): a function needs no mark, and passes nothing to its callers, when a guard
stands before each of its locks or links on every path: a statement at the top of its own body that skips the test,
returns or raises under an `if` whose whole condition is true on Windows, with no other operand (`if links and
sys.platform == "win32"` is none: it skips only when links are asked). It counts only before the first statement that
relies (a lock or link of its own, a call of a function that relies), and never after a fixture that relies (a
fixture runs before the body). A link alone (the lead's ruling on WM-2): a statement that tries to make a link and
skips the test when it fails (`try: os.symlink(...) except OSError: pytest.skip(...)`), or a call of a function (one
level) or a fixture that does so before any other link, is a guard of links: where no link can be made it skips. The
scan knows such a helper by what it does, not by its name; such a helper itself is not a linking function either.

**What the scan cannot follow:** a call through a value (a function kept in a table, a dict or a parametrize list and
called later, `getattr`, a lambda), a method of a class called through `self`, a fixture of a conftest.py below tests/
or one that `request.getfixturevalue` asks for, an autouse fixture, a relative import, and a lock made by a program
the test runs (a shell script that runs chmod). Such a test is marked by hand.

Exceptions, listed with their reason (READ_ONLY_FILES): the tests that lock a file read-only (`0o444`) and are
checked through `os.access(..., os.W_OK)` run on Windows, where Python sets the file's read-only attribute for that
mode; the list excuses that lock (a chmod to `0o444`, given back `0o644`) and nothing else such a test locks.
"""
import ast
from pathlib import Path

from _resolved_names import Names as _Names  # the one resolver of the names of tests/ (MX-9)
from _windows_marks_calls import _KEEPS, _LOCKS, _OWNER, _SEARCH, _argument, _body_ends, _constant_mode, _mode_effect, \
    classify
from _windows_marks_platform import Marks

TESTS = Path(__file__).resolve().parent
MODE, LINK, SHEBANG = "mode", "link", "shebang"
_READ_ONLY = "locks a file read-only: honoured on Windows through the read-only attribute"
READ_ONLY_FILES = {
    "test_review2_r2_security_writes.py::TestReadOnlyFiles::test_safe_write_text_refuses": _READ_ONLY,
    "test_review2_r2_security_writes.py::TestReadOnlyFiles::test_enforcement_reports_failure": _READ_ONLY,
    "test_review2_r2_security_writes.py::TestReadOnlyFiles::test_mcp_safe_write_reports_failure": _READ_ONLY,
    "test_review2_r2_security_writes.py::TestReadOnlyFiles::test_read_only_previous_export_not_replaced": _READ_ONLY,
}
_READ_ONLY_MODES = {0o444, 0o644}  # a file made read-only, and given its mode back


# ---------- one module of tests/ ----------

class Module(Marks):
    """One module of tests/: its names, functions, fixtures, bindings and marks"""

    def __init__(self, path: Path, src: str = "", registry=None):
        self.path, self.src = path, src or path.read_text(encoding="utf-8")
        self.tree = ast.parse(self.src)
        self.names = _Names(self.tree)
        self.registry = registry if registry is not None else {}  # dotted -> Module, for names imported
        self.dotted = ".".join(path.relative_to(TESTS).with_suffix("").parts)
        self._kinds, self._callees = {}, {}
        self.functions = {node.name: node for node in self.tree.body
                          if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
        self.fixtures = {name for name, node in self.functions.items()
                         if any(self.names.dotted(getattr(decorator, "func", decorator)) == "pytest.fixture"
                                for decorator in node.decorator_list)}
        self.bindings = {target.id: node.value for node in self.tree.body if isinstance(node, ast.Assign)
                         for target in node.targets if isinstance(target, ast.Name)}
        self.imported, self.modules = {}, {}  # name -> (module, name); alias -> module
        for node in self.tree.body:
            if isinstance(node, ast.ImportFrom) and node.module and not node.level:
                self.imported.update((alias.asname or alias.name, (node.module, alias.name)) for alias in node.names)
            elif isinstance(node, ast.Import):
                self.modules.update((alias.asname or alias.name, alias.name) for alias in node.names)
        self.owner = {item: node for node in self.tree.body if isinstance(node, ast.ClassDef) for item in node.body}

    # ----- what a name is bound to -----

    def bound(self, node):
        """(module, value) a name or `<module>.<name>` is bound to at module level, here or in a module of tests/"""
        if isinstance(node, ast.Name) and node.id in self.bindings:
            return self, self.bindings[node.id]
        if isinstance(node, ast.Name) and node.id in self.imported:
            module, name = self.imported[node.id]
            other = self.registry.get(module)
            return other.bound(ast.Name(id=name)) if other is not None and other is not self else None
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in self.modules:
            other = self.registry.get(self.modules[node.value.id])
            return other.bound(ast.Name(id=node.attr)) if other is not None and other is not self else None
        return None

    # ----- what a function does -----

    def skips_on_windows(self, statement) -> bool:
        """Whether a statement is an `if` whose whole condition is true on Windows (no other operand) and whose body
        skips the test, returns or raises"""
        return isinstance(statement, ast.If) and self.on_windows(statement.test) is True \
            and _body_ends(self.names, statement.body)

    def probe(self, statement) -> bool:
        """Whether a statement tries to make a link and skips the test when it fails (a capability check that runs)"""
        return isinstance(statement, ast.Try) and any(isinstance(call, ast.Call) and self._does(call) == "link"
                                                      for item in statement.body for call in ast.walk(item)) \
            and any(isinstance(call, ast.Call) and self.names.dotted(call.func) == "pytest.skip"
                    for handler in statement.handlers for call in ast.walk(handler))

    def probes_a_link(self, function) -> bool:
        """Whether a function's own body tries a link and skips where none can be made before it makes any other link
        (a helper that stands in for the platform mark, the lead's ruling on WM-2)"""
        for statement in function.body:
            if self.probe(statement):
                return True
            if LINK in self.own_kinds(statement):
                return False
        return False

    def _does(self, call):
        found = classify(self.names, call)
        return found[0] if found else None

    def calls(self, node, skipped=()):
        """The calls of a node that run on Windows' side of every `if` the scan can decide, but those in skipped"""
        todo = [node]
        while todo:
            current = todo.pop()
            if current in skipped:
                continue
            if isinstance(current, ast.Call):
                yield current
            if isinstance(current, ast.If):
                value = self.on_windows(current.test)
                todo += [current.test] + ([] if value is False else current.body) \
                    + ([] if value is True else current.orelse)
                continue
            todo.extend(ast.iter_child_nodes(current))

    def own_kinds(self, node, skipped=(), scope=None) -> set:
        """The kinds (MODE, LINK, SHEBANG) a node's own calls rely on (the masks read back: those of scope, else of
        node)"""
        kinds, effects, chmods, users = set(), set(), False, False
        umasks = {target.id for item in ast.walk(scope or node) if isinstance(item, ast.Assign) and isinstance(item.value, ast.Call)
                  and self._does(item.value) == "umask" for target in item.targets if isinstance(target, ast.Name)}
        for call in self.calls(node, skipped):
            found = classify(self.names, call)
            what, given = found if found else (None, None)
            if what == "chmod":
                chmods = True
                effects.add(_mode_effect(self.names, given) if given is not None else _LOCKS)
            elif what == "made" and given:
                kinds.add(MODE)
            elif what == "umask" and given is not None and not (isinstance(given, ast.Name) and given.id in umasks) \
                    and not (isinstance(given, ast.Call) and self._does(given) == "umask"):  # os.umask(os.umask(0))
                mask = _constant_mode(self.names, given)
                kinds |= {MODE} if mask is None or mask & _OWNER else set()
            elif what in ("copied", "user"):
                kinds.add(MODE)
            elif what == "access":
                users = True
            elif what == "link":
                kinds.add(LINK)
        if _LOCKS in effects or {_SEARCH, _KEEPS} <= effects or (chmods and users):
            kinds.add(MODE)  # a search bit taken and given back: a directory locked
        if chmods and any(isinstance(item, ast.Constant) and isinstance(item.value, str) and item.value.startswith("#!")
                          for item in ast.walk(node)):
            kinds.add(SHEBANG)
        return kinds

    def switch(self, function):
        """The parameter (name, position) whose truth a lock of the function waits on, when its locks sit under
        `if <parameter>:` (conformance.result_projects.build(..., writes=True)); None otherwise"""
        parameters = _parameters(function)
        for node in ast.walk(function):
            if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id in parameters:
                if any(MODE in self.own_kinds(child) for child in node.body):
                    return node.test.id, parameters.index(node.test.id)
        return None

    def switched(self, function) -> set:
        """The nodes under the `if <parameter>:` a switched lock of the function waits on (left to its callers)"""
        held = self.switch(function)
        return {inner for node in ast.walk(function) if held and isinstance(node, ast.If)
                and isinstance(node.test, ast.Name) and node.test.id == held[0] for inner in ast.walk(node)}

    def kinds(self, function) -> set:
        """The kinds the function's own text relies on; a lock under `if <parameter>:` is left to its callers"""
        if function not in self._kinds:
            self._kinds[function] = self.own_kinds(function, self.switched(function))
        return self._kinds[function]

    def callees(self, function) -> list:
        """((module, name), call) of every function this one calls by name, and of every fixture it takes or names
        in `usefixtures` (call None)"""
        if function not in self._callees:
            self._callees[function] = list(self._calls(function))
        return self._callees[function]

    def _fixture(self, name):
        if name in self.fixtures:
            return self.dotted, name
        return self.imported.get(name, ("conftest", name))

    def called_in(self, node):
        """((module, name), call) of every function a node calls by name"""
        for item in ast.walk(node):
            if isinstance(item, ast.Call) and isinstance(item.func, ast.Name):
                yield self.imported.get(item.func.id, (self.dotted, item.func.id)), item
            elif isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute) \
                    and isinstance(item.func.value, ast.Name) and item.func.value.id in self.modules:
                yield (self.modules[item.func.value.id], item.func.attr), item

    def fixtures_of(self, function):
        """(module, name) of every fixture a function takes or names in `usefixtures`: they run before its body"""
        yield from (self._fixture(argument.arg) for argument in function.args.args)
        yield from (self._fixture(name) for name in self._usefixtures(function))

    def _calls(self, function):
        yield from self.called_in(function)
        yield from ((fixture, None) for fixture in self.fixtures_of(function))


def _parameters(function) -> list:
    return [argument.arg for argument in function.args.args]


def _given(call, switch):
    """The value a call passes for the parameter a switched lock waits on (None when it passes none)"""
    name, position = switch
    return _argument(call, position, name)


def _passes(call, switch, parameters=()) -> bool:
    """Whether a call passes the parameter a switched lock waits on, with a value that may be true (a parameter of
    the caller passes the switch on to the caller's callers instead)"""
    given = _given(call, switch)
    return given is not None and not (isinstance(given, ast.Constant) and not given.value) \
        and not (isinstance(given, ast.Name) and given.id in parameters)


# ---------- the whole of tests/ ----------

def registry(modules) -> dict:
    """{dotted: Module} of modules, each knowing the others (for the names one imports from another)"""
    found = {module.dotted: module for module in modules}
    for module in found.values():
        module.registry = found
    return found


def all_modules() -> dict:
    return registry(Module(path) for path in sorted(TESTS.rglob("*.py")))


def _mentioning(modules: dict, keys) -> list:
    """The modules whose text names one of the functions of keys (no other module can call one): a quick test"""
    names = {name for _, name in keys}
    return [(dotted, module) for dotted, module in modules.items() if any(name in module.src for name in names)]


def switches(modules: dict) -> dict:
    """(module, name) -> the parameter a function's switched lock waits on: its own `if <parameter>:`, or a parameter
    it passes on to a switched function (conformance.states.build_state(..., writes) to build), to any depth"""
    found = {(dotted, name): held for dotted, module in modules.items()
             for name, function in module.functions.items()
             for held in [module.switch(function)] if held and not guard_stands(modules, module, function, MODE)}
    while True:
        more = {}
        for dotted, module in _mentioning(modules, found):
            for name, function in module.functions.items():
                if (dotted, name) in found or guard_stands(modules, module, function, MODE):
                    continue
                parameters = _parameters(function)
                for callee, call in module.callees(function):
                    given = _given(call, found[callee]) if callee in found and call is not None else None
                    if isinstance(given, ast.Name) and given.id in parameters:
                        more[(dotted, name)] = (given.id, parameters.index(given.id))
        if not more:
            return found
        found.update(more)


def guard_stands(modules, module, function, kind, found=frozenset(), held=None) -> bool:
    """The one reading of a guard (WM-3): whether a function needs no mark for a kind because a guard stands before
    each of its locks or links on every path. A guard is a statement at the top of the function's own body (so on
    every path) that skips the test, returns or raises under an `if` whose whole condition is true on Windows, with no
    other operand (Module.skips_on_windows); for a link also one that tries a link and skips where none can be made
    (Module.probe), or a call of a function that does (one level: Module.probes_a_link), or a fixture that does. It
    counts only before the first statement that relies on the kind (its own lock or link, a call of a function of
    found, or of a switched lock it passes a true value to), and never after a fixture that relies (a fixture runs
    before the body)"""
    held, parameters = held or {}, _parameters(function)
    if any(fixture in found for fixture in module.fixtures_of(function)):
        return False
    if kind == LINK and any(_probing(modules, fixture) for fixture in module.fixtures_of(function)):
        return True
    skipped = module.switched(function) if kind == MODE else set()
    for statement in function.body:
        if module.skips_on_windows(statement) or kind == LINK and (
                module.probe(statement) or any(_probing(modules, callee) for callee, _ in module.called_in(statement))):
            return True
        if kind in module.own_kinds(statement, skipped, function) or any(
                callee in found or (kind == MODE and callee in held and _passes(call, held[callee], parameters))
                for callee, call in module.called_in(statement)):
            return False
    return False


def _probing(modules, key) -> bool:
    """Whether the function (module, name) of tests/ tries a link and skips where none can be made"""
    owner = modules.get(key[0])
    function = owner.functions.get(key[1]) if owner is not None else None
    return function is not None and owner.probes_a_link(function)


def _reaches(module, function, kind, found: set, held: dict) -> bool:
    parameters = _parameters(function)
    return any(callee in found or (kind == MODE and callee in held and call is not None
                                   and _passes(call, held[callee], parameters))
               for callee, call in module.callees(function))


def relying_functions(modules: dict, kind, held: dict) -> set:
    """(module, name) of every function of tests/ that relies on a kind, itself or through what it calls, and is not
    excused (a fixed point over the calls the scan follows)"""
    found = {(dotted, name) for dotted, module in modules.items() for name, function in module.functions.items()
             if kind in module.kinds(function) and not guard_stands(modules, module, function, kind, set(), held)}
    while True:
        more = {(dotted, name) for dotted, module in _mentioning(modules, found | set(held))
                for name, function in module.functions.items()
                if (dotted, name) not in found and _reaches(module, function, kind, found, held)
                and not guard_stands(modules, module, function, kind, found, held)}
        if not more:
            return found
        found |= more


def collected_tests(module):
    """(function, its class or None) of every test function of a module"""
    for node in module.tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
            yield node, None
        elif isinstance(node, ast.ClassDef):
            yield from ((item, node) for item in node.body
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test"))


def relies(modules, module, function, kind, found, held) -> bool:
    """Whether a test relies on a kind, itself or through what it follows, and is not excused"""
    return (kind in module.kinds(function) or _reaches(module, function, kind, found, held)) \
        and not guard_stands(modules, module, function, kind, found, held)


def only_read_only(modules: dict, module, function, seen: set) -> bool:
    """Whether every lock the function makes, itself or through the functions and fixtures it calls, is a file made
    read-only (READ_ONLY_FILES excuses that and nothing else)"""
    for call in module.calls(function):
        found = classify(module.names, call)
        what, given = found if found else (None, None)
        if what in ("made", "umask", "copied", "user") or (
                what == "chmod" and (given is None or _constant_mode(module.names, given) not in _READ_ONLY_MODES)):
            return False
    for (dotted, name), _ in module.callees(function):
        owner = modules.get(dotted)
        callee = owner.functions.get(name) if owner is not None else None
        if callee is not None and (dotted, name) not in seen:
            seen.add((dotted, name))
            if not only_read_only(modules, owner, callee, seen):
                return False
    return True


def key_of(module, function, owner) -> str:
    return "::".join([module.path.relative_to(TESTS).as_posix()] + ([owner.name] if owner is not None else [])
                     + [function.name])


def unmarked_of(kinds, modules=None) -> list:
    """`file:line function` of every test of tests/ that relies on one of kinds and has no Windows mark"""
    modules = registry(modules.values()) if modules is not None else all_modules()
    held = switches(modules)
    found = {kind: relying_functions(modules, kind, held if kind == MODE else {}) for kind in kinds}
    listed = []
    for module in modules.values():
        for function, owner in collected_tests(module):
            needs = [kind for kind in kinds
                     if relies(modules, module, function, kind, found[kind], held if kind == MODE else {})]
            if needs == [MODE] and key_of(module, function, owner) in READ_ONLY_FILES \
                    and only_read_only(modules, module, function, set()):
                continue
            if needs and not module.marked(function):
                listed.append(f"{module.path.relative_to(TESTS).as_posix()}:{function.lineno} {function.name}")
    return listed


def unmarked(modules=None) -> list:
    """The tests that make a symbolic link or run a shebang and have no Windows mark"""
    return unmarked_of((LINK, SHEBANG), modules)


def unmarked_modes(modules=None) -> list:
    """The tests that lock by mode or need a non-root user and have no Windows mark"""
    return unmarked_of((MODE,), modules)
