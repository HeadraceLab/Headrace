"""Starting the tree-sitter worker process: the startup limit, the interpreter check, and the circuit breaker.

- The per-file time limit (HEADRACE_TREE_SITTER_TIMEOUT) counts from the request, after the handshake; starting the
  worker has its own limit, HEADRACE_TREE_SITTER_STARTUP_TIMEOUT (seconds, default 10; an invalid value is dropped with
  a warning once, as for the other two variables), so a worker that never answers the handshake fails the request
  with WORKER_FAILED instead of holding this process.
- The worker is sys.executable: when that cannot run code as a Python interpreter (the check parse_isolation makes
  for its trial-parse subprocess, shared here), no worker is started and the request fails with WORKER_FAILED.
- Circuit breaker: after MAX_CONSECUTIVE_FAILURES (3) consecutive requests that end in WORKER_FAILED, TIMED_OUT or
  OVER_MEMORY, the worker handle is disabled until HEADRACE_TREE_SITTER_RETRY_SECONDS have passed: meanwhile no worker
  is started, every request fails at once with WORKER_DISABLED, the scan takes the regex path, one warning is logged,
  and checks list "function length for JavaScript/TypeScript (tree-sitter worker disabled after repeated failures)";
  after that period the next request is tried once. A request that succeeds resets the count.
- An invalid HEADRACE_TREE_SITTER_MAX_KB is dropped with a warning once, like the other tree-sitter variables.
"""
import sys
import time
from pathlib import Path

import pytest

from headrace import Headrace, parse_isolation, tree_sitter_parser, ts_worker
from headrace.core import JS_FUNCTION_LENGTH_SKIPS
from headrace.scanner import ProjectScanner
from headrace.tree_sitter_parser import TreeSitterParser
from headrace.ts_worker import TreeSitterFailure, TreeSitterWorker

# The note of the checks not made for a file's language, last among its notes (ruling Q10 (a))
# unused imports alone for JS/TS and C++, whose methods per class runs off by default and says so (class-methods-check)
NOT_MADE = "unused imports: not made for this language"
OFF = "methods per class: off by default for this language (set size.max_class_methods)"

SRC = str(Path(__file__).resolve().parents[1] / "src")
STARTUP_ENV = "HEADRACE_TREE_SITTER_STARTUP_TIMEOUT"
TIMEOUT_ENV = "HEADRACE_TREE_SITTER_TIMEOUT"
RULES = ("layers:\n  - name: app\n    pattern: \"**\"\n    forbidden_dependencies: []\n"
         "size:\n  max_function_lines: 50\n")
JS = "function f() {\n  return 1;\n}\n"
DISABLED_NOTE = "function length for JavaScript/TypeScript (tree-sitter worker disabled after repeated failures)"


def _with_body(note, *between):
    """A function length note and the duplicate body check's note after it, with the same reason (CONFIG section 5);
    between: the notes of the size step that come between them (methods per class off by default)"""
    return [note, *between, note.replace("function length for ", "duplicate bodies for ", 1)]


def _stub(body: str, before: str = ""):
    """A worker command whose parse function is defined by body; before runs before the handshake is answered"""
    code = (f"import os, sys, time\nsys.path.insert(0, {SRC!r})\n{before}\nfrom headrace.ts_worker import run_worker\n"
            f"{body}\nrun_worker(parse=parse)\n")
    return [sys.executable, "-c", code]


ECHO = ("def parse(path, content):\n    return {'path': path, 'language': 'javascript', "
        "'functions': [{'name': 'f', 'line': 1, 'length': 3}], 'classes': [], 'imports': [], 'exports': [], 'calls': []}\n")
SLOW = "def parse(path, content):\n    time.sleep(30)\n    return None\n"
DIES = "def parse(path, content):\n    os._exit(3)\n"
# Dies for files named die*.js, answers the others
DIES_ON_REQUEST = ("def parse(path, content):\n    if os.path.basename(path).startswith('die'):\n        os._exit(3)\n"
                   "    return {'path': path, 'language': 'javascript', 'functions': [{'name': 'f', 'line': 1, 'length': 3}],"
                   " 'classes': [], 'imports': [], 'exports': [], 'calls': []}\n")
