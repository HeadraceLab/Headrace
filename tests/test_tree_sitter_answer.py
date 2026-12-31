"""The tree-sitter worker's answer is bounded (line K8 L1 step 5; the design K8 of 2026-12-22, F3; the lead's ruling of
2026-12-22 evening): an answer line of more than children.LIMITS' "tree-sitter answer per byte" times the file's bytes
plus its "tree-sitter answer floor" is read to its end and dropped, never held whole; the worker is discarded and the
request fails with the reason answer_too_large, a worker failure like over_memory (counted toward the breaker,
remembered for the same content), whose words stand where every worker failure's words stand (FAILURE_WARNINGS, the
function length notes). Stand-in workers, without tree-sitter."""
import io
import queue
import sys
from pathlib import Path

import pytest

from headrace import children, skip_notes, tree_sitter_parser, ts_worker
from headrace.ts_worker import TreeSitterFailure, TreeSitterWorker
from _processes import gone_within

SRC = str(Path(__file__).resolve().parents[1] / "src")
CONTENT = "function f() {}"


def _command(size: int) -> list:
    """A worker whose answer carries size bytes more than an empty result"""
    code = (f"import sys\nsys.path.insert(0, {SRC!r})\nfrom headrace.ts_worker import run_worker\n"
            "def parse(path, content):\n"
            f"    return {{'path': path, 'language': 'javascript', 'functions': [], 'padding': 'x' * {size}}}\n"
            "run_worker(parse=parse)\n")
    return [sys.executable, "-c", code]


def _limit() -> int:
    return ts_worker.answer_limit_bytes(len(CONTENT.encode("utf-8")))


def test_the_limit_is_the_rows_of_the_table_of_child_limits():
    per_byte, floor = children.LIMITS["tree-sitter answer per byte"], children.LIMITS["tree-sitter answer floor"]
    assert (per_byte.default, floor.default) == (8, 16384)
    assert ts_worker.answer_limit_bytes(1000) == 8 * 1000 + 16384


def test_an_answer_over_the_limit_fails_the_request_with_its_own_reason_and_ends_the_worker():
    proxy = TreeSitterWorker(command=_command(_limit() + 1000))
    try:
        proxy.start()
        worker = proxy.pid
        with pytest.raises(TreeSitterFailure) as info:
            proxy.parse("a.js", CONTENT)
        assert info.value.reason == ts_worker.ANSWER_TOO_LARGE == "answer_too_large"
        assert info.value.counted is True
        assert str(info.value) == f"the tree-sitter worker's answer for this file came to more than {_limit()} bytes"
        assert proxy.pid is None and gone_within(worker, 10)
        with pytest.raises(TreeSitterFailure) as again:  # the same content: remembered, at once, uncounted
            proxy.parse("a.js", CONTENT)
        assert again.value.reason == ts_worker.ANSWER_TOO_LARGE and again.value.counted is False
    finally:
        proxy.shutdown()


def test_an_answer_within_the_limit_is_read():
    proxy = TreeSitterWorker(command=_command(_limit() - 1000))
    try:
        assert proxy.parse("a.js", CONTENT)["language"] == "javascript"
    finally:
        proxy.shutdown()


# ---------- k8l1-1 (the look of 2026-12-22): the limit applied is the limit of the request whose answer is read ----------

def _sized_command() -> list:
    """A worker whose answer for a file of n characters carries 2 x n characters more: within 8 x n + 16384 for every
    n, and over the floor alone from about 8 KB on"""
    code = (f"import sys\nsys.path.insert(0, {SRC!r})\nfrom headrace.ts_worker import run_worker\n"
            "def parse(path, content):\n"
            "    return {'path': path, 'language': 'javascript', 'functions': [], 'padding': 'x' * (2 * len(content))}\n"
            "run_worker(parse=parse)\n")
    return [sys.executable, "-c", code]


LARGE = "// " + "y" * (20 * 1024) + "\n"  # a file of about 20 KB: its answer, about 41 KB, is over the floor


def test_a_large_file_as_the_first_request_of_a_fresh_worker_is_answered():
    proxy = TreeSitterWorker(command=_sized_command())
    try:
        assert proxy.parse("a.js", LARGE)["language"] == "javascript"
    finally:
        proxy.shutdown()


def test_a_large_file_after_a_start_and_after_the_handshake_of_languages_is_answered():
    for begin in ("start", "languages"):
        proxy = TreeSitterWorker(command=_sized_command())
        try:
            getattr(proxy, begin)()
            assert proxy.parse("a.js", LARGE)["language"] == "javascript", begin
        finally:
            proxy.shutdown()


