"""L2 of the review of small-2 (class I, with its guard), widened by queue rows WM-1 (classes B and H) and WM-2 (classes
B and F): docs/TESTING.md says that the cases that rely on symbolic links, on shebangs or on POSIX modes are marked to
be skipped on Windows, where the suite has not yet been run. The scan of tests/ in tests/_windows_marks.py (whose
docstring says what it reads: calls by the name they resolve to, marks by their own node) holds that sentence; this
module runs it on the whole of tests/ and on synthetic modules that hold one sample of each form it reads."""
import ast
import functools
from pathlib import Path

import pytest

from _windows_marks import MODE, READ_ONLY_FILES, Module as _Module, all_modules, key_of, relies, relying_functions, \
    switches, collected_tests, unmarked, unmarked_modes
from _windows_marks_cases import _CASES, _GUARD_CASES, _HELPER, _LINK_CASES

TESTS = Path(__file__).resolve().parent


@functools.lru_cache(maxsize=1)
def _tree() -> dict:
    """Every module of tests/, read once for the tests of this module"""
    return all_modules()


def test_the_mode_scan_finds_each_form_of_lock_and_accepts_each_form_of_mark():
    helper = _Module(TESTS / "_synthetic_helper.py", _HELPER)
    cases = _Module(TESTS / "test_synthetic_cases.py", _CASES)
    found = [entry.split(" ")[1] for entry in unmarked_modes({helper.dotted: helper, cases.dotted: cases})]
    assert found == ["test_direct", "test_through_a_helper", "test_through_a_module", "test_through_a_fixture",
                     "test_a_directory_unsearchable", "test_read_only_bit", "test_switched_on", "test_a_non_root_user",
                     "test_skipped_for_root_only",
                     # WM-2: the forms resolved by the syntax tree, and the marks that are no marks
                     "test_chmod_under_another_name", "test_chmod_by_keyword", "test_fchmod", "test_lchmod",
                     "test_a_directory_made_locked", "test_a_directory_made_unsearchable_by_os",
                     "test_a_file_made_locked", "test_a_file_opened_locked", "test_a_mask_that_locks",
                     "test_a_mode_copied", "test_a_fixture_named_by_usefixtures", "test_a_comment_is_no_mark",
                     "test_a_decorator_text_is_no_mark", "test_a_capability_mark_is_no_platform_mark"]


def test_the_link_scan_finds_each_form_of_link_and_shebang_and_accepts_only_a_mark_or_a_skip_where_no_link_can_be_made():
    """WM-2: a link made under another name or by a copy, through a helper, and a shebang are found; a capability mark,
    a comment or a decorator's text is no mark; a helper that tries a link and skips where none can be made (the
    lead's ruling) stands in for the platform mark"""
    cases = _Module(TESTS / "test_synthetic_links.py", _LINK_CASES)
    found = [entry.split(" ")[1] for entry in unmarked({cases.dotted: cases})]
    assert found == ["test_a_link", "test_a_link_under_another_name", "test_a_link_by_a_copy",
                     "test_a_link_through_a_helper", "test_a_capability_mark_is_no_platform_mark",
                     "test_a_comment_is_no_mark", "test_a_decorator_text_is_no_mark", "test_a_shebang"]


def test_a_module_mark_holds_every_test_of_the_module():
    marked = _Module(TESTS / "test_synthetic_marked.py", 'import sys\nimport pytest\npytestmark = pytest.mark.skipif('
                     'sys.platform == "win32", reason="modes")\n\ndef test_direct(tmp_path):\n    tmp_path.chmod(0)\n')
    assert unmarked_modes({marked.dotted: marked}) == []


def test_every_link_or_shebang_case_is_marked_for_windows():
    assert unmarked(_tree()) == []


def test_every_case_that_locks_by_mode_or_needs_a_non_root_user_is_marked_for_windows():
    assert unmarked_modes(_tree()) == []


def test_testing_md_says_what_the_scan_holds():
    testing = " ".join((TESTS.parent / "docs" / "TESTING.md").read_text(encoding="utf-8").split())
    assert ("for example cases that rely on shebangs, symlinks or POSIX modes (a directory or a file locked by a "
            "mode Windows does not have, a non-root user; a file made read-only is not one, as Windows sets its "
            "read-only attribute), which are marked to be skipped on Windows (where the suite has not yet been run; "
            "tests/test_windows_skip_marks.py holds the marks),") in testing


