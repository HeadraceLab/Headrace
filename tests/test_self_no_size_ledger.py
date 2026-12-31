"""No test measures a file of the repository's own code against limits of its own (the designer's answer of
2026-12-06, section 4: "search the tests for any assertion that measures a file against the default rules, or reads
the default limits, other than the real self-check ... If there is none left, a test or script says so, so that the
next one is caught at once").

Whether a file of the repository is within the size limits is asked in one place, the real self-check
(tests/test_self_check.py: `headrace check` under .headrace/rules.yaml, which honours a recorded exception), and its
answer is a finding that costs the file points and fails nothing by itself. A test that asks it again with limits of
its own (the size check built in the test, the size findings picked out of a check, a count of lines) refuses an
exception the rules file records. Withdrawn for it: the five split assertions that read
the default rules, tests/test_split_d.py's, tests/test_self_size.py's, tests/test_mcp_answer.py's, and the ledger
of line counts whole (the CHANGELOG names it where it withdraws it).

The search goes by what a test does, not by a name. It reads every Python file under tests/ as a syntax tree and
follows a value that is the repository's own code, a path or a text made from `__file__`, from a module's `__file__`
or read with inspect, through assignments, loops, comprehensions, the tests' own functions (their returns, their
arguments and defaults), fixtures and parametrize, to a measure:

- the size check: any method called on a SizeChecker built in the tests, under any name it is imported as;
- the size findings of a check: a finding whose type is compared with "size";
- a count of lines: len() of the lines of a text (splitlines(), readlines(), split("\n"), a comprehension over lines
  with no condition), at once or kept in a name first, and count("\n"); a list of lines given to a function of the
  tests that counts it is followed too;
- a count of a function's lines: end_lineno minus lineno.

One line of the lines, an item or an element of a loop, is a line: its length is not a count. A value that passes
through a string naming a document (README.md, a rules file, a JSON record) is a document, not code: the guards that
hold a document's sentence against the program, on an example they write, are not found.

What it does NOT see, so a reader knows where the guard is blind: a path of the repository written relative to the
working directory, with no `__file__`; a measure made by another program (a subprocess); a whole check of a
repository file whose findings are compared without their type being read; a count of only the lines a condition
picks (a comprehension with `if`), or one made by adding one in a loop, or by sum(); the lines of an open file
counted without splitlines() or readlines(); the lines inspect.getsourcelines() gives, or a slice of lines; a count
of a class's methods, in any form; a value kept in an attribute of an object or passed through a container built in
one function and read in another under another name; a fixture of a conftest below tests/; the scripts. Such a form
is found by reading."""
import ast
import re
from collections import defaultdict
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
REPOSITORY, DOCUMENT = "the repository's own code", "a document"
DOCUMENT_NAME = re.compile(r"\.(?:md|ya?ml|json|toml|txt|cfg|ini|sh|lock)$")
SOURCE_READERS = {"getsource", "getsourcelines", "getsourcefile", "getfile"}
# What a value is beside what it is made from: lines of a text. A call, an attribute, an index or an element of a loop
# gives a value of another shape.
LINES = "lines"
SHAPES = {LINES}
KEEPS_SHAPE = {"list", "tuple", "sorted", "set", "frozenset", "reversed", "enumerate", "filter", "iter", "zip"}


def _targets(target):
    if isinstance(target, ast.Name):
        yield target.id
    elif isinstance(target, (ast.Tuple, ast.List)):
        for element in target.elts:
            yield from _targets(element)
    elif isinstance(target, ast.Starred):
        yield from _targets(target.value)


class Element(ast.expr):
    """An element of what a loop or a comprehension goes over: made from what that is, not of its shape"""
    _fields = ("value",)


def bindings(root):
    """(a name, the expression its value comes from) for every binding below root, in any order: assignments, loops,
    comprehensions, with items and walrus"""
    for node in ast.walk(root):
        pairs = ()
        if isinstance(node, ast.Assign):
            pairs = [(target, node.value) for target in node.targets]
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.NamedExpr)) and node.value is not None:
            pairs = [(node.target, node.value)]
        elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
            pairs = [(node.target, Element(value=node.iter))]
        elif isinstance(node, ast.withitem) and node.optional_vars is not None:
            pairs = [(node.optional_vars, node.context_expr)]
        for target, value in pairs:
            for name in _targets(target):
                yield name, value


