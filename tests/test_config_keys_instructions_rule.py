"""The column `instructions` of the key table derived by a written rule (the lead's step 2 under the designer's answer
Q9 of 2026-11-24; triage st-19): each key's cell follows from what the summary's own sentences state of it (the
designer's priority 1), its kind and its direction (what a value away from its default does: the gate, a check off or
on, a level, a limit, or other), never from a hand-written cell.

The derived column is the column (no cell is held by hand) and equals COLUMN of tests/test_mcp_deviations.py. The
rule gave six cells differently from the build's hand-set ones (RULED); the lead ruled on 2026-11-27 that the rule wins
for all six, and each is held to its effect: a project setting the key away from its default gets it named or counted
in the instructions and listed under enforcement_status's deviations."""
import json
from pathlib import Path

import pytest

from headrace import config_keys
from headrace import Headrace, mcp_sections, mcp_server
from headrace.config_keys import (ALWAYS, DIRECTION_KINDS, DIRECTIONS, GATE, IF_NOT_DEFAULT, LEVEL, LIMIT, NEVER, OTHER,
                                ROWS, STATED_BY_MAIN, SWITCH, derived_instructions, direction, row)
from headrace.config_deviations import key_deviations
from conformance.key_samples import set_key
from test_mcp_deviations import AWAY, COLUMN, PYTHON

ROOT = Path(__file__).resolve().parent.parent
TODAY = {path: value for value in (ALWAYS, IF_NOT_DEFAULT) for path in COLUMN[value]}
# The cells the rule gave differently from the build's hand-set column: path -> (the build's cell, the rule's cell).
# The four suppressing lists, the list of base classes whose overrides are not checked for naming, and the list of
# enforcement rules (whose entries may not block): each turns a check or the gate off for what it lists. The lead's
# ruling of 2026-11-27: the rule wins
RULED = {
    "naming.ignore": (NEVER, IF_NOT_DEFAULT),
    "naming.override_bases": (NEVER, IF_NOT_DEFAULT),
    "duplication.ignore": (NEVER, IF_NOT_DEFAULT),
    "duplication.content.ignore": (NEVER, IF_NOT_DEFAULT),
    "forbidden_patterns.ignore_names": (NEVER, IF_NOT_DEFAULT),
    "enforcement.rules": (NEVER, IF_NOT_DEFAULT),
}
# The cells the rule does not reproduce: none since the ruling
FINDINGS: dict = {}


def test_the_derived_column_equals_today_s_cells_but_the_findings():
    """Mutants: the stated keys left to the direction; a list entry's key named; a section named"""
    differ = {key.path: (TODAY.get(key.path, NEVER), derived_instructions(key.path, key.kind)) for key in ROWS
              if derived_instructions(key.path, key.kind) != TODAY.get(key.path, NEVER)}
    assert differ == FINDINGS


def test_the_column_is_the_derived_one_and_no_cell_is_held():
    """Mutant: a hold table kept (any cell not the rule's)"""
    assert not hasattr(config_keys, "HELD_FOR_THE_LEAD")
    assert {key.path: key.instructions for key in ROWS} == {
        key.path: derived_instructions(key.path, key.kind) for key in ROWS}
    assert {path: row(path).instructions for path in RULED} == {path: rule for path, (_, rule) in RULED.items()}


@pytest.mark.parametrize("path", sorted(RULED))
def test_a_ruled_key_away_from_its_default_is_named_or_counted_and_listed(tmp_path, monkeypatch, path):
    """Each cell the ruling changed: a project that sets the key away from its default gets it named in the
    instructions (or counted where the line has no room) and listed under deviations. Mutants: the key not named; the
    enforcement rules named whatever they are"""
    monkeypatch.setattr(mcp_sections, "path_shown", lambda shown: "/p")
    root = tmp_path / "p"
    for rel, text in PYTHON.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    doc: dict = {}
    set_key(doc, path, AWAY[path])
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(json.dumps(doc), encoding="utf-8")
    guard = Headrace(str(root))
    text = mcp_server.server_instructions(guard)
    assert f"; {path} " in text or f": {path} " in text or "more: ask enforcement_status" in text, text
    assert path in [item["key"] for item in key_deviations(guard)]


def test_the_default_enforcement_rules_written_out_are_not_named(tmp_path, monkeypatch):
    """The rules written as the default rules are the default in effect: not named, not listed"""
    from headrace.enforcement import EnforcementLayer
    monkeypatch.setattr(mcp_sections, "path_shown", lambda shown: "/p")
    rules = [{"name": r.name, "check_type": r.check_type, "description": r.description, "threshold": r.threshold,
              "blocking": r.blocking} for r in EnforcementLayer.DEFAULT_RULES]
    root = tmp_path / "p"
    for rel, text in PYTHON.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(json.dumps({"enforcement": {"rules": rules}}), encoding="utf-8")
    guard = Headrace(str(root))
    assert "enforcement.rules" not in mcp_server.server_instructions(guard)
    assert key_deviations(guard) == []


