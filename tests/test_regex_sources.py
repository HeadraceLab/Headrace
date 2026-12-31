"""No regular expression is built from text that is not a constant of the program outside the places listed beside this
test (line R-D of the repair of 2026-12-12, ruling C7: the deterministic class guard).

A regex the repository writes is admitted and run in one place, headrace.repository_regex (a child with a time limit,
or a refusal of the shapes that backtrack); a glob of the repository is matched without regular expressions. This
guard reads every module of src/headrace with `ast` and finds each call of re.compile, re.match, re.search,
re.fullmatch, re.sub, re.subn, re.split, re.findall and re.finditer inside a function whose pattern is not a constant:
a string literal, a name bound at the module's top level and not in the function, a + or % of constants, an f-string
of constants, a conditional expression of two constants, or re.escape(...) (whatever it is given, its result matches only itself). Calls at a module's top level
run at import, before any repository text exists, and are no sites. Every site is listed in
_regex_sources_allowed.json, one entry per site, with its reason; a function with a site that is not listed fails, and
so does a listed function that holds no site any more, or one whose number of sites differs from its entries.

Blind to it: a pattern passed through a variable of another name for re (import re as r), a compiled pattern's own
methods (already compiled: what matters is where it was compiled), and a constant built at run time from constants
(listed, with its reason, as a site).
"""
import ast
import json
from collections import Counter
from pathlib import Path

import headrace

PACKAGE = Path(headrace.__file__).resolve().parent
ALLOWED = Path(__file__).with_name("_regex_sources_allowed.json")
FUNCTIONS = {"compile", "match", "search", "fullmatch", "sub", "subn", "split", "findall", "finditer"}


def _module_names(tree):
    names = set()
    for node in tree.body:
        targets = []
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
            targets = [node.target]
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
        for target in targets:
            for sub in ast.walk(target):
                if isinstance(sub, ast.Name):
                    names.add(sub.id)
    return names


def _local_names(function):
    names = {arg.arg for arg in ast.walk(function.args) if isinstance(arg, ast.arg)}
    for node in ast.walk(function):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
    return names


def _constant(node, module_names, local_names) -> bool:
    if isinstance(node, ast.Constant):
        return isinstance(node.value, (str, bytes))
    if isinstance(node, ast.Name):
        return node.id in module_names and node.id not in local_names
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
        return _constant(node.left, module_names, local_names) and _constant(node.right, module_names, local_names)
    if isinstance(node, ast.IfExp):
        return _constant(node.body, module_names, local_names) and _constant(node.orelse, module_names, local_names)
    if isinstance(node, ast.JoinedStr):
        return all(_constant(value.value if isinstance(value, ast.FormattedValue) else value, module_names,
                             local_names) for value in node.values)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "escape" and \
            isinstance(node.func.value, ast.Name) and node.func.value.id == "re":
        return True
    return False


def _pattern_argument(call):
    if call.args:
        return call.args[0]
    return next((keyword.value for keyword in call.keywords if keyword.arg == "pattern"), None)


def regex_sites(package=PACKAGE):
    """Counter of (module, function) -> the number of re calls in the function whose pattern is not a constant"""
    sites = Counter()
    for path in sorted(package.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        module_names = _module_names(tree)
        module = path.relative_to(package).as_posix()

        def visit(node, qualified, local_names):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    name = f"{qualified}.{child.name}" if qualified else child.name
                    visit(child, name, (local_names or set()) | _local_names(child))
                elif isinstance(child, ast.ClassDef):
                    visit(child, f"{qualified}.{child.name}" if qualified else child.name, local_names)
                else:
                    if (isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute)
                            and child.func.attr in FUNCTIONS and isinstance(child.func.value, ast.Name)
                            and child.func.value.id == "re" and local_names is not None):
                        pattern = _pattern_argument(child)
                        if pattern is not None and not _constant(pattern, module_names, local_names):
                            sites[(module, qualified)] += 1
                    visit(child, qualified, local_names)
        # local_names is None at the module's top level (import time: no site); a function or a lambda at any depth,
        # under an if, a try or a with included, is visited with its own names (the look at rd2, L3)
        def top_level(node):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    visit(child, child.name, _local_names(child))
                elif isinstance(child, ast.ClassDef):
                    visit(child, child.name, set())
                elif isinstance(child, ast.Lambda):
                    visit(child, "<lambda>", _local_names(child))
                else:
                    top_level(child)
        top_level(tree)
    return sites


def _allowed():
    data = json.loads(ALLOWED.read_text(encoding="utf-8"))
    return Counter((entry["module"], entry["function"]) for entry in data["entries"]), data


