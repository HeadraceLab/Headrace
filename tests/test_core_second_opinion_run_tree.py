"""The designer's Part 3 of reply 12 (2026-12-01): at a limit of the second opinion the whole process tree of the
program ends, on Windows too, and the result's JSON says how (second_opinion.ended: tree, or child where only the
direct process could be ended; the lead's ruling of 22:00, on every platform).

Windows cannot be run here: its branch is tested by standing in for the platform and for the Windows calls (a
recorder with the calls' own names), as the earlier Windows tests of the second opinion do. The stand-in provider is
the suite's (_second_opinion_provider): it sleeps at most 30 seconds, its child too, and every process a test starts
is ended by its own id at the test's end."""
import ctypes
import os
import subprocess
import sys

import pytest
import yaml

from _second_opinion_provider import NOTHING, Provider, consenting, digest, end, gone, without_ran
from headrace import core_second_opinion_host as host
from headrace import core_second_opinion_run as run

FINE = "def fine_value():\n    return 1\n"
LIMITS = dict(memory_bytes=512 * 1024 * 1024, max_output=256 * 1024)
POSIX_ONLY = pytest.mark.skipif(os.name != "posix", reason="the process group of POSIX")


@pytest.fixture
def provider(tmp_path):
    made = Provider(tmp_path / "provider")
    yield made
    for start in made.starts:  # nothing left behind, on failure too: each by its own process id
        end(start.get("pid"))
        end(start.get("child"))


def _project(root, provider):
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    rules = {"second_opinion": {"command": provider.command, "name": "reviewer"}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "src" / "fine.py").write_text(FINE, encoding="utf-8")
    return root


class WindowsCalls:
    """The Windows calls a run makes (the methods of core_second_opinion_run_tree's wrapper), recorded in order under
    the Windows functions' own names; refuse names the calls that fail. A job's TerminateJobObject ends the processes
    assigned to it (here: by their ids, as the system would)"""

    def __init__(self, *refuse):
        self.calls, self.refuse, self.members = [], set(refuse), []

    def create_job(self):
        self.calls.append(("CreateJobObjectW",))
        return 0 if "CreateJobObjectW" in self.refuse else 4711

    def set_limit(self, job, flags):
        self.calls.append(("SetInformationJobObject", job, flags))
        return "SetInformationJobObject" not in self.refuse

    def assign(self, job, handle):
        self.calls.append(("AssignProcessToJobObject", job, handle))
        if "AssignProcessToJobObject" in self.refuse:
            return False
        self.members.append(handle)
        return True

    def resume(self, handle):
        self.calls.append(("NtResumeProcess", handle))
        return 0xC0000022 - (1 << 32) if "NtResumeProcess" in self.refuse else 0  # NTSTATUS, signed as c_long reads it

    def terminate(self, job, code):
        self.calls.append(("TerminateJobObject", job, code))
        if "TerminateJobObject" in self.refuse:
            return False
        for pid in self.members:
            end(pid)
        return True

    def close(self, job):
        self.calls.append(("CloseHandle", job))
        return True

    def names(self):
        return [call[0] for call in self.calls]


@pytest.fixture
def windows(monkeypatch):
    """The platform stood in for: Windows, the calls recorded, Popen given its creation flags (which POSIX refuses)
    and the process handle read as the process id"""
    from headrace import core_second_opinion_run_tree as tree
    calls, popen, flags = WindowsCalls(), subprocess.Popen, []

    def started(*args, creationflags=0, **kwargs):
        flags.append(creationflags)
        return popen(*args, **kwargs)
    monkeypatch.setattr(run, "_WINDOWS", True)
    monkeypatch.setattr(run, "_POSIX", False)
    monkeypatch.setattr(run.subprocess, "Popen", started)
    monkeypatch.setattr(tree, "_api", calls)
    monkeypatch.setattr(tree, "handle_of", lambda proc: proc.pid)
    calls.flags = flags
    return calls


def _taskkill(monkeypatch, code):
    """taskkill stood in for: its arguments recorded; exit code 0 ends the process it names"""
    from headrace import core_second_opinion_run_tree as tree
    seen = []

    def ran(arguments, **kwargs):
        seen.append(list(arguments))
        if code == 0:
            end(int(arguments[-1]))
        return tree.children.Finished(code, b"", b"")
    monkeypatch.setattr(tree.children, "run_once", ran)  # taskkill is run through children (line K8 L1)
    return seen


def _sleeping(provider, tmp_path, child=False):
    provider.behave(kind="sleep", seconds=30, child=child)
    return run.run_program(provider.command, tmp_path, b"{}", 0.5, **LIMITS)


# ---------- R1, R2: the job, and its end at the limit ----------

def test_r1_the_program_is_created_suspended_inside_a_job_that_ends_on_close_then_resumed(tmp_path, provider, windows):
    from headrace import core_second_opinion_run_tree as tree
    ran = _sleeping(provider, tmp_path)
    pid = provider.starts[0]["pid"]
    assert windows.flags == [tree.CREATE_SUSPENDED] and tree.CREATE_SUSPENDED == 0x4
    assert windows.calls[:4] == [("CreateJobObjectW",), ("SetInformationJobObject", 4711, 0x2000),
                                 ("AssignProcessToJobObject", 4711, pid), ("NtResumeProcess", pid)]
    assert tree.KILL_ON_JOB_CLOSE == 0x2000 and ran.end == run.TIMED_OUT


