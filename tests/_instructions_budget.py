"""The one way the tests say the limit of the MCP instructions (the designer's answer 9 of 2026-12-05, which replaces
his answer 5 B of 2026-12-03 on how the path is shown; queue AZ13-5).

The instructions name the project directory once, at the fixed width mcp_sections.PATH_WIDTH: whole when it is no
longer, else as its trailing part (mcp_sections.at_width), between single quotes as a value is (the designer's answer
to question 4 of 2026-12-17); inside the budget (mcp_server.INSTRUCTIONS_MAX_CHARS) it counts at that width whatever
its own length, its two quotes beside it, and the rest of the text counts as it is. So a test compares
budgeted_length(text, directory), never len(text), with the limit as mcp_server holds it at the comparison (some
tests set a smaller one). How the directory is counted is said here and nowhere else in the tests.
"""
from headrace import mcp_sections

# The width the directory counts at inside the budget, whatever its own length: the program's one number, read here
DIRECTORY_CHARS = mcp_sections.PATH_WIDTH


def budgeted_length(text: str, directory) -> int:
    """The length of the instructions as the budget counts it: the directory, as mcp_sections.path_shown names it
    (looked up at the call, so a test that sets path_shown is followed) and at_width shows it, stands in the text
    between its quotes and counts at mcp_sections.PATH_WIDTH characters and the two quotes. That it stands there once is the instructions' own sentence, held
    where a test names it (tests/test_project_binding_visible.py, tests/test_mcp_client_roots.py): a test's stand-in
    directory of two characters may occur elsewhere in the text"""
    shown = mcp_sections._directory(directory)  # as the instructions write it: quoted, a quote of its name doubled
    assert shown in text, (shown, text)
    return len(text) - len(shown) + DIRECTORY_CHARS + len("''")
