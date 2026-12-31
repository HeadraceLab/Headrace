"""The languages section of the rules file in the schema (brief schema of 2026-11-24, the lead's follow-up): its row
has the kind family rules, whose schema maps each family of the table to what a family file may hold, the same schema
the family file has; and the section's samples of steps D1 to D4 of rules per language (the dict literals with a
languages key in the tests of those steps) validate exactly when rules check reports no error."""
import ast
from pathlib import Path

import pytest

from conformance.schema_subset import errors
from headrace.config_keys import FAMILIES, RULES_FILE, row
from test_config_schema_truth import loader_errors, schemas, write_project

TESTS = Path(__file__).resolve().parent
# The tests of steps D1 to D4 of rules per language, and of their reviews and replies
STEP_TESTS = sorted({*TESTS.glob("test_rules_per_language*.py"), *TESTS.glob("test_config_family*.py"),
                     *TESTS.glob("test_config_lint_languages.py"), *TESTS.glob("test_r_rework*.py"),
                     *TESTS.glob("test_reply3*.py"), *TESTS.glob("test_cli_rules_families.py"),
                     *TESTS.glob("test_config_lists.py")})


def _harvested():
    """(test file, line, the rules file's mapping) of every dict literal with a languages key in STEP_TESTS"""
    found = []
    for path in STEP_TESTS:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Dict) and any(isinstance(key, ast.Constant) and key.value == "languages"
                                                  for key in node.keys):
                try:
                    found.append((path.name, node.lineno, ast.literal_eval(node)))
                except ValueError:
                    continue  # built from names: not a sample of its own
    return found


_RELATION = "a soft threshold not below the limit of another level: JSON Schema has no relation between two keys"
_R_IN_GO = ("the loader reads r in the rules of the family r only; any other section without effect for the family "
            "is a warning of rules check, and the table tells the two apart by no column")
_SWITCH = "a switch entry needs an id of the shared rules, which an entry's schema cannot see"
# The repr of a sample -> why the loader and the schema disagree on it (the report's D3, D13, D14); keyed by the sample,
# not by its line, so that an edit elsewhere in the step's test file does not move it
# DISAGREE counts the samples on which the loader and the schema disagree, each held as a strict expected failure; an
# entry is added only by the lead, with a reason, seen by an independent look (L2).
DISAGREE = {
    "{'languages': {'go': {'r': {'closure_writes': True}, 'unused_imports': {'enabled': True}}, 'r': {'r': "
    "{'closure_writes': True}}}}": _R_IN_GO,
    "{'size': {'max_function_lines': 50, 'warn_file_lines': 400}, 'languages': {'go': {'size': "
    "{'warn_function_lines': 60, 'max_file_lines': 300}}}}": _RELATION,
    "{'forbidden_patterns': {'custom': [{'id': 'aa', 'regex': 'aamarker'}]}, 'languages': {'go': "
    "{'forbidden_patterns': {'custom': [{'id': 'zz', 'enabled': False}]}}}}": _SWITCH,
    "{'size': {'max_function_lines': 20, 'overrides': [{'pattern': 'internal/**', 'warn_function_lines': 90, "
    "'max_file_lines': 99}]}, 'languages': {'go': {'size': {'max_function_lines': 80}}}}": _RELATION,
    "{'size': {'max_function_lines': 50, 'overrides': [{'pattern': 'internal/**', 'warn_function_lines': 90}]}, "
    "'languages': {'go': {'size': {'max_function_lines': 40}}, 'python': {'size': {'max_function_lines': 80}}}}":
        _RELATION,
}
# Samples with a key the table does not hold inside an entry: a warning of rules check, not allowed by the schema
# (item 1 of the brief), so the schema rejects them and rules check reports no error
UNKNOWN_KEY = ("{'languages': {'go': {'size': {'max_file_lines': 1, 'nope': 2}}, 'js': {'size': {'max_file_lines': "
               "7}}}}", "{'languages': {'go': {'size': {'foo': 1}}}}")


def test_the_row_of_languages_has_the_kind_family_rules():
    assert row("languages").kind == "family rules"


def test_the_schema_of_languages_is_each_family_s_file_schema():
    rules = schemas()[0]
    section = rules["properties"]["languages"]
    for family in FAMILIES:
        entry = section["properties"][family]
        family_file = schemas()[2](family)
        assert entry["type"] == ["object", "null"] and family_file["type"] == ["object", "null"]
        assert {key: value for key, value in entry.items() if key not in ("type", "description")} == {
            key: value for key, value in family_file.items() if key not in ("$schema", "title", "description", "type")}
    assert section["additionalProperties"] is False and set(section["properties"]) == set(FAMILIES)


def test_the_steps_hold_samples_of_the_section():
    assert len(_harvested()) >= 20


def _reason(doc):
    return DISAGREE.get(repr(doc))


@pytest.mark.parametrize("name, line, doc", [
    pytest.param(name, line, doc, id=f"{name}:{line}",
                 marks=[pytest.mark.xfail(strict=True, reason=_reason(doc))] if _reason(doc) else [])
    for name, line, doc in _harvested()])
def test_a_sample_of_the_steps_validates_exactly_when_rules_check_reports_no_error(name, line, doc, tmp_path):
    found = loader_errors(write_project(tmp_path, {RULES_FILE: doc}))
    rejected = errors(schemas()[0], doc)
    if repr(doc) in UNKNOWN_KEY:
        assert rejected and not found, found
    else:
        assert bool(found) == bool(rejected), found


def test_every_listed_sample_is_a_sample_of_the_steps():
    sections = {repr(doc) for _, _, doc in _harvested()}
    assert set(DISAGREE) | set(UNKNOWN_KEY) <= sections


_EDGES = [({"go": {"size": {"max_file_lines": 300}}}), ({"go": None}), ("python"), ({"cobol": {}}), ({"javascript": {}}),
          ({"go": 5}), ({"go": {"layers": []}}), ({"go": {"size": {"max_file_lines": -1}}}),
          ({"go": {"naming": {"ignore": {"append": ["x"]}}}}), ({"go": {"zz": 1}})]


@pytest.mark.parametrize("section", [*_EDGES, pytest.param({"go": {"r": {}}}, id="r-in-go",
                                                            marks=pytest.mark.xfail(strict=True, reason=_R_IN_GO))])
def test_the_section_validates_exactly_when_rules_check_reports_no_error(section, tmp_path):
    """An unknown key inside an entry (zz) is a warning of rules check and not allowed by the schema (item 1)"""
    doc = {"languages": section}
    found = loader_errors(write_project(tmp_path, {RULES_FILE: doc}))
    unknown = section == {"go": {"zz": 1}}
    assert bool(found) == bool(errors(schemas()[0], doc)) or (unknown and errors(schemas()[0], doc)), found
