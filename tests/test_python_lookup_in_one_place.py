"""Which file a Python import loads is decided in one place (headrace.python_places; register row C07-5, step 1): in
resolution.py and the checkers no other function reads the facts it is decided by.

1. The list of the standard library: read by none but the two functions of ImportResolver that give it and hand it on.
2. The first names at the project's top and under src/ (top_names, src_names): read by none but _js_candidates, for the
   bare module names of JavaScript. Setting them is no reading.
3. The file of a package: no function of resolution.py holds the text __init__.py, or a constant of that text.
4. Whether a directory is a package: no function of the checkers asks by itself whether the files hold a directory's
   __init__.py. One exception, names_the_package: it finds a root of its own for a package's own name, the one the
   package's path gives (P6); step 3 of the row's plan decides whether it asks the one place.
5. What the rules file states (import_roots, installed_names; python_start in the scan results and a resolution context), in
   the whole package: read by python_places.py and the loader's module (config_python_start.py), and handed on by the
   functions of CARRIERS, which do not look inside.
6. Main's own answer without the statement (PythonPlaces.own), in the whole package: asked by _is_external alone, since
   forbidden_packages does not read the statement.

A constant of that text is any name of a module or a class of the package that is given it (dependency_classify's
PACKAGE_INIT), wherever it is used. The lists of allowed functions only shrink: an entry whose function reads the fact no
more fails here too. Not read: every other module of the package, among them core_cycles.py, project_map.py and
checkers/dangerous_calls/. Blind to it: a name read through getattr, a constant imported under another name, a variable
of a function, a path put together elsewhere, a text joined from parts, a constant made by an expression, and a question
asked otherwise than by `in`."""
import ast
import functools
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "headrace"
PACKAGE_FILE = "__init__.py"
STANDARD_LIBRARY = {"stdlib", "_stdlib", "stdlib_modules", "stdlib_module_names"}
FIRST_NAMES = {"top_names", "src_names"}
ALLOWED = {
    "standard library": {("resolution.py", "ImportResolver.stdlib_modules"), ("resolution.py", "ImportResolver.__init__")},
    "first names": {("checkers/dependency_classify.py", "_DependencyClassify._js_candidates")},
    "package file": set(),
    "is a package": {("checkers/package_names.py", "names_the_package")},
}

STATEMENT = {"python_start", "import_roots", "installed_names"}
ITS_READERS = {"python_places.py", "config_python_start.py"}
CARRIERS = {
    ("resolution.py", "ResolutionContext.from_project_map"), ("resolution.py", "ImportResolver.__init__"),
    ("checkers/dependency_classify.py", "_DependencyClassify._resolution"), ("project_map.py", "build_project_map"),
    ("scanner.py", "ProjectScanner.scan"), ("scanning.py", "ProjectScanning.python_start"),
    ("scanning.py", "ProjectScanning._build_map"), ("scan_cache.py", "_ScanCache._map_of"),
    ("scan_cache.py", "_ScanCache.scanner_at"),
    ("checkers/stated_imports.py", "without_entries"),  # hands on that nothing is stated
}
OWN_ANSWER = {("checkers/dependency_classify.py", "_DependencyClassify._is_external")}


def _is_the_text(node) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and PACKAGE_FILE in node.value


@functools.lru_cache(maxsize=None)
def _constants() -> frozenset:
    """The names that a module or a class of the package gives the text itself, or the text as the end of a path: a
    message that only speaks of it is no such constant"""
    found = set()
    for path in PACKAGE.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for body in [tree.body, *(each.body for each in ast.walk(tree) if isinstance(each, ast.ClassDef))]:
            for each in body:
                if (isinstance(each, (ast.Assign, ast.AnnAssign)) and _is_the_text(each.value)
                        and f"/{each.value.value}".endswith(f"/{PACKAGE_FILE}")):
                    targets = each.targets if isinstance(each, ast.Assign) else [each.target]
                    found |= {target.id for target in targets if isinstance(target, ast.Name)}
    return frozenset(found)


def _holds_package_file(node) -> bool:
    return any(_is_the_text(each) or getattr(each, "id", None) in _constants() or getattr(each, "attr", None) in _constants()
               for each in ast.walk(node))


class _Readers(ast.NodeVisitor):
    """The functions of a module that read a fact, for each of the four"""

    def __init__(self, module: str):
        self.module, self.stack, self.functions = module, [], 0
        self.found = {fact: set() for fact in ALLOWED}

    def _scope(self, node):
        self.stack.append(node.name)
        self.functions += not isinstance(node, ast.ClassDef)
        self.generic_visit(node)
        self.stack.pop()
        self.functions -= not isinstance(node, ast.ClassDef)

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = _scope

    def _reads(self, fact: str):
        self.found[fact].add((self.module, ".".join(self.stack) or "<module>"))

    def visit_Attribute(self, node):
        if isinstance(node.ctx, ast.Load):
            if node.attr in STANDARD_LIBRARY:
                self._reads("standard library")
            if node.attr in FIRST_NAMES:
                self._reads("first names")
        self._text(node)
        self.generic_visit(node)

    def _text(self, node):
        if self.functions and self.module == "resolution.py" and _holds_package_file(node):
            self._reads("package file")

    visit_Constant = visit_Name = _text

    def visit_Compare(self, node):
        if self.module != "resolution.py" and isinstance(node.ops[0], (ast.In, ast.NotIn)) and _holds_package_file(node.left):
            self._reads("is a package")
        self.generic_visit(node)


