"""enforcement_status's key `deviations` (the lead's step 1 under the designer's answer Q9 of 2026-11-24; triage
st-17): every key whose value in effect differs from its default, with its value and its source (the rules file or
.headrace/enforcement.json, a family file or a languages entry, or the environment), so that the instructions' "and N
more: ask enforcement_status" points to a tool that lists them. Additive, as family_notes: the key is present only
when some key deviates, so a project at its defaults gets main's answer."""
import copy
import json
from pathlib import Path

import pytest

from _size_limits import limit
from headrace import Headrace, mcp_deviations
from headrace.config_keys import ROWS
from headrace.config_deviations import ENVIRONMENT, key_deviations
from headrace.tools.enforcement_tools import EnforcementStatusTool
from conformance.key_samples import set_key
from test_mcp_deviations import AWAY, PYTHON, R

ROOT = Path(__file__).resolve().parent.parent
MAIN_STATUS_KEYS = ["enabled", "project_path", "rules_count", "rules", "config_path"]


def _project(root, rules=None, sources=PYTHON, files=None):
    for rel, text in {**sources, **(files or {})}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    if rules is not None:
        (root / ".headrace").mkdir(exist_ok=True)
        (root / ".headrace" / "rules.yaml").write_text(json.dumps(rules), encoding="utf-8")
    return root


def _status(root, **kwargs):
    return EnforcementStatusTool().execute_tool(Headrace(str(root), **kwargs), {})


@pytest.mark.parametrize("rules", [None, {}, {"size": {"max_file_lines": limit("python")}, "duplication": {"enabled": True},
                                          "dependency_cycles": {"layers": False}, "scan": {"gitignore": True}}],
                         ids=["no-rules-file", "empty", "written-at-the-defaults"])
def test_a_project_at_its_defaults_gets_no_deviations_key(tmp_path, rules):
    """Mutant: the key always present (an empty list)"""
    assert list(_status(_project(tmp_path / "p", rules))) == MAIN_STATUS_KEYS


def test_a_shared_key_away_from_its_default_is_listed_with_value_and_source(tmp_path):
    status = _status(_project(tmp_path / "p", {"size": {"max_file_lines": 400}, "duplication": {"enabled": False}}))
    assert list(status) == MAIN_STATUS_KEYS + ["deviations"]
    assert status["deviations"] == [
        {"key": "size.max_file_lines", "value": 400, "source": ".headrace/rules.yaml"},
        {"key": "duplication.enabled", "value": False, "source": ".headrace/rules.yaml"}]


def test_family_rules_are_listed_with_their_family_and_their_file_or_section(tmp_path):
    """Mutant: the family rules left out; the source of a family file named as the shared file"""
    root = _project(tmp_path / "p", {"size": {"max_function_lines": 40},
                                     "languages": {"python": {"size": {"max_file_lines": 300}}}},
                    files={".headrace/rules.go.yaml": "size: {max_file_lines: 400}\n",
                           "svc/go.mod": "module x/svc\n\ngo 1.21\n", "svc/main.go": "package main\n"})
    status = _status(root)
    assert status["deviations"] == [
        {"key": "size.max_function_lines", "value": 40, "source": ".headrace/rules.yaml"},
        {"key": "size.max_file_lines", "family": "python", "value": 300,
         "source": ".headrace/rules.yaml: languages.python"},
        {"key": "size.max_file_lines", "family": "go", "value": 400, "source": ".headrace/rules.go.yaml"}]
    # size_limits: python's and go's limits differ (design A)
    assert list(status) == MAIN_STATUS_KEYS + ["families", "size_limits", "deviations"]


def test_a_family_value_at_the_family_s_default_is_not_listed(tmp_path):
    root = _project(tmp_path / "p", {"languages": {"python": {"naming": {"functions": "snake_case"},
                                                              "size": {"max_file_lines": limit("python")}}}})
    assert "deviations" not in _status(root)


def test_the_enforcement_file_is_the_source_of_its_keys(tmp_path):
    root = _project(tmp_path / "p", files={".headrace/enforcement.json": json.dumps(
        {"enforcement": {"enabled": False, "ignore_patterns": ["gen/**"]}, "safe_write": {"allow_extensions": [".md"]}})})
    assert _status(root)["deviations"] == [
        {"key": "enforcement.enabled", "value": False, "source": ".headrace/enforcement.json"},
        {"key": "enforcement.ignore_patterns", "value": ["gen/**"], "source": ".headrace/enforcement.json"},
        {"key": "safe_write.allow_extensions", "value": [".md"], "source": ".headrace/enforcement.json"}]


