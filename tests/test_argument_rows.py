"""The table of tool arguments (headrace.tools.argument_rows, stage S3): complete, one row per argument, a cell per case,
and the lists elsewhere that name arguments held to it"""
from headrace.tools import get_all_tools
from headrace.tools import argument_kinds as kinds
from headrace.tools.argument_kinds import ACCEPTED, NO_DEFAULT, OUTSIDE_ABSOLUTE, PATH_KINDS, RESOLVER, SERVER, Argument, Tool
from headrace.tools.argument_rows import BY_KEY, BY_TOOL, ROWS, TOOLS


def test_one_tool_row_per_tool_in_the_order_of_get_all_tools():
    assert [tool.name for tool in TOOLS] == [tool.get_name() for tool in get_all_tools()]
    assert len(TOOLS) == 27 and len(ROWS) == 44 == len(BY_KEY)
    assert sum(len(rows) for rows in BY_TOOL.values()) == len(ROWS)


def test_every_row_has_a_cell_for_each_case_of_its_kind_and_no_other():
    for row in ROWS:
        assert set(row.answers) == set(row.cases), row.key
        assert all(cell.made_by for cell in row.answers.values()), row.key


def test_the_server_s_cells_are_argument_errors_and_only_those():
    for row in ROWS:
        for case, cell in row.answers.items():
            assert (cell.made_by == SERVER) == (cell.form == "argument error"), (row.key, case)


def test_a_path_row_says_what_its_value_names():
    """The path kind of each of the 18 path rows (the design's column 2); check_dependency.target, a name or a path,
    keeps its own kind and has none"""
    found = {row.key: row.path_kind for row in ROWS if row.path_kind}
    assert found == {
        **{key: kinds.PROJECT_FILE for key in (
            "check_new_code.file_path", "check_file.file_path", "pre_flight_check.file_path", "check_dependency.source",
            "enforcement_check.file_path", "safe_write.file_path")},
        **{f"{tool}.path": kinds.PROJECT_DIRECTORY for tool in (
            "scan_project", "check_project", "suggest_refactoring", "visualize_dependencies", "dependency_report")},
        **{key: kinds.DATA_FILE for key in (
            "graph_json_visualize.graph_json_path", "graph_json_cycles.graph_json_path",
            "graph_json_edge_types.graph_json_path", "sync_import.graph_json_path", "sync_export.output_path")},
        "check_naming.file_path": kinds.LANGUAGE_NAME}
    assert set(found) | {"check_dependency.target"} == {row.key for row in ROWS if row.kind in PATH_KINDS}
    assert "way" not in Argument._fields


def test_every_tool_has_a_kind():
    """The design's column 1: seven tools answer a verdict (check_project since the designer's answer 14), twenty data"""
    assert {tool.kind for tool in TOOLS} == {kinds.VERDICT, kinds.DATA}
    assert [tool.name for tool in TOOLS if tool.kind == kinds.VERDICT] == [
        "check_new_code", "check_file", "check_project", "pre_flight_check", "check_naming", "enforcement_check", "safe_write"]


# The cells a row writes over the derived ones (corrected 7.1-3): check_file's file finding for a directory (a refused
# name takes the derived path violation since the designer's answer Q12 of 2026-11-27), safe_write's refusal form (and
# its write policy for a path no project language reads), the data-file readers' directory sentences
HAND_WRITTEN = {
    "check_file.file_path": {kinds.DIRECTORY},
    "safe_write.file_path": {kinds.OUTSIDE_RELATIVE, kinds.OUTSIDE_ABSOLUTE, kinds.NUL, kinds.REFUSED_NAME,
                             kinds.DIRECTORY, kinds.NO_LANGUAGE},
    **{key: {kinds.DIRECTORY} for key in (
        "graph_json_visualize.graph_json_path", "graph_json_cycles.graph_json_path",
        "graph_json_edge_types.graph_json_path", "sync_import.graph_json_path", "sync_export.output_path")}}


def test_the_cells_of_a_path_row_are_derived_from_its_two_kinds():
    from headrace.tools.argument_rows import TOOL_BY_NAME
    for row in ROWS:
        if not row.path_kind:
            continue
        derived = kinds.path_cells(TOOL_BY_NAME[row.tool].kind, row.path_kind)
        own = {case for case in row.cases if case in derived or case in HAND_WRITTEN.get(row.key, ())
               if row.answer(case) != derived.get(case)}
        assert own == HAND_WRITTEN.get(row.key, set()), row.key


def test_every_tool_states_what_a_call_without_a_dict_gets():
    """A direct call is validated as the server validates (A-6d); the four tools that validated before A-6d still
    answer arguments that are no dict (a mapping that is no dict included) with the argument error"""
    assert "direct" not in Argument._fields and "clamped" not in Argument._fields
    assert [tool.name for tool in TOOLS if tool.refuses_no_mapping] == [
        "scan_project", "suggest_refactoring", "visualize_dependencies", "dependency_report"]


