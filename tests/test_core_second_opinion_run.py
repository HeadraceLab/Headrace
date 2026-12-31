"""The protocol of a second opinion (design 2.1, 2.2; 2.4 rows 3 to 5): one process per file, started from the
argument list as written, without a shell, in the project directory, with the environment Headrace runs in; the request
on standard input; only exit code 0 is an answer. Each test's provider is the stand-in the test writes
(_second_opinion_provider), started by the test's own interpreter."""
import os
import stat
import sys

import pytest
import yaml

from _second_opinion_provider import NOTHING, Provider, consenting, gone, without_ran
from headrace import core_second_opinion_host as host
from headrace.core_second_opinion_run import ENDED, NOT_EXECUTABLE, NOT_FOUND, program_of, run_program

FINE = "def fine_value():\n    return 1\n"
LIMITS = dict(timeout=20.0, memory_bytes=512 * 1024 * 1024, max_output=256 * 1024)


@pytest.fixture
def provider(tmp_path):
    return Provider(tmp_path / "provider")


def _project(root, command, sources=None, **opinion):
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    rules = {"second_opinion": {"command": command, "name": "reviewer", **opinion}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    for rel, text in {"src/fine.py": FINE, **(sources or {})}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _check(root, rel="src/fine.py"):
    return consenting(root).check_file(rel)


def _reason(result):
    note = [note for note in result.skipped_checks if note.startswith("second opinion of")]
    return result.second_opinion.get("reason"), note


# ---------- the argument list, as written ----------

def test_an_item_with_shell_characters_is_one_argument_unchanged(tmp_path, provider):
    """No shell at any point: a `;`, a `$`, a blank or a quote is a character of its argument"""
    arguments = ["a; touch pwned", "$(touch pwned)", "`touch pwned`", "two words", "it's \"quoted\"", "a|b && c",
                 "$HOME", "*", "~", "> out.txt", "", "--flag=x y"]
    arguments.remove("")  # an empty item is no argument of a command (config_second_opinion)
    root = _project(tmp_path / "p", provider.command + arguments)
    assert _check(root).second_opinion["state"] == "answered"
    assert [start["argv"] for start in provider.starts] == [arguments]
    assert sorted(path.name for path in root.iterdir()) == [".headrace", "src"]  # nothing ran in a shell


def test_nothing_is_substituted_and_nothing_appended(tmp_path, provider):
    root = _project(tmp_path / "p", provider.command + ["{file}", "%s", "$1"])
    _check(root)
    assert provider.starts[0]["argv"] == ["{file}", "%s", "$1"]  # the path travels in the request, never as an argument


def test_one_process_per_file_in_the_project_directory(tmp_path, provider):
    root = _project(tmp_path / "p", provider.command, {"src/deep/more.py": "def more_value():\n    return 2\n"})
    _check(root)
    _check(root, "src/deep/more.py")
    assert [os.path.realpath(start["cwd"]) for start in provider.starts] == [os.path.realpath(root)] * 2
    assert len({start["pid"] for start in provider.starts}) == 2
    assert all(gone(start["pid"]) for start in provider.starts)


def test_the_provider_runs_with_the_environment_headrace_runs_in(tmp_path, provider, monkeypatch):
    monkeypatch.setenv("REVIEWER_TOKEN", "from-the-host")
    provider.behave(answer=NOTHING, report_env=["REVIEWER_TOKEN", "HEADRACE_KEY_DIR"])
    _check(_project(tmp_path / "p", provider.command))
    assert provider.starts[0]["seen"] == {"REVIEWER_TOKEN": "from-the-host",
                                          "HEADRACE_KEY_DIR": os.environ["HEADRACE_KEY_DIR"]}


# ---------- the request ----------

def test_the_request_is_one_json_object_with_the_format_the_path_and_the_text(tmp_path, provider):
    text = "# -*- coding: utf-8 -*-\nNAME = 'Zoë'  # ✓\n"
    root = _project(tmp_path / "p", provider.command, {"src/pay/charge.py": text})
    _check(root, "src/pay/charge.py")
    assert provider.starts[0]["request"] == {"format": 1, "file": "src/pay/charge.py", "content": text}


def test_the_text_is_always_sent_also_for_content_not_yet_written(tmp_path, provider):
    root = _project(tmp_path / "p", provider.command)
    new = "def new_value():\n    return 3\n"
    consenting(root).check_new_code("src/new.py", new)
    assert provider.starts[0]["request"] == {"format": 1, "file": "src/new.py", "content": new}
    assert not (root / "src" / "new.py").exists()


def test_nothing_of_the_rules_is_sent(tmp_path, provider):
    root = _project(tmp_path / "p", provider.command, required=True, files=["src/**"])
    _check(root)
    assert set(provider.starts[0]["request"]) == {"format", "file", "content"}


def test_standard_error_is_not_read(tmp_path, provider):
    provider.behave(answer=NOTHING, stderr="x" * 300_000)  # more than a pipe holds: a read pipe would fill and block
    assert _check(_project(tmp_path / "p", provider.command)).second_opinion["state"] == "answered"


# ---------- the first element ----------

@pytest.mark.skipif(sys.platform == "win32", reason="relies on shebang execution")
def test_a_name_with_a_slash_is_looked_up_in_the_project_directory(tmp_path):
    root = _project(tmp_path / "p", ["tools/second-opinion", "--strict"])
    script = root / "tools" / "second-opinion"
    script.parent.mkdir()
    script.write_text(f"#!{sys.executable} -I\nimport sys\nsys.stdin.read()\n"
                      "print('{\"format\": 1, \"findings\": [{\"severity\": \"info\", \"message\": \"seen\"}]}')\n",
                      encoding="utf-8")
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    result = _check(root)
    assert result.second_opinion["state"] == "answered"
    assert [v.message for v in result.violations if v.type == "second_opinion"] == ["seen"]


@pytest.mark.skipif(sys.platform == "win32", reason="relies on shebang execution")
def test_a_bare_name_is_looked_up_on_the_host_s_search_path_not_in_the_project(tmp_path, monkeypatch):
    root = _project(tmp_path / "p", ["second-opinion-stand-in"])
    script = root / "second-opinion-stand-in"  # in the project directory: not on the search path
    script.write_text(f"#!{sys.executable} -I\nprint('{{\"format\": 1, \"findings\": []}}')\n", encoding="utf-8")
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    assert _reason(_check(root)) == ("not_found", [
        "second opinion of 'reviewer' (the command 'second-opinion-stand-in' was not found)"])
    monkeypatch.setenv("PATH", str(root) + os.pathsep + os.environ.get("PATH", ""))
    host.reset()
    assert _check(root).second_opinion["state"] == "answered"


def test_the_program_of_a_command_takes_an_absolute_path_as_it_is(tmp_path):
    assert program_of([sys.executable], tmp_path) == sys.executable
    assert program_of([str(tmp_path / "none")], tmp_path) is None and program_of(["tools/none"], tmp_path) is None


# ---------- 2.4 rows 3 to 5, each with required ----------

def _required(result):
    return [(v.severity, v.message) for v in result.violations if v.type == "second_opinion"]


def test_row_3_not_found(tmp_path):
    root = _project(tmp_path / "p", ["tools/second-opinion", "--strict"], required=True)
    result = _check(root)
    assert _reason(result) == ("not_found", ["second opinion of 'reviewer' (the command 'tools/second-opinion' was "
                                             "not found)"])
    assert _required(result) == [("error", "the second opinion of 'reviewer' is required and was not given: the "
                                           "command 'tools/second-opinion' was not found")]
    assert not result.go_ahead and result.second_opinion["decides"]


def test_row_4_not_executable(tmp_path):
    root = _project(tmp_path / "p", ["tools/second-opinion"], required=True)
    (root / "tools").mkdir()
    (root / "tools" / "second-opinion").write_text("#!/bin/sh\necho no\n", encoding="utf-8")  # no permission to run
    result = _check(root)
    reason, notes = _reason(result)
    assert reason == "not_executable"
    assert notes == ["second opinion of 'reviewer' (the command 'tools/second-opinion' cannot be run: Permission "
                     "denied)"]
    assert _required(result)[0][0] == "error" and not result.go_ahead


def test_row_4_a_directory_is_found_and_cannot_be_run(tmp_path):
    root = _project(tmp_path / "p", ["tools/second-opinion"])
    (root / "tools" / "second-opinion").mkdir(parents=True)
    assert _reason(_check(root))[0] == "not_executable"


@pytest.mark.parametrize("code", [1, 3, 255])
def test_row_5_a_non_zero_exit_code_is_no_answer_whatever_was_printed(code, tmp_path, provider):
    """R5: a tool that exits 1 with findings needs a wrapper; a crash after half an answer is no answer"""
    provider.behave(answer={"format": 1, "findings": [{"severity": "error", "message": "found"}]}, exit=code)
    result = _check(_project(tmp_path / "p", provider.command, required=True))
    assert _reason(result) == ("failed", [f"second opinion of 'reviewer' (the command ended with exit code {code})"])
    assert _required(result) == [("error", "the second opinion of 'reviewer' is required and was not given: the "
                                           f"command ended with exit code {code}")]


def test_row_5_ended_by_a_signal(tmp_path):
    root = _project(tmp_path / "p", [sys.executable, "-I", "-c", "import os, signal; os.kill(os.getpid(), signal.SIGTERM)"])
    assert _reason(_check(root)) == ("failed", ["second opinion of 'reviewer' (the command ended with signal 15)"])


def test_without_required_a_failure_keeps_the_built_in_verdict(tmp_path, provider):
    provider.behave(answer=NOTHING, exit=3)
    result = _check(_project(tmp_path / "p", provider.command))
    assert result.go_ahead and not _required(result) and without_ran(result.second_opinion) == {
        "source": "reviewer", "state": "not_checked", "reason": "failed", "findings": 0, "decides": False}


# ---------- the run itself ----------

def test_run_gives_the_output_and_the_exit_code(tmp_path, provider):
    provider.behave(answer="plain words", exit=0)
    ran = run_program(provider.command, tmp_path, b'{"format": 1}', **LIMITS)
    assert (ran.end, ran.exit_code, ran.output) == (ENDED, 0, b"plain words") and ran.seconds > 0
    assert provider.starts[0]["request"] == {"format": 1} and gone(provider.starts[0]["pid"])


def test_run_says_what_it_could_not_start(tmp_path):
    assert run_program(["no-such-program-of-headrace-tests"], tmp_path, b"", **LIMITS).end == NOT_FOUND
    (tmp_path / "plain.txt").write_text("words\n", encoding="utf-8")
    ran = run_program([str(tmp_path / "plain.txt")], tmp_path, b"", **LIMITS)
    assert ran.end == NOT_EXECUTABLE and ran.detail


def test_a_provider_that_reads_no_input_still_answers(tmp_path):
    command = [sys.executable, "-I", "-c", "print('{\"format\": 1, \"findings\": []}')"]
    big = "x = 1\n" * 30_000  # more than a pipe holds
    root = _project(tmp_path / "p", command, {"src/big.py": big})
    assert _check(root, "src/big.py").second_opinion["state"] == "answered"


def test_a_child_the_provider_leaves_behind_does_not_hold_the_answer_back(tmp_path, provider):
    """A program that ended by itself is left as it ended; the answer does not wait for what it started"""
    from _second_opinion_provider import end
    provider.behave(answer=NOTHING, child=True)
    result = _check(_project(tmp_path / "p", provider.command))
    assert result.second_opinion["state"] == "answered"
    end(provider.starts[0]["child"])
    assert gone(provider.starts[0]["child"]) and gone(provider.starts[0]["pid"])


# ---------- a program under a directory that cannot be searched: cannot tell (IT-1, class C) ----------

@pytest.mark.skipif(sys.platform == "win32" or not hasattr(os, "geteuid") or os.geteuid() == 0,
                    reason="a directory without search permission (POSIX, not root)")
@pytest.mark.parametrize("required", [False, True])
def test_a_program_under_a_directory_that_cannot_be_searched_is_cannot_tell(tmp_path, required):
    root = _project(tmp_path / "p", ["locked/review.py"], required=required)
    (root / "locked").mkdir()
    (root / "locked" / "review.py").write_text("#!/bin/sh\necho no\n", encoding="utf-8")
    (root / "locked").chmod(0)
    try:
        result = _check(root)
        from headrace.config_lint import lint_rules
        lines = [(item["level"], item["message"]) for item in lint_rules(root)
                 if item["message"].startswith("second_opinion: ") and "the rules name " not in item["message"]]
    finally:
        (root / "locked").chmod(stat.S_IRWXU)
    reason, note = _reason(result)
    assert reason == "cannot_tell", (reason, note)
    assert len(note) == 1 and note[0].startswith(
        "second opinion of 'reviewer' (whether the command 'locked/review.py' is there cannot be told: the directory "
        "locked cannot be searched"), note
    assert [level for level, _ in lines] == ["warning"], lines  # cannot tell: a warning, never an error
    assert "the directory locked cannot be searched" in lines[0][1], lines
    assert result.go_ahead is not required


@pytest.mark.skipif(sys.platform == "win32" or not hasattr(os, "geteuid") or os.geteuid() == 0,
                    reason="a directory without search permission (POSIX, not root)")
def test_a_bare_name_on_a_search_path_directory_that_cannot_be_searched_is_cannot_tell(tmp_path, monkeypatch):
    """the third look's L4: the search path is walked with presence, one directory at a time"""
    locked = tmp_path / "locked"
    locked.mkdir()
    (locked / "rv").write_text("#!/bin/sh\necho no\n", encoding="utf-8")
    monkeypatch.setenv("PATH", str(locked) + os.pathsep + str(tmp_path / "empty"))
    root = _project(tmp_path / "p", ["rv"], required=True)
    locked.chmod(0)
    try:
        result = _check(root)
        from headrace.config_lint import lint_rules
        lines = [(item["level"], item["message"]) for item in lint_rules(root)
                 if item["message"].startswith("second_opinion: ") and "the rules name " not in item["message"]]
    finally:
        locked.chmod(stat.S_IRWXU)
    assert _reason(result)[0] == "cannot_tell", _reason(result)
    assert [level for level, _ in lines] == ["warning"] and "is there cannot be told" in lines[0][1], lines
