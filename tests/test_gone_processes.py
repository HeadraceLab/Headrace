"""The test helper `_gone(pid, within)` of tests/test_ts_worker.py and tests/test_tree_sitter_worker_pool.py counts
a process as gone when it does not exist or when it is a zombie (it has ended and nobody has reaped it yet).

`os.kill(pid, 0)` succeeds for a zombie, so in a container whose process 1 does not reap orphans a worker that has
ended itself would still look alive. A child of this process that has exited and is not waited for is such a
zombie: it counts as gone, although `os.kill(pid, 0)` still succeeds; a running child is not gone.
"""
import os
import subprocess
import sys

import pytest

import test_tree_sitter_worker_pool
import test_ts_worker

pytestmark = pytest.mark.skipif(os.name != "posix", reason="zombie processes and their states are a POSIX matter")

GONE = [pytest.param(test_ts_worker._gone, id="test_ts_worker"),
        pytest.param(test_tree_sitter_worker_pool._gone, id="test_tree_sitter_worker_pool")]


@pytest.mark.parametrize("gone", GONE)
def test_a_child_that_has_exited_and_is_not_waited_for_is_gone(gone):
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    try:
        assert gone(child.pid, within=2.0)
        os.kill(child.pid, 0)  # still there as a zombie: nobody has reaped it
    finally:
        child.wait()


@pytest.mark.parametrize("gone", GONE)
def test_a_running_child_is_not_gone(gone):
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        assert not gone(child.pid, within=0.5)
    finally:
        child.kill()
        child.wait()
