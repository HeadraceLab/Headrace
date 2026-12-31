"""
test_python_compat.py -- headrace declares python_requires >= 3.10, so
no module may rely on Python 3.12-only f-string syntax (PEP 701), and the
text the tool prints names only supported Python versions.
Written test-first (2026-10-20; the floor moved to 3.10 in 0.1.1).
"""

import ast
import io
import re
import tokenize
from pathlib import Path

PKG = Path(__file__).resolve().parents[1] / "src" / "headrace"
PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


def _py312_only_fstring_lines(path):
    src = path.read_text(encoding="utf-8", errors="replace")
    if not hasattr(tokenize, "FSTRING_START"):
        compile(src, str(path), "exec")
        return []
    toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
    quotes, lines = [], []
    for tok in toks:
        if tok.type == tokenize.FSTRING_START:
            quotes.append(tok.string.lstrip("fFrRbBuU"))
        elif tok.type == tokenize.FSTRING_END:
            quotes.pop()
        elif quotes and tok.type == tokenize.STRING:
            outer = quotes[-1]
            if "\\" in tok.string or (len(outer) == 1 and tok.string.lstrip("fFrRbBuU").startswith(outer)):
                lines.append(tok.start[0])
    return lines


def test_no_python_312_only_fstring_syntax():
    bad = {p.relative_to(PKG).as_posix(): _py312_only_fstring_lines(p)
           for p in PKG.rglob("*.py") if "__pycache__" not in p.parts}
    bad = {k: v for k, v in bad.items() if v}
    assert bad == {}, f"python_requires promises older interpreters, but these need 3.12: {bad}"


def test_python_requires_matches_supported_floor():
    text = PYPROJECT.read_text(encoding="utf-8")
    match = re.search(r'^requires-python\s*=\s*"([^"]+)"', text, re.MULTILINE)
    assert match and match.group(1) == ">=3.10", "declare the floor that is supported and tested (3.10)"
    for old in ("3.8", "3.9"):
        assert f"Programming Language :: Python :: {old}\"" not in text


SUPPORTED_FLOOR_MINOR = 10
# A Python version inside text that mentions Python, for example "on Python 3.10" or "(Python 3.10 or 3.11)"
VERSION_IN_TEXT = re.compile(r"(?<![\w.])3\.(\d+)(?![\w.])")


def _docstring_nodes(tree):
    nodes = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                nodes.add(id(first.value))
    return nodes


def _old_versions_in_runtime_text(path):
    """(line, text) of the string literals (docstrings excluded) that mention Python and name a version below the
    supported floor: such text reaches users through messages, suggestions and tool output."""
    tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
    docstrings = _docstring_nodes(tree)
    hits = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
            if "Python" in node.value and any(int(m) < SUPPORTED_FLOOR_MINOR for m in VERSION_IN_TEXT.findall(node.value)):
                hits.append((node.lineno, node.value[:80]))
    return hits


def test_runtime_text_names_only_supported_pythons():
    bad = {p.relative_to(PKG).as_posix(): _old_versions_in_runtime_text(p)
           for p in PKG.rglob("*.py") if "__pycache__" not in p.parts}
    bad = {k: v for k, v in bad.items() if v}
    assert bad == {}, f"output text names a Python version below 3.{SUPPORTED_FLOOR_MINOR}: {bad}"
