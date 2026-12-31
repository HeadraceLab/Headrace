"""`headrace check --format sarif`: one SARIF 2.1.0 log, a rendering of the result check --format json gives (the
serialiser's values), with one rule per kind of finding (core_findings), one result per violation in the result's
order, the skipped checks and the files not checked as notifications, and the verdict values as the invocation's
properties. The structure is checked against the standard's required properties of the subset Headrace writes
(_sarif_check, a checker of this test, no dependency); the conformance suite compares its fields with the reference
(cli.check.sarif in core_result_fields.ENTRY_POINTS, read by conformance.result_calls)."""
import json
from urllib.parse import unquote

import pytest

from _sarif_check import sarif_problems
from conformance.entry_calls import cli
from conformance.result_projects import VARIANTS, build
from headrace._version import __version__
from headrace.core_findings import BY_NAME as KINDS, KINDS as KIND_ROWS
from headrace.core_findings_texts import EXPLANATIONS
from headrace.cli_sarif import LEVELS


def _sarif(root, *argv):
    code, out = cli(root, "check", *argv, "--format", "sarif")
    return code, json.loads(out)


def _json(root, *argv):
    code, out = cli(root, "check", *argv, "--format", "json")
    return code, json.loads(out)


def _message(violation):
    suggestion = violation["suggestion"]
    return violation["message"] + (f"\nSuggestion: {suggestion}" if suggestion else "")


def _same_findings(log, answer):
    """Every violation of the JSON answer is a result and the reverse, with equal level, path, line and message"""
    results = log["runs"][0]["results"]
    assert len(results) == len(answer["violations"])
    for result, violation in zip(results, answer["violations"]):
        assert result["ruleId"] == violation["type"]
        assert result["level"] == LEVELS[violation["severity"]]
        assert result["message"]["text"] == _message(violation)
        places = result.get("locations", [])
        if violation["file"]:
            location = places[0]["physicalLocation"]
            assert unquote(location["artifactLocation"]["uri"]) == violation["file"]
            assert location["artifactLocation"]["uriBaseId"] == "%SRCROOT%"
            assert location.get("region", {}).get("startLine", 0) == violation["line"]
        else:
            assert places == []


@pytest.mark.parametrize("variant", VARIANTS)
@pytest.mark.parametrize("target", [".", "src/case.py"], ids=["directory", "file"])
def test_the_log_is_valid_and_holds_the_findings_of_the_json_output(variant, target, tmp_path):
    root = build(tmp_path, variant)
    if variant == "multi" and target != ".":
        target = "ana/R/model.R"
    code, log = _sarif(root, target)
    json_code, answer = _json(root, target)
    assert sarif_problems(log) == []
    _same_findings(log, answer)
    invocation = log["runs"][0]["invocations"][0]
    assert code == json_code == invocation["exitCode"] and invocation["executionSuccessful"] is True
    # the records of cuts are the properties of the notifications of their lines (design K3), not invocation properties
    placed = ("violations", "skipped_checks", "skips")
    assert invocation["properties"] == {key: value for key, value in answer.items() if key not in placed}
    assert list(invocation["properties"]) == [key for key in answer if key not in placed]
    notes = [item["message"]["text"] for item in invocation["toolExecutionNotifications"] if "locations" not in item]
    assert notes == answer["skipped_checks"]
    assert [{**item["properties"], "note": item["message"]["text"]} for item in invocation["toolExecutionNotifications"]
            if "locations" not in item and "properties" in item] == answer["skips"]


def test_the_driver_names_headrace_its_version_and_a_rule_per_kind_in_the_table_s_order(tmp_path):
    driver = _sarif(build(tmp_path, "plain"), ".")[1]["runs"][0]["tool"]["driver"]
    assert driver["name"] == "Headrace" and driver["version"] == __version__
    # every kind of the table but a second opinion's, which is a rule only where the rules name one
    assert [rule["id"] for rule in driver["rules"]] == [kind.name for kind in KIND_ROWS if kind.name != "second_opinion"]
    for rule in driver["rules"]:
        words = EXPLANATIONS[rule["id"]]
        assert rule["shortDescription"]["text"] == words["description"]
        assert rule["fullDescription"]["text"].startswith(words["description"])
        assert all(fix in rule["fullDescription"]["text"] for fix in words["common_fixes"])
        assert rule["defaultConfiguration"]["level"] == LEVELS[KINDS[rule["id"]].severity]
    assert "informationUri" not in driver and all("helpUri" not in rule for rule in driver["rules"])


