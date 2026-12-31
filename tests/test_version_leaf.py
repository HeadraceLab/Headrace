"""The version constant lives in a leaf module, headrace/_version.py, that imports nothing: the package re-exports it,
and every module of the package that reads it imports it from the leaf, so reading the version never imports the
package's __init__.py (whose own imports would otherwise close a file cycle through the reader)."""
import ast
from pathlib import Path

import headrace

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"
LEAF = SRC / "_version.py"


def _tree(path):
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def test_the_version_lives_in_a_leaf_module():
    """_version.py holds a docstring and the one assignment of a string literal to __version__, and imports nothing"""
    body = _tree(LEAF).body
    assert isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
    assignments = body[1:]
    assert len(assignments) == 1 and isinstance(assignments[0], ast.Assign), ast.dump(_tree(LEAF))
    (target,) = assignments[0].targets
    assert isinstance(target, ast.Name) and target.id == "__version__"
    assert isinstance(assignments[0].value, ast.Constant) and isinstance(assignments[0].value.value, str)


def test_the_package_re_exports_the_version():
    """__init__.py imports __version__ from the leaf, assigns no version of its own, and lists it in __all__"""
    tree = _tree(SRC / "__init__.py")
    assert any(isinstance(node, ast.ImportFrom) and node.level == 1 and node.module == "_version"
               and [alias.name for alias in node.names] == ["__version__"] for node in tree.body)
    assert not [node for node in ast.walk(tree) if isinstance(node, (ast.Assign, ast.AnnAssign))
                and any(isinstance(t, ast.Name) and t.id == "__version__"
                        for t in (node.targets if isinstance(node, ast.Assign) else [node.target]))]
    from headrace import _version
    assert headrace.__version__ == _version.__version__
    assert "__version__" in headrace.__all__


def _reads_from_the_package(node, path):
    """from . import __version__ (or from headrace / from .. import it): the version taken from a package __init__.py"""
    if not isinstance(node, ast.ImportFrom) or "__version__" not in [alias.name for alias in node.names]:
        return False
    depth = len(path.relative_to(SRC).parts) - 1  # the dots that lead from this file to the headrace package
    return node.module == "headrace" or (node.level == depth + 1 and node.module is None)


def _reads_from_the_leaf(node, path):
    depth = len(path.relative_to(SRC).parts) - 1
    return (isinstance(node, ast.ImportFrom) and "__version__" in [alias.name for alias in node.names]
            and ((node.level == depth + 1 and node.module == "_version") or node.module == "headrace._version"))


def test_every_reader_imports_the_version_from_the_leaf():
    """Every module of the package that uses the name __version__ imports it from the leaf, and none imports it from
    the package"""
    readers = []
    for path in sorted(SRC.rglob("*.py")):
        if path in (LEAF, SRC / "__init__.py"):
            continue
        tree = _tree(path)
        assert not [node for node in ast.walk(tree) if _reads_from_the_package(node, path)], path
        if any(isinstance(node, ast.Name) and node.id == "__version__" for node in ast.walk(tree)):
            assert any(_reads_from_the_leaf(node, path) for node in ast.walk(tree)), path
            readers.append(path.relative_to(SRC).as_posix())
    assert {"cli.py", "mcp_server.py", "sync_graph.py"} <= set(readers), readers
