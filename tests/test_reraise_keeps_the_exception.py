"""After the repairs that drop a frame's reference to an exception raised again (S1 of 2026-11-15), the caller still
gets the same exception object, with the traceback of the place where it was raised first (review of wave 1, lens A,
F2). Mutants: the parse thread's SyntaxError raised again without its traceback (O3); TreeSitterWorker.parse raising a
new copy of its request's failure (O4).
"""
import traceback

import pytest

from headrace import utils

BROKEN_SOURCE = "def broken(:\n    pass\n"


def test_the_parse_thread_s_syntax_error_reaches_the_caller_with_its_traceback(monkeypatch):
    monkeypatch.setattr(utils, "_NEEDS_BIG_STACK", True)
    monkeypatch.setattr(utils, "_parse_state", None)
    monkeypatch.setattr(utils, "_PARSE_POLL_SECONDS", 0.05)
    with pytest.raises(SyntaxError) as caught:
        utils.parse_python_ast(BROKEN_SOURCE, "broken.py")
    names = [frame.name for frame in traceback.extract_tb(caught.value.__traceback__)]
    assert "parse_python_ast" in names and "_serve_parse_request" in names, names


class _AliveSlot:
    def alive(self):
        return True


def test_the_worker_raises_the_failure_of_its_request_itself():
    from headrace.ts_worker import TreeSitterWorker
    from headrace.ts_worker_io import WORKER_FAILED, TreeSitterFailure
    raised = []
    worker = TreeSitterWorker(command=["no-such-worker"])
    worker._acquire = lambda: _AliveSlot()
    worker._release = lambda slot: None

    def request(slot, data, timeout, limit, cap):  # cap: the limit of the answer (line K8 L1)
        raised.append(TreeSitterFailure(WORKER_FAILED, "an error answer", counted=False))
        raise raised[0]
    worker._request = request
    with pytest.raises(TreeSitterFailure) as caught:
        worker.parse("a.ts", "let a = 1\n")
    assert caught.value is raised[0]
    names = [frame.name for frame in traceback.extract_tb(caught.value.__traceback__)]
    assert "request" in names and "parse" in names, names