class Module:
    """One file of the tests: its functions (a method under its own name too), the expressions its module-level names
    get their values from, what it imports under which name, and its statements outside any function"""

    def __init__(self, rel: str, tree: ast.Module):
        self.rel, self.functions, self.values, self.imports, self.loose = rel, {}, defaultdict(list), {}, []
        self.checkers = {"SizeChecker"}  # the names the size check's class has in this file
        for node in tree.body:
            self._statement(node)

    def _statement(self, node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            self.functions.setdefault(node.name, node)
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                self._statement(item)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                source = (node.module or "") if isinstance(node, ast.ImportFrom) else alias.name
                self.imports[alias.asname or alias.name.split(".")[0]] = (
                    source, alias.name if isinstance(node, ast.ImportFrom) else None)
                if alias.name == "SizeChecker":
                    self.checkers.add(alias.asname or alias.name)
        elif isinstance(node, (ast.If, ast.Try, ast.With)):
            for part in (node.body, getattr(node, "orelse", ()), getattr(node, "finalbody", ()),
                         *(handler.body for handler in getattr(node, "handlers", ()))):
                for item in part:
                    self._statement(item)
        else:
            self.loose.append(node)
            for name, value in bindings(node):
                self.values[name].append(value)


class Summary:
    """What a function does with a value: the labels of what it returns, the parameters it measures (kind, name), and
    the measures of the repository's own code made in it"""

    def __init__(self):
        self.returns, self.measures, self.hits = set(), set(), []


def _is_size_checker(node, names) -> bool:
    return isinstance(node, ast.Call) and bool(names & {getattr(node.func, "id", ""), getattr(node.func, "attr", "")})


def _called(node) -> str:
    return getattr(node.func, "attr", "") or getattr(node.func, "id", "") if isinstance(node, ast.Call) else ""


def _line_feed(node) -> bool:
    return isinstance(node, ast.Constant) and node.value in ("\n", b"\n")


def _split_into_lines(node) -> bool:
    return (isinstance(node, ast.Attribute) and node.attr in ("splitlines", "readlines")) or (
        isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "split"
        and len(node.args) == 1 and _line_feed(node.args[0]))


def _type_compared_with_size(node):
    """The sides of a comparison of a finding's type with "size" (v.type == "size", v["type"] == "size", a type in a
    tuple that holds "size"), else nothing"""
    if not isinstance(node, ast.Compare):
        return []
    parts = [sub for side in (node.left, *node.comparators) for sub in ast.walk(side)]
    names_size = any(isinstance(sub, ast.Constant) and sub.value == "size" for sub in parts)
    names_type = any((isinstance(sub, ast.Attribute) and sub.attr == "type")
                     or (isinstance(sub, ast.Constant) and sub.value == "type") for sub in parts)
    return [node.left, *node.comparators] if names_size and names_type else []


def _measured(node, checkers, names):
    """(the kind of measure, the expressions measured, the shape they must have or None) for each measure a node
    makes; names: what the size check's class is called in the file"""
    if isinstance(node, ast.Compare):
        yield "the size findings of a check", _type_compared_with_size(node), None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Sub) and (
            getattr(node.left, "attr", "") == "end_lineno" and getattr(node.right, "attr", "") == "lineno"):
        yield "a count of a function's lines", [node.left], None
    if not isinstance(node, ast.Call):
        return
    func = node.func
    if isinstance(func, ast.Attribute) and (
            _is_size_checker(func.value, names) or (isinstance(func.value, ast.Name) and func.value.id in checkers)):
        yield "the size check", [*node.args, *(keyword.value for keyword in node.keywords)], None
    if isinstance(func, ast.Name) and func.id == "len" and node.args:
        yield "a count of lines", node.args[:1], LINES
    if isinstance(func, ast.Attribute) and func.attr == "count" and len(node.args) == 1 and _line_feed(node.args[0]):
        yield "a count of lines", [func.value], None


def _shaped(node, found: set) -> set:
    """The labels of a call or a comprehension, given the labels of its parts: what it is made from, with the shape
    it gives its value (lines) in place of theirs"""
    if isinstance(node, ast.Call):
        if not (isinstance(node.func, ast.Name) and node.func.id in KEEPS_SHAPE):
            found = found - SHAPES
        if _split_into_lines(node.func) or _split_into_lines(node):
            found.add(LINES)
    elif isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
        if any(generator.ifs for generator in node.generators):  # the lines a condition picks: not a length
            found.discard(LINES)
    return found


