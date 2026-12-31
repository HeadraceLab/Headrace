"""The parts of a row of the table of tool arguments (headrace.tools.argument_kinds, stage S3)"""
from headrace.tools import argument_kinds as kinds
from headrace.tools.argument_kinds import Argument, cases, server_answers


def test_the_cases_of_each_kind():
    assert cases(kinds.PATH, False) == (kinds.WRONG_TYPE, kinds.OUTSIDE_RELATIVE, kinds.OUTSIDE_ABSOLUTE, kinds.NUL,
                                        kinds.REFUSED_NAME)
    assert cases(kinds.FILE, True) == (kinds.WRONG_TYPE, kinds.MISSING, kinds.OUTSIDE_RELATIVE, kinds.OUTSIDE_ABSOLUTE,
                                       kinds.NUL, kinds.REFUSED_NAME, kinds.DIRECTORY)
    assert cases(kinds.NAME_OR_PATH, True) == (kinds.WRONG_TYPE, kinds.MISSING, kinds.OUTSIDE_ABSOLUTE, kinds.NUL,
                                               kinds.REFUSED_NAME)
    assert cases(kinds.CHOICE, False) == (kinds.WRONG_TYPE, kinds.NOT_A_CHOICE)
    assert cases(kinds.NUMBER, False, minimum=0) == (kinds.WRONG_TYPE, kinds.BELOW)
    assert cases(kinds.NUMBER, False, minimum=1, maximum=9) == (kinds.WRONG_TYPE, kinds.BELOW, kinds.ABOVE)
    assert cases(kinds.NAMES, False, min_items=1) == (kinds.WRONG_TYPE, kinds.EMPTY)
    assert cases(kinds.NAMES, False) == cases(kinds.FLAG, False) == cases(kinds.TEXT, False) == (kinds.WRONG_TYPE,)


def test_the_server_answers_the_cases_the_schema_rules_out():
    found = server_answers(kinds.NUMBER, True, minimum=1, maximum=5)
    assert set(found) == {kinds.WRONG_TYPE, kinds.MISSING, kinds.BELOW, kinds.ABOVE}
    assert found[kinds.MISSING] == kinds.Answer(kinds.ARGUMENT_ERROR,
                                                "invalid arguments: missing required argument: {name}", kinds.SERVER)
    assert kinds.OUTSIDE_RELATIVE not in server_answers(kinds.FILE, False)


def test_a_row_s_schema_follows_its_layout():
    row = Argument("t", "n", kinds.NUMBER, "D", minimum=1, maximum=9, default=3,
                   layout=("type", "description", "default", "minimum", "maximum"))
    assert list(row.schema.items()) == [("type", "integer"), ("description", "D"), ("default", 3), ("minimum", 1),
                                        ("maximum", 9)]
    names = Argument("t", "r", kinds.NAMES, "E", min_items=1, layout=("type", "items", "minItems", "description"))
    assert names.schema == {"type": "array", "items": {"type": "string"}, "minItems": 1, "description": "E"}
    choice = Argument("t", "c", kinds.CHOICE, "C", choices=("a", "b"), default="a", layout=("type", "enum", "description"))
    assert choice.schema == {"type": "string", "enum": ["a", "b"], "description": "C"}  # a default not in the layout
    assert choice.key == "t.c" and choice.cases == (kinds.WRONG_TYPE, kinds.NOT_A_CHOICE)


def test_every_layout_key_is_a_schema_key_the_table_knows():
    from headrace.tools.argument_rows import ROWS
    for row in ROWS:
        assert set(row.layout) <= set(kinds.SCHEMA_KEYS) and len(set(row.layout)) == len(row.layout), row.key
        assert row.layout[0] == "type" and "description" in row.layout, row.key


