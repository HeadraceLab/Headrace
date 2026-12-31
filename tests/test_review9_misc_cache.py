"""Review round 9, R1: indefinite parse_errors such as trial-parse timeouts or memory overruns are not cached long
term; the key of a cached entry includes the parse isolation level.

A parse_error from a trial-parse timeout (high load, a temporarily lowered limit) used to be written to
.headrace/cache/scan_cache.json, and the signature did not include the isolation level either: after switching
back to the default limits or to off, every new process read this stale result until the file was modified.
As a result, the file's own functions, classes and imports vanished from project_map (hiding circular
dependencies), while the single-file check result was correct.

Contract C9-1: the "code too complex" raised by parse isolation is a subclass of MemoryError with a boolean attribute
transient; a True result depends on machine load and limits and is written to neither the incremental cache nor
the parallel cache (the current scan result still carries the parse_error), while a False one (an import name
rejected outright as too long) is definitive and can be cached. Exception classes of our own simulate both kinds.

The key: the level is appended at suspicious or all; at off it is exactly the same as without the option.

The files in these cases all get a modification time one hour ago: entries whose modification time was within
RACY_WINDOW of the recording time are never reused anyway, which would hide the problem.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from headrace import derived, utils
from headrace.scanning import ProjectScanning, _content_hash_suffix

SRC = Path(__file__).resolve().parent.parent / "src"
MODE_ENV = "HEADRACE_PARSE_ISOLATION"
MARKER = "# big-data-table"
BIG = MARKER + "\nimport json\n\n\nclass Table:\n    pass\n\n\ndef lookup(key):\n    return json.dumps(key)\n"
OTHER = "def other():\n    return 1\n"
# An import name with 400 segments: rejected outright at suspicious / all (a definitive result), parsed as usual at off
LONG_IMPORT = "import " + ".".join(["seg"] * 400) + "\n\n\ndef after_import():\n    return 1\n"


class TransientComplexity(MemoryError):
    """Simulates a trial-parse timeout or memory overrun: depends on load and limits, must not be cached long term"""
    transient = True


class SettledComplexity(MemoryError):
    """Simulates a definitive result (an import name rejected outright as too long)"""
    transient = False


def write_old(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    old = time.time() - 3600
    os.utime(path, (old, old))


def make_project(root, big=BIG):
    write_old(root / "pyproject.toml", "")
    write_old(root / "pkg" / "big.py", big)
    write_old(root / "pkg" / "other.py", OTHER)
    return root


class ParseSpy:
    """Wraps utils.parse_python_ast: records the parsed files; when fail is not None, source carrying the marker
    raises that exception"""

    def __init__(self, monkeypatch):
        self.calls = []
        self.fail = None
        original = utils.parse_python_ast

        def spy(source, filename="<unknown>"):
            self.calls.append(filename)
            if self.fail is not None and MARKER in source:
                raise self.fail
            return original(source, filename)

        monkeypatch.setattr(utils, "parse_python_ast", spy)

    def parsed(self, name):
        return self.calls.count(name)


def entry(project_map, path):
    return next(item for item in project_map["files"] if item["path"] == path)


def disk_records(root):
    path = root / ".headrace" / "cache" / "scan_cache.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


@pytest.fixture
def mode(monkeypatch):
    def set_mode(value):
        monkeypatch.setenv(MODE_ENV, value)
    set_mode("suspicious")
    return set_mode


# ---------- indefinite results are not written to the incremental cache ----------

def test_transient_failure_is_reparsed_by_the_next_process(tmp_path, monkeypatch, mode):
    root = make_project(tmp_path / "proj")
    spy = ParseSpy(monkeypatch)
    spy.fail = TransientComplexity("code too complex: trial parse exceeded 0.05 seconds")
    first = ProjectScanning(root, "python", gitignore=None).project_map
    big = entry(first, "pkg/big.py")
    assert "code too complex" in big["parse_error"], "the current scan result still carries the parse_error"
    assert "lookup" not in first["functions"]
    assert "pkg/big.py" not in disk_records(root), "an indefinite result is not written to the on-disk incremental cache"
    assert "pkg/other.py" in disk_records(root), "other files are cached as usual"

    spy.fail = None
    spy.calls.clear()
    second = ProjectScanning(root, "python", gitignore=None).project_map  # a new scanner: only the disk cache is available
    assert spy.parsed("pkg/big.py") == 1, "a new process must re-parse this file"
    assert spy.parsed("pkg/other.py") == 0, "other files reuse the cache as usual"
    assert entry(second, "pkg/big.py").get("parse_error") is None
    assert second["functions"]["lookup"]["file"] == "pkg/big.py"
    assert second["classes"]["Table"]["file"] == "pkg/big.py"
    assert second["imports"]["pkg/big.py"] == ["json"]


def test_transient_failure_does_not_reparse_on_every_access(tmp_path, monkeypatch, mode):
    """Within one process an unchanged file is not trial-parsed again: the MCP server checks for changes after
    every tool call and must not spend seconds retrying each time"""
    root = make_project(tmp_path / "proj")
    spy = ParseSpy(monkeypatch)
    spy.fail = TransientComplexity("code too complex: trial parse used more than 1 MB of memory")
    scanning = ProjectScanning(root, "python", gitignore=None)
    scanning.project_map
    spy.calls.clear()
    assert scanning.has_changes() is False
    again = scanning.project_map
    assert spy.calls == []
    assert "code too complex" in entry(again, "pkg/big.py")["parse_error"]


def test_transient_failure_replaces_an_earlier_good_record(tmp_path, monkeypatch, mode):
    """An earlier successful entry is on disk and this trial parse fails indefinitely: the old entry must not survive
    the write either (even though the file content is unchanged)"""
    root = make_project(tmp_path / "proj")
    spy = ParseSpy(monkeypatch)
    ProjectScanning(root, "python", gitignore=None).project_map
    assert "pkg/big.py" in disk_records(root)
    scanning = ProjectScanning(root, "python", gitignore=None)
    scanning.invalidate_cache()           # force a full re-parse (the same as the full scan after the TTL expires)
    spy.fail = TransientComplexity("code too complex: trial parse exceeded 5 seconds")
    assert "code too complex" in entry(scanning.project_map, "pkg/big.py")["parse_error"]
    assert "pkg/big.py" not in disk_records(root)
    spy.fail = None
    spy.calls.clear()
    assert entry(ProjectScanning(root, "python", gitignore=None).project_map, "pkg/big.py").get("parse_error") is None
    assert spy.parsed("pkg/big.py") == 1


def test_settled_failure_is_cached(tmp_path, monkeypatch, mode):
    root = make_project(tmp_path / "proj")
    spy = ParseSpy(monkeypatch)
    spy.fail = SettledComplexity("code too complex: a name in the import statement has more than 256 segments")
    ProjectScanning(root, "python", gitignore=None).project_map
    assert "pkg/big.py" in disk_records(root), "a definitive result is cached as usual"
    spy.calls.clear()
    second = ProjectScanning(root, "python", gitignore=None).project_map
    assert spy.parsed("pkg/big.py") == 0
    assert "code too complex" in entry(second, "pkg/big.py")["parse_error"]


def test_plain_memory_error_without_flag_is_cached(tmp_path, monkeypatch, mode):
    """A MemoryError with no transient attribute (for example over 4 MB on 3.10) is treated as definitive and cached
    as before"""
    root = make_project(tmp_path / "proj")
    spy = ParseSpy(monkeypatch)
    spy.fail = MemoryError("source exceeds 4 MB, Python 3.10 cannot safely parse it")
    ProjectScanning(root, "python", gitignore=None).project_map
    spy.calls.clear()
    ProjectScanning(root, "python", gitignore=None).project_map
    assert spy.parsed("pkg/big.py") == 0


# ---------- indefinite results are not written to the parallel cache ----------

def test_parallel_cache_skips_transient_failure(tmp_path, monkeypatch, mode):
    root = make_project(tmp_path / "proj")
    spy = ParseSpy(monkeypatch)
    spy.fail = TransientComplexity("code too complex: trial parse exceeded 0.05 seconds")
    first = ProjectScanning(root, "python", gitignore=None).scan_parallel()
    assert "code too complex" in entry(first, "pkg/big.py")["parse_error"]

    spy.fail = None
    spy.calls.clear()
    scanning = ProjectScanning(root, "python", gitignore=None)
    second = scanning.scan_parallel()
    assert spy.parsed("pkg/big.py") == 1
    assert spy.parsed("pkg/other.py") == 0
    assert entry(second, "pkg/big.py").get("parse_error") is None
    assert second["functions"]["lookup"]["file"] == "pkg/big.py"
    stats = scanning.get_performance_stats()["parallel"]
    assert (stats["cache_hits"], stats["cache_misses"]) == (1, 1)


def test_parallel_cache_keeps_settled_failure(tmp_path, monkeypatch, mode):
    root = make_project(tmp_path / "proj")
    spy = ParseSpy(monkeypatch)
    spy.fail = SettledComplexity("code too complex: a name in the import statement has more than 256 segments")
    ProjectScanning(root, "python", gitignore=None).scan_parallel()
    spy.calls.clear()
    second = ProjectScanning(root, "python", gitignore=None).scan_parallel()
    assert spy.parsed("pkg/big.py") == 0
    assert "code too complex" in entry(second, "pkg/big.py")["parse_error"]


# ---------- the key of a cached entry includes the isolation level ----------

SWITCHES = [("suspicious", "off"), ("off", "suspicious"), ("all", "off"), ("off", "all")]


def _long_import_error(project_map):
    return entry(project_map, "pkg/big.py").get("parse_error")


@pytest.mark.parametrize("before, after", SWITCHES)
def test_switching_mode_does_not_reuse_records(tmp_path, mode, before, after):
    root = make_project(tmp_path / "proj", big=MARKER + "\n" + LONG_IMPORT)
    mode(before)
    first = ProjectScanning(root, "python", gitignore=None).project_map
    assert (_long_import_error(first) is None) == (before == "off")
    mode(after)
    second = ProjectScanning(root, "python", gitignore=None).project_map
    if after == "off":
        assert _long_import_error(second) is None, "the off level must not reuse a definitive rejection from an isolation level"
        assert second["functions"]["after_import"]["file"] == "pkg/big.py"
    else:
        assert "code too complex" in _long_import_error(second), "an isolation level must not reuse a successful parse from the off level"


@pytest.mark.parametrize("before, after", SWITCHES)
def test_switching_mode_does_not_reuse_parallel_records(tmp_path, mode, before, after):
    root = make_project(tmp_path / "proj", big=MARKER + "\n" + LONG_IMPORT)
    mode(before)
    ProjectScanning(root, "python", gitignore=None).scan_parallel()
    mode(after)
    second = ProjectScanning(root, "python", gitignore=None).scan_parallel()
    assert (_long_import_error(second) is None) == (after == "off")


def test_the_key_differs_per_mode(tmp_path, mode):
    scanning = ProjectScanning(make_project(tmp_path / "proj"), "python", gitignore=None)
    seen = {}
    for value in ("off", "suspicious", "all"):
        mode(value)
        seen[value] = scanning._entry_key()
    assert len(set(seen.values())) == 3


def test_default_mode_key_is_the_suspicious_one(tmp_path, monkeypatch, mode):
    scanning = ProjectScanning(make_project(tmp_path / "proj"), "python", gitignore=None)
    suspicious = scanning._entry_key()
    monkeypatch.delenv(MODE_ENV)
    assert scanning._entry_key() == suspicious


def test_off_key_is_unchanged(tmp_path, mode):
    """The off level is exactly the same as not having the option, cache entries included: a cache left without an
    isolation level is reused as usual, and vice versa"""
    root = make_project(tmp_path / "proj")
    mode("off")
    scanning = ProjectScanning(root, "python", gitignore=None)
    parser = scanning._parser_name()
    suffix = _content_hash_suffix(scanning.content_thresholds)
    key = f"{derived.program_token()}:{derived.interpreter_token()}:python:{parser}{suffix}"
    assert scanning._entry_key() == key
    scanning.project_map
    records = disk_records(root)
    assert {record["scan_result"]["_format"] for record in records.values()} == {key}


# ---------- end to end: a real trial parse over its limit; a new process scanning with default limits recovers ----------

CHILD = r"""
import json, sys
from pathlib import Path
from headrace.scanning import ProjectScanning
pm = ProjectScanning(Path(sys.argv[1]), "python", gitignore=None).project_map
item = next(f for f in pm["files"] if f["path"] == "pkg/big.py")
print(json.dumps({"parse_error": item.get("parse_error"), "has_lookup": "lookup" in pm["functions"]}))
"""


def _scan_in_child(root, **env_overrides):
    env = {k: v for k, v in os.environ.items() if not k.startswith("HEADRACE_PARSE_")}
    env["PYTHONPATH"] = str(SRC) + os.pathsep + env.get("PYTHONPATH", "")
    env.update(env_overrides)
    done = subprocess.run([sys.executable, "-c", CHILD, str(root)], capture_output=True, text=True, env=env,
                          timeout=120)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_real_trial_limit_failure_recovers_in_the_next_process(tmp_path):
    from headrace import parse_isolation
    # A normal data file of about 1.2 MB: over 1 MB, so it is trial-parsed first; the subprocess takes about
    # 0.1 seconds to parse, leaving the memory polling ample time
    table = MARKER + "\nimport json\n\n\ndef lookup(key):\n    return json.dumps(key)\n\n\nDATA = [\n" + \
        "".join(f"    {i},\n" for i in range(110000)) + "]\n"
    assert len(table) > parse_isolation.ISOLATE_ABOVE_CHARS, "must be large enough to trigger a trial parse"
    root = make_project(tmp_path / "proj", big=table)
    probe = None
    try:
        with pytest.MonkeyPatch.context() as mp:
            mp.setenv(parse_isolation.MEMORY_ENV, "1")
            mp.setenv(MODE_ENV, "suspicious")
            parse_isolation.guard(table)
    except MemoryError as e:
        probe = e
    if probe is None:
        pytest.skip("cannot start the trial-parse subprocess on this machine; trial parse falls back to direct parsing")
    assert getattr(probe, "transient", None) is True, "a trial parse over the memory limit is an indefinite result (contract C9-1)"
    first = _scan_in_child(root, HEADRACE_PARSE_MEMORY_MB="1")
    assert "code too complex" in first["parse_error"] and not first["has_lookup"]
    second = _scan_in_child(root)
    assert second == {"parse_error": None, "has_lookup": True}


# ---------- incremental cache API: entries used only for change detection within this process ----------

def test_non_durable_entry_is_neither_saved_nor_reused(tmp_path):
    from headrace.incremental import IncrementalScanner
    root = make_project(tmp_path / "proj")
    scanner = IncrementalScanner(root, gitignore=None)
    scanner.update_cache("pkg/big.py", {"functions": []}, save=False, durable=False)
    scanner.update_cache("pkg/other.py", {"functions": ["other"]}, save=False)
    # Move the recording time forward past RACY_WINDOW: durable is then the only missing condition for reuse
    for entry_ in scanner._cache.values():
        entry_.last_scan_time = time.time() + 10
    assert scanner.reusable_result("pkg/big.py") is None
    assert scanner.reusable_result("pkg/other.py") is not None
    assert scanner.is_changed("pkg/big.py") is False, "still used for change detection within this process"
    scanner._save_cache()
    assert set(IncrementalScanner(root, gitignore=None)._cache) == {"pkg/other.py"}
