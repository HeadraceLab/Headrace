"""The one serialiser of a check result (headrace.core_result_json, stage S1 of the structure plan): a slot without a
value is left out and the others keep the layout's order; and where the builders before S1 computed one value in two
ways that differ for some input a builder can be given, each way is kept as a variant (core_result_layouts.VARIANTS)
and gives what its builder gave. Each test below constructs such an input."""
from types import SimpleNamespace

import pytest

from headrace.checkers.base import Violation
from headrace.core import CheckResult
from headrace.core_result_json import UnnamedKey, answer, value, violation
from headrace.enforcement import EnforcementResult


def _result(**changes):
    result = CheckResult(file="a.py", violations=[Violation("naming", "warning", "m", 3, "a.py", "s")],
                         risk_score=10, go_ahead=True, summary="ok", risk_level="low")
    result.__dict__.update(changes)
    return result


def test_the_answer_keeps_the_layout_order_and_leaves_out_a_slot_without_a_value():
    found = answer("mcp.check_new_code", _result())
    assert list(found) == ["file", "risk_score", "go_ahead", "risk_level", "summary", "violations", "skipped_checks",
                           "skipped_checks_count", "skips", "skips_count", "thresholds", "score_points"]
    found = answer("mcp.check_new_code", _result(go_ahead=False, block_reason="r", baseline={"known": 1}))
    assert list(found)[-2:] == ["block_reason", "baseline"]


def test_an_own_key_is_given_by_the_entry_point_and_left_out_when_not_given():
    assert list(answer("mcp.check_file", _result())) == list(answer("mcp.check_new_code", _result()))
    assert list(answer("mcp.check_file", _result(), own={"known_violations": []}))[-1] == "known_violations"


def test_the_risk_level_of_an_empty_attribute_is_derived_for_mcp_and_left_out_by_check_json():
    result = _result(risk_level="")
    assert answer("mcp.check_new_code", result)["risk_level"] == "low"
    assert "risk_level" not in answer("cli.check.json:file", result, shown=[])
    assert answer("mcp.enforcement_check", SimpleNamespace(**{**vars(result), "violations": []}))["risk_level"] == ""


def test_baseline_none_is_left_out_by_the_tools_and_given_as_none_by_check_json():
    result = _result(baseline=None)
    assert "baseline" not in answer("mcp.check_new_code", result)
    assert answer("cli.check.json:file", result, shown=[])["baseline"] is None


def test_skipped_checks_none_is_an_empty_list_for_a_check_result_and_an_error_when_carried():
    assert answer("mcp.check_new_code", _result(skipped_checks=None))["skipped_checks"] == []
    with pytest.raises(TypeError):
        answer("mcp.enforcement_check", EnforcementResult(passed=True, message="", skipped_checks=None))


def test_the_reason_of_an_enforcement_result_is_carried_whatever_its_go_ahead():
    outcome = EnforcementResult(passed=True, message="", go_ahead=True, block_reason="r")
    assert answer("mcp.enforcement_check", outcome, own={})["block_reason"] == "r"
    assert "block_reason" not in answer("mcp.check_new_code", _result(block_reason="r"))
    assert answer("api.check_before_write", _result(block_reason="r"))["block_reason"] is None
    assert answer("api.check_before_write", _result(go_ahead=False, block_reason="r"))["block_reason"] == "r"


def test_the_enforcement_layer_lists_the_finding_s_own_attribute_mapping():
    result = _result()
    result.violations[0].extra = 1
    listed = answer("api.check_before_write", result)["violations"]
    assert listed[0] is result.violations[0].__dict__
    assert "extra" not in answer("mcp.check_new_code", result)["violations"][0]


def test_the_forms_of_a_violation():
    item = Violation("size", "warning", "m", 4, "a.py", "s")
    item.baseline, item.was = "worsened", 40
    assert list(violation(item)) == ["type", "severity", "message", "line", "file", "suggestion", "baseline", "was"]
    # report's suggestion follows its keys and marks of before (step 4 of the result design)
    assert list(violation(item, "report")) == ["type", "severity", "message", "file", "line", "baseline", "was",
                                               "suggestion"]


