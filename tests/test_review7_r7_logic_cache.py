"""Review round 7, L-1: cache signatures must be compared in full; a signature that differs only in its
last hex digit is not trusted either.

In the round-6 forgery cases (random string, another key, another purpose, keeping the original
signature, and so on) and in the attack script, the forged signature differed from the correct one from
the first digit on: changing utils.record_signature_ok to compare only the first 8 hex digits still let
every case pass. Here a valid signature for the forged entry is made with the local key and only its
last digit is changed (as well as any single digit, truncation, extension, case changes and added
whitespace); neither the incremental cache nor the parallel cache may trust it. The control group is the
unchanged valid signature of the same forged entry, which is trusted, proving that the rejections come
only from the signature comparison itself.
"""
import json
import os
import secrets
import time

import pytest

from headrace import incremental, parallel, utils
from headrace.incremental import IncrementalScanner
from headrace.parallel import OptimizedCache
from headrace.scanner import ProjectScanner
from headrace.scanning import ProjectScanning

KEY_ENV = "HEADRACE_KEY_DIR"
REAL_A = "from app.infra import db\n\n\ndef real_function():\n    return 1\n"
REAL_C = "def c():\n    return 3\n"
PLANTED = {"functions": ["planted_fn"], "top_level_functions": ["planted_fn"],
           "function_lines": {"planted_fn": 1}, "imports": [], "lines": 1}


def flip(char):
    """Swap in another hex character (lowercase, keeping the signature format)"""
    return "0" if char != "0" else "1"


def change_at(signature, index):
    return signature[:index] + flip(signature[index]) + signature[index + 1:]


# near variants of a valid local signature: all but exact must be rejected
TAMPERS = {
    "last-digit": lambda s: change_at(s, len(s) - 1),
    "second-to-last-digit": lambda s: change_at(s, len(s) - 2),
    "ninth-digit": lambda s: change_at(s, 8),
    "first-digit": lambda s: change_at(s, 0),
    "truncated-by-one": lambda s: s[:-1],
    "truncated-to-8": lambda s: s[:8],
    "extended-by-one": lambda s: s + "0",
    "uppercase": lambda s: s.upper(),
    "trailing-newline": lambda s: s + "\n",
    "leading-space": lambda s: " " + s,
}


@pytest.fixture
def key_dir(tmp_path, monkeypatch):
    """A key directory per test case (never touching the session key directory, let alone the real user cache directory)"""
    directory = tmp_path / "keys"
    monkeypatch.setenv(KEY_ENV, str(directory))
    return directory


def local_key():
    key = utils.cache_key()
    assert key is not None and len(key) == 32
    return key


# ---------- The signature comparison itself ----------

def test_every_single_digit_change_is_rejected():
    key = secrets.token_bytes(32)
    payload = ["a.py", {"functions": ["f"]}]
    signature = utils.sign_record(key, "purpose", payload)
    assert len(signature) == 64 and utils.record_signature_ok(key, "purpose", payload, signature)
    for index in range(len(signature)):
        changed = change_at(signature, index)
        assert not utils.record_signature_ok(key, "purpose", payload, changed), f"a signature with only digit {index + 1} changed was trusted"


@pytest.mark.parametrize("tamper", sorted(TAMPERS))
def test_near_miss_signatures_are_rejected(tamper):
    key = secrets.token_bytes(32)
    payload = {"k": [1, 2, 3]}
    signature = utils.sign_record(key, "purpose", payload)
    assert not utils.record_signature_ok(key, "purpose", payload, TAMPERS[tamper](signature))


# ---------- Incremental cache ----------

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


def assert_real(project_map, root):
    assert "planted_fn" not in project_map["functions"]
    assert "real_function" in project_map["functions"]
    assert project_map["imports"]["a.py"] == ["app.infra"]
    assert project_map == ProjectScanner(root, "python", gitignore=None).scan()


def plant_incremental(root, key_dir, tamper):
    """Scan once normally on this machine (writing the key and the signed cache), then replace the a.py entry
    with a forged scan result signed with the local key for the right purpose; when tamper is None this
    valid signature is kept as is (control group), otherwise it is altered as TAMPERS says"""
    ProjectScanning(root, "python", gitignore=None).project_map
    assert (key_dir / "cache-key").is_file()
    data = read_json(scan_cache_file(root))
    record = data["a.py"]
    record.pop("sig")
    record["scan_result"].update(PLANTED)
    signature = utils.sign_record(local_key(), incremental._SIGNATURE_PURPOSE,
                                  incremental._signed_payload("a.py", record))
    record["sig"] = signature if tamper is None else TAMPERS[tamper](signature)
    write_json(scan_cache_file(root), data)


