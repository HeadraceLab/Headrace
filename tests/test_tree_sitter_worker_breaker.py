"""The circuit breaker of the tree-sitter worker process: what counts, how often, and the cooldown.

- One failure per file: languages() (the handshake) only starts the worker and counts nothing; a startup failure is
  kept on the handle, and the file's parse request fails at once with it (counted once) instead of starting the
  worker again, so one file waits for at most one startup limit (HEADRACE_TREE_SITTER_STARTUP_TIMEOUT) and costs one
  failure. The next file starts the worker again. A request that times out, exceeds the memory limit or ends the
  worker process counts once each.
- Not counted: GRAMMAR_MISSING (the worker answered), and an error answer for a file from a worker that stays alive
  (the file gets the WORKER_FAILED note; the worker is kept). A worker that answers the handshake with an error (it
  could not import headrace or the grammars) fails the request with WORKER_FAILED and the error text.
- Cooldown: a disabled handle is retried once after HEADRACE_TREE_SITTER_RETRY_SECONDS (default 300; an invalid value
  is dropped with a warning once, like the other tree-sitter variables): a request that succeeds enables the handle
  again, one that fails disables it for another period. A long-running MCP server therefore never loses tree-sitter
  for good; reset_failures() enables the handle at once, as before.
- HEADRACE_TREE_SITTER_MAX_KB=1e309 (an infinite value) is the largest limit, not the default; a parse that raises
  inside the worker is answered with the error (WORKER_FAILED), not with no result (GRAMMAR_MISSING).
"""
import sys
import time
from pathlib import Path

import pytest

from headrace import Headrace, tree_sitter_parser, ts_worker
from headrace.core import JS_FUNCTION_LENGTH_SKIPS
from headrace.tree_sitter_parser import TreeSitterParser
from headrace.ts_worker import TreeSitterFailure, TreeSitterWorker

# The note of the checks not made for a file's language, last among its notes (ruling Q10 (a))
# unused imports alone for JS/TS and C++, whose methods per class runs off by default and says so (class-methods-check)
NOT_MADE = "unused imports: not made for this language"
OFF = "methods per class: off by default for this language (set size.max_class_methods)"

SRC = str(Path(__file__).resolve().parents[1] / "src")
STARTUP_ENV = "HEADRACE_TREE_SITTER_STARTUP_TIMEOUT"
# The timing asserts of this file measure the startup limit by design (AZL-41, AZL-53), so they keep an absolute window
# and no ratio of two sizes: a request that cannot start the worker waits one limit of 0.3 s and not two, so it takes
# from 0.3 s to below 0.6 s, a margin of one limit (0.27 s above the 0.31-0.33 s measured on a quiet machine,
# 2026-11-25); one answered from the kept failure takes below 0.1 s (measured: under a millisecond).
# test_a_check_of_a_file_whose_worker_cannot_start_costs_one_failure adds a scan and a check to the limit (0.31-0.34 s
# quiet) and has reached 0.86-0.91 s under four full suites at once: a failure under load is rerun alone three times
# before it is believed (docs/TESTING.md)
RETRY_ENV = "HEADRACE_TREE_SITTER_RETRY_SECONDS"
RULES = ("layers:\n  - name: app\n    pattern: \"**\"\n    forbidden_dependencies: []\n"
         "size:\n  max_function_lines: 50\n")
JS = "function f() {\n  return 1;\n}\n"
RESULT = ("{'path': path, 'language': 'javascript', 'functions': [{'name': 'f', 'line': 1, 'length': 3}], "
          "'classes': [], 'imports': [], 'exports': [], 'calls': []}")


def _with_body(note, *between):
    """A function length note and the duplicate body check's note after it, with the same reason (CONFIG section 5);
    between: the notes of the size step that come between them (methods per class off by default)"""
    return [note, *between, note.replace("function length for ", "duplicate bodies for ", 1)]