class Search:
    """The files below a tests directory and, by hits(), every measure of the repository's own code in them"""

    def __init__(self, tests: Path):
        self.modules = {path.relative_to(tests).as_posix(): Module(
            path.relative_to(tests).as_posix(), ast.parse(path.read_text(encoding="utf-8"), filename=str(path)))
            for path in sorted(tests.rglob("*.py"))}
        self._names, self._summaries = {}, {}

    def imported(self, module: Module, local: str):
        """(the tests' module a local name is imported from, the name it has there; None for the module itself)"""
        source, original = module.imports.get(local, (None, None))
        if source is None:
            return None, None
        for dotted, name in (((f"{source}.{original}", None), (source, original)) if original else ((source, None),)):
            for rel in (dotted.replace(".", "/") + ".py", dotted.replace(".", "/") + "/__init__.py"):
                if rel.removeprefix("tests/") in self.modules:
                    return self.modules[rel.removeprefix("tests/")], name
        return None, None

    def name(self, module: Module, name: str) -> frozenset:
        """The labels of a module-level name: of its values, or of the name it is imported as from another file"""
        key = (module.rel, name)
        if key not in self._names:
            self._names[key] = frozenset()  # a name defined by itself, read while it is worked out, adds nothing
            found = set()
            for value in module.values.get(name, ()):
                found |= self.labels(value, module, {})
            target, original = self.imported(module, name)
            if name not in module.values and target is not None and original:
                found |= self.name(target, original)
            self._names[key] = frozenset(found)
        return self._names[key]

    def callee(self, call: ast.Call, module: Module, local):
        """(its module, the function) when a call names a function of the tests' own files"""
        func = call.func
        if isinstance(func, ast.Name) and func.id not in local:
            if func.id in module.functions:
                return module, module.functions[func.id]
            target, original = self.imported(module, func.id)
            if target is not None and original in target.functions:
                return target, target.functions[original]
        elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            if func.value.id in ("self", "cls") and func.attr in module.functions:
                return module, module.functions[func.attr]
            target, original = self.imported(module, func.value.id)
            if target is not None and original is None and func.attr in target.functions:
                return target, target.functions[func.attr]
        return None

    def labels(self, node, module: Module, local) -> set:
        """What the value of an expression is made from: REPOSITORY, DOCUMENT, and "p:" with the name of a parameter
        of the function it stands in; and its shape (SHAPES). What a call is given as its environment (env=) is not
        what it measures"""
        if node is None:
            return set()
        if isinstance(node, Element):
            return self.labels(node.value, module, local) - SHAPES
        if isinstance(node, ast.Constant):
            return {DOCUMENT} if isinstance(node.value, str) and DOCUMENT_NAME.search(node.value) else set()
        if isinstance(node, ast.Name):
            if node.id == "__file__":
                return {REPOSITORY}
            return set(local[node.id]) if node.id in local else set(self.name(module, node.id))
        if isinstance(node, ast.Attribute):
            if node.attr == "__file__":
                return {REPOSITORY}
            if isinstance(node.value, ast.Name) and node.value.id not in local:
                target, original = self.imported(module, node.value.id)
                if target is not None and original is None:
                    return set(self.name(target, node.attr))
            return self.labels(node.value, module, local) - SHAPES
        if isinstance(node, ast.Subscript):  # an item of lines is a line
            return (self.labels(node.value, module, local) | self.labels(node.slice, module, local)) - SHAPES
        if isinstance(node, ast.Call):
            callee = self.callee(node, module, local)
            if callee is not None:
                found = set()
                for label in self.summary(*callee).returns:
                    found |= self.argument(node, callee, label[2:], module, local) if label.startswith("p:") else {label}
                return found
            if _called(node) in SOURCE_READERS:
                return {REPOSITORY}
        found = set()
        for child in ast.iter_child_nodes(node):
            if not (isinstance(child, ast.keyword) and child.arg == "env"):
                found |= self.labels(child, module, local)
        return _shaped(node, found)

    def argument(self, call: ast.Call, callee, parameter: str, module: Module, local) -> set:
        """The labels of what a call gives a parameter of the callee: its argument, else the parameter's default"""
        target, function = callee
        args = function.args
        positional = [arg.arg for arg in args.posonlyargs + args.args]
        if positional[:1] in (["self"], ["cls"]) and isinstance(call.func, ast.Attribute):
            positional = positional[1:]
        starred = any(isinstance(arg, ast.Starred) for arg in call.args) or any(k.arg is None for k in call.keywords)
        if starred or (args.vararg and parameter == args.vararg.arg):
            given = [*call.args, *(k.value for k in call.keywords)] if starred else call.args[len(positional):]
            return set().union(*(self.labels(item, module, local) for item in given))
        given = {**dict(zip(positional, call.args)), **{k.arg: k.value for k in call.keywords}}
        if parameter in given:
            return self.labels(given[parameter], module, local)
        defaults = dict(zip(positional[len(positional) - len(args.defaults):], args.defaults))
        defaults.update({arg.arg: value for arg, value in zip(args.kwonlyargs, args.kw_defaults) if value is not None})
        return self.labels(defaults.get(parameter), target, {})

    def given_by_pytest(self, module: Module, function, parameter: str) -> set:
        """What pytest gives a parameter: the values of a parametrize that names it, what a fixture of that name
        returns (the file's own, or the conftest's)"""
        found = set()
        for decorator in function.decorator_list:
            if isinstance(decorator, ast.Call) and getattr(decorator.func, "attr", "") == "parametrize" and (
                    decorator.args and isinstance(decorator.args[0], ast.Constant)
                    and parameter in re.split(r"[,\s]+", str(decorator.args[0].value))):
                for item in decorator.args[1:]:
                    found |= self.labels(item, module, {})
        for holder in (module, self.modules.get("conftest.py")):
            fixture = holder.functions.get(parameter) if holder else None
            if fixture is not None and fixture is not function and any(
                    "fixture" in ast.unparse(decorator) for decorator in fixture.decorator_list):
                found |= {label for label in self.summary(holder, fixture).returns if not label.startswith("p:")}
        return found

    def summary(self, module: Module, function) -> Summary:
        key = (module.rel, function.name, function.lineno)
        if key in self._summaries:
            return self._summaries[key]  # a function that calls itself, read while it is worked out, adds nothing
        summary = self._summaries[key] = Summary()
        args = function.args
        local = defaultdict(set)
        for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs, *filter(None, (args.vararg, args.kwarg))]:
            local[arg.arg] = {f"p:{arg.arg}"} | self.given_by_pytest(module, function, arg.arg)
        names = set(module.checkers)
        for node in ast.walk(function):  # what the function imports itself
            for alias in getattr(node, "names", ()) if isinstance(node, (ast.Import, ast.ImportFrom)) else ():
                if alias.name == "SizeChecker":
                    names.add(alias.asname or alias.name)
        pairs = list(bindings(function))
        for _ in range(3):  # a name bound from a name bound later: three passes reach the chains the tests write
            for name, value in pairs:
                local[name] |= self.labels(value, module, local)
        checkers = {name for name, value in pairs if _is_size_checker(value, names)}
        checkers |= {name for name, values in module.values.items()
                     if any(_is_size_checker(value, module.checkers) for value in values)}
        for node in ast.walk(function):
            if isinstance(node, (ast.Return, ast.Yield, ast.YieldFrom)):
                summary.returns |= self.labels(node.value, module, local)
            measured = [(kind, self.labels(expression, module, local), shape)
                        for kind, expressions, shape in _measured(node, checkers, names) for expression in expressions]
            callee = self.callee(node, module, local) if isinstance(node, ast.Call) else None
            if callee is not None:
                measured += [(f"{kind} (in {callee[1].name})", self.argument(node, callee, parameter, module, local),
                              shape) for kind, parameter, shape in sorted(self.summary(*callee).measures, key=str)]
            for kind, found, shape in measured:
                if REPOSITORY in found and DOCUMENT not in found and (shape is None or shape in found):
                    summary.hits.append((module.rel, function.name, node.lineno, kind))
                # a parameter measured: the shape asked of it, unless the function gives it that shape itself
                summary.measures |= {(kind.split(" (in ")[0], label[2:], None if shape in found else shape)
                                     for label in found if label.startswith("p:")}
        return summary

    def hits(self) -> list:
        """(the file, the function or "<module>", the line, the kind of measure) for every measure of the repository's
        own code"""
        found = []
        for module in self.modules.values():
            outside = ast.FunctionDef(name="<module>", args=ast.arguments(
                posonlyargs=[], args=[], kwonlyargs=[], kw_defaults=[], defaults=[]), body=module.loose,
                decorator_list=[], lineno=0)
            for function in (*module.functions.values(), outside):
                found += self.summary(module, function).hits
        return sorted(set(found))