def test_the_resolver_confines_the_paths_of_the_data_tools():
    """A data tool's project file, project directory and data file (and check_dependency.target read as a path) are
    confined by the resolver; a verdict tool's path is handed to its check, a language name is never confined"""
    from headrace.tools.argument_resolver import _resolver_confines
    confined = sorted(row.key for row in ROWS if row.kind in PATH_KINDS
                      and row.answers[OUTSIDE_ABSOLUTE].made_by == RESOLVER)
    assert confined == sorted([
        "scan_project.path", "check_dependency.source", "check_dependency.target",
        "suggest_refactoring.path", "visualize_dependencies.path", "dependency_report.path",
        "graph_json_visualize.graph_json_path", "graph_json_cycles.graph_json_path",
        "graph_json_edge_types.graph_json_path", "sync_export.output_path", "sync_import.graph_json_path"])
    assert sorted(row.key for row in ROWS if _resolver_confines(row)) == [
        key for key in confined if key != "check_dependency.target"]


def test_an_accepted_cell_states_where_it_is_taken():
    accepted = {(row.key, case): cell.made_by for row in ROWS for case, cell in row.answers.items()
                if cell.form == ACCEPTED}
    assert sorted(accepted) == [("check_naming.file_path", case) for case in sorted(
        (kinds.NUL, kinds.REFUSED_NAME, kinds.OUTSIDE_ABSOLUTE, kinds.OUTSIDE_RELATIVE))]
    assert set(accepted.values()) == {kinds.NAMING_CHECKED}


def test_the_checked_file_arguments_are_those_of_the_nested_checkout_rule():
    """mcp_roots.PATH_ARGUMENTS (ruling W30), derived from the rows that say checked_file, is the list of before: the
    argument of each checking tool that names the checked file; and check_project's path, a directory or a file,
    answered by the checkout that holds it (WHOLE_PATHS, the lead's ruling P8 of 2026-11-29)"""
    from headrace.mcp_roots import PATH_ARGUMENTS, WHOLE_PATHS
    assert PATH_ARGUMENTS == {"pre_flight_check": "file_path", "check_new_code": "file_path", "check_file": "file_path",
                              "enforcement_check": "file_path", "safe_write": "file_path", "check_dependency": "source",
                              "check_project": "path"}
    assert WHOLE_PATHS == {"check_project"}


def test_a_required_argument_has_no_shown_default():
    assert not any(row.required and "default" in row.layout for row in ROWS)
    assert all(row.default is not NO_DEFAULT for row in ROWS if "default" in row.layout)


def test_the_choices_are_the_program_s_own_lists():
    from headrace.layer_graph_infer import LAYERS_FROM
    from headrace.rule_ui import RuleUI
    assert BY_KEY["generate_rules.template"].choices == tuple(template.name for template in RuleUI.TEMPLATES)
    assert BY_KEY["generate_rules.layers_from"].choices == LAYERS_FROM
    assert {row.key: row.choices_from for row in ROWS if row.choices_from} == {
        "generate_rules.template": "rule_ui.RuleUI.TEMPLATES", "generate_rules.layers_from": "layer_graph_infer.LAYERS_FROM"}


def test_each_difference_for_the_designer_is_reproduced(tmp_path):
    """Each stated difference (argument_rows.DIFFERENCES) names a fact of the rows or of the Tool rows that carries
    it, held by rows that differ in it, and gives the answers it states, through the server or in a direct call, in the
    trial project of the conformance suite"""
    import json
    from conformance.tool_arguments import PROJECT
    from conformance.tool_calls import TOOLS as CALLED, call
    from headrace import Headrace
    from headrace.tools.argument_rows import DIFFERENCES
    for rel, text in PROJECT.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    guard = Headrace(str(tmp_path))
    for difference in DIFFERENCES:
        table = ROWS if difference.attribute in Argument._fields else TOOLS
        assert difference.attribute in Argument._fields + Tool._fields, difference.what
        assert len({repr(getattr(entry, difference.attribute)) for entry in table}) >= 2, difference.what
        assert len(difference.calls) >= 2, difference.what
        for how, tool, args, holds in difference.calls:
            answer = (json.loads(call(guard, tool, args)[0]["result"]["content"][0]["text"]) if how == "server"
                      else CALLED[tool].execute(guard, args))
            texts = (str(answer.get("error", "")), json.dumps(answer, ensure_ascii=False))
            assert any(holds in text for text in texts), (difference.what, tool, args, texts[1][:300])


def test_the_default_of_a_required_argument_is_a_value_of_its_type():
    """The default of a required argument is a value of its JSON type (None only for an optional argument that the
    tool takes as no value); it is no answer, since a direct call without the argument is refused as through the
    server (A-6d), and says only that the tool reads the argument with get (a call whose arguments are no mapping
    raises what that read raises)"""
    types = {"string": str, "integer": int, "boolean": bool, "array": list}
    for row in ROWS:
        if row.required and row.default is not NO_DEFAULT:
            assert isinstance(row.default, types[row.schema["type"]]), row.key
        if row.default is None:
            assert not row.required, row.key


def test_no_difference_is_left_for_the_designer():
    """Q6: the empty string (rows b) and the backslash (row c) are read one way by kind, so no difference remains"""
    from headrace.tools.argument_rows import DIFFERENCES
    assert DIFFERENCES == ()
