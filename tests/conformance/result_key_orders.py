"""The key orders that step 5b of the result design (the analysis mode, 2026-11-28) adds to those
tests/test_result_key_order.py pins (test support): analysis_mode appended to the answer of every file a check ran for
(the API's objects carry the field always, before the baseline attribute make_result sets after their fields), and
analysis_modes after files_not_checked in a directory's answer; the answer of a file no check ran for, and of a file
that holds only project findings, keeps its order without the key. report --format json carries check's fields (step 4):
the mode last in each directory entry and before a one-file report's total_functions, analysis_modes before total_files."""
from typing import Dict, Set, Tuple

# The orders of test_result_key_order that step 2 and 3 of the result design added (moved here for its size)
# The orders of a file's thresholds over the projects (as check_file's; the source per limit where a family or an
# override sets one)
THRESHOLD_ORDERS = {
    "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source",
    "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source overrides",
    "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source overrides override "
    "sources",
    "max_file_lines max_function_lines max_class_methods warn_file_lines warn_function_lines range_percent source overrides sources",
}

# The orders of an answer of safe_write for a write it blocks or makes (the MCP tool's and the API's alike since step
# 3 of the result design: check, then skipped_checks)
WRITE_ORDERS = {
    "success message risk_score action score_points block_reason post_check pre_check check skipped_checks",
    "success message risk_score action score_points post_check check skipped_checks",
    "success message risk_score action score_points post_check baseline check skipped_checks",
    "success message risk_score violations action score_points block_reason check skipped_checks",
}

_CHECK_JSON_NOT_CHECKED = "file risk_score go_ahead summary violations skipped_checks thresholds risk_level score_points"
_MCP_NOT_CHECKED = "file risk_score go_ahead risk_level summary violations skipped_checks thresholds score_points"
# The orders that stay without the key: (scope, entry point) -> {place: orders}
WITHOUT_MODE: Dict[Tuple[str, str], Dict[str, Set[str]]] = {
    ("directory", "cli.check.json"): {"files[]": {"file risk_score go_ahead risk_level violations_count skipped_checks",
                                                  "file risk_score go_ahead risk_level violations_count skipped_checks "
                                                  "score_points"}},
    ("file", "cli.check.json"): {".": {_CHECK_JSON_NOT_CHECKED}},
    ("file", "mcp.check_file"): {".": {_MCP_NOT_CHECKED}}, ("file", "mcp.check_new_code"): {".": {_MCP_NOT_CHECKED}},
    ("file", "mcp.pre_flight_check"): {".": {"go_ahead risk_score risk_level summary file violations_count violations "
                                             "recommendations skipped_checks thresholds score_points"}},
    ("file", "mcp.enforcement_check"): {".": {"passed message risk_score violations action_taken skipped_checks "
                                              "go_ahead summary risk_level score_points file thresholds"}},
}
_REPORT_ENTRY = "file risk_score go_ahead risk_level violations_count skipped_checks"
REPORT_WITHOUT_MODE = {("directory", "cli.report.json"): {"files[]": {_REPORT_ENTRY, _REPORT_ENTRY + " score_points"}},
                       ("file", "cli.report.json"): {".": {"summary files violations suggestions skipped_checks file "
                                                           "risk_score go_ahead thresholds risk_level score_points "
                                                           "total_functions"}}}
API_RESULTS = ("api.check_file", "api.auto_check", "api.check_bytes", "api.check_file_incremental", "api.check_new_code",
               "api.check_before_write", "api.check_after_write")


def _with_mode(order: str, entry: str) -> str:
    if entry in API_RESULTS and order.endswith(" baseline"):
        return order[:-len(" baseline")] + " analysis_mode baseline"
    return order + " analysis_mode"


def add_analysis_mode(orders: Dict) -> None:
    """orders (test_result_key_order.ORDERS) with the orders of step 5b, in place"""
    for key in [*WITHOUT_MODE, *(("file", entry) for entry in API_RESULTS)]:
        for place in WITHOUT_MODE.get(key, {".": ()}):
            kept = orders[key][place] & WITHOUT_MODE.get(key, {}).get(place, set())
            orders[key][place] = {_with_mode(order, key[1]) for order in orders[key][place]} | kept
    directory = orders[("directory", "cli.check.json")]
    directory["."] = {order + " analysis_modes" for order in directory["."]}
    _add_report_mode(orders)


