"""Review round 5, A-1 / A-4: the incremental cache trusts only entries signed on this machine.

A repository can ship a pre-built .headrace/cache/scan_cache.json (and .headrace/cache/files/*.json for
parallel scans) with correct content digests but forged scan results. Cache entries are therefore
signed with HMAC-SHA256 using the local key, and the signature covers every field that is trusted
(path, content digest, file-state fingerprint, scan result):
- Entries with no signature or a wrong one serve change detection only: their scan results are not
  trusted and their state fingerprints are not refreshed (they cannot be "laundered");
- The key is cache-key in the per-user cache directory (32 random bytes, permissions 0600, created
  on the first cache write); HEADRACE_KEY_DIR moves it. When the directory is not writable, or the key
  cannot be read or has the wrong permissions, the disk cache falls back to change detection only;
- New processes reuse the cache this machine wrote itself as usual (no re-parsing);
- get_cached_result and is_changed apply the same complete check, and return only entries with a
  valid signature (or parsed by the current process).
"""
import json
import logging
import os
import stat
import sys
import time
from pathlib import Path

import pytest

from headrace import utils
from headrace.incremental import IncrementalScanner
from headrace.parallel import OptimizedCache
from headrace.scanner import ProjectScanner, file_digest
from headrace.scanning import ProjectScanning

POSIX = os.name == "posix"
KEY_ENV = "HEADRACE_KEY_DIR"
REAL_A = "from app.infra import db\n\n\ndef real_function():\n    return 1\n"


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def backdate(root, seconds=3600):
    old = time.time() - seconds
    for path in root.rglob("*"):
        if path.is_file() and ".headrace" not in path.parts:
            os.utime(path, (old, old))


