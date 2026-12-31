"""What explain_violation says of each kind of finding (headrace.core_findings_texts, stage S2 of the structure plan):
one entry per kind of the table, each with a description and its fixes, read by the tool as they are."""
from headrace.core_findings import NAMES
from headrace.core_findings_texts import EXPLANATIONS, NEUTRAL_SHARING_FIX


def test_every_kind_of_the_table_has_a_description_and_fixes():
    assert set(EXPLANATIONS) == set(NAMES)
    for name, entry in EXPLANATIONS.items():
        assert set(entry) == {"description", "common_fixes"}, name
        assert entry["description"] and isinstance(entry["common_fixes"], list) and entry["common_fixes"], name


def test_the_order_of_the_known_types_is_that_of_before():
    """explain_violation names the types in this order (its schema and its answer to an unknown type)"""
    assert list(EXPLANATIONS) == ["naming", "dependency", "size", "duplication", "duplicate_content", "test_presence",
                                  "pattern", "unused_import", "script_structure", "implicit_global", "side_effect",
                                  "artifact_placement", "dependency_cycle",
                                  "second_opinion",  # added by the designer's answer 40, before the three of no check
                                  "parse_error", "path", "file", "rules_file"]


def test_the_neutral_sharing_fix_is_a_duplicate_name_fix_the_tool_replaces():
    from headrace.tools import explain_tools
    assert NEUTRAL_SHARING_FIX in EXPLANATIONS["duplication"]["common_fixes"]
    assert explain_tools.NEUTRAL_SHARING_FIX is NEUTRAL_SHARING_FIX


def test_the_tool_answers_with_the_texts():
    from headrace.tools.explain_tools import ExplainViolationTool
    answer = ExplainViolationTool().execute_tool(None, {"violation_type": "size", "message": "m"})
    assert answer == {"type": "size", "message": "m", "explanation": EXPLANATIONS["size"]["description"],
                      "fixes": EXPLANATIONS["size"]["common_fixes"]}
    unknown = ExplainViolationTool().execute_tool(None, {"violation_type": "nonsense", "message": ""})
    assert unknown["explanation"] == "unknown violation type; known types: " + ", ".join(EXPLANATIONS)
