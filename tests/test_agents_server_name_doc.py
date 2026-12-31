"""docs/AGENTS.md names Headrace's tools by their bare names; where it first introduces them it says that they belong to
the Headrace MCP server, that a host shows them under the name the host's own configuration gives the server, `headrace`
in the GUIDE's examples, and that this name tells them from another server's tool of the same name (ruling H2.1 of
the R0 batch, 2026-11-21, reworded after the review, finding H2-L1: a user may give the server another name). The
GUIDE's configuration gives its entry the name `headrace`, which is also the name the server reports."""
import json
import re
from pathlib import Path

from headrace.mcp_server import handle_request

ROOT = Path(__file__).resolve().parents[1]
SENTENCE = ("The tools named in this document belong to the Headrace MCP server; a host shows them under the name its own "
            "configuration gives the server, `headrace` in the examples of the README, and where it shows the tools of "
            "several servers, that name tells Headrace's tools from another server's tool of the same name.")


def _introduction() -> str:
    """The text of docs/AGENTS.md before its first section, where the server and its tools are introduced"""
    text = (ROOT / "docs" / "AGENTS.md").read_text(encoding="utf-8")
    return " ".join(text[:text.index("\n## ")].split())


def test_the_introduction_names_the_server_of_the_tools():
    assert SENTENCE in _introduction()


def test_the_name_is_the_one_the_server_reports(capsys):
    handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                    "params": {"protocolVersion": "2024-11-05"}}, None, {})
    assert json.loads(capsys.readouterr().out.strip())["result"]["serverInfo"]["name"] == "headrace"


def test_the_name_is_the_one_the_readme_configuration_gives():
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    section = readme[readme.index("## MCP server and AI agents"):readme.index("## CLI and Git hooks")]
    config = json.loads(re.search(r"```json\n(.*?)```", section, re.S).group(1))
    assert list(config["mcpServers"]) == ["headrace"]


# (the design of the second opinion, section 6 row 4: the verdict of the built-in engine)
WORKFLOW_SENTENCE = ("Headrace's check of the content comes before any other judgement of the same change, because the "
                     "verdict of its built-in engine is deterministic: the same content, in the same project with the "
                     "same rules, gets the same verdict every time.")


def test_the_workflow_puts_headrace_check_first():
    """Ruling H2.2 of the R0 batch: one sentence in "Recommended workflow", before its first step"""
    text = (ROOT / "docs" / "AGENTS.md").read_text(encoding="utf-8")
    start = text.index("\n## Recommended workflow\n")
    opening = " ".join(text[start:text.index("\n### 1. ", start)].split())
    assert WORKFLOW_SENTENCE in opening