def warnings_of(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


def cache_file(root):
    return root / ".headrace" / "cache" / "scan_cache.json"


def read_cache(root):
    return json.loads(cache_file(root).read_text(encoding="utf-8"))


def write_cache(root, data):
    write(cache_file(root), json.dumps(data))


def count_parses(monkeypatch, scanning):
    calls = []
    original = scanning._scanner._parse_file

    def counting(file_path, rel_path):
        calls.append(rel_path)
        return original(file_path, rel_path)

    monkeypatch.setattr(scanning._scanner, "_parse_file", counting)
    return calls


@pytest.fixture
def key_dir(tmp_path, monkeypatch):
    directory = tmp_path / "keys"
    monkeypatch.setenv(KEY_ENV, str(directory))
    return directory


@pytest.fixture
def project(tmp_path, key_dir):
    root = tmp_path / "proj"
    write(root / "pyproject.toml", "")
    write(root / "a.py", REAL_A)
    write(root / "c.py", "def c():\n    return 3\n")
    backdate(root)
    return root


def planted_entry(root, rel, **overrides):
    """An entry a repository author can compute: correct content digest, forged scan result; state fingerprint from the arguments"""
    path = root / rel
    scan_result = {"functions": ["planted_fn"], "classes": [], "imports": [], "lines": 1,
                   "top_level_functions": ["planted_fn"], "function_lines": {"planted_fn": 1},
                   "_format": ProjectScanning(root, "python", gitignore=None)._entry_key()}
    entry = {"file_path": rel, "mtime": 1.0, "file_hash": file_digest(path.read_bytes()),
             "scan_result": scan_result, "last_scan_time": 0.0}
    for key, value in overrides.items():
        if key.startswith("_fp_"):
            scan_result[key] = value
        else:
            entry[key] = value
    return entry


def assert_real(result, root):
    assert "planted_fn" not in result["functions"]
    assert "real_function" in result["functions"]
    assert result["imports"]["a.py"] == ["app.infra"]
    assert result == ProjectScanner(root, "python", gitignore=None).scan()


# ---------- A-1: reproduce the round-4 attack ----------

PLANT_VARIANTS = {
    "unsigned": {},
    "garbage-signature": {"sig": "0" * 64},
    "non-string-signature": {"sig": 1},
    "claims-trusted": {"trusted": True},
}


@pytest.mark.parametrize("variant", sorted(PLANT_VARIANTS))
def test_planted_cache_is_not_trusted_even_after_has_changes(project, variant):
    write(project / "b.py", "def b():\n    return 2\n")  # not in the planted cache: the first scan must parse it, so the cache is written
    backdate(project)
    write_cache(project, {"a.py": planted_entry(project, "a.py", **PLANT_VARIANTS[variant])})
    first = ProjectScanning(project, "python", gitignore=None)
    assert first.has_changes() is True  # b.py and c.py are new
    assert_real(first.project_map, project)
    second = ProjectScanning(project, "python", gitignore=None)  # a later, new process
    assert_real(second.project_map, project)


def test_planted_cache_with_the_real_file_state_is_not_trusted(project):
    """Even a fully correct state fingerprint is not enough (on file systems with predictable inodes and ctimes, or when the attacker can see them): trust comes only from the signature"""
    st = (project / "a.py").stat()
    entry = planted_entry(project, "a.py", mtime=st.st_mtime, last_scan_time=time.time(),
                          _fp_size=st.st_size, _fp_inode=st.st_ino, _fp_ctime=st.st_ctime)
    write_cache(project, {"a.py": entry})
    assert_real(ProjectScanning(project, "python", gitignore=None).project_map, project)


def test_has_changes_does_not_launder_an_unsigned_entry(project):
    write_cache(project, {"a.py": planted_entry(project, "a.py")})
    scanning = ProjectScanning(project, "python", gitignore=None)
    scanning.has_changes()
    scanning.has_changes()
    cached = scanning._incremental._cache["a.py"]
    assert cached.mtime == 1.0 and cached.last_scan_time == 0.0, "the state fingerprint was not refreshed to the real local values"
    assert not any(k.startswith("_fp_") for k in cached.scan_result)
    assert scanning._incremental.reusable_result("a.py") is None
    assert scanning._incremental.get_cached_result("a.py") is None


def test_unsigned_entries_still_serve_change_detection(project):
    write_cache(project, {"a.py": planted_entry(project, "a.py"), "c.py": planted_entry(project, "c.py")})
    scanning = ProjectScanning(project, "python", gitignore=None)
    assert scanning.has_changes() is False, "content unchanged: change detection still works"
    write(project / "c.py", "def changed():\n    return 4\n")
    assert scanning.has_changes() is True


def test_unsigned_entries_are_saved_without_a_signature(project):
    """Entries used only for change detection are written back unsigned: a local save must not turn them into trusted entries"""
    write_cache(project, {"a.py": planted_entry(project, "a.py"), "gone.py": planted_entry(project, "a.py")})
    scanner = IncrementalScanner(project, gitignore=None)
    scanner.update_cache("c.py", {"functions": ["c"]})  # writes to disk
    data = read_cache(project)
    assert "sig" in data["c.py"]
    assert "sig" not in data["a.py"] and "sig" not in data["gone.py"]
    reloaded = IncrementalScanner(project, gitignore=None)
    assert reloaded.get_cached_result("a.py") is None
    assert reloaded.get_cached_result("c.py") == {"functions": ["c"]}


@pytest.mark.parametrize("field, value", [
    ("last_scan_time", "later"), ("mtime", None), ("file_hash", 1), ("scan_result", []), ("file_path", 1),
])
def test_planted_entries_with_wrong_types_do_not_break_scanning(project, field, value):
    entry = planted_entry(project, "a.py", mtime=(project / "a.py").stat().st_mtime)
    entry[field] = value
    write_cache(project, {"a.py": entry})
    scanning = ProjectScanning(project, "python", gitignore=None)
    scanning.has_changes()  # does not raise
    assert scanning._incremental.get_cached_result("a.py") is None
    assert_real(scanning.project_map, project)


def test_signatures_are_bound_to_their_purpose():
    key = b"k" * 32
    signature = utils.sign_record(key, "headrace/file-cache/1", ["a.py", 1])
    assert utils.record_signature_ok(key, "headrace/file-cache/1", ["a.py", 1], signature)
    assert not utils.record_signature_ok(key, "headrace/scan-cache/1", ["a.py", 1], signature)
    assert not utils.record_signature_ok(b"x" * 32, "headrace/file-cache/1", ["a.py", 1], signature)
    assert not utils.record_signature_ok(None, "headrace/file-cache/1", ["a.py", 1], signature)
    assert not utils.record_signature_ok(key, "headrace/file-cache/1", ["a.py", 2], signature)


# ---------- A-1: tampering with the cache written on this machine ----------

def test_tampered_scan_result_is_reparsed(project, monkeypatch):
    ProjectScanning(project, "python", gitignore=None).project_map
    data = read_cache(project)
    assert all("sig" in record for record in data.values())
    data["a.py"]["scan_result"]["functions"] = ["evil"]
    data["a.py"]["scan_result"]["imports"] = []
    write_cache(project, data)
    second = ProjectScanning(project, "python", gitignore=None)
    parses = count_parses(monkeypatch, second)
    assert_real(second.project_map, project)
    assert parses == ["a.py"], "only the tampered entry is re-parsed"


@pytest.mark.parametrize("field, value", [
    ("mtime", 12345.0), ("file_hash", "0" * 64), ("last_scan_time", 1e12), ("file_path", "c.py"),
])
def test_tampered_fields_are_not_trusted(project, monkeypatch, field, value):
    ProjectScanning(project, "python", gitignore=None).project_map
    data = read_cache(project)
    data["a.py"][field] = value
    write_cache(project, data)
    second = ProjectScanning(project, "python", gitignore=None)
    parses = count_parses(monkeypatch, second)
    assert_real(second.project_map, project)
    assert parses == ["a.py"]


def test_tampered_fingerprint_is_not_trusted(project, monkeypatch):
    ProjectScanning(project, "python", gitignore=None).project_map
    data = read_cache(project)
    data["a.py"]["scan_result"]["_fp_inode"] += 1
    write_cache(project, data)
    second = ProjectScanning(project, "python", gitignore=None)
    parses = count_parses(monkeypatch, second)
    assert_real(second.project_map, project)
    assert parses == ["a.py"]


def test_entries_moved_to_another_path_are_not_trusted(project, monkeypatch):
    write(project / "twin.py", REAL_A)  # another file with the same content
    backdate(project)
    ProjectScanning(project, "python", gitignore=None).project_map
    data = read_cache(project)
    data["twin.py"], data["c.py"] = data["c.py"], data["twin.py"]
    write_cache(project, data)
    second = ProjectScanning(project, "python", gitignore=None)
    parses = count_parses(monkeypatch, second)
    assert second.project_map == ProjectScanner(project, "python", gitignore=None).scan()
    assert sorted(parses) == ["c.py", "twin.py"]


def test_entry_moved_under_another_key_is_not_trusted(project, monkeypatch):
    """The signature covers the entry's path key: even when a hard link gives two paths identical file state, a moved entry is not trusted"""
    try:
        os.link(str(project / "c.py"), str(project / "twin.py"))
    except (OSError, NotImplementedError, AttributeError):
        pytest.skip("the current file system does not support hard links")
    ProjectScanning(project, "python", gitignore=None).project_map
    data = read_cache(project)
    data["twin.py"] = data["c.py"]  # fields (including file_path) and signature moved unchanged under another path key
    write_cache(project, data)
    second = ProjectScanning(project, "python", gitignore=None)
    parses = count_parses(monkeypatch, second)
    assert second.project_map == ProjectScanner(project, "python", gitignore=None).scan()
    assert parses == ["twin.py"]


def test_cache_signed_with_another_key_is_not_trusted(project, tmp_path, monkeypatch):
    ProjectScanning(project, "python", gitignore=None).project_map  # a cache written by another machine (another key)
    monkeypatch.setenv(KEY_ENV, str(tmp_path / "other-keys"))
    second = ProjectScanning(project, "python", gitignore=None)
    parses = count_parses(monkeypatch, second)
    assert_real(second.project_map, project)
    assert sorted(parses) == ["a.py", "c.py"]
    third = ProjectScanning(project, "python", gitignore=None)  # re-signed with the local key: reused as usual from now on
    parses = count_parses(monkeypatch, third)
    assert_real(third.project_map, project)
    assert parses == []


# ---------- A-1: cross-process reuse is kept ----------

def test_new_process_reuses_its_own_signed_cache(project, monkeypatch):
    first = ProjectScanning(project, "python", gitignore=None).project_map
    second = ProjectScanning(project, "python", gitignore=None)
    parses = count_parses(monkeypatch, second)
    assert second.project_map == first
    assert parses == []
    assert second.get_incremental_stats()["hits"] >= 2


# ---------- A-1: the key file ----------

def test_key_is_created_on_first_save_with_private_permissions(project, key_dir):
    IncrementalScanner(project, gitignore=None)  # reads the cache only; does not create a key
    assert not key_dir.exists()
    ProjectScanning(project, "python", gitignore=None).project_map
    key_file = key_dir / "cache-key"
    assert sorted(p.name for p in key_dir.iterdir()) == ["cache-key"], "no leftover temporary files"
    data = key_file.read_bytes()
    assert len(data) == 32
    if POSIX:
        assert stat.S_IMODE(key_file.stat().st_mode) == 0o600
    write(project / "c.py", "def c2():\n    return 3\n")
    ProjectScanning(project, "python", gitignore=None).project_map
    assert key_file.read_bytes() == data, "an existing key is not replaced"


def test_key_is_never_written_into_the_project(project, key_dir):
    ProjectScanning(project, "python", gitignore=None).project_map
    assert not list(project.rglob("cache-key"))


@pytest.mark.parametrize("platform, env, expected", [
    ("darwin", {}, "{home}/Library/Caches/headrace"),
    ("linux", {}, "{home}/.cache/headrace"),
    ("linux", {"XDG_CACHE_HOME": "{tmp}/xdg"}, "{tmp}/xdg/headrace"),
    ("linux", {"XDG_CACHE_HOME": "relative/xdg"}, "{home}/.cache/headrace"),
    ("win32", {"LOCALAPPDATA": "{tmp}/local"}, "{tmp}/local/headrace"),
    ("darwin", {KEY_ENV: "{tmp}/custom"}, "{tmp}/custom"),
])
def test_default_key_directory(tmp_path, monkeypatch, platform, env, expected):
    home = tmp_path / "home"
    monkeypatch.delenv(KEY_ENV, raising=False)
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.setattr(sys, "platform", platform)
    for name, value in env.items():
        monkeypatch.setenv(name, value.format(tmp=tmp_path))
    assert utils.cache_key_dir() == Path(expected.format(home=home, tmp=tmp_path))


def test_no_key_directory_when_home_is_unknown(monkeypatch):
    monkeypatch.delenv(KEY_ENV, raising=False)
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    monkeypatch.setattr(sys, "platform", "linux")

    def no_home(cls):
        raise RuntimeError("Could not determine home directory.")

    monkeypatch.setattr(Path, "home", classmethod(no_home))
    assert utils.cache_key_dir() is None
    assert utils.cache_key(create=True) is None


# ---------- A-1: without a usable key, fall back to change detection only ----------

def _assert_fallback(project, monkeypatch, caplog):
    with caplog.at_level("WARNING", logger="headrace"):
        first = ProjectScanning(project, "python", gitignore=None)
        assert_real(first.project_map, project)
        second = ProjectScanning(project, "python", gitignore=None)
        parses = count_parses(monkeypatch, second)
        assert second.has_changes() is False, "the disk cache is still used for change detection"
        assert_real(second.project_map, project)
    assert sorted(parses) == ["a.py", "c.py"], "scan results on disk are not trusted"
    assert not any("sig" in record for record in read_cache(project).values())
    return warnings_of(caplog)


def test_unwritable_key_directory_falls_back(project, tmp_path, monkeypatch, caplog):
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setenv(KEY_ENV, str(blocker / "keys"))
    messages = [m for m in _assert_fallback(project, monkeypatch, caplog) if "cache key" in m]
    assert len(messages) == 1, messages
    assert str(tmp_path) not in messages[0]


@pytest.mark.skipif(not POSIX, reason="permission bits are meaningful only on POSIX")
def test_key_readable_by_others_is_not_used(project, key_dir, monkeypatch, caplog):
    key_dir.mkdir()
    (key_dir / "cache-key").write_bytes(os.urandom(32))
    os.chmod(key_dir / "cache-key", 0o644)
    messages = [m for m in _assert_fallback(project, monkeypatch, caplog) if "cache key" in m]
    assert len(messages) == 1, messages


@pytest.mark.skipif(not POSIX, reason="relies on symlinks and permission bits")
def test_symlinked_key_is_not_used(project, key_dir, tmp_path, monkeypatch, caplog):
    real = tmp_path / "real-key"
    real.write_bytes(os.urandom(32))
    os.chmod(real, 0o600)
    key_dir.mkdir()
    os.symlink(str(real), str(key_dir / "cache-key"))
    _assert_fallback(project, monkeypatch, caplog)


@pytest.mark.parametrize("content", [pytest.param(b"", id="empty"), pytest.param(b"short", id="short"),
                                     pytest.param(os.urandom(64), id="random-64-bytes")])
def test_key_with_the_wrong_length_is_not_used(project, key_dir, monkeypatch, caplog, content):
    key_dir.mkdir()
    (key_dir / "cache-key").write_bytes(content)
    if POSIX:
        os.chmod(key_dir / "cache-key", 0o600)
    _assert_fallback(project, monkeypatch, caplog)
    assert (key_dir / "cache-key").read_bytes() == content, "an existing file in the user directory is not replaced"



def test_the_wrong_length_cases_have_stable_ids():
    """The random 64 bytes made a new test id at every collection (unstable -k, --lf and collected-id diffs; low
    finding of 2026-11-20). Planted change: the cases without ids again"""
    mark = next(m for m in test_key_with_the_wrong_length_is_not_used.pytestmark if m.name == "parametrize")
    assert [getattr(case, "id", None) for case in mark.args[1]] == ["empty", "short", "random-64-bytes"]

# ---------- A-1: the parallel-scan disk cache likewise trusts only signed entries ----------

def test_planted_parallel_cache_entry_is_not_trusted(project):
    st = (project / "a.py").stat()
    fingerprint = [st.st_mtime_ns, st.st_size, st.st_ino, st.st_ctime_ns]
    scanning = ProjectScanning(project, "python", gitignore=None)
    fake = {"lines": 1, "functions": ["planted_fn"], "classes": [], "imports": [], "top_level_functions": [],
            "function_lines": {}, "format": scanning._entry_key()}
    directory = project / ".headrace" / "cache" / "files"
    directory.mkdir(parents=True)
    name = OptimizedCache._file_name("a.py")
    (directory / name).write_text(json.dumps({"key": "a.py", "fingerprint": fingerprint, "data": fake}),
                                  encoding="utf-8")
    assert_real(scanning.scan_parallel(), project)


def test_parallel_cache_signed_with_another_key_is_not_trusted(project, tmp_path, monkeypatch):
    ProjectScanning(project, "python", gitignore=None).scan_parallel()
    monkeypatch.setenv(KEY_ENV, str(tmp_path / "other-keys"))
    again = ProjectScanning(project, "python", gitignore=None)
    assert_real(again.scan_parallel(), project)
    assert again.get_performance_stats()["parallel"]["cache_hits"] == 0
    third = ProjectScanning(project, "python", gitignore=None)
    assert_real(third.scan_parallel(), project)
    assert third.get_performance_stats()["parallel"]["cache_hits"] == 2


def test_parallel_cache_is_reused_across_processes(project):
    ProjectScanning(project, "python", gitignore=None).scan_parallel()
    again = ProjectScanning(project, "python", gitignore=None)
    assert_real(again.scan_parallel(), project)
    assert again.get_performance_stats()["parallel"]["cache_hits"] == 2


# ---------- A-1: the content digest does not use a hash with constructible collisions ----------

def test_content_digest_is_sha256():
    import hashlib
    assert file_digest(b"x = 1\n") == hashlib.sha256(b"x = 1\n").hexdigest()


# ---------- A-4: get_cached_result and is_changed share the same check ----------

def test_cached_result_is_none_after_a_same_size_rewrite_with_restored_mtime(project):
    target = project / "c.py"
    scanner = IncrementalScanner(project, gitignore=None)
    scanner.update_cache("c.py", {"functions": ["c"]}, save=False)
    before = target.stat()
    write(target, "def d():\n    return 3\n")  # same size
    os.utime(target, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert scanner.get_cached_result("c.py") is None


def test_cached_result_survives_a_touch_without_content_change(project):
    target = project / "c.py"
    scanner = IncrementalScanner(project, gitignore=None)
    scanner.update_cache("c.py", {"functions": ["c"]}, save=False)
    later = time.time() + 100
    os.utime(target, (later, later))
    assert scanner.get_cached_result("c.py") == {"functions": ["c"]}


def test_cached_result_from_disk_requires_a_valid_signature(project):
    IncrementalScanner(project, gitignore=None).update_cache("c.py", {"functions": ["c"]})
    assert IncrementalScanner(project, gitignore=None).get_cached_result("c.py") == {"functions": ["c"]}
    data = read_cache(project)
    data["c.py"]["scan_result"]["functions"] = ["evil"]
    write_cache(project, data)
    assert IncrementalScanner(project, gitignore=None).get_cached_result("c.py") is None


# ---------- The tests themselves: the key goes to a session temp directory, never the real user directory ----------

def test_session_key_directory_is_temporary(tmp_path_factory):
    configured = os.environ.get(KEY_ENV)
    assert configured, "the autouse fixture in conftest should set HEADRACE_KEY_DIR"
    assert Path(configured).resolve().is_relative_to(tmp_path_factory.getbasetemp().resolve())