def test_the_enforcement_rules_away_from_the_default_rules_are_listed(tmp_path):
    root = _project(tmp_path / "p", {"enforcement": {"rules": [
        {"name": "lax", "check_type": "pre-write", "threshold": 90, "blocking": False}]}})
    found = _status(root)["deviations"]
    assert [(item["key"], item["source"]) for item in found] == [("enforcement.rules", ".headrace/rules.yaml")]
    assert found[0]["value"] == [{"name": "lax", "type": "pre-write", "threshold": 90, "blocking": False}]


def test_the_languages_the_environment_names_have_the_environment_as_their_source(tmp_path, monkeypatch):
    """Mutant: the environment's languages given the rules file as their source, or not listed"""
    root = _project(tmp_path / "p", {"language": "go"}, sources={**PYTHON, **R})
    assert _status(root)["deviations"] == [{"key": "language", "value": ["go"], "source": ".headrace/rules.yaml"}]
    monkeypatch.setenv("HEADRACE_LANGUAGE", "python")
    assert _status(root, language="python")["deviations"] == [
        {"key": "language", "value": ["python"], "source": ENVIRONMENT}]
    assert ENVIRONMENT == "environment (HEADRACE_LANGUAGE)"


def test_the_detected_languages_are_no_deviation(tmp_path):
    assert "deviations" not in _status(_project(tmp_path / "p", {}, sources={**PYTHON, **R}))


def test_an_r_key_is_listed_only_when_r_is_a_project_language(tmp_path):
    rules = {"r": {"file_targets": True}}
    assert "deviations" not in _status(_project(tmp_path / "py", rules))
    assert _status(_project(tmp_path / "r", rules, {**PYTHON, **R}))["deviations"] == [
        {"key": "r.file_targets", "value": True, "source": ".headrace/rules.yaml"}]


def test_a_mapping_of_r_written_in_part_at_its_default_is_not_listed(tmp_path):
    rules = {"r": {"implicit_globals": {"enabled": False}, "require": {"renv_lock": False}}}
    assert "deviations" not in _status(_project(tmp_path / "p", rules, {**PYTHON, **R}))


def _the_line(reason):
    return (f"the deviations from the defaults cannot be listed ({reason}); deviations is null: which keys are away "
            "from their defaults is not known")


def test_deviations_that_cannot_be_read_are_said_and_never_read_as_none(tmp_path, monkeypatch):
    """The status never fails for the deviations, and an absent key means "every key at its default" (ledger row
    C04-6): the key is there and null, with its line and its record. Mutant: the error propagates; the key left out"""
    from headrace import config_deviations
    logged = []
    whole = _status(_project(tmp_path / "p", {"size": {"max_file_lines": 400}}))
    monkeypatch.setattr(config_deviations, "key_deviations", lambda guard: 1 / 0)
    monkeypatch.setattr(config_deviations, "write_log", lambda message, level: logged.append((message, level)))
    root = _project(tmp_path / "p", {"size": {"max_file_lines": 400}})
    status = _status(root)
    line = _the_line("ZeroDivisionError: division by zero")
    assert "deviations" in status and status["deviations"] is None
    assert status["skipped_checks"] == [line]
    # through the one bound of the MCP answers, as every one that has skipped_checks (design K6, C2c)
    assert status["skipped_checks_count"] == 1
    assert list(status)[-4:] == ["skipped_checks", "skipped_checks_count", "skips", "skips_count"]
    assert status["skips"] == [{"cause": "error", "rule": "deviations", "checks": [], "file": "", "source": "",
                                "words": "the deviations from the defaults cannot be listed (ZeroDivisionError: "
                                         "division by zero)", "covers": "", "at": None, "limit": None, "measure": None,
                                "consequence": line.partition("; ")[2], "note": line}]
    assert status["skips_count"] == 1
    assert list(status)[:len(MAIN_STATUS_KEYS)] == MAIN_STATUS_KEYS  # and every other key as it is without the error
    assert {key: status[key] for key in MAIN_STATUS_KEYS} == {key: whole[key] for key in MAIN_STATUS_KEYS}
    assert logged == [("cannot list the deviations in enforcement_status: ZeroDivisionError: division by zero",
                       "warning")]


