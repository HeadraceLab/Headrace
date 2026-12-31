"""Review round 7, T-2: user-facing string literals in the package contain no CJK text and no words run together.

This walks the syntax tree of every module in src/headrace and checks every string literal that is
not a docstring; for f-strings only the fixed parts are checked (interpolations are known only at run
time). Docstrings and comments are out of scope for this round.

It also lists a few spellings made only of English words run together ("namingconvention", "checkpassed"
and so on); they must not appear in string literals either.
"""
import ast
import re
from pathlib import Path
from typing import List, Set, Tuple

import headrace

CJK = re.compile("[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")
# English words run together with a missing space
ASCII_RESIDUE = ("namingconvention", "namingrules", "rulesconfig", "checkpassed", "checkfailed", "projectPath",
                 "filePath", "configfile", "codearchitecture", "architecturecheck", "projectarchitecture",
                 "projectdependency", "dependencyedges")
PACKAGE_DIR = Path(headrace.__file__).resolve().parent


def _docstring_nodes(tree: ast.AST) -> Set[int]:
    """Docstring nodes of modules, classes and functions (the first statement of the body is a string constant)"""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) \
                    and isinstance(first.value.value, str):
                found.add(id(first.value))
    return found


def string_literals(source: str) -> List[Tuple[int, str]]:
    """String literals in the source that are not docstrings: (line number, text). The fixed parts of f-strings appear as Constant nodes and are returned too."""
    tree = ast.parse(source)
    docstrings = _docstring_nodes(tree)
    return [(node.lineno, node.value) for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings]


def cjk_literals(source: str) -> List[Tuple[int, str]]:
    return [(line, text) for line, text in string_literals(source) if CJK.search(text)]


def residue_literals(source: str) -> List[Tuple[int, str]]:
    return [(line, text) for line, text in string_literals(source) if any(w in text for w in ASCII_RESIDUE)]


def _sources(root: Path):
    return sorted(root.rglob("*.py"))


def scan(root: Path, finder) -> List[str]:
    problems = []
    for path in _sources(root):
        for line, text in finder(path.read_text(encoding="utf-8")):
            problems.append(f"{path.relative_to(root).as_posix()}:{line}: {text!r}")
    return problems


# ---------- The detector itself ----------
# The sample sources below are built with escapes, so this file itself stays free of CJK text

def test_detector_checks_plain_and_fstring_literals_but_not_docstrings():
    source = '''"""module docstring \u6f22 is skipped"""
import os


class A:
    """class docstring \u6f22 is skipped"""

    def f(self, name, width):
        """function docstring \u6f22 is skipped"""
        plain = "file \u6f22 exists"
        joined = f"function {name} \u6f22"
        spec = f"{name:>{width}}\u6f22"
        later = "plain text"
        "a string that is not the first statement is checked too\uff1a"
        concat = ("first half \u6f22" "Suggestion")
        return plain, joined, spec, later, concat


async def g():
    """async function docstring \u6f22 is skipped"""
    return f"{1} \u6f22"
'''
    found = {text for _, text in cjk_literals(source)}
    assert found == {"file \u6f22 exists", " \u6f22", "\u6f22", "a string that is not the first statement is checked too\uff1a",
                     "first half \u6f22Suggestion"}, found


def test_detector_reports_line_numbers():
    source = 'x = 1\ny = "plain"\nz = f"a{x}b \u6f22 c"\n'
    assert cjk_literals(source) == [(3, "b \u6f22 c")]


def test_residue_detector_finds_ascii_only_residue():
    source = 'a = "checkfailed: x"\nb = "<h2>namingrules</h2>"\nc = "plain"\n'
    assert [line for line, _ in residue_literals(source)] == [1, 2]


# ---------- Package sources ----------

def test_package_sources_are_found():
    names = {p.relative_to(PACKAGE_DIR).as_posix() for p in _sources(PACKAGE_DIR)}
    assert {"cli.py", "core.py", "checkers/naming.py", "tools/check_tools.py"} <= names


def test_no_string_literal_contains_cjk_text():
    problems = scan(PACKAGE_DIR, cjk_literals)
    assert not problems, "string literals with CJK text (%d in total):\n%s" % (len(problems), "\n".join(problems))


def test_no_string_literal_contains_ascii_residue():
    problems = scan(PACKAGE_DIR, residue_literals)
    assert not problems, "words run together in string literals:\n" + "\n".join(problems)
