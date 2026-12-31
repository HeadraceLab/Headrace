"""The key order of every structured answer that returns a check result, pinned as it is before stage S1 of the
structure plan (characterisation, generated over the projects of conformance.result_projects): for each entry point
and scope, each place of its answer (".", a nested mapping "summary.", the entries of a list "violations[]") and the
distinct orders of its keys there over every input. The values are held by the conformance suite
(test_conformance_results*.py); this file holds the order, which the JSON outputs, the MCP answers and the API objects
show and the conformance suite does not compare."""
import pytest

from conformance.result_key_orders import THRESHOLD_ORDERS as _THRESHOLD_ORDERS, WRITE_ORDERS as _WRITE_ORDERS
from conformance.result_key_orders import NESTING_ORDERS, add_analysis_mode, add_check_project, add_rule_keys
from conformance.result_key_orders import add_second_opinion, add_skips
from conformance.result_key_orders import add_skips_at_top
from conformance.result_key_orders import add_notes_at_top
from conformance.result_key_orders import add_notes_count
from conformance.result_projects import run_all


# The orders of the inputs added after S1's review (the refused and failed writes, conformance.result_projects):
# the answers of safe_write that it does not make, and the reference's thresholds of a file outside size.overrides'
# entries in the limits variant; and those of the files no check runs for (AZL-49): their thresholds in the limits
# variant, which name no source per limit, and check_dependency's answer for an exempt source
_REFUSED = "success error message risk_score violations action"
_NO_SOURCES = "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source overrides"
_ADDED = {
    **{("file", entry): {"thresholds.": {_NO_SOURCES}} for entry in (
        "api.check_file", "api.auto_check", "api.check_bytes", "api.check_file_incremental", "api.check_new_code",
        "cli.check.json", "mcp.check_file", "mcp.check_new_code", "mcp.pre_flight_check")},
    # step 3 of the result design: the API's answer gains skipped_checks as the tool gives it, and check where the
    # write made a check (a write that failed after a pre-write check; not under force)
    **{("file", entry): {".": {_REFUSED + " skipped_checks", _REFUSED + " check skipped_checks"}}
       for entry in ("api.safe_write", "api.safe_write_file", "mcp.safe_write")},
    ("file", "api.safe_write.force"): {".": {_REFUSED + " skipped_checks"}},
    ("file", "mcp.check_dependency"): {".": {"source target source_layer target_layer is_forbidden recommendation "
                                             "summary skipped_checks risk_level"}},
    # check_naming's not-checked mark when no naming check ran (Q6 ruling 5 of 2026-11-25, S0 B-7)
    ("file", "mcp.check_naming"): {".": {"violations_count violations skipped_checks summary risk_level"}},
}

# report --format json's violations: its keys of before and the marks, then the suggestion (step 4)
_REPORT_VIOLATIONS = {f"type severity message file line {marks}suggestion" for marks in ("", "baseline ", "baseline was ")}

