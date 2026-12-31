"""Ruling A8.17 of the follow-up round (2026-11-13): an argument a tool does not have is an error, where it was
silently ignored. Every tool's input schema in tools/list says additionalProperties: false, and a call with an unknown
argument is answered with an argument error that names the argument and the arguments the tool takes; for the names an
agent uses to choose a project directory the text adds that the project is never chosen by a tool argument (ruling 11
of design A8: no tool has such an argument)."""
import json

import pytest

from headrace import Headrace
from headrace.mcp_server import _handle_tool_call
from headrace.tools import get_all_tools

TOOLS = {tool.get_name(): tool for tool in get_all_tools()}
ROOT_NAMES = ("project_root", "project_path", "working_dir", "root", "cwd")
NEVER_BY_ARGUMENT = ("the project is chosen by HEADRACE_PROJECT or by the client's workspace root, never by a tool "
                     "argument")


def _takes(name):
    names = list(TOOLS[name].get_schema()["inputSchema"].get("properties") or {})
    return f"{name} takes: {', '.join(names)}" if names else f"{name} takes no arguments"


def _call(capsys, guard, name, arguments):
    _handle_tool_call(1, {"name": name, "arguments": arguments}, guard, TOOLS)
    result = json.loads(capsys.readouterr().out.strip())["result"]
    return result["isError"], json.loads(result["content"][0]["text"])


def test_every_tool_schema_forbids_other_arguments():
    assert len(TOOLS) == 27
    for name, tool in TOOLS.items():
        assert tool.get_schema()["inputSchema"].get("additionalProperties") is False, name


def test_no_tool_takes_a_project_directory():
    for name, tool in TOOLS.items():
        assert not set(tool.get_schema()["inputSchema"].get("properties") or {}) & set(ROOT_NAMES), name


@pytest.mark.parametrize("name", sorted(TOOLS))
def test_an_unknown_argument_is_an_argument_error_naming_what_the_tool_takes(tmp_path, capsys, name):
    (tmp_path / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    is_error, payload = _call(capsys, Headrace(str(tmp_path)), name, {"verbose_mode": True})
    assert is_error is True
    assert f"unknown argument: verbose_mode ({_takes(name)})" in payload["error"]


@pytest.mark.parametrize("argument", ROOT_NAMES)
def test_a_project_directory_argument_is_refused_with_the_reason(tmp_path, capsys, argument):
    is_error, payload = _call(capsys, Headrace(str(tmp_path)), "scan_project", {argument: str(tmp_path)})
    assert is_error is True
    assert payload == {"error": f"invalid arguments: unknown argument: {argument} ({_takes('scan_project')}); "
                                f"{NEVER_BY_ARGUMENT}"}


def test_a_tool_without_arguments_says_so(tmp_path, capsys):
    is_error, payload = _call(capsys, Headrace(str(tmp_path)), "enforcement_status", {"project_root": "/"})
    assert payload == {"error": "invalid arguments: unknown argument: project_root (enforcement_status takes no "
                                f"arguments); {NEVER_BY_ARGUMENT}"}


def test_known_arguments_still_pass(tmp_path, capsys):
    (tmp_path / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    is_error, payload = _call(capsys, Headrace(str(tmp_path)), "check_file", {"file_path": "app.py"})
    assert is_error is False and "error" not in payload


# -- Ruling R8-9: the error names at most five unknown arguments, each cut to 80 characters, and counts the rest ----

def _unknown_problems(payload):
    assert payload["error"].startswith("invalid arguments: ")
    return payload["error"][len("invalid arguments: "):].split("; ")


def test_a_very_long_unknown_argument_is_cut_to_80_characters(tmp_path, capsys):
    key = "k" * 100_000
    is_error, payload = _call(capsys, Headrace(str(tmp_path)), "check_file", {"file_path": "app.py", key: 1})
    assert is_error is True
    assert payload == {"error": f"invalid arguments: unknown argument: {'k' * 77}... ({_takes('check_file')})"}


@pytest.mark.parametrize("count,rest", [(5, None), (6, "and 1 more unknown argument"),
                                        (1000, "and 995 more unknown arguments")])
def test_at_most_five_unknown_arguments_are_named_and_the_rest_counted(tmp_path, capsys, count, rest):
    arguments = {"file_path": "app.py", **{f"extra_{n:04d}": n for n in range(count)}}
    is_error, payload = _call(capsys, Headrace(str(tmp_path)), "check_file", arguments)
    assert is_error is True
    named = [f"unknown argument: extra_{n:04d} ({_takes('check_file')})" for n in range(5)]
    assert _unknown_problems(payload) == named + ([rest] if rest else [])
    assert len(payload["error"]) < 1000
