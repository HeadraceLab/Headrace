"""Scan cache entries written by an earlier Headrace: entries from before the language field, and entries from before
type-only imports and arrow-function lengths, are parsed again by a new process; entries of the current program are
reused.

Split out of tests/test_mixed_language_scan.py.
"""
import json
import os
import subprocess
import sys
import time

import pytest

from headrace import incremental, parallel, utils
from headrace.parallel import OptimizedCache
from headrace.scanning import ProjectScanning

from _mixed_language_scan import SRC_PACKAGE, _write, _js_extra_line


# ---------- Cache entries from before the language field ----------

CACHE_FILES = {"pyproject.toml": "", "server/store.py": "def load_items():\n    return []\n",
               "web/api.js": "export function fetchItems() { return []; }\n"}
CACHED_SOURCES = ("server/store.py", "web/api.js")
SCAN_IN_NEW_PROCESS = """
import json, sys
from pathlib import Path
from headrace import Headrace
from headrace.scanning import ProjectScanning
from headrace.tools.scan_tools import ScanProjectTool
root, mode = sys.argv[1:3]
if mode == "parallel":
    scanning = ProjectScanning(Path(root), gitignore=None)
    result = scanning.scan_parallel()
    misses = scanning.get_performance_stats()["parallel"]["cache_misses"]
    result["warnings"] = []
else:
    result = ScanProjectTool().execute(Headrace(root), {"detail": "full"})
    misses = None
print(json.dumps({"languages": result["languages"], "functions": sorted(result["functions"]),
                  "warnings": result["warnings"], "misses": misses}))
"""


def _old_cache_project(root):
    _write(root, CACHE_FILES)
    old = time.time() - 3600
    for rel in CACHED_SOURCES:
        os.utime(root / rel, (old, old))
    return root


def _older(key):
    """The key of an entry as another program would have written it, alike but for that program's token"""
    return f"another-program:{key.split(':', 1)[1]}"


def _sign(purpose, payload):
    return utils.sign_record(utils.cache_key(), purpose, payload)


def _plant_old_incremental_records(root, old_program=True):
    """Rewrite the signed incremental cache as an older version wrote it: no language, the older program's key, re-signed with
    the local key (the record is trusted, so only that key can keep it from being reused)"""
    ProjectScanning(root, gitignore=None).project_map
    cache_file = root / ".headrace" / "cache" / "scan_cache.json"
    data = json.loads(cache_file.read_text(encoding="utf-8"))
    assert sorted(data) == sorted(CACHED_SOURCES)
    for rel, record in data.items():
        result = record["scan_result"]
        del result["language"]
        result["functions"] = result["top_level_functions"] = ["planted_fn"]
        if old_program:
            result["_format"] = _older(result["_format"])
        record.pop("sig")
        record["sig"] = _sign(incremental._SIGNATURE_PURPOSE, incremental._signed_payload(rel, record))
    cache_file.write_text(json.dumps(data), encoding="utf-8")


def _plant_old_parallel_records(root, old_program=True):
    ProjectScanning(root, gitignore=None).scan_parallel()
    for rel in CACHED_SOURCES:
        entry_file = root / ".headrace" / "cache" / "files" / OptimizedCache._file_name(rel)
        entry = json.loads(entry_file.read_text(encoding="utf-8"))
        data = entry["data"]
        del data["language"]
        data["functions"] = data["top_level_functions"] = ["planted_fn"]
        if old_program:
            data["format"] = _older(data["format"])
        entry.pop("sig")
        entry["sig"] = _sign(parallel._SIGNATURE_PURPOSE, [entry["key"], entry["fingerprint"], entry["data"]])
        entry_file.write_text(json.dumps(entry), encoding="utf-8")