def test_r2_at_the_limit_the_job_is_terminated_and_the_tree_is_said_ended(tmp_path, provider, windows):
    ran = _sleeping(provider, tmp_path)
    assert windows.calls[4:] == [("TerminateJobObject", 4711, 1), ("CloseHandle", 4711)]  # the job's own handle
    assert ran.end == run.TIMED_OUT and ran.ended == "tree"
    assert gone(provider.starts[0]["pid"])


# ---------- R3: the fallback, taskkill /T /F, its result read ----------

@pytest.mark.parametrize("refused", ["CreateJobObjectW", "SetInformationJobObject", "AssignProcessToJobObject"])
def test_r3_without_a_job_the_tree_is_ended_by_taskkill(tmp_path, provider, windows, monkeypatch, refused):
    from headrace import core_second_opinion_run_tree as tree
    windows.refuse.add(refused)
    seen = _taskkill(monkeypatch, 0)
    ran = _sleeping(provider, tmp_path)
    pid = provider.starts[0]["pid"]
    assert seen == [[tree.taskkill_program(), "/T", "/F", "/PID", str(pid)]]
    assert ran.end == run.TIMED_OUT and ran.ended == "tree" and gone(pid)
    assert "TerminateJobObject" not in windows.names()
    if refused == "AssignProcessToJobObject":  # created suspended: resumed all the same, and the job closed
        assert windows.names()[3:] == ["CloseHandle", "NtResumeProcess"]
    else:
        assert windows.flags == [0] and "NtResumeProcess" not in windows.names()
    assert windows.names().count("CloseHandle") == (refused != "CreateJobObjectW")


def test_r3_a_failed_taskkill_leaves_the_direct_process_alone_to_be_ended(tmp_path, provider, windows, monkeypatch):
    windows.refuse.add("CreateJobObjectW")
    _taskkill(monkeypatch, 128)
    ran = _sleeping(provider, tmp_path)
    assert ran.end == run.TIMED_OUT and ran.ended == "child" and gone(provider.starts[0]["pid"])


def test_r3_a_refused_termination_of_the_job_falls_back_to_taskkill(tmp_path, provider, windows, monkeypatch):
    windows.refuse.add("TerminateJobObject")
    seen = _taskkill(monkeypatch, 0)
    ran = _sleeping(provider, tmp_path)
    assert len(seen) == 1 and ran.ended == "tree" and gone(provider.starts[0]["pid"])


# ---------- R4: never left suspended ----------

def test_r4_a_process_that_cannot_be_resumed_is_killed_and_not_executable(tmp_path, provider, windows):
    windows.refuse.add("NtResumeProcess")
    provider.behave(kind="sleep", seconds=30)
    popen, procs = run.subprocess.Popen, []

    def kept(*args, **kwargs):
        procs.append(popen(*args, **kwargs))
        return procs[-1]
    run.subprocess.Popen = kept
    try:
        ran = run.run_program(provider.command, tmp_path, b"{}", 5.0, **LIMITS)
    finally:
        run.subprocess.Popen = popen
    assert ran.end == run.NOT_EXECUTABLE and "suspended" in ran.detail
    assert procs and procs[0].poll() is not None and gone(procs[0].pid)
    assert windows.names()[-1] == "CloseHandle"


# ---------- R5: a program that ends by itself ----------

def test_r5_a_program_that_answers_leaves_what_it_started_and_says_no_end(tmp_path, provider, windows):
    provider.behave(answer=NOTHING)
    ran = run.run_program(provider.command, tmp_path, b"{}", 20.0, **LIMITS)
    assert ran.end == run.ENDED and ran.exit_code == 0 and ran.ended == ""
    assert windows.names()[4:] == ["SetInformationJobObject", "CloseHandle"]
    assert windows.calls[4] == ("SetInformationJobObject", 4711, 0)  # kill on close cleared before the close


# ---------- R6, R7: the program of the fallback, the layout of the limit ----------

def test_r6_taskkill_is_the_system_s_by_its_absolute_path(monkeypatch, tmp_path):
    from headrace import core_second_opinion_run_tree as tree
    monkeypatch.setenv("SystemRoot", str(tmp_path / "Windows"))
    monkeypatch.chdir(tmp_path)
    assert tree.taskkill_program() == os.path.join(str(tmp_path / "Windows"), "System32", "taskkill.exe")
    monkeypatch.delenv("SystemRoot")
    assert tree.taskkill_program() == os.path.join("C:\\Windows", "System32", "taskkill.exe")