def _stub(body: str, languages=None, before: str = ""):
    """A worker command whose parse function is defined by body; languages is what it reports at the handshake,
    before runs before the handshake is answered"""
    code = (f"import os, sys, time\nsys.path.insert(0, {SRC!r})\n{before}\nfrom headrace.ts_worker import run_worker\n"
            f"{body}\nrun_worker(parse=parse, languages={languages!r})\n")
    return [sys.executable, "-c", code]


ECHO = f"def parse(path, content):\n    return {RESULT}\n"
NOTHING = "def parse(path, content):\n    return None\n"
ERRORS = "def parse(path, content):\n    raise ValueError('bad')\n"
# Dies for files named die*.js, answers the others
DIES_ON_REQUEST = (f"def parse(path, content):\n    if os.path.basename(path).startswith('die'):\n        os._exit(3)\n"
                   f"    return {RESULT}\n")
NEVER_ANSWERS = [sys.executable, "-c", "import sys, time\nsys.stdin.buffer.readline()\ntime.sleep(30)\n"]
# Answers the handshake with an import error, as the worker script does when it cannot import the grammars
IMPORT_ERROR = [sys.executable, "-c", "import json, sys\nsys.stdin.buffer.readline()\n"
                "sys.stdout.buffer.write(json.dumps({'error': \"ModuleNotFoundError: No module named 'tree_sitter'\"})"
                ".encode() + b'\\n')\nsys.stdout.flush()\nsys.exit(1)\n"]
# The in-process parser of the worker with a grammar whose parse raises: what the worker script runs, with a stand-in
RAISING_IN_PROCESS = ("from headrace.tree_sitter_parser import TreeSitterParser\n"
                      "class Boom:\n    def parse(self, source):\n        raise RuntimeError('boom')\n"
                      "parser = TreeSitterParser(use_worker=False)\nparser._parsers = {'javascript': Boom()}\n"
                      "parse = parser.parse_in_process\n")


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


def _warnings(caplog, text):
    return [record.getMessage() for record in caplog.records if text in record.getMessage()]


def _disable(proxy):
    """Three files that end the worker process: the handle is disabled"""
    for name in ("die1.js", "die2.js", "die3.js"):
        with pytest.raises(TreeSitterFailure) as info:
            proxy.parse(name, JS)
        assert info.value.reason == ts_worker.WORKER_FAILED
    assert proxy._disabled is True


# ---------- one failure per file ----------

def test_one_file_costs_one_startup_limit_and_one_failure(workers, monkeypatch):
    """The parser asks the handle for its grammars twice (supports_file, then parse_file) before the request: a
    worker that cannot start is started once, not three times, and the file counts one failure"""
    monkeypatch.setenv(STARTUP_ENV, "0.3")
    proxy = workers(NEVER_ANSWERS)
    parser = _StubParser(proxy)
    started = time.monotonic()
    assert tree_sitter_parser.declared_function_details("a.js", JS, [("f", 1)], parser) == ({}, ts_worker.WORKER_FAILED)
    took = time.monotonic() - started
    assert 0.3 <= took < 0.6, f"{took:.2f}s: more than one startup limit"
    assert proxy._failures == 1 and proxy._disabled is False
    assert proxy.pid is None


def test_the_handshake_starts_the_worker_but_counts_nothing(workers, monkeypatch):
    monkeypatch.setenv(STARTUP_ENV, "0.3")
    proxy = workers(NEVER_ANSWERS)
    started = time.monotonic()
    assert proxy.languages() is None
    assert 0.3 <= time.monotonic() - started < 0.6
    assert proxy._failures == 0
    # The failure is kept on the handle: asked again for the same file, the handle does not start the worker again
    started = time.monotonic()
    assert proxy.languages() is None
    assert time.monotonic() - started < 0.1


def test_the_request_after_a_failed_handshake_fails_at_once_and_counts_once(workers, monkeypatch):
    monkeypatch.setenv(STARTUP_ENV, "0.3")
    proxy = workers(NEVER_ANSWERS)
    assert proxy.languages() is None
    started = time.monotonic()
    with pytest.raises(TreeSitterFailure) as info:
        proxy.parse("a.js", JS)
    assert time.monotonic() - started < 0.1
    assert info.value.reason == ts_worker.WORKER_FAILED
    assert "did not start within 0.3 seconds" in str(info.value)
    assert proxy._failures == 1
    # The next file starts the worker again (its own startup limit, its own failure)
    started = time.monotonic()
    with pytest.raises(TreeSitterFailure):
        proxy.parse("b.js", JS)
    assert 0.3 <= time.monotonic() - started < 0.6
    assert proxy._failures == 2 and proxy._disabled is False


