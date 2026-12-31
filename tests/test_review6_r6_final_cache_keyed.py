"""Review round 6, F1: planted or tampered cache entries in a repository are not trusted when the
local key already exists either.

In the round-5 planted-cache cases the local key did not exist yet when the cache was loaded (each case
created a fresh key directory), so signature verification was never reached: planting "return
key is not None when the signature is missing" into utils.record_signature_ok still let every test pass.
Reality is the opposite: the user has used this tool before, the key already exists, and then they
pull a repository that ships a planted cache.

Here we first scan normally, which writes a signed cache and the local key, then replace the a.py
entry with a forged one: the content digest and state fingerprint are real, and only the scan result
is fake (planted_fn, no imports). Its signature is, in turn: missing, a non-string, a random string,
another entry's signature, the original signature from before tampering, one made with another key,
and one made with the local key for another cache's purpose. In the same process and in a new
subprocess, both the incremental cache (project_map) and the parallel cache (scan_parallel) must give
the real result; the valid c.py entry is reused as usual, showing that signature verification is
really at work. Control group: a forged entry re-signed with the local key for the right purpose is
trusted, proving that the forged entry matches a real one except for the signature, so the earlier
rejections come from signature verification itself.
"""
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

import pytest

from headrace import incremental, parallel, utils
from headrace.incremental import IncrementalScanner
from headrace.parallel import OptimizedCache
from headrace.scanner import ProjectScanner
from headrace.scanning import ProjectScanning

SRC = Path(__file__).resolve().parent.parent / "src"
KEY_ENV = "HEADRACE_KEY_DIR"
REAL_A = "from app.infra import db\n\n\ndef real_function():\n    return 1\n"
REAL_C = "def c():\n    return 3\n"
PLANTED = {"functions": ["planted_fn"], "top_level_functions": ["planted_fn"],
           "function_lines": {"planted_fn": 1}, "imports": [], "lines": 1}

# how forged entries are signed; "local-key" is the control group (local key, right purpose) and should be trusted
FORGERIES = ("unsigned", "sig-null", "sig-number", "sig-list", "sig-dict", "sig-empty", "random", "random-uppercase",
             "copied-from-c", "kept-original", "foreign-key", "local-key-other-purpose")
CONTROL = "local-key"


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def make_project(root):
    write(root / "pyproject.toml", "")
    write(root / "a.py", REAL_A)
    write(root / "c.py", REAL_C)
    old = time.time() - 3600
    for name in ("a.py", "c.py"):
        os.utime(root / name, (old, old))
    return root


def scan_cache_file(root):
    return root / ".headrace" / "cache" / "scan_cache.json"


def file_cache_file(root, key):
    return root / ".headrace" / "cache" / "files" / OptimizedCache._file_name(key)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def local_key():
    key = utils.cache_key()
    assert key is not None and len(key) == 32
    return key


def signature_for(variant, payload, own_purpose, other_purpose, original, sibling):
    """The sig field of a forged entry; returns (whether to write sig, value)"""
    if variant == "unsigned":
        return False, None
    values = {
        "sig-null": None, "sig-number": 1, "sig-list": [original], "sig-dict": {"sig": original}, "sig-empty": "",
        "random": secrets.token_hex(32), "random-uppercase": secrets.token_hex(32).upper(),
        "copied-from-c": sibling, "kept-original": original,
    }
    if variant in values:
        return True, values[variant]
    if variant == "foreign-key":
        return True, utils.sign_record(secrets.token_bytes(32), own_purpose, payload)
    if variant == "local-key-other-purpose":
        return True, utils.sign_record(local_key(), other_purpose, payload)
    assert variant == CONTROL
    return True, utils.sign_record(local_key(), own_purpose, payload)


def assert_real(project_map, root):
    assert "planted_fn" not in project_map["functions"]
    assert "real_function" in project_map["functions"]
    assert project_map["imports"]["a.py"] == ["app.infra"]
    assert project_map == ProjectScanner(root, "python", gitignore=None).scan()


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
    """A key directory per test case (never touching the session key directory, let alone the real user cache directory)"""
    directory = tmp_path / "keys"
    monkeypatch.setenv(KEY_ENV, str(directory))
    return directory


# ---------- Incremental cache ----------

def establish_incremental(root, key_dir):
    """Scan once normally on this machine: writes the key and the signed cache"""
    ProjectScanning(root, "python", gitignore=None).project_map
    assert (key_dir / "cache-key").is_file(), "the local key should already exist"
    data = read_json(scan_cache_file(root))
    assert set(data) == {"a.py", "c.py"} and all(isinstance(r.get("sig"), str) for r in data.values())
    return data