def test_a_project_file_and_a_language_name_have_the_case_no_project_language_reads_it():
    """S0 B-7: a case of the path kinds project file and language name, not of a directory or a data file"""
    assert cases(kinds.FILE, True, path_kind=kinds.PROJECT_FILE)[-1] == kinds.NO_LANGUAGE
    assert cases(kinds.FILE, False, path_kind=kinds.LANGUAGE_NAME)[-1] == kinds.NO_LANGUAGE
    assert kinds.NO_LANGUAGE not in cases(kinds.FILE, False, path_kind=kinds.DATA_FILE)
    assert kinds.NO_LANGUAGE not in cases(kinds.PATH, False, path_kind=kinds.PROJECT_DIRECTORY)
    assert kinds.NO_LANGUAGE not in cases(kinds.FILE, True)


def _forms(tool_kind, path_kind):
    return {case: (cell.form, cell.sentence) for case, cell in kinds.path_cells(tool_kind, path_kind).items()}


def test_the_cells_of_a_path_case_follow_from_the_two_kinds():
    """The matrix of the design (section 2): a verdict tool answers in its result, a data tool with a tool error, a
    language name is never refused; a directory is the value of a project directory and the reader's own sentence of
    a data file (its row's cell, not derived)"""
    outside, invalid = kinds.OUTSIDE, kinds.INVALID_PATH
    assert _forms(kinds.VERDICT, kinds.PROJECT_FILE) == {
        kinds.OUTSIDE_RELATIVE: (kinds.PATH_VIOLATION, outside), kinds.OUTSIDE_ABSOLUTE: (kinds.PATH_VIOLATION, outside),
        kinds.NUL: (kinds.PATH_VIOLATION, invalid), kinds.REFUSED_NAME: (kinds.PATH_VIOLATION, invalid),
        kinds.DIRECTORY: (kinds.PATH_VIOLATION, kinds.A_DIRECTORY),
        kinds.NO_LANGUAGE: (kinds.NOT_CHECKED, kinds.NOT_CHECKED_MARK)}
    assert _forms(kinds.DATA, kinds.PROJECT_FILE) == {
        kinds.OUTSIDE_RELATIVE: (kinds.TOOL_ERROR, outside), kinds.OUTSIDE_ABSOLUTE: (kinds.TOOL_ERROR, outside),
        kinds.NUL: (kinds.TOOL_ERROR, invalid), kinds.REFUSED_NAME: (kinds.TOOL_ERROR, invalid),
        kinds.DIRECTORY: (kinds.TOOL_ERROR, kinds.A_DIRECTORY),
        kinds.NO_LANGUAGE: (kinds.NOT_CHECKED, kinds.NOT_CHECKED_MARK)}
    confined = {kinds.OUTSIDE_RELATIVE: (kinds.TOOL_ERROR, outside), kinds.OUTSIDE_ABSOLUTE: (kinds.TOOL_ERROR, outside),
                kinds.NUL: (kinds.TOOL_ERROR, invalid), kinds.REFUSED_NAME: (kinds.TOOL_ERROR, invalid)}
    assert _forms(kinds.DATA, kinds.PROJECT_DIRECTORY) == _forms(kinds.DATA, kinds.DATA_FILE) == confined
    named = (kinds.ACCEPTED, kinds.NAMES_CHECKED)
    assert _forms(kinds.VERDICT, kinds.LANGUAGE_NAME) == {
        kinds.OUTSIDE_RELATIVE: named, kinds.OUTSIDE_ABSOLUTE: named, kinds.NUL: named, kinds.REFUSED_NAME: named,
        kinds.DIRECTORY: (kinds.NOT_CHECKED, kinds.NOT_CHECKED_MARK),
        kinds.NO_LANGUAGE: (kinds.NOT_CHECKED, kinds.NOT_CHECKED_MARK)}
    made = {case: cell.made_by for case, cell in kinds.path_cells(kinds.DATA, kinds.DATA_FILE).items()}
    assert set(made.values()) == {kinds.RESOLVER}