def _add_report_mode(orders: Dict) -> None:
    """report's orders (step 4 splices check's fields, so the mode follows check's): orders, in place"""
    directory, single = orders[("directory", "cli.report.json")], orders[("file", "cli.report.json")]
    directory["."] = {order.replace(" total_files", " analysis_modes total_files") for order in directory["."]}
    directory["files[]"] = {order + " analysis_mode" for order in directory["files[]"]} | REPORT_WITHOUT_MODE[
        ("directory", "cli.report.json")]["files[]"]
    single["."] = {order.replace(" total_functions", " analysis_mode total_functions") for order in single["."]} | (
        REPORT_WITHOUT_MODE[("file", "cli.report.json")]["."])


# The variant nesting (the designer's answer 24, the lead's ruling on q24b's question), added beside the pins above,
# which stay as they are: its thresholds hold max_nesting, and a directory of it, Python and Go named, the languages
_NESTING_THRESHOLDS = ("max_file_lines max_function_lines max_class_methods max_nesting warn_file_lines "
                       "warn_function_lines range_percent source")
_REPORT_SUMMARY = ("total_files total_functions total_violations total_cycles go_ahead failed_files max_risk_score "
                   "languages subprojects verdict files_checked files_not_checked")
NESTING_ORDERS = {
    **{("file", entry): {"thresholds.": {_NESTING_THRESHOLDS}} for entry in (
        "api.auto_check", "api.check_after_write", "api.check_before_write", "api.check_bytes", "api.check_file",
        "api.check_file_incremental", "api.check_new_code", "cli.check.json", "mcp.check_file", "mcp.check_new_code",
        "mcp.enforcement_check", "mcp.pre_flight_check")},
    ("file", "cli.report.json"): {"thresholds.": {_NESTING_THRESHOLDS}, "summary.": {_REPORT_SUMMARY}},
    ("directory", "cli.check.json"): {
        "thresholds.": {_NESTING_THRESHOLDS},
        ".": {"file risk_score go_ahead summary violations skipped_checks thresholds risk_level files languages "
              "subprojects layer_violations unread_sources files_checked files_not_checked analysis_modes"}},
    ("directory", "cli.report.json"): {
        "thresholds.": {_NESTING_THRESHOLDS}, "summary.": {_REPORT_SUMMARY + " unread_sources"},
        ".": {"summary files violations suggestions skipped_checks file risk_score go_ahead thresholds risk_level "
              "languages subprojects layer_violations unread_sources files_checked files_not_checked analysis_modes "
              "total_files total_functions total_cycles"}},
}


# The rule of a finding (the designer's answer 2): rule_id and rule_source after the keys every order of violations[]
# had. The conformance projects' findings all come from a rule, but the parse error and the unusable path of the API's
# check_file, which keep their orders of before, with and without the baseline mark
_RULE_KEYS = " rule_id rule_source"
_NO_RULE = {("file", "api.check_file"): {"type severity message line file suggestion",
                                         "type severity message line file suggestion baseline"}}


def add_rule_keys(orders) -> None:
    """Each order of violations[] in orders followed by the two keys of the rule, beside the orders of _NO_RULE"""
    for key in orders:
        if "violations[]" in orders[key]:
            orders[key]["violations[]"] = ({order + _RULE_KEYS for order in orders[key]["violations[]"]}
                                           | _NO_RULE.get(key, set()))


# The MCP tool check_project (the designer's answer 14): detail full keeps check <dir> --format json's orders, less a
# known finding's (its counted filter leaves the known findings out: in these projects every finding with a mark and
# no was); the summary keeps them without violations, with detail and omitted last, and lists only failing files (the
# order of an entry that does not pass), its baseline counts without moved_from (the lead's ruling P2 (3))
_KNOWN = "type severity message line file suggestion baseline rule_id rule_source"
_FAILING = "file risk_score go_ahead risk_level violations_count skipped_checks score_points block_reason analysis_mode"


