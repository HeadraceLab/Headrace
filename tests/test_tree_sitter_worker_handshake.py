"""The tree-sitter worker process starts with the parent's sys.path and reports its grammars (the handshake).

- The worker runs with -I, so PYTHONPATH, the user site directory and the current directory are not on its sys.path:
  when this process imports tree-sitter from one of those, the worker could not, and every parse silently came back
  empty. Now the first request to a new worker is a handshake: this process sends its sys.path, the worker sets its
  own to it before importing headrace and the grammar libraries, and answers with the grammars it could load.
- supports_file is true only when both sides have the grammar; a grammar this process has and the worker lacks is
  reported as ts_worker.GRAMMAR_MISSING before parsing, and a file the worker gives no result for although both
  sides have the grammar raises TreeSitterFailure with that reason after parsing: the scan entry carries a warning
  and the check lists the function length check as skipped, instead of a silent empty result.
- The real-environment case runs the base interpreter of this virtual environment with PYTHONPATH pointing at the
  directory tree-sitter is installed in, so that only the handshake can make the worker find it.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import Headrace, tree_sitter_parser, ts_worker
from headrace.core import JS_FUNCTION_LENGTH_SKIPS
from headrace.scanner import ProjectScanner
from headrace.tree_sitter_parser import TreeSitterParser
from headrace.ts_worker import TreeSitterFailure, TreeSitterWorker

# The note of the checks not made for a file's language, last among its notes (ruling Q10 (a))
# unused imports alone for JS/TS and C++, whose methods per class runs off by default and says so (class-methods-check)
NOT_MADE = "unused imports: not made for this language"
OFF = "methods per class: off by default for this language (set size.max_class_methods)"

SRC = str(Path(__file__).resolve().parents[1] / "src")
RULES = ("layers:\n  - name: app\n    pattern: \"**\"\n    forbidden_dependencies: []\n"
         "size:\n  max_function_lines: 50\n")
JS = "function f() {\n  return 1;\n}\n"


def _with_body(note, *between):
    """A function length note and the duplicate body check's note after it, with the same reason (CONFIG section 5);
    between: the notes of the size step that come between them (methods per class off by default)"""
    return [note, *between, note.replace("function length for ", "duplicate bodies for ", 1)]


def _stub(body: str, languages=None):
    """A worker command whose parse function is defined by body; languages is what the worker reports at the
    handshake (None: the stand-in reports no grammar list, and the parent relies on its own)"""
    code = (f"import os, sys, time\nsys.path.insert(0, {SRC!r})\nfrom headrace.ts_worker import run_worker\n{body}\n"
            f"run_worker(parse=parse, languages={languages!r})\n")
    return [sys.executable, "-c", code]


ECHO = ("def parse(path, content):\n    return {'path': path, 'language': 'javascript', "
        "'functions': [{'name': 'f', 'line': 1, 'length': 3}], 'classes': [], 'imports': [], 'exports': [], 'calls': []}\n")
NOTHING = "def parse(path, content):\n    return None\n"


class _StubParser(TreeSitterParser):
    """The parser with a stand-in grammar table on this side and a stand-in worker"""

    def __init__(self, worker, languages=("javascript", "typescript")):
        super().__init__()
        self._parsers = {name: object() for name in languages}
        self._worker = worker


@pytest.fixture
def workers():
    started = []

    def make(body, languages=None):
        proxy = TreeSitterWorker(command=_stub(body, languages))
        started.append(proxy)
        return proxy

    yield make
    for proxy in started:
        proxy.shutdown()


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


# ---------- the handshake ----------

def test_the_worker_reports_its_grammars_at_the_handshake(workers):
    proxy = workers(ECHO, languages=["javascript"])
    assert proxy.languages() == {"javascript"}
    assert proxy.parse("a.js", JS)["functions"][0]["name"] == "f"
    assert proxy.languages() == {"javascript"}  # known for the life of the worker; no second handshake


def test_a_stand_in_that_reports_no_grammar_list_leaves_the_decision_to_this_side(workers):
    proxy = workers(ECHO)
    assert proxy.languages() is None
    assert proxy.parse("a.js", JS)["functions"][0]["name"] == "f"


def test_the_handshake_sends_this_process_sys_path():
    """The worker answers the handshake with what it received, so the request can be checked without tree-sitter"""
    code = (f"import json, sys\nsys.path.insert(0, {SRC!r})\nfrom headrace.ts_worker import run_worker\n"
            "def parse(path, content):\n    return {'path': path, 'language': 'javascript', 'functions': [],"
            " 'classes': [], 'imports': [], 'exports': [], 'calls': [{'function': p, 'line': 1} for p in received['sys_path']]}\n"
            "received = json.loads(sys.stdin.buffer.readline())['hello']\n"
            "run_worker(parse=parse, languages=None, hello=received)\n")
    proxy = TreeSitterWorker(command=[sys.executable, "-c", code])
    try:
        sent = [call["function"] for call in proxy.parse("a.js", JS)["calls"]]
    finally:
        proxy.shutdown()
    assert sent == list(sys.path)


def test_the_worker_script_sets_sys_path_before_importing_headrace():
    script = ts_worker.WORKER_SCRIPT
    assert "sys.path[:] = " in script
    assert script.index("sys.path[:] = ") < script.index("from headrace.tree_sitter_parser import")
    assert "-I" in ts_worker.worker_command()


# ---------- supports_file: both sides ----------

def test_supports_file_needs_the_grammar_on_both_sides(workers):
    parser = _StubParser(workers(ECHO, languages=["javascript"]))
    assert parser.supports_file("a.js") is True
    assert parser.supports_file("a.ts") is False  # this side has it, the worker does not
    assert parser.supports_file("a.zig") is False  # neither side (no table maps .zig)
    assert parser.get_supported_languages() == ["javascript"]


def test_a_grammar_the_worker_lacks_is_reported_before_parsing(workers):
    parser = _StubParser(workers(ECHO, languages=["javascript"]))
    assert tree_sitter_parser.function_lengths_unavailable("a.ts", JS, parser) == ts_worker.GRAMMAR_MISSING
    assert tree_sitter_parser.function_lengths_unavailable("a.zig", JS, parser) == tree_sitter_parser.NOT_INSTALLED
    assert tree_sitter_parser.function_lengths_unavailable("a.js", JS, parser) is None
    assert tree_sitter_parser.declared_function_lengths("a.ts", JS, [("f", 1)], parser) == ({}, ts_worker.GRAMMAR_MISSING)
    assert parser.parse_file("a.ts", JS) is None  # as for a grammar that is not installed: never sent to the worker


def test_a_check_lists_the_missing_grammar_as_a_skipped_check(tmp_path, workers, monkeypatch):
    parser = _StubParser(workers(ECHO, languages=["javascript"]))
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", parser)
    root = _project(tmp_path, {"src/a.ts": JS})
    guard = Headrace(str(root))
    note = JS_FUNCTION_LENGTH_SKIPS[ts_worker.GRAMMAR_MISSING]
    assert guard.check_file("src/a.ts").skipped_checks == _with_body(note, OFF) + [NOT_MADE]
    assert guard.skipped_checks("src/a.ts", JS) == _with_body(note, OFF) + [NOT_MADE]  # known before parsing
    assert "grammar" in note


# ---------- no result for a file both sides support ----------

def test_no_result_for_a_supported_file_raises_grammar_missing(workers):
    proxy = workers(NOTHING, languages=["javascript"])
    with pytest.raises(TreeSitterFailure) as info:
        proxy.parse("a.js", JS)
    assert info.value.reason == ts_worker.GRAMMAR_MISSING
    assert proxy.pid is not None  # the worker is kept: it answered


def test_a_check_of_a_file_the_worker_has_no_result_for_lists_the_skipped_check(tmp_path, workers, monkeypatch):
    parser = _StubParser(workers(NOTHING, languages=["javascript"]))
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", parser)
    root = _project(tmp_path, {"src/a.js": JS})
    result = Headrace(str(root)).check_file("src/a.js")
    assert result.go_ahead is True
    assert result.skipped_checks == _with_body(JS_FUNCTION_LENGTH_SKIPS[ts_worker.GRAMMAR_MISSING], OFF) + [NOT_MADE]


def test_a_scan_records_a_warning_for_a_file_the_worker_has_no_result_for(tmp_path, workers, monkeypatch, caplog):
    parser = _StubParser(workers(NOTHING, languages=["javascript"]))
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", parser)
    root = _project(tmp_path, {"src/a.js": JS})
    scanner = ProjectScanner(root, "javascript", gitignore=None)
    scanner._ts_parser, scanner._use_tree_sitter = parser, True
    with caplog.at_level("WARNING", logger="headrace"):
        project_map = scanner.scan()
    entry = next(entry for entry in project_map["files"] if entry["path"] == "src/a.js")
    assert entry["function_lines"] == {"f": 0}
    assert entry["warning"] == tree_sitter_parser.FAILURE_WARNINGS[ts_worker.GRAMMAR_MISSING]
    assert project_map["warnings"] == [f"src/a.js: {entry['warning']}"]
    info = next(info for info in scanner.scan_files() if info.path == "src/a.js")
    assert info.transient is True


def test_an_error_answer_is_a_worker_failure_that_keeps_the_worker(workers):
    proxy = workers("def parse(path, content):\n    raise ValueError('bad')\n")
    with pytest.raises(TreeSitterFailure) as info:
        proxy.parse("a.js", JS)
    assert info.value.reason == ts_worker.WORKER_FAILED
    assert "ValueError: bad" in str(info.value)
    assert proxy.pid is not None  # an ordinary error does not cost the worker


# ---------- the real environment: tree-sitter reachable only through PYTHONPATH ----------

def _base_interpreter_without_tree_sitter():
    """The base interpreter of this virtual environment, when it is one and cannot import tree-sitter on its own"""
    tree_sitter = pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_javascript")
    base = getattr(sys, "_base_executable", None) or ""
    if not base or sys.prefix == sys.base_prefix:
        pytest.skip("not running in a virtual environment with a separate base interpreter")
    probe = subprocess.run([base, "-I", "-c", "import sys; print(sys.version_info[:2]); import tree_sitter"],
                           capture_output=True, text=True, timeout=60)
    if probe.returncode == 0 or probe.stdout.strip() != str(sys.version_info[:2]):
        pytest.skip("the base interpreter can import tree-sitter itself, or is another Python version")
    return base, str(Path(tree_sitter.__file__).resolve().parent.parent)


def test_a_worker_of_an_interpreter_that_finds_tree_sitter_through_pythonpath_parses(tmp_path):
    """The parent imports tree-sitter from PYTHONPATH (which -I drops); through the handshake the worker finds the same
    grammars, and a JS file gets its function lengths"""
    base, site = _base_interpreter_without_tree_sitter()
    code = ("import json\n"
            "from headrace.tree_sitter_parser import get_tree_sitter_parser\n"
            "from headrace.ts_worker import get_worker\n"
            "parser = get_tree_sitter_parser()\n"
            "result = parser.parse_file('a.js', 'function f() {\\n  return 1;\\n}\\n')\n"
            "worker = get_worker().languages()\n"
            "print(json.dumps({'parent': sorted(parser._parsers), 'both': sorted(parser.get_supported_languages()),"
            " 'worker': sorted(worker) if worker is not None else None,"
            " 'functions': [(f['name'], f['length']) for f in result.functions] if result else None}))\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith("HEADRACE_")}
    env["PYTHONPATH"] = site + os.pathsep + SRC
    done = subprocess.run([base, "-c", code], capture_output=True, text=True, env=env, cwd=str(tmp_path), timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
    seen = json.loads(done.stdout.strip().splitlines()[-1])
    assert "javascript" in seen["parent"]
    assert seen["worker"] == seen["parent"] == seen["both"]
    assert seen["functions"] == [["f", 3]]
