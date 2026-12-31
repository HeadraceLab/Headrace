"""A parse error handed back from the large-stack parse thread leaves no reference cycle behind.

On Python 3.10 parse_python_ast hands parsing to a long-lived thread and raises the thread's SyntaxError again in
the caller's thread. If a frame on the exception's traceback keeps the exception in a local (the result dict),
exception -> traceback -> frame -> exception is a cycle: every frame on the traceback, with every object it holds
(the sensing thread's object among them), then lives until the cyclic collector runs, in whatever thread trips it.
The frames now drop their references as they leave, so reference counting frees those objects at once.
The tests run with the collector off and force the large-stack path on every interpreter.
"""
import gc
import threading
import weakref

import pytest

from headrace import utils

BROKEN_SOURCE = "def broken(:\n    pass\n"


class _Marker:
    """An object a caller's frame holds while the parse error passes through it"""


@pytest.fixture
def big_stack_path(monkeypatch):
    monkeypatch.setattr(utils, "_NEEDS_BIG_STACK", True)
    monkeypatch.setattr(utils, "_parse_state", None)
    monkeypatch.setattr(utils, "_PARSE_POLL_SECONDS", 0.05)


@pytest.fixture
def collector_off():
    gc.collect()
    was_enabled = gc.isenabled()
    gc.disable()
    try:
        yield
    finally:
        if was_enabled:
            gc.enable()


def _parse_holding(box):
    """Holds a marker in this frame while the parse error passes through it; hands out only a weak reference"""
    marker = _Marker()
    box["ref"] = weakref.ref(marker)
    utils.parse_python_ast(BROKEN_SOURCE, "broken.py")


def test_frame_objects_are_freed_after_a_parse_error(big_stack_path, collector_off):
    box = {}
    with pytest.raises(SyntaxError):
        _parse_holding(box)
    assert box["ref"]() is None, "the parse error's traceback is held in a reference cycle"


def test_thread_object_is_freed_after_a_parse_error_in_that_thread(big_stack_path, collector_off):
    box = {}

    def sensing():
        try:
            _parse_holding(box)
        except SyntaxError:
            box["raised"] = True

    worker = threading.Thread(target=sensing, name="sensing-stand-in")
    thread_ref = weakref.ref(worker)
    worker.start()
    worker.join(10)
    assert not worker.is_alive()
    del worker
    assert box.get("raised") is True
    assert box["ref"]() is None, "the parse error's traceback is held in a reference cycle"
    assert thread_ref() is None, "the thread object outlives the thread"


# The other places in src/headrace that raise a caught exception again from a frame that keeps it in a local


def _pump_holding(box):
    """mcp_input.pump raises a read failure of the reader thread again; this frame holds a marker meanwhile"""
    import queue
    from headrace import mcp_input
    marker = _Marker()
    box["ref"] = weakref.ref(marker)
    lines = queue.Queue()
    lines.put(mcp_input.ReadFailure(OSError("read failed")))
    mcp_input.pump(lines, lambda line: None, lambda parsed: None, roots=None, send=lambda request: None)


def test_frame_objects_are_freed_after_a_read_failure_in_the_roots_loop(collector_off):
    box = {}
    with pytest.raises(OSError):
        _pump_holding(box)
    assert box["ref"]() is None, "the read failure's traceback is held in a reference cycle"


class _AliveSlot:
    def alive(self):
        return True


def _worker_parse_holding(box, make_failure):
    """TreeSitterWorker.parse raises the failure of its request again after its bookkeeping; this frame holds a
    marker meanwhile (and no reference to the failure itself)"""
    from headrace.ts_worker import TreeSitterWorker
    marker = _Marker()
    box["ref"] = weakref.ref(marker)
    worker = TreeSitterWorker(command=["no-such-worker"])
    box["worker"] = worker
    worker._acquire = lambda: _AliveSlot()
    worker._release = lambda slot: None

    def request(slot, data, timeout, limit, cap):  # cap: the limit of the answer (line K8 L1)
        raise make_failure()
    worker._request = request
    worker.parse("a.ts", "let a = 1\n")


def test_frame_objects_are_freed_after_an_uncounted_worker_failure(collector_off):
    from headrace.ts_worker_io import WORKER_FAILED, TreeSitterFailure
    box = {}
    with pytest.raises(TreeSitterFailure):
        _worker_parse_holding(box, lambda: TreeSitterFailure(WORKER_FAILED, "an error answer", counted=False))
    assert box["ref"]() is None, "the worker failure's traceback is held in a reference cycle"


# S1b (ruling of 2026-11-15, 10:34): the places listed after S1, repaired with the same test