def add_check_project(orders: Dict) -> None:
    """orders (test_result_key_order.ORDERS) with the orders of check_project's two forms, derived from check <dir>
    --format json's, in place"""
    check = orders[("directory", "cli.check.json")]
    orders[("directory", "mcp.check_project")] = {place: set(found) - ({_KNOWN} if place == "violations[]" else set())
                                                  for place, found in check.items()}
    # every answer says its form: the full form ends with detail (the designer's entry 9 (A))
    orders[("directory", "mcp.check_project")]["."] = {order + " detail" for order in check["."]}
    orders[("directory", "mcp.check_project.summary")] = {
        **{place: set(found) for place, found in check.items() if place not in ("violations[]", "files[]")},
        "baseline.": {order.replace(" moved_from", "") for order in check["baseline."]},  # ruling P2 (3)
        ".": {order.replace(" violations ", " ") + " detail omitted" for order in check["."]},
        "files[]": {_FAILING}}


# The variant opinion (a required second opinion, nothing enabled: the designer's answer 40): each order of a result
# whose project's rules name a second opinion ends with second_opinion before the entry point's own last keys, and a
# finding of the kind carries source and no rule (no rule of the built-in engine makes it); added beside the pins
_SOURCE = "type severity message line file suggestion source"
OPINION_ORDERS = {
    ("directory", "cli.check.json"): {
        ".": {
            "file risk_score go_ahead summary violations skipped_checks thresholds risk_level files "
            "layer_violations unread_sources files_checked files_not_checked analysis_modes second_opinion",
        },
        "violations[]": {_SOURCE},
    },
    ("directory", "cli.report.json"): {
        ".": {
            "summary files violations suggestions skipped_checks file risk_score go_ahead thresholds "
            "risk_level layer_violations unread_sources files_checked files_not_checked analysis_modes "
            "second_opinion total_files total_functions total_cycles",
        },
        "violations[]": {"type severity message file line suggestion source"},
    },
    ("directory", "mcp.check_project"): {
        ".": {
            "file risk_score go_ahead summary violations skipped_checks thresholds risk_level files "
            "layer_violations unread_sources files_checked files_not_checked analysis_modes second_opinion detail",
        },
        "violations[]": {_SOURCE},
    },
    ("directory", "mcp.check_project.summary"): {
        ".": {
            "file risk_score go_ahead summary skipped_checks thresholds risk_level files layer_violations "
            "unread_sources files_checked files_not_checked analysis_modes second_opinion detail omitted",
        },
    },
    ("file", "api.auto_check"): {
        ".": {
            "file violations risk_score go_ahead summary timestamp risk_level skipped_checks thresholds "
            "score_points block_reason analysis_mode second_opinion",
        },
        "violations[]": {_SOURCE},
    },
    ("file", "api.check_after_write"): {
        ".": {
            "passed message risk_score violations action_taken skipped_checks go_ahead summary risk_level "
            "score_points block_reason file thresholds analysis_mode second_opinion",
        },
        "violations[]": {_SOURCE},
    },
    ("file", "api.check_before_write"): {
        ".": {
            "passed message risk_score violations action_taken skipped_checks go_ahead summary risk_level "
            "score_points block_reason file thresholds analysis_mode second_opinion",
        },
        "violations[]": {_SOURCE},
    },
    ("file", "api.check_bytes"): {
        ".": {
            "file violations risk_score go_ahead summary timestamp risk_level skipped_checks thresholds "
            "score_points block_reason analysis_mode second_opinion",
        },
        "violations[]": {_SOURCE},
    },
    ("file", "api.check_file"): {
        ".": {
            "file violations risk_score go_ahead summary timestamp risk_level skipped_checks thresholds "
            "score_points block_reason analysis_mode second_opinion",
        },
        "violations[]": {_SOURCE},
    },
    ("file", "api.check_file_incremental"): {
        ".": {
            "file violations risk_score go_ahead summary timestamp risk_level skipped_checks thresholds "
            "score_points block_reason analysis_mode second_opinion",
        },
        "violations[]": {_SOURCE},
    },
    ("file", "api.check_new_code"): {
        ".": {
            "file violations risk_score go_ahead summary timestamp risk_level skipped_checks thresholds "
            "score_points block_reason analysis_mode second_opinion",
        },
        "violations[]": {_SOURCE},
    },
    ("file", "api.safe_write"): {
        "violations[]": {_SOURCE},
    },
    ("file", "api.safe_write_file"): {
        "violations[]": {_SOURCE},
    },
    ("file", "cli.check.json"): {
        ".": {
            "file risk_score go_ahead summary violations skipped_checks thresholds risk_level score_points "
            "block_reason analysis_mode second_opinion",
            "file risk_score go_ahead summary violations skipped_checks thresholds risk_level score_points "
            "second_opinion",
        },
        "violations[]": {_SOURCE},
    },
    ("file", "cli.report.json"): {
        ".": {
            "summary files violations suggestions skipped_checks file risk_score go_ahead thresholds "
            "risk_level score_points block_reason analysis_mode second_opinion total_functions",
            "summary files violations suggestions skipped_checks file risk_score go_ahead thresholds "
            "risk_level score_points second_opinion total_functions",
        },
        "violations[]": {"type severity message file line suggestion source"},
    },
    ("file", "mcp.check_file"): {
        ".": {
            "file risk_score go_ahead risk_level summary violations skipped_checks thresholds score_points "
            "block_reason analysis_mode second_opinion",
            "file risk_score go_ahead risk_level summary violations skipped_checks thresholds score_points "
            "second_opinion",
        },
        "violations[]": {_SOURCE},
    },
    ("file", "mcp.check_new_code"): {
        ".": {
            "file risk_score go_ahead risk_level summary violations skipped_checks thresholds score_points "
            "block_reason analysis_mode second_opinion",
            "file risk_score go_ahead risk_level summary violations skipped_checks thresholds score_points "
            "second_opinion",
        },
        "violations[]": {_SOURCE},
    },
    ("file", "mcp.enforcement_check"): {
        ".": {
            "passed message risk_score violations action_taken skipped_checks go_ahead summary risk_level "
            "score_points block_reason file thresholds analysis_mode second_opinion",
            "passed message risk_score violations action_taken skipped_checks go_ahead summary risk_level "
            "score_points file thresholds second_opinion",
        },
        "violations[]": {_SOURCE},
    },
    ("file", "mcp.pre_flight_check"): {
        ".": {
            "go_ahead risk_score risk_level summary file violations_count violations recommendations "
            "skipped_checks thresholds score_points block_reason analysis_mode second_opinion",
            "go_ahead risk_score risk_level summary file violations_count violations recommendations "
            "skipped_checks thresholds score_points second_opinion",
        },
        "violations[]": {_SOURCE},
    },
    ("file", "mcp.safe_write"): {
        "violations[]": {_SOURCE},
    },
}


