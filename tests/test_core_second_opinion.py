"""The second opinion in a file's result, with nothing enabled on the host (design 2.4 rows 1 and 2, D3.1 to D3.3, 1.5
row 2): the kind second_opinion of the finding table, violations[].source, the result's field second_opinion, the
note in skipped_checks, and the error-level finding of required: true; end to end at `headrace check <file>`."""
import json
import subprocess

import pytest
import yaml

from conformance.entry_calls import cli
from headrace import Headrace
from headrace.core_findings import BY_NAME, BY_SEVERITY, EXEMPTIBLE, MESSAGE, NOT_ACCEPTED
from headrace.core_second_opinion import DECIDES, KIND
from headrace.core_second_opinion_reasons import NOTE, OUTSIDE_FILES_NOTE, REASONS

COMMAND = ["tools/second-opinion", "--strict"]
OPINION = {"command": COMMAND, "name": "reviewer"}
NOT_ENABLED = "second opinion of 'reviewer' (external commands are not enabled for this project on this host)"
REQUIRED = ("the second opinion of 'reviewer' is required and was not given: external commands are not enabled for "
            "this project on this host")
FINE = "def fine_value():\n    return 1\n"
TEST = "from src.fine import fine_value\n\n\ndef test_fine_value():\n    assert fine_value() == 1\n"


def _project(tmp_path, rules, files=None):
    (tmp_path / ".headrace").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    for rel, text in {"src/fine.py": FINE, "tests/test_fine.py": TEST, **(files or {})}.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    return tmp_path


def _check(tmp_path, opinion, rel="src/fine.py", rules=None, files=None):
    return Headrace(str(_project(tmp_path, {**(rules or {}), "second_opinion": opinion}, files))).check_file(rel)


@pytest.fixture(autouse=True)
def no_process(monkeypatch):
    """Nothing is enabled: a check that starts any process fails the test"""
    def refuse(*args, **kwargs):
        raise AssertionError(f"a process was started: {args!r}")
    monkeypatch.setattr(subprocess, "Popen", refuse)


# ---------- the table ----------

def test_the_finding_table_holds_the_kind():
    kind = BY_NAME[KIND]
    assert KIND == "second_opinion"
    assert kind.points == BY_SEVERITY and kind.identity == MESSAGE
    assert not kind.baseline_accepts and KIND in NOT_ACCEPTED
    assert kind.exemptible and KIND in EXEMPTIBLE
    assert kind.rule_ids == () and kind.level_keys == ()  # no rule of the built-in engine makes it or sets its level
    assert kind.note_label == "second opinion" and kind.note_prefixes == ("second opinion",)
    assert kind.check == ("core_second_opinion.py",)


def test_explain_violation_has_the_text_of_the_kind():
    from headrace.core_findings_texts import EXPLANATIONS
    text = EXPLANATIONS[KIND]
    assert "source" in text["description"] and "second_opinion.decides" in text["description"]
    assert any("required" in fix for fix in text["common_fixes"])


# ---------- a command named, nothing enabled (1.5 row 2; 2.4 row 1) ----------

def test_without_required_the_file_is_not_checked_by_the_opinion_and_keeps_its_verdict(tmp_path):
    result = _check(tmp_path / "a", OPINION)
    plain = Headrace(str(_project(tmp_path / "b", {}))).check_file("src/fine.py")
    assert NOT_ENABLED in result.skipped_checks and NOT_ENABLED == NOTE.format(name="reviewer",
                                                                              reason=REASONS["not_enabled"])
    assert result.second_opinion == {"source": "reviewer", "state": "not_checked", "reason": "not_enabled",
                                     "findings": 0, "decides": False}
    assert (result.go_ahead, result.risk_score, result.score_points, result.block_reason, result.summary) == (
        plain.go_ahead, plain.risk_score, plain.score_points, plain.block_reason, plain.summary)
    assert [v.type for v in result.violations] == [v.type for v in plain.violations]
    assert [note for note in result.skipped_checks if note != NOT_ENABLED] == plain.skipped_checks


def test_with_required_the_absence_is_one_error_level_finding_and_no_file_passes(tmp_path):
    result = _check(tmp_path, {**OPINION, "required": True})
    found = [v for v in result.violations if v.type == KIND]
    assert [(v.severity, v.message, v.file, v.line, v.source) for v in found] == [
        ("error", REQUIRED, "src/fine.py", 0, "reviewer")]
    # the finding shows the argument list and says that a person enables it or sets required: false
    assert "tools/second-opinion --strict" in found[0].suggestion
    assert "HEADRACE_EXTERNAL_COMMANDS" in found[0].suggestion and "--external-commands" in found[0].suggestion
    assert "second_opinion.required: false" in found[0].suggestion
    assert not result.go_ahead and result.score_points == {"second_opinion": 30}
    assert NOT_ENABLED in result.skipped_checks  # the note stays beside it
    assert result.second_opinion == {"source": "reviewer", "state": "not_checked", "reason": "not_enabled",
                                     "findings": 1, "decides": True}


