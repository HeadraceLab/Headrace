"""The limits of a second opinion (design 2.3; 2.4 rows 6, 9 and 10; the designer's addition A1): the time, the
memory watch, the caps on the text sent and on the output read, the kill of the process and of the processes it
started, the breaker, and the total budget of a call; all the host's, by environment variables.

The safety of the machine: every stand-in that must hit a limit is bounded by itself (_second_opinion_provider: the
sleeper 30 seconds, the allocator 256 MB, the printer 8 MB), the limits of the tests are set low by the variables, and
the 300 seconds of the breaker are an injected clock's. After each test that reaches a limit no process of it is
alive."""
import sys

import pytest
import yaml

from _second_opinion_provider import NOTHING, Provider, consent, consenting, end, gone
from _timing import fastest_and_result
from headrace import core_second_opinion_host as host

FINE = "def fine_value():\n    return 1\n"
NOTE = "second opinion of 'reviewer' ({})"
REQUIRED = "the second opinion of 'reviewer' is required and was not given: {}"


@pytest.fixture
def provider(tmp_path):
    made = Provider(tmp_path / "provider")
    yield made
    for start in made.starts:  # a failed limit leaves nothing behind: each by its own process id
        end(start.get("pid"))
        end(start.get("child"))


def _project(root, provider, sources=None, **opinion):
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    rules = {"second_opinion": {"command": provider.command, "name": "reviewer", **opinion}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    for rel, text in {"src/fine.py": FINE, **(sources or {})}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _guard(root):
    return consenting(root)


def _outcome(result):
    notes = [note for note in result.skipped_checks if note.startswith("second opinion of")]
    required = [v.message for v in result.violations if v.type == "second_opinion"]
    return result.second_opinion["state"], result.second_opinion.get("reason"), notes, required


# ---------- the defaults, and the host's variables ----------

def test_the_defaults_are_those_of_the_design():
    assert (host.time_limit_seconds(), host.memory_megabytes(), host.max_kilobytes(), host.budget_seconds()) == (
        10.0, 512, 256, 600.0)
    assert (host.MAX_FAILURES, host.RETRY_SECONDS, host.REMEMBER_SECONDS) == (3, 300.0, 300.0)
    assert host.LIMIT_VARIABLES == ("HEADRACE_SECOND_OPINION_TIMEOUT", "HEADRACE_SECOND_OPINION_MEMORY_MB",
                                    "HEADRACE_SECOND_OPINION_MAX_KB", "HEADRACE_SECOND_OPINION_BUDGET")


def test_each_variable_sets_its_limit(monkeypatch):
    for name, value in zip(host.LIMIT_VARIABLES, ("2.5", "64", "8", "30")):
        monkeypatch.setenv(name, value)
    assert (host.time_limit_seconds(), host.memory_megabytes(), host.max_kilobytes(), host.budget_seconds()) == (
        2.5, 64.0, 8.0, 30.0)
    assert host.max_bytes() == 8 * 1024


@pytest.mark.parametrize("value", ["0", "-3", "ten", "nan", "inf", ""])
def test_an_invalid_value_is_dropped_for_the_default_with_one_warning(value, monkeypatch, caplog):
    monkeypatch.setenv(host.TIMEOUT_ENV, value)
    with caplog.at_level("WARNING", logger="headrace"):
        assert [host.time_limit_seconds() for _ in range(3)] == [10.0, 10.0, 10.0]
    warned = [record.getMessage() for record in caplog.records if host.TIMEOUT_ENV in record.getMessage()]
    assert len(warned) == (0 if value == "" else 1)
    assert not warned or "should be a positive number; using the default 10" in warned[0]


def test_no_key_of_the_rules_raises_a_limit(tmp_path, provider, monkeypatch):
    """R6: the limits are the host's alone; a key of the section that names one is unknown and changes nothing"""
    from headrace.config_keys import children
    assert children("second_opinion") == ("command", "required", "name", "files", "protect")  # protect: Q5
    monkeypatch.setenv(host.TIMEOUT_ENV, "0.5")
    provider.behave(kind="sleep", seconds=30)
    root = _project(tmp_path / "p", provider, timeout=60, time_limit=60, budget=6000)
    assert _outcome(_guard(root).check_file("src/fine.py"))[1] == "timed_out"


# ---------- row 6: over a limit, and killed ----------

def test_a_provider_that_sleeps_is_ended_at_the_time_limit(tmp_path, provider, monkeypatch):
    monkeypatch.setenv(host.TIMEOUT_ENV, "0.5")
    provider.behave(kind="sleep", seconds=30)
    root = _project(tmp_path / "p", provider, required=True)
    seconds, result = fastest_and_result(_guard(root).check_file, "src/fine.py", runs=1)
    sentence = "the command did not finish in 0.5 seconds"
    assert _outcome(result) == ("not_checked", "timed_out", [NOTE.format(sentence)], [REQUIRED.format(sentence)])
    assert seconds < 15 and gone(provider.starts[0]["pid"])
    assert not result.go_ahead


def test_the_default_time_limit_is_named_in_whole_seconds(tmp_path, provider):
    from headrace.core_second_opinion_reasons import REASONS, TIMED_OUT
    assert REASONS[TIMED_OUT].format(seconds=host.DEFAULT_TIMEOUT) == "the command did not finish in 10 seconds"


def test_the_processes_the_provider_started_are_ended_with_it(tmp_path, provider, monkeypatch):
    monkeypatch.setenv(host.TIMEOUT_ENV, "1")
    provider.behave(kind="sleep", seconds=30, child=True)
    root = _project(tmp_path / "p", provider)
    assert _outcome(_guard(root).check_file("src/fine.py"))[1] == "timed_out"
    started = provider.starts[0]
    assert gone(started["pid"]) and gone(started["child"])


@pytest.mark.skipif(not sys.platform.startswith(("linux", "darwin")),
                    reason="the memory watch needs the resident memory of a process, which Linux and macOS give")
def test_a_provider_that_allocates_is_ended_at_the_memory_limit(tmp_path, provider, monkeypatch):
    monkeypatch.setenv(host.MEMORY_ENV, "48")  # the allocator stops by itself at 256 MB
    monkeypatch.setenv(host.TIMEOUT_ENV, "20")
    provider.behave(kind="allocate", seconds=5)
    root = _project(tmp_path / "p", provider, required=True)
    result = _guard(root).check_file("src/fine.py")
    sentence = "the command used more than 48 MB"
    assert _outcome(result) == ("not_checked", "over_memory", [NOTE.format(sentence)], [REQUIRED.format(sentence)])
    assert gone(provider.starts[0]["pid"])


def test_a_provider_that_prints_without_end_is_ended_at_the_output_cap(tmp_path, provider, monkeypatch):
    monkeypatch.setenv(host.MAX_KB_ENV, "16")  # the printer stops by itself after 8 MB
    provider.behave(kind="print")
    root = _project(tmp_path / "p", provider, required=True)
    result = _guard(root).check_file("src/fine.py")
    sentence = "the command printed more than 16 KB"
    assert _outcome(result) == ("not_checked", "too_much_output", [NOTE.format(sentence)],
                                [REQUIRED.format(sentence)])
    assert gone(provider.starts[0]["pid"])


def test_an_answer_just_within_the_output_cap_is_read_and_one_byte_more_is_not(tmp_path, monkeypatch):
    from headrace.core_second_opinion_run import ENDED, TOO_MUCH_OUTPUT, run_program
    limits = dict(timeout=20.0, memory_bytes=512 * 1024 * 1024)
    command = [sys.executable, "-I", "-c", "import sys; sys.stdout.write('x' * int(sys.argv[1]))"]
    within = run_program(command + ["4096"], tmp_path, b"", max_output=4096, **limits)
    over = run_program(command + ["4097"], tmp_path, b"", max_output=4096, **limits)
    assert (within.end, len(within.output)) == (ENDED, 4096) and over.end == TOO_MUCH_OUTPUT


def test_the_advice_of_a_limit_says_that_the_check_may_be_made_again(tmp_path, provider, monkeypatch):
    monkeypatch.setenv(host.TIMEOUT_ENV, "0.5")
    provider.behave(kind="sleep", seconds=30)
    result = _guard(_project(tmp_path / "p", provider, required=True)).check_file("src/fine.py")
    advice = next(v.suggestion for v in result.violations if v.type == "second_opinion")
    assert "the check may be made again" in advice and host.TIMEOUT_ENV in advice
    assert "second_opinion.required: false" in advice


# ---------- row 9: the file's text is larger than the cap ----------

def test_a_file_larger_than_the_cap_is_not_sent_and_no_process_is_started(tmp_path, provider, monkeypatch):
    monkeypatch.setenv(host.MAX_KB_ENV, "1")
    big = "VALUE = 1  # " + "x" * 1100 + "\n"
    root = _project(tmp_path / "p", provider, {"src/big.py": big}, required=True)
    result = _guard(root).check_file("src/big.py")
    sentence = "the file is larger than 1 KB"
    assert _outcome(result) == ("not_checked", "too_large", [NOTE.format(sentence)], [REQUIRED.format(sentence)])
    assert provider.starts == []


def test_the_cap_counts_the_bytes_of_the_text(tmp_path, provider, monkeypatch):
    monkeypatch.setenv(host.MAX_KB_ENV, "1")
    within, over = "x" * 1024, "é" * 513  # 1,024 bytes; 513 characters of two bytes each
    root = _project(tmp_path / "p", provider, {"src/within.py": within, "src/over.py": over})
    guard = _guard(root)
    assert guard.check_new_code("src/within.py", within).second_opinion["state"] == "answered"
    assert guard.check_new_code("src/over.py", over).second_opinion.get("reason") == "too_large"


# ---------- row 10: the breaker ----------

class _Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    made = _Clock()
    host.clock = made
    return made


def _slow_project(tmp_path, provider, monkeypatch, files=4, **opinion):
    """A project of several files whose provider sleeps past a low time limit"""
    monkeypatch.setenv(host.TIMEOUT_ENV, "0.3")
    provider.behave(kind="sleep", seconds=30)
    sources = {f"src/f{n}.py": f"def value_{n}():\n    return {n}\n" for n in range(files)}
    return _project(tmp_path / "p", provider, sources, **opinion)


def test_after_three_limit_failures_in_a_row_the_provider_is_left_alone(tmp_path, provider, monkeypatch, clock):
    guard = _guard(_slow_project(tmp_path, provider, monkeypatch, required=True))
    reasons = [guard.check_file(f"src/f{n}.py").second_opinion["reason"] for n in range(3)]
    assert reasons == ["timed_out"] * 3 and len(provider.starts) == 3
    result = guard.check_file("src/f3.py")
    sentence = "the command failed at a limit 3 times in a row; it is tried again in 300 seconds"
    assert _outcome(result) == ("not_checked", "disabled", [NOTE.format(sentence)], [REQUIRED.format(sentence)])
    assert len(provider.starts) == 3  # no process is started while it is left alone
    assert "a person must act" in next(v.suggestion for v in result.violations if v.type == "second_opinion")
    clock.now += 120.4
    assert guard.check_file("src/f3.py").skipped_checks[-1] == NOTE.format(
        "the command failed at a limit 3 times in a row; it is tried again in 180 seconds")


def test_after_300_seconds_one_trial_and_a_failure_leaves_it_alone_again(tmp_path, provider, monkeypatch, clock):
    guard = _guard(_slow_project(tmp_path, provider, monkeypatch))
    for n in range(3):
        guard.check_file(f"src/f{n}.py")
    clock.now += 300.0
    assert guard.check_file("src/f3.py").second_opinion["reason"] == "timed_out"  # the one trial
    assert len(provider.starts) == 4
    assert guard.check_file("src/f0.py").second_opinion["reason"] == "disabled" and len(provider.starts) == 4


def test_a_trial_that_answers_puts_the_provider_back(tmp_path, provider, monkeypatch, clock):
    guard = _guard(_slow_project(tmp_path, provider, monkeypatch))
    for n in range(3):
        guard.check_file(f"src/f{n}.py")
    clock.now += 300.0
    provider.behave(answer=NOTHING)
    assert [guard.check_file(f"src/f{n}.py").second_opinion["state"] for n in range(4)] == ["answered"] * 4


def test_only_limit_failures_in_a_row_count(tmp_path, provider, monkeypatch, clock):
    """A failure of another kind, or an answer, starts the count again"""
    guard = _guard(_slow_project(tmp_path, provider, monkeypatch, files=8))
    for n in range(2):
        guard.check_file(f"src/f{n}.py")
    provider.behave(answer=NOTHING, exit=3)
    assert guard.check_file("src/f2.py").second_opinion["reason"] == "failed"
    provider.behave(kind="sleep", seconds=30)
    reasons = [guard.check_file(f"src/f{n}.py").second_opinion["reason"] for n in range(3, 7)]
    assert reasons == ["timed_out", "timed_out", "timed_out", "disabled"]


def test_failures_that_are_no_limit_never_leave_the_provider_alone(tmp_path, provider, monkeypatch, clock):
    provider.behave(answer="no json")
    root = _project(tmp_path / "p", provider, {f"src/f{n}.py": f"VALUE = {n}\n" for n in range(6)})
    guard = _guard(root)
    assert [guard.check_file(f"src/f{n}.py").second_opinion["reason"] for n in range(6)] == ["no_json"] * 6
    assert len(provider.starts) == 6


def test_the_breaker_is_the_command_s_of_this_project_in_this_process(tmp_path, provider, monkeypatch, clock):
    """Another guard of the same project meets it too (the MCP server makes a guard per call); another project's
    command is its own"""
    root = _slow_project(tmp_path, provider, monkeypatch)
    for n in range(3):
        _guard(root).check_file(f"src/f{n}.py")
    assert _guard(root).check_file("src/f3.py").second_opinion["reason"] == "disabled"
    other = Provider(tmp_path / "other-provider")
    assert _guard(_project(tmp_path / "q", other)).check_file("src/fine.py").second_opinion["state"] == "answered"


# ---------- A1: the total budget of a call (the designer's answer Q4: per call, not per process) ----------

def test_at_the_budget_every_file_not_yet_asked_is_not_checked(tmp_path, provider, monkeypatch):
    monkeypatch.setenv(host.BUDGET_ENV, "0.4")
    provider.behave(kind="sleep", seconds=0.3, answer=NOTHING)
    sources = {f"src/f{n}.py": f"def value_{n}():\n    return {n}\n" for n in range(5)}
    guard = _guard(_project(tmp_path / "p", provider, sources, required=True))
    with host.call():  # one call, as one directory check is
        results = [guard.check_file(f"src/f{n}.py") for n in range(5)]
    states = [(result.second_opinion["state"], result.second_opinion.get("reason")) for result in results]
    asked = len(provider.starts)  # one run takes 0.3 seconds or more: the budget is used up after one or two
    assert 1 <= asked <= 2
    assert states == [("answered", None)] * asked + [("not_checked", "over_budget")] * (5 - asked)
    sentence = "the command has run for more than 0.4 seconds in this call; raise HEADRACE_SECOND_OPINION_BUDGET or " \
               "narrow the call"
    assert _outcome(results[-1]) == ("not_checked", "over_budget", [NOTE.format(sentence)],
                                     [REQUIRED.format(sentence)])
    assert not results[-1].go_ahead  # required: true blocks them, as for every other absence
    advice = next(v.suggestion for v in results[-1].violations if v.type == "second_opinion")
    assert host.BUDGET_ENV in advice


def test_the_default_budget_is_600_seconds_and_a_run_within_it_is_not_cut_short(tmp_path, provider, monkeypatch):
    assert host.DEFAULT_BUDGET == 600.0 and not host.over_budget()
    monkeypatch.setenv(host.BUDGET_ENV, "0.2")
    provider.behave(kind="sleep", seconds=0.5, answer=NOTHING)  # longer than the budget, within the time limit
    guard = _guard(_project(tmp_path / "p", provider, {"src/more.py": "VALUE = 2\n"}))
    with host.call():
        assert guard.check_file("src/fine.py").second_opinion["state"] == "answered"
        assert guard.check_file("src/more.py").second_opinion.get("reason") == "over_budget"


def test_the_time_of_a_failed_run_counts_toward_the_budget(tmp_path, provider, monkeypatch):
    monkeypatch.setenv(host.TIMEOUT_ENV, "0.3")
    monkeypatch.setenv(host.BUDGET_ENV, "0.25")
    provider.behave(kind="sleep", seconds=30)
    guard = _guard(_project(tmp_path / "p", provider, {"src/more.py": "VALUE = 2\n"}))
    with host.call():
        assert guard.check_file("src/fine.py").second_opinion["reason"] == "timed_out"
        assert guard.check_file("src/more.py").second_opinion["reason"] == "over_budget"
        assert host.spent_seconds() >= 0.25


def test_the_budget_is_the_call_s_whatever_the_guard(tmp_path, provider, monkeypatch):
    monkeypatch.setenv(host.BUDGET_ENV, "0.2")
    provider.behave(kind="sleep", seconds=0.3, answer=NOTHING)
    root = _project(tmp_path / "p", provider, {"src/more.py": "VALUE = 2\n"})
    with host.call():
        assert _guard(root).check_file("src/fine.py").second_opinion["state"] == "answered"
        assert _guard(root).check_file("src/more.py").second_opinion.get("reason") == "over_budget"


def test_the_sentence_of_a_used_up_budget_says_what_to_do(tmp_path, provider, monkeypatch):
    """The designer's answer Q4: the budget counts per call; the sentence a person or an agent reads at the budget (the
    note, the required finding, a blocked write's findings) says to raise the variable or narrow the call"""
    from headrace import safe_write_file
    monkeypatch.setenv(host.BUDGET_ENV, "0.2")
    provider.behave(kind="sleep", seconds=0.3, answer=NOTHING)
    root = _project(tmp_path / "p", provider, {"src/more.py": "VALUE = 2\n"}, required=True)
    guard = _guard(root)
    monkeypatch.setenv("HEADRACE_EXTERNAL_COMMANDS", consent(root))
    with host.call():  # a write inside a call that spent the budget (a host's own call around its writes)
        assert guard.check_file("src/fine.py").second_opinion["state"] == "answered"
        _, reason, notes, required = _outcome(guard.check_file("src/more.py"))
        written = safe_write_file("src/new.py", "def new_value():\n    return 3\n", str(root))
    assert reason == "over_budget" and written["action"] == "blocked" and not (root / "src" / "new.py").exists()
    told = [v["message"] for v in written["violations"] if v["type"] == "second_opinion"]
    for text in notes + required + told:
        assert "narrow the call" in text and host.BUDGET_ENV in text and "started again" not in text, text