def plant_incremental(root, key_dir, variant):
    """Replace the signed a.py entry with a forged one: real content digest, state fingerprint, record time and format; only the scan result is fake"""
    data = establish_incremental(root, key_dir)
    record = data["a.py"]
    original = record.pop("sig")
    record["scan_result"].update(PLANTED)
    payload = incremental._signed_payload("a.py", record)
    has_sig, value = signature_for(variant, payload, incremental._SIGNATURE_PURPOSE, parallel._SIGNATURE_PURPOSE,
                                   original, data["c.py"]["sig"])
    if has_sig:
        record["sig"] = value
    write_json(scan_cache_file(root), data)


@pytest.mark.parametrize("variant", FORGERIES)
def test_forged_incremental_entry_is_rejected_when_the_key_exists(tmp_path, key_dir, monkeypatch, variant):
    root = make_project(tmp_path / "proj")
    plant_incremental(root, key_dir, variant)
    scanning = ProjectScanning(root, "python", gitignore=None)
    assert scanning._incremental._cache["a.py"].trusted is False, "an entry with an invalid signature is not trusted"
    assert scanning._incremental._cache["c.py"].trusted is True, "an entry signed on this machine is trusted as usual (the key really is usable)"
    assert scanning.has_changes() is False, "content unchanged: the forged entry still serves change detection"
    assert scanning._incremental.reusable_result("a.py") is None
    assert IncrementalScanner(root, gitignore=None).get_cached_result("a.py") is None
    parses = count_parses(monkeypatch, scanning)
    assert_real(scanning.project_map, root)
    assert parses == ["a.py"], "only the forged entry is re-parsed; c.py reuses the locally signed cache"
    assert_real(ProjectScanning(root, "python", gitignore=None).project_map, root)


def test_control_entry_signed_with_the_local_key_is_trusted(tmp_path, key_dir, monkeypatch):
    """Control: the same forged entry, signed with the local key for the right purpose, is trusted, so the earlier rejections come only from signature verification"""
    root = make_project(tmp_path / "proj")
    plant_incremental(root, key_dir, CONTROL)
    scanning = ProjectScanning(root, "python", gitignore=None)
    parses = count_parses(monkeypatch, scanning)
    assert "planted_fn" in scanning.project_map["functions"]
    assert parses == []


@pytest.mark.parametrize("field, value", [
    ("mtime", 1.5), ("file_hash", "0" * 64), ("last_scan_time", 2.5), ("file_path", "c.py"),
    ("_fp_size", 1), ("_fp_inode", 1), ("_fp_ctime", 1.5), ("_format", "0:python:regex"), ("functions", ["evil"]),
])
def test_every_signed_field_is_covered(tmp_path, key_dir, field, value):
    """The signature covers every trusted field: changing any one of them while keeping the original signature makes the entry untrusted"""
    root = make_project(tmp_path / "proj")
    data = establish_incremental(root, key_dir)
    record = data["a.py"]
    if field in record:
        record[field] = value
    else:
        record["scan_result"][field] = value
    write_json(scan_cache_file(root), data)
    loaded = IncrementalScanner(root, gitignore=None)._cache
    assert loaded["a.py"].trusted is False
    assert loaded["c.py"].trusted is True


def test_saving_with_an_existing_key_does_not_sign_forged_entries(tmp_path, key_dir):
    """A local cache save signs only trusted entries: with an existing key, an unsigned forged entry is written back as is, still unsigned"""
    root = make_project(tmp_path / "proj")
    plant_incremental(root, key_dir, "unsigned")
    scanner = IncrementalScanner(root, gitignore=None)
    scanner.update_cache("c.py", {"functions": ["c"]})  # writes to disk (using the existing key)
    data = read_json(scan_cache_file(root))
    assert isinstance(data["c.py"].get("sig"), str)
    assert "sig" not in data["a.py"]
    reloaded = IncrementalScanner(root, gitignore=None)
    assert reloaded._cache["a.py"].trusted is False
    assert reloaded.get_cached_result("a.py") is None
    assert reloaded.get_cached_result("c.py") == {"functions": ["c"]}
    assert_real(ProjectScanning(root, "python", gitignore=None).project_map, root)


# ---------- Parallel cache ----------

def establish_parallel(root, key_dir):
    result = ProjectScanning(root, "python", gitignore=None).scan_parallel()
    assert_real(result, root)
    assert (key_dir / "cache-key").is_file(), "the local key should already exist"
    stored = {name: read_json(file_cache_file(root, name)) for name in ("a.py", "c.py")}
    assert all(isinstance(entry.get("sig"), str) for entry in stored.values())
    return stored