def test_each_result_names_its_rule_by_index(tmp_path):
    run = _sarif(build(tmp_path, "plain"), ".")[1]["runs"][0]
    rules = run["tool"]["driver"]["rules"]
    assert run["results"] and all(rules[result["ruleIndex"]]["id"] == result["ruleId"] for result in run["results"])


def test_a_baseline_in_use_marks_each_result(tmp_path):
    """unchanged for a finding the baseline knows, new for the others (a worsened one keeps `was` in its
    properties); no baselineState without a baseline"""
    _, log = _sarif(build(tmp_path / "b", "baseline"), ".")
    _, answer = _json(build(tmp_path / "b2", "baseline"), ".")
    states = [result["baselineState"] for result in log["runs"][0]["results"]]
    assert states == ["unchanged" if v["baseline"] == "known" else "new" for v in answer["violations"]]
    assert {"unchanged", "new"} <= set(states)
    worsened = [r for r, v in zip(log["runs"][0]["results"], answer["violations"]) if v["baseline"] == "worsened"]
    assert worsened and all(r["properties"]["was"] for r in worsened)
    plain = _sarif(build(tmp_path / "p", "plain"), ".")[1]
    assert all("baselineState" not in result for result in plain["runs"][0]["results"])


def test_an_empty_result(tmp_path):
    root = tmp_path / "empty"
    (root / "src").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src" / "fine.py").write_text("def fine_value():\n    return 1\n", encoding="utf-8")
    (root / "tests").mkdir()
    (root / "tests" / "test_fine.py").write_text("from src.fine import fine_value\n\n\ndef test_fine_value():\n"
                                                 "    assert fine_value() == 1\n", encoding="utf-8")
    code, log = _sarif(root, ".")
    assert code == 0 and sarif_problems(log) == [] and log["runs"][0]["results"] == []


def test_a_path_with_a_space_a_non_ascii_name_a_hash_and_a_percent_is_percent_encoded(tmp_path):
    """A space, a non-ASCII letter, '#' (a fragment) and '%' (an escape) are encoded. Mutant: '#' and '%' left as
    they are (quote(path, safe="/#%"))"""
    root = tmp_path / "names"
    (root / "my src").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    names = {"my src/K\u00e4se.py": "my%20src/K%C3%A4se.py", "my src/n#1.py": "my%20src/n%231.py",
             "my src/p%20.py": "my%20src/p%2520.py"}
    for rel in names:
        (root / rel).write_text("def BadName():\n    return 1\n", encoding="utf-8")
    _, log = _sarif(root, ".")
    _, answer = _json(root, ".")
    assert sarif_problems(log) == []
    _same_findings(log, answer)
    uris = {r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] for r in log["runs"][0]["results"]}
    assert uris == set(names.values())


