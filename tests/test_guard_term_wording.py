"""User-facing text refers to this tool with consistent wording: block messages, the reasons
for refusing protected locations, the import note, MCP tool descriptions, and the command-line and package summaries
use wording such as "check does not pass", "this tool" and "Headrace instance"; the block message quoted in the CHANGELOG
matches the code.

The messages and package summary asserted below are quoted verbatim, as the program prints them; the module,
class and function docstrings are English and are checked for that."""
import os
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

import headrace
from headrace import guard, mcp_server, sync, tools
from headrace.enforcement import CONFIG_AREA, GUARD_AREA, EnforcementLayer
from headrace.tools.enforcement_tools import get_enforcement_tools
from headrace.tools.sync_tools import get_sync_tools

ROOT = Path(__file__).resolve().parents[1]
CJK = re.compile(r"[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")


def _result(score, go_ahead=True, severities=()):
    return SimpleNamespace(risk_score=score, go_ahead=go_ahead,
                           violations=[SimpleNamespace(severity=s) for s in severities])


def test_block_reasons_say_check_not_passed():
    assert EnforcementLayer._block_reason(_result(70, severities=("error",)), []) == (
        "go_ahead", "check does not pass (error-level violations exist): risk 70/100")
    assert EnforcementLayer._block_reason(_result(65, go_ahead=False), []) == (
        "go_ahead", "check does not pass (risk score not below the pass threshold): risk 65/100")


def test_protected_location_messages_name_this_tool(tmp_path):
    assert EnforcementLayer._area_message(GUARD_AREA, "a.py") == (
        "refusing to write to this tool's configuration and cache directory: a.py "
        "(the location .headrace/ points to can only be changed by hand)")
    assert EnforcementLayer._area_message(CONFIG_AREA, "rules.py") == (
        "refusing to write to the rules file this tool is using: rules.py (can only be changed by hand)")
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    root_abs, root_real = Path(os.path.abspath(root)), root.resolve()
    layer = EnforcementLayer(str(root))
    reason = layer._protected_reason(root_abs, root_real, root_real / ".headrace" / "x.py", (".headrace", "x.py"),
                                     None, ".headrace/x.py")
    assert reason == (
        "refusing to write to this tool's configuration and cache directory: .headrace/x.py (.headrace/ can only be changed by hand)")


def test_import_note_and_tool_descriptions():
    assert sync.IMPORT_NOTE == ("import only reports the size of the external graph and does not change the analysis results "
                                "(rule checks always use this tool's own scan)")
    descriptions = {t.get_tool_name(): t.get_tool_schema()["description"]
                    for t in [*get_sync_tools(), *get_enforcement_tools()]}
    # The read tools also name format_note (review of the R0 batch, finding F-L1)
    assert descriptions["sync_import"].endswith("; read-only, does not change this tool's analysis results; the answer "
                                                "carries format_note when the file is Headrace's in a format this "
                                                "Headrace does not read")
    assert descriptions["sync_auto"] == (
        "Exports the latest scan results to .headrace/graph.json; when the external graph.json has been updated, also "
        "reads it and reports its size (read-only, does not change this tool's analysis results); the answer carries "
        "format_note when the file is Headrace's in a format this Headrace does not read")
    assert "executables, and the configuration of Git and of this tool are not written" in descriptions["safe_write"]
    assert descriptions["enforcement_config"] == (
        "Shows the enforcement layer configuration (read-only; rules can only be changed by hand in "
        ".headrace/enforcement.json)")


def test_package_description():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^description = "A lightweight code architecture checker that does not depend on Git history, with a command line and an MCP server"$', text, re.M)


@pytest.mark.parametrize("module", [headrace, guard, mcp_server, tools], ids=lambda m: m.__name__)
def test_module_docstrings_describe_the_tool_in_english(module):
    """The package, main module, MCP server and tool package docstrings say what the module is, in English."""
    doc = module.__doc__ or ""
    assert "code architecture checker" in doc or "MCP" in doc, doc
    assert not CJK.search(doc), f"the docstring of {module.__name__} is not in English: {doc}"


def test_main_class_and_server_main_docstrings_are_english():
    assert guard.Headrace.__doc__ == "A lightweight code architecture checker"
    assert mcp_server.main.__doc__ == "MCP server entry point"


def test_changelog_quotes_the_actual_block_message():
    text = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    line = next(item for item in text.splitlines() if "block message is" in item)
    quoted = re.search(r'block message is "([^("]+) \(\.\.\.\)"', line).group(1)
    _, message = EnforcementLayer._block_reason(_result(70, severities=("error",)), [])
    assert quoted == "check does not pass"
    assert message.startswith(quoted + " (")