def test_a_finding_of_the_kind_carries_source_and_no_rule(tmp_path):
    result = _check(tmp_path, {**OPINION, "required": True})
    own = vars(next(v for v in result.violations if v.type == KIND))
    assert own["source"] == "reviewer" and "rule_id" not in own and "rule_source" not in own
    assert all("source" not in vars(v) for v in result.violations if v.type != KIND)


def test_the_reason_and_the_summary_say_that_the_opinion_decides(tmp_path):
    result = _check(tmp_path, {**OPINION, "required": True})
    clause = "; the second opinion of 'reviewer' decides: without its findings this file passes"
    assert clause == DECIDES.format(name="reviewer")
    assert result.block_reason == "error-level violations exist" + clause
    # the clause ends the summary, after its parentheses (the lead's ruling on the second review, 2026-11-30)
    assert result.summary == f"❌ high risk (30/100, error-level violations exist, does not pass): " \
                             f"1 error, 0 warnings, 0 info{clause}"


def test_decides_is_false_when_the_other_findings_fail_the_file_alone(tmp_path):
    rules = {"forbidden_patterns": {"dangerous_calls": True, "severity": "error"}}
    result = _check(tmp_path, {**OPINION, "required": True}, "src/bad.py", rules,
                    {"src/bad.py": "def run(text):\n    return eval(text)\n"})
    assert not result.go_ahead
    assert result.second_opinion == {"source": "reviewer", "state": "not_checked", "reason": "not_enabled",
                                     "findings": 1, "decides": False}
    assert "decides" not in result.block_reason and "decides" not in result.summary


# ---------- the setting is unusable (2.4 row 2) ----------

@pytest.mark.parametrize("opinion, name", [({"command": "tools/second-opinion --strict", "name": "reviewer"}, "reviewer"),
                                           ({"command": [], "required": False}, "second_opinion"),
                                           ({"required": True}, "second_opinion")])
def test_an_unusable_setting_is_not_checked_with_its_reason(opinion, name, tmp_path):
    result = _check(tmp_path, opinion)
    note = f"second opinion of '{name}' (second_opinion.command is not a list of arguments)"
    assert note in result.skipped_checks
    assert result.second_opinion["state"] == "not_checked" and result.second_opinion["reason"] == "bad_setting"
    assert result.second_opinion["source"] == name


def test_a_wrong_command_with_required_still_blocks(tmp_path):
    result = _check(tmp_path, {"command": "tools/second-opinion --strict", "required": True, "name": "reviewer"})
    found = [v for v in result.violations if v.type == KIND]
    assert [(v.severity, v.message) for v in found] == [("error", (
        "the second opinion of 'reviewer' is required and was not given: second_opinion.command is not a list of "
        "arguments"))]
    assert "write second_opinion.command as a list of arguments" in found[0].suggestion
    assert not result.go_ahead and result.second_opinion["decides"]


def test_a_wrong_required_is_read_as_true_and_blocks(tmp_path):
    result = _check(tmp_path, {**OPINION, "required": "no"})
    assert not result.go_ahead and [v.severity for v in result.violations if v.type == KIND] == ["error"]


# ---------- the files it is asked about ----------

def test_a_file_outside_files_gets_its_note_and_required_does_not_reach_it(tmp_path):
    result = _check(tmp_path, {**OPINION, "required": True, "files": ["lib/**"]})
    assert OUTSIDE_FILES_NOTE == "second opinion (the file is outside second_opinion.files)"
    assert OUTSIDE_FILES_NOTE in result.skipped_checks and NOT_ENABLED not in result.skipped_checks
    assert result.go_ahead and not [v for v in result.violations if v.type == KIND]
    assert result.second_opinion == {"source": "reviewer", "state": "not_asked", "findings": 0, "decides": False}


def test_an_exclusion_of_files_takes_a_file_out(tmp_path):
    inside = _check(tmp_path / "a", {**OPINION, "files": ["src/**", "!src/generated/**"]})
    outside = _check(tmp_path / "b", {**OPINION, "files": ["src/**", "!src/fine.py"]})
    assert inside.second_opinion["state"] == "not_checked" and outside.second_opinion["state"] == "not_asked"


def test_a_file_exempt_from_the_check_is_not_asked_and_carries_the_exemption_s_note(tmp_path):
    rules = {"exemptions": [{"pattern": "src/fine.py", "reason": "reviewed by hand", "checks": ["second_opinion"]}]}
    result = _check(tmp_path, {**OPINION, "required": True}, rules=rules)
    assert "second_opinion (file exempt from this check: reviewed by hand)" in result.skipped_checks
    assert not [note for note in result.skipped_checks if note.startswith("second opinion")]
    assert result.go_ahead and not [v for v in result.violations if v.type == KIND]
    assert result.second_opinion == {"source": "reviewer", "state": "not_asked", "findings": 0, "decides": False}