ORDERS = {
    ("directory", "cli.check.json"): {
        ".": {
            "file risk_score go_ahead summary violations skipped_checks thresholds risk_level baseline files "
            "unread_sources files_checked files_not_checked",
            "file risk_score go_ahead summary violations skipped_checks thresholds risk_level files "
            "layer_violations unread_sources files_checked files_not_checked",
            "file risk_score go_ahead summary violations skipped_checks thresholds risk_level files "
            "project_findings languages subprojects layer_violations unread_sources files_checked "
            "files_not_checked",
            "file risk_score go_ahead summary violations skipped_checks thresholds risk_level files "
            "project_findings languages subprojects language_marks layer_violations unread_sources files_checked "
            "files_not_checked",
            "file risk_score go_ahead summary violations skipped_checks thresholds risk_level files "
            "unread_sources files_checked files_not_checked",
        },
        "baseline.": {
            "file known new worsened fixed",
        },
        "files[]": {
            "file risk_score go_ahead risk_level violations_count skipped_checks",
            "file risk_score go_ahead risk_level violations_count skipped_checks score_points",
            "file risk_score go_ahead risk_level violations_count skipped_checks score_points block_reason",
        },
        "thresholds.": {
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source",
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source "
            "overrides by_family",
        },
        "violations[]": {
            "type severity message line file suggestion",
            "type severity message line file suggestion baseline",
            "type severity message line file suggestion baseline was",
        },
    },
    # report --format json (step 4 of the result design): its keys of before, then check's fields, then its numbers
    ("directory", "cli.report.json"): {
        ".": {
            f"summary files violations suggestions skipped_checks file risk_score go_ahead thresholds risk_level "
            f"{middle}unread_sources files_checked files_not_checked total_files total_functions total_cycles"
            for middle in ("baseline ", "layer_violations ", "project_findings languages subprojects layer_violations ",
                           "project_findings languages subprojects language_marks layer_violations ", "")
        },
        "baseline.": {
            "file known new worsened fixed",
        },
        "files[]": {f"file risk_score go_ahead risk_level violations_count skipped_checks{tail}"
                    for tail in ("", " score_points", " score_points block_reason")},
        "summary.": {
            "total_files total_functions total_violations total_cycles go_ahead failed_files max_risk_score "
            "project_findings languages subprojects verdict files_checked files_not_checked unread_sources",
            "total_files total_functions total_violations total_cycles go_ahead failed_files max_risk_score "
            "verdict files_checked files_not_checked baseline unread_sources",
            "total_files total_functions total_violations total_cycles go_ahead failed_files max_risk_score "
            "verdict files_checked files_not_checked unread_sources",
        },
        "summary.baseline.": {
            "file known new worsened fixed",
        },
        "thresholds.": {
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source",
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source "
            "overrides by_family",
        },
        "violations[]": _REPORT_VIOLATIONS,
    },
    ("file", "api.auto_check"): {
        ".": {
            "file violations risk_score go_ahead summary timestamp risk_level skipped_checks thresholds "
            "score_points block_reason",
            "file violations risk_score go_ahead summary timestamp risk_level skipped_checks thresholds "
            "score_points block_reason baseline",
        },
        "baseline.": {
            "file known new worsened fixed",
        },
        "thresholds.": {
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source",
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source "
            "overrides override sources",
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source "
            "overrides sources",
        },
        "violations[]": {
            "type severity message line file suggestion",
            "type severity message line file suggestion baseline",
            "type severity message line file suggestion baseline was",
        },
    },
    # step 2 of the result design: one layout for both, file and thresholds after the declared attributes of before,
    # the baseline counts (an attribute the layout sets) after them; every finding with its mark
    **{("file", entry): {
        ".": {
            "passed message risk_score violations action_taken skipped_checks go_ahead summary risk_level "
            "score_points block_reason file thresholds",
            "passed message risk_score violations action_taken skipped_checks go_ahead summary risk_level "
            "score_points block_reason file thresholds baseline",
        },
        "baseline.": {
            "file known new worsened fixed",
        },
        "thresholds.": _THRESHOLD_ORDERS,
        "violations[]": {
            "type severity message line file suggestion",
            "type severity message line file suggestion baseline",
            "type severity message line file suggestion baseline was",
        },
    } for entry in ("api.check_after_write", "api.check_before_write")},
    ("file", "api.check_bytes"): {
        ".": {
            "file violations risk_score go_ahead summary timestamp risk_level skipped_checks thresholds "
            "score_points block_reason",
            "file violations risk_score go_ahead summary timestamp risk_level skipped_checks thresholds "
            "score_points block_reason baseline",
        },
        "baseline.": {
            "file known new worsened fixed",
        },
        "thresholds.": {
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source",
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source "
            "overrides override sources",
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source "
            "overrides sources",
        },
        "violations[]": {
            "type severity message line file suggestion",
            "type severity message line file suggestion baseline",
            "type severity message line file suggestion baseline was",
        },
    },
    ("file", "api.check_file"): {
        ".": {
            "file violations risk_score go_ahead summary timestamp risk_level skipped_checks thresholds "
            "score_points block_reason",
            "file violations risk_score go_ahead summary timestamp risk_level skipped_checks thresholds "
            "score_points block_reason baseline",
        },
        "baseline.": {
            "file known new worsened fixed",
        },
        "thresholds.": {
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source",
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source "
            "overrides override sources",
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source "
            "overrides sources",
        },
        "violations[]": {
            "type severity message line file suggestion",
            "type severity message line file suggestion baseline",
            "type severity message line file suggestion baseline was",
        },
    },
    ("file", "api.check_file_incremental"): {
        ".": {
            "file violations risk_score go_ahead summary timestamp risk_level skipped_checks thresholds "
            "score_points block_reason",
            "file violations risk_score go_ahead summary timestamp risk_level skipped_checks thresholds "
            "score_points block_reason baseline",
        },
        "baseline.": {
            "file known new worsened fixed",
        },
        "thresholds.": {
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source",
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source "
            "overrides override sources",
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source "
            "overrides sources",
        },
        "violations[]": {
            "type severity message line file suggestion",
            "type severity message line file suggestion baseline",
            "type severity message line file suggestion baseline was",
        },
    },
    ("file", "api.check_naming"): {
        ".": {
            "violations",
        },
        "violations[]": {
            "type severity message line file suggestion",
        },
    },
    ("file", "api.check_new_code"): {
        ".": {
            "file violations risk_score go_ahead summary timestamp risk_level skipped_checks thresholds "
            "score_points block_reason",
            "file violations risk_score go_ahead summary timestamp risk_level skipped_checks thresholds "
            "score_points block_reason baseline",
        },
        "baseline.": {
            "file known new worsened fixed",
        },
        "thresholds.": {
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source",
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source "
            "overrides override sources",
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source "
            "overrides sources",
        },
        "violations[]": {
            "type severity message line file suggestion",
            "type severity message line file suggestion baseline",
            "type severity message line file suggestion baseline was",
        },
    },
    ("file", "api.safe_write"): {  # check and skipped_checks: step 3 of the result design
        ".": _WRITE_ORDERS,
        "baseline.": {
            "file known new worsened fixed",
        },
        "violations[]": {
            "type severity message line file suggestion",
        },
    },
    ("file", "api.safe_write.force"): {  # check, skipped_checks and the written file's baseline counts: step 3
        ".": {
            "success message risk_score action score_points block_reason post_check check skipped_checks",
            "success message risk_score action score_points post_check check skipped_checks",
            "success message risk_score action score_points post_check baseline check skipped_checks",
        },
        "baseline.": {
            "file known new worsened fixed",
        },
    },
    ("file", "api.safe_write_file"): {
        ".": _WRITE_ORDERS,
        "baseline.": {
            "file known new worsened fixed",
        },
        "violations[]": {
            "type severity message line file suggestion",
        },
    },
    ("file", "cli.check.json"): {
        ".": {
            "file risk_score go_ahead summary violations skipped_checks thresholds risk_level baseline "
            "score_points",
            "file risk_score go_ahead summary violations skipped_checks thresholds risk_level score_points",
            "file risk_score go_ahead summary violations skipped_checks thresholds risk_level score_points "
            "block_reason",
        },
        "baseline.": {
            "file known new worsened fixed",
        },
        "thresholds.": {
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source",
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source "
            "overrides override sources",
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source "
            "overrides sources",
        },
        "violations[]": {
            "type severity message line file suggestion",
            "type severity message line file suggestion baseline",
            "type severity message line file suggestion baseline was",
        },
    },
    ("file", "cli.report.json"): {
        ".": {
            f"summary files violations suggestions skipped_checks file risk_score go_ahead thresholds risk_level "
            f"{tail} total_functions" for tail in ("baseline score_points", "score_points block_reason", "score_points")
        },
        "baseline.": {
            "file known new worsened fixed",
        },
        "files[]": {
            "file risk_score go_ahead risk_level violations_count skipped_checks",
        },
        "summary.": {
            "total_files total_functions total_violations total_cycles go_ahead failed_files max_risk_score "
            "verdict files_checked files_not_checked",
            "total_files total_functions total_violations total_cycles go_ahead failed_files max_risk_score "
            "verdict files_checked files_not_checked baseline",
        },
        "summary.baseline.": {
            "file known new worsened fixed",
        },
        "thresholds.": {_NO_SOURCES.removesuffix(" overrides") + tail
                        for tail in ("", " overrides", " overrides override sources", " overrides sources")},
        "violations[]": _REPORT_VIOLATIONS,
    },
    ("file", "mcp.check_dependency"): {
        ".": {
            "source target source_layer target_layer is_forbidden recommendation",
        },
    },
    ("file", "mcp.check_file"): {
        ".": {
            "file risk_score go_ahead risk_level summary violations skipped_checks thresholds score_points",
            "file risk_score go_ahead risk_level summary violations skipped_checks thresholds score_points "
            "baseline",
            "file risk_score go_ahead risk_level summary violations skipped_checks thresholds score_points "
            "block_reason",
        },
        "baseline.": {
            "file known new worsened fixed",
        },
        "thresholds.": {
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source",
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source "
            "overrides override sources",
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source "
            "overrides sources",
        },
        "violations[]": {
            "type severity message line file suggestion",
            "type severity message line file suggestion baseline was",
        },
    },
    ("file", "mcp.check_naming"): {
        ".": {
            "violations_count violations skipped_checks",
        },
        "violations[]": {
            "type severity message line file suggestion",
        },
    },
    ("file", "mcp.check_new_code"): {
        ".": {
            "file risk_score go_ahead risk_level summary violations skipped_checks thresholds score_points",
            "file risk_score go_ahead risk_level summary violations skipped_checks thresholds score_points "
            "baseline",
            "file risk_score go_ahead risk_level summary violations skipped_checks thresholds score_points "
            "block_reason",
        },
        "baseline.": {
            "file known new worsened fixed",
        },
        "thresholds.": {
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source",
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source "
            "overrides override sources",
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source "
            "overrides sources",
        },
        "violations[]": {
            "type severity message line file suggestion",
            "type severity message line file suggestion baseline was",
        },
    },
    ("file", "mcp.enforcement_check"): {  # file and thresholds appended (step 2 of the result design)
        ".": {
            "passed message risk_score violations action_taken skipped_checks go_ahead summary risk_level "
            "score_points file thresholds",
            "passed message risk_score violations action_taken skipped_checks go_ahead summary risk_level "
            "score_points baseline file thresholds",
            "passed message risk_score violations action_taken skipped_checks go_ahead summary risk_level "
            "score_points block_reason file thresholds",
        },
        "thresholds.": _THRESHOLD_ORDERS,
        "baseline.": {
            "file known new worsened fixed",
        },
        "violations[]": {
            "type severity message line file suggestion",
            "type severity message line file suggestion baseline was",
        },
    },
    ("file", "mcp.pre_flight_check"): {
        ".": {
            "go_ahead risk_score risk_level summary file violations_count violations recommendations "
            "skipped_checks thresholds score_points",
            "go_ahead risk_score risk_level summary file violations_count violations recommendations "
            "skipped_checks thresholds score_points baseline",
            "go_ahead risk_score risk_level summary file violations_count violations recommendations "
            "skipped_checks thresholds score_points block_reason",
        },
        "baseline.": {
            "file known new worsened fixed",
        },
        "thresholds.": {
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source",
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source "
            "overrides override sources",
            "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source "
            "overrides sources",
        },
        "violations[]": {
            "type severity message line file suggestion",
            "type severity message line file suggestion baseline was",
        },
    },
    ("file", "mcp.safe_write"): {
        ".": _WRITE_ORDERS,
        "baseline.": {
            "file known new worsened fixed",
        },
        "violations[]": {
            "type severity message line file suggestion",
        },
    },
}

