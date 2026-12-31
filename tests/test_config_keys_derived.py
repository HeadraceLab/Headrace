"""The lists of keys the program writes are imports or derivations of the table of keys, headrace.config_keys (ruling K2
of step D0 of rules per language): the known keys of rules check, the naming and size key tuples and their
repetitions, the section names of the loader, the size defaults and the levels"""
import pytest

from headrace import config_keys
from headrace.config_keys import LEVELS, children


def test_the_lists_of_the_program_are_the_table_s():
    """Each list the map names in B.2 is now an import or a derivation of the table (K2)"""
    from headrace import cli, cli_check_output, cli_rules, config_exemptions, config_normalize, config_r, config_size
    from headrace.checkers import size
    assert cli_rules.RULES_TOP_LEVEL_KEYS == children("")
    assert cli_rules._rules_section_keys() == {name: children(name) for name in config_keys.LINTED_SECTIONS}
    assert cli_rules.CONTENT_KEYS == children("duplication.content")
    assert cli_rules.LAYER_ENTRY_KEYS == children("layers[]")
    assert cli_rules.CUSTOM_PATTERN_KEYS == children("forbidden_patterns.custom[]")
    assert config_exemptions.EXEMPTION_ENTRY_KEYS == children("exemptions[]")
    assert config_size.OVERRIDE_ENTRY_KEYS == children("size.overrides[]")
    assert size.OVERRIDE_SIZE_KEYS == children("size.overrides[]")[2:]
    assert config_normalize.NAMING_STYLE_KEYS is config_keys.NAMING_STYLE_KEYS
    assert config_normalize.SIZE_KEYS is config_keys.SIZE_KEYS
    assert config_normalize.SIZE_SOFT_KEYS is config_keys.SIZE_SOFT_KEYS
    assert config_size._LIMIT_KEYS is config_keys.SIZE_KEYS
    assert config_size._SOFT_KEYS is config_keys.SIZE_SOFT_KEYS
    # no built-in limit at the shared level: each family's own lies under it (design A)
    assert config_normalize._ConfigNormalize.DEFAULT_CONFIG["size"] == {}
    for levels in (config_normalize.SEVERITIES, config_r._SEVERITIES, config_size._LEVELS, size._LEVELS,
                   cli_check_output.LISTING_ORDER):
        assert levels is LEVELS
    severity = next(action for action in _subcommand(cli.create_parser(), "check")._actions
                    if action.dest == "severity")
    assert tuple(severity.choices) == LEVELS


def _subcommand(parser, name: str):
    import argparse
    actions = [action for action in parser._actions if isinstance(action, argparse._SubParsersAction)]
    return actions[0].choices[name]


@pytest.mark.parametrize("family", config_keys.FAMILIES)
def test_the_size_defaults_are_read_from_the_table(family):
    """The size checker and the size section of the rules API's page give each family's values of the one table of
    the families' values (config_keys.FAMILY_SIZES, design A), not a copy of their own"""
    from headrace.checkers.size import SizeChecker
    from headrace.rule_ui import RuleUI
    checker = SizeChecker({}, family)
    names = ("max_file_lines", "max_function_lines", "max_class_methods")
    values = [config_keys.size_default(name, family) for name in names]
    assert [getattr(checker, name) for name in names] == values
    assert values[:2] == list(config_keys.FAMILY_SIZES[family][:2])
    shown = ["off" if value is None else value for value in values]
    assert "|" + "".join(f"{value}|" for value in shown) in RuleUI._html_size_form(_Page(family), {})


class _Page:
    """A stand-in for RuleUI with the one helper _html_size_form calls besides _html_rows, of a family's page"""

    def __init__(self, family):
        self.family, self.project_path = family, "."

    @staticmethod
    def _section(config, name):
        return config.get(name, {})

    @staticmethod
    def _html_rows(rows):
        return "|" + "".join(f"{value}|" for _, _, value in rows)
