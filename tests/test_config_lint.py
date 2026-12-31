"""The lint of rules check lives in the engine layer (config_lint and config_lint_<part>; the lead's ruling 1 of
2026-11-28 on the designer's answer 11), so that the command line and the MCP tools may both use it: no module of it
imports the command line or the MCP server, at any depth of its own imports, and cli_rules, which prints its findings,
re-exports the lint's names, as the very same objects."""
import importlib
from pathlib import Path

import pytest

import _changelog
from _split import headrace_imports

PACKAGE = Path(importlib.import_module("headrace").__file__).resolve().parent
LINT = sorted(path.stem for path in PACKAGE.glob("config_lint*.py"))


def _forbidden(module: str) -> bool:
    return module.startswith(("cli", "mcp_", "tools/")) or module in ("cli", "hooks", "__main__")


@pytest.mark.parametrize("module", LINT)
def test_no_module_of_the_lint_imports_the_command_line_or_the_mcp_server(module):
    assert not {name for name in headrace_imports(PACKAGE / f"{module}.py") if _forbidden(name)}


def test_the_lint_has_its_parts():
    assert LINT == ["config_lint", "config_lint_coverage", "config_lint_detection", "config_lint_enforcement", "config_lint_exemptions",
                    "config_lint_families", "config_lint_globs", "config_lint_languages", "config_lint_layers",
                    "config_lint_nesting", "config_lint_overrides",
                    "config_lint_problems", "config_lint_schema_copies", "config_lint_scope",
                    "config_lint_second_opinion"]


def test_cli_rules_re_exports_the_lint_s_names_as_the_same_objects():
    from headrace import cli_rules, config_lint
    for name in ("lint_rules", "rules_problems", "_captured_warnings", "_shown_path", "_lint_top_level",
                 "RULES_TOP_LEVEL_KEYS", "ENFORCEMENT_TOP_LEVEL_KEYS", "GITIGNORE_OFF_INFO", "R_UNKNOWN_KEY_TAIL",
                 "_lint_layers", "COMMA_IN_LIST_ITEM"):
        assert getattr(cli_rules, name) is getattr(config_lint, name), name


def test_the_lint_names_the_files_cli_init_writes():
    from headrace.cli_init import ENFORCEMENT_JSON, RULES_YAML
    from headrace.config_lint_problems import ENFORCEMENT_JSON as LINT_ENFORCEMENT, RULES_YAML as LINT_RULES
    assert (LINT_RULES, LINT_ENFORCEMENT) == (RULES_YAML, ENFORCEMENT_JSON)


def test_the_changelog_says_cli_rules_re_exports_the_lint_s_names_not_every_name():
    """The review of q11: cli_rules re-exports the names of the lint, not every name it carried before (the helpers it
    imported, such as walk_source_files, and the renamed _lint_loader_messages are no longer reachable through it)"""
    unreleased = _changelog.section("internal 0.1.3")
    line = next(line for line in unreleased.splitlines() if "`headrace.cli_rules` keeps the command" in line)
    assert "re-exports every name" not in line and "re-exports the lint's names" not in line
    assert "re-exports the names that moved to `headrace.config_lint`" in line


def test_a_test_docstring_names_the_function_that_reports_the_r_section_levels():
    """The review of q11: the docstring of test_rules_check_levels_of_the_r_section_are_documented (tests/test_r_docs.py)
    names the function that reports the levels, which the lint's move renamed (cli_rules._lint_loader_messages is
    config_lint_problems.lint_loader_messages)"""
    import ast
    import re
    tree = ast.parse((Path(__file__).resolve().parent / "test_r_docs.py").read_text(encoding="utf-8"))
    doc = next(ast.get_docstring(node) for node in tree.body if isinstance(node, ast.FunctionDef)
               and node.name == "test_rules_check_levels_of_the_r_section_are_documented")
    names = re.findall(r"\b((?:cli|config)_\w+)\.(_?\w+)", doc)
    assert names and all(hasattr(importlib.import_module(f"headrace.{module}"), name) for module, name in names), names