def test_three_files_that_cannot_start_the_worker_disable_it(workers, monkeypatch):
    monkeypatch.setenv(STARTUP_ENV, "0.3")
    proxy = workers(NEVER_ANSWERS)
    parser = _StubParser(proxy)
    for name in ("a.js", "b.js", "c.js"):
        assert tree_sitter_parser.declared_function_details(name, JS, [("f", 1)], parser) == ({}, ts_worker.WORKER_FAILED)
    assert proxy._disabled is True
    assert tree_sitter_parser.declared_function_details("d.js", JS, [("f", 1)], parser) == ({}, ts_worker.WORKER_DISABLED)


def test_a_check_of_a_file_whose_worker_cannot_start_costs_one_failure(tmp_path, workers, monkeypatch):
    monkeypatch.setenv(STARTUP_ENV, "0.3")
    proxy = workers(NEVER_ANSWERS)
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _StubParser(proxy))
    root = _project(tmp_path, {"src/a.js": JS})
    guard = Headrace(str(root))
    started = time.monotonic()
    result = guard.check_file("src/a.js")
    took = time.monotonic() - started
    assert result.skipped_checks == _with_body(JS_FUNCTION_LENGTH_SKIPS[ts_worker.WORKER_FAILED], OFF) + [NOT_MADE]
    # The scan the first check makes and the check's own request ask for the same content: one failure, one limit
    assert proxy._failures == 1 and proxy._disabled is False
    assert took < 0.3 * 2, f"{took:.2f}s"


# ---------- what does not count ----------

def test_grammar_missing_answers_do_not_count(workers):
    proxy = workers(_stub(NOTHING, languages=["javascript"]))
    for _ in range(4):
        with pytest.raises(TreeSitterFailure) as info:
            proxy.parse("a.js", JS)
        assert info.value.reason == ts_worker.GRAMMAR_MISSING
    assert proxy._failures == 0 and proxy._disabled is False
    assert proxy.pid is not None


def test_error_answers_from_a_living_worker_do_not_count(workers):
    proxy = workers(_stub(ERRORS))
    pid = None
    for _ in range(4):
        with pytest.raises(TreeSitterFailure) as info:
            proxy.parse("a.js", JS)
        assert info.value.reason == ts_worker.WORKER_FAILED
        assert "ValueError: bad" in str(info.value)
        assert proxy.pid is not None and proxy.pid == (pid or proxy.pid)
        pid = proxy.pid
    assert proxy._failures == 0 and proxy._disabled is False


def test_a_check_of_a_file_the_worker_reports_an_error_for_keeps_the_worker_enabled(tmp_path, workers, monkeypatch):
    parser = _StubParser(workers(_stub(ERRORS)))
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", parser)
    root = _project(tmp_path, {"src/a.js": JS})
    guard = Headrace(str(root))
    failed = JS_FUNCTION_LENGTH_SKIPS[ts_worker.WORKER_FAILED]
    for _ in range(5):
        assert guard.check_file("src/a.js").skipped_checks == _with_body(failed, OFF) + [NOT_MADE]
    assert parser._worker._disabled is False


def test_a_handshake_error_names_the_import_error(workers):
    proxy = workers(IMPORT_ERROR)
    with pytest.raises(TreeSitterFailure) as info:
        proxy.parse("a.js", JS)
    assert info.value.reason == ts_worker.WORKER_FAILED
    assert "could not start" in str(info.value)
    assert "ModuleNotFoundError: No module named 'tree_sitter'" in str(info.value)
    assert proxy._failures == 1  # the worker could not be started: this counts


# ---------- the cooldown ----------

