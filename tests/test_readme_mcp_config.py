"""The GUIDE's MCP client configurations start the server by an absolute path (E2E P-001).

An MCP client starts the server with its own environment, which need not hold the installation's bin directory on
PATH (a GUI-launched app gets the system's default PATH), so every client configuration block of the GUIDE writes
`headrace-mcp` as an absolute path, and the section says how to find it: `headrace init` prints it, `command -v headrace-mcp`
on macOS and Linux, `where headrace-mcp` on Windows.
"""
import json
import re
from pathlib import Path

import _changelog

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
JSON_BLOCK = re.compile(r"^```json\n(.*?)^```", re.S | re.M)
PLACEHOLDER = "/absolute/path/to/"


def _section(title):
    m = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^#{{1,2}} |\Z)", README, re.S | re.M)
    assert m, title
    return m.group(1)


def _servers(text):
    """The server entries of the MCP client configuration blocks in text: (client shape, entry)"""
    found = []
    for block in JSON_BLOCK.findall(text):
        data = json.loads(block)
        if not isinstance(data, dict):
            continue
        found += [("mcpServers", entry) for entry in data.get("mcpServers", {}).values()]
        found += [("mcp", entry) for entry in data.get("mcp", {}).values()]
    return found


def _command(shape, entry):
    """The program a client starts: the command of an mcpServers entry, the first item of an OpenCode command list"""
    return entry["command"] if shape == "mcpServers" else entry["command"][0]


def test_every_client_configuration_block_starts_the_server_by_an_absolute_path():
    """Mutant: the GUIDE block writes the bare "command": "headrace-mcp" (the text at 79fd735a)"""
    servers = _servers(README)
    assert servers, "the GUIDE has an MCP client configuration block"
    for shape, entry in servers:
        assert _command(shape, entry).startswith(PLACEHOLDER), (shape, entry)


def test_the_section_says_how_to_find_the_absolute_path():
    section = _section("MCP server and AI agents")
    assert "`command -v headrace-mcp`" in section and "`where headrace-mcp`" in section
    assert "`headrace init`" in section
    assert '"command": "/absolute/path/to/headrace-mcp"' in section


def test_the_reference_section_configures_the_absolute_path():
    section = _section("MCP server")
    assert "configure the absolute path of the `headrace-mcp` command" in section


def test_the_finder_sees_the_bare_command_of_the_old_block():
    """The guard itself: the block of 79fd735a is found and has no absolute command"""
    old = '```json\n{\n  "mcpServers": {\n    "headrace": {\n      "command": "headrace-mcp"\n    }\n  }\n}\n```\n'
    assert [_command(*s) for s in _servers(old)] == ["headrace-mcp"]


def test_the_section_gives_the_opencode_configuration_beside_the_mcp_servers_one():
    """OpenCode reads `mcp` from opencode.json, ignores an `mcpServers` key without a message, and wants the command as
    a list, the environment as `environment` and a `type` (E2E P-004). Mutant: the GUIDE has the mcpServers block
    only (the text at 79fd735a)"""
    section = _section("MCP server and AI agents")
    opencode = [entry for shape, entry in _servers(section) if shape == "mcp"]
    assert opencode == [{"type": "local", "command": ["/absolute/path/to/headrace-mcp"],
                         "environment": {"HEADRACE_PROJECT": "/absolute/path/to/your/project"}, "enabled": True}]
    assert "`opencode.json`" in section
    assert section.index('"mcpServers"') < section.index('"mcp": {')


def test_the_uvx_form_names_the_checkout_by_its_absolute_path():
    """uv resolves `--from "."` against the working directory, which for an MCP client is not the checkout, so the
    quick start and the client configuration name the checkout by its absolute path (E2E P-007). Mutant: the quick
    start keeps `uvx --from ".[tree-sitter]"` (the text at 79fd735a)"""
    assert 'uvx --from "/absolute/path/to/headrace[tree-sitter]" headrace-mcp' in _section("Quick start")
    assert not re.search(r"uvx --from [\"']?\.", README), "a uvx --from relative to the working directory"
    uvx = [entry for shape, entry in _servers(_section("MCP server and AI agents"))
           if shape == "mcpServers" and entry["command"].endswith("/uvx")]
    assert uvx == [{"command": "/absolute/path/to/uvx",
                    "args": ["--from", "/absolute/path/to/headrace[tree-sitter]", "headrace-mcp"],
                    "env": {"HEADRACE_PROJECT": "/absolute/path/to/your/project"}}]