# each entry of a directory's files ends with its file's field (the lead's answer of 2026-11-30): a failing entry, and
# that of a file no check runs for
_ENTRY = "file risk_score go_ahead risk_level violations_count skipped_checks"
_ENTRIES = {_ENTRY + " score_points block_reason analysis_mode second_opinion", _ENTRY + " second_opinion"}
for _key in (("directory", "cli.check.json"), ("directory", "cli.report.json"), ("directory", "mcp.check_project")):
    OPINION_ORDERS[_key]["files[]"] = _ENTRIES
OPINION_ORDERS[("directory", "mcp.check_project.summary")]["files[]"] = {_ENTRY + " score_points block_reason analysis_mode second_opinion"}


def add_second_opinion(orders: Dict) -> None:
    """orders (test_result_key_order.ORDERS) with the orders of OPINION_ORDERS beside them, in place"""
    for key, places in OPINION_ORDERS.items():
        for place, added in places.items():
            orders[key][place] = orders[key].get(place, set()) | set(added)


# The records of cuts (design K3, its third commit): skips beside skipped_checks, with skips_count in an MCP answer (the
# designer's answer 10 (c)); in report --format json, spliced from check's fields after go_ahead (report's head names
# skipped_checks); in the API's result, its attribute after analysis_mode; in the API's enforcement results, an
# attribute of their own with its count, after the declared ones
_API_RESULTS = ("api.check_file", "api.auto_check", "api.check_bytes", "api.check_file_incremental",
                "api.check_new_code")


