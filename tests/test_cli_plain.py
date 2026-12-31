"""Plain text (G-27): `--plain` on every command and HEADRACE_PLAIN=1 give the text for a person with each symbol
replaced by its ASCII form from the one table (headrace.plain_symbols.SYMBOLS); the structured outputs do not change; the
Markdown report follows the mode, the HTML report and the Mermaid diagrams do not.

The generated comparison over the entry points of the result's table is in tests/test_cli_plain_outputs.py, the hooks
in tests/test_cli_plain_hooks.py."""
import json
import os

import pytest

from conformance.entry_calls import cli
from conformance.result_projects import build
from headrace.cli import create_parser
from headrace.cli_plain import PLAIN_ENV, plain_requested, plain_text


def _subcommands():
    return next(action for action in create_parser()._actions if action.choices and "check" in action.choices).choices


@pytest.mark.parametrize("command", sorted(_subcommands()))
def test_every_command_takes_plain(command):
    assert any("--plain" in action.option_strings for action in _subcommands()[command]._actions)


@pytest.mark.parametrize("value,expected", [("1", True), ("0", False), ("", False), ("yes", False), (None, False)],
                         ids=["one", "zero", "empty", "other", "unset"])
def test_the_variable_turns_the_mode_on_only_with_1(value, expected, monkeypatch):
    """As HEADRACE_HOOK_LENIENT: 1 is the one value that turns the mode on; 0, an empty value and any other read as
    off. Mutant: any non-empty value turns it on"""
    monkeypatch.delenv(PLAIN_ENV, raising=False)
    if value is not None:
        monkeypatch.setenv(PLAIN_ENV, value)
    assert plain_requested(None) is expected
    assert plain_requested(create_parser().parse_args(["check", "--plain"])) is True  # the option wins


def _project(tmp_path, variant="plain"):
    return build(tmp_path, variant)


def test_the_option_gives_the_plain_text(tmp_path, monkeypatch):
    monkeypatch.delenv(PLAIN_ENV, raising=False)
    root = _project(tmp_path)
    normal = cli(root, "check", ".")[1]
    plain = cli(root, "check", ".", "--plain")[1]
    assert normal != plain and plain == plain_text(normal) and plain.isascii()


def test_the_option_wins_over_a_variable_of_0(tmp_path, monkeypatch):
    monkeypatch.setenv(PLAIN_ENV, "0")
    root = _project(tmp_path)
    assert cli(root, "check", ".", "--plain")[1].isascii()
    assert not cli(root, "check", ".")[1].isascii()


@pytest.mark.parametrize("argv", [("check", ".", "--format", "json"), ("report", ".", "--format", "json"),
                                  ("rules", "check", ".", "--format", "json"), ("trend", ".", "--format", "json")],
                         ids=["check", "report", "rules", "trend"])
def test_the_structured_outputs_do_not_change(argv, tmp_path, monkeypatch):
    monkeypatch.delenv(PLAIN_ENV, raising=False)
    root = _project(tmp_path)
    normal = cli(root, *argv)[1]
    assert cli(root, *argv, "--plain")[1] == normal
    monkeypatch.setenv(PLAIN_ENV, "1")
    assert cli(root, *argv)[1] == normal
    json.loads(normal)


def test_the_markdown_report_follows_the_mode_and_the_html_report_does_not(tmp_path, monkeypatch):
    """Markdown is text a person reads as it is written; HTML is markup a browser renders, whose symbols every browser
    shows. Mutants: write_output ignores the mode for a file; the HTML report is translated"""
    monkeypatch.setenv(PLAIN_ENV, "1")
    root = _project(tmp_path)
    cli(root, "report", ".", "--format", "markdown", "-o", "plain.md")
    cli(root, "report", ".", "--format", "html", "-o", "plain.html")
    printed_html = cli(root, "report", ".", "--format", "html")[1]
    monkeypatch.delenv(PLAIN_ENV)
    cli(root, "report", ".", "--format", "markdown", "-o", "normal.md")
    cli(root, "report", ".", "--format", "html", "-o", "normal.html")
    normal_md = (root / "normal.md").read_text(encoding="utf-8")
    assert not normal_md.isascii()
    assert (root / "plain.md").read_text(encoding="utf-8") == plain_text(normal_md)
    assert (root / "plain.html").read_bytes() == (root / "normal.html").read_bytes()
    assert printed_html == cli(root, "report", ".", "--format", "html")[1]


def test_a_mermaid_diagram_does_not_follow_the_mode(tmp_path, monkeypatch):
    """A diagram is source a renderer reads: a symbol replaced inside a node (B[...]) would change its shape"""
    monkeypatch.delenv(PLAIN_ENV, raising=False)
    root = _project(tmp_path)
    normal = cli(root, "visualize", ".", "--type", "cycles")[1]
    assert "✅" in normal
    assert cli(root, "visualize", ".", "--type", "cycles", "--plain")[1] == normal


def test_without_the_option_and_the_variable_the_streams_are_not_wrapped(tmp_path, monkeypatch):
    """The plain mode is off by default: the command writes to the streams it was given"""
    import io
    import sys
    from headrace import cli as cli_module
    monkeypatch.delenv(PLAIN_ENV, raising=False)
    seen = []
    monkeypatch.setattr(cli_module, "cmd_trend", lambda args: seen.append(sys.stdout) or 0)
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "argv", ["headrace", "trend", str(tmp_path)])
    assert cli_module.main() == 0
    assert seen == [out]
    assert os.environ.get(PLAIN_ENV) is None


def test_the_option_before_the_command_is_the_same_option(tmp_path, monkeypatch):
    """headrace --plain check and headrace check --plain: one definition (cli_plain.add_plain_option). Mutant: the option on
    the commands only"""
    monkeypatch.delenv(PLAIN_ENV, raising=False)
    root = _project(tmp_path)
    assert cli(root, "--plain", "check", ".")[1] == cli(root, "check", ".", "--plain")[1]
    assert cli(root, "--plain", "check", ".")[1].isascii()
    assert plain_requested(create_parser().parse_args(["check"])) is False


def test_standard_error_is_in_the_mode_too(tmp_path, monkeypatch):
    """Warnings and errors are text for a person. Mutant: only standard output is wrapped"""
    import contextlib
    import io
    import sys
    from headrace import cli as cli_module
    monkeypatch.setenv(PLAIN_ENV, "1")
    monkeypatch.setattr(cli_module, "cmd_trend", lambda args: print("⚠️ a warning", file=sys.stderr) or 0)
    monkeypatch.setattr(sys, "argv", ["headrace", "trend", str(tmp_path)])
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        assert cli_module.main() == 0
    assert err.getvalue() == "[WARN] a warning\n"


def test_the_documents_say_the_project_s_own_text_is_replaced_too():
    """Plain mode replaces the table's symbols wherever they appear in the text output, the project's own names and
    messages included (ruling on review finding 2)"""
    from pathlib import Path
    readme = (Path(__file__).resolve().parent.parent / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert ("The table's symbols are replaced wherever they appear in the text output, the project's own names and "
            "messages included: a file named `✅ done.py` is shown as `[OK] done.py`") in readme
