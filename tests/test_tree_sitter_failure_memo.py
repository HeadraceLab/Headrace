"""Failed tree-sitter requests are remembered by content: the worker handle keeps the most recent failed (path,
content digest) pairs, and a request for the same content fails at once with the remembered reason, without counting
toward the circuit breaker, waiting for a limit, or starting the worker again.

- check_file scans the project (the scanner parses the file through the process-wide handle) and then measures the
  file's functions with the global parser, so the same content is requested twice: a worker that cannot start used to
  cost the file two failures and two startup limits; now it costs one of each. Repeated check_file calls on the same
  file, as an MCP client makes, no longer accumulate failures.
- A request that succeeds forgets the entry, other content for the same path is parsed, the handle keeps the most
  recent RECENT_FAILURES entries, and an entry expires after HEADRACE_TREE_SITTER_RETRY_SECONDS (the breaker's own
  period), so a long-running process tries the content again once the cause may be gone.
- A failed start kept on the handle follows the same rule: the first request is charged and remembered, and after a
  counted failure the handshake (languages()) does not start the worker again; the next request for other content
  does. The remembered failure is not counted: TreeSitterFailure.counted is False.
"""
import sys
import time
from pathlib import Path

import pytest

from headrace import Headrace, tree_sitter_parser, ts_worker
from headrace.core import JS_FUNCTION_LENGTH_SKIPS
from headrace.tools.check_tools import CheckFileTool
from headrace.tree_sitter_parser import TreeSitterParser
from headrace.ts_worker import TreeSitterFailure, TreeSitterWorker

# The note of the checks not made for a file's language, last among its notes (ruling Q10 (a))
# unused imports alone for JS/TS and C++, whose methods per class runs off by default and says so (class-methods-check)
NOT_MADE = "unused imports: not made for this language"
OFF = "methods per class: off by default for this language (set size.max_class_methods)"

SRC = str(Path(__file__).resolve().parents[1] / "src")
STARTUP_ENV = "HEADRACE_TREE_SITTER_STARTUP_TIMEOUT"
TIMEOUT_ENV = "HEADRACE_TREE_SITTER_TIMEOUT"
RETRY_ENV = "HEADRACE_TREE_SITTER_RETRY_SECONDS"
RULES = ("layers:\n  - name: app\n    pattern: \"**\"\n    forbidden_dependencies: []\n"
         "size:\n  max_function_lines: 50\n")
JS = "function f() {\n  return 1;\n}\n"
OTHER_JS = "function f() {\n  return 2;\n}\n"
RESULT = ("{'path': path, 'language': 'javascript', 'functions': [{'name': 'f', 'line': 1, 'length': 3}], "
          "'classes': [], 'imports': [], 'exports': [], 'calls': []}")


def _with_body(note, *between):
    """A function length note and the duplicate body check's note after it, with the same reason (CONFIG section 5);
    between: the notes of the size step that come between them (methods per class off by default)"""
    return [note, *between, note.replace("function length for ", "duplicate bodies for ", 1)]


def _stub(body: str):
    code = (f"import os, sys, time\nsys.path.insert(0, {SRC!r})\nfrom headrace.ts_worker import run_worker\n"
            f"{body}\nrun_worker(parse=parse)\n")
    return [sys.executable, "-c", code]


SLOW = "def parse(path, content):\n    time.sleep(30)\n    return None\n"
# Dies for files named die*.js, answers the others
DIES_ON_REQUEST = (f"def parse(path, content):\n    if os.path.basename(path).startswith('die'):\n        os._exit(3)\n"
                   f"    return {RESULT}\n")
# Sleeps while the flag file exists, answers otherwise
SLOW_WHILE_FLAG = (f"def parse(path, content):\n    if os.path.exists(sys.argv[1]):\n        time.sleep(30)\n"
                   f"    return {RESULT}\n")
# Sleeps for content that mentions "slow", answers the rest
SLOW_CONTENT = (f"def parse(path, content):\n    if 'slow' in content:\n        time.sleep(30)\n    return {RESULT}\n")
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


