"""`--no-plain` (the designer's Q2 a): every command that takes `--plain` takes `--no-plain` too, before or after the
command's name; the command line beats HEADRACE_PLAIN in both directions (`--plain` with the variable at 0, `--no-plain`
with it at 1); both options together are a usage error (exit 2, one line on standard error, nothing run)."""
import contextlib
import io
import sys

import pytest

from conformance.entry_calls import cli
from conformance.result_calls import git_staged
from conformance.result_projects import build
from headrace.cli import create_parser
from headrace.cli_plain import PLAIN_ENV, plain_requested, plain_text


def _parsers():
    """The program's parser and each command's"""
    parser = create_parser()
    commands = next(action for action in parser._actions if action.choices and "check" in action.choices).choices
    return {"headrace": parser, **commands}


@pytest.mark.parametrize("name", sorted(_parsers()))
def test_every_parser_that_takes_plain_takes_no_plain(name):
    options = {option for action in _parsers()[name]._actions for option in action.option_strings}
    assert "--plain" in options and "--no-plain" in options


@pytest.mark.parametrize("variable,argv,expected", [
    ("1", ["check", "--no-plain"], False), ("1", ["--no-plain", "check"], False), ("1", ["check"], True),
    ("0", ["check", "--plain"], True), (None, ["check", "--no-plain"], False), (None, ["check"], False)],
    ids=["no-plain-over-1", "no-plain-before-the-command", "variable", "plain-over-0", "no-plain-alone", "neither"])
def test_the_command_line_beats_the_variable_in_both_directions(variable, argv, expected, monkeypatch):
    """Mutant: --no-plain read but the variable checked first"""
    monkeypatch.delenv(PLAIN_ENV, raising=False)
    if variable is not None:
        monkeypatch.setenv(PLAIN_ENV, variable)
    assert plain_requested(create_parser().parse_args(argv)) is expected


@pytest.mark.parametrize("argv", [("check", ".", "--no-plain"), ("--no-plain", "check", ".")], ids=["after", "before"])
def test_no_plain_gives_the_symbols_with_the_variable_at_1(argv, tmp_path, monkeypatch):
    monkeypatch.delenv(PLAIN_ENV, raising=False)
    root = build(tmp_path, "plain")
    normal = cli(root, "check", ".")[1]
    monkeypatch.setenv(PLAIN_ENV, "1")
    assert not normal.isascii() and cli(root, *argv)[1] == normal
    assert cli(root, "check", ".")[1] == plain_text(normal)


def test_pre_commit_follows_the_command_line_too(tmp_path, monkeypatch):
    """The pre-commit command reads HEADRACE_PLAIN again for the installed hook, which has no command line: from the
    command line, --no-plain wins there as well. Mutant: run_pre_commit reads the variable alone"""
    monkeypatch.delenv(PLAIN_ENV, raising=False)
    root = build(tmp_path, "plain")
    git_staged(root, ".headrace", "src/case.py")
    normal = cli(root, "pre-commit", "--staged")[1]
    monkeypatch.setenv(PLAIN_ENV, "1")
    assert not normal.isascii()
    assert cli(root, "pre-commit", "--staged", "--no-plain")[1] == normal
    assert cli(root, "pre-commit", "--staged")[1] == plain_text(normal)


def _run(argv):
    """(exit code, standard output, standard error) of headrace argv"""
    from headrace import cli as cli_module
    out, err = io.StringIO(), io.StringIO()
    saved = sys.argv
    sys.argv = ["headrace", *argv]
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli_module.main()
    finally:
        sys.argv = saved
    return code, out.getvalue(), err.getvalue()


@pytest.mark.parametrize("argv", [("check", "--plain", "--no-plain"), ("check", "--no-plain", "--plain"),
                                  ("--plain", "check", "--no-plain"), ("--no-plain", "trend", "--plain")],
                         ids=["after", "after-reversed", "across", "across-reversed"])
def test_both_options_together_are_a_usage_error(argv, tmp_path, monkeypatch):
    """With the command's usage, as argparse gives its own usage errors (review finding 6). Mutants: the last of the
    two wins; the program's usage"""
    from headrace import cli as cli_module
    monkeypatch.setattr(cli_module, "cmd_check", lambda args: pytest.fail("the command must not run"))
    monkeypatch.setattr(cli_module, "cmd_trend", lambda args: pytest.fail("the command must not run"))
    code, out, err = _run([*argv, str(tmp_path)])
    command = next(word for word in argv if not word.startswith("-"))
    assert code == 2 and out == ""
    assert err.startswith(f"usage: headrace {command} ")
    assert err.splitlines()[-1] == f"headrace {command}: error: argument --no-plain: not allowed with argument --plain"


def test_both_options_without_a_command_give_the_program_s_usage():
    code, out, err = _run(["--plain", "--no-plain"])
    assert code == 2 and out == "" and err.startswith("usage: headrace [-h]")
    assert err.splitlines()[-1] == "headrace: error: argument --no-plain: not allowed with argument --plain"


def test_the_help_names_both_options():
    help_text = create_parser()._subparsers._group_actions[0].choices["check"].format_help()
    assert "--plain" in help_text and "--no-plain" in help_text and "HEADRACE_PLAIN" in help_text
