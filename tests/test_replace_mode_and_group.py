"""A replaced file's mode and group (ledger row 12-10; design K9, section 2.4; the lead's ruling 4).

Every write that replaces a file goes through safe_io._replace_in_dir: a temporary file beside the target, then
os.replace. Before: the temporary file was created 0o666 less the umask (0o644 under the usual umask), written, and
only then given the target's mode, so the new content of a file of mode 0o600 could be read by anybody while it was
written; and os.replace kept neither the target's owner nor its group. Now: over an existing file the temporary file
is created 0o600, takes the target's group where the system lets the writer (a group the writer belongs to) and then
its permission bits, before the replace; the owner becomes the writer. A new file is created 0o666 less the umask, as
before.

The temporary file's mode is asserted by a seam before the first byte is written: os.fdopen, which the write calls
once on the temporary file's descriptor before writing anything, is wrapped, and the wrapper reads the open file's
mode and size (no reader polls the directory). No test here needs root or changes anything outside its tmp_path."""
import errno
import os
import stat

import pytest

from headrace import safe_io
from headrace.utils import safe_write_text

POSIX = pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits and groups")


def _umask() -> int:
    old = os.umask(0)
    os.umask(old)
    return old


def _seen_at_open(monkeypatch):
    """The (mode, size) of every file os.fdopen opens for writing during the call, read at that moment: the
    temporary file before its first byte"""
    seen = []
    real = os.fdopen

    def fdopen(fd, mode="r", *args, **kwargs):
        if "w" in mode:
            st = os.fstat(fd)
            seen.append((stat.S_IMODE(st.st_mode), st.st_size))
        return real(fd, mode, *args, **kwargs)
    monkeypatch.setattr(safe_io.os, "fdopen", fdopen)
    return seen


@pytest.fixture
def usual_umask():
    """The umask 022 during the test: under a umask of 077 a temporary file created 0o666 would show nobody else
    anything either, and the test would not tell the mend from its absence (the look of 2026-12-22, k9c-7)"""
    old = os.umask(0o022)
    yield
    os.umask(old)


@POSIX
@pytest.mark.parametrize("mode", [0o600, 0o640, 0o644, 0o755])
def test_the_temporary_file_shows_nobody_else_anything_before_its_first_byte(tmp_path, monkeypatch, mode,
                                                                             usual_umask):
    target = tmp_path / "secret.json"
    target.write_text("old", encoding="utf-8")
    os.chmod(target, mode)
    seen = _seen_at_open(monkeypatch)
    safe_write_text(tmp_path, "secret.json", "new content")
    assert len(seen) == 1, seen  # the one temporary file, seen before it was written
    created, size = seen[0]
    assert size == 0
    assert created & 0o077 == 0, oct(created)  # before: 0o644 under umask 022
    assert target.read_text(encoding="utf-8") == "new content"
    assert stat.S_IMODE(os.stat(target).st_mode) == mode  # the target's mode, as before


@POSIX
def test_a_new_file_is_created_as_before(tmp_path, monkeypatch):
    """The twin: no older file, no older content to protect: 0o666 less the umask, at creation and after"""
    seen = _seen_at_open(monkeypatch)
    safe_write_text(tmp_path, "new.json", "x")
    assert seen == [(0o666 & ~_umask(), 0)]
    assert stat.S_IMODE(os.stat(tmp_path / "new.json").st_mode) == 0o666 & ~_umask()


@POSIX
def test_a_read_only_target_is_still_not_replaced(tmp_path):
    target = tmp_path / "kept.json"
    target.write_text("old", encoding="utf-8")
    os.chmod(target, 0o400)
    if os.access(target, os.W_OK):
        pytest.skip("the writer can write a read-only file (root)")
    with pytest.raises(PermissionError):
        safe_write_text(tmp_path, "kept.json", "new")
    assert target.read_text(encoding="utf-8") == "old"
    assert [p.name for p in tmp_path.iterdir()] == ["kept.json"]


def _new_file_group(directory) -> int:
    probe = directory / "probe-of-the-group"
    probe.write_text("", encoding="utf-8")
    group = os.stat(probe).st_gid
    probe.unlink()
    return group


def _target_in_another_group(tmp_path):
    """A target whose group is one the writer belongs to and not the group a new file in its directory gets (BSD and
    macOS: the directory's; Linux: the writer's), or a skip where the writer belongs to no second group"""
    if not hasattr(os, "fchown"):
        pytest.skip("no groups on this system")
    fresh = _new_file_group(tmp_path)
    target = tmp_path / "shared.json"
    target.write_text("old", encoding="utf-8")
    for group in sorted(set(os.getgroups()) - {fresh}):
        try:
            os.chown(target, -1, group)
        except OSError:
            continue
        if os.stat(target).st_gid == group:
            os.chmod(target, 0o640)
            return target, group, fresh
    pytest.skip("the writer belongs to no second group it can give a file")


@POSIX
def test_the_group_is_kept_where_the_writer_belongs_to_it(tmp_path):
    target, group, fresh = _target_in_another_group(tmp_path)
    safe_write_text(tmp_path, "shared.json", "new")
    st = os.stat(target)
    assert target.read_text(encoding="utf-8") == "new"
    assert st.st_gid == group, (st.st_gid, group, fresh)  # before: the group a new file gets
    assert stat.S_IMODE(st.st_mode) == 0o640
    assert st.st_uid == os.getuid()  # the owner becomes the writer, as documented


@POSIX
def test_where_the_system_refuses_the_group_the_write_succeeds_with_the_new_file_s_group(tmp_path, monkeypatch):
    """A pin, as documented: where the writer may not give the file the target's group (not a member), the system
    says so and the write goes on; the file has the group a new file gets and the target's permission bits"""
    target, group, fresh = _target_in_another_group(tmp_path)
    asked = []

    def refuse(fd, uid, gid):
        asked.append(gid)
        raise PermissionError(errno.EPERM, "Operation not permitted")
    monkeypatch.setattr(os, "fchown", refuse)
    safe_write_text(tmp_path, "shared.json", "new")
    st = os.stat(target)
    assert target.read_text(encoding="utf-8") == "new"
    assert st.st_gid == fresh
    assert stat.S_IMODE(st.st_mode) == 0o640
    assert [p.name for p in tmp_path.iterdir()] == ["shared.json"]


@POSIX
def test_any_other_failure_to_set_the_group_fails_the_write_and_leaves_the_target(tmp_path, monkeypatch):
    """The twin of the pin: only the system's refusal is taken; an error of the disk is no refusal and is raised,
    the target as it was and no temporary file left"""
    target, group, fresh = _target_in_another_group(tmp_path)

    def broken(fd, uid, gid):
        raise OSError(errno.EIO, "Input/output error")
    monkeypatch.setattr(os, "fchown", broken)
    with pytest.raises(OSError) as raised:
        safe_write_text(tmp_path, "shared.json", "new")
    assert raised.value.errno == errno.EIO
    assert target.read_text(encoding="utf-8") == "old"
    assert [p.name for p in tmp_path.iterdir()] == ["shared.json"]


def test_the_documents_state_the_two_limits():
    """The lead's ruling 4: the limits are written where the write is documented, in no result"""
    from pathlib import Path
    api = (Path(__file__).resolve().parents[1] / "docs" / "API.md").read_text(encoding="utf-8")
    row = next(line for line in api.splitlines() if line.startswith("| `safe_write_text("))
    assert "preserving the permission bits, and the group where the writer belongs to it; the owner becomes the " \
           "writer" in row
