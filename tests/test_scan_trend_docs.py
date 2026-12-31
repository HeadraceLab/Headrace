"""The documents describe the size trend snapshots: headrace trend in the GUIDE command table and the API command
list, scan_trend in the GUIDE tool table, history.jsonl under "Caching and scanning", the headrace.trend functions in
docs/API.md, an Added entry in the CHANGELOG, and every tool count the documents state equals the number of tools.
The number of templates that README.md and the guide state equals the number of templates of headrace init."""
import re
from pathlib import Path

import _changelog
from headrace.rule_ui import RuleUI
from headrace.tools import get_all_tools

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "README.md").read_text(encoding="utf-8")
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
AGENTS = (ROOT / "docs" / "AGENTS.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
MCP_JSON = (ROOT / ".mcp.json").read_text(encoding="utf-8")
TOOL_COUNT = re.compile(r"\b(\d+) (?:MCP )?tool(?:s| objects)\b")
TEMPLATE_COUNT = re.compile(r"\b(\d+) templates\b")


def _section(text: str, heading: str) -> str:
    start = text.index(f"\n{heading}\n")
    level = heading.split(" ")[0]
    rest = text[start + len(heading) + 2:]
    end = re.search(rf"\n#{{1,{len(level)}}} ", rest)
    return rest[:end.start()] if end else rest


def test_every_stated_tool_count_matches_the_tools():
    count = len(get_all_tools())
    assert count == 27
    for name, text in (("README.md", PAGE), ("docs/GUIDE.md", README), ("docs/API.md", API),
                       ("docs/AGENTS.md", AGENTS), (".mcp.json", MCP_JSON)):
        stated = TOOL_COUNT.findall(text)
        assert stated, name
        assert {int(n) for n in stated} == {count}, (name, stated)


def test_every_stated_template_count_matches_the_templates():
    count = len(RuleUI.TEMPLATES)
    for name, text in (("README.md", PAGE), ("docs/GUIDE.md", README)):
        stated = TEMPLATE_COUNT.findall(text)
        assert stated, name
        assert {int(n) for n in stated} == {count}, (name, stated)


def test_agents_link_reaches_the_tool_list_heading():
    count = len(get_all_tools())
    assert f"### Tool list ({count} tools)" in README
    assert f'see "Tool list ({count} tools)" under "MCP server" in the Headrace docs/GUIDE.md' in AGENTS


def test_readme_command_table_lists_trend():
    table = _section(README, "## Command line")
    row = next(line for line in table.splitlines() if line.startswith("| `trend [path]`"))
    assert "`--format/-f text\\|json`" in row and "`--limit`" in row and "10" in row
    assert "headrace trend" in table


def test_readme_reference_tool_table_lists_scan_trend():
    table = _section(README, "### Tool list (27 tools)")
    row = next(line for line in table.splitlines() if line.startswith("| `scan_trend`"))
    assert "`limit`" in row and "history.jsonl" in row


def test_readme_caching_section_describes_the_history():
    section = _section(README, "## Caching and scanning")
    assert "`history.jsonl`" in section and "200" in section and "HEADRACE_AUTO_SENSING" in section


def test_api_documents_the_trend_module():
    assert "## Size trend (`headrace.trend`)" in API
    section = _section(API, "## Size trend (`headrace.trend`)")
    for name in ("build_snapshot", "append_snapshot", "read_history", "trend_report", "format_trend",
                 "HISTORY_LIMIT", "DEFAULT_LIMIT", "MAX_HISTORY_BYTES"):
        assert name in section, name
    assert "headrace trend" in _section(API, "## Command line")


def test_changelog_adds_the_trend():
    added = _changelog.subsection("internal 0.1.1", "Added")
    entry = next(line for line in added.splitlines() if "headrace trend" in line)
    assert "`scan_trend`" in entry and "history.jsonl" in entry