def test_the_reason_is_one_line_and_names_no_path_of_this_machine(tmp_path, monkeypatch):
    from headrace import config_deviations
    root = _project(tmp_path / "p", {})

    def broken(guard):
        raise ValueError(f"not read:\n{guard.project_path}/.headrace/rules.yaml")
    monkeypatch.setattr(config_deviations, "key_deviations", broken)
    status = _status(root)
    assert status.get("skipped_checks") == [_the_line("ValueError: not read: .headrace/rules.yaml")]

    def elsewhere(guard):
        raise ValueError(f"cannot read /srv/team/rules.yaml, nor /srv{guard.project_path}/x: Input/output error")
    monkeypatch.setattr(config_deviations, "key_deviations", elsewhere)
    assert _status(root)["skipped_checks"] == [
        _the_line("ValueError: cannot read rules.yaml, nor x: Input/output error")]
    monkeypatch.setattr(config_deviations, "key_deviations", lambda guard: (root / "absent").stat())
    assert _status(root).get("skipped_checks") == [_the_line("FileNotFoundError: No such file or directory")]



# ---------- every key the instructions name or count is listed ----------

# The keys the deviations line names or counts (mcp_deviations: NAMED_HERE, the keys of main's optional pieces, and the
# level of implicit globals), each with the key enforcement_status lists it under
_COUNTED = {**{path: path for path in mcp_deviations.NAMED_HERE}, **{path: path for path in mcp_deviations._STATED_BY_PIECE},
            "r.implicit_globals": "r.implicit_globals"}


def _counted_doc(path: str) -> dict:
    doc: dict = {}
    set_key(doc, path, copy.deepcopy(AWAY[path]))
    if path == "r.implicit_globals":
        doc["r"]["implicit_globals"] = {"enabled": True, "severity": "info"}
    return doc


@pytest.mark.parametrize("path", sorted(_COUNTED))
def test_every_key_the_instructions_name_or_count_is_listed(tmp_path, path):
    """The pointer "and N more: ask enforcement_status" answers: with every sentence of the summary left out (the
    lines []), each deviation the instructions would name or count is in enforcement_status's list (languages as the
    family's entries). Mutants: the enforcement keys, the optional keys, the r mapping left out"""
    root = _project(tmp_path / "p", _counted_doc(path), {**PYTHON, **R})
    guard = Headrace(str(root))
    counted = {item.path if not item.family else "languages" for item in mcp_deviations.deviations(guard, mcp_deviations.Sent())}
    assert path in counted
    listed = {item["key"] if "family" not in item else "languages" for item in key_deviations(guard)}
    assert counted <= listed, (counted, listed)


# A value away from the default that is no deviation in effect: the format version (a newer one is read as the newest
# known, Q7), a key nothing reads, and the three keys of a second opinion that alone name none (without a command or
# required: true the rules name no opinion, the designer's answer 40: nothing of it is seen; protect, answer Q5)
_NOT_IN_EFFECT = {"version", "project", "second_opinion.name", "second_opinion.files", "second_opinion.protect"}
# AWAY's value that is the default in effect: an empty list of enforcement rules leaves the default rules
_IN_EFFECT = {"enforcement.rules": [{"name": "lax", "check_type": "pre-write", "threshold": 90}]}


@pytest.mark.parametrize("path", sorted(key.path for key in ROWS if key.path in AWAY and "[]" not in key.path
                                        and key.path not in _NOT_IN_EFFECT))
def test_every_key_away_from_its_default_is_listed(tmp_path, path):
    """The generated case of "every key": each key of the table that is no section and no key of a list entry, set
    away from its default in an R and Python project (language: the only key that is set alone)"""
    doc: dict = {}
    set_key(doc, path, copy.deepcopy(_IN_EFFECT.get(path, AWAY[path])))
    root = _project(tmp_path / "p", None, {**PYTHON, **R})
    enforcement = {name: doc.pop(name) for name in ("enforcement", "safe_write") if name in doc}
    if "safe_write" in enforcement:
        (root / ".headrace").mkdir(exist_ok=True)
        (root / ".headrace" / "enforcement.json").write_text(json.dumps(enforcement), encoding="utf-8")
    else:
        doc.update(enforcement)
    _project(root, doc, {})
    found = [item for item in key_deviations(Headrace(str(root)))]
    keys = {item["key"] if "family" not in item else "languages" for item in found}
    assert path in keys, found


def test_the_instructions_point_to_a_tool_that_answers():
    """The documents say what the pointer leads to"""
    readme, config, agents, log = ((ROOT / name).read_text(encoding="utf-8") for name in (
        "docs/GUIDE.md", "CONFIG.md", "docs/AGENTS.md", "docs/CHANGELOG.md"))
    words = ("`deviations`, every key whose value in effect differs from its default, with its value and its source "
             "(the rules file or `.headrace/enforcement.json`, a family file or a `languages` entry, or the environment)")
    assert words in readme and words in config and words in log
    assert "`deviations` lists every key away from its default" in agents