@pytest.mark.parametrize("raw, expected", [(None, 300.0), ("", 300.0), ("0.5", 0.5), (" 60 ", 60.0)])
def test_retry_seconds_from_environment(monkeypatch, raw, expected):
    monkeypatch.delenv(RETRY_ENV, raising=False)
    if raw is not None:
        monkeypatch.setenv(RETRY_ENV, raw)
    assert ts_worker.retry_seconds() == expected
    assert ts_worker.RETRY_ENV == RETRY_ENV and ts_worker.DEFAULT_RETRY_SECONDS == 300.0


@pytest.mark.parametrize("raw", ["abc", "0", "-1", "nan", "inf"])
def test_an_invalid_retry_period_falls_back_to_the_default_with_a_warning_once(monkeypatch, caplog, raw):
    monkeypatch.setenv(RETRY_ENV, raw)
    ts_worker._warned.clear()
    with caplog.at_level("WARNING", logger="headrace"):
        assert ts_worker.retry_seconds() == 300.0
        assert ts_worker.retry_seconds() == 300.0
    assert len([m for m in _warnings(caplog, RETRY_ENV) if "300" in m]) == 1


def test_a_disabled_handle_stays_disabled_within_the_cooldown(workers, monkeypatch, caplog):
    monkeypatch.setenv(RETRY_ENV, "30")
    proxy = workers(_stub(DIES_ON_REQUEST))
    with caplog.at_level("WARNING", logger="headrace"):
        _disable(proxy)
    monkeypatch.setattr(ts_worker.subprocess, "Popen", lambda *a, **k: pytest.fail("within the cooldown: no worker is started"))
    for _ in range(2):
        with pytest.raises(TreeSitterFailure) as info:
            proxy.parse("ok.js", JS)
        assert info.value.reason == ts_worker.WORKER_DISABLED
    assert proxy.languages() is None and proxy.pid is None
    disabled = _warnings(caplog, "tree-sitter worker disabled after")
    assert len(disabled) == 1 and "30 seconds" in disabled[0]


def test_after_the_cooldown_a_request_that_succeeds_enables_the_handle_again(workers, monkeypatch):
    monkeypatch.setenv(RETRY_ENV, "0.3")
    proxy = workers(_stub(DIES_ON_REQUEST))
    _disable(proxy)
    time.sleep(0.35)
    assert proxy.parse("ok.js", JS)["functions"][0]["name"] == "f"
    assert proxy._disabled is False and proxy._failures == 0
    # The count starts over: two failures do not disable it
    for name in ("die4.js", "die5.js"):
        with pytest.raises(TreeSitterFailure) as info:
            proxy.parse(name, JS)
        assert info.value.reason == ts_worker.WORKER_FAILED
    assert proxy.parse("ok.js", JS)["functions"][0]["name"] == "f"


def test_after_the_cooldown_a_request_that_fails_disables_the_handle_for_another_period(workers, monkeypatch, caplog):
    monkeypatch.setenv(RETRY_ENV, "0.3")
    proxy = workers(_stub(DIES_ON_REQUEST))
    with caplog.at_level("WARNING", logger="headrace"):
        _disable(proxy)
        time.sleep(0.35)
        with pytest.raises(TreeSitterFailure) as info:
            proxy.parse("die4.js", JS)  # the one retry
        assert info.value.reason == ts_worker.WORKER_FAILED
        with pytest.raises(TreeSitterFailure) as info:
            proxy.parse("ok.js", JS)  # disabled again, at once
        assert info.value.reason == ts_worker.WORKER_DISABLED
        time.sleep(0.35)
        assert proxy.parse("ok.js", JS)["functions"][0]["name"] == "f"
    assert proxy._disabled is False
    assert len(_warnings(caplog, "tree-sitter worker disabled after")) == 2


