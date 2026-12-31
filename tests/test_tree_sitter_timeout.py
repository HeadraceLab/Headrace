"""Tree-sitter runs in a time-limited worker process, so the size limit can be high.

- Files of up to HEADRACE_TREE_SITTER_MAX_KB (default 256 KB) are handed to tree-sitter, which runs in the worker
  process (ts_worker), where each parse has a time limit (HEADRACE_TREE_SITTER_TIMEOUT, default 2 seconds) and a
  memory limit (HEADRACE_TREE_SITTER_MEMORY_MB, default 512 MB).
- When the worker exceeds a limit or dies, the file takes the regex path: JS/TS function lengths are 0, the scan entry
  carries a warning (also listed in the scan results' warnings and logged), it is not written to the disk caches,
  and checks list "function length for JavaScript/TypeScript (tree-sitter timed out on this file)" in
  skipped_checks.
- The real tree-sitter cases run only where tree-sitter and the grammars are installed; the rest use stand-in
  workers through the injectable worker command.
"""
import json
import sys
from pathlib import Path

import pytest

from headrace import Headrace, tree_sitter_parser, ts_worker
from headrace.core import JS_FUNCTION_LENGTH_SKIPS
from headrace.scanner import ProjectScanner
from headrace.scanning import ProjectScanning
from headrace.tree_sitter_parser import TreeSitterParser
from headrace.ts_worker import TreeSitterWorker

# The note of the checks not made for a file's language, last among its notes (ruling Q10 (a))
# unused imports alone for JS/TS and C++, whose methods per class runs off by default and says so (class-methods-check)
NOT_MADE = "unused imports: not made for this language"
OFF = "methods per class: off by default for this language (set size.max_class_methods)"

SRC = str(Path(__file__).resolve().parents[1] / "src")
MAX_LINES = 50
RULES = ("layers:\n  - name: app\n    pattern: \"**\"\n    forbidden_dependencies: []\n"
         f"size:\n  max_function_lines: {MAX_LINES}\n")
# A 60-line function followed by a comment that makes the file about 11 KB
BIG_FUNCTION = "function big(x) {\n" + "  x = x + 1;\n" * 58 + "}\n"
PADDING = "// " + "p" * 100 + "\n"
LARGE_JS = BIG_FUNCTION + PADDING * 100  # about 11 KB

TIMED_OUT_NOTE = "function length for JavaScript/TypeScript (tree-sitter timed out on this file)"


def _with_body(note, *between):
    """A function length note and the duplicate body check's note after it, with the same reason (CONFIG section 5);
    between: the notes of the size step that come between them (methods per class off by default)"""
    return [note, *between, note.replace("function length for ", "duplicate bodies for ", 1)]


def _stub(body: str):
    code = f"import os, sys, time\nsys.path.insert(0, {SRC!r})\nfrom headrace.ts_worker import run_worker\n{body}\nrun_worker(parse=parse)\n"
    return [sys.executable, "-c", code]


SLOW = "def parse(path, content):\n    time.sleep(30)\n    return None\n"
# Only a.js is slow; any other file gets a one-line function named after the file (the control group)
SLOW_ON_A = ("def parse(path, content):\n    if path.endswith('a.js'):\n        time.sleep(30)\n"
             "    name = os.path.basename(path).rsplit('.', 1)[0]\n"
             "    return {'path': path, 'language': 'javascript', 'functions': [{'name': name, 'line': 1, 'length': 1}],"
             " 'classes': [], 'imports': [], 'exports': [], 'calls': []}\n")
DIES = "def parse(path, content):\n    os._exit(3)\n"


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


def _function_sizes(result):
    return sorted((v.line, v.message) for v in result.violations if v.type == "size" and v.message.startswith("function "))


class _StubParser(TreeSitterParser):
    """The in-process parser with a stand-in grammar table (so JS counts as supported without tree-sitter) and a
    stand-in worker"""

    def __init__(self, worker):
        super().__init__()
        self._parsers = {"javascript": object(), "typescript": object(), "go": object()}
        self._worker = worker


@pytest.fixture
def slow_parser(monkeypatch):
    monkeypatch.setenv(ts_worker.TIMEOUT_ENV, "0.3")
    worker = TreeSitterWorker(command=_stub(SLOW))
    parser = _StubParser(worker)
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", parser)
    yield parser
    worker.shutdown()


@pytest.fixture
def slow_on_a_parser(monkeypatch):
    monkeypatch.setenv(ts_worker.TIMEOUT_ENV, "0.3")
    worker = TreeSitterWorker(command=_stub(SLOW_ON_A))
    parser = _StubParser(worker)
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", parser)
    yield parser
    worker.shutdown()


