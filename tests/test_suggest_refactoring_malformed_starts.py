"""A cached entry whose function_definition_starts is not a dict (review finding L3 of 2026-11-20): the cache reader
copies the field as it is, so a list in an entry with a correct signature reached the large-function suggestions,
which raised AttributeError. There such a value counts as absent: the suggestions of that file are those of an entry
without first lines (no line key), and nothing is raised. Planted change: the old expression
(entry.get("function_definition_starts") or {}).get(name)"""
import json
import os
import time

from headrace import Headrace, incremental, parallel, utils
from headrace.incremental import IncrementalScanner
from headrace.parallel import OptimizedCache
from headrace.scanning import ProjectScanning

MALFORMED = [[1, 64], 64]


def _function(name: str, lines: int) -> str:
    return f"def {name}():\n" + "    x = 1\n" * (lines - 2) + "    return x\n\n\n"


def _container(name: str, own: int, nested: int) -> str:
    inner = "    def inner():\n" + "        y = 1\n" * (nested - 2) + "        return y\n"
    return f"def {name}():\n{inner}" + "    x = 1\n" * (own - 2) + "    return x\n\n\n"


def _project(root):
    """a.py defines an 81-line leaf f and a container f (119 lines, 81 of its own), past the range of Python's function
    limit (design A); old enough for the cache to keep"""
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "a.py").write_text(_function("f", 81) + _container("f", 81, 38), encoding="utf-8")
    old = time.time() - 3600
    os.utime(root / "a.py", (old, old))
    return root


def _large(suggestions):
    return [s for s in suggestions if s["type"] == "large_function" and s["file"] == "a.py"]


def _plant_incremental(root, value):
    """Scan once (writing the signed incremental cache), then set a.py's function_definition_starts to value (None:
    remove it) and sign the entry again with the local key"""
    assert Headrace(str(root)).project_map["files"][0]["function_definition_starts"]
    path = root / ".headrace" / "cache" / "scan_cache.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    record = data["a.py"]
    record.pop("sig")
    if value is None:
        record["scan_result"].pop("function_definition_starts")
    else:
        record["scan_result"]["function_definition_starts"] = value
    record["sig"] = utils.sign_record(utils.cache_key(), incremental._SIGNATURE_PURPOSE,
                                      incremental._signed_payload("a.py", record))
    path.write_text(json.dumps(data), encoding="utf-8")
    assert IncrementalScanner(root, gitignore=None)._cache["a.py"].trusted is True


def test_the_incremental_cache_path_gives_the_suggestions_without_first_lines(tmp_path):
    without = _project(tmp_path / "without")
    _plant_incremental(without, None)
    expected = _large(Headrace(str(without)).suggest_refactoring())
    malformed = _project(tmp_path / "malformed")
    _plant_incremental(malformed, MALFORMED)
    guard = Headrace(str(malformed))
    assert guard.project_map["files"][0]["function_definition_starts"] == MALFORMED
    found = _large(guard.suggest_refactoring())
    assert len(found) == 2 and not any("line" in s for s in found)
    assert found == expected


def _plant_parallel(root, value):
    """Scan once in parallel (writing the signed file cache), then set a.py's function_definition_starts to value
    (None: remove it) and sign the entry again with the local key"""
    ProjectScanning(str(root), "python", gitignore=None).scan_parallel()
    path = root / ".headrace" / "cache" / "files" / OptimizedCache._file_name("a.py")
    entry = json.loads(path.read_text(encoding="utf-8"))
    entry.pop("sig")
    if value is None:
        entry["data"].pop("function_definition_starts")
    else:
        entry["data"]["function_definition_starts"] = value
    entry["sig"] = utils.sign_record(utils.cache_key(), parallel._SIGNATURE_PURPOSE,
                                     [entry["key"], entry["fingerprint"], entry["data"]])
    path.write_text(json.dumps(entry), encoding="utf-8")


def _parallel_suggestions(root):
    scanning = ProjectScanning(str(root), "python", gitignore=None)
    project_map = scanning.scan_parallel()
    assert scanning.get_performance_stats()["parallel"]["cache_hits"] == 1
    return project_map, _large(Headrace(str(root))._checker.suggest_refactoring(project_map))


def test_the_parallel_cache_path_gives_the_suggestions_without_first_lines(tmp_path):
    """The parallel scan reads its cache with the same reader (scan_cache._info_from_cache); its scan results are
    passed to the suggestions of the core checker"""
    without = _project(tmp_path / "without")
    _plant_parallel(without, None)
    expected = _parallel_suggestions(without)[1]
    malformed = _project(tmp_path / "malformed")
    _plant_parallel(malformed, MALFORMED)
    project_map, found = _parallel_suggestions(malformed)
    assert project_map["files"][0]["function_definition_starts"] == MALFORMED
    assert len(found) == 2 and not any("line" in s for s in found)
    assert found == expected