def test_the_handshake_too_waits_for_the_cooldown(workers, monkeypatch):
    monkeypatch.setenv(RETRY_ENV, "0.3")
    proxy = workers(_stub(DIES_ON_REQUEST, languages=["javascript"]))
    _disable(proxy)
    assert proxy.languages() is None and proxy.pid is None
    time.sleep(0.35)
    assert proxy.languages() == {"javascript"}  # the retry starts the worker again
    assert proxy.parse("ok.js", JS)["functions"][0]["name"] == "f"
    assert proxy._disabled is False


def test_reset_failures_enables_the_handle_at_once(workers, monkeypatch):
    monkeypatch.setenv(RETRY_ENV, "30")
    proxy = workers(_stub(DIES_ON_REQUEST))
    _disable(proxy)
    proxy.reset_failures()
    assert proxy.parse("ok.js", JS)["functions"][0]["name"] == "f"


def test_the_check_takes_the_regex_path_within_the_cooldown_and_tree_sitter_after_it(tmp_path, workers, monkeypatch):
    monkeypatch.setenv(RETRY_ENV, "0.5")
    proxy = workers(_stub(DIES_ON_REQUEST))
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _StubParser(proxy))
    root = _project(tmp_path, {"src/die.js": JS, "src/ok.js": JS})
    guard = Headrace(str(root))
    guard.check_file("src/ok.js")  # the first check's scan, before the breaker trips
    _disable(proxy)
    assert guard.check_file("src/ok.js").skipped_checks == _with_body(JS_FUNCTION_LENGTH_SKIPS[ts_worker.WORKER_DISABLED], OFF) + [NOT_MADE]
    time.sleep(0.55)
    assert guard.check_file("src/ok.js").skipped_checks == [OFF, NOT_MADE]


# ---------- an infinite size limit, and a parse that raises inside the worker ----------

@pytest.mark.parametrize("raw", ["1e309", "inf", "Infinity"])
def test_an_infinite_size_limit_is_the_largest_one(monkeypatch, caplog, raw):
    monkeypatch.setenv(tree_sitter_parser.TREE_SITTER_MAX_KB_ENV, raw)
    ts_worker._warned.clear()
    with caplog.at_level("WARNING", logger="headrace"):
        assert tree_sitter_parser.tree_sitter_max_bytes() == tree_sitter_parser.MAX_TREE_SITTER_BYTES
    assert _warnings(caplog, tree_sitter_parser.TREE_SITTER_MAX_KB_ENV) == []


def test_the_other_variables_still_drop_an_infinite_value(monkeypatch, caplog):
    monkeypatch.setenv(ts_worker.TIMEOUT_ENV, "inf")
    ts_worker._warned.clear()
    with caplog.at_level("WARNING", logger="headrace"):
        assert ts_worker.timeout_seconds() == ts_worker.DEFAULT_TIMEOUT
    assert len(_warnings(caplog, ts_worker.TIMEOUT_ENV)) == 1


def test_the_in_process_parse_of_the_worker_lets_a_parse_error_through():
    class Boom:
        def parse(self, source):
            raise RuntimeError("boom")

    parser = TreeSitterParser(use_worker=False)
    parser._parsers = {"javascript": Boom()}
    assert parser.parse_file("a.js", JS) is None  # the in-process contract: None on an ordinary failure
    with pytest.raises(RuntimeError, match="boom"):
        parser.parse_in_process("a.js", JS)
    assert parser.parse_in_process("a.zig", JS) is None  # no grammar (no table maps .zig): no result, as before
    # the worker runs the same parse without giving the old texts of the records added first back (line K8 L3)
    assert "parser._parse_for_answer" in ts_worker.WORKER_SCRIPT


def test_a_parse_that_raises_inside_the_worker_is_a_worker_failure_not_a_missing_grammar(workers):
    proxy = workers(_stub("", before=RAISING_IN_PROCESS))
    with pytest.raises(TreeSitterFailure) as info:
        proxy.parse("a.js", JS)
    assert info.value.reason == ts_worker.WORKER_FAILED
    assert "RuntimeError: boom" in str(info.value)
    assert proxy.pid is not None and proxy._failures == 0
    assert tree_sitter_parser.FAILURE_WARNINGS[ts_worker.WORKER_FAILED].startswith("the tree-sitter worker process failed on this file")
