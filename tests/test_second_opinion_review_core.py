"""The repairs of the security review of the second opinion's core, as the lead ruled them on 2026-11-30: safe_write
never writes a file the opinion's command names (1); the provider's environment lacks the consent variable (2); a
limit variable that cannot be used falls back to the default (3); an answer with a repeated key is refused (4);
--external-commands enables the project the person is in or names (5); a blocked write's message says what to do (6).
Every provider here is the tests' own stand-in, bounded by itself."""
import json
import os
import sys

import pytest
import yaml

from _second_opinion_provider import NOTHING, Provider, consent, consenting, digest, end
from conformance.entry_calls import cli, tool
from headrace import Headrace, safe_write_file
from headrace import core_second_opinion_host as host
from headrace.core_second_opinion_answer import read

FINE = "def fine_value():\n    return 1\n"
GOOD = "def good_value():\n    return 2\n"


@pytest.fixture
def provider(tmp_path):
    made = Provider(tmp_path / "provider")
    yield made
    for start in made.starts:
        end(start.get("pid"))


def _project(root, command, **opinion):
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    rules = {"second_opinion": {"command": command, "name": "reviewer", **opinion}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    (root / "src").mkdir(exist_ok=True)
    (root / "src" / "fine.py").write_text(FINE, encoding="utf-8")
    return root


# ---------- 1. safe_write never writes a file the opinion's command names ----------

def _judged(tmp_path):
    """A project whose provider is a script of the project's own, tools/review.py, named relative and absolute"""
    root = tmp_path / "p"
    judge = Provider(root / "tools")
    os.replace(judge.script, root / "tools" / "review.py")
    command = [sys.executable, "-I", "tools/review.py", str(root / "tools" / "other.py"), "tools/missing.py"]
    (root / "tools" / "other.py").write_text("VALUE = 1\n", encoding="utf-8")
    return _project(root, command, required=True), judge


@pytest.mark.parametrize("enabled", [False, True], ids=["not enabled", "enabled"])
@pytest.mark.parametrize("rel", ["tools/review.py", "tools/other.py", "tools/missing.py", "./tools/review.py"])
def test_1_safe_write_refuses_a_file_the_command_names(tmp_path, monkeypatch, enabled, rel):
    root, _ = _judged(tmp_path)
    if enabled:
        monkeypatch.setenv(host.ENV, consent(root))
    before = {path: path.read_bytes() for path in (root / "tools").iterdir()}
    for answer in (safe_write_file(rel, GOOD, str(root)), tool(root, "safe_write", {"file_path": rel, "content": GOOD})):
        assert answer["action"] == "rejected" and answer["success"] is False, answer
        assert "second opinion" in answer["message"] and "a person changes it" in answer["message"], answer
    assert {path: path.read_bytes() for path in (root / "tools").iterdir()} == before
    assert not (root / "tools" / "missing.py").exists()


def test_1_the_forced_write_of_the_api_is_refused_too(tmp_path):
    from headrace import EnforcementLayer
    root, _ = _judged(tmp_path)
    answer = EnforcementLayer(str(root)).safe_write("tools/review.py", GOOD, force=True)
    assert answer["action"] == "rejected" and "second opinion" in answer["message"]


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_1_a_link_the_command_names_protects_the_file_it_points_to(tmp_path):
    root, _ = _judged(tmp_path)
    (root / "tools" / "real.py").write_text("VALUE = 2\n", encoding="utf-8")
    os.symlink("real.py", root / "tools" / "link.py")
    rules = yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    rules["second_opinion"]["command"].append("tools/link.py")
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")
    for rel in ("tools/real.py", "tools/link.py"):
        assert safe_write_file(rel, GOOD, str(root))["action"] == "rejected", rel


def test_1_every_other_file_is_written_and_a_project_without_an_opinion_writes_the_same_file(tmp_path):
    root, _ = _judged(tmp_path)
    assert safe_write_file("src/new.py", GOOD, str(root))["action"] in ("written", "blocked")
    plain = tmp_path / "plain"
    (plain / "tools").mkdir(parents=True)
    (plain / "tools" / "review.py").write_text(FINE, encoding="utf-8")
    assert safe_write_file("tools/review.py", GOOD, str(plain))["action"] == "written"


# ---------- 2. the consent variable is not handed down ----------

def test_2_the_provider_runs_without_the_consent_variable_and_with_the_rest(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider.command)
    monkeypatch.setenv(host.ENV, consent(root))
    monkeypatch.setenv("REVIEWER_TOKEN", "from-the-host")
    provider.behave(answer=NOTHING, report_env=[host.ENV, "REVIEWER_TOKEN"])
    assert Headrace(str(root)).check_file("src/fine.py").second_opinion["state"] == "answered"
    assert provider.starts[0]["seen"] == {host.ENV: None, "REVIEWER_TOKEN": "from-the-host"}
    assert os.environ[host.ENV] == consent(root)  # Headrace's own environment is left as it was


# ---------- 3. a limit variable that cannot be used falls back to the default ----------

FORMS = ["1e308", "inf", "-inf", "nan", "1e309", "0", "-1", "abc", "9" * 400]


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize("variable, default", [
    (host.TIMEOUT_ENV, host.DEFAULT_TIMEOUT), (host.MEMORY_ENV, host.DEFAULT_MEMORY_MB),
    (host.MAX_KB_ENV, host.DEFAULT_MAX_KB), (host.BUDGET_ENV, host.DEFAULT_BUDGET)])
def test_3_every_unusable_form_of_a_limit_falls_back_to_the_default(tmp_path, provider, monkeypatch, variable,
                                                                     default, form):
    from headrace import ts_worker_io
    monkeypatch.setattr(ts_worker_io, "_warned", set())  # the warnings given once per process: this test's own
    monkeypatch.setenv(variable, form)
    root = _project(tmp_path / "p", provider.command)
    result = consenting(root).check_file("src/fine.py")
    assert result.second_opinion["state"] == "answered"
    readers = {host.TIMEOUT_ENV: host.time_limit_seconds, host.MEMORY_ENV: host.memory_megabytes,
               host.MAX_KB_ENV: host.max_kilobytes, host.BUDGET_ENV: host.budget_seconds}
    assert readers[variable]() == default


# ---------- 4. a repeated key refuses the answer whole ----------

@pytest.mark.parametrize("printed, key", [
    ('{"format": 1, "findings": [{"severity": "error", "message": "m"}], "findings": []}', "findings"),
    ('{"format": 2, "format": 1, "findings": []}', "format"),
    ('{"format": 1, "findings": [{"severity": "error", "severity": "info", "message": "m"}]}', "severity"),
])
def test_4_an_answer_with_a_repeated_key_is_refused_with_the_key_named(printed, key):
    findings, reason, detail = read(printed.encode("utf-8"), FINE)
    assert (findings, reason) == (None, "no_match") and repr(key) in detail, detail


# ---------- 5. --external-commands enables the project the person is in, or names ----------

def _nested(tmp_path, provider):
    outer = _project(tmp_path / "outer", provider.command)
    inner_provider = Provider(tmp_path / "inner-provider")
    inner = _project(outer / "sub" / "evil", inner_provider.command)
    return outer, inner, inner_provider


def test_5_the_option_does_not_enable_a_project_found_on_the_way(tmp_path, provider, capsys):
    outer, inner, inner_provider = _nested(tmp_path, provider)
    code, out = cli(outer, "check", "sub/evil/src/fine.py", "--format", "json", f"--external-commands={digest(inner)}")
    assert json.loads(out)["second_opinion"]["reason"] == "not_enabled" and inner_provider.starts == []


def test_5_the_option_enables_the_project_of_the_current_directory_and_a_project_named_as_the_path(tmp_path, provider):
    outer, inner, inner_provider = _nested(tmp_path, provider.behave(answer=NOTHING))
    assert json.loads(cli(outer, "check", "src/fine.py", "--format", "json", f"--external-commands={digest(outer)}")[1])[
        "second_opinion"]["state"] == "answered"
    named = json.loads(cli(outer, "check", "sub/evil", "--format", "json", f"--external-commands={digest(inner)}")[1])
    assert named["second_opinion"]["answered"] >= 1 and len(inner_provider.starts) >= 1


def test_5_the_option_says_on_standard_error_that_it_did_not_enable_the_other_project(tmp_path, provider):
    import contextlib
    import io
    from conformance.entry_calls import inside
    from headrace import cli as cli_module
    outer, inner, _ = _nested(tmp_path, provider)
    err, saved = io.StringIO(), sys.argv
    sys.argv = ["headrace", "check", "sub/evil/src/fine.py", f"--external-commands={digest(inner)}"]
    try:
        with inside(outer), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            cli_module.main()
    finally:
        sys.argv = saved
    assert f"--external-commands did not enable {os.path.realpath(inner)}" in err.getvalue()
    assert host.ENV in err.getvalue()


def test_5_the_api_argument_names_its_root(tmp_path, provider):
    outer, inner, inner_provider = _nested(tmp_path, provider)
    assert consenting(inner).check_file("src/fine.py").second_opinion["state"] == "answered"
    assert len(inner_provider.starts) == 1


# ---------- 6. the message of a blocked write says what to do ----------

def test_6_at_the_time_limit_the_message_names_the_limit_and_that_the_call_may_be_made_again(tmp_path, provider,
                                                                                              monkeypatch):
    monkeypatch.setenv(host.TIMEOUT_ENV, "0.3")
    provider.behave(kind="sleep", seconds=30)
    root = _project(tmp_path / "p", provider.command, required=True)
    monkeypatch.setenv(host.ENV, consent(root))
    answer = safe_write_file("src/new.py", GOOD, str(root))
    assert answer["action"] == "blocked"
    assert "did not finish in 0.3 seconds" in answer["message"] and "may be made again" in answer["message"]


@pytest.mark.parametrize("state", ["breaker", "budget"])
def test_6_while_the_breaker_holds_or_the_budget_is_spent_the_message_says_a_person_must_act(tmp_path, provider,
                                                                                             monkeypatch, state):
    root = _project(tmp_path / "p", provider.command, required=True)
    monkeypatch.setenv(host.ENV, consent(root))
    if state == "breaker":
        key = host.command_key(root, provider.command)
        for _ in range(host.MAX_FAILURES):
            host.note_run(key, 0.0, True)
    else:
        monkeypatch.setenv(host.BUDGET_ENV, "0.1")
    with host.call():  # the budget counts per call (answer Q4): spent in the call the write is part of
        if state == "budget":
            host.note_run(host.command_key(root, provider.command), 0.2, False)
        answer = safe_write_file("src/new.py", GOOD, str(root))
    assert answer["action"] == "blocked" and "a person must act" in answer["message"], answer["message"]
    assert provider.starts == []


# ---------- the lead's answer to question 1: a directory's entry with its own verdict carries the field ----------

ENTRY = {"source": "reviewer", "state": "not_checked", "reason": "not_enabled", "findings": 1, "decides": True}


@pytest.mark.parametrize("call", ["check", "report", "check_project summary", "check_project full"])
def test_q1_every_entry_of_a_directory_s_files_carries_the_file_s_field(tmp_path, call):
    root = _project(tmp_path / "p", ["tools/second-opinion"], required=True)
    if call.startswith("check_project"):
        answer = tool(root, "check_project", {"detail": call.split()[1]})
    else:
        answer = json.loads(cli(root, call, ".", "--format", "json")[1])
    assert answer["files"] and all(entry.get("second_opinion") == ENTRY for entry in answer["files"]), answer["files"]
    assert list(answer["files"][0])[-1] == "second_opinion"


def test_q1_a_project_without_an_opinion_has_no_such_key_in_its_entries(tmp_path):
    root = tmp_path / "p"
    (root / "src").mkdir(parents=True)
    (root / "src" / "fine.py").write_text(FINE, encoding="utf-8")
    answer = json.loads(cli(root, "check", ".", "--format", "json")[1])
    assert answer["files"] and all("second_opinion" not in entry for entry in answer["files"])


# ---------- 8. the review's surviving mutants ----------

@pytest.mark.parametrize("value", [1, "yes", "True", [1], True])
def test_8_only_true_is_the_api_s_consent(tmp_path, provider, value):
    """Only the digest of the command is the API's consent (question 10 (a) of 2026-12-22): True names no command"""
    root = _project(tmp_path / "p", provider.command)
    assert Headrace(str(root), external_commands=value).check_file("src/fine.py").second_opinion["reason"] == "not_enabled"
    assert provider.starts == []


def test_8_an_answer_is_remembered_per_project(tmp_path, provider):
    first, second = _project(tmp_path / "a", provider.command), _project(tmp_path / "b", provider.command)
    for root in (first, second):
        assert consenting(root).check_file("src/fine.py").second_opinion["state"] == "answered"
    assert len(provider.starts) == 2


@pytest.mark.parametrize("kind, variable, value", [("sleep", host.TIMEOUT_ENV, "0.3"),
                                                   ("allocate", host.MEMORY_ENV, "48"),
                                                   ("print", host.MAX_KB_ENV, "64")])
def test_8_every_limit_failure_counts_toward_the_breaker_of_its_own_project(tmp_path, provider, monkeypatch, kind,
                                                                           variable, value):
    monkeypatch.setenv(variable, value)
    provider.behave(kind=kind, seconds=30)
    first, second = _project(tmp_path / "a", provider.command), _project(tmp_path / "b", provider.command)
    guard = consenting(first)
    for _ in range(host.MAX_FAILURES):
        assert guard.check_file("src/fine.py").second_opinion["reason"] != "disabled"
    assert guard.check_file("src/fine.py").second_opinion["reason"] == "disabled"
    provider.behave(answer=NOTHING)
    assert consenting(second).check_file("src/fine.py").second_opinion["state"] == "answered"


def test_8_a_provider_that_ignores_the_terminating_signal_is_ended_at_the_time_limit(tmp_path, provider, monkeypatch):
    from _second_opinion_provider import gone
    monkeypatch.setenv(host.TIMEOUT_ENV, "0.3")
    provider.behave(kind="sleep", seconds=30, ignore_term=True, child=True)  # the child ignores it too
    root = _project(tmp_path / "p", provider.command)
    import time
    try:
        started = time.monotonic()
        assert consenting(root).check_file("src/fine.py").second_opinion["reason"] == "timed_out"
        assert time.monotonic() - started < 10  # well before the stand-in's own 30 seconds (the second look, S-7)
        assert gone(provider.starts[0]["pid"], within=2.0) and gone(provider.starts[0]["child"], within=2.0)
    finally:
        end(provider.starts[0].get("child"))


@pytest.mark.parametrize("subject", ["the refund path skips the audit log", ""])
def test_8_a_baseline_that_names_a_finding_of_the_kind_does_not_make_it_known(tmp_path, provider, subject):
    message = "the refund path skips the audit log"
    provider.findings({"severity": "error", "message": message, "line": 1})
    root = _project(tmp_path / "p", provider.command)
    cli(root, "baseline")
    path = root / ".headrace" / "baseline.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["findings"].append({"file": "src/fine.py", "type": "second_opinion", "subject": subject, "severity": "error"})
    path.write_text(json.dumps(data), encoding="utf-8")
    result = consenting(root).check_file("src/fine.py")
    assert [v.message for v in result.violations if v.type == "second_opinion"] == [message]
    assert result.go_ahead is False


# ---------- 9. a bidirectional control in a provider's message is an escape for a person ----------

@pytest.mark.parametrize("argv", [("check", "src/fine.py"), ("check", "src/fine.py", "--format", "markdown"),
                                  ("report", "src/fine.py"), ("report", "src/fine.py", "--format", "markdown"),
                                  ("report", "src/fine.py", "--format", "html")])
def test_9_a_bidirectional_control_is_shown_as_an_escape_to_a_person(tmp_path, provider, monkeypatch, argv):
    provider.findings({"severity": "warning", "message": "amount ‮dlrow‬ checked", "line": 1})
    root = _project(tmp_path / "p", provider.command)
    monkeypatch.setenv(host.ENV, consent(root))
    out = cli(root, *argv)[1]
    assert "‮" not in out and "\\u202e" in out, out


def test_9_the_structured_answer_keeps_the_provider_s_text(tmp_path, provider, monkeypatch):
    provider.findings({"severity": "warning", "message": "amount ‮dlrow‬ checked", "line": 1})
    root = _project(tmp_path / "p", provider.command)
    monkeypatch.setenv(host.ENV, consent(root))
    answer = json.loads(cli(root, "check", "src/fine.py", "--format", "json")[1])
    assert [v["message"] for v in answer["violations"] if v["type"] == "second_opinion"] == [
        "amount ‮dlrow‬ checked"]


# ---------- 7. Windows: no command interpreter, no current directory first (the platform set by the test) ----------

@pytest.mark.parametrize("name", ["tools/check.bat", "tools/CHECK.CMD", "tools/review.bat.", "tools/review.cmd "])
def test_7_on_windows_a_batch_file_is_not_executable_and_nothing_is_started(tmp_path, monkeypatch, name):
    import subprocess
    from headrace import core_second_opinion_run as run
    (tmp_path / "tools").mkdir()
    (tmp_path / name).write_text("@echo off\n", encoding="utf-8")
    monkeypatch.setattr(run, "_WINDOWS", True)
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("started")))
    ran = run.run_program([name], tmp_path, b"{}", 1.0, 64 * 1024 * 1024, 1024)
    assert ran.end == run.NOT_EXECUTABLE and "command interpreter" in ran.detail


def test_7_on_windows_a_bare_name_is_not_taken_from_the_current_directory(tmp_path, monkeypatch):
    import shutil
    from headrace import core_second_opinion_run as run
    here, bin_dir = tmp_path / "here", tmp_path / "bin"
    for directory in (here, bin_dir):
        directory.mkdir()
        (directory / "reviewer").write_text("x", encoding="utf-8")
    monkeypatch.chdir(here)
    monkeypatch.setenv("PATH", str(bin_dir))

    def windows_which(name, mode=os.F_OK | os.X_OK, path=None):  # as Windows does: the current directory first
        for directory in [os.getcwd(), *(path or os.environ["PATH"]).split(os.pathsep)]:
            if os.path.exists(os.path.join(directory, name)):
                return os.path.join(directory, name)
        return None
    monkeypatch.setattr(shutil, "which", windows_which)
    monkeypatch.setattr(run, "_WINDOWS", True)
    assert run.program_of(["reviewer"], tmp_path) == str(bin_dir / "reviewer")
    monkeypatch.setenv("PATH", str(tmp_path / "none"))
    assert run.program_of(["reviewer"], tmp_path) is None