@pytest.fixture
def no_new_worker(monkeypatch):
    monkeypatch.setattr(ts_worker.subprocess, "Popen", lambda *a, **k: pytest.fail("no worker should be started"))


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


def _timed(call):
    started = time.monotonic()
    with pytest.raises(TreeSitterFailure) as info:
        call()
    return info.value, time.monotonic() - started


# ---------- the same content fails at once, without counting ----------

def test_a_timed_out_request_is_not_parsed_again_for_the_same_content(workers, monkeypatch):
    monkeypatch.setenv(TIMEOUT_ENV, "0.3")
    proxy = workers(_stub(SLOW))
    failure, took = _timed(lambda: proxy.parse("a.js", JS))
    assert failure.reason == ts_worker.TIMED_OUT and failure.counted is True and took >= 0.3
    assert proxy._failures == 1 and proxy.pid is None
    # The same content again: the remembered reason at once, nothing counted, no worker started
    monkeypatch.setattr(ts_worker.subprocess, "Popen", lambda *a, **k: pytest.fail("no worker should be started"))
    for _ in range(3):
        failure, took = _timed(lambda: proxy.parse("a.js", JS))
        assert failure.reason == ts_worker.TIMED_OUT and failure.counted is False
        assert "exceeded 0.3 seconds" in str(failure)
        assert took < 0.1
    assert proxy._failures == 1 and proxy._disabled is False and proxy.pid is None


def test_other_content_for_the_same_path_is_parsed_and_counted(workers, monkeypatch):
    monkeypatch.setenv(TIMEOUT_ENV, "0.3")
    proxy = workers(_stub(SLOW))
    _timed(lambda: proxy.parse("a.js", JS))
    failure, took = _timed(lambda: proxy.parse("a.js", OTHER_JS))
    assert failure.reason == ts_worker.TIMED_OUT and failure.counted is True and took >= 0.3
    assert proxy._failures == 2
    # And the same content under another path is a new request too
    failure, took = _timed(lambda: proxy.parse("b.js", JS))
    assert failure.counted is True and took >= 0.3
    assert proxy._failures == 3 and proxy._disabled is True


def test_a_request_that_ends_the_worker_is_remembered_too(workers):
    proxy = workers(_stub(DIES_ON_REQUEST))
    failure, _ = _timed(lambda: proxy.parse("die1.js", JS))
    assert failure.reason == ts_worker.WORKER_FAILED and proxy._failures == 1
    for _ in range(3):
        failure, took = _timed(lambda: proxy.parse("die1.js", JS))
        assert failure.reason == ts_worker.WORKER_FAILED and failure.counted is False and took < 0.1
    assert proxy._failures == 1 and proxy._disabled is False
    assert proxy.parse("ok.js", JS)["functions"][0]["name"] == "f"  # the next request starts the worker again
    assert proxy._failures == 0


def test_a_remembered_failure_does_not_stop_the_count_from_resetting(workers):
    """A success between remembered failures still resets the breaker's count"""
    proxy = workers(_stub(DIES_ON_REQUEST))
    for name in ("die1.js", "die2.js"):
        _timed(lambda: proxy.parse(name, JS))
    assert proxy._failures == 2
    assert proxy.parse("ok.js", JS)["functions"][0]["name"] == "f"
    assert proxy._failures == 0
    _timed(lambda: proxy.parse("die1.js", JS))  # remembered
    assert proxy._failures == 0


# ---------- what the handle forgets ----------

def test_a_successful_parse_forgets_the_entry(workers, monkeypatch, tmp_path):
    monkeypatch.setenv(TIMEOUT_ENV, "0.2")
    monkeypatch.setenv(RETRY_ENV, "0.3")
    flag = tmp_path / "slow"
    flag.write_text("", encoding="utf-8")
    proxy = workers(_stub(SLOW_WHILE_FLAG) + [str(flag)])
    failure, _ = _timed(lambda: proxy.parse("a.js", JS))
    assert failure.reason == ts_worker.TIMED_OUT
    flag.unlink()
    failure, took = _timed(lambda: proxy.parse("a.js", JS))  # still remembered, within the period
    assert failure.counted is False and took < 0.1
    time.sleep(0.35)
    assert proxy.parse("a.js", JS)["functions"][0]["name"] == "f"
    assert proxy._recent_failures == {} and proxy._failures == 0


