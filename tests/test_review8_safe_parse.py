"""Final review R1 (robustness): on Python 3.10 a single huge expression crashed the whole process.

This version has no C stack protection while building the syntax tree: a chain of about 150,000
additions in one statement makes the interpreter exit with a segmentation fault (from 3.11 on it raises
RecursionError instead, recorded as parse_error). A guarded caller could take down the MCP server with a single
tool call; with one such file in the project, every check that depends on scanning would crash.

All Python parsing now goes through utils.parse_python_ast: on 3.10 it parses in a dedicated thread
with a large stack and limits the source size (more than SAFE_PARSE_MAX_CHARS characters is recorded as
parse_error). Crash-type cases run in a subprocess, so a crash fails the test instead of taking pytest itself
down.
"""
import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from headrace import utils
from headrace.core import CoreChecker

SRC = str(Path(__file__).resolve().parents[1] / "src")
HUGE = "x = 1" + " + 1" * 200000 + "\n"


def run_child(code: str, cwd: Path, stdin: str = None, env_extra=None):
    import os
    env = {k: v for k, v in os.environ.items() if not k.startswith("HEADRACE_")}
    env["PYTHONPATH"] = SRC + os.pathsep + env.get("PYTHONPATH", "")
    env.update(env_extra or {})
    return subprocess.run([sys.executable, "-c", textwrap.dedent(code)], cwd=str(cwd), env=env,
                          input=stdin, capture_output=True, text=True, timeout=300)


def test_huge_expression_check_does_not_crash(tmp_path):
    child = run_child(f"""
        import json
        from headrace.core import CoreChecker
        r = CoreChecker({str(tmp_path)!r}, "python", {{"layers": []}}, gitignore=None).check_new_code(
            "pkg/z.py", "x = 1" + " + 1" * 200000 + "\\n", {{"files": []}})
        print(json.dumps({{"go_ahead": r.go_ahead, "errors": [v.type for v in r.violations if v.severity == "error"]}}))
    """, tmp_path)
    assert child.returncode == 0, (child.returncode, child.stderr[-2000:])
    result = json.loads(child.stdout.strip().splitlines()[-1])
    if sys.version_info >= (3, 11):
        assert result == {"go_ahead": False, "errors": ["parse_error"]}


def test_huge_file_in_project_does_not_crash_other_checks(tmp_path):
    root = tmp_path / "proj"
    (root / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "pkg" / "big.py").write_text(HUGE, encoding="utf-8")
    (root / "pkg" / "ok.py").write_text("def ok():\n    return 1\n", encoding="utf-8")
    child = run_child("""
        from headrace import Headrace
        r = Headrace(".").check_file("pkg/ok.py")
        print(r.go_ahead)
    """, root)
    assert child.returncode == 0, (child.returncode, child.stderr[-2000:])
    assert child.stdout.strip().splitlines()[-1] == "True"


def test_mcp_server_survives_huge_expression(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "pre_flight_check", "arguments": {"file_path": "pkg/z.py", "code": HUGE}}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
    ]
    child = run_child("from headrace.mcp_server import main; main()", root,
                      stdin="".join(json.dumps(r) + "\n" for r in requests),
                      env_extra={"HEADRACE_PROJECT": str(root)})
    assert child.returncode == 0, (child.returncode, child.stderr[-2000:])
    ids = [json.loads(line).get("id") for line in child.stdout.splitlines() if line.strip()]
    assert ids == [1, 2, 3], ids


# ---------- Large-stack thread and size limit (the 3.10 path forced on, verified on every version) ----------

@pytest.fixture
def big_stack_path(monkeypatch):
    monkeypatch.setattr(utils, "_NEEDS_BIG_STACK", True)


def test_big_stack_path_parses_like_ast(big_stack_path):
    import ast
    source = "import os\n\n\ndef f(a, b=1):\n    return a + b\n"
    assert ast.dump(utils.parse_python_ast(source, "m.py")) == ast.dump(ast.parse(source, "m.py"))