AGENTS = (ROOT / "docs" / "AGENTS.md").read_text(encoding="utf-8")


def test_after_the_configuration_blocks_the_section_says_to_confirm_the_connection():
    """A client that cannot start the server leaves the agent without the Headrace tools and says nothing, so after the
    configuration blocks the section asks to confirm that the client lists the server as connected, with the list
    command of each client it configures, and says that the Git hooks stop the change at commit time all the same
    (E2E P-001, P-004; review R3). Mutant: the section goes from the configuration blocks to the tool table (the text
    at 992f53e4)"""
    section = _section("MCP server and AI agents")
    after_blocks = section[section.rindex("```"):section.index("The server provides")]
    assert "`claude mcp list`" in after_blocks and "`opencode mcp list`" in after_blocks
    assert "lists the server as connected" in after_blocks
    assert "the Git hooks" in after_blocks and "at commit time" in after_blocks


def test_agents_md_names_the_sections_it_refers_to_without_links():
    """docs/AGENTS.md is copied into a project's agent instructions, where a link relative to Headrace's docs/ points
    above the project (the agents rerun after ee8bcd63): it names the sections of the Headrace GUIDE and CONFIG.md it
    refers to, each a heading there, and holds no link. Mutant: the first reference kept as the link
    ../README.md#mcp-server"""
    assert "](" not in AGENTS
    config = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    for reference, heading, text in (
            ('see "MCP server and AI agents" in the Headrace README', "## MCP server and AI agents", README),
            ('see "Pre-write check and `safe_write`" in the Headrace docs/GUIDE.md', "## Pre-write check and `safe_write`", README),
            ('see "Tool list (27 tools)" under "MCP server" in the Headrace docs/GUIDE.md', "### Tool list (27 tools)", README),
            ('see "8. Enforcement layer configuration (`enforcement.json`)" in the Headrace CONFIG.md',
             "## 8. Enforcement layer configuration (`enforcement.json`)", config)):
        assert reference in AGENTS, reference
        assert f"\n{heading}\n" in text, heading


def test_agents_md_says_to_stop_and_tell_the_user_when_the_tools_are_missing():
    """docs/AGENTS.md, which projects copy into their agent instructions, tells the agent what to do in a session
    without the Headrace tools: say so, and write nothing (E2E P-001; review R3). Mutant: "Things not to do" keeps its
    four items (the text at 992f53e4)"""
    rules = AGENTS[AGENTS.index("## Things not to do"):AGENTS.index("## Common tools")]
    item = [line for line in rules.splitlines() if "Headrace tools" in line]
    assert len(item) == 1, rules
    assert "do not write" in item[0].lower() and "tell the user" in item[0]


def test_the_reference_section_points_to_the_install_step_for_everyday_use():
    """A bare `pip install .` is refused by a Python managed by the operating system or Homebrew (E2E P-008), and the
    Install step gives pipx, uv tool, or pip in a virtual environment (review R10, F10, F15, F26). Mutant: the section
    keeps "install Headrace with `pip install .`" (the text at 992f53e4)"""
    section = _section("MCP server")
    assert "`pip install .`" not in section
    assert 'For everyday use, install Headrace as in "1. Install" under "Quick start"' in section


def test_the_reference_section_names_both_placeholder_paths():
    """The examples under "MCP server and AI agents" write the command and HEADRACE_PROJECT as placeholder paths, and the
    reference says to replace both with absolute paths (review F15; review leftover 2). Mutant: the section keeps
    "Replace the placeholder value of `HEADRACE_PROJECT`" alone (the text at ca72096f)"""
    for shape, entry in _servers(_section("MCP server and AI agents")):
        env = entry["env"] if shape == "mcpServers" else entry["environment"]
        assert _command(shape, entry).startswith(PLACEHOLDER) and env["HEADRACE_PROJECT"].startswith(PLACEHOLDER)
    section = _section("MCP server")
    assert "Replace the placeholder value of `HEADRACE_PROJECT`" not in section
    assert ("The command and `HEADRACE_PROJECT` in its examples are placeholder paths; replace both with absolute paths: "
            "the command with the path of `headrace-mcp`") in section
    assert "and `HEADRACE_PROJECT` with the path of the project being checked." in section
    unreleased = _changelog.since("internal 0.1.1")
    assert ("the MCP server reference says that the command and `HEADRACE_PROJECT` of these configurations are "
            "placeholder paths to replace with absolute ones") in unreleased