def _parse_without_thread_holding(box, monkeypatch):
    """parse_python_ast raises a NEW MemoryError held in a local when no parse thread can be made"""
    marker = _Marker()
    box["ref"] = weakref.ref(marker)
    monkeypatch.setattr(utils, "_parse_channel", lambda: None)
    utils.parse_python_ast("x = 1\n" + "#" * (utils.DIRECT_PARSE_MAX_CHARS + 10), "big.py")


def test_frame_objects_are_freed_after_the_no_parse_thread_error(big_stack_path, collector_off, monkeypatch):
    box = {}
    with pytest.raises(MemoryError):
        _parse_without_thread_holding(box, monkeypatch)
    assert box["ref"]() is None, "the MemoryError's traceback is held in a reference cycle"


def _parse_with_dead_thread_holding(box, monkeypatch):
    """parse_python_ast raises a NEW MemoryError held in a local when the parse thread dies before it answers"""
    marker = _Marker()
    box["ref"] = weakref.ref(marker)
    channel = utils._parse_channel()
    channel.requests.put(None)  # the agreed exit signal
    channel.worker.join(10)
    monkeypatch.setattr(utils, "_parse_channel", lambda: channel)
    utils.parse_python_ast("x = 1\n", "a.py")


def test_frame_objects_are_freed_after_the_parse_thread_died_error(big_stack_path, collector_off, monkeypatch):
    box = {}
    with pytest.raises(MemoryError):
        _parse_with_dead_thread_holding(box, monkeypatch)
    assert box["ref"]() is None, "the MemoryError's traceback is held in a reference cycle"


def _worker_with_failing_start(make_failure):
    from headrace.ts_worker import TreeSitterWorker
    worker = TreeSitterWorker(command=["no-such-worker"])

    def ensure_started(slot):
        raise make_failure()
    worker._ensure_started = ensure_started
    return worker


def _languages_holding(box, worker):
    marker = _Marker()
    box["ref"] = weakref.ref(marker)
    assert worker.languages() is None


def test_frame_objects_are_freed_after_a_failed_start_in_languages_is_raised(collector_off):
    """languages() keeps a failed start on the handle for the next parse; once that parse has raised it, nothing
    of languages()'s frame or its caller's is left"""
    from headrace.ts_worker_io import WORKER_FAILED, TreeSitterFailure
    box = {}
    worker = _worker_with_failing_start(lambda: TreeSitterFailure(WORKER_FAILED, "cannot start"))
    _languages_holding(box, worker)
    assert worker._startup_failure is not None
    with pytest.raises(TreeSitterFailure):
        worker.parse("a.ts", "let a = 1\n")
    assert worker._startup_failure is None
    assert box["ref"]() is None, "the start failure's traceback is held in a reference cycle"


def test_a_remembered_counted_failure_holds_no_caller_frame_and_the_raised_one_keeps_its_traceback(collector_off):
    from headrace.ts_worker_io import TIMED_OUT, TreeSitterFailure
    box = {}
    with pytest.raises(TreeSitterFailure) as raised:
        _worker_parse_holding(box, lambda: TreeSitterFailure(TIMED_OUT, "tree-sitter exceeded 5 seconds"))
    assert raised.value.__traceback__ is not None and raised.value.reason == TIMED_OUT
    del raised
    worker = box["worker"]  # the handle, whose memo keeps the failure
    (remembered, _), = worker._recent_failures.values()
    assert (remembered.reason, str(remembered), remembered.counted) == (TIMED_OUT, "tree-sitter exceeded 5 seconds",
                                                                        True)
    assert remembered.__traceback__ is None
    assert box["ref"]() is None, "the remembered failure holds the caller's frames"


class _BrokenGrammarModule:
    @staticmethod
    def language():
        raise ValueError("incompatible grammar")


def _load_grammars_holding(box, monkeypatch):
    import sys
    from headrace import tree_sitter_parser
    marker = _Marker()
    box["ref"] = weakref.ref(marker)
    monkeypatch.setitem(sys.modules, "broken_grammar_pack", _BrokenGrammarModule)
    monkeypatch.setattr(tree_sitter_parser, "TS_LANGUAGE_PACKS", {"broken": ("broken_grammar_pack", ["language"])})
    monkeypatch.setattr(tree_sitter_parser, "Language", lambda handle: handle, raising=False)
    monkeypatch.setattr(tree_sitter_parser, "Parser", lambda language: language, raising=False)
    parser = object.__new__(tree_sitter_parser.TreeSitterParser)
    parser._parsers, parser._languages, parser._load_failures = {}, {}, {}
    parser._init_languages()
    box["failures"] = parser.load_failures()


def test_frame_objects_are_freed_after_a_grammar_that_cannot_be_loaded(collector_off, monkeypatch):
    box = {}
    _load_grammars_holding(box, monkeypatch)
    assert set(box["failures"]) == {"broken"}
    assert box["ref"]() is None, "the grammar's load error is held in a reference cycle"
