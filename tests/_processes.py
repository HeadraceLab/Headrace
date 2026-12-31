"""Whether a process is gone, for tests that wait for a worker process to end.

A process counts as gone when it does not exist or when it is a zombie (it has ended and nobody has reaped it yet):
`os.kill(pid, 0)` succeeds for a zombie, and in a container whose process 1 does not reap orphans an ended worker
stays a zombie. The state is read from /proc/<pid>/stat where /proc/<pid> exists, otherwise from `ps`; where
neither can be asked, `os.kill(pid, 0)` alone decides.
"""
import os
import subprocess
import time
from pathlib import Path


def _zombie(pid: int) -> bool:
    """True when pid is a zombie or no longer exists; False when it runs or its state cannot be asked"""
    proc = Path(f"/proc/{pid}")
    if proc.exists():
        try:
            stat = (proc / "stat").read_text(encoding="utf-8", errors="replace")
        except (FileNotFoundError, ProcessLookupError):
            return True
        except OSError:
            return False
        return stat[stat.rindex(")") + 1:].split()[:1] == ["Z"]
    try:
        answer = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return False
    state = answer.stdout.strip()
    return answer.returncode != 0 or not state or state.startswith("Z")


def is_gone(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, PermissionError):
        return True
    return _zombie(pid)


def gone_within(pid: int, within: float) -> bool:
    """Wait up to within seconds for pid to be gone"""
    deadline = time.monotonic() + within
    while time.monotonic() < deadline:
        if is_gone(pid):
            return True
        time.sleep(0.05)
    return False
