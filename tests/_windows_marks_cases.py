"""The synthetic test modules on which tests/test_windows_skip_marks.py runs its mode scan (text only, never
collected as tests)"""

_HELPER = """
import os

def lock(path):
    path.chmod(0o111)

def guarded_lock(path):
    if os.name == "nt":
        return "no modes on Windows"
    path.chmod(0)

def build(root, writes=False):
    if writes:
        (root / "ro").chmod(0o555)
    return root

def build_state(root, writes=False):
    return build(root, writes)
"""
_CASES = """
import os, stat, sys
import pytest
from _synthetic_helper import lock, guarded_lock, build_state
import _synthetic_helper
IS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="modes")

@pytest.fixture
def locked(tmp_path):
    (tmp_path / "d").chmod(0)
    yield tmp_path

def test_direct(tmp_path):
    tmp_path.chmod(0)

@POSIX_ONLY
def test_direct_marked(tmp_path):
    tmp_path.chmod(0)

def test_through_a_helper(tmp_path):
    lock(tmp_path)

def test_through_a_module(tmp_path):
    _synthetic_helper.lock(tmp_path)

def test_through_a_fixture(locked):
    pass

def test_through_a_guarded_helper(tmp_path):
    guarded_lock(tmp_path)

def test_adds_a_bit(tmp_path):
    tmp_path.chmod(tmp_path.stat().st_mode | stat.S_IXUSR)

def test_gives_a_file_its_mode(tmp_path):
    tmp_path.chmod(0o644)

def test_a_directory_unsearchable(tmp_path):
    tmp_path.chmod(0o600)
    tmp_path.chmod(0o755)

def test_read_only_bit(tmp_path):
    tmp_path.chmod(stat.S_IREAD)

def test_switched_on(tmp_path):
    build_state(tmp_path, writes=True)

def test_switched_off(tmp_path):
    build_state(tmp_path)

def test_a_non_root_user():
    assert os.geteuid() != 0

@pytest.mark.skipif(IS_ROOT, reason="a root user reads everything")
def test_skipped_for_root_only(tmp_path):
    tmp_path.chmod(0)

@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="a user modes apply to")
def test_skipped_where_there_is_no_user(tmp_path):
    tmp_path.chmod(0)

def test_skips_itself_on_windows(tmp_path):
    if os.name == "nt":
        pytest.skip("modes")
    tmp_path.chmod(0)

@POSIX_ONLY
class TestMarkedClass:
    def test_in_a_marked_class(self, tmp_path):
        tmp_path.chmod(0)
""" + """
# WM-2: each form of a lock the scan resolves by the syntax tree (the review of small-3, finding 4)
from os import chmod as c
import shutil
POSIX = os.name == "posix"
needs_symlink = pytest.mark.skipif(not _can_link(), reason="needs symlink support")

def test_chmod_under_another_name(tmp_path):
    c(tmp_path, 0)

def test_chmod_by_keyword(tmp_path):
    tmp_path.chmod(mode=0)

def test_fchmod(tmp_path):
    os.fchmod(os.open(tmp_path / "f", os.O_RDONLY), 0)

def test_lchmod(tmp_path):
    os.lchmod(tmp_path, 0)

def test_a_directory_made_locked(tmp_path):
    (tmp_path / "d").mkdir(mode=0)

def test_a_directory_made_unsearchable_by_os(tmp_path):
    os.mkdir(tmp_path / "d", 0o600)

def test_a_file_made_locked(tmp_path):
    (tmp_path / "f").touch(mode=0)

def test_a_file_opened_locked(tmp_path):
    os.close(os.open(tmp_path / "f", os.O_CREAT | os.O_WRONLY, 0o000))

def test_a_mask_that_locks(tmp_path):
    os.umask(0o777)

def test_a_mode_copied(tmp_path):
    shutil.copymode(tmp_path / "a", tmp_path / "b")

@pytest.mark.usefixtures("locked")
def test_a_fixture_named_by_usefixtures():
    pass

# WM-2: what is not a mark (the review of small-3, finding 5)

def test_a_comment_is_no_mark(tmp_path):
    # posix only: win32 has no modes
    tmp_path.chmod(0)

@pytest.mark.skipif(os.environ.get("CI_POSIX_RUNNER") == "win32", reason="POSIX")
def test_a_decorator_text_is_no_mark(tmp_path):
    tmp_path.chmod(0)

@needs_symlink
def test_a_capability_mark_is_no_platform_mark(tmp_path):
    tmp_path.chmod(0)

# what is a mark, or no lock

@pytest.mark.skipif(os.name != "posix", reason="modes")
def test_marked_where_not_posix(tmp_path):
    tmp_path.chmod(0)

@pytest.mark.skipif(not POSIX, reason="modes")
def test_marked_through_a_binding(tmp_path):
    tmp_path.chmod(0)

@pytest.mark.parametrize("case", [pytest.param(1, marks=POSIX_ONLY), 2])
def test_marked_on_its_case(tmp_path, case):
    tmp_path.chmod(0)

def test_locks_on_the_other_side_only(tmp_path):
    if sys.platform != "win32":
        tmp_path.chmod(0)

def test_a_mask_given_back(tmp_path):
    old = os.umask(0)
    os.umask(old)

def test_gives_its_mode_by_keyword(tmp_path):
    tmp_path.chmod(mode=0o755)

def test_made_open(tmp_path):
    (tmp_path / "d").mkdir(mode=0o755)
    os.close(os.open(tmp_path / "f", os.O_CREAT | os.O_WRONLY, 0o600))
    (tmp_path / "g").touch(mode=0o644)
"""
# The forms of a symbolic link and of a shebang (WM-2), each test found or not as its name says
_LINK_CASES = """
import os, shutil, sys
import pytest
from os import symlink as s
needs_symlinks = pytest.mark.skipif(not hasattr(os, "symlink"), reason="symbolic links")

def _make(tmp_path):
    os.symlink(tmp_path / "t", tmp_path / "l")

def _link_or_skip(target, link):
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links cannot be made here")

def test_a_link(tmp_path):
    os.symlink(tmp_path / "t", tmp_path / "l")

def test_a_link_under_another_name(tmp_path):
    s(tmp_path / "t", tmp_path / "l")

def test_a_link_by_a_copy(tmp_path):
    shutil.copytree(tmp_path / "a", tmp_path / "b", symlinks=True)

def test_a_link_through_a_helper(tmp_path):
    _make(tmp_path)

@needs_symlinks
def test_a_capability_mark_is_no_platform_mark(tmp_path):
    os.symlink(tmp_path / "t", tmp_path / "l")

def test_a_comment_is_no_mark(tmp_path):
    # win32 needs a privilege for a symlink: posix only
    os.symlink(tmp_path / "t", tmp_path / "l")

@pytest.mark.skipif(os.environ.get("NO_SYMLINK") == "win32", reason="symlink, POSIX")
def test_a_decorator_text_is_no_mark(tmp_path):
    os.symlink(tmp_path / "t", tmp_path / "l")

def test_a_shebang(tmp_path):
    (tmp_path / "run").write_text("#!/bin/sh\\n", encoding="utf-8")
    (tmp_path / "run").chmod(0o755)

@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_marked(tmp_path):
    os.symlink(tmp_path / "t", tmp_path / "l")

def test_a_helper_that_skips_where_no_link_can_be_made(tmp_path):
    _link_or_skip(tmp_path / "t", tmp_path / "l")
    os.symlink(tmp_path / "t", tmp_path / "l2")

def test_skips_where_no_link_can_be_made_itself(tmp_path):
    try:
        os.symlink(tmp_path / "t", tmp_path / "l")
    except OSError:
        pytest.skip("no links here")

def test_a_copy_without_links(tmp_path):
    shutil.copytree(tmp_path / "a", tmp_path / "b")
"""
# WM-3: what counts as a guard (one reading, tests/_windows_marks.py guard_stands), each test found or not as its
# name says; the forms of a mask read back and of a positional copy with links
_GUARD_CASES = """
import os, shutil, sys
import pytest

@pytest.fixture
def locked(tmp_path):
    (tmp_path / "d").chmod(0)
    yield tmp_path

def _link_or_skip(target, link):
    try:
        os.symlink(target, link)
    except OSError:
        pytest.skip("symbolic links cannot be made here")

def _links_after_a_guard(target, link):
    if sys.platform == "win32":
        pytest.skip("symbolic links")
    os.symlink(target, link)

def test_a_guard_before_the_lock(tmp_path):
    if sys.platform == "win32":
        return
    tmp_path.chmod(0)

def test_a_guard_that_raises_before_the_lock(tmp_path):
    \"\"\"a docstring stands before nothing\"\"\"
    if os.name == "nt":
        raise RuntimeError("no modes")
    tmp_path.chmod(0)

def test_a_guard_with_another_operand(tmp_path):
    if os.environ.get("X") and sys.platform == "win32":
        pytest.skip("modes")
    tmp_path.chmod(0)

def test_a_guard_after_the_lock(tmp_path):
    tmp_path.chmod(0)
    if sys.platform == "win32":
        return

def test_a_guard_on_one_path_only(tmp_path, case):
    if case:
        if sys.platform == "win32":
            pytest.skip("modes")
    tmp_path.chmod(0)

def test_a_guard_after_a_locking_fixture(locked):
    if sys.platform == "win32":
        pytest.skip("modes")

def test_a_guarded_link_helper(tmp_path):
    _links_after_a_guard(tmp_path / "t", tmp_path / "l")

def test_a_probe_before_the_link(tmp_path):
    _link_or_skip(tmp_path / "t", tmp_path / "l")
    os.symlink(tmp_path / "t", tmp_path / "l2")

def test_a_link_before_the_probe(tmp_path):
    os.symlink(tmp_path / "t", tmp_path / "l2")
    _link_or_skip(tmp_path / "t", tmp_path / "l")

def test_a_link_with_another_operand(tmp_path):
    if os.environ.get("X") and sys.platform == "win32":
        pytest.skip("links")
    os.symlink(tmp_path / "t", tmp_path / "l")

def test_a_mask_read_and_given_back_in_one_call(tmp_path):
    os.umask(os.umask(0))

def test_a_mask_that_locks_inside_one_given_back(tmp_path):
    os.umask(os.umask(0o777))

def test_a_positional_copy_with_links(tmp_path):
    shutil.copytree(tmp_path / "a", tmp_path / "b", True)

def test_a_positional_copy_without_links(tmp_path):
    shutil.copytree(tmp_path / "a", tmp_path / "b", False)

def test_a_directory_left_at_0o600_is_not_seen(tmp_path):
    tmp_path.chmod(0o600)
"""