@pytest.mark.skipif(ctypes.sizeof(ctypes.c_void_p) != 8, reason="the layout of 64-bit Windows")
def test_r7_the_extended_limit_information_has_the_layout_of_64_bit_windows():
    from headrace import core_second_opinion_run_tree as tree
    info = tree.limit_information(tree.KILL_ON_JOB_CLOSE)
    assert ctypes.sizeof(info) == 144
    assert type(info).BasicLimitInformation.offset == 0
    assert type(info.BasicLimitInformation).LimitFlags.offset == 16
    assert info.BasicLimitInformation.LimitFlags == 0x2000 and tree.EXTENDED_LIMIT_INFORMATION == 9


# ---------- R8: POSIX, held ----------

@POSIX_ONLY
def test_r8_on_posix_the_provider_and_its_child_end_at_the_limit_and_the_tree_is_said_ended(tmp_path, provider):
    ran = _sleeping(provider, tmp_path, child=True)
    started = provider.starts[0]
    assert ran.end == run.TIMED_OUT and ran.ended == "tree"
    assert gone(started["pid"]) and gone(started["child"])


@POSIX_ONLY
def test_r8_on_posix_a_group_that_cannot_be_ended_leaves_the_child_said(tmp_path, provider, monkeypatch):
    def refused(pid, sig):
        raise PermissionError(1, "Operation not permitted")
    monkeypatch.setattr(run.os, "killpg", refused)
    ran = _sleeping(provider, tmp_path)
    assert ran.end == run.TIMED_OUT and ran.ended == "child" and gone(provider.starts[0]["pid"])


@POSIX_ONLY
def test_r8_on_posix_no_creation_flags_are_given(tmp_path, provider, monkeypatch):
    popen, seen = subprocess.Popen, []

    def started(*args, **kwargs):
        seen.append(dict(kwargs))
        return popen(*args, **kwargs)
    monkeypatch.setattr(run.subprocess, "Popen", started)
    provider.behave(answer=NOTHING)
    assert run.run_program(provider.command, tmp_path, b"{}", 20.0, **LIMITS).ended == ""
    assert "creationflags" not in seen[0] and seen[0]["start_new_session"] is True


# ---------- R9: the result's field, and the text unchanged ----------

def test_r9_the_field_says_how_the_program_was_ended_at_the_limit(tmp_path, provider, monkeypatch):
    monkeypatch.setenv(host.TIMEOUT_ENV, "0.5")
    provider.behave(kind="sleep", seconds=30)
    result = consenting(_project(tmp_path / "p", provider)).check_file("src/fine.py")
    assert without_ran(result.second_opinion) == {"source": "reviewer", "state": "not_checked", "reason": "timed_out",
                                     "ended": "tree", "findings": 0, "decides": False}
    assert result.skipped_checks[-1] == "second opinion of 'reviewer' (the command did not finish in 0.5 seconds)"


def test_r9_the_field_says_tree_on_windows_through_the_job(tmp_path, provider, monkeypatch, windows):
    monkeypatch.setenv(host.TIMEOUT_ENV, "0.5")
    provider.behave(kind="sleep", seconds=30)
    result = consenting(_project(tmp_path / "p", provider)).check_file("src/fine.py")
    assert result.second_opinion["ended"] == "tree" and "TerminateJobObject" in windows.names()


def test_r9_an_answer_and_a_failure_that_is_no_limit_carry_no_ended(tmp_path, provider):
    provider.behave(answer=NOTHING)
    root = _project(tmp_path / "p", provider)
    assert "ended" not in consenting(root).check_file("src/fine.py").second_opinion
    provider.behave(answer=NOTHING, exit=3)  # another project: the answer above is remembered for its own
    field = consenting(_project(tmp_path / "q", provider)).check_file("src/fine.py").second_opinion
    assert field["reason"] == "failed" and "ended" not in field


def test_r9_the_text_output_of_a_timeout_names_no_end(tmp_path, provider, monkeypatch, capsys):
    from headrace import cli as cli_module
    monkeypatch.setenv(host.TIMEOUT_ENV, "0.5")
    provider.behave(kind="sleep", seconds=30)
    root = _project(tmp_path / "p", provider)
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "src/fine.py", f"--external-commands={digest(root)}"])
    cli_module.main()
    out = capsys.readouterr().out
    assert "Skipped: second opinion of 'reviewer' (the command did not finish in 0.5 seconds)" in out
    assert "tree" not in out and "ended" not in out


# ---------- R10: the documents name the key ----------

def test_r10_the_documents_name_the_key_ended_of_the_field():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    for name in ("CONFIG.md", "docs/API.md"):
        text = " ".join((root / name).read_text(encoding="utf-8").split())
        assert '`{"source", "state", "findings", "decides"}`, with `reason` when the opinion was not given and `ended` ' \
               "when Headrace ended the program at a limit" in text, name


# ---------- L3 of the review: the limits Windows applies, one list ----------

def test_l3_on_windows_the_memory_of_the_program_is_not_read(tmp_path, provider, windows, monkeypatch):
    from headrace import ts_worker_io
    asked = []
    monkeypatch.setattr(ts_worker_io, "resident_bytes", lambda pid: asked.append(pid))
    ran = _sleeping(provider, tmp_path)
    assert ran.end == run.TIMED_OUT and asked == [] and "memory limit" not in run.WINDOWS_LIMITS