# ---------- the review of 9be22b08: L2 (enforcement.rules), L3 (the list itself), L4 (what is in effect) ----------

def _rules_named(root) -> str:
    from headrace import mcp_sections, mcp_server
    saved, mcp_sections.path_shown = mcp_sections.path_shown, lambda shown: "/p"
    try:
        lines = mcp_server.server_instructions(Headrace(str(root))).splitlines()
    finally:
        mcp_sections.path_shown = saved
    return next((line for line in lines if line.startswith(mcp_deviations.HEAD)), "")


def test_rules_in_the_enforcement_file_have_that_file_as_their_source(tmp_path):
    root = _project(tmp_path / "p", files={".headrace/enforcement.json": json.dumps(
        {"enforcement": {"rules": [{"name": "lax", "check_type": "pre-write", "threshold": 90}]}})})
    assert [(item["key"], item["source"]) for item in _status(root)["deviations"]] == [
        ("enforcement.rules", ".headrace/enforcement.json")]


@pytest.mark.parametrize("change", [{"threshold": 70}, {"blocking": False}], ids=["threshold", "blocking"])
def test_the_default_rules_with_one_value_changed_are_named_and_listed(tmp_path, change):
    """The rules are compared whole, not by their names. Mutant: compared by names only"""
    from headrace.enforcement import EnforcementLayer
    rules = [{"name": r.name, "check_type": r.check_type, "description": r.description, "threshold": r.threshold,
              "blocking": r.blocking} for r in EnforcementLayer.DEFAULT_RULES]
    rules[0].update(change)
    root = _project(tmp_path / "p", {"enforcement": {"rules": rules}})
    assert "enforcement.rules 'pre_write_check', 'post_write_verify', 'critical_violations'" in _rules_named(root)
    assert [item["key"] for item in _status(root)["deviations"]] == ["enforcement.rules"]


def test_four_rules_are_named_by_three_names_and_a_count(tmp_path):
    """Mutant: more than three names"""
    rules = [{"name": f"r{n}", "check_type": "pre-write", "threshold": 50 + n} for n in range(1, 5)]
    root = _project(tmp_path / "p", {"enforcement": {"rules": rules}})
    assert "enforcement.rules 'r1', 'r2', 'r3' and 1 more" in _rules_named(root)


def test_an_empty_list_is_not_listed(tmp_path):
    """Mutant: any written value of a key whose default is UNSET listed"""
    root = _project(tmp_path / "p", {"naming": {"ignore": []}, "duplication": {"ignore": []},
                                     "forbidden_patterns": {"ignore_names": []}})
    assert "deviations" not in _status(root)


def test_the_shared_keys_come_in_the_order_of_the_key_table(tmp_path):
    """A rules-file key, language and an enforcement key: in the table's order. Mutant: not sorted"""
    root = _project(tmp_path / "p", {"size": {"max_file_lines": 400}, "language": "python",
                                     "enforcement": {"enabled": False}})
    assert [item["key"] for item in _status(root)["deviations"]] == [
        "size.max_file_lines", "enforcement.enabled", "language"]


def test_an_r_family_turning_its_test_check_on_is_listed(tmp_path):
    """The R family's default of test_presence.enabled is false. Mutant: taken as true"""
    root = _project(tmp_path / "p", {"languages": {"r": {"test_presence": {"enabled": True}}}}, {**PYTHON, **R})
    assert {"key": "test_presence.enabled", "family": "r", "value": True,
            "source": ".headrace/rules.yaml: languages.r"} in _status(root)["deviations"]


def test_a_newer_format_version_is_not_listed(tmp_path):
    """version 2 is read as the newest format this program knows (Q7): its value in effect is the default"""
    assert "deviations" not in _status(_project(tmp_path / "p", {"version": 2}))


def test_a_family_the_project_does_not_read_is_not_listed(tmp_path):
    """The lead's ruling on the review's L4: deviations lists what is in effect; a family family_notes marks as not
    read has no value in effect (family_notes names it). Mutant: every family's rules listed"""
    root = _project(tmp_path / "p", files={".headrace/rules.go.yaml": "size: {max_file_lines: 400}\n"})
    status = _status(root)
    assert status["family_notes"] == {"go": "not read in this project"}
    assert "deviations" not in status


def test_a_family_list_that_appends_nothing_is_at_its_default(tmp_path):
    """The lead's ruling on the review's L4: {append: []} adds nothing to the shared list"""
    root = _project(tmp_path / "p", {"languages": {"python": {"naming": {"ignore": {"append": []}}}}})
    assert "deviations" not in _status(root)