def test_every_direction_is_one_of_the_five_and_fits_the_key_s_kind():
    assert DIRECTIONS == (GATE, SWITCH, LEVEL, LIMIT, OTHER) == ("gate", "switch", "level", "limit", "other")
    misfit = {key.path: (direction(key.path), key.kind) for key in ROWS
              if direction(key.path) != OTHER and key.kind not in DIRECTION_KINDS[direction(key.path)]}
    assert misfit == {}


def test_every_stated_key_is_a_key_of_the_table_stated_always_or_when_set():
    assert set(STATED_BY_MAIN) <= {key.path for key in ROWS}
    assert set(STATED_BY_MAIN.values()) == {ALWAYS, IF_NOT_DEFAULT}


@pytest.mark.parametrize("path,kind,expected", [
    ("size.max_file_lines", "positive int", ALWAYS),  # main's size sentence, every summary
    ("scope", "globs", IF_NOT_DEFAULT),  # main's scope sentence, when set
    ("r.implicit_globals", "mapping", IF_NOT_DEFAULT),  # stated when set, though a mapping
    ("naming", "mapping", NEVER),  # a section: its keys carry the column
    ("forbidden_patterns.custom[].severity", "level", NEVER),  # a list entry's key: named through its list
    ("forbidden_patterns.custom[].enabled", "bool", NEVER),
    ("duplication.severity", "level", IF_NOT_DEFAULT),  # a level
    ("duplication.enabled", "bool", IF_NOT_DEFAULT),  # a check off
    ("enforcement.enabled", "bool", IF_NOT_DEFAULT),  # the gate
    ("duplication.content.min_lines", "positive int", IF_NOT_DEFAULT),  # a limit
    ("enforcement.ignore_patterns", "globs", IF_NOT_DEFAULT),  # every check off for the files it lists
    ("duplication.skip_common_names", "bool", NEVER),  # a value away only adds findings
    ("scan.gitignore", "bool", NEVER),
    ("naming.functions", "style", NEVER),  # a style: a refusal names it
    ("version", "positive int", NEVER),
])
def test_the_rule_branch_by_branch(path, kind, expected):
    """Mutants: the direction ignored (every non-stated key never); kind mapping not a section"""
    assert derived_instructions(path, kind) == expected


def test_a_new_key_is_never_until_a_sentence_states_it_or_it_has_a_direction():
    assert direction("zz.new_key") == OTHER and derived_instructions("zz.new_key", "bool") == NEVER


def test_a_direction_whose_kind_does_not_fit_derives_never():
    """The rule names a key by its direction only where its kind is one the direction can take"""
    assert derived_instructions("duplication.severity", "strings") == NEVER


def test_contributing_states_the_rule():
    text = (ROOT / "docs" / "CONTRIBUTING.md").read_text(encoding="utf-8")
    section = text[text.index("## Adding a configuration key"):text.index("## Adding or changing language support")]
    for words in ("derived_instructions", "STATED_BY_MAIN", "_DIRECTION", "no cell is held by hand",
                  "`gate`", "`switch`", "`level`", "`limit`", "`other`",
                  "a section or a key of a list entry is `never`",
                  "tests/test_config_keys_instructions_rule.py"):
        assert words in section, words
    assert "_IN_THE_INSTRUCTIONS" not in text


def test_the_table_module_no_longer_holds_a_hand_written_column():
    assert not hasattr(config_keys, "_IN_THE_INSTRUCTIONS")
    assert row("naming.ignore").instructions == IF_NOT_DEFAULT  # the rule's cell (the lead's ruling of 2026-11-27)


@pytest.mark.parametrize("empty", [[], ""], ids=["list", "string"])
def test_a_suppressing_list_written_empty_is_not_named(tmp_path, monkeypatch, empty):
    """An empty list, or an empty string (which the checks read as nothing set), leaves nothing out: at its default,
    neither named nor listed (the review's L1: one predicate for a key whose default is UNSET). Mutant: any written
    value named"""
    monkeypatch.setattr(mcp_sections, "path_shown", lambda shown: "/p")
    root = tmp_path / "p"
    for rel, text in PYTHON.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    (root / ".headrace").mkdir()
    rules = {"naming": {"ignore": empty, "override_bases": empty}, "duplication": {"ignore": empty}}
    (root / ".headrace" / "rules.yaml").write_text(json.dumps(rules), encoding="utf-8")
    guard = Headrace(str(root))
    assert "Changed from the built-in defaults" not in mcp_server.server_instructions(guard)
    assert key_deviations(guard) == []
