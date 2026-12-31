"""The generator of the schema of a tool's result (headrace.core_result_schema; step 3 of the design of the tools' result
schemas): one schema per tool that checks, from the result table alone, required exactly where the table says a key is
always there, open as the lead's ruling L5 wants it, and with no field, key or tool named in the generator."""
import ast
from pathlib import Path

import pytest

from headrace.core_result_fields import BY_PATH, ENTRY_POINTS, OWN_KEYS
from headrace.core_result_schema import result_schema, tools_with_a_result
from headrace.json_schema_subset import errors

SOURCE = Path(__file__).resolve().parent.parent / "src" / "headrace" / "core_result_schema.py"
_NINE = ["file", "risk_score", "go_ahead", "risk_level", "summary", "violations", "skipped_checks", "thresholds",
         "score_points", "skips", "skips_count",  # (the records of cuts and their count, design K3)
         "skipped_checks_count"]  # (the count of the notes, the designer's answer 21 (a) of 2026-12-22)
# The keys present in every answer that is no error (the design's acceptance data, part 2): exactly these are required
REQUIRED = {
    "check_file": _NINE, "check_new_code": _NINE,
    "pre_flight_check": _NINE + ["violations_count", "recommendations"],
    "enforcement_check": _NINE + ["passed", "message", "action_taken"],
    "check_naming": ["violations_count", "violations", "skipped_checks", "skipped_checks_count", "skips",
                     "skips_count"],
    "check_dependency": ["source", "target", "source_layer", "target_layer", "is_forbidden", "recommendation"],
    "safe_write": ["success", "message", "risk_score", "action", "score_points", "skipped_checks", "check", "skips",
                   "skips_count", "skipped_checks_count"],
    "check_project": ["file", "risk_score", "go_ahead", "summary", "skipped_checks", "skipped_checks_count", "skips",
                      "skips_count",
                      "thresholds", "risk_level",
                      "files", "unread_sources", "files_checked", "files_not_checked", "analysis_modes",
                      "detail"],  # in every answer since the designer's entry 9 (A) (queue row AZ13-9)
}


def test_the_tools_with_a_result_are_the_eight_that_check():
    assert sorted(tools_with_a_result()) == sorted(REQUIRED)


@pytest.mark.parametrize("tool", sorted(REQUIRED))
def test_each_schema_requires_exactly_the_keys_always_there(tool):
    """Mutant: a slot of MAY_BE_ABSENT read as present always (block_reason required), or risk_score made optional"""
    assert sorted(result_schema(tool)["required"]) == sorted(REQUIRED[tool])


def test_a_write_s_check_requires_the_twelve_keys_of_enforcement_check():
    check = result_schema("safe_write")["properties"]["check"]
    assert sorted(check["required"]) == sorted(REQUIRED["enforcement_check"])


def test_check_dependency_s_schema_is_its_rows():
    """The design's example (part 1), less the keys the server adds after the serialiser (step 6)"""
    string = {"type": "string"}
    assert result_schema("check_dependency") == {
        "type": "object",
        "properties": {"source": string, "target": string, "source_layer": string, "target_layer": string,
                       "is_forbidden": {"type": "boolean"}, "recommendation": string, "summary": string,
                       "skipped_checks": {"type": "array", "items": string},
                       # the notes' count and bound (the designer's answer 21 (a) of 2026-12-22)
                       "skipped_checks_count": {"type": "integer"}, "skipped_checks_omitted": string,
                       # the records of cuts, their count and the bound (design K3)
                       "skips": result_schema("check_file")["properties"]["skips"], "skips_count": {"type": "integer"},
                       "skips_omitted": string, "risk_level": string},
        "required": REQUIRED["check_dependency"]}


def test_a_tool_without_a_result_row_has_no_schema():
    assert result_schema("scan_project") is None and result_schema("enforcement_status") is None


def _nodes(node):
    yield node
    for child in list(node.get("properties", {}).values()) + [node.get(key) for key in ("items", "additionalProperties")]:
        if isinstance(child, dict):
            yield from _nodes(child)


@pytest.mark.parametrize("tool", sorted(REQUIRED))
def test_each_schema_is_open_and_of_the_subset(tool):
    """The root holds type, properties and required only; no enum, no additionalProperties false, no bounds (L5)"""
    schema = result_schema(tool)
    assert set(schema) == {"type", "properties", "required"} and schema["type"] == "object"
    errors({}, schema)  # SchemaError for a keyword outside the program's subset
    for node in _nodes(schema):
        assert not {"enum", "minimum", "description"} & set(node) and node.get("additionalProperties") is not False


def test_the_partial_tool_declares_only_the_rows_it_returns():
    """check_naming's violations have the keys PARTIAL_RETURNS names (the prototype declared three it never gives)"""
    items = result_schema("check_naming")["properties"]["violations"]["items"]["properties"]
    assert set(items) == {"type", "severity", "message", "line", "file", "suggestion", "rule_id", "rule_source"}


def test_the_fields_typed_by_scope_take_their_scope_s_kind():
    file_opinion = result_schema("check_file")["properties"]["second_opinion"]["properties"]["decides"]
    directory = result_schema("check_project")["properties"]
    assert file_opinion == {"type": "boolean"}
    assert directory["second_opinion"]["properties"]["decides"] == {"type": "integer"}
    assert directory["baseline"]["properties"]["moved_from"]["type"] == "object"
    assert "by_family" in directory["thresholds"]["properties"] and "sources" not in directory["thresholds"]["properties"]
    limits = directory["thresholds"]["properties"]["by_family"]["additionalProperties"]["properties"]
    assert {"max_file_lines", "max_nesting", "sources"} <= set(limits) and "source" not in limits


def test_the_generator_names_no_field_no_key_and_no_tool():
    """A row added to the table is in the schema without an edit to the generator (class A)"""
    from headrace.tools.argument_rows import TOOLS
    named = set(BY_PATH) | set(OWN_KEYS) | {entry.name for entry in ENTRY_POINTS} | {tool.name for tool in TOOLS}
    constants = {node.value for node in ast.walk(ast.parse(SOURCE.read_text(encoding="utf-8")))
                 if isinstance(node, ast.Constant) and isinstance(node.value, str)}
    assert sorted(constants & named - {"error"}) == []  # the one own key a layout of an error names (part 2)