def test_a_small_file_then_a_large_one_then_a_small_one_are_each_held_to_their_own_limit():
    proxy = TreeSitterWorker(command=_sized_command())
    try:
        pid = None
        for name, content in (("a.js", CONTENT), ("b.js", LARGE), ("c.js", CONTENT), ("d.js", LARGE)):
            assert proxy.parse(name, content)["path"] == name, name
            assert pid is None or proxy.pid == pid, "the worker was ended between two answers within their limits"
            pid = proxy.pid
        assert proxy._failures == 0
    finally:
        proxy.shutdown()


def test_answers_really_over_their_own_limit_fail_and_three_disable_the_worker():
    """An answer of 10 x the file plus the floor is over its own limit at every size; three in a row disable the
    handle, as three answers over the memory limit do"""
    code = (f"import sys\nsys.path.insert(0, {SRC!r})\nfrom headrace.ts_worker import run_worker\n"
            "def parse(path, content):\n"
            "    return {'path': path, 'language': 'javascript', 'padding': 'x' * (10 * len(content) + 16384)}\n"
            "run_worker(parse=parse)\n")
    proxy = TreeSitterWorker(command=[sys.executable, "-c", code])
    try:
        for name, content in (("a.js", CONTENT), ("b.js", LARGE), ("c.js", CONTENT + " ")):
            with pytest.raises(TreeSitterFailure) as info:
                proxy.parse(name, content)
            limit = ts_worker.answer_limit_bytes(len(content.encode("utf-8")))
            assert info.value.reason == ts_worker.ANSWER_TOO_LARGE, name
            assert str(info.value) == f"the tree-sitter worker's answer for this file came to more than {limit} bytes"
        with pytest.raises(TreeSitterFailure) as info:
            proxy.parse("d.js", CONTENT)
        assert info.value.reason == ts_worker.WORKER_DISABLED
    finally:
        proxy.shutdown()


def test_an_answer_over_its_own_limit_after_a_larger_request_on_the_same_worker_fails():
    """k8l1b-3 (the second look): a small file whose answer is over its own limit, sent right after a large file on the
    same worker, is held to its own limit, not to the large file's"""
    code = (f"import sys\nsys.path.insert(0, {SRC!r})\nfrom headrace.ts_worker import run_worker\n"
            "def parse(path, content):\n"
            "    padding = 'x' * 30000 if len(content) < 100 else ''\n"
            "    return {'path': path, 'language': 'javascript', 'functions': [], 'padding': padding}\n"
            "run_worker(parse=parse)\n")
    proxy = TreeSitterWorker(command=[sys.executable, "-c", code])
    try:
        assert proxy.parse("a.js", LARGE)["path"] == "a.js"
        with pytest.raises(TreeSitterFailure) as info:
            proxy.parse("b.js", CONTENT)
        assert info.value.reason == ts_worker.ANSWER_TOO_LARGE
        assert str(info.value) == f"the tree-sitter worker's answer for this file came to more than {_limit()} bytes"
    finally:
        proxy.shutdown()


def test_the_reader_drops_a_line_over_its_cap_and_keeps_reading():
    lines: "queue.Queue" = queue.Queue()
    ts_worker._read_lines(io.BytesIO(b"small\n" + b"y" * 5000 + b"\nnext\n"), lines, lambda: 100)
    assert lines.get_nowait() == b"small\n"
    assert lines.get_nowait() == children.LineOverCap(5001, 100)  # the size it had, and the limit it was held to
    assert lines.get_nowait() == b"next\n"
    assert lines.get_nowait() is None


def test_a_reader_that_meets_an_error_ends_the_read_and_writes_no_traceback(monkeypatch):
    """k8l1-2: a reader thread that meets an exception nobody catches writes its traceback to standard error while its
    process may be ending (the abort of N-241): the error ends the read (None, the child's end), and nothing is
    written"""
    import threading
    hooked = []
    monkeypatch.setattr(threading, "excepthook", hooked.append)

    class Broken:
        def readline(self, *args):
            raise TypeError("not bytes")
    lines: "queue.Queue" = queue.Queue()
    ts_worker._read_lines(Broken(), lines, lambda: 100)
    assert lines.get_nowait() is None and hooked == []


def test_the_reason_has_its_words_where_every_worker_failure_has_them():
    reason = ts_worker.ANSWER_TOO_LARGE
    assert tree_sitter_parser.FAILURE_WARNINGS[reason] == (
        "the tree-sitter worker's answer for this file came to more than its limit; the regex path was used and "
        "function lengths are 0")
    for label, notes in skip_notes.FUNCTION_LENGTH_SKIPS.items():
        assert notes[reason] == (f"function length for {label} (the tree-sitter worker's answer for this file came "
                                 "to more than its limit)"), label
        assert set(notes) >= {tree_sitter_parser.OVER_MEMORY, reason}