@pytest.mark.parametrize("rel, rules", [
    ("src/fine.py", {"exemptions": [{"pattern": "src/fine.py", "reason": "kept as it is"}]}),
    ("src/fine.py", {"scope": ["lib/**"]}),
    ("docs/notes.txt", {}),
    ("src/missing.py", {}),
    ("../outside.py", {}),
])
def test_a_file_no_check_runs_for_is_not_asked(rel, rules, tmp_path):
    result = _check(tmp_path, {**OPINION, "required": True}, rel, rules, {"docs/notes.txt": "notes\n"})
    assert result.second_opinion == {"source": "reviewer", "state": "not_asked", "findings": 0, "decides": False}
    assert not [note for note in result.skipped_checks if "second opinion" in note or "second_opinion" in note]
    assert not [v for v in result.violations if v.type == KIND]


def test_a_file_with_a_parse_error_is_asked_as_every_file_a_check_runs_for(tmp_path):
    result = _check(tmp_path, OPINION, "src/broken.py", files={"src/broken.py": "def broken(:\n    return 1\n"})
    assert NOT_ENABLED in result.skipped_checks and result.second_opinion["state"] == "not_checked"


# ---------- every built-in check exempt is still "exempt from every check" ----------

def test_a_file_exempt_from_every_built_in_check_by_name_is_not_checked_without_an_opinion_only(tmp_path):
    """The lead's ruling of 2026-11-30 (decision 4 changed): an entry of the built-in checks alone exempts the file
    wholly in a project without an opinion, as before; where the rules name one, the opinion is still asked"""
    built_in = [name for name in EXEMPTIBLE if name != KIND]
    rules = {"exemptions": [{"pattern": "src/fine.py", "reason": "kept as it is", "checks": built_in}]}
    with_opinion = _check(tmp_path / "a", OPINION, rules=rules)
    without = Headrace(str(_project(tmp_path / "b", rules))).check_file("src/fine.py")
    assert without.risk_level == "not_checked" and without.skipped_checks == ["file exempt: kept as it is"]
    assert with_opinion.second_opinion["state"] == "not_checked" and with_opinion.risk_level != "not_checked"


# ---------- a project without the section ----------

def test_a_project_without_the_section_has_no_field_and_no_note(tmp_path):
    result = Headrace(str(_project(tmp_path, {"size": {"max_file_lines": 40}}))).check_file("src/fine.py")
    assert not hasattr(result, "second_opinion")
    assert not [note for note in result.skipped_checks if "second opinion" in note]


def test_a_section_that_names_no_opinion_has_no_field(tmp_path):
    result = _check(tmp_path, {"name": "reviewer", "files": ["src/**"]})
    assert not hasattr(result, "second_opinion")


# ---------- end to end at `headrace check <file>` ----------

def test_check_file_json_carries_the_field_the_note_and_the_source(tmp_path):
    root = _project(tmp_path, {"second_opinion": {**OPINION, "required": True}})
    code, out = cli(root, "check", "src/fine.py", "--format", "json")
    answer = json.loads(out)
    assert code == 1 and answer["go_ahead"] is False
    assert answer["second_opinion"] == {"source": "reviewer", "state": "not_checked", "reason": "not_enabled",
                                        "findings": 1, "decides": True}
    found = [v for v in answer["violations"] if v["type"] == "second_opinion"]
    assert [(v["source"], v["severity"], v["message"]) for v in found] == [("reviewer", "error", REQUIRED)]
    assert NOT_ENABLED in answer["skipped_checks"] and answer["score_points"] == {"second_opinion": 30}
    assert list(found[0])[-1] == "source"  # after the keys a finding had before


def test_check_file_json_without_required_passes_with_the_built_in_verdict(tmp_path):
    root = _project(tmp_path, {"second_opinion": OPINION})
    code, out = cli(root, "check", "src/fine.py", "--format", "json")
    answer = json.loads(out)
    assert code == 0 and answer["go_ahead"] is True and NOT_ENABLED in answer["skipped_checks"]
    assert answer["second_opinion"] == {"source": "reviewer", "state": "not_checked", "reason": "not_enabled",
                                        "findings": 0, "decides": False}
    assert all("source" not in v for v in answer["violations"])


def test_check_file_text_shows_the_origin_in_the_tag_and_the_reason(tmp_path):
    root = _project(tmp_path, {"second_opinion": {**OPINION, "required": True}})
    code, out = cli(root, "check", "src/fine.py")
    assert code == 1
    assert f"❌ [second_opinion: reviewer] {REQUIRED}" in out
    assert ("Reason: error-level violations exist; the second opinion of 'reviewer' decides: without its findings "
            "this file passes") in out
    assert f"Skipped: {NOT_ENABLED}" in out


def test_check_file_json_of_a_project_without_the_section_has_no_key(tmp_path):
    root = _project(tmp_path, {"size": {"max_file_lines": 40}})
    answer = json.loads(cli(root, "check", "src/fine.py", "--format", "json")[1])
    assert "second_opinion" not in answer
