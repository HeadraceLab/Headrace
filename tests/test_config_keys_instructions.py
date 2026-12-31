"""config_keys_instructions holds the table's column of what the MCP instructions name, moved out of config_keys
(which re-exports every name, the same objects) to make room for the rows of the overrides list (answer 41)"""
from headrace import config_keys, config_keys_instructions

NAMES = ("ALWAYS", "IF_NOT_DEFAULT", "NEVER", "INSTRUCTIONS_VALUES", "STATED_BY_MAIN", "GATE", "SWITCH", "LEVEL",
         "LIMIT", "OTHER", "DIRECTIONS", "DIRECTION_KINDS", "derived_instructions", "direction")


def test_config_keys_re_exports_the_same_objects():
    for name in NAMES:
        assert getattr(config_keys, name) is getattr(config_keys_instructions, name), name


def test_the_module_imports_nothing_of_headrace():
    import ast
    tree = ast.parse(open(config_keys_instructions.__file__, encoding="utf-8").read())
    assert not [node for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.level]


def test_the_overrides_list_is_stated_as_size_overrides_is():
    stated = config_keys_instructions.STATED_BY_MAIN
    assert stated["overrides"] == stated["size.overrides"] == config_keys_instructions.IF_NOT_DEFAULT
    assert "overrides[].reason" not in stated and "overrides[].functions" in stated