def test_the_directory_s_computed_values_take_the_layout_s_order():
    found = answer("cli.check.json:directory", _result(), shown=[], computed={
        "files_checked": 1, "project_findings": 3}, context={"files": []})
    assert list(found)[-3:] == ["files", "project_findings", "files_checked"]


@pytest.mark.parametrize("own,computed", [({"total_extra": 1}, {}), ({}, {"zz": 2})])
def test_a_value_no_slot_names_is_an_error_that_names_the_key_and_the_layout(own, computed):
    with pytest.raises(UnnamedKey, match=r"cli\.check\.json:file .*(total_extra|zz)"):
        answer("cli.check.json:file", _result(), shown=[], own=own, computed=computed)


def test_a_report_total_its_summary_layout_does_not_name_is_an_error():
    with pytest.raises(UnnamedKey, match="total_extra"):
        answer("cli.report.json:directory", [], shown=[], own={"summary": {"total_files": 1, "total_extra": 1}})


def test_a_check_value_the_spliced_layout_does_not_name_is_an_error():
    """report's top level splices check's layout: a computed value of check's answer that check's layout does not name
    is a programming error there too"""
    with pytest.raises(UnnamedKey, match=r"cli\.check\.json:directory .*zz"):
        answer("cli.report.json:directory", [], shown=[], own={"summary": {"total_files": 1}},
               context={"check": {"source": _result(), "shown": [], "computed": {"zz": 2}, "context": {"files": []}}})


def test_report_s_layouts_splice_check_s_fields_after_its_own_keys_and_before_its_numbers():
    from headrace.core_result_layouts import spliced
    keys = [name.partition("@")[0] for name in spliced("cli.report.json:file")]
    assert keys == ["summary", "files", "violations", "suggestions", "skipped_checks", "unmeasured_functions",
                    "unreadable_dirs", "file", "risk_score", "go_ahead", "skips", "thresholds", "risk_level",
                    "baseline",
                    "score_points", "block_reason", "project_findings", "languages", "subprojects", "language_marks",
                    "layer_violations",
                    "unread_sources", "files_checked", "files_not_checked", "links_not_entered", "directories_not_entered",
                    "analysis_modes",
                    "base", "analysis_mode",
                    "second_opinion", "total_functions",
                    "edges_cut"]  # last: the whole of a cut of the dependency edges (ledger row N-258)
    keys = [name.partition("@")[0] for name in spliced("cli.report.json:files[]")]
    assert keys == ["file", "risk_score", "go_ahead", "risk_level", "violations_count", "skipped_checks",
                    "skips", "score_points", "block_reason", "analysis_mode", "second_opinion"]


def test_pre_flight_counts_the_counted_findings_only():
    result = _result(violations=[Violation("naming", "warning", "m", 1, "a.py", "s"),
                                 Violation("size", "warning", "n", 2, "a.py", "t")])
    result.violations[0].baseline = "known"
    found = answer("mcp.pre_flight_check", result, own={"recommendations": []})
    assert found["violations_count"] == 1 and len(found["violations"]) == 1


@pytest.mark.parametrize("score,level", [(29, "low"), (30, "medium")])
def test_the_derived_risk_level_takes_60_as_its_threshold(score, level):
    """At half of 60 a passing result is medium (core_score.risk_level_of): 29 is low, 30 medium"""
    assert value("risk_level@derived", _result(risk_level="", risk_score=score)) == level


def test_a_finding_without_file_is_an_empty_file_for_mcp_and_an_error_for_check_and_report_json():
    item = SimpleNamespace(type="x", severity="info", message="m", line=1, suggestion="s")
    assert violation(item)["file"] == ""
    for form in ("check", "report"):
        with pytest.raises(AttributeError):
            violation(item, form)


def test_value_reads_one_slot_before_the_answer_is_built():
    assert value("risk_level@derived", _result(risk_level="", go_ahead=False)) == "high"
    assert value("baseline", _result()) is None
