"""openWorldHint, derived so that it is true of each tool (the lead's ruling H-D, queue row HC-1): the specification's
default for a missing hint is true ("may interact with an open world of external entities"), so every tool declares
it, in the one place that makes the hints (tools.argument_kinds.Tool.annotations), to every protocol version as the
other hints go (ruling L3):

- false for a tool whose reach is the project's files and this machine;
- true for a tool that may start a program the rules name (the second opinion: a tool with a verdict entry point of
  the result table, Tool.may_start_a_program, which tests/test_second_opinion_entry_points.py ties to the code path
  that starts the program) in a server process where external commands are enabled (an item of
  HEADRACE_EXTERNAL_COMMANDS consents to a command of a project directory: core_second_opinion_host.enabled_projects);
  false for it otherwise.

The ground the false stands on is held by a scan of the package's syntax trees (test_no_module_opens_a_network_
connection): no module imports a module that opens a network connection, but for three named allowances. What it
cannot see: a program started by subprocess that is a network client (git, for instance, is started with local
subcommands in several modules, not through one runner, so its subcommands are not scanned)."""
import ast
from pathlib import Path

import pytest

from headrace import core_second_opinion_host as host
from headrace.tools.argument_rows import TOOLS

SRC = Path(__file__).resolve().parent.parent / "src" / "headrace"
OPINION_TOOLS = ("check_file", "check_new_code", "pre_flight_check", "enforcement_check", "safe_write", "check_project")


def _hints():
    return {tool.name: tool.annotations() for tool in TOOLS}


def test_the_tools_that_may_start_a_program_are_those_with_a_verdict_entry_point():
    """The property is derived from the result table: a tool whose MCP entry point (mcp.<tool>, mcp.<tool>.<form>) is
    a verdict asks the second opinion. Mutant: the property typed for one tool"""
    from headrace.core_result_fields import ENTRY_POINTS, VERDICT
    verdicts = {entry.name[4:].split(".")[0] for entry in ENTRY_POINTS
                if entry.name.startswith("mcp.") and entry.kind == VERDICT}
    assert {tool.name for tool in TOOLS if tool.may_start_a_program()} == verdicts == set(OPINION_TOOLS)


def test_with_external_commands_not_enabled_every_tool_declares_a_closed_world(monkeypatch):
    """The default: no program the rules name can run, so every tool's reach is the project and this machine"""
    monkeypatch.delenv(host.ENV, raising=False)
    assert {name: hints["openWorldHint"] for name, hints in _hints().items()} == {tool.name: False for tool in TOOLS}


@pytest.mark.parametrize("tool", OPINION_TOOLS + ("check_naming",))
@pytest.mark.parametrize("enabled", [False, True], ids=["not enabled", "enabled"])
def test_a_cell_per_state_for_each_tool_that_may_start_a_program_and_one_that_may_not(tool, enabled, tmp_path,
                                                                                      monkeypatch):
    """Mutant: the hint ignores the host's consent"""
    if enabled:  # an item that consents to a command (design K9, line A: a bare directory consents to none)
        monkeypatch.setenv(host.ENV, f"{tmp_path}=sha256:{'0' * 64}")
    else:
        monkeypatch.delenv(host.ENV, raising=False)
    assert _hints()[tool]["openWorldHint"] is (enabled and tool in OPINION_TOOLS)


def test_a_value_that_enables_no_project_leaves_the_world_closed(monkeypatch, tmp_path):
    host.reset()
    monkeypatch.setenv(host.ENV, f"1{__import__('os').pathsep}{tmp_path / 'missing'}")
    assert not any(hints["openWorldHint"] for hints in _hints().values())
    host.reset()


def test_the_hint_follows_the_two_others_and_reaches_every_version():
    from headrace.mcp_answer import listed
    from headrace.tools import get_all_tools
    registry = {tool.get_name(): tool for tool in get_all_tools()}
    for version in ("2025-06-18", "2025-03-26", "2024-11-05", None):
        for entry in listed(registry, version):
            assert list(entry["annotations"]) == ["readOnlyHint", "destructiveHint", "openWorldHint"], entry["name"]


# ---------- The ground of the false: no module opens a network connection ----------

NETWORK_MODULES = {"socket", "urllib", "http", "ssl", "ftplib", "smtplib", "requests", "httpx", "aiohttp", "urllib3",
                   "imaplib", "poplib", "telnetlib", "nntplib", "xmlrpc", "socketserver", "websockets", "asyncio"}
# The named allowances, each with its reason (the lead's answer on the scan of main)
ALLOWED_MODULES = {"urllib.parse": "parses a URL; it opens no connection (a root's file: URI, a SARIF location)"}
ALLOWED_ATTRIBUTES = {("urllib.request", "url2pathname"): "turns a file: URL's path into a local path; it opens nothing"}
# A module imported by a name that is no constant: only the grammar packages of the tree-sitter table
DYNAMIC_IMPORTS = {"tree_sitter_parser.py": "imports the grammar packages of TS_LANGUAGE_PACKS, a fixed table"}


def _network(module: str) -> bool:
    return module.split(".")[0] in NETWORK_MODULES and module not in ALLOWED_MODULES


def _found(path: Path):
    """(line, what) of every import, attribute use and dynamic import of the file that may open a connection"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from ((node.lineno, f"import {alias.name}") for alias in node.names
                        if _network(alias.name) and alias.name != "urllib.request")
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module and _network(node.module):
            yield from ((node.lineno, f"from {node.module} import {alias.name}") for alias in node.names
                        if (node.module, alias.name) not in ALLOWED_ATTRIBUTES)
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Attribute) and isinstance(
                node.value.value, ast.Name) and f"{node.value.value.id}.{node.value.attr}" == "urllib.request" and (
                "urllib.request", node.attr) not in ALLOWED_ATTRIBUTES:
            yield node.lineno, f"urllib.request.{node.attr}"
        elif isinstance(node, ast.Call):
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if name in ("import_module", "__import__") and node.args:
                first = node.args[0]
                if not isinstance(first, ast.Constant):
                    if path.name not in DYNAMIC_IMPORTS:
                        yield node.lineno, f"{name}(<a name that is no constant>)"
                elif _network(str(first.value)):
                    yield node.lineno, f"{name}({first.value!r})"


def test_no_module_opens_a_network_connection():
    """Mutant: a module imports socket"""
    found = [f"{path.relative_to(SRC)}:{line}: {what}" for path in sorted(SRC.rglob("*.py")) for line, what in
             _found(path)]
    assert found == []


@pytest.mark.parametrize("text, caught", [
    ("import socket\n", True), ("from http import client\n", True),
    ("import urllib.request\nurllib.request.urlopen('x')\n", True),
    ("from urllib.request import urlopen\n", True), ("import importlib\nimportlib.import_module('ssl')\n", True),
    ("import importlib\nimportlib.import_module(name)\n", True), ("import requests\n", True),
    ("import urllib.parse\n", False), ("from urllib.request import url2pathname\n", False),
    ("import urllib.request\nurllib.request.url2pathname('x')\n", False), ("import json\n", False),
])
def test_the_scan_sees_what_it_is_meant_to_see(text, caught, tmp_path):
    path = tmp_path / "probe.py"
    path.write_text(text, encoding="utf-8")
    assert bool(list(_found(path))) is caught
