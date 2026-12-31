"""The Windows calls of the second opinion's process tree as they reach the system (the review of windows-tree, L1):
the real _Kernel of core_second_opinion_run_tree runs here on POSIX, under a stand-in for ctypes.WinDLL that records
every call with its arguments, and the restype and argtypes set on it, and can refuse any one of them.

Windows cannot be run here; what these tests hold is what Headrace hands the system: the functions called, in which
order, with which handle, flags, information class and length. The stand-in provider is the suite's
(_second_opinion_provider, a sleeper of at most 30 seconds); every process a test starts is ended by its own id."""
import ctypes
import subprocess
from ctypes import wintypes

import pytest

from _second_opinion_provider import NOTHING, Provider, end, gone
from headrace import core_second_opinion_run as run
from headrace import core_second_opinion_run_tree as tree

LIMITS = dict(memory_bytes=512 * 1024 * 1024, max_output=256 * 1024)
JOB = 4711
# What each function gives when it is not refused, and when it is (NtResumeProcess: an NTSTATUS, below 0 a failure)
GIVES = {"CreateJobObjectW": (JOB, 0), "SetInformationJobObject": (1, 0), "AssignProcessToJobObject": (1, 0),
         "NtResumeProcess": (0, -1073741790), "TerminateJobObject": (1, 0), "CloseHandle": (1, 0)}
BROKEN = {}  # a refused function named here raises its error instead of returning its failure


class Library:
    """A stand-in for one DLL: each function, once named, records its calls into the shared log"""

    def __init__(self, name, log, refuse, use_last_error=False):
        self.name, self.log, self.refuse, self.functions = name, log, refuse, {}

    def __getattr__(self, function):
        if function.startswith("_"):
            raise AttributeError(function)
        if function not in self.functions:
            self.functions[function] = Function(self, function)
        return self.functions[function]


class Function:
    def __init__(self, library, name):
        self.library, self.name, self.restype, self.argtypes = library, name, ctypes.c_int, None

    def __call__(self, *arguments):
        self.library.log.append((self.library.name, self.name, arguments))
        if self.name in self.library.refuse and self.name in BROKEN:
            raise BROKEN[self.name]
        given, refused = GIVES.get(self.name, (0, 0))
        return refused if self.name in self.library.refuse else given


@pytest.fixture
def system(monkeypatch):
    """ctypes.WinDLL stood in for (the real _Kernel is built on it), the platform for Windows, Popen given its creation
    flags, the process handle read as its id"""
    log, refuse, libraries, flags, popen = [], set(), {}, [], subprocess.Popen

    def win_dll(name, use_last_error=False):
        libraries.setdefault(name, Library(name, log, refuse, use_last_error))
        return libraries[name]

    def started(*args, creationflags=0, **kwargs):
        flags.append(creationflags)
        return popen(*args, **kwargs)
    monkeypatch.setattr(ctypes, "WinDLL", win_dll, raising=False)
    monkeypatch.setattr(tree, "_api", None)
    monkeypatch.setattr(tree, "handle_of", lambda proc: proc.pid)
    monkeypatch.setattr(run, "_WINDOWS", True)
    monkeypatch.setattr(run, "_POSIX", False)
    monkeypatch.setattr(run.subprocess, "Popen", started)
    return {"log": log, "refuse": refuse, "libraries": libraries, "flags": flags}


@pytest.fixture
def provider(tmp_path):
    made = Provider(tmp_path / "provider")
    yield made
    for start in made.starts:
        end(start.get("pid"))
        end(start.get("child"))


def _names(system):
    return [name for _, name, _ in system["log"]]


def _taskkill(monkeypatch, code):
    seen = []

    def ran(arguments, **kwargs):
        seen.append(list(arguments))
        if code == 0:
            end(int(arguments[-1]))
        return tree.children.Finished(code, b"", b"")
    monkeypatch.setattr(tree.children, "run_once", ran)  # taskkill is run through children (line K8 L1)
    return seen


def test_the_happy_order_with_the_arguments_windows_reads(tmp_path, provider, system):
    provider.behave(kind="sleep", seconds=30)
    ran = run.run_program(provider.command, tmp_path, b"{}", 0.5, **LIMITS)
    pid = provider.starts[0]["pid"]
    assert system["flags"] == [tree.CREATE_SUSPENDED]
    assert _names(system) == ["CreateJobObjectW", "SetInformationJobObject", "AssignProcessToJobObject",
                              "NtResumeProcess", "TerminateJobObject", "CloseHandle"]
    log = {name: (library, arguments) for library, name, arguments in system["log"]}
    assert log["CreateJobObjectW"] == ("kernel32", (None, None))
    library, (job, kind, info, length) = log["SetInformationJobObject"]
    assert library == "kernel32" and (job, kind) == (JOB, 9) and length == ctypes.sizeof(tree._ExtendedLimit) == 144
    assert info._obj.BasicLimitInformation.LimitFlags == 0x2000
    assert log["AssignProcessToJobObject"] == ("kernel32", (JOB, pid))
    assert log["NtResumeProcess"] == ("ntdll", (pid,))
    assert log["TerminateJobObject"] == ("kernel32", (JOB, 1)) and log["CloseHandle"] == ("kernel32", (JOB,))
    assert ran.ended == "tree" and gone(pid)