def test_no_test_measures_a_file_of_the_repository_against_limits_of_its_own():
    search = Search(TESTS)
    # the search follows the real files: the conftest's name for the package is the repository's own code
    assert search.name(search.modules["conftest.py"], "SRC_PACKAGE") == {REPOSITORY}
    hits = search.hits()
    assert not hits, (
        "a test measures a file of the repository's own code with limits of its own, so it refuses an exception that "
        ".headrace/rules.yaml records; whether a file is within the limits is asked by tests/test_self_check.py alone "
        "(the designer's answer of 2026-12-06, section 4):\n"
        + "\n".join(f"  tests/{rel}:{line} {name}: {kind}" for rel, name, line, kind in hits))


HEAD = ("from pathlib import Path\nimport ast\nimport headrace\nfrom headrace import Headrace\n"
        "from headrace.checkers.size import SizeChecker\n"
        "ROOT = Path(__file__).resolve().parent.parent\nPACKAGE = Path(headrace.__file__).parent\n")
HELPER = ("from headrace.checkers.size import SizeChecker\n"
          "def _source(path):\n    return path.read_text(encoding='utf-8')\n"
          "def size_findings(path):\n"
          "    return sorted((v.severity, v.message) for v in SizeChecker({}).check(_source(path), file_path=str(path))\n"
          "                  if v.type == 'size')\n")
