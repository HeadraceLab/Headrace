"""A listed source file that is no regular file when it is read (a file swapped for a named pipe after the walk
listed it, C10-11) is not checked, by the road of a file that cannot be read, with the reason in plain words, and
never blocks the scan (line R-C, ruling 1). The calls run in a child process with a hard time limit; the pipe is made
in tmp_path and never opened by this process."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system"),
              pytest.mark.skipif(sys.platform == "win32", reason="named pipes of POSIX")]

SRC = Path(__file__).resolve().parents[1] / "src"
LIMIT = 10

CHILD = r"""
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
if sys.argv[2] == "scan":
    from headrace.scanner import ProjectScanner
    info = ProjectScanner(root, "python", gitignore=None)._parse_file(root / "a.py", "a.py")
    print(json.dumps({"parse_error": info.parse_error, "functions": info.functions}))
else:
    from headrace.incremental import IncrementalScanner
    scanner = IncrementalScanner.__new__(IncrementalScanner)
    scanner.project_path = root
    print(json.dumps({"hash": scanner._calculate_file_hash("a.py")}))
"""


def _run(root: Path, what: str) -> dict:
    try:
        done = subprocess.run([sys.executable, "-c", CHILD, str(root), what], capture_output=True, text=True,
                              timeout=LIMIT, env=dict(os.environ, PYTHONPATH=str(SRC)), stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        pytest.fail(f"{what}: reading a named pipe blocked (the child was stopped after {LIMIT} s)")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_a_listed_source_file_that_became_a_pipe_is_not_checked_with_its_reason(tmp_path):
    os.mkfifo(tmp_path / "a.py")
    got = _run(tmp_path, "scan")
    assert got == {"parse_error": "NotRegularFile: not a regular file", "functions": []}


def test_the_change_detection_digest_of_a_pipe_is_none_and_does_not_block(tmp_path):
    os.mkfifo(tmp_path / "a.py")
    assert _run(tmp_path, "hash") == {"hash": ""}