def test_a_file_that_parses_again_is_forgotten_whatever_its_content_was(workers, monkeypatch):
    """A changed file that parses drops the entries of its path: the old content, if it comes back, is a new request"""
    monkeypatch.setenv(TIMEOUT_ENV, "0.3")
    proxy = workers(_stub(SLOW_CONTENT))
    slow = "function f() {\n  return 'slow';\n}\n"
    _timed(lambda: proxy.parse("a.js", slow))
    _timed(lambda: proxy.parse("b.js", slow))
    assert proxy._failures == 2
    assert proxy.parse("a.js", JS)["functions"][0]["name"] == "f"
    assert [path for path, _ in proxy._recent_failures] == ["b.js"]
    failure, took = _timed(lambda: proxy.parse("a.js", slow))  # the old content again: parsed again, counted
    assert failure.counted is True and took >= 0.3 and proxy._failures == 1
    failure, took = _timed(lambda: proxy.parse("b.js", slow))  # still remembered
    assert failure.counted is False and took < 0.1


def test_an_entry_expires_after_the_retry_period(workers, monkeypatch):
    monkeypatch.setenv(TIMEOUT_ENV, "0.2")
    monkeypatch.setenv(RETRY_ENV, "0.3")
    proxy = workers(_stub(SLOW))
    _timed(lambda: proxy.parse("a.js", JS))
    time.sleep(0.35)
    failure, took = _timed(lambda: proxy.parse("a.js", JS))
    assert failure.counted is True and took >= 0.2
    assert proxy._failures == 2


def test_the_handle_keeps_the_most_recent_entries(workers, monkeypatch):
    assert ts_worker.RECENT_FAILURES == 64
    monkeypatch.setattr(ts_worker, "RECENT_FAILURES", 2)
    proxy = workers(_stub(DIES_ON_REQUEST))
    for name in ("die1.js", "die2.js", "die3.js"):
        _timed(lambda: proxy.parse(name, JS))
        assert proxy.parse("ok.js", JS)["functions"][0]["name"] == "f"  # keeps the breaker from tripping
    assert [path for path, _ in proxy._recent_failures] == ["die2.js", "die3.js"]
    _timed(lambda: proxy.parse("die3.js", JS))
    assert proxy._failures == 0  # remembered
    _timed(lambda: proxy.parse("die1.js", JS))
    assert proxy._failures == 1  # forgotten: parsed again and counted


def test_reset_failures_forgets_the_entries(workers):
    proxy = workers(_stub(DIES_ON_REQUEST))
    _timed(lambda: proxy.parse("die1.js", JS))
    proxy.reset_failures()
    assert proxy._recent_failures == {}
    _timed(lambda: proxy.parse("die1.js", JS))
    assert proxy._failures == 1


# ---------- a failed start ----------

def test_a_failed_start_is_remembered_for_the_file_and_the_handshake_does_not_start_the_worker_again(
        workers, monkeypatch):
    monkeypatch.setenv(STARTUP_ENV, "0.3")
    proxy = workers(NEVER_ANSWERS)
    assert proxy.languages() is None
    failure, took = _timed(lambda: proxy.parse("a.js", JS))
    assert failure.reason == ts_worker.WORKER_FAILED and failure.counted is True and took < 0.1
    assert proxy._failures == 1
    # The check path asks for the grammars and then parses the same file: neither starts the worker
    monkeypatch.setattr(ts_worker.subprocess, "Popen", lambda *a, **k: pytest.fail("no worker should be started"))
    started = time.monotonic()
    assert proxy.languages() is None
    failure, took = _timed(lambda: proxy.parse("a.js", JS))
    assert failure.reason == ts_worker.WORKER_FAILED and failure.counted is False
    assert "did not start within 0.3 seconds" in str(failure)
    assert time.monotonic() - started < 0.1
    assert proxy._failures == 1 and proxy._disabled is False