def _scan_in_new_process(root, mode, quiet=True):
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(SRC_PACKAGE.parent), env.get("PYTHONPATH")]))
    done = subprocess.run([sys.executable, "-c", SCAN_IN_NEW_PROCESS, str(root), mode], env=env,
                          capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr
    if quiet:
        assert "warning" not in done.stderr.lower(), done.stderr
    return json.loads(done.stdout.splitlines()[-1])


@pytest.mark.parametrize("mode, plant", [("warm-start", _plant_old_incremental_records),
                                         ("parallel", _plant_old_parallel_records)])
def test_a_new_process_parses_cache_entries_of_the_older_format_again(tmp_path, mode, plant):
    root = _old_cache_project(tmp_path / "proj")
    plant(root)
    result = _scan_in_new_process(root, mode)
    assert result["languages"] == {"javascript": 1, "python": 1}
    assert result["functions"] == ["fetchItems", "load_items"]
    assert result["warnings"] == ([] if mode == "parallel" else _js_extra_line())
    if mode == "parallel":
        assert result["misses"] == len(CACHED_SOURCES)


@pytest.mark.parametrize("mode, plant", [("warm-start", _plant_old_incremental_records),
                                         ("parallel", _plant_old_parallel_records)])
def test_control_the_same_entries_in_the_current_format_are_reused(tmp_path, mode, plant):
    """Control: with the current format, the planted entries are reused, so the test above fails on the format alone"""
    root = _old_cache_project(tmp_path / "proj")
    plant(root, old_program=False)
    result = _scan_in_new_process(root, mode, quiet=False)
    assert result["functions"] == ["planted_fn"]


# ---------- Cache entries from before type-only imports and arrow-function lengths ----------

# A program before JS/TS type-only imports stopped being scan dependencies and arrow functions got line counts
TYPE_ONLY_CYCLE_FILES = {"package.json": "{}\n",
                         "src/a.ts": "import type { B } from './b';\nexport type A = { b: B };\n",
                         "src/b.ts": "import type { A } from './a';\nexport type B = { a: A };\n"}
TYPE_ONLY_SOURCES = ("src/a.ts", "src/b.ts")
# What a scan of the older program recorded: the type-only imports as dependencies
OLDER_IMPORTS = {"src/a.ts": ["./b"], "src/b.ts": ["./a"]}
TYPE_ONLY_SCAN_IN_NEW_PROCESS = """
import json, sys
from pathlib import Path
from headrace import Headrace
from headrace.scanning import ProjectScanning
root, mode = sys.argv[1:3]
if mode == "parallel":
    scanning = ProjectScanning(Path(root), gitignore=None)
    result = scanning.scan_parallel()
    misses = scanning.get_performance_stats()["parallel"]["cache_misses"]
    cycles = None
else:
    guard = Headrace(root)
    result = guard.scan_project()
    misses = None
    cycles = [s["cycle"] for s in guard.suggest_refactoring()
              if s["type"] == "circular_dependency" and s["kind"] == "file"]
print(json.dumps({"imports": {k: list(v) for k, v in result["imports"].items()}, "cycles": cycles,
                  "misses": misses}))
"""


def _type_only_project(root):
    _write(root, TYPE_ONLY_CYCLE_FILES)
    old = time.time() - 3600
    for rel in TYPE_ONLY_SOURCES:
        os.utime(root / rel, (old, old))
    return root


def _plant_pre_type_only_incremental_records(root):
    """Rewrite the signed incremental cache as that program wrote it: type-only imports recorded, re-signed
    with the local key (the record is trusted, so only its key can keep it from being reused)"""
    ProjectScanning(root, gitignore=None).project_map
    cache_file = root / ".headrace" / "cache" / "scan_cache.json"
    data = json.loads(cache_file.read_text(encoding="utf-8"))
    assert sorted(data) == sorted(TYPE_ONLY_SOURCES)
    for rel, record in data.items():
        result = record["scan_result"]
        result["imports"] = OLDER_IMPORTS[rel]
        result["_format"] = _older(result["_format"])
        record.pop("sig")
        record["sig"] = _sign(incremental._SIGNATURE_PURPOSE, incremental._signed_payload(rel, record))
    cache_file.write_text(json.dumps(data), encoding="utf-8")


def _plant_pre_type_only_parallel_records(root):
    ProjectScanning(root, gitignore=None).scan_parallel()
    for rel in TYPE_ONLY_SOURCES:
        entry_file = root / ".headrace" / "cache" / "files" / OptimizedCache._file_name(rel)
        entry = json.loads(entry_file.read_text(encoding="utf-8"))
        data = entry["data"]
        data["imports"] = OLDER_IMPORTS[rel]
        data["format"] = _older(data["format"])
        entry.pop("sig")
        entry["sig"] = _sign(parallel._SIGNATURE_PURPOSE, [entry["key"], entry["fingerprint"], entry["data"]])
        entry_file.write_text(json.dumps(entry), encoding="utf-8")


@pytest.mark.parametrize("mode, plant", [("warm-start", _plant_pre_type_only_incremental_records),
                                         ("parallel", _plant_pre_type_only_parallel_records)])
def test_entries_of_the_format_before_type_only_imports_are_parsed_again(tmp_path, mode, plant):
    """a.ts and b.ts import each other with `import type`: entries of the previous format, which recorded those
    imports, are parsed again, so the scan forms no cycle"""
    root = _type_only_project(tmp_path / "proj")
    plant(root)
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(SRC_PACKAGE.parent), env.get("PYTHONPATH")]))
    done = subprocess.run([sys.executable, "-c", TYPE_ONLY_SCAN_IN_NEW_PROCESS, str(root), mode], env=env,
                          capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout.splitlines()[-1])
    assert result["imports"] == {"src/a.ts": [], "src/b.ts": []}
    if mode == "parallel":
        assert result["misses"] == len(TYPE_ONLY_SOURCES)
    else:
        assert result["cycles"] == []