def plant_parallel(root, key_dir, variant):
    """Replace the parallel-cache entry for a.py with a forged one: real file fingerprint and format; only the scan result is fake"""
    stored = establish_parallel(root, key_dir)
    entry = stored["a.py"]
    original = entry.pop("sig")
    entry["data"].update(PLANTED)
    payload = [entry["key"], entry["fingerprint"], entry["data"]]
    has_sig, value = signature_for(variant, payload, parallel._SIGNATURE_PURPOSE, incremental._SIGNATURE_PURPOSE,
                                   original, stored["c.py"]["sig"])
    if has_sig:
        entry["sig"] = value
    write_json(file_cache_file(root, "a.py"), entry)


@pytest.mark.parametrize("variant", FORGERIES)
def test_forged_parallel_entry_is_rejected_when_the_key_exists(tmp_path, key_dir, variant):
    root = make_project(tmp_path / "proj")
    plant_parallel(root, key_dir, variant)
    scanning = ProjectScanning(root, "python", gitignore=None)
    assert_real(scanning.scan_parallel(), root)
    stats = scanning.get_performance_stats()["parallel"]
    assert (stats["cache_hits"], stats["cache_misses"]) == (1, 1), "c.py reuses the locally signed cache; a.py is re-parsed"
    assert_real(ProjectScanning(root, "python", gitignore=None).scan_parallel(), root)


def test_control_parallel_entry_signed_with_the_local_key_is_trusted(tmp_path, key_dir):
    root = make_project(tmp_path / "proj")
    plant_parallel(root, key_dir, CONTROL)
    scanning = ProjectScanning(root, "python", gitignore=None)
    assert "planted_fn" in scanning.scan_parallel()["functions"]
    assert scanning.get_performance_stats()["parallel"]["cache_hits"] == 2


def test_parallel_signature_covers_the_fingerprint(tmp_path, key_dir):
    """The parallel-cache signature covers the file fingerprint: an entry with a changed fingerprint and the original signature is not trusted"""
    cache = OptimizedCache(tmp_path / "cache")
    cache.set("a.py", {"functions": ["f"]}, [1, 2, 3, 4])
    path = tmp_path / "cache" / OptimizedCache._file_name("a.py")
    entry = read_json(path)
    entry["fingerprint"] = [5, 6, 7, 8]
    write_json(path, entry)
    assert OptimizedCache(tmp_path / "cache").get("a.py", [5, 6, 7, 8]) is None
    entry["fingerprint"] = [1, 2, 3, 4]
    write_json(path, entry)
    assert OptimizedCache(tmp_path / "cache").get("a.py", [1, 2, 3, 4]) == {"functions": ["f"]}


def test_the_two_caches_use_different_signature_purposes():
    assert incremental._SIGNATURE_PURPOSE != parallel._SIGNATURE_PURPOSE


# ---------- New process (subprocess): the key exists only on disk, with nothing remembered in-process ----------

CHILD = """
import json, sys
from pathlib import Path
from headrace import scanner
from headrace.scanning import ProjectScanning

calls = []
original = scanner.ProjectScanner._parse_file

def counting(self, file_path, rel_path):
    calls.append(rel_path)
    return original(self, file_path, rel_path)

scanner.ProjectScanner._parse_file = counting
results = {}
for mode, root in json.loads(sys.argv[1]):
    del calls[:]
    scanning = ProjectScanning(Path(root), "python", gitignore=None)
    project_map = scanning.project_map if mode == "map" else scanning.scan_parallel()
    results[mode + ":" + root] = {"functions": sorted(project_map["functions"]),
                                  "imports": project_map["imports"].get("a.py"), "parsed": sorted(calls)}
print(json.dumps(results))
"""


def run_child(jobs):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SRC) + os.pathsep + env.get("PYTHONPATH", "")
    done = subprocess.run([sys.executable, "-c", CHILD, json.dumps(jobs)], capture_output=True, text=True,
                          env=env, timeout=120)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_forged_entries_are_rejected_in_a_new_process(tmp_path, key_dir):
    jobs = []
    for variant in FORGERIES + (CONTROL,):
        root = make_project(tmp_path / "map" / variant)
        plant_incremental(root, key_dir, variant)
        jobs.append(("map", str(root)))
        root = make_project(tmp_path / "parallel" / variant)
        plant_parallel(root, key_dir, variant)
        jobs.append(("parallel", str(root)))
    results = run_child(jobs)
    for mode, root in jobs:
        result = results[mode + ":" + root]
        if Path(root).name == CONTROL:
            assert "planted_fn" in result["functions"], (mode, result)
            assert result["parsed"] == [], (mode, result)
            continue
        assert "planted_fn" not in result["functions"], (mode, root, result)
        assert result["functions"] == ["c", "real_function"], (mode, root, result)
        assert result["imports"] == ["app.infra"], (mode, root, result)
        assert result["parsed"] == ["a.py"], (mode, root, result)