@pytest.mark.parametrize("tamper", sorted(TAMPERS))
def test_incremental_entry_with_a_near_miss_signature_is_rejected(tmp_path, key_dir, tamper):
    root = make_project(tmp_path / "proj")
    plant_incremental(root, key_dir, tamper)
    loaded = IncrementalScanner(root, gitignore=None)
    assert loaded._cache["a.py"].trusted is False, "a signature that differs only slightly from a valid local signature is not trusted"
    assert loaded._cache["c.py"].trusted is True
    assert loaded.get_cached_result("a.py") is None
    assert_real(ProjectScanning(root, "python", gitignore=None).project_map, root)


def test_incremental_control_with_the_exact_signature_is_trusted(tmp_path, key_dir):
    root = make_project(tmp_path / "proj")
    plant_incremental(root, key_dir, None)
    assert IncrementalScanner(root, gitignore=None)._cache["a.py"].trusted is True
    assert "planted_fn" in ProjectScanning(root, "python", gitignore=None).project_map["functions"]


def test_untouched_incremental_entry_with_its_last_digit_changed_is_rejected(tmp_path, key_dir):
    """A real entry with real content, with only the last digit of the locally written signature changed: not trusted either (must be re-parsed)"""
    root = make_project(tmp_path / "proj")
    ProjectScanning(root, "python", gitignore=None).project_map
    data = read_json(scan_cache_file(root))
    data["a.py"]["sig"] = TAMPERS["last-digit"](data["a.py"]["sig"])
    write_json(scan_cache_file(root), data)
    loaded = IncrementalScanner(root, gitignore=None)
    assert loaded._cache["a.py"].trusted is False
    assert loaded._cache["c.py"].trusted is True


# ---------- Parallel cache ----------

def plant_parallel(root, key_dir, tamper):
    assert_real(ProjectScanning(root, "python", gitignore=None).scan_parallel(), root)
    assert (key_dir / "cache-key").is_file()
    entry = read_json(file_cache_file(root, "a.py"))
    entry.pop("sig")
    entry["data"].update(PLANTED)
    signature = utils.sign_record(local_key(), parallel._SIGNATURE_PURPOSE,
                                  [entry["key"], entry["fingerprint"], entry["data"]])
    entry["sig"] = signature if tamper is None else TAMPERS[tamper](signature)
    write_json(file_cache_file(root, "a.py"), entry)


@pytest.mark.parametrize("tamper", sorted(TAMPERS))
def test_parallel_entry_with_a_near_miss_signature_is_rejected(tmp_path, key_dir, tamper):
    root = make_project(tmp_path / "proj")
    plant_parallel(root, key_dir, tamper)
    scanning = ProjectScanning(root, "python", gitignore=None)
    assert_real(scanning.scan_parallel(), root)
    stats = scanning.get_performance_stats()["parallel"]
    assert (stats["cache_hits"], stats["cache_misses"]) == (1, 1), "c.py reuses the cache; a.py is re-parsed"


def test_parallel_control_with_the_exact_signature_is_trusted(tmp_path, key_dir):
    root = make_project(tmp_path / "proj")
    plant_parallel(root, key_dir, None)
    scanning = ProjectScanning(root, "python", gitignore=None)
    assert "planted_fn" in scanning.scan_parallel()["functions"]
    assert scanning.get_performance_stats()["parallel"]["cache_hits"] == 2


def test_parallel_cache_get_rejects_a_last_digit_change(tmp_path, key_dir):
    """An entry OptimizedCache wrote itself, with only the last digit of its signature changed: get no longer returns it"""
    cache = OptimizedCache(tmp_path / "cache")
    cache.set("a.py", {"functions": ["f"]}, [1, 2, 3, 4])
    path = tmp_path / "cache" / OptimizedCache._file_name("a.py")
    entry = read_json(path)
    assert OptimizedCache(tmp_path / "cache").get("a.py", [1, 2, 3, 4]) == {"functions": ["f"]}
    entry["sig"] = TAMPERS["last-digit"](entry["sig"])
    write_json(path, entry)
    assert OptimizedCache(tmp_path / "cache").get("a.py", [1, 2, 3, 4]) is None