def test_every_entry_has_a_reason():
    _, data = _allowed()
    assert data["entries"] and all(isinstance(entry.get("reason"), str) and entry["reason"].strip()
                                   for entry in data["entries"])


def test_no_pattern_is_built_from_text_that_is_not_a_constant_outside_the_listed_places():
    """A regex compiled from the repository's text outside the one place (a glob translated to a regex, an R regex
    compiled where it is read) fails here until it is listed with its reason. Mutant: a translator of globs to
    regexes added back"""
    found, _ = _allowed()
    sites = regex_sites()
    missing = {site: count for site, count in sites.items() if found.get(site, 0) < count}
    stale = {site: count for site, count in found.items() if sites.get(site, 0) < count}
    assert not missing, f"not listed in {ALLOWED.name}: {missing}"
    assert not stale, f"listed but no such site any more: {stale}"


def test_the_finder_finds_what_it_should(tmp_path):
    """The finder itself: a parameter, a local and an attribute are sites; a literal, a module constant, a + of
    them, re.escape and the module's top level are not"""
    (tmp_path / "m.py").write_text(
        "import re\n"
        "TOP = 'a'\n"
        "re.compile(TOP + 'b')\n"
        "def f(text, self=None):\n"
        "    local = text\n"
        "    re.compile(text)\n"
        "    re.search(local, 'x')\n"
        "    re.match(self.pattern, 'x')\n"
        "    re.compile('lit')\n"
        "    re.compile(TOP + r'\\w')\n"
        "    re.compile(re.escape(text))\n"
        "    re.fullmatch(f'{TOP}x', 'y')\n"
        "    re.search('a' if text else TOP, 'y')\n"
        "class C:\n"
        "    def g(self, glob):\n"
        "        return re.compile(glob)\n", encoding="utf-8")
    assert regex_sites(tmp_path) == Counter({("m.py", "f"): 3, ("m.py", "C.g"): 1})


def test_the_finder_finds_functions_defined_under_a_statement_and_lambdas(tmp_path):
    """The look at rd2, L3: a function defined under a top-level if, try or with, and a lambda at the module's top
    level, are run later with text that is not a constant: sites too. Mutant: only the module's own top-level
    functions and classes visited"""
    (tmp_path / "m.py").write_text(
        "import re\n"
        "import contextlib\n"
        "if True:\n"
        "    def f(text):\n"
        "        return re.compile(text)\n"
        "try:\n"
        "    def g(text):\n"
        "        return re.search(text, 'x')\n"
        "except ImportError:\n"
        "    pass\n"
        "with contextlib.suppress(Exception):\n"
        "    def h(text):\n"
        "        return re.match(text, 'x')\n"
        "k = lambda text: re.compile(text)\n"
        "re.compile('top')\n", encoding="utf-8")
    assert regex_sites(tmp_path) == Counter({("m.py", "f"): 1, ("m.py", "g"): 1, ("m.py", "h"): 1,
                                             ("m.py", "<lambda>"): 1})


def _repeats_inside_a_repeat(items, inside=False) -> bool:
    """Whether a parsed regex holds a repetition inside a repetition (any bound)"""
    from _regex_shape import _REPEATS, _c
    for op, av in items:
        if op in _REPEATS:
            if inside or _repeats_inside_a_repeat(av[2], True):
                return True
        elif op is _c.SUBPATTERN and _repeats_inside_a_repeat(av[-1], inside):
            return True
        elif op is _c.BRANCH and any(_repeats_inside_a_repeat(branch, inside) for branch in av[1]):
            return True
        elif op in (_c.ASSERT, _c.ASSERT_NOT) and _repeats_inside_a_repeat(av[1], inside):
            return True
    return False


def test_the_kind_prefixes_of_the_table_of_languages_are_read_in_one_pass():
    """The reason of the entry of checkers/dependency_packages.py, _DependencyPackages._matches: its pattern is a
    family row's package_kind_prefix, which the table of languages writes, tried once from the start of an import
    name (re.match). That is one pass as long as no prefix holds a repetition inside a repetition or two repetitions
    that compete for one character. Mutant: Swift's prefix written with two runs, [^:]*[^:]*:"""
    from _regex_shape import _sre_parse, competing
    from headrace.language_table import FAMILY_ROW
    prefixes = {name: row.package_kind_prefix for name, row in FAMILY_ROW.items()
                if row.package_kind_prefix is not None}
    assert prefixes, "no family row has a package_kind_prefix: the entry of _matches is stale"
    for name, prefix in prefixes.items():
        assert not competing(prefix), (name, prefix)
        assert not _repeats_inside_a_repeat(list(_sre_parse.parse(prefix))), (name, prefix)
    assert competing("[^:]*[^:]*:") and _repeats_inside_a_repeat(list(_sre_parse.parse("(?:a+,)*:")))