# Each form a size ledger has taken or can take: (the files of a tests directory, the hits expected: file, function,
# kind). The first four are the withdrawn assertions as they were written.
LEDGERS = {
    "the size check through a helper of another file, on a module of the package (the six split assertions)": ({
        "_split.py": HELPER,
        "test_a.py": HEAD + "from _split import size_findings\n"
        "def _path(module):\n    return PACKAGE / f'{module}.py'\n"
        "def test_a(module='core'):\n    assert size_findings(_path(module)) == []\n"},
        [("test_a.py", "test_a", "the size check (in size_findings)"),
         ("test_a.py", "test_a", "the size findings of a check (in size_findings)")]),
    "a count of lines against a number (tests/test_mcp_answer.py's)": ({
        "test_a.py": HEAD + "SERVER = ROOT / 'src' / 'headrace' / 'mcp_server.py'\n"
        "def test_a():\n    assert len(SERVER.read_text(encoding='utf-8').splitlines()) < 500\n"},
        [("test_a.py", "test_a", "a count of lines")]),
    "a table of counts made when the file is loaded, by a default (the withdrawn ledger of line counts)": ({
        "test_a.py": HEAD + "def line_counts(package=PACKAGE):\n"
        "    return {path.name: len(path.read_text().splitlines()) for path in sorted(package.rglob('*.py'))}\n"
        "COUNTS = line_counts()\n"
        "def test_a():\n    assert max(COUNTS.values()) <= 480\n"},
        [("test_a.py", "<module>", "a count of lines (in line_counts)")]),
    "the size check on every file of the package, the names from a loop (tests/test_self_size.py's)": ({
        "_split.py": HELPER,
        "test_a.py": HEAD + "import _split\n"
        "def test_a():\n    for path in sorted(PACKAGE.rglob('*.py')):\n"
        "        assert _split.size_findings(path) == [], path\n"},
        [("test_a.py", "test_a", "the size check (in size_findings)"),
         ("test_a.py", "test_a", "the size findings of a check (in size_findings)")]),
    "the size findings picked out of a whole check": ({
        "test_a.py": HEAD + "def test_a(tmp_path):\n"
        "    result = Headrace(str(tmp_path)).check_file(str(PACKAGE / 'core.py'))\n"
        "    assert [v for v in result.violations if v.type == 'size'] == []\n"},
        [("test_a.py", "test_a", "the size findings of a check")]),
    "the size check built in the test, the file from parametrize": ({
        "test_a.py": HEAD + "import pytest\nCHECKER = SizeChecker({'max_file_lines': 500})\n"
        "@pytest.mark.parametrize('path', sorted(PACKAGE.glob('*.py')))\n"
        "def test_a(path):\n    assert CHECKER.check_file_lines(path.read_text(), str(path)) == []\n"},
        [("test_a.py", "test_a", "the size check")]),
    "a count of line feeds of a module's source, the text from a fixture of the conftest": ({
        "conftest.py": "import inspect\nimport pytest\nimport headrace.core\n"
        "@pytest.fixture\ndef core_text():\n    return inspect.getsource(headrace.core)\n",
        "test_a.py": "LIMIT = 500\ndef test_a(core_text):\n    assert core_text.count('\\n') <= LIMIT\n"},
        [("test_a.py", "test_a", "a count of lines")]),
    "the lines of each function of a module against a number": ({
        "test_a.py": HEAD + "def test_a():\n"
        "    for node in ast.walk(ast.parse((PACKAGE / 'core.py').read_text())):\n"
        "        if isinstance(node, ast.FunctionDef):\n"
        "            assert node.end_lineno - node.lineno < 50, node.name\n"},
        [("test_a.py", "test_a", "a count of a function's lines")]),
    "a count of lines made in two steps, the lines kept in a name first": ({
        "test_a.py": HEAD + "SERVER = ROOT / 'src' / 'headrace' / 'mcp_server.py'\n"
        "def test_a():\n    lines = SERVER.read_text(encoding='utf-8').splitlines()\n    assert len(lines) < 500\n"},
        [("test_a.py", "test_a", "a count of lines")]),
    "the size check imported under another name": ({
        "test_a.py": HEAD + "from headrace.checkers.size import SizeChecker as S\n"
        "def test_a():\n    assert S({}).check((PACKAGE / 'core.py').read_text(), file_path='core.py') == []\n"},
        [("test_a.py", "test_a", "the size check")]),
}