NEVER_ANSWERS = [sys.executable, "-c", "import sys, time\nsys.stdin.buffer.readline()\ntime.sleep(30)\n"]


@pytest.fixture
def workers():
    started = []

    def make(command):
        proxy = TreeSitterWorker(command=command)
        started.append(proxy)
        return proxy

    yield make
    for proxy in started:
        proxy.shutdown()


class _StubParser(TreeSitterParser):
    def __init__(self, worker):
        super().__init__()
        self._parsers = {"javascript": object(), "typescript": object()}
        self._worker = worker


def _project(tmp_path, files):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "package.json").write_text("{}\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _warnings(caplog, text):
    return [record.getMessage() for record in caplog.records if text in record.getMessage()]


# ---------- the startup limit ----------

@pytest.mark.parametrize("raw, expected", [(None, 10.0), ("", 10.0), ("0.5", 0.5), (" 3 ", 3.0)])
def test_startup_timeout_from_environment(monkeypatch, raw, expected):
    monkeypatch.delenv(STARTUP_ENV, raising=False)
    if raw is not None:
        monkeypatch.setenv(STARTUP_ENV, raw)
    assert ts_worker.startup_timeout_seconds() == expected
    assert ts_worker.STARTUP_TIMEOUT_ENV == STARTUP_ENV and ts_worker.DEFAULT_STARTUP_TIMEOUT == 10.0


@pytest.mark.parametrize("raw", ["abc", "0", "-1", "nan", "inf"])
def test_an_invalid_startup_timeout_falls_back_to_the_default_with_a_warning_once(monkeypatch, caplog, raw):
    monkeypatch.setenv(STARTUP_ENV, raw)
    ts_worker._warned.clear()
    with caplog.at_level("WARNING", logger="headrace"):
        assert ts_worker.startup_timeout_seconds() == 10.0
        assert ts_worker.startup_timeout_seconds() == 10.0
    assert len([m for m in _warnings(caplog, STARTUP_ENV) if "10" in m]) == 1


def test_a_worker_that_never_answers_the_handshake_fails_the_request_at_the_startup_limit(workers, monkeypatch):
    monkeypatch.setenv(STARTUP_ENV, "0.3")
    proxy = workers(NEVER_ANSWERS)
    started = time.monotonic()
    with pytest.raises(TreeSitterFailure) as info:
        proxy.parse("a.js", JS)
    assert time.monotonic() - started < 3.0
    assert info.value.reason == ts_worker.WORKER_FAILED
    assert "did not start within 0.3 seconds" in str(info.value)
    assert proxy.pid is None  # killed


def test_the_time_limit_counts_from_the_request_not_from_the_start(workers, monkeypatch):
    """A worker that takes longer to start than the per-file limit still answers a quick parse in time"""
    monkeypatch.setenv(TIMEOUT_ENV, "0.3")
    monkeypatch.delenv(STARTUP_ENV, raising=False)
    proxy = workers(_stub(ECHO, before="time.sleep(0.6)"))
    assert proxy.parse("a.js", JS)["functions"][0]["name"] == "f"


# ---------- the interpreter check, shared with parse isolation ----------

def test_the_interpreter_check_is_shared_with_parse_isolation(monkeypatch):
    monkeypatch.setattr(parse_isolation, "_child_check", None)
    assert parse_isolation.python_child_check() == (True, "")
    assert parse_isolation._child_check is True  # a definitive result is cached
    monkeypatch.setattr(parse_isolation.subprocess, "Popen", lambda *a, **k: pytest.fail("cached: no second check"))
    assert parse_isolation.python_child_check() == (True, "")
    monkeypatch.setattr(sys, "executable", "")
    assert parse_isolation.python_child_check() == (False, "sys.executable is empty")


def test_parse_isolation_keeps_its_own_warning_on_the_shared_check(monkeypatch, caplog):
    monkeypatch.setattr(parse_isolation, "python_child_check", lambda: (False, "/x/python cannot run as a Python interpreter"))
    parse_isolation._warned.clear()
    with caplog.at_level("WARNING", logger="headrace"):
        assert parse_isolation._python_child_works() is False
    assert _warnings(caplog, "parse isolation is unavailable, parsing directly instead") == [
        "/x/python cannot run as a Python interpreter; parse isolation is unavailable, parsing directly instead"]


def test_no_worker_is_started_when_the_interpreter_cannot_run_python(monkeypatch, caplog):
    monkeypatch.setattr(parse_isolation, "_child_check", False)
    monkeypatch.setattr(ts_worker.subprocess, "Popen", lambda *a, **k: pytest.fail("no worker should be started"))
    ts_worker._warned.clear()
    proxy = TreeSitterWorker()  # the default command: sys.executable
    with caplog.at_level("WARNING", logger="headrace"):
        for _ in range(2):
            with pytest.raises(TreeSitterFailure) as info:
                proxy.parse("a.js", JS)
            assert info.value.reason == ts_worker.WORKER_FAILED
            assert "cannot run as a Python interpreter" in str(info.value)
    assert len(_warnings(caplog, "the tree-sitter worker process is unavailable")) == 1


def test_a_given_command_is_not_subject_to_the_interpreter_check(monkeypatch, workers):
    monkeypatch.setattr(parse_isolation, "_child_check", False)
    assert workers(_stub(ECHO)).parse("a.js", JS)["functions"][0]["name"] == "f"


# ---------- the circuit breaker ----------

def test_three_consecutive_failures_disable_the_worker(workers, monkeypatch, caplog):
    assert ts_worker.MAX_CONSECUTIVE_FAILURES == 3
    proxy = workers(_stub(DIES))
    with caplog.at_level("WARNING", logger="headrace"):
        for name in ("a1.js", "a2.js", "a3.js"):  # three files: the same content again is not requested again
            with pytest.raises(TreeSitterFailure) as info:
                proxy.parse(name, JS)
            assert info.value.reason == ts_worker.WORKER_FAILED
        monkeypatch.setattr(ts_worker.subprocess, "Popen", lambda *a, **k: pytest.fail("disabled: no worker is started"))
        for _ in range(2):
            with pytest.raises(TreeSitterFailure) as info:
                proxy.parse("b.js", JS)
            assert info.value.reason == ts_worker.WORKER_DISABLED
            assert str(info.value) == "tree-sitter worker disabled after repeated failures"
        assert proxy.languages() is None and proxy.pid is None
    disabled = _warnings(caplog, "tree-sitter worker disabled after")
    assert len(disabled) == 1 and "3 consecutive failures" in disabled[0] and "regex path" in disabled[0]


def test_timeouts_count_as_failures(workers, monkeypatch):
    monkeypatch.setenv(TIMEOUT_ENV, "0.2")
    proxy = workers(_stub(SLOW))
    for name in ("a1.js", "a2.js", "a3.js"):  # three files: the same content again is not requested again
        with pytest.raises(TreeSitterFailure) as info:
            proxy.parse(name, JS)
        assert info.value.reason == ts_worker.TIMED_OUT
    with pytest.raises(TreeSitterFailure) as info:
        proxy.parse("a4.js", JS)
    assert info.value.reason == ts_worker.WORKER_DISABLED


def test_a_successful_request_resets_the_count(workers):
    proxy = workers(_stub(DIES_ON_REQUEST))
    for name in ("die1.js", "die2.js"):
        with pytest.raises(TreeSitterFailure):
            proxy.parse(name, JS)
    assert proxy.parse("ok.js", JS)["functions"][0]["name"] == "f"
    for name in ("die3.js", "die4.js"):
        with pytest.raises(TreeSitterFailure):
            proxy.parse(name, JS)
    assert proxy.parse("ok.js", JS)["functions"][0]["name"] == "f"  # still enabled: never three in a row
    for name in ("die5.js", "die6.js", "die7.js"):
        with pytest.raises(TreeSitterFailure) as info:
            proxy.parse(name, JS)
    assert info.value.reason == ts_worker.WORKER_FAILED
    with pytest.raises(TreeSitterFailure) as info:
        proxy.parse("ok.js", JS)
    assert info.value.reason == ts_worker.WORKER_DISABLED


def test_the_check_lists_the_disabled_worker_and_the_scan_takes_the_regex_path(tmp_path, workers, monkeypatch, caplog):
    proxy = workers(_stub(DIES))
    parser = _StubParser(proxy)
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", parser)
    root = _project(tmp_path, {"src/a.js": JS, "src/b.js": JS})
    guard = Headrace(str(root))
    failed = JS_FUNCTION_LENGTH_SKIPS[ts_worker.WORKER_FAILED]
    assert JS_FUNCTION_LENGTH_SKIPS[ts_worker.WORKER_DISABLED] == DISABLED_NOTE
    # The first check scans the project when tree-sitter is installed here (two failed requests, one per file) and
    # then checks the file, whose content is remembered: not requested again, not counted again. The same for the
    # other file. A file whose content has changed is a new request, the third failure: the breaker trips (during
    # that scan, and the check says so; without tree-sitter here the check's own request is the third one and gets
    # the failure note), and from then on every check says the worker is disabled
    result = guard.check_file("src/a.js")
    assert result.go_ahead is True and result.skipped_checks == _with_body(failed, OFF) + [NOT_MADE]
    assert guard.check_file("src/b.js").skipped_checks == _with_body(failed, OFF) + [NOT_MADE]
    assert proxy._failures == 2 and proxy._disabled is False
    (root / "src" / "a.js").write_text("function f() {\n  return 2;\n}\n", encoding="utf-8")
    result = guard.check_file("src/a.js")
    assert result.go_ahead is True and result.skipped_checks in (_with_body(DISABLED_NOTE, OFF) + [NOT_MADE],
                                                                  _with_body(failed, OFF) + [NOT_MADE])
    assert proxy._disabled is True
    (root / "src" / "b.js").write_text("function f() {\n  return 3;\n}\n", encoding="utf-8")
    assert guard.check_file("src/b.js").skipped_checks == _with_body(DISABLED_NOTE, OFF) + [NOT_MADE]
    scanner = ProjectScanner(root, "javascript", gitignore=None)
    scanner._ts_parser, scanner._use_tree_sitter = parser, True
    with caplog.at_level("WARNING", logger="headrace"):
        entry = scanner.scan()["files"][0]
    assert entry["functions"] == ["f"] and entry["function_lines"] == {"f": 0}
    assert entry["warning"] == tree_sitter_parser.FAILURE_WARNINGS[ts_worker.WORKER_DISABLED]
    assert entry["warning"].startswith("tree-sitter worker disabled after repeated failures; the regex path was used")


# ---------- the size limit's invalid values ----------

@pytest.mark.parametrize("raw", ["abc", "0", "-3", "nan"])
def test_an_invalid_size_limit_falls_back_to_the_default_with_a_warning_once(monkeypatch, caplog, raw):
    monkeypatch.setenv(tree_sitter_parser.TREE_SITTER_MAX_KB_ENV, raw)
    ts_worker._warned.clear()
    with caplog.at_level("WARNING", logger="headrace"):
        assert tree_sitter_parser.tree_sitter_max_bytes() == 256 * 1024
        assert tree_sitter_parser.tree_sitter_max_bytes() == 256 * 1024
    assert len([m for m in _warnings(caplog, tree_sitter_parser.TREE_SITTER_MAX_KB_ENV) if "256" in m]) == 1


def test_a_valid_size_limit_logs_nothing(monkeypatch, caplog):
    monkeypatch.setenv(tree_sitter_parser.TREE_SITTER_MAX_KB_ENV, "64")
    ts_worker._warned.clear()
    with caplog.at_level("WARNING", logger="headrace"):
        assert tree_sitter_parser.tree_sitter_max_bytes() == 64 * 1024
    assert _warnings(caplog, tree_sitter_parser.TREE_SITTER_MAX_KB_ENV) == []
