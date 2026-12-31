"""The checks of the Headrace class (guard_checks.py): the mixin _HeadraceChecks holds the methods that docs/API.md
documents under "Checks", moved out of guard.py unchanged, and Headrace keeps each of them through its bases with the
same signature and docstring (self-compliance design E-rest, the Headrace section). assert_mixin is shared with the
tests of guard_analysis and guard_sync. The behaviour tests run on a small project."""
import ast
import inspect
from pathlib import Path

from headrace import Headrace, guard_checks

GUARD = Path(__file__).resolve().parent.parent / "src" / "headrace" / "guard.py"

METHODS = ("normalize_path", "make_result", "skipped_checks", "_skipped_checks_and_skips", "is_gitignored", "in_scope", "left_out", "check_new_code",
           "check_file", "check_bytes", "check_naming", "naming_skips", "set_violation_callback", "_notify_violation",
           "check_file_incremental", "auto_check")


def _own_definitions() -> set:
    """The names Headrace defines in its own body in guard.py"""
    tree = ast.parse(GUARD.read_text(encoding="utf-8"))
    body = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Headrace").body
    return {node.name for node in body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}


def assert_mixin(mixin, methods):
    """The mixin is a base of Headrace and defines exactly the methods; Headrace defines none of them itself, and each is
    found on Headrace as the mixin's own function"""
    assert mixin in Headrace.__mro__
    assert {name for name, value in vars(mixin).items() if inspect.isfunction(value)} == set(methods)
    assert not _own_definitions() & set(methods)
    for name in methods:
        assert inspect.getattr_static(Headrace, name) is vars(mixin)[name]
        assert vars(mixin)[name].__qualname__ == f"{mixin.__name__}.{name}"


def _guard(tmp_path):
    (tmp_path / "a.py").write_text("def ok():\n    return 1\n", encoding="utf-8")
    (tmp_path / "ignored.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / ".gitignore").write_text("ignored.py\n", encoding="utf-8")
    return Headrace(str(tmp_path))


def _verdict(result):
    return result.file, result.go_ahead, result.risk_score, result.risk_level, result.violations


def test_the_mixin_holds_the_checks():
    """Planted change: auto_check left out of the mixin's bases or renamed"""
    assert_mixin(guard_checks._HeadraceChecks, METHODS)


def test_every_violation_of_new_code_goes_to_the_callback(tmp_path):
    """Planted change: check_new_code does not notify the callback"""
    guard, seen = _guard(tmp_path), []
    guard.set_violation_callback(seen.append)
    result = guard.check_new_code("b.py", "def BadName():\n    return 1\n")
    assert seen == result.violations
    assert "function name 'BadName' does not follow the naming convention" in [v.message for v in seen]


def test_a_callback_that_raises_does_not_stop_the_check(tmp_path):
    """Planted change: the callback's exception passed on"""
    guard = _guard(tmp_path)

    def fail(violation):
        raise RuntimeError(violation.message)

    guard.set_violation_callback(fail)
    assert guard.check_new_code("b.py", "def BadName():\n    return 1\n").violations


def test_the_aliases_give_what_they_name(tmp_path):
    guard = _guard(tmp_path)
    code = "def BadName():\n    return 1\n"
    assert _verdict(guard.auto_check("b.py", code)) == _verdict(guard.check_new_code("b.py", code))
    assert _verdict(guard.check_file_incremental("a.py", force=True)) == _verdict(guard.check_file("a.py"))


def test_the_path_and_scope_predicates(tmp_path):
    """Planted change: left_out ignores the .gitignore files"""
    guard = _guard(tmp_path)
    path, violation = guard.normalize_path("../x.py")
    assert path is None and violation.message == "path is outside the project directory: ../x.py"
    assert guard.normalize_path("a.py") == ("a.py", None)
    assert guard.in_scope("a.py") and guard.is_gitignored("ignored.py") and not guard.is_gitignored("a.py")
    assert guard.left_out("ignored.py") and not guard.left_out("a.py")