@pytest.fixture
def dying_parser(monkeypatch):
    worker = TreeSitterWorker(command=_stub(DIES))
    parser = _StubParser(worker)
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", parser)
    yield parser
    worker.shutdown()


def _scanner(root):
    scanner = ProjectScanner(root, "javascript", gitignore=None)
    scanner._ts_parser, scanner._use_tree_sitter = tree_sitter_parser.get_tree_sitter_parser(), True
    return scanner


# ---------- the default size limit ----------

def test_the_default_size_limit_is_256_kb(monkeypatch):
    monkeypatch.delenv(tree_sitter_parser.TREE_SITTER_MAX_KB_ENV, raising=False)
    assert tree_sitter_parser.DEFAULT_TREE_SITTER_MAX_KB == 256
    assert tree_sitter_parser.tree_sitter_max_bytes() == 256 * 1024


def test_every_file_goes_to_the_worker(monkeypatch):
    """Small files too: the round trip costs a 2 KB file about a tenth of its parse time (measured: 0.84 ms in
    process, 0.92 ms through the worker), and no file can then hold this process for the time limit. The in-process
    parser (use_worker=False) is what the worker itself runs"""
    calls = []

    class _Worker:
        pid = None

        def languages(self):
            return None  # no grammar list: the parser relies on its own

        def parse(self, path, content):
            calls.append(path)
            return {"path": path, "language": "javascript", "functions": [{"name": "f", "line": 1, "length": 1}],
                    "classes": [], "imports": [], "exports": [], "calls": []}

    parser = _StubParser(_Worker())
    small = "function f() {}\n"
    assert parser.parse_file("small.js", small).functions == [{"name": "f", "line": 1, "length": 1}]
    parser.parse_file("large.js", LARGE_JS)
    assert calls == ["small.js", "large.js"]
    assert not hasattr(tree_sitter_parser, "WORKER_ABOVE_BYTES")
    in_process = _StubParser(_Worker())
    in_process._use_worker = False
    in_process._parse_in_process = lambda path, content: tree_sitter_parser.TSFileResult(path=path, language="javascript")
    assert in_process.parse_file("small.js", small).functions == []
    assert calls == ["small.js", "large.js"]


# ---------- timeout: fall back to the regex path, say so ----------

def test_a_timed_out_file_is_reported_as_skipped_by_the_checks(tmp_path, slow_parser):
    root = _project(tmp_path, {"src/a.js": LARGE_JS})
    result = Headrace(str(root)).check_file("src/a.js")
    assert _function_sizes(result) == []
    assert result.skipped_checks == _with_body(TIMED_OUT_NOTE, OFF) + [NOT_MADE]
    assert JS_FUNCTION_LENGTH_SKIPS[ts_worker.TIMED_OUT] == TIMED_OUT_NOTE


def test_a_timed_out_file_keeps_function_lines_0_and_the_scan_records_a_warning(tmp_path, slow_parser, caplog):
    root = _project(tmp_path, {"src/a.js": LARGE_JS})
    with caplog.at_level("WARNING", logger="headrace"):
        project_map = _scanner(root).scan()
    entry = next(entry for entry in project_map["files"] if entry["path"] == "src/a.js")
    assert entry["function_lines"] == {"big": 0}
    assert entry["functions"] == ["big"]
    assert "timed out" in entry["warning"]
    assert project_map["warnings"] == [f"src/a.js: {entry['warning']}"]
    assert any("src/a.js" in record.getMessage() and "timed out" in record.getMessage() for record in caplog.records)


def test_a_timed_out_file_is_not_written_to_the_disk_caches(tmp_path, slow_on_a_parser):
    """The result depends on machine load and the time limit: the next process parses the file again. The control
    group: b.js, which the worker parses in time, is cached as usual"""
    root = _project(tmp_path, {"src/a.js": LARGE_JS, "src/b.js": "function b() { return 1; }\n"})
    scanning = ProjectScanning(root, gitignore=None)
    scanning._scanner._use_tree_sitter = True  # as in an installation with tree-sitter
    assert scanning.scan(incremental=True)["warnings"] == [f"src/a.js: {tree_sitter_parser.FAILURE_WARNINGS[ts_worker.TIMED_OUT]}"]
    infos = {info.path: info for info in scanning._scanner.scan_files()}
    assert infos["src/a.js"].transient is True and infos["src/a.js"].parse_error is None
    assert infos["src/b.js"].transient is False and infos["src/b.js"].function_lines == {"b": 1}
    assert infos["src/b.js"].warning is None
    cache = scanning._incremental._cache
    assert cache["src/a.js"].durable is False and cache["src/b.js"].durable is True
    scanning._incremental._save_cache()
    on_disk = json.loads(Path(scanning._incremental._abs_cache_file).read_text(encoding="utf-8"))
    assert "src/a.js" not in json.dumps(on_disk) and "src/b.js" in json.dumps(on_disk)