def _hits_of(tmp_path, files) -> list:
    tests = tmp_path / "tests"
    tests.mkdir()
    for name, text in files.items():
        (tests / name).write_text(text, encoding="utf-8")
    return [(rel, name, kind) for rel, name, _, kind in Search(tests).hits()]


@pytest.mark.parametrize("form", sorted(LEDGERS))
def test_the_search_finds_each_form_of_a_size_ledger(tmp_path, form):
    files, expected = LEDGERS[form]
    assert _hits_of(tmp_path, files) == expected


# What a test may do: each measures no file of the repository's own code
NOT_LEDGERS = {
    "the size check on an example the test writes, to hold a document's sentence": {
        "test_a.py": HEAD + "def test_a():\n"
        "    message = SizeChecker({'max_file_lines': 500}).check_file_lines('x\\n' * 501, 'a.py')[0].message\n"
        "    assert message in (ROOT / 'CONFIG.md').read_text(encoding='utf-8')\n"},
    "the lines of a document, its name in the expression or in a table": {
        "test_a.py": HEAD + "DOCUMENTS = ('README.md', 'CONFIG.md')\n"
        "def _text(*parts):\n    return ROOT.joinpath(*parts).read_text(encoding='utf-8')\n"
        "def test_a():\n    assert len(_text('docs', 'API.md').splitlines()) > 10\n"
        "    for name in DOCUMENTS:\n        assert len((ROOT / name).read_text().splitlines()) > 10\n"},
    "the size findings of a project the test writes, the program run from the repository": {
        "test_a.py": HEAD + "import subprocess, sys, json\ndef test_a(tmp_path):\n"
        "    (tmp_path / 'a.py').write_text('x = 1\\n' * 501)\n"
        "    env = {'PYTHONPATH': str(ROOT / 'src')}\n"
        "    out = subprocess.run([sys.executable, '-m', 'headrace', 'check', '.', '--format', 'json'], cwd=tmp_path,\n"
        "                         env=env, capture_output=True, text=True).stdout\n"
        "    assert [v for v in json.loads(out)['violations'] if v['type'] == 'size']\n"},
    "the default limits read to hold a sentence, no file measured": {
        "test_a.py": HEAD + "from headrace.config_size import _DEFAULT_LIMITS\ndef test_a():\n"
        "    assert tuple(_DEFAULT_LIMITS.values()) == (500, 50, 20)\n"
        "    assert '500 lines per file' in (ROOT / 'README.md').read_text(encoding='utf-8')\n"},
    "a position in a text of the package given as a line number": {
        "test_a.py": HEAD + "def test_a():\n    text = (PACKAGE / 'core.py').read_text()\n"
        "    assert text.count('\\n', 0, text.index('def ')) >= 0\n"},
    "the length of each line of a module of the package": {
        "test_a.py": HEAD + "def test_a():\n    for line in (PACKAGE / 'core.py').read_text().splitlines():\n"
        "        assert len(line) <= 120\n"},
}


@pytest.mark.parametrize("form", sorted(NOT_LEDGERS))
def test_the_search_leaves_what_measures_no_file_of_the_repository(tmp_path, form):
    assert _hits_of(tmp_path, NOT_LEDGERS[form]) == []
