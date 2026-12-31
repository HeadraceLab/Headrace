"""`!pattern` entries in `scope` (the designer's answer 36; design-rules-forms-20261128.md section 3, rulings D8, D9).

A file is in scope when an entry without `!` matches it (or the scope has none: ruling D8) and no `!` entry matches
it; the order is free and an exclusion always wins. `"!"` holds no glob and is dropped with today's warning; the first
`!` is the sign, so `"!!x"` excludes `!x`. The MCP instructions name the exclusions, enforcement_status's deviations
list the entries as written, the schema accepts an item that starts with `!` and holds a glob after it, an unquoted
`!` entry makes the whole file unparsable and the message adds the advice to quote (D9). A scope without `!` is read
as before; `!` anywhere but in `scope` is a literal.
"""
import itertools
import json
import logging

import pytest

from conformance.schema_subset import errors
from headrace import Headrace
from headrace.checkers.base import path_in_scope
from headrace.config import ConfigManager
from headrace.config_keys import row
from test_mcp_instructions import instructions_for, make_project

FILES = ("src/app.py", "src/gen/pb.py", "src/gen/deep/x.py", "tools/run.py", "vendor2/lib.py")


def _in(scope):
    return [path for path in FILES if path_in_scope(scope, path)]


def _rules(root, text):
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")
    return root


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


# ---------- the rule (tests 2 and 3 of the design) ----------

def test_an_exclusion_takes_its_files_out_of_the_positive_globs():
    assert _in(["src/**", "!src/gen/**"]) == ["src/app.py"]


@pytest.mark.parametrize("order", list(itertools.permutations(["src/**", "!src/gen/**", "src/gen/**"])))
def test_the_order_of_the_entries_is_free_and_a_later_glob_brings_no_file_back(order):
    """Mutant: the last matching entry decides (gitignore's rule)"""
    assert _in(list(order)) == ["src/app.py"]


def test_a_scope_of_only_exclusions_holds_every_other_file():
    """Ruling D8. Mutant: no positive glob left means no file in scope"""
    assert _in(["!src/gen/**", "!vendor2/**"]) == ["src/app.py", "tools/run.py"]


def test_the_one_string_form_reads_as_the_list():
    assert _in("src/**, !src/gen/**") == _in(["src/**", "!src/gen/**"]) == ["src/app.py"]


def test_the_glob_after_the_sign_is_stripped_of_blanks():
    assert _in(["src/**", "!  src/gen/**  "]) == ["src/app.py"]


def test_the_first_sign_is_the_sign_so_a_double_sign_excludes_a_literal_one():
    files = ["src/a.py", "!x/a.py"]
    assert [p for p in files if path_in_scope(["!!x/**"], p)] == ["src/a.py"]
    # a positive glob for a path that starts with ! is written with the leading ./ the globs drop
    assert [p for p in files if path_in_scope(["./!x/**"], p)] == ["!x/a.py"]


def test_a_scope_without_a_sign_reads_as_before():
    assert _in(["src/**", "tools/*.py"]) == ["src/app.py", "src/gen/pb.py", "src/gen/deep/x.py", "tools/run.py"]
    assert _in(None) == list(FILES) and _in([]) == list(FILES)


# ---------- reading the key (test 4) ----------

@pytest.mark.parametrize("item", ["!", "! ", "!  ,"], ids=["sign", "sign-blank", "sign-comma"])
def test_a_sign_without_a_glob_refuses_the_rules_file(tmp_path, caplog, item):
    _rules(tmp_path, json.dumps({"scope": ["src/**", item]}))
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert ConfigManager(tmp_path).get_scope() is None
    assert any("rules file cannot be loaded: " in m and "(scope[2] at line 1 is " in m for m in _warnings(caplog))


def test_a_sign_without_a_glob_in_the_string_form_refuses_the_rules_file(tmp_path, caplog):
    _rules(tmp_path, 'scope: "src/**, ! , !src/gen/**"\n')
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert ConfigManager(tmp_path).get_scope() is None
    assert any("rules file cannot be loaded: " in m and "(scope at line 1 is '!', " in m for m in _warnings(caplog))


@pytest.mark.parametrize("value", [["!"], "!", " ! , "], ids=["list", "string", "string-blanks"])
def test_a_scope_of_bare_signs_refuses_the_rules_file(tmp_path, caplog, value):
    _rules(tmp_path, json.dumps({"scope": value}))
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert ConfigManager(tmp_path).get_scope() is None
    assert any("rules file cannot be loaded: " in m and "(scope" in m for m in _warnings(caplog))


def test_the_entries_are_kept_as_written(tmp_path):
    _rules(tmp_path, json.dumps({"scope": [" src/** ", "!src/gen/**", "!!x/**"]}))
    assert ConfigManager(tmp_path).get_scope() == ["src/**", "!src/gen/**", "!!x/**"]


# ---------- the outputs (test 8) ----------

SENTENCE_END = "; a file outside the scope passes without checks."