def test_a_file_not_checked_is_a_notification_with_its_summary(tmp_path):
    root = build(tmp_path, "plain")
    import yaml  # the exemption in the file's own list: a second exemptions key would be a duplicate (C03-7)
    path = root / ".headrace" / "rules.yaml"
    rules = yaml.safe_load(path.read_text(encoding="utf-8"))
    rules["exemptions"] = [{"pattern": "src/fine.py", "reason": "generated"}]
    path.write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    for target, expected in ((".", "src/fine.py"), ("src/fine.py", "src/fine.py")):
        log = _sarif(root, target)[1]
        located = [item for item in log["runs"][0]["invocations"][0]["toolExecutionNotifications"]
                   if "locations" in item]
        assert [item["message"]["text"] for item in located] == [
            "⏭️ exempt from checks: src/fine.py (generated)"]
        assert [item["level"] for item in located] == ["note"]
        uri = located[0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
        assert uri == expected


@pytest.mark.parametrize("argv", [("--severity", "warning"), ("--severity", "error"), ("--no-baseline",)])
def test_the_filters_and_the_exit_code_behave_as_for_json(argv, tmp_path):
    root = build(tmp_path, "baseline")
    code, log = _sarif(root, ".", *argv)
    json_code, answer = _json(root, ".", *argv)
    assert code == json_code
    _same_findings(log, answer)


def test_the_output_is_ascii_and_the_same_in_the_plain_mode(tmp_path):
    root = build(tmp_path, "plain")
    text = cli(root, "check", ".", "--format", "sarif")[1]
    assert text.isascii() and cli(root, "check", ".", "--format", "sarif", "--plain")[1] == text


def test_the_checker_finds_what_breaks_the_standard():
    """The checker of this test rejects a log without a message, with a level outside the standard's, with a ruleIndex
    that names another rule, with an unencoded space in a uri and with a property the standard does not define"""
    rules = [{"id": "naming"}]
    bad = {"version": "2.1.0", "runs": [{"tool": {"driver": {"name": "Headrace", "rules": rules}}, "results": [
        {"ruleId": "naming"}, {"ruleId": "naming", "level": "info", "message": {"text": "x"}},
        {"ruleId": "size", "ruleIndex": 0, "message": {"text": "x"}},
        {"ruleId": "naming", "message": {"text": "x"},
         "locations": [{"physicalLocation": {"artifactLocation": {"uri": "a b.py"}}}]},
        {"ruleId": "naming", "message": {"text": "x"}, "severity": "error"}]}]}
    problems = sarif_problems(bad)
    assert sorted({problem.split(":")[0].split(".")[0] for problem in problems}) == [
        f"results[{number}]" for number in range(5)], problems
    assert sarif_problems({"version": "2.1.0", "runs": []}) == ["log: runs is a non-empty array"]


# The SARIF rule of the dependency kind, as the log describes it to every project (its shortDescription is the
# explanation of explain_violation): pinned, so that a change of that text is seen (the designer's answer 39 added the
# allowed_dependencies clause and fix)
DEPENDENCY_DESCRIPTION = (
    "dependency direction checks keep the layers from becoming coupled to each other: a layer must not import the "
    "layers in its forbidden_dependencies, and the forbidden_packages of a layer, or of the rules file for every file, "
    "name external packages that must not be imported (a message such as \"layer 'views' must not import the package "
    "'sqlalchemy'\"); an entry of a layer's allowed_dependencies lets one of its files depend on one forbidden layer, "
    "with a reason")
DEPENDENCY_FIXES = (
    "\n\nCommon fixes:\n- decouple modules through interfaces\n- use dependency injection\n"
    "- follow the layered architecture\n- for a forbidden package, move the code that uses the package into the layer "
    "the suggestion names, or into one of the layers it lists\n- for a package no file may import, remove the import "
    "or replace the package with one the rules allow\n- for one file that must keep a forbidden dependency for now, "
    "allow it in its layer's allowed_dependencies with from (the file), to (the layer) and a reason")


def test_the_dependency_rule_s_description_is_pinned(tmp_path):
    driver = _sarif(build(tmp_path, "plain"), ".")[1]["runs"][0]["tool"]["driver"]
    rule = next(rule for rule in driver["rules"] if rule["id"] == "dependency")
    assert rule["shortDescription"]["text"] == DEPENDENCY_DESCRIPTION
    assert rule["fullDescription"]["text"] == DEPENDENCY_DESCRIPTION + DEPENDENCY_FIXES


def test_a_project_whose_rules_name_a_second_opinion_has_its_rule_and_every_index_points_to_its_rule(tmp_path):
    log = _sarif(build(tmp_path, "opinion"), ".")[1]["runs"][0]
    rules = [rule["id"] for rule in log["tool"]["driver"]["rules"]]
    assert rules == [kind.name for kind in KIND_ROWS]
    found = [result for result in log["results"] if result["ruleId"] == "second_opinion"]
    assert found and all(rules[result["ruleIndex"]] == result["ruleId"] for result in log["results"])