def _with_skips(order: str, key) -> str:
    words = order.split(" ")
    scope, entry = key
    if entry in _API_RESULTS:
        return order.replace(" analysis_mode", " analysis_mode skips")
    if entry in ("api.check_before_write", "api.check_after_write"):
        at = words.index("analysis_mode") + 1 + (words[words.index("analysis_mode") + 1:][:1] == ["baseline"])
        return " ".join(words[:at] + ["skips", "skips_count"] + words[at:])
    if entry == "cli.report.json" and "go_ahead" in words and "suggestions" in words:
        return order.replace(" go_ahead thresholds", " go_ahead skips thresholds")
    added = " skips skips_count" if entry.startswith("mcp.") else " skips"
    return order.replace(" skipped_checks", " skipped_checks" + added) if " skipped_checks" in order else (
        order.replace("skipped_checks", "skipped_checks" + added, 1) if order.startswith("skipped_checks") else order)


def add_skips(orders: Dict) -> None:
    """orders (test_result_key_order.ORDERS) with skips at its place in every order of a place that gives it, in place"""
    for key, places in orders.items():
        # (a one-file report's entry of its file is frozen, deprecated: it is given no check entry to splice)
        for place in [place for place in places if place == "." or (place == "files[]" and key != (
                "file", "cli.report.json"))]:
            places[place] = {_with_skips(order, key) for order in places[place]}


# The number of the records an entry of check_project's files leaves to the top of the answer (the designer's answer 9
# (c) of 2026-12-22): after the entry's own records, their count and their bound
_AT_TOP = (("directory", "mcp.check_project"), ("directory", "mcp.check_project.summary"))


def _with_at_top(order: str) -> str:
    words = order.split(" ")
    after = "skips_omitted" if "skips_omitted" in words else "skips_count"
    if after not in words:
        return order
    at = words.index(after) + 1
    return " ".join(words[:at] + ["skips_at_top_count", "skips_own_count"] + words[at:])


def add_skips_at_top(orders: Dict) -> None:
    """orders (test_result_key_order.ORDERS) with skips_at_top_count in every order of check_project's entries, after
    add_skips, in place"""
    for key in _AT_TOP:
        places = orders.get(key, {})
        if "files[]" in places:
            places["files[]"] = {_with_at_top(order) for order in places["files[]"]}


# The number of the notes about the rules files an entry of check_project's files leaves to the top of the answer (the
# designer's answer 20 (c) of 2026-12-22): after the entry's skips_own_count
def _with_notes_at_top(order: str) -> str:
    words = order.split(" ")
    if "skips_own_count" not in words:
        return order
    at = words.index("skips_own_count") + 1
    return " ".join(words[:at] + ["notes_at_top_count"] + words[at:])


def add_notes_at_top(orders: Dict) -> None:
    """orders (test_result_key_order.ORDERS) with notes_at_top_count in every order of check_project's entries, after
    add_skips_at_top, in place"""
    for key in _AT_TOP:
        places = orders.get(key, {})
        if "files[]" in places:
            places["files[]"] = {_with_notes_at_top(order) for order in places["files[]"]}


# The number of the notes of an MCP answer (the designer's answer 21 (a) of 2026-12-22, the count key added first):
# skipped_checks_count right after skipped_checks, at the top of every MCP answer that has it and in each entry of
# check_project's files; then, where the list leaves notes out, skipped_checks_omitted
def _with_notes_count(order: str) -> str:
    words = order.split(" ")
    if "skipped_checks" not in words:
        return order
    at = words.index("skipped_checks") + 1
    return " ".join(words[:at] + ["skipped_checks_count"] + words[at:])


def add_notes_count(orders: Dict) -> None:
    """orders (test_result_key_order.ORDERS) with skipped_checks_count after skipped_checks in every order of an MCP
    answer and of check_project's entries, in place"""
    for key, places in orders.items():
        if key[1] in ("api.check_before_write", "api.check_after_write") and "." in places:
            # the API's enforcement results: the count beside the records' (finding k6c2-15), as their attribute after
            # the declared ones, right before skips
            places["."] = {order.replace(" skips skips_count", " skipped_checks_count skips skips_count")
                           for order in places["."]}
        if not key[1].startswith("mcp."):
            continue
        for place in [place for place in places if place == "." or (place == "files[]" and key in _AT_TOP)]:
            places[place] = {_with_notes_count(order) for order in places[place]}
