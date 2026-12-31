"""Below the Python floor (requires-python), nothing is left behind: the comments of the package name no older Python
version, the skip reasons of the tests name none either, and the standard-library module names come from the
interpreter (sys.stdlib_module_names, present on every supported version) rather than from an embedded table."""
import ast
import io
import re
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "src" / "headrace"
# A Python version such as 3.9; a size such as "3.1 MB" is not one
VERSION = re.compile(r"(?<![\w.])3\.(\d+)(?!\w|\s*[KMG]B\b)")


def _floor_minor() -> int:
    m = re.search(r'^requires-python\s*=\s*">=3\.(\d+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"),
                  re.MULTILINE)
    assert m
    return int(m.group(1))


def _below_floor(text: str) -> bool:
    return any(int(m.group(1)) < _floor_minor() for m in VERSION.finditer(text))


def test_the_pattern_tells_versions_from_sizes():
    assert [m.group(0) for m in VERSION.finditer("Python 3.9, 3.9/3.10, 3.9-3.11, about 3.1 MB, 3.13")] == [
        "3.9", "3.9", "3.10", "3.9", "3.11", "3.13"]


def test_package_comments_name_no_python_below_the_floor():
    found = []
    for path in sorted(PKG.rglob("*.py")):
        source = path.read_text(encoding="utf-8")
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.COMMENT and _below_floor(token.string):
                found.append(f"{path.relative_to(ROOT)}:{token.start[0]}: {token.string}")
    assert found == []


def test_skip_reasons_of_the_tests_name_no_python_below_the_floor():
    found = []
    for path in sorted((ROOT / "tests").glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            for keyword in node.keywords:
                value = keyword.value
                if (keyword.arg == "reason" and isinstance(value, ast.Constant) and isinstance(value.value, str)
                        and _below_floor(value.value)):
                    found.append(f"{path.name}:{value.lineno}: {value.value}")
    assert found == []


def test_standard_library_names_come_from_the_interpreter():
    from headrace.sync import ImportResolver
    assert ImportResolver.stdlib_modules() == frozenset(sys.stdlib_module_names)
    # ImportResolver lives in resolution.py since the size-debt split; sync.py re-exports it
    for module in ("sync.py", "resolution.py"):
        source = (PKG / module).read_text(encoding="utf-8")
        assert "_PY39_STDLIB" not in source and "getattr(sys, \"stdlib_module_names\"" not in source, module


# Test modules that record the history of fixes for interpreters below the floor (a bug of the old fnmatch, the
# CHANGELOG entries of earlier versions) or guard the floor itself: their mentions of older versions are on purpose
HISTORY_TESTS = {"test_old_issue_fixes.py", "test_code_fixes_docs.py", "test_config_doc_accuracy.py",
                 "test_python_compat.py", "test_python_floor_comments.py", "test_python_floor_mentions.py"}


# In the tests, a version is also told apart from a time or count such as "3.8 → 20.4 ms" or "3.03 million"
TEST_VERSION = re.compile(r"(?<![\w.])3\.([1-9]\d?)(?!\w|\.\d|\s*(?:[KMG]B\b|ms\b|→|million\b))")


def _test_below_floor(text: str) -> bool:
    return any(int(m.group(1)) < _floor_minor() for m in TEST_VERSION.finditer(text))


def test_the_test_pattern_tells_versions_from_times_and_counts():
    assert [m.group(0) for m in TEST_VERSION.finditer("on 3.9/3.10, 3.8 → 20.4 ms, 3.03 million, 3.1 MB, 3.13")] == [
        "3.9", "3.10", "3.13"]


def _test_modules():
    return [path for path in sorted((ROOT / "tests").glob("*.py")) if path.name not in HISTORY_TESTS]


def test_test_comments_and_docstrings_name_no_python_below_the_floor():
    found = []
    for path in _test_modules():
        source = path.read_text(encoding="utf-8")
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.COMMENT and _test_below_floor(token.string):
                found.append(f"{path.name}:{token.start[0]}: {token.string}")
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                doc = ast.get_docstring(node, clean=False)
                if doc and _test_below_floor(doc):
                    found.append(f"{path.name}:{getattr(node, 'lineno', 1)}: docstring")
    assert found == []


def _dead_version_check(node, floor: int) -> bool:
    """Whether node compares sys.version_info with (3, minor) for a minor at or below the floor, where the outcome is
    the same on every supported interpreter (>= and < (3, floor) included)"""
    if not (isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.left, ast.Attribute)
            and node.left.attr == "version_info"):
        return False
    right = node.comparators[0]
    if not (isinstance(right, ast.Tuple) and len(right.elts) == 2
            and all(isinstance(e, ast.Constant) and isinstance(e.value, int) for e in right.elts)):
        return False
    major, minor = (e.value for e in right.elts)
    op = node.ops[0]
    if major != 3:
        return False
    if isinstance(op, (ast.GtE, ast.Lt)):
        return minor <= floor
    return minor < floor


def test_tests_have_no_branches_for_python_below_the_floor():
    floor = _floor_minor()
    found = []
    for path in _test_modules():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if _dead_version_check(node, floor):
                found.append(f"{path.name}:{node.lineno}")
    assert found == []


def test_dead_version_check_tells_live_checks_apart():
    floor = _floor_minor()
    def expr(text):
        return ast.parse(text, mode="eval").body
    assert _dead_version_check(expr(f"sys.version_info >= (3, {floor})"), floor)
    assert _dead_version_check(expr(f"sys.version_info < (3, {floor})"), floor)
    assert not _dead_version_check(expr(f"sys.version_info >= (3, {floor + 1})"), floor)
    assert not _dead_version_check(expr(f"sys.version_info < (3, {floor + 1})"), floor)