def test_big_stack_path_propagates_syntax_error(big_stack_path):
    with pytest.raises(SyntaxError) as info:
        utils.parse_python_ast("x = 1\ndef broken(:\n", "m.py")
    assert info.value.lineno == 2 and info.value.filename == "m.py"


def test_big_stack_path_rejects_oversized_source(big_stack_path, monkeypatch):
    monkeypatch.setattr(utils, "SAFE_PARSE_MAX_CHARS", 100)
    with pytest.raises(MemoryError, match="source exceeds"):
        utils.parse_python_ast("x = 1\n" * 50, "m.py")


def test_oversized_source_is_a_parse_error(big_stack_path, monkeypatch, tmp_path):
    monkeypatch.setattr(utils, "SAFE_PARSE_MAX_CHARS", 100)
    result = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None).check_new_code("pkg/z.py", "x = 1\n" * 50, {"files": []})
    errors = [v for v in result.violations if v.type == "parse_error"]
    assert len(errors) == 1 and "source exceeds" in errors[0].message and result.go_ahead is False


@pytest.fixture
def fresh_worker(big_stack_path, monkeypatch):
    """Each test creates a fresh parse thread (instead of reusing one created by an earlier test)"""
    monkeypatch.setattr(utils, "_parse_state", None)


def test_big_stack_path_restores_thread_stack_size(fresh_worker):
    import threading
    threading.stack_size(2 * 1024 * 1024)   # a known non-default value: without the restore logic it becomes 256 MB
    try:
        utils.parse_python_ast("x = 1\n", "m.py")
        assert threading.stack_size() == 2 * 1024 * 1024
    finally:
        threading.stack_size(0)


def test_one_persistent_parse_thread(fresh_worker):
    import threading

    def workers():
        return {t.ident for t in threading.enumerate() if t.name == "headrace-parse"}
    before = workers()          # earlier tests each created a parse thread (daemon threads, still waiting)
    for _ in range(20):
        utils.parse_python_ast("def f():\n    return 1\n", "m.py")
    assert len(workers() - before) == 1


def test_concurrent_parses_get_their_own_results(fresh_worker):
    import ast
    from concurrent.futures import ThreadPoolExecutor
    sources = [f"def f{i}():\n    return {i}\n" for i in range(64)]
    with ThreadPoolExecutor(8) as pool:
        trees = list(pool.map(lambda src: utils.parse_python_ast(src, "m.py"), sources))
    assert [t.body[0].name for t in trees] == [f"f{i}" for i in range(64)]
    assert all(isinstance(t, ast.Module) for t in trees)


def _cannot_start_threads(monkeypatch):
    import threading

    def refuse(self):
        raise RuntimeError("can't start new thread")
    monkeypatch.setattr(threading.Thread, "start", refuse)


def test_small_source_parses_when_no_thread_can_start(fresh_worker, monkeypatch):
    _cannot_start_threads(monkeypatch)
    tree = utils.parse_python_ast("def f():\n    return 1\n", "m.py")
    assert tree.body[0].name == "f"


def test_large_source_is_a_parse_error_when_no_thread_can_start(fresh_worker, monkeypatch, tmp_path):
    _cannot_start_threads(monkeypatch)
    large = "x = 1\n" * (utils.DIRECT_PARSE_MAX_CHARS // 6 + 10)
    with pytest.raises(MemoryError, match="parse thread"):
        utils.parse_python_ast(large, "m.py")
    result = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None).check_new_code("pkg/z.py", large, {"files": []})
    assert [v.type for v in result.violations if v.severity == "error"] == ["parse_error"]


@pytest.mark.skipif(not hasattr(__import__("os"), "fork"), reason="requires os.fork")
@pytest.mark.filterwarnings("ignore:This process .* is multi-threaded:DeprecationWarning")
def test_parse_thread_is_recreated_after_fork(fresh_worker):
    import os
    utils.parse_python_ast("x = 1\n", "m.py")          # the parent already has a parse thread
    pid = os.fork()
    if pid == 0:                                       # child: no parse thread; it must create one, not wait forever
        import signal
        signal.alarm(20)
        try:
            ok = utils.parse_python_ast("y = 2\n", "m.py").body[0].targets[0].id == "y"
        except BaseException:
            ok = False
        os._exit(0 if ok else 1)
    _, status = os.waitpid(pid, 0)
    assert os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0, status