def test_the_restypes_and_argtypes_are_those_of_the_windows_headers(system):
    kernel = tree._calls()
    functions = {**system["libraries"]["kernel32"].functions, **system["libraries"]["ntdll"].functions}
    assert functions["CreateJobObjectW"].restype is wintypes.HANDLE  # a full handle, never an int
    assert functions["CreateJobObjectW"].argtypes == (ctypes.c_void_p, wintypes.LPCWSTR)
    assert functions["SetInformationJobObject"].argtypes == (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                             wintypes.DWORD)
    assert functions["AssignProcessToJobObject"].argtypes == (wintypes.HANDLE, wintypes.HANDLE)
    assert functions["TerminateJobObject"].argtypes == (wintypes.HANDLE, wintypes.UINT)
    assert functions["CloseHandle"].argtypes == (wintypes.HANDLE,)
    for name in ("SetInformationJobObject", "AssignProcessToJobObject", "TerminateJobObject", "CloseHandle"):
        assert functions[name].restype is wintypes.BOOL, name
    assert functions["NtResumeProcess"].restype is ctypes.c_long
    assert functions["NtResumeProcess"].argtypes == (wintypes.HANDLE,)
    assert isinstance(kernel, tree._Kernel)


def test_a_refused_assign_closes_the_job_and_resumes_the_process(tmp_path, provider, system):
    system["refuse"].add("AssignProcessToJobObject")
    provider.behave(answer=NOTHING)
    ran = run.run_program(provider.command, tmp_path, b"{}", 20.0, **LIMITS)
    pid = provider.starts[0]["pid"]
    assert _names(system)[2:] == ["AssignProcessToJobObject", "CloseHandle", "NtResumeProcess"]
    assert system["log"][3] == ("kernel32", "CloseHandle", (JOB,)) and system["log"][4] == ("ntdll", "NtResumeProcess",
                                                                                            (pid,))
    assert ran.end == run.ENDED and ran.exit_code == 0 and ran.ended == ""


def test_a_refused_resume_ends_the_process_and_says_not_executable(tmp_path, provider, system):
    system["refuse"].add("NtResumeProcess")
    provider.behave(kind="sleep", seconds=30)
    procs, popen = [], run.subprocess.Popen

    def kept(*args, **kwargs):
        procs.append(popen(*args, **kwargs))
        return procs[-1]
    run.subprocess.Popen = kept
    try:
        ran = run.run_program(provider.command, tmp_path, b"{}", 20.0, **LIMITS)
    finally:
        run.subprocess.Popen = popen
    assert ran.end == run.NOT_EXECUTABLE and ran.detail == tree.RESUME_REFUSED
    assert procs[0].poll() is not None and gone(procs[0].pid)
    assert _names(system)[-1] == "CloseHandle" and "TerminateJobObject" not in _names(system)


def test_a_job_made_for_a_program_the_system_did_not_start_is_closed(tmp_path, provider, system, monkeypatch):
    def refused(*args, **kwargs):
        raise PermissionError(13, "Access is denied")
    monkeypatch.setattr(run.subprocess, "Popen", refused)
    ran = run.run_program(provider.command, tmp_path, b"{}", 20.0, **LIMITS)
    assert ran.end == run.NOT_EXECUTABLE
    assert _names(system) == ["CreateJobObjectW", "SetInformationJobObject", "CloseHandle"]
    assert system["log"][-1] == ("kernel32", "CloseHandle", (JOB,))


@pytest.mark.parametrize("error", [OSError, AttributeError])
def test_calls_that_cannot_be_loaded_fall_back_to_taskkill(tmp_path, provider, system, monkeypatch, error):
    def unloadable(name, use_last_error=False):
        raise error("kernel32 cannot be loaded")
    monkeypatch.setattr(ctypes, "WinDLL", unloadable, raising=False)
    seen = _taskkill(monkeypatch, 0)
    provider.behave(kind="sleep", seconds=30)
    ran = run.run_program(provider.command, tmp_path, b"{}", 0.5, **LIMITS)
    assert system["flags"] == [0] and system["log"] == []
    assert len(seen) == 1 and ran.ended == "tree" and gone(provider.starts[0]["pid"])


# ---------- N1 of the review: the resume's status read as NTSTATUS, and the start inside the end's reach ----------

def test_an_informational_status_of_the_resume_is_a_success(tmp_path, provider, system, monkeypatch):
    monkeypatch.setitem(GIVES, "NtResumeProcess", (0x40000000 - 1, -1))  # a success status above 0 (NT_SUCCESS)
    provider.behave(answer=NOTHING)
    ran = run.run_program(provider.command, tmp_path, b"{}", 20.0, **LIMITS)
    assert ran.end == run.ENDED and ran.exit_code == 0


def test_an_error_while_joining_the_job_still_ends_the_process(tmp_path, provider, system, monkeypatch):
    provider.behave(kind="sleep", seconds=30)
    procs, popen = [], run.subprocess.Popen

    def kept(*args, **kwargs):
        procs.append(popen(*args, **kwargs))
        return procs[-1]
    monkeypatch.setattr(run.subprocess, "Popen", kept)
    monkeypatch.setitem(BROKEN, "NtResumeProcess", ctypes.ArgumentError("argument 1: wrong type"))
    system["refuse"].add("NtResumeProcess")
    with pytest.raises(ctypes.ArgumentError):
        run.run_program(provider.command, tmp_path, b"{}", 20.0, **LIMITS)
    assert procs[0].poll() is not None and gone(procs[0].pid)  # never left behind (on Windows: never left suspended)
    assert _names(system)[-2:] == ["TerminateJobObject", "CloseHandle"]
