"""
CLI rules - rules check (print the findings of the lint of the rules file and the enforcement layer configuration)
and trend; the lint lives in config_lint.py and init in cli_init.py, both re-exported here

Split out of cli_commands.py, which re-exports every name.
"""

import sys
from pathlib import Path
from typing import Optional

from headrace.utils import json_output
from headrace.visible import visible

from .project_roots import _project_root_noted
from .config_lint import (RULES_TOP_LEVEL_KEYS, _rules_section_keys, CONTENT_KEYS,  # noqa: F401  (moved there)
                          LAYER_ENTRY_KEYS, CUSTOM_PATTERN_KEYS, ENFORCEMENT_TOP_LEVEL_KEYS, _captured_warnings,
                          _shown_path, _read_mapping, _parse_yaml, _lint_top_level, _lint_section_keys,
                          GITIGNORE_OFF_INFO, _lint_scope, _lint_size_overrides, _lint_ignore_patterns,
                          _lint_naming_styles, _lint_style_values, _lint_ignore, _lint_override_bases, lint_rules,
                          _lint_files_in_effect, LAYERS_OFF_INFO, _lint_unknown_keys, _lint_matches, rules_problems,
                          PROBLEM_LEVELS, R_UNKNOWN_KEY_TAIL, _lint_layers, RESERVED_LAYER_NAME, COMMA_IN_LIST_ITEM,
                          GITIGNORE_EXEMPTION_HINT, lint_allowances)
from .cli_init import (RULES_YAML, ENFORCEMENT_JSON,  # noqa: F401  (re-exported: moved to cli_init)
                       RULES_YAML_HEADER, INIT_NEXT_STEPS, _init_rules_text, _init_enforcement_text, init_project)


def show_trend(path: Path, limit: int = 10, format_type: str = "text") -> int:
    """headrace trend: print the last limit size trend snapshots of the project that path belongs to, as a table with
    the change from the first to the last (a JSON list of the snapshots with --format json; what the text says of the
    history file, which the list cannot carry, then goes to standard error). Reads only; exit code 0"""
    from headrace.trend import format_trend, history_notes, trend_report
    report = trend_report(_project_root_noted(path), limit=limit)
    if format_type == "json":
        print(json_output(report["snapshots"]))
        for note in history_notes(report):
            print(visible(f"note: {note}"), file=sys.stderr)
    else:
        print(format_trend(report))
    return 0


def rules_check(path: Path, config_path: Optional[str] = None, format_type: str = "text", families: bool = False) -> int:
    """headrace rules check: lint the configuration of the project that path belongs to and print one
    "<level>: <message>" line per finding (a JSON list with --format json), the first an info naming the Headrace
    version and the directory of the package (ruling A12); with families, the view per family last. Exit code 1 when
    there is an error, otherwise 0"""
    from functools import partial
    from headrace._version import __version__
    from .config_files import shared_file_path  # the one place that says which rules file is in use
    version = {"level": "info", "message": f"Headrace {__version__} ({Path(__file__).resolve().parent})",
               "file": None}
    root = _project_root_noted(path, partial(shared_file_path, config_path))  # the note asks which rules file is in use
    findings = [version] + extra_lines() + lint_rules(root, config_path, families)
    if format_type == "json":
        print(json_output(findings))
    else:
        for finding in findings:
            print(visible(f"{finding['level']}: {finding['message']}"))
    return 1 if any(f["level"] == "error" for f in findings) else 0


# The checks a file's result does not make without the tree-sitter extra, said once by headrace rules check where the
# extra is not installed (the designer's answer A of 2026-12-05, entry 1: "one line, not per key ... It is about the
# environment, not about a key"; the lead's ruling NS4 A), read from the cells of the table of languages that carry a
# note without the extra
EXTRA_NOT_INSTALLED = "the tree-sitter extra is not installed: {checks}, are not made ({install})"


def extra_lines() -> list:
    """The info finding of the checks not made without the tree-sitter extra, where it is not installed; [] otherwise"""
    from . import tree_sitter_parser
    if tree_sitter_parser.get_tree_sitter_parser().is_available():
        return []
    from .language_checks import CELLS, CHECK_NAMES, FUNCTION_CHECKS
    from .language_table import ROWS
    groups = {}  # the language labels -> the checks that need the extra for them, the checks of functions first
    for check in dict.fromkeys(FUNCTION_CHECKS + CHECK_NAMES):
        labels = tuple(dict.fromkeys(row.label for row in ROWS if CELLS[(row.name, check)].without_extra))
        if labels:
            groups.setdefault(labels, []).append(check)
    clauses = [f"{_listed(checks)} for {_listed(labels)}" for labels, checks in groups.items()]
    message = EXTRA_NOT_INSTALLED.format(checks=", and ".join(clauses), install=_install_words())
    return [{"level": "info", "message": message, "file": None}]


def _install_words() -> str:
    """The words that say how to install the extra, as the notes of a check not made without it give them (the
    parentheses of skip_notes' note of NOT_INSTALLED: one place for the sentence)"""
    from . import tree_sitter_parser
    from .skip_notes import FUNCTION_LENGTH_LABELS, function_length_skip
    note = str(function_length_skip(next(iter(FUNCTION_LENGTH_LABELS.values())), tree_sitter_parser.NOT_INSTALLED))
    return note[note.index("(") + 1:-1]


def _listed(items) -> str:
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]