class _Statement(ast.NodeVisitor):
    """The functions of a module that read what the rules file states (by the name of an attribute read or of a key), and
    those that ask a PythonPlaces for its own answer"""

    def __init__(self, module: str):
        self.module, self.stack, self.statement, self.own = module, [], set(), set()

    def _scope(self, node):
        self.stack.append(node.name)
        for part in node.body:
            if not (isinstance(part, ast.Expr) and isinstance(part.value, ast.Constant)):  # a docstring reads nothing
                self.visit(part)
        self.stack.pop()

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = _scope

    def visit_Attribute(self, node):
        if isinstance(node.ctx, ast.Load) and self.stack:
            here = (self.module, ".".join(self.stack))
            if node.attr in STATEMENT:
                self.statement.add(here)
            if node.attr == "own" and "places" in (getattr(node.value, "attr", None) or getattr(node.value, "id", "")):
                self.own.add(here)
        self.generic_visit(node)

    def visit_Constant(self, node):
        if self.stack and node.value in STATEMENT:
            self.statement.add((self.module, ".".join(self.stack)))


def _whole_package() -> tuple:
    statement, own = set(), set()
    for path in PACKAGE.rglob("*.py"):
        module = path.relative_to(PACKAGE).as_posix()
        if module not in ITS_READERS:
            visitor = _Statement(module)
            visitor.visit(ast.parse(path.read_text(encoding="utf-8")))
            statement |= visitor.statement
            own |= visitor.own
    return statement, own


def test_the_statement_is_read_in_one_place_and_only_handed_on_elsewhere():
    assert _whole_package()[0] == CARRIERS


def test_main_s_own_answer_is_asked_for_forbidden_packages_alone():
    assert _whole_package()[1] == OWN_ANSWER


def test_the_guard_sees_a_reader_of_the_statement_and_of_the_own_answer():
    visitor = _Statement("x.py")
    visitor.visit(ast.parse("class C:\n    def key(self, scan):\n        \"python_start\"\n        return scan['import_roots']\n"
                            "    def field(self, context):\n        return context.python_start\n"
                            "    def told(self):\n        \"import_roots\"\n"
                            "    def asks(self, resolver):\n        return resolver.python_places.own('a.py', 'b')\n"))
    assert visitor.statement == {("x.py", "C.key"), ("x.py", "C.field")} and visitor.own == {("x.py", "C.asks")}


def _readers(module: str, text: str) -> dict:
    readers = _Readers(module)
    readers.visit(ast.parse(text))
    return readers.found


def _package() -> dict:
    found = {fact: set() for fact in ALLOWED}
    for path in [PACKAGE / "resolution.py", *sorted((PACKAGE / "checkers").glob("*.py"))]:
        for fact, functions in _readers(path.relative_to(PACKAGE).as_posix(), path.read_text(encoding="utf-8")).items():
            found[fact] |= functions
    return found


@pytest.mark.parametrize("fact", ALLOWED)
def test_no_other_function_reads_the_fact(fact):
    found = _package()[fact]
    assert found - ALLOWED[fact] == set(), "ask headrace.python_places"
    assert ALLOWED[fact] - found == set(), "the function reads it no more: take its entry out"


def test_the_constant_of_the_text_is_known():
    assert "PACKAGE_INIT" in _constants()


def test_a_message_that_holds_the_name_is_no_constant_of_it(tmp_path, monkeypatch):
    (tmp_path / "x.py").write_text('MESSAGE = "no __init__.py was found above {file}"\nPACKAGE_INIT = "__init__.py"\n'
                                   'TAIL = "/__init__.py"\n', encoding="utf-8")
    monkeypatch.setitem(globals(), "PACKAGE", tmp_path)
    assert _constants.__wrapped__() == {"PACKAGE_INIT", "TAIL"}  # past the kept answer


def test_the_guard_sees_each_kind_of_reading():
    text = ("class C:\n    def lists(self):\n        return self.stdlib\n    def sets(self):\n        self.top_names = 1\n"
            "    def reads(self):\n        self.top_names.add(1)\n"
            "    def asks(self, files):\n        return self.d + '/__init__.py' in files\n"
            "    def asks_by_the_constant(self, files):\n        return join(self.d, PACKAGE_INIT) in files\n")
    assert _readers("checkers/x.py", text) == {
        "standard library": {("checkers/x.py", "C.lists")}, "first names": {("checkers/x.py", "C.reads")},
        "package file": set(),
        "is a package": {("checkers/x.py", "C.asks"), ("checkers/x.py", "C.asks_by_the_constant")}}
    assert _readers("resolution.py", text)["package file"] == {
        ("resolution.py", "C.asks"), ("resolution.py", "C.asks_by_the_constant")}