def test_a_dead_worker_is_reported_and_the_check_still_passes(tmp_path, dying_parser):
    root = _project(tmp_path, {"src/a.js": LARGE_JS})
    result = Headrace(str(root)).check_file("src/a.js")
    assert result.go_ahead is True
    assert result.skipped_checks == _with_body(JS_FUNCTION_LENGTH_SKIPS[ts_worker.WORKER_FAILED], OFF) + [NOT_MADE]
    assert "worker" in result.skipped_checks[0]


def test_other_languages_fall_back_to_regex_when_the_worker_times_out(tmp_path, slow_parser):
    # A Go file, whose lengths tree-sitter measures (no language takes its symbols from tree-sitter since the C++
    # milestone)
    code = "package p\n\nfunc run() int { return 0 }\n" + "// " + "x" * 100 + "\n" * 100
    (tmp_path / "a.go").write_text(code + PADDING * 100, encoding="utf-8")
    scanner = ProjectScanner(tmp_path, "go", gitignore=None)
    scanner._ts_parser, scanner._use_tree_sitter = slow_parser, True
    entry = scanner.scan()["files"][0]
    assert entry["functions"] == ["run"] and entry["function_lines"] == {"run": 0}
    assert "timed out" in entry["warning"]


def test_parse_with_tree_sitter_returns_none_on_a_timeout(slow_parser):
    assert tree_sitter_parser.parse_with_tree_sitter("a.js", LARGE_JS) is None


def test_declared_function_lengths_report_the_timeout(slow_parser):
    lengths, reason = tree_sitter_parser.declared_function_lengths("a.js", LARGE_JS, [("big", 1)])
    assert (lengths, reason) == ({}, ts_worker.TIMED_OUT)


# ---------- real tree-sitter ----------

def _real_grammars():
    pytest.importorskip("tree_sitter")
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not {"javascript", "c_sharp"} <= set(parser.get_supported_languages()):
        pytest.skip("the tree-sitter grammars for JavaScript and C# are not installed")


def test_a_100_kb_javascript_file_has_function_lengths(tmp_path, monkeypatch):
    """The designer's 388-line JS file: with the default limit at 256 KB, a 100 KB file of ordinary code is measured"""
    _real_grammars()
    monkeypatch.delenv(tree_sitter_parser.TREE_SITTER_MAX_KB_ENV, raising=False)
    monkeypatch.delenv(ts_worker.TIMEOUT_ENV, raising=False)
    unit = "function f{n}(x) {{\n  return x + {n};\n}}\n"
    code = BIG_FUNCTION + "".join(unit.format(n=n) for n in range(2600))
    assert 100 * 1024 <= len(code.encode()) <= 110 * 1024
    root = _project(tmp_path, {"src/big.js": code})
    scanner = ProjectScanner(root, "javascript", gitignore=None)
    entry = next(entry for entry in scanner.scan()["files"] if entry["path"] == "src/big.js")
    assert entry["function_lines"]["big"] == 60
    assert entry["function_lines"]["f2599"] == 3
    assert "warning" not in entry
    result = Headrace(str(root)).check_file("src/big.js")
    assert _function_sizes(result) == [(1, f"function 'big' exceeds {MAX_LINES} lines (60 lines)")]
    assert result.skipped_checks == [OFF, NOT_MADE]


def test_a_crafted_file_is_cut_off_at_the_time_limit(tmp_path, monkeypatch):
    """A crafted C# file of almost 256 KB, which every installed version of the C# grammar takes over a second to read
    (tree-sitter-c-sharp 0.23.5 is quadratic on its repeated ?&!, version 0.24.0 reads it as an error tree in linear
    time), is stopped at the time limit and takes the regex path, with the same result as without tree-sitter (a C++
    file until the C++ milestone took the generic tree-sitter branch away)"""
    _real_grammars()
    monkeypatch.delenv(tree_sitter_parser.TREE_SITTER_MAX_KB_ENV, raising=False)
    monkeypatch.setenv(ts_worker.TIMEOUT_ENV, "0.5")
    (tmp_path / "A.cs").write_text("class A {\n    void F() {\n" + "?&!" * (((1 << 18) - 64) // 3) + "\n", encoding="utf-8")
    import time
    started = time.perf_counter()
    with_ts = ProjectScanner(tmp_path, "csharp", gitignore=None).scan()
    took = time.perf_counter() - started
    assert took < 2.0, f"{took:.1f}s"
    assert "timed out" in with_ts["files"][0]["warning"]
    regex_only = ProjectScanner(tmp_path, "csharp", gitignore=None)
    regex_only._use_tree_sitter = False
    without = regex_only.scan()
    del with_ts["files"][0]["warning"]
    with_ts["warnings"] = []
    assert with_ts == without