for _key, _places in _ADDED.items():
    for _place, _orders_added in _places.items():
        ORDERS[_key][_place] = ORDERS[_key][_place] | _orders_added

# The design of the identities (2026-11-26): a file judged against the entries of a path that no longer exists has
# moved_from after fixed; the baseline project moves src/case.py, so a directory's counts always carry it and a
# file's counts for that file
for _key in ORDERS:
    for _place in [place for place in ORDERS[_key] if place.endswith("baseline.")]:  # report's lies under summary
        _moved = {order + " moved_from" for order in ORDERS[_key][_place]}
        ORDERS[_key][_place] = _moved if _key[0] == "directory" else ORDERS[_key][_place] | _moved

# Step 5b of the result design: the analysis mode (conformance.result_key_orders)
add_analysis_mode(ORDERS)

# The variant nesting (answer 24): its orders, added beside the pins above, which stay as they are
for _key, _places in NESTING_ORDERS.items():
    for _place, _orders_added in _places.items():
        ORDERS[_key][_place] = ORDERS[_key][_place] | _orders_added

add_rule_keys(ORDERS)  # the rule of a finding, answer 2 (conformance.result_key_orders)
add_check_project(ORDERS)  # the MCP tool check_project, answer 14 (conformance.result_key_orders)
add_second_opinion(ORDERS)  # a second opinion, answer 40 (conformance.result_key_orders)

