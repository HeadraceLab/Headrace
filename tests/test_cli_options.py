"""The option --external-commands (design 1.4 row 2): the host's consent at the command line, on the three commands
that check (check, report and pre-commit), for the call and its project; no other command takes it. The plain text
mode's options stay on every command (tests/test_cli_plain.py)."""
import json
import sys

import pytest
import yaml

from _second_opinion_provider import Provider, digest
from conformance.entry_calls import cli
from headrace import core_second_opinion_host as host
from headrace.cli_options import EXTERNAL_COMMANDS

FINE = "def fine_value():\n    return 1\n"
FINDING = {"severity": "warning", "message": "the stand-in has a remark", "line": 1}


@pytest.fixture
def provider(tmp_path):
    return Provider(tmp_path / "provider").findings(FINDING)


def _project(root, provider):
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    rules = {"second_opinion": {"command": provider.command, "name": "reviewer"}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    (root / "src").mkdir(exist_ok=True)
    (root / "src" / "fine.py").write_text(FINE, encoding="utf-8")
    return root


def test_the_three_commands_that_check_take_the_option():
    assert EXTERNAL_COMMANDS == ("check", "report", "pre-commit") and host.OPTION == "--external-commands"


@pytest.mark.parametrize("command", ["check", "report"])
def test_the_option_enables_for_the_call(command, tmp_path, provider):
    root = _project(tmp_path / "p", provider)
    without = json.loads(cli(root, command, "src/fine.py", "--format", "json")[1])
    assert without["second_opinion"]["state"] == "not_checked" and provider.starts == []
    enabled = json.loads(cli(root, command, "src/fine.py", "--format", "json", f"--external-commands={digest(root)}")[1])
    assert enabled["second_opinion"]["state"] == "answered" and len(provider.starts) == 1


def test_the_option_of_pre_commit_enables_for_the_call(tmp_path, provider):
    from conformance.entry_calls import git_staged
    root = _project(tmp_path / "p", provider)
    git_staged(root, ".headrace", "src/fine.py")
    cli(root, "pre-commit", "--staged")
    assert provider.starts == []
    code, out = cli(root, "pre-commit", "--staged", f"--external-commands={digest(root)}")
    assert len(provider.starts) == 1 and "the stand-in has a remark" in out


@pytest.mark.parametrize("command", ["rules check", "rules schema", "baseline", "init", "benchmark", "trend",
                                     "sync status", "visualize", "hooks status"])
def test_no_other_command_takes_the_option(command, tmp_path, monkeypatch, capsys):
    """A usage error (exit code 2), and nothing is done"""
    from headrace import cli as cli_module
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", *command.split(), "--external-commands"])
    try:
        code = cli_module.main()
    except SystemExit as refused:
        code = refused.code
    assert code == 2 and "unrecognized arguments: --external-commands" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_the_help_of_a_command_that_takes_it_names_the_option(capsys, monkeypatch):
    from headrace import cli as cli_module
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "--help"])
    try:
        cli_module.main()
    except SystemExit:
        pass
    assert "--external-commands" in capsys.readouterr().out