@pytest.mark.parametrize("scope, sentence", [
    ('["src/**", "tools/**", "!src/gen/**"]', "Scope: files matching 'src/**', 'tools/**', except those matching 'src/gen/**'"),
    ('"!src/gen/**, !vendor2/**"', "Scope: every file except those matching 'src/gen/**', 'vendor2/**'"),
    ('["src/**", "tools/**"]', "Scope: files matching 'src/**', 'tools/**'"),
    ('["tools/**", "src/**,"]', "Scope: files matching 'tools/**', 'src/**,'"),
    ('["src/**,", "!src/gen/**"]', "Scope: files matching 'src/**,', except those matching 'src/gen/**'"),
], ids=["with-exclusions", "only-exclusions", "without", "without-last-comma", "with-last-comma"])
def test_the_instructions_name_the_exclusions(tmp_path, scope, sentence):
    root = make_project(tmp_path / "p", f"scope: {scope}\n")
    assert sentence + SENTENCE_END in instructions_for(root).splitlines()


def test_deviations_list_scope_whole_with_its_exclusions_as_written(tmp_path):
    from headrace.tools.enforcement_tools import EnforcementStatusTool
    root = make_project(tmp_path / "p", 'scope: ["src/**", "!src/gen/**"]\n')
    status = EnforcementStatusTool().execute_tool(Headrace(str(root)), {})
    assert {"key": "scope", "value": ["src/**", "!src/gen/**"], "source": ".headrace/rules.yaml"} in status["deviations"]


def _scope_schema():
    from headrace.config_schema import rules_schema
    schema = rules_schema()
    return schema, schema["properties"]["scope"]


@pytest.mark.parametrize("value", [["!a/**"], ["src/**", "!a/**"], ["!!x"], "src/**, !a/**", "!a/**", [",!a"]])
def test_the_schema_accepts_an_exclusion_that_holds_a_glob(value):
    schema, scope = _scope_schema()
    assert errors(scope, value, schema) == []


@pytest.mark.parametrize("value", [["!"], ["src/**", "! "], ["!,"], "!", "src/**, !", " ! ,"])
def test_the_schema_refuses_a_sign_without_a_glob(value):
    schema, scope = _scope_schema()
    assert errors(scope, value, schema) != []


def test_the_row_scope_has_a_kind_of_its_own_and_ignore_patterns_keeps_globs():
    assert row("scope").kind == "globs with exclusions"
    assert row("enforcement.ignore_patterns").kind == "globs"


# ---------- `!` elsewhere and the unquoted entry (test 9) ----------

def test_a_sign_in_an_exemption_pattern_is_a_literal(tmp_path):
    root = make_project(tmp_path / "p", "exemptions:\n  - pattern: '!src/**'\n    reason: no negation here\n")
    guard = Headrace(str(root))
    assert not any(note.startswith("file exempt") for note in guard.check_file("src/app.py").skipped_checks)


def test_a_sign_in_a_layer_pattern_is_a_literal(tmp_path):
    from headrace.checkers.base import glob_match
    assert not glob_match("!src/**", "tools/run.py") and not glob_match("!src/**", "src/app.py")


def test_an_unquoted_exclusion_gives_the_parse_error_with_the_advice_to_quote(tmp_path, caplog):
    _rules(tmp_path, "scope:\n  - src/**\n  - !src/gen/**\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert ConfigManager(tmp_path).get_scope() is None
    message = next(m for m in _warnings(caplog) if "rules file cannot be parsed" in m)
    assert message.endswith("; write it in quotes, as '!src/gen/**': YAML reads an unquoted value that starts with "
                            "! as a tag)")


@pytest.mark.parametrize("text, value", [
    ("scope:\n  - src/**\n  - !!x/**\n", "!!x/**"),
    ("scope:\n  - src/**\n  - !src/gen/**   # generated\n", "!src/gen/**"),
    ("naming:\n  functions: !foo bar\n", "!foo bar"),
], ids=["double-sign", "comment", "tag-and-text"])
def test_the_advice_names_the_whole_value_for_either_tag_form(tmp_path, caplog, text, value):
    _rules(tmp_path, text)
    with caplog.at_level(logging.WARNING, logger="headrace"):
        ConfigManager(tmp_path).get_scope()
    message = next(m for m in _warnings(caplog) if "rules file cannot be parsed" in m)
    assert message.endswith(f"; write it in quotes, as '{value}': YAML reads an unquoted value that starts with "
                            "! as a tag)")


@pytest.mark.parametrize("text", ["scope: [src/**\n", "scope: {a: 1, a: 2\n"], ids=["syntax", "flow"])
def test_another_parse_error_gets_no_advice(tmp_path, caplog, text):
    """D9: in that state only"""
    _rules(tmp_path, text)
    with caplog.at_level(logging.WARNING, logger="headrace"):
        ConfigManager(tmp_path).get_scope()
    message = next(m for m in _warnings(caplog) if "rules file cannot be parsed" in m)
    assert "write it in quotes" not in message


def test_scope_keeps_its_priority_among_the_deviations():
    """The instructions' deviations order a key by its kind: scope stays a silence, as with the kind globs"""
    from headrace import mcp_deviations
    assert mcp_deviations._tier("scope") == mcp_deviations._tier("enforcement.ignore_patterns") == mcp_deviations.SILENCE
