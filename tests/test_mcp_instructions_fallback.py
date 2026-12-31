"""The fallback of the MCP instructions, "the rules of this project could not be read for this summary" (L3 of the
review of mcp-13): the path is at the fixed width there too (mcp_sections.PATH_WIDTH; a longer path shown as its
trailing part, the designer's answer 9 of 2026-12-05), so a long path never cuts the workflow sentence."""
import pytest

from headrace import Headrace, mcp_sections, mcp_server


@pytest.mark.parametrize("roots", [False, True], ids=["plain", "roots"])
def test_a_long_path_never_cuts_the_fallback(tmp_path, monkeypatch, roots):
    """The review's reproduction: the summary's lines made to raise (mcp_server._instruction_lines, which every text of
    the instructions is made from, whatever fits them to the budget) and a path of 1,300 characters"""
    path = "/" + "d" * 1299
    monkeypatch.setattr(mcp_sections, "path_shown", lambda project_path, text=path: text)

    def broken(*args, **kwargs):
        raise TypeError("no rules to summarize")
    monkeypatch.setattr(mcp_server, "_instruction_lines", broken)
    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    text = mcp_server.server_instructions(Headrace(str(tmp_path)), roots)
    assert text.endswith("explain_violation to understand a violation."), text[-80:]
    assert mcp_sections.at_width(path) in text and len(text) <= mcp_server.INSTRUCTIONS_MAX_CHARS, len(text)
