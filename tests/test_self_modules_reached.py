"""Every module of the package is reached by the tests (the designer's answer of 2026-12-06, section 5, reading
(iii)): "a module counts when it is reachable through the package's own imports from a module a test file imports".

The question is whether the suite reaches a module, not whether a test file is named after it: the suite is
organised by behaviour, and most modules are run through the module that imports them (a hub) or through the command
line. So the test has no list. It "fails for a new module that nothing imports and for a module reached only by a
product module that no test reaches".

How it reads, by the syntax trees alone (nothing is imported or run):

- A test file is a file tests/**/test_*.py. It imports a module by `import headrace.x`, `from headrace.x import ...` or
  `from headrace import x`; and a test file that runs `python -m headrace` (the strings "-m" and the name, one after the
  other in a list) reaches what that runs, `headrace.__main__`.
- From each module so reached, the package's own imports are followed, absolute and relative; importing `headrace.a.b`
  imports the packages `headrace` and `headrace.a` (their `__init__`) too.
- An import counts at any depth of a file: one inside a function counts like one at the top. On 2026-12-06, 13 modules
  are reached only through an import inside a function of the package.

What it does not ask: whether a line of the module is run (the suite under coverage, once per release, is the
designer's wish row for that); whether a module named only as a string (importlib) is loaded."""
import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = "headrace"


def modules(src: Path) -> dict:
    """The dotted name of every module below src/headrace with its file; a package has its own name (its __init__)"""
    found = {}
    for path in sorted((src / PACKAGE).rglob("*.py")):
        parts = path.relative_to(src).with_suffix("").parts
        found[".".join(parts[:-1] if parts[-1] == "__init__" else parts)] = path
    return found


def _run_as_a_program(node) -> list:
    """The names a list or tuple runs with `python -m`: each of its strings that follows its string "-m" directly"""
    if not isinstance(node, (ast.List, ast.Tuple)):
        return []
    strings = [element.value if isinstance(element, ast.Constant) else None for element in node.elts]
    return [name for flag, name in zip(strings, strings[1:]) if flag == "-m" and isinstance(name, str)]


def imported(text: str, known, package: tuple = ()) -> set:
    """The modules of known that a file's syntax tree imports, at any depth of the file, with every package above
    each. package: the dotted package the file is in, for its relative imports (a test file is in none)"""
    names = set()
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            targets = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level - 1 > len(package) or (node.level and not package):
                continue
            base = [*package[:len(package) - (node.level - 1)], *filter(None, [node.module])] if node.level else [
                node.module]
            targets = [".".join(base)] + [".".join([*base, alias.name]) for alias in node.names]
        else:
            targets = [f"{name}.__main__" if f"{name}.__main__" in known else name for name in _run_as_a_program(node)]
        for target in targets:
            parts = target.split(".")
            names.update(".".join(parts[:end]) for end in range(1, len(parts) + 1))
    return names & set(known)


def _package_of(name: str, path: Path) -> tuple:
    parts = tuple(name.split("."))
    return parts if path.name == "__init__.py" else parts[:-1]


def reached(src: Path, tests: Path) -> set:
    """The modules below src/headrace that a test file imports, and those the package's own imports reach from them"""
    known = modules(src)
    pending = set()
    for path in sorted(tests.rglob("test_*.py")):
        pending |= imported(path.read_text(encoding="utf-8"), known)
    found = set()
    while pending:
        name = pending.pop()
        found.add(name)
        pending |= imported(known[name].read_text(encoding="utf-8"), known, _package_of(name, known[name])) - found
    return found


def test_every_module_of_the_package_is_reached_from_a_module_a_test_file_imports():
    known = modules(ROOT / "src")
    found = reached(ROOT / "src", ROOT / "tests")
    assert {PACKAGE, f"{PACKAGE}.core"} <= found  # the reader reads the real tree
    assert sorted(set(known) - found) == [], (
        "no test file reaches these modules: none imports them, and no module a test file imports does (through the "
        "package's own imports, at any depth). Write the test of what the module does, or look at whether the module "
        "that imports it is itself reached")


def _tree(root: Path, files: dict) -> tuple:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root / "src", root / "tests"


BASE = {"src/headrace/__init__.py": "", "src/headrace/hub.py": "from . import part\n", "src/headrace/part.py": "",
        "tests/test_hub.py": "from headrace import hub\n"}
# What a tree holds beside BASE, and the modules no test reaches in it
TREES = {
    "a module reached through the module a test file imports": ({}, []),
    "a new module that nothing imports": ({"src/headrace/orphan.py": "import os\n"}, ["headrace.orphan"]),
    "a module reached only by a module that no test reaches": (
        {"src/headrace/mid.py": "from .leaf import NAME\n", "src/headrace/leaf.py": "NAME = 1\n"},
        ["headrace.leaf", "headrace.mid"]),
    "an import inside a function counts": (
        {"src/headrace/part.py": "def late():\n    from .deep import leaf\n    return leaf\n",
         "src/headrace/deep/__init__.py": "", "src/headrace/deep/leaf.py": "", "src/headrace/deep/other.py": ""},
        ["headrace.deep.other"]),
    "a module named only by a helper of the tests, or only as a string, is not reached": (
        {"src/headrace/helped.py": "", "src/headrace/named.py": "",
         "tests/_helper.py": "import headrace.helped\n",
         "tests/test_named.py": "import importlib\nimportlib.import_module('headrace.named')\n"},
        ["headrace.helped", "headrace.named"]),
    "python -m headrace run by a test file reaches __main__ and what it imports": (
        {"src/headrace/__main__.py": "from .cli import main\n", "src/headrace/cli.py": "def main(): pass\n",
         "src/headrace/tool/__main__.py": "", "src/headrace/tool/__init__.py": "",
         "tests/test_run.py": "import subprocess, sys\nsubprocess.run([sys.executable, '-m', 'headrace', 'check'])\n"},
        ["headrace.tool", "headrace.tool.__main__"]),
    "the forms of an import, absolute and relative, with the packages above": (
        {"src/headrace/a/__init__.py": "", "src/headrace/a/b.py": "from .. import c\nfrom ..d import NAME\nfrom . import e\n",
         "src/headrace/c.py": "import headrace.f.g\n", "src/headrace/d.py": "NAME = 1\n", "src/headrace/a/e.py": "",
         "src/headrace/f/__init__.py": "", "src/headrace/f/g.py": "", "src/headrace/f/h.py": "",
         "tests/conformance/test_deep.py": "from headrace.a.b import x\n"},
        ["headrace.f.h"]),
}


@pytest.mark.parametrize("tree", sorted(TREES))
def test_a_module_is_reached_through_the_package_s_own_imports_from_a_test_file(tmp_path, tree):
    files, unreached = TREES[tree]
    src, tests = _tree(tmp_path, {**BASE, **files})
    assert sorted(set(modules(src)) - reached(src, tests)) == unreached
