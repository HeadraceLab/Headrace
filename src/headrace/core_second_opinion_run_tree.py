"""
Core second opinion run tree - the process tree of a second opinion's program on Windows (the designer's Part 3 of
reply 12, 2026-12-01): at a limit the program ends with every process it started, as the process group does on Linux
and macOS (core_second_opinion_run).

The program is created suspended inside a Job Object whose limit is "kill on job close", and only then resumed, so
that no instruction of it runs outside the job: a process it starts at once is in the job too. At a limit the job is
terminated (the whole tree). Where the job cannot be made, limited or joined (the system refuses: on Windows before 8
a process that is already in a job may not join another), the program runs all the same, and at a limit the system's
taskkill /T /F ends the tree from the program's process id, its exit code read; where that fails too, the direct
process alone is ended. How the tree ended is the run's `ended`: TREE or CHILD.

A program that ends by itself is left as it ended, as on POSIX: the job's "kill on close" is cleared before its handle
is closed, so what the program left running lives on. This is built without a Windows machine and has not yet been run
on Windows; its tests stand in for the platform and for the calls (the methods of _Kernel).
"""
import ctypes
import os
import subprocess
from typing import Optional

from . import children
from .children import CHILD, TREE

CREATE_SUSPENDED = 0x00000004
KILL_ON_JOB_CLOSE = 0x00002000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
EXTENDED_LIMIT_INFORMATION = 9  # JobObjectExtendedLimitInformation
_TASKKILL_SECONDS = children.default("taskkill time")
RESUME_REFUSED = "the system did not resume it after it was created suspended"


class _BasicLimit(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", ctypes.c_uint32), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", ctypes.c_uint32),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", ctypes.c_uint32), ("SchedulingClass", ctypes.c_uint32)]


class _IoCounters(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint64) for name in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                                                     "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]


class _ExtendedLimit(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", _BasicLimit), ("IoInfo", _IoCounters),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


def limit_information(flags: int) -> _ExtendedLimit:
    """JOBOBJECT_EXTENDED_LIMIT_INFORMATION with the limit flags given and nothing else"""
    info = _ExtendedLimit()
    info.BasicLimitInformation.LimitFlags = flags
    return info


class _Kernel:
    """The Windows calls, through ctypes: each returns what the system returned (a handle, a BOOL, an NTSTATUS)"""

    def __init__(self):
        from ctypes import wintypes
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.ntdll = ctypes.WinDLL("ntdll")
        self.kernel.CreateJobObjectW.restype = wintypes.HANDLE
        self.kernel.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
        for name, arguments in (("SetInformationJobObject", (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                             wintypes.DWORD)),
                                ("AssignProcessToJobObject", (wintypes.HANDLE, wintypes.HANDLE)),
                                ("TerminateJobObject", (wintypes.HANDLE, wintypes.UINT)),
                                ("CloseHandle", (wintypes.HANDLE,))):
            getattr(self.kernel, name).restype = wintypes.BOOL
            getattr(self.kernel, name).argtypes = arguments
        self.ntdll.NtResumeProcess.restype = ctypes.c_long
        self.ntdll.NtResumeProcess.argtypes = (wintypes.HANDLE,)

    def create_job(self):
        return self.kernel.CreateJobObjectW(None, None)

    def set_limit(self, job, flags: int) -> bool:
        info = limit_information(flags)
        return bool(self.kernel.SetInformationJobObject(job, EXTENDED_LIMIT_INFORMATION, ctypes.byref(info),
                                                        ctypes.sizeof(info)))

    def assign(self, job, handle) -> bool:
        return bool(self.kernel.AssignProcessToJobObject(job, handle))

    def resume(self, handle) -> int:
        return self.ntdll.NtResumeProcess(handle)

    def terminate(self, job, code: int) -> bool:
        return bool(self.kernel.TerminateJobObject(job, code))

    def close(self, job) -> bool:
        return bool(self.kernel.CloseHandle(job))


_api = None  # the calls in use: _Kernel's, made at the first run on Windows (a test stands in for them)


def _calls():
    global _api
    if _api is None:
        _api = _Kernel()
    return _api


def handle_of(proc: subprocess.Popen) -> int:
    """The handle of the process subprocess created (with every access right, resuming included)"""
    return int(proc._handle)


def taskkill_program() -> str:
    """The system's taskkill, by its absolute path: never looked up in the current directory or on the search path"""
    return os.path.join(os.environ.get("SystemRoot") or "C:\\Windows", "System32", "taskkill.exe")


def _taskkill(pid: int) -> bool:
    """Whether taskkill ended the tree of the process (its exit code 0)"""
    done = children.run_once([taskkill_program(), "/T", "/F", "/PID", str(pid)], seconds=_TASKKILL_SECONDS, cap=4096)
    return isinstance(done, children.Finished) and done.exit_code == 0


class Tree:
    """The process tree of one run on Windows: made before the process (creationflags), joined once it is created
    (started), and at its end either ended whole (ended) or left as the program left it"""

    def __init__(self):
        self.job = None
        try:
            self.api = _calls()
            job = self.api.create_job()
        except (OSError, AttributeError, ValueError):
            return  # no job: the fallback at a limit
        if job and not self.api.set_limit(job, KILL_ON_JOB_CLOSE):
            self.api.close(job)
            job = None
        self.job = job or None

    @property
    def creationflags(self) -> int:
        return CREATE_SUSPENDED if self.job is not None else 0

    def started(self, proc: subprocess.Popen) -> Optional[str]:
        """The process created suspended joins the job and is resumed; a process that cannot be resumed is ended and
        the reason returned (None when it runs)"""
        if self.job is None:
            return None
        handle = handle_of(proc)
        if not self.api.assign(self.job, handle):
            self.close(clear=False)  # it is in no job: the fallback at a limit
        if self.api.resume(handle) < 0:  # an NTSTATUS: below 0 a failure, above it a success that informs
            _ended(proc)
            self.close(clear=False)
            return RESUME_REFUSED
        return None

    def ended(self, proc: subprocess.Popen, at_limit: bool) -> str:
        """At a limit, or while the program still runs: the tree ended, and how (TREE, CHILD); a program that ended by
        itself is left with what it started ("")"""
        if proc.poll() is not None and not at_limit:
            self.close(clear=True)
            return ""
        how = CHILD
        if self.job is not None and self.api.terminate(self.job, 1):
            how = TREE
        elif _taskkill(proc.pid):
            how = TREE
        _ended(proc)
        self.close(clear=False)
        return how

    def close(self, clear: bool) -> None:
        """The job's handle closed, at most once; with clear its "kill on close" is cleared first, so that what is
        still in it lives on"""
        job, self.job = self.job, None
        if job is None:
            return
        if clear:
            self.api.set_limit(job, 0)
        self.api.close(job)


def _ended(proc: subprocess.Popen) -> None:
    """The direct process ended and reaped (children.end: Windows has no process group)"""
    children.end(proc, children.LIMIT)