def test_after_a_counted_failure_the_next_request_for_other_content_starts_the_worker(workers, monkeypatch):
    monkeypatch.setenv(STARTUP_ENV, "0.3")
    proxy = workers(NEVER_ANSWERS)
    assert proxy.languages() is None
    _timed(lambda: proxy.parse("a.js", JS))
    assert proxy.languages() is None  # at once: no start
    failure, took = _timed(lambda: proxy.parse("b.js", JS))
    assert failure.counted is True and 0.3 <= took < 0.6
    assert proxy._failures == 2


def test_the_handshake_starts_the_worker_again_after_a_success(workers):
    proxy = workers(_stub(DIES_ON_REQUEST))
    _timed(lambda: proxy.parse("die1.js", JS))
    assert proxy.languages() is None and proxy.pid is None  # deferred to the next request
    assert proxy.parse("ok.js", JS)["functions"][0]["name"] == "f"
    pid = proxy.pid
    assert pid is not None
    proxy.languages()
    assert proxy.pid == pid


# ---------- check_file and the MCP tool ----------

def test_a_check_of_a_file_whose_worker_cannot_start_costs_one_failure_and_one_startup_limit(tmp_path, workers,
                                                                                               monkeypatch):
    monkeypatch.setenv(STARTUP_ENV, "0.3")
    proxy = workers(NEVER_ANSWERS)
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _StubParser(proxy))
    root = _project(tmp_path, {"src/a.js": JS})
    guard = Headrace(str(root))
    started = time.monotonic()
    result = guard.check_file("src/a.js")
    took = time.monotonic() - started
    assert result.skipped_checks == _with_body(JS_FUNCTION_LENGTH_SKIPS[ts_worker.WORKER_FAILED], OFF) + [NOT_MADE]
    assert proxy._failures == 1 and proxy._disabled is False
    assert took < 0.6, f"{took:.2f}s: more than one startup limit"


def test_repeated_checks_of_the_same_file_through_the_mcp_tool_do_not_accumulate_failures(tmp_path, workers,
                                                                                            monkeypatch):
    monkeypatch.setenv(STARTUP_ENV, "0.3")
    proxy = workers(NEVER_ANSWERS)
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _StubParser(proxy))
    root = _project(tmp_path, {"src/a.js": JS})
    guard = Headrace(str(root))
    note = JS_FUNCTION_LENGTH_SKIPS[ts_worker.WORKER_FAILED]
    started = time.monotonic()
    for _ in range(4):
        assert CheckFileTool().execute_tool(guard, {"file_path": "src/a.js"})["skipped_checks"] == _with_body(note, OFF) + [NOT_MADE]
    took = time.monotonic() - started
    assert proxy._failures == 1 and proxy._disabled is False
    assert took < 0.6, f"{took:.2f}s: more than one startup limit for four checks of one file"
    # A file added later is a new request: its own startup limit, its own failure
    (root / "src" / "b.js").write_text(OTHER_JS, encoding="utf-8")
    assert CheckFileTool().execute_tool(guard, {"file_path": "src/b.js"})["skipped_checks"] == _with_body(note, OFF) + [NOT_MADE]
    assert proxy._failures == 2 and proxy._disabled is False


def test_a_changed_file_is_parsed_again(tmp_path, workers, monkeypatch):
    monkeypatch.setenv(STARTUP_ENV, "0.3")
    proxy = workers(NEVER_ANSWERS)
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _StubParser(proxy))
    root = _project(tmp_path, {"src/a.js": JS})
    guard = Headrace(str(root))
    guard.check_file("src/a.js")
    assert proxy._failures == 1
    (root / "src" / "a.js").write_text(OTHER_JS, encoding="utf-8")
    started = time.monotonic()
    guard.check_file("src/a.js")
    assert time.monotonic() - started >= 0.3
    assert proxy._failures == 2