# Design A (2026-12-12), read from the head and kept here: a size finding within the range above its limit carries
# within_range, last; a directory of the nesting variant lists by_family (Go's and Python's built-in limits differ).
# (key, place) -> (the orders added, the orders gone)
_DESIGN_A = {
    (('directory', 'cli.check.json'), 'thresholds.'): (['max_file_lines max_function_lines max_class_methods max_nesting warn_file_lines warn_function_lines range_percent source by_family', 'max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source by_family'],
     ['max_file_lines max_function_lines max_class_methods max_nesting warn_file_lines warn_function_lines range_percent source']),
    (('directory', 'cli.check.json'), 'violations[]'): (['type severity message line file suggestion rule_id rule_source within_range'],
     []),
    (('directory', 'cli.report.json'), 'thresholds.'): (['max_file_lines max_function_lines max_class_methods max_nesting warn_file_lines warn_function_lines range_percent source by_family', 'max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source by_family'],
     ['max_file_lines max_function_lines max_class_methods max_nesting warn_file_lines warn_function_lines range_percent source']),
    (('directory', 'cli.report.json'), 'violations[]'): (['type severity message file line suggestion rule_id rule_source within_range'],
     []),
    (('directory', 'mcp.check_project'), 'thresholds.'): (['max_file_lines max_function_lines max_class_methods max_nesting warn_file_lines warn_function_lines range_percent source by_family', 'max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source by_family'],
     ['max_file_lines max_function_lines max_class_methods max_nesting warn_file_lines warn_function_lines range_percent source']),
    (('directory', 'mcp.check_project'), 'violations[]'): (['type severity message line file suggestion rule_id rule_source within_range'],
     []),
    (('directory', 'mcp.check_project.summary'), 'thresholds.'): (['max_file_lines max_function_lines max_class_methods max_nesting warn_file_lines warn_function_lines range_percent source by_family', 'max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source by_family'],
     ['max_file_lines max_function_lines max_class_methods max_nesting warn_file_lines warn_function_lines range_percent source']),
    (('file', 'api.auto_check'), 'violations[]'): (['type severity message line file suggestion rule_id rule_source within_range'],
     []),
    (('file', 'api.check_after_write'), 'violations[]'): (['type severity message line file suggestion rule_id rule_source within_range'],
     []),
    (('file', 'api.check_before_write'), 'violations[]'): (['type severity message line file suggestion rule_id rule_source within_range'],
     []),
    (('file', 'api.check_bytes'), 'violations[]'): (['type severity message line file suggestion rule_id rule_source within_range'],
     []),
    (('file', 'api.check_file'), 'violations[]'): (['type severity message line file suggestion rule_id rule_source within_range'],
     []),
    (('file', 'api.check_file_incremental'), 'violations[]'): (['type severity message line file suggestion rule_id rule_source within_range'],
     []),
    (('file', 'api.check_new_code'), 'violations[]'): (['type severity message line file suggestion rule_id rule_source within_range'],
     []),
    (('file', 'cli.check.json'), 'violations[]'): (['type severity message line file suggestion rule_id rule_source within_range'],
     []),
    (('file', 'cli.report.json'), 'violations[]'): (['type severity message file line suggestion rule_id rule_source within_range'],
     []),
    (('file', 'mcp.check_file'), 'violations[]'): (['type severity message line file suggestion rule_id rule_source within_range'],
     []),
    (('file', 'mcp.check_new_code'), 'violations[]'): (['type severity message line file suggestion rule_id rule_source within_range'],
     []),
    (('file', 'mcp.enforcement_check'), 'violations[]'): (['type severity message line file suggestion rule_id rule_source within_range'],
     []),
    (('file', 'mcp.pre_flight_check'), 'violations[]'): (['type severity message line file suggestion rule_id rule_source within_range'],
     []),
}
for (_key, _place), (_added, _gone) in _DESIGN_A.items():
    ORDERS[_key][_place] = (ORDERS[_key][_place] - set(_gone)) | set(_added)
