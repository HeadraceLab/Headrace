"""Finding k1c2-1: a switch's level that a language family sets apart from the shared level is the level the
switches line of the MCP instructions states, with what it means for the verdict (design K1, line C; the designer's
answer 4 of 2026-12-19). forbidden_patterns.severity may be set per language (config_keys, column L): in a Python
project whose shared level is error and whose python rules say warning, every finding is a warning, and the line
must not say "at level error: each finding blocks" (nor the reverse). The level a family sets is stated in the line
whether it comes from the languages section or from a family file."""
import pytest

from headrace import Headrace
from headrace.mcp_server import server_instructions
from test_k1_sentences import DANGER, _clause, _project

SHARED = "forbidden_patterns:\n  dangerous_calls: true\n  severity: {}\n"
IN_SECTION = "languages:\n  python:\n    forbidden_patterns:\n      severity: {}\n"
FAMILY_FILE = "forbidden_patterns:\n  severity: {}\n"


@pytest.mark.parametrize("place", ["languages section", "family file"])
@pytest.mark.parametrize("shared, family", [("error", "warning"), ("warning", "error")])
def test_the_switches_line_states_the_level_the_family_sets(tmp_path, place, shared, family):
    rules = SHARED.format(shared) + (IN_SECTION.format(family) if place == "languages section" else "")
    root = _project(tmp_path / "p", rules)
    if place == "family file":
        (root / ".headrace" / "rules.python.yaml").write_text(FAMILY_FILE.format(family), encoding="utf-8")
    guard = Headrace(str(root))
    text = server_instructions(guard)
    assert f"{DANGER}: {_clause(family, guard.go_ahead_threshold)}" in text, text
    assert f"{DANGER}: {_clause(shared, guard.go_ahead_threshold)}" not in text, text
