"""The host's consent to external commands (design 1.4, point P1; design K9, line A): an item of the variable
HEADRACE_EXTERNAL_COMMANDS names the project directory it enables and the identity of the command
(<directory>=sha256:<hex>, tests/test_k9_consent_names_the_command.py); any other value enables nothing and is warned
of once; the option --external-commands
of check, report and pre-commit (tests/test_cli_options.py) and the argument external_commands of Headrace enable for the
call and its project; no MCP tool and no tool argument does. The first time a process runs the provider it says so on standard error."""
import io
import os
import sys

import pytest
import yaml

from _second_opinion_provider import Provider, consent, consenting
from conformance.entry_calls import tool
from headrace import Headrace
from headrace import core_second_opinion_host as host

FINE = "def fine_value():\n    return 1\n"
FINDING = {"severity": "warning", "message": "the stand-in has a remark", "line": 1}


@pytest.fixture(autouse=True)
def fresh_host(monkeypatch):
    """Each test starts as a process that has warned of nothing and run nothing"""
    monkeypatch.delenv(host.ENV, raising=False)
    host.reset()
    yield
    host.reset()


def _project(root, provider, **opinion):
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    rules = {"second_opinion": {"command": provider.command, "name": "reviewer", **opinion}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    (root / "src").mkdir(exist_ok=True)
    (root / "src" / "fine.py").write_text(FINE, encoding="utf-8")
    return root


@pytest.fixture
def provider(tmp_path):
    return Provider(tmp_path / "provider").findings(FINDING)


def _state(result):
    return result.second_opinion["state"], result.second_opinion.get("reason")


# ---------- the variable names the project directory ----------

def test_the_project_s_own_path_enables(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider)
    monkeypatch.setenv(host.ENV, consent(root))
    result = Headrace(str(root)).check_file("src/fine.py")
    assert _state(result) == ("answered", None) and len(provider.starts) == 1
    assert [(v.type, v.source, v.message) for v in result.violations if v.type == "second_opinion"] == [
        ("second_opinion", "reviewer", "the stand-in has a remark")]


@pytest.mark.parametrize("value", ["1", "true", "yes", "*", ".", "p", "./p"])
def test_a_value_that_is_no_absolute_path_of_a_directory_enables_nothing(value, tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider)
    monkeypatch.chdir(tmp_path)  # so that the relative values name the project
    monkeypatch.setenv(host.ENV, value)
    assert _state(Headrace(str(root)).check_file("src/fine.py")) == ("not_checked", "not_enabled")
    assert provider.starts == []


def test_a_directory_that_does_not_exist_enables_nothing(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider)
    monkeypatch.setenv(host.ENV, str(tmp_path / "gone"))
    assert _state(Headrace(str(root)).check_file("src/fine.py")) == ("not_checked", "not_enabled")
    assert provider.starts == []


def test_another_directory_enables_nothing_for_this_project(tmp_path, provider, monkeypatch):
    """1.5 row 5: the variable set for a project of the host's own changes nothing for a clone"""
    root, other = _project(tmp_path / "p", provider), _project(tmp_path / "own", provider)
    monkeypatch.setenv(host.ENV, consent(other))
    assert _state(Headrace(str(root)).check_file("src/fine.py")) == ("not_checked", "not_enabled")
    assert provider.starts == []
    assert _state(Headrace(str(other)).check_file("src/fine.py")) == ("answered", None)


def test_a_parent_or_a_subdirectory_of_the_project_enables_nothing(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider)
    digest = host.program_identity(root, provider.command).digest
    for value in (str(tmp_path), str(root / "src")):
        monkeypatch.setenv(host.ENV, f"{value}={digest}")
        assert _state(Headrace(str(root)).check_file("src/fine.py")) == ("not_checked", "not_enabled")
    assert provider.starts == []


def test_several_directories_are_separated_as_a_search_path_is(tmp_path, provider, monkeypatch):
    root, other = _project(tmp_path / "p", provider), _project(tmp_path / "own", provider)
    monkeypatch.setenv(host.ENV, os.pathsep.join([consent(other), "", consent(root)]))
    assert _state(Headrace(str(root)).check_file("src/fine.py")) == ("answered", None)


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_links_are_resolved_on_both_sides(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "real", provider)
    (tmp_path / "link").symlink_to(root, target_is_directory=True)
    digest = host.program_identity(root, provider.command).digest
    monkeypatch.setenv(host.ENV, f"{tmp_path / 'link'}={digest}")  # the variable names a link to the project
    assert _state(Headrace(str(root)).check_file("src/fine.py")) == ("answered", None)
    monkeypatch.setenv(host.ENV, consent(root))  # the project is opened through a link
    assert _state(Headrace(str(tmp_path / "link")).check_file("src/fine.py")) == ("answered", None)


def test_a_value_that_enables_nothing_is_warned_of_once(tmp_path, provider, monkeypatch, caplog):
    root = _project(tmp_path / "p", provider)
    monkeypatch.setenv(host.ENV, "1")
    guard = Headrace(str(root))
    with caplog.at_level("WARNING", logger="headrace"):
        for _ in range(3):
            guard.check_file("src/fine.py")
    warned = [record.getMessage() for record in caplog.records if host.ENV in record.getMessage()]
    assert warned == [f"{host.ENV} names '1', which is not the absolute path of an existing directory: it enables "
                      "external commands for no project"]


def test_an_existing_directory_that_is_another_project_s_is_no_warning(tmp_path, provider, monkeypatch, caplog):
    root, other = _project(tmp_path / "p", provider), _project(tmp_path / "own", provider)
    monkeypatch.setenv(host.ENV, consent(other))
    with caplog.at_level("WARNING", logger="headrace"):
        Headrace(str(root)).check_file("src/fine.py")
    assert not [record for record in caplog.records if host.ENV in record.getMessage()]


# ---------- the argument of the API, and the option of the command line ----------

def test_the_argument_of_the_api_enables_for_its_project(tmp_path, provider):
    root = _project(tmp_path / "p", provider)
    assert _state(consenting(root).check_file("src/fine.py")) == ("answered", None)
    assert _state(Headrace(str(root)).check_file("src/fine.py")) == ("not_checked", "not_enabled")
    assert _state(Headrace(str(root), external_commands=False).check_file("src/fine.py")) == ("not_checked",
                                                                                           "not_enabled")
    assert len(provider.starts) == 1


def test_no_mcp_tool_and_no_tool_argument_enables(tmp_path, provider):
    """An agent must not choose the rules it is judged by: with nothing in the server's environment, no argument a
    tool is given starts the provider"""
    from conformance.entry_calls import tool_schemas
    root = _project(tmp_path / "p", provider)
    for name, schema in tool_schemas(root).items():
        assert not [key for key in schema["inputSchema"].get("properties", {}) if "external" in key], name
    for arguments in ({"file_path": "src/fine.py"}, {"file_path": "src/fine.py", "external_commands": True}):
        tool(root, "check_file", arguments)
    tool(root, "pre_flight_check", {"file_path": "src/fine.py", "code": FINE, "external_commands": True})
    assert provider.starts == []


def test_the_mcp_server_reads_the_variable_of_its_own_environment(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider)
    monkeypatch.setenv(host.ENV, consent(root))
    answer = tool(root, "check_file", {"file_path": "src/fine.py"})
    assert answer["second_opinion"]["state"] == "answered" and len(provider.starts) == 1


# ---------- the one line on standard error ----------

def _stderr(monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stderr", stream)
    return stream


def test_the_first_run_of_a_process_says_so_once_with_the_arguments_and_what_enabled_it(tmp_path, provider,
                                                                                        monkeypatch):
    root = _project(tmp_path / "p", provider)
    (root / "src" / "more.py").write_text("def more_value():\n    return 2\n", encoding="utf-8")
    monkeypatch.setenv(host.ENV, consent(root))
    stream = _stderr(monkeypatch)
    guard = Headrace(str(root))
    guard.check_file("src/fine.py")
    guard.check_file("src/more.py")
    Headrace(str(root)).check_file("src/fine.py")
    lines = [line for line in stream.getvalue().splitlines() if "second opinion" in line]
    assert len(lines) == 1 and len(provider.starts) >= 2
    assert "'reviewer'" in lines[0] and "provider.py" in lines[0] and f"enabled by {host.ENV}" in lines[0]


def test_the_line_names_the_argument_of_the_api_or_the_option(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider)
    stream = _stderr(monkeypatch)
    consenting(root).check_file("src/fine.py")
    assert f"enabled by {host.ARGUMENT}" in stream.getvalue()


def test_nothing_is_said_when_no_provider_runs(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider)
    stream = _stderr(monkeypatch)
    Headrace(str(root)).check_file("src/fine.py")
    assert "second opinion" not in stream.getvalue()


# ---------- rules check says what a check would do, and runs nothing ----------

def test_rules_check_names_what_enabled_the_command_and_runs_no_program(tmp_path, provider, monkeypatch):
    from headrace.config_lint import lint_rules
    root = _project(tmp_path / "p", provider)
    monkeypatch.setenv(host.ENV, consent(root))
    # (the stand-in runs by an interpreter, so rules check also says it cannot tell what it loads: a warning of its
    # own, the lead's ruling on the review of so-answers; not this test's line)
    found = [item for item in lint_rules(root) if item["message"].startswith("second_opinion: the rules name")]
    assert [item["level"] for item in found] == ["info"]
    assert "the rules name the command" in found[0]["message"] and "provider.py" in found[0]["message"]
    assert found[0]["message"].endswith(f"('reviewer'); external commands are enabled for this project on this host "
                                        f"by {host.ENV}, so a check runs it")
    assert provider.starts == []


# ---------- the value in the warning is shown as a path is shown to a person (class E; the designer's Windows run) ----

WRONG_TAIL = ", which is not the absolute path of an existing directory: it enables external commands for no project"


@pytest.mark.parametrize("value, shown", [
    ("other\\dir", "'other\\dir'"),  # a backslash is the path's own, not doubled (Windows showed 'C:\\other')
    ("x\x1by", "'x\\x1by'"),  # a control character as the log's visible escape, as before
    ("it's", "'it's'"),  # no quoting of Python's
], ids=["backslash", "control", "quote"])
def test_the_warning_shows_the_value_as_a_path_is_shown(monkeypatch, capsys, value, shown):
    monkeypatch.setenv(host.ENV, value)
    assert host.enabled_projects() == []
    lines = [line for line in capsys.readouterr().err.splitlines() if host.ENV in line]
    assert lines == [f"[headrace] WARNING: {host.ENV} names {shown}{WRONG_TAIL}"]


def test_an_ordinary_path_is_shown_as_before(tmp_path, monkeypatch, capsys):
    """Linux and macOS: the line of an ordinary path is byte for byte main's (repr gave the same text)"""
    missing = str(tmp_path / "missing")
    monkeypatch.setenv(host.ENV, missing)
    host.enabled_projects()
    assert f"[headrace] WARNING: {host.ENV} names {missing!r}{WRONG_TAIL}" in capsys.readouterr().err.splitlines()