def _test_function(path: str, name: str):
    module = _tree()[str(Path(path).with_suffix(""))]
    owner, _, function = name.rpartition("::")
    return module, next((found, cls) for found, cls in collected_tests(module)
                        if found.name == function and (cls.name if cls is not None else "") == owner)


def test_the_read_only_files_listed_lock_a_file_and_carry_no_windows_mark():
    """each test the scan lets through as locking a file read-only does lock (without the list the scan would report
    it) and runs on Windows (no Windows mark of its own, its class's or its module's)"""
    modules = _tree()
    held = switches(modules)
    found = relying_functions(modules, MODE, held)
    assert READ_ONLY_FILES
    for key, reason in READ_ONLY_FILES.items():
        path, name = key.split("::", 1)
        module, (function, owner) = _test_function(path, name)
        assert reason == "locks a file read-only: honoured on Windows through the read-only attribute"
        assert key_of(module, function, owner) == key
        assert relies(modules, module, function, MODE, found, held), key
        assert not module.marked(function), key


@pytest.mark.parametrize("path, name, case", [
    ("test_init_proposals_second_look.py", "test_the_count_said_is_what_disappears_in_the_first_check",
     "parse error only"),
    ("test_safe_write_check.py", "test_no_check_where_the_write_made_none", "refused"),
])
def test_a_case_that_locks_nothing_carries_no_windows_mark(path, name, case):
    """a parametrized test whose cases do not all lock carries its Windows mark on the cases that lock
    (pytest.param(..., marks=...)), not on the test: the case that locks nothing runs on Windows"""
    module, (function, owner) = _test_function(path, name)
    plain = [node for node in module._marks_of(function)
             if not (isinstance(node, ast.Call) and module.names.dotted(node.func) == "pytest.mark.parametrize")]
    assert not any(module.windows_mark(node) for node in plain)
    parametrize = next(node for node in function.decorator_list
                       if module.names.dotted(getattr(node, "func", node)) == "pytest.mark.parametrize")
    bare = [item.value for item in parametrize.args[1].elts if isinstance(item, ast.Constant)]
    assert case in bare and module.marked(function)


_LISTED = '''
import os
import pytest

@pytest.fixture
def locked(tmp_path):
    os.chmod(tmp_path / "f", 0o444)
    yield tmp_path / "f"
    os.chmod(tmp_path / "f", 0o644)

class TestReadOnlyFiles:
    def test_safe_write_text_refuses(self, locked):
        pass

    def test_mcp_safe_write_reports_failure(self, locked, tmp_path):
        os.chmod(tmp_path, 0o555)
'''


def test_the_list_excuses_only_a_file_made_read_only():
    """a listed test that also locks in another way (a directory at 0o555) is reported: the list excuses the lock of
    a file at 0o444 (given back 0o644) and nothing else"""
    listed = _Module(TESTS / "test_review2_r2_security_writes.py", _LISTED)
    found = [entry.split(" ")[1] for entry in unmarked_modes({listed.dotted: listed})]
    assert found == ["test_mcp_safe_write_reports_failure"]


def test_a_guard_counts_only_before_the_lock_or_link_on_every_path_and_true_on_windows_alone():
    """WM-3 (the review of guards-small, L-1, L-2, L-4, N-2): a guard (a skip, return or raise under an `if` true on
    Windows, a try that skips where no link can be made, a helper that does either) excuses a lock or a link only
    where it stands before it on every path (at the top of the function's body, before any statement or fixture that
    relies) and its condition is true on Windows without another operand; a mask read and given back in one call
    locks nothing, a copy with links passed by position makes links, and a directory left at 0o600 is not seen (the
    mode alone does not tell a directory from a file, as the scan's docstring says)"""
    cases = _Module(TESTS / "test_synthetic_guards.py", _GUARD_CASES)
    modes = [entry.split(" ")[1] for entry in unmarked_modes({cases.dotted: cases})]
    links = [entry.split(" ")[1] for entry in unmarked({cases.dotted: cases})]
    assert modes == ["test_a_guard_with_another_operand", "test_a_guard_after_the_lock", "test_a_guard_on_one_path_only",
                     "test_a_guard_after_a_locking_fixture", "test_a_mask_that_locks_inside_one_given_back"]
    assert links == ["test_a_link_before_the_probe", "test_a_link_with_another_operand",
                     "test_a_positional_copy_with_links"]
