"""The data tools' note of a rules file that cannot be loaded, unit by unit (headrace.mcp_notes; stream
rules-unloadable): only the nine data tools, never an error answer, last, added to notes a tool already gives."""
from types import SimpleNamespace

from headrace.core_rules_file import Unloaded, finding
from headrace.mcp_notes import DATA_TOOLS, with_unloaded_note

GUARD = SimpleNamespace(_checker=SimpleNamespace(rules_unloadable=Unloaded(".headrace/rules.yaml", "Permission denied")))
WORDS = finding(GUARD._checker.rules_unloadable).message


def test_the_nine_data_tools():
    assert DATA_TOOLS == {"check_naming", "check_dependency", "suggest_refactoring", "analyze_architecture",
                          "dependency_report", "scan_project", "visualize_dependencies", "visualize_cycles",
                          "generate_rules"}


def test_the_note_is_last_and_added_to_notes_given():
    assert list(with_unloaded_note("scan_project", GUARD, {"a": 1, "b": 2})) == ["a", "b", "notes"]
    # generate_rules says the file itself, its name quoted in the MCP answer (design K12, line Q): no second copy
    assert with_unloaded_note("generate_rules", GUARD, {"notes": ["own"], "x": 1}) == {"notes": ["own"], "x": 1}
    assert with_unloaded_note("check_naming", GUARD, {"notes": ["own"], "x": 1}) == {"x": 1, "notes": ["own", WORDS]}


def test_no_note_for_another_tool_an_error_or_rules_that_load():
    assert with_unloaded_note("check_file", GUARD, {"a": 1}) == {"a": 1}
    assert with_unloaded_note("scan_project", GUARD, {"error": "x"}) == {"error": "x"}
    loaded = SimpleNamespace(_checker=SimpleNamespace(rules_unloadable=None))
    assert with_unloaded_note("scan_project", loaded, {"a": 1}) == {"a": 1}


def test_a_session_s_guard_marks_its_rules_file():
    from headrace.mcp_notes import in_session
    guard = SimpleNamespace(_checker=SimpleNamespace(rules_unloadable=Unloaded("r", "x")))
    assert in_session(guard) is guard and guard._checker.rules_unloadable.session is True
    loaded = SimpleNamespace(_checker=SimpleNamespace(rules_unloadable=None))
    assert in_session(loaded)._checker.rules_unloadable is None