@pytest.mark.skipif(sys.platform == "win32", reason="requires a POSIX sh to close file descriptors")
def test_mcp_server_starts_with_stderr_closed(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    import os
    env = {k: v for k, v in os.environ.items() if not k.startswith("HEADRACE_")}
    env.update(PYTHONPATH=SRC, HEADRACE_PROJECT=str(root))
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
    child = subprocess.run(["sh", "-c", 'exec "$0" -c "$1" 2>&-', sys.executable,
                            "from headrace.mcp_server import main; main()"],
                           input=json.dumps(init) + "\n", capture_output=True, text=True, env=env, timeout=60)
    assert child.returncode == 0
    assert [json.loads(line).get("id") for line in child.stdout.splitlines() if line.strip()] == [1]


def test_scanner_uses_the_safe_parser(big_stack_path, monkeypatch):
    from headrace import scanner
    calls = []
    real = utils.parse_python_ast
    monkeypatch.setattr(utils, "parse_python_ast", lambda s, f="<unknown>": calls.append(f) or real(s, f))
    scanner.parse_python_source("def f():\n    return 1\n", "a.py")
    assert calls == ["a.py"]


def test_mcp_server_enables_faulthandler(tmp_path):
    """If the interpreter still crashes for some other reason, standard error at least keeps the Python stack
    to help locate the cause"""
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    child = run_child("""
        import faulthandler
        from headrace.mcp_server import main
        main()
        import sys
        sys.__stdout__.write(str(faulthandler.is_enabled()) + "\\n")
    """, root, stdin="", env_extra={"HEADRACE_PROJECT": str(root)})
    assert child.returncode == 0, child.stderr[-2000:]
    assert child.stdout.strip().splitlines()[-1] == "True"



# ---------- Issues found by the independent verification of 82c96b5 ----------

def _run_with_deadline(func, seconds=10):
    """Runs in another thread; a timeout counts as a hang (the test fails instead of hanging the whole suite)"""
    import threading
    box = {}

    def target():
        try:
            box["value"] = func()
        except BaseException as e:
            box["error"] = e
    worker = threading.Thread(target=target, daemon=True)
    worker.start()
    worker.join(seconds)
    assert not worker.is_alive(), "hung"
    if "error" in box:
        raise box["error"]
    return box.get("value")


def test_parse_thread_does_not_keep_the_last_tree(fresh_worker):
    """F1: between requests, the parse thread must not hold on to the previous source and syntax tree"""
    import gc
    import weakref
    tree = utils.parse_python_ast("x = 1\n" * 1000, "m.py")
    ref = weakref.ref(tree)
    del tree
    gc.collect()
    assert ref() is None


def test_fork_while_another_thread_holds_the_worker_lock(fresh_worker):
    """F2: when another thread holds the parse thread's lock at fork time, the child can still parse"""
    import os
    import threading
    if not hasattr(os, "fork"):
        pytest.skip("requires os.fork")
    utils.parse_python_ast("x = 1\n", "m.py")
    holding, release = threading.Event(), threading.Event()

    def hold():
        with utils._PARSE_WORKER_LOCK:
            holding.set()
            release.wait(10)
    holder = threading.Thread(target=hold, daemon=True)
    holder.start()
    holding.wait(5)
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        pid = os.fork()
    if pid == 0:
        import signal
        signal.alarm(20)
        try:
            ok = utils.parse_python_ast("y = 2\n", "m.py").body[0].targets[0].id == "y"
        except BaseException:
            ok = False
        os._exit(0 if ok else 1)
    release.set()
    _, status = os.waitpid(pid, 0)
    assert os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0, status


def test_reentrant_parse_from_the_parse_thread(fresh_worker):
    """F4: a hook that runs on the parse thread during parsing (for example warnings.showwarning) and parses
    again must not deadlock"""
    import warnings
    nested = []
    original = warnings.showwarning

    def hook(*args, **kwargs):
        nested.append(utils.parse_python_ast("z = 3\n", "inner.py").body[0].targets[0].id)
    with warnings.catch_warnings():
        warnings.simplefilter("always")
        warnings.showwarning = hook
        try:
            _run_with_deadline(lambda: utils.parse_python_ast("s = '\\d'\n", "outer.py"))
        finally:
            warnings.showwarning = original
    assert nested == ["z"]


def test_parse_thread_survives_a_failing_request(fresh_worker):
    """F5: when a request fails while writing its result, the parse thread must not exit (otherwise every later
    parse hangs).
    Review round 9, F9: checking only that the next parse succeeds does not catch a regression (a dead thread is
    recreated on the next call, which hides it exactly), so assert that the same parse thread handles the next
    request"""
    import threading

    class Poisoned(dict):
        def __setitem__(self, key, value):
            raise MemoryError("failed to write the result")
    utils.parse_python_ast("x = 1\n", "m.py")
    before = utils._parse_state
    done = threading.Event()
    before.requests.put(("x = 1\n", "m.py", Poisoned(), done))
    assert done.wait(10)
    tree = _run_with_deadline(lambda: utils.parse_python_ast("y = 2\n", "m.py"))
    assert tree.body[0].targets[0].id == "y"
    assert utils._parse_state is before, "the parse thread exited and was recreated"
    assert before.worker.is_alive() and not before.exited.is_set()


def test_dead_parse_thread_does_not_hang_callers(fresh_worker, monkeypatch):
    """F5: if the parse thread still exits unexpectedly, callers must not wait forever; the next call recreates
    the thread"""
    utils.parse_python_ast("x = 1\n", "m.py")
    channel = utils._parse_state
    channel.requests.put(None)              # make the parse thread exit by protocol, simulating an unexpected death
    channel.worker.join(10)
    assert not channel.worker.is_alive() and channel.exited.is_set()
    tree = _run_with_deadline(lambda: utils.parse_python_ast("y = 2\n", "m.py"))
    assert tree.body[0].targets[0].id == "y"


def test_parse_thread_gets_the_big_stack(fresh_worker, monkeypatch):
    """F9: the stack size in effect when the parse thread starts is _PARSE_STACK_SIZE (catches a regression
    without having to crash the interpreter)"""
    import threading
    seen = []
    original = threading.Thread.start

    def start(self):
        if self.name == "headrace-parse":
            seen.append(threading.stack_size())
        return original(self)
    monkeypatch.setattr(threading.Thread, "start", start)
    utils.parse_python_ast("x = 1\n", "m.py")
    assert seen == [utils._PARSE_STACK_SIZE]


def test_waiting_caller_notices_the_parse_thread_dying(fresh_worker, monkeypatch):
    """F5: when the parse thread exits while a caller is already waiting for its result, the caller must fail
    within seconds instead of waiting forever"""
    import threading
    utils.parse_python_ast("x = 1\n", "m.py")
    gate, busy = threading.Event(), threading.Event()

    def blocking(request):
        busy.set()
        gate.wait(10)
    monkeypatch.setattr(utils, "_serve_parse_request", blocking)
    requests = utils._parse_channel().requests
    requests.put(("x = 1\n", "m.py", {}, threading.Event()))   # keep the parse thread busy
    assert busy.wait(5)
    requests.put(None)                                          # then make it exit
    result = {}

    def call():
        try:
            utils.parse_python_ast("y = 2\n", "m.py")           # queued after the exit signal, so never handled
        except MemoryError as e:
            result["error"] = str(e)
    caller = threading.Thread(target=call, daemon=True)
    caller.start()
    import time
    time.sleep(0.2)
    gate.set()
    caller.join(10)
    assert not caller.is_alive(), "the caller kept waiting for a parse thread that had already exited"
    assert "the parse thread exited unexpectedly" in result.get("error", "")