add_skips(ORDERS)  # the records of cuts, design K3 (conformance.result_key_orders)
add_skips_at_top(ORDERS)  # their placement in check_project, answer 9 (c) (conformance.result_key_orders)
add_notes_at_top(ORDERS)  # the notes about the rules at the top of check_project, answer 20 (c)
add_notes_count(ORDERS)  # the count of the notes of an MCP answer, answer 21 (a)


def _orders(output, prefix=""):
    """{place: {key order}} of a structured answer, at the places ORDERS pins"""
    found = {}
    if isinstance(output, dict):
        found.setdefault(prefix or ".", set()).add(" ".join(output))
        for key, value in output.items():
            if isinstance(value, dict) and key in ("summary", "thresholds", "baseline"):
                for place, orders in _orders(value, f"{prefix}{key}.").items():
                    found.setdefault(place, set()).update(orders)
            elif isinstance(value, list) and value and all(isinstance(item, dict) for item in value) and key in (
                    "violations", "files", "known_violations"):
                found.setdefault(f"{prefix}{key}[]", set()).update(" ".join(item) for item in value)
    return found


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    return run_all(tmp_path_factory)


# check --format sarif is a SARIF log, read back as a result by the suite: the order of its invocation properties, those
# of check --format json, is held by tests/test_cli_sarif.py
UNPINNED = ("cli.check.sarif",)


def _found(runs):
    found = {}
    for variant in runs.values():
        outputs = [(("file", entry), output) for (entry, _), output in variant["file"].items()]
        outputs += [(("directory", entry), output) for entry, output in variant["directory"].items()]
        for key, output in outputs:
            if key[1] in UNPINNED:
                continue
            for place, orders in _orders(output).items():
                found.setdefault(key, {}).setdefault(place, set()).update(orders)
    return found


@pytest.mark.parametrize("key", sorted(ORDERS), ids=lambda key: f"{key[0]}-{key[1]}")
def test_every_answer_keeps_the_key_order_it_had(key, runs):
    assert _found(runs)[key] == ORDERS[key]


def test_every_structured_answer_is_pinned(runs):
    assert sorted(_found(runs)) == sorted(ORDERS)
