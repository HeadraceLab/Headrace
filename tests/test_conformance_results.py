"""The conformance tests of the fields of a check result (stage S0 of the structure plan, list 2 in
conformance.results), generated from its rows: the list is complete (by running every entry point, by the result
classes, by the tools, methods and subcommands), and every entry point that returns a result for one file, or for a
directory, returns each field with the value of the reference (conformance.results.REFERENCE) for the same input.

Only the entry points of kind "verdict" are asked for every field; a "partial" one (check_naming, check_dependency)
returns the fields its row of PARTIAL_RETURNS names, with the value of a verdict entry point. The reference's
violations are first filtered as the entry point's column "shows" says, where that filter is stated
(conformance.results.SHOWN_STATED); a filter stated nowhere is not applied, so its difference stays an exception.

A structured output (a dictionary) is compared key by key; a text for a person is not asked here: which field it shows
is the sixth table's (headrace.core_person_outputs, held by test_core_person_outputs.py). A cell that is empty today is a named
exception (conformance.results.NOT_RETURNED_BY, or VALUE_DIFFERS here, both derived from the facts of the program's
table, headrace.core_result_facts), a strict xfail with the fact; S0 repairs none of them. The presence of the conditional fields and the documents are in test_conformance_results_presence.py."""
import dataclasses
import inspect
import json
import re
from pathlib import Path

import pytest

from conformance.result_calls import key_paths, present, value_at
from conformance.result_projects import NOT_CHECKED, run_all
from conformance.results import (BY_PATH, DIRECTORY, ENTRY_POINTS, EXTRAS, FIELDS, FILE, NOT_A_CHECK_RESULT,
                                 NOT_AN_ENTRY_POINT, NOT_CHECKED_OWN, NOT_RETURNED_BY, OPAQUE, PARTIAL_NOT_CHECKED,
                                 PARTIAL_RETURNS, PARTIAL, REFERENCE, VERDICT,
                                 at_place, entry_points, fields, shown, shown_files, shown_notes)
from headrace.core_result_facts import DEPRECATED_CELLS, DIFFERS, LEAVES_OUT

# The cells "entry point returns the field with another value": derived from the table's DIFFERS (S1)
# VALUE_DIFFERS derives its strict expected failures from DIFFERS of src/headrace/core_result_facts.py; an entry is added
# only by the lead, with a reason, seen by an independent look (L2), and is written there.
VALUE_DIFFERS = {(scope, path, entry): fact for (scope, entry), differs in DIFFERS.items()
                 for path, fact in differs.items()}
# The cells a deprecation entry holds until the release that removes the key (the design's section 4.5): strict
# expected failures with the entry's words
# DEPRECATED derives its strict expected failures from DEPRECATED_CELLS of src/headrace/core_result_facts.py; an entry is
# added only by the lead, with a reason, seen by an independent look (L2), and is written there.
DEPRECATED = {(scope, path, entry): text for (scope, entry), cells in DEPRECATED_CELLS.items()
              for path, text in cells.items()}
# The fields no input of the projects holds (the reference has none), so no cell of theirs is run: tree-sitter
# measures every function where it is installed, and a directory that cannot be read needs permissions a test of the
# suite does not change; the projects are no git repositories with a revision for check --base (tests/test_cli_base.py
# holds base)
# (an opinion's program ended at a limit: no conformance variant starts a program; the state grid's rows of the second
# opinion's outcomes hold the key, tests/conformance/state_*.py); no project holds a symbolic link, which a test
# module marks for Windows: the grid of entry point by link state holds links_not_entered in every entry point,
# tests/test_links_named_grid.py); no project holds a cut, so skips is an empty list everywhere and the keys of a
# record are held by tests/test_skips_in_every_output.py in every answer (design K3)
NOT_PRODUCED = ("unmeasured_functions", "unreadable_dirs", "base", "base.revision", "base.files", "second_opinion.ended",
                "files[].second_opinion.ended",
                # what ran (design K9, line A): no variant starts a program; tests/test_k9_consent_names_the_command.py
                # holds the keys in every output
                *(f"{at}second_opinion.{name}" for at in ("", "files[].")
                  for name in ("command", "program", "enabled_by")),
                "links_not_entered", "links_not_entered[].path",
                "links_not_entered[].target", "links_not_entered[].state", "links_not_entered[].reason",
                *(path for path in BY_PATH if path.startswith("skips[].")),
                # no project holds a directory a file switched off
                # (tests/test_check_dot_names_switched_off_directories.py holds it)
                *(path for path in BY_PATH if path.startswith("directories_not_entered")))


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    return run_all(tmp_path_factory)


# The input of a field: the variant and the file whose result holds it
def input_of(path: str):
    if path == "language_marks":
        return "detected", None
    if path in ("languages", "subprojects", "project_findings"):
        return "multi", None
    if path == "thresholds.max_nesting":  # the designer's answer 24: the variant that sets a nesting limit
        return "nesting", "src/case.py"
    if path == "violations[].within_range":  # design A: the nesting variant's src/grow.py lies within the range
        return "nesting", "src/grow.py"
    if path.startswith(("thresholds.sources", "thresholds.override", "thresholds.by_family")):
        return "limits", "src/case.py"
    if path == "baseline.moved_from":
        return "baseline", "src/case.py"
    if path.startswith("baseline") or path in ("violations[].baseline", "violations[].was"):
        return "baseline", "src/grow.py"
    if path.startswith(("second_opinion", "files[].second_opinion")) or path == "violations[].source":  # the designer's answer 40: the variant
        return "opinion", "src/fine.py"  # whose rules name an opinion, and the file that passes without it (a
        # directory's fields: its numbers of files)
    return "plain", "src/case.py"


def _cells(scope: str):
    cases = []
    # a field no input holds, and the rows below it
    for field in (field for field in fields(scope) if field.path not in NOT_PRODUCED
                  and field.path.partition(".")[0] not in NOT_PRODUCED):
        for entry in entry_points(scope, kind=VERDICT):
            if entry == REFERENCE[scope] or entry not in entry_points(scope, True):
                continue  # a text for a person: the sixth table's cells (test_core_person_outputs.py)
            key = (scope, field.path, entry)
            reason = NOT_RETURNED_BY.get(key) or VALUE_DIFFERS.get(key) or DEPRECATED.get(key)
            marks = [pytest.mark.xfail(strict=True, reason=reason)] if reason else []
            cases.append(pytest.param(field.path, entry, id=f"{field.path}-{entry}", marks=marks))
    return cases


def _filtered(reference: dict, entry: str, scope: str) -> dict:
    """The reference with the violations entry lists by its stated filter (conformance.results.shown) and the notes it
    gives (conformance.results.shown_notes)"""
    if not isinstance(reference.get("violations"), list):
        return reference
    notes = reference.get("skipped_checks")
    notes = ({"skipped_checks": shown_notes(entry, notes, scope, reference.get("file", ""))}
             if isinstance(notes, list) else {})
    found = {**reference, "violations": shown(entry, reference["violations"], scope), **notes,
             **({"files": shown_files(entry, reference["files"])} if isinstance(reference.get("files"), list) else {})}
    # a key of a mapping the entry point leaves out by a stated filter (check_project's summary: baseline.moved_from)
    for path in LEAVES_OUT.get((scope, entry), {}):
        head, _, key = path.partition(".")
        if key and "." not in key and "[" not in head and isinstance(found.get(head), dict):
            found[head] = {name: value for name, value in found[head].items() if name != key}
    return found


def _same(path: str, output, reference) -> None:
    field, expected = BY_PATH[path], value_at(reference, path)
    assert present(expected, field.on_some), f"the reference has no {path}: the input does not hold the field"
    found = value_at(output, path)
    assert present(found, field.on_some)
    if field.compare == "value":
        assert found == expected


@pytest.mark.parametrize("path,entry", _cells(FILE))
def test_every_entry_point_returns_the_field_of_one_file_with_the_same_value(path, entry, runs):
    variant, rel = input_of(path)
    found = runs[variant]["file"]
    _same(path, at_place(found[(entry, rel)], FILE, entry, path), _filtered(found[(REFERENCE[FILE], rel)], entry, FILE))


@pytest.mark.parametrize("path,entry", _cells(DIRECTORY))
def test_every_entry_point_returns_the_field_of_a_directory_with_the_same_value(path, entry, runs):
    variant, _ = input_of(path)
    found = runs[variant]["directory"]
    _same(path, found[entry], _filtered(found[REFERENCE[DIRECTORY]], entry, DIRECTORY))


# ---------- report --format json takes check's shape (step 4 of the result design) ----------

def _targets(runs):
    """(variant, target, check's answer, report's answer) of every conformance project: its directory and every file
    the one-file entry points ran for"""
    for variant, found in runs.items():
        yield variant, ".", found["directory"]["cli.check.json"], found["directory"]["cli.report.json"]
        for (entry, rel), output in found["file"].items():
            if entry == "cli.check.json":
                yield variant, rel, output, found["file"][("cli.report.json", rel)]


def test_every_field_of_check_json_is_at_the_same_top_level_path_of_report_json_with_an_equal_value(runs):
    """The identity of the design's section 11 that step 4 reaches: during this release all of check --format json but
    summary (report's deprecated object until the next release)"""
    differ = [(variant, target, key) for variant, target, check, report in _targets(runs)
              for key in check if key != "summary" and report.get(key, MISSING) != check[key]]
    assert differ == []


MISSING = object()
_FROZEN = json.loads((Path(__file__).parent / "conformance" / "report_frozen_copies.json").read_text(encoding="utf-8"))


def test_report_json_s_deprecated_copies_are_frozen(runs):
    """A deprecated copy keeps the value it had (main 36bdf06f, both environments): the summary object of every
    report, and a one-file report's files list (a one-file report's summary keeps the project's totals)"""
    changed = []
    for variant, target, _, report in _targets(runs):
        frozen = _FROZEN[variant][target]
        found = {"summary": report["summary"]} if target == "." else {key: report[key] for key in ("summary", "files")}
        changed += [(variant, target)] if found != (frozen if target != "." else {"summary": frozen}) else []
    assert changed == []


def _deprecated_copies(scope):
    from headrace.core_result_fields import DEPRECATED
    return [row for row in DEPRECATED if "cli.report.json" in row.entries and scope in row.same]


@pytest.mark.parametrize("scope", [FILE, DIRECTORY])
def test_report_json_s_deprecated_copies_equal_their_replacements_where_they_mean_the_same(scope, runs):
    """The deprecation entries of report's summary object (the design's section 4.5): the copy is present and equals
    the key that replaces it, where the two mean the same"""
    unequal = []
    for variant, target, _, report in _targets(runs):
        if (target == ".") != (scope == DIRECTORY):
            continue
        for row in _deprecated_copies(scope):
            copy = value_at(report, row.path)
            if present(copy) or present(value_at(report, row.replacement)):
                unequal += [] if copy == value_at(report, row.replacement) else [(variant, target, row.path)]
    assert unequal == [] and _deprecated_copies(scope)


def test_report_json_of_one_file_carries_the_totals_and_suggestions_of_that_file_alone(runs):
    """report <file> (the design's (e)): its own number total_functions counts the file's functions (src/case.py: one),
    the project's totals have no place at its top level, and its suggestions are the file's own; its deprecated
    summary keeps the project's totals (smaller choice 10)"""
    answer = runs["plain"]["file"][("cli.report.json", "src/case.py")]
    assert answer["total_functions"] == 1
    assert [key for key in ("total_files", "total_cycles", "files_checked", "files_not_checked") if key in answer] == []
    assert sorted({entry["file"] for entry in answer["suggestions"]} - {"src/case.py"}) == []
    assert answer["summary"]["total_files"] == 7


# ---------- A file no check runs for: every entry point says so (AZL-49) ----------

# The fields that say no check ran for a file: its risk level (not_checked), its summary with the reason, and the note
NOT_CHECKED_FIELDS = ("risk_level", "summary", "skipped_checks")
# safe_write does not write a file that is no code file of the project (the Rust file of a Python project): the answer
# of a write it refuses is held by the facts of its action (test_conformance_results_values.py), not asked here
NOT_WRITTEN = {"src/tool.rs": ("mcp.safe_write", "api.safe_write", "api.safe_write_file", "api.safe_write.force")}


def _not_checked_cells():
    cases = []
    for rel in NOT_CHECKED:
        for path in NOT_CHECKED_FIELDS:
            for entry in entry_points(FILE, kind=VERDICT):
                if entry == REFERENCE[FILE] or entry in NOT_WRITTEN.get(rel, ()) or entry not in entry_points(
                        FILE, True):
                    continue  # a text for a person says it by the sixth table's cells (test_core_person_outputs.py)
                key = (FILE, path, entry)
                reason = NOT_RETURNED_BY.get(key) or VALUE_DIFFERS.get(key) or DEPRECATED.get(key)
                marks = [pytest.mark.xfail(strict=True, reason=reason)] if reason else []
                cases.append(pytest.param(path, entry, rel, id=f"{rel}-{path}-{entry}", marks=marks))
    return cases


@pytest.mark.parametrize("path,entry,rel", _not_checked_cells())
def test_every_entry_point_says_that_no_check_ran_for_a_file(path, entry, rel, runs):
    found = runs["plain"]["file"]
    reference = found[(REFERENCE[FILE], rel)]
    assert reference["risk_level"] == "not_checked" and reference["skipped_checks"]
    _same(path, at_place(found[(entry, rel)], FILE, entry, path), _filtered(reference, entry, FILE))


def test_the_files_no_check_runs_for_are_of_three_kinds_and_a_directory_lists_the_exempt_one(runs):
    """The inputs of the cells above and of the directory's cells: an exempt file, a file of a language the project
    does not check and a minified file; a directory's result lists the exempt one as not checked and counts the
    other language's file among the sources no language reads, in every variant"""
    from headrace.core_not_checked import not_checked_kind
    kinds = [not_checked_kind(runs["plain"]["file"][(REFERENCE[FILE], rel)]) for rel in NOT_CHECKED]
    assert kinds == ["exempt", "no checks for its type", "minified"]
    for name, variant in runs.items():
        answer = variant["directory"][REFERENCE[DIRECTORY]]
        assert [entry["file"] for entry in answer["files"] if entry["risk_level"] == "not_checked"] == [NOT_CHECKED[0]]
        assert answer["files_not_checked"] == {"total": 1, "by_kind": {"exempt": 1}}
        # in the variant detected, scan.detect_by_files makes the Rust file's language a project language: checked
        unread = {} if name == "detected" else {".rs": 1}
        assert answer["unread_sources"]["by_extension"] == unread


# ---------- A partial entry point: what it returns has the value of a verdict entry point ----------

def _produced(paths):
    """The paths of a partial entry point's row that an input of the projects holds (NOT_PRODUCED: none holds a cut)"""
    return [path for path in paths if path not in NOT_PRODUCED]


@pytest.mark.parametrize("entry", list(PARTIAL_RETURNS))
def test_a_partial_entry_point_returns_exactly_the_fields_stated(entry, runs):
    output = runs["plain"]["file"][(entry, "src/case.py")]
    assert sorted(path for path in key_paths(output) if path in BY_PATH) == sorted(_produced(PARTIAL_RETURNS[entry]))


@pytest.mark.parametrize("entry,path", [(entry, path) for entry, paths in PARTIAL_RETURNS.items()
                                        for path in _produced(paths)])
def test_a_partial_entry_point_returns_its_fields_with_the_value_of_a_verdict_entry_point(entry, path, runs):
    found = runs["plain"]["file"]
    _same(path, found[(entry, "src/case.py")], _filtered(found[(REFERENCE[FILE], "src/case.py")], entry, FILE))


@pytest.mark.parametrize("entry,path,rel", [(entry, path, rel) for entry, paths in PARTIAL_NOT_CHECKED.items()
                                             for path in paths for rel in NOT_CHECKED])
def test_a_partial_entry_point_says_that_no_check_ran_with_the_value_of_a_verdict_entry_point(entry, path, rel, runs):
    """Q6 ruling 5 (S0 B-7): for a file no check runs for, a partial entry point returns the fields its row of
    PARTIAL_NOT_CHECKED names with the reference's value, so it reads as not checked, never as a pass"""
    found = runs["plain"]["file"]
    reference = found[(REFERENCE[FILE], rel)]
    assert reference["risk_level"] == "not_checked"
    _same(path, found[(entry, rel)], _filtered(reference, entry, FILE))


def test_every_partial_entry_point_that_marks_a_file_not_checked_is_a_row_of_partial_not_checked(runs):
    """Completeness (BR-10.5): a partial entry point whose answer for a file no check runs for carries the risk level
    not_checked is a row of PARTIAL_NOT_CHECKED, and its top-level fields are exactly those of its rows of
    PARTIAL_RETURNS and PARTIAL_NOT_CHECKED; and a row marks every such file"""
    def top(paths):
        return tuple(sorted({path for path in paths if path in BY_PATH and "." not in path}))
    marking = {}
    for entry in entry_points(FILE, True, PARTIAL):
        for rel in NOT_CHECKED:
            output = runs["plain"]["file"][(entry, rel)]
            if isinstance(output, dict) and output.get("risk_level") == "not_checked":
                marking.setdefault(entry, {})[rel] = top(key_paths(output))
    expected = {entry: {rel: top(PARTIAL_RETURNS[entry] + paths) for rel in NOT_CHECKED}
                for entry, paths in PARTIAL_NOT_CHECKED.items()}
    assert marking == expected


@pytest.mark.parametrize("entry,rel", [(entry, rel) for entry in NOT_CHECKED_OWN for rel in NOT_CHECKED])
def test_a_partial_entry_point_states_no_verdict_beside_the_not_checked_mark(entry, rel, runs):
    """AZL-60: beside the mark, a partial entry point's own keys hold the values NOT_CHECKED_OWN states"""
    output = runs["plain"]["file"][(entry, rel)]
    assert output["risk_level"] == "not_checked", output
    assert {key: output[key] for key in NOT_CHECKED_OWN[entry]} == NOT_CHECKED_OWN[entry]


def test_check_dependency_states_no_verdict_beside_the_mark_in_the_table():
    """Review L3: the conformance project's not-checked files lie in no layer, so no target makes their pair forbidden
    without changing other cells; the table's row is held here, so that emptying it fails"""
    assert NOT_CHECKED_OWN.get("mcp.check_dependency") == {"is_forbidden": False}


def test_a_partial_entry_point_returns_no_not_checked_field_for_a_file_it_checks(runs):
    for entry, paths in PARTIAL_NOT_CHECKED.items():
        output = runs["plain"]["file"][(entry, "src/case.py")]
        assert [path for path in paths if path not in PARTIAL_RETURNS[entry] and path in output] == []


# ---------- Completeness ----------

def _listed(path: str) -> bool:
    return path in BY_PATH or path in EXTRAS or any(path.startswith(f"{opaque}.") for opaque in OPAQUE)


def test_completeness_every_key_an_entry_point_returns_is_a_row_or_an_extra(runs):
    found = set()
    for variant in runs.values():
        outputs = list(variant["file"].values()) + list(variant["directory"].values())
        for output in outputs:
            found |= key_paths(output) if isinstance(output, dict) else set()
    assert sorted(path for path in found if not _listed(path)) == []


def test_completeness_the_result_classes_have_no_field_the_list_lacks():
    from headrace.checkers.base import Violation
    from headrace.core import CheckResult
    from headrace.enforcement import EnforcementResult
    named = {field.name for field in dataclasses.fields(CheckResult)}
    named |= {f"violations[].{field.name}" for field in dataclasses.fields(Violation)}
    named |= {field.name for field in dataclasses.fields(EnforcementResult)}
    assert sorted(path for path in named if not _listed(path)) == []


def _check_calls(stated: bool = True):
    """The calls that reach a check: the methods of the API entry points (and, with stated, those stated as no entry
    point, so that a public callable that calls one is seen and must itself be stated), as calls"""
    named = entry_points(FILE) + (tuple(NOT_AN_ENTRY_POINT) if stated else ())
    names = {name.split(".")[-1] for name in named if name.startswith("api.")}
    return tuple(f"{name}(" for name in sorted(names))


def _body(function) -> str:
    """The source of a function without its signature (a def names itself)"""
    try:
        source = inspect.getsource(function)
    except (OSError, TypeError):
        return ""
    return re.split(r"\)(?:\s*->[^:]+)?:\n", source, maxsplit=1)[-1]


def _tool_source(tool) -> str:
    """The tool's class, and the functions of its module that the class calls by name"""
    import sys
    module, source = sys.modules[type(tool).__module__], inspect.getsource(type(tool))
    helpers = [value for name, value in vars(module).items() if inspect.isfunction(value) and f"{name}(" in source]
    return source + "".join(_body(helper) for helper in helpers)


def _tool_calls_a_check(source: str) -> bool:
    """Whether a tool's source calls a check: a method of an API entry point; a call of a method stated as no entry
    point (layer_of, make_result, naming_skips) makes no tool an entry point, since such a tool returns no result"""
    return any(call in source for call in _check_calls(stated=False))


def test_a_tool_that_looks_up_a_layer_calls_no_check_and_one_that_checks_a_file_does():
    """The review of S6, finding 7: a tool calling guard.dep_checker.layer_of( was sent to ENTRY_POINTS"""
    assert not _tool_calls_a_check("return {'layer': guard.dep_checker.layer_of(rel)}")
    assert _tool_calls_a_check("result = guard.check_file(rel)")


def test_completeness_every_tool_that_calls_a_check_is_an_entry_point():
    from headrace.tools import get_all_tools
    calling = {f"mcp.{tool.get_name()}" for tool in get_all_tools() if _tool_calls_a_check(_tool_source(tool))}
    # a call of a method stated as no entry point (layer_of, make_result, naming_skips) makes no tool an entry point:
    # such a tool returns no check result (check_dependency, which calls layer_of, is a partial entry point by its row)
    assert sorted(calling - set(entry_points(FILE)) - set(entry_points(DIRECTORY))) == []


def _returns_a_result(member) -> bool:
    try:
        annotation = inspect.signature(member).return_annotation
    except (TypeError, ValueError):
        return False
    return getattr(annotation, "__name__", annotation) in ("CheckResult", "EnforcementResult")


def _public_callables():
    """(name, callable) of the public API: the functions headrace exports and the public methods of the classes it
    exports"""
    import headrace
    for exported in (getattr(headrace, name) for name in headrace.__all__):
        if inspect.isfunction(exported):
            yield exported.__name__, exported
        elif inspect.isclass(exported):
            yield from ((name, member) for name, member in inspect.getmembers(exported)
                        if callable(member) and not name.startswith("_") and not inspect.isclass(member))


def test_completeness_every_public_callable_that_reaches_a_check_is_an_entry_point():
    """By its return annotation or by its body calling a check (so a Dict or a List[Violation] answer is seen)"""
    reaching = {f"api.{name}" for name, member in _public_callables()
                if _returns_a_result(member) or any(call in _body(member) for call in _check_calls())}
    assert sorted(reaching - set(entry_points(FILE)) - set(NOT_AN_ENTRY_POINT)) == []


def test_completeness_every_output_format_of_check_and_report_is_an_entry_point():
    """The formats from the command line's own choices"""
    from headrace.cli import create_parser
    commands = next(action for action in create_parser()._actions if action.choices and "check" in action.choices)
    for command in ("check", "report"):
        formats = set(next(action for action in commands.choices[command]._actions if "--format" in
                           action.option_strings).choices)
        for scope in (FILE, DIRECTORY):
            listed = {name.split(".")[2] for name in entry_points(scope) if name.startswith(f"cli.{command}.")}
            assert listed == formats, (command, scope)


def test_completeness_every_subcommand_returns_a_result_or_is_stated_as_not():
    from headrace.cli import create_parser
    parser = create_parser()
    commands = set(next(action for action in parser._actions if action.choices and "check" in action.choices).choices)
    with_result = {entry.name.split(".")[1] for entry in ENTRY_POINTS if entry.name.startswith("cli.")}
    assert commands == with_result | set(NOT_A_CHECK_RESULT)


def test_every_field_row_has_a_known_scope_and_every_extra_names_entry_points():
    assert {field.scope for field in FIELDS} <= {FILE, DIRECTORY, "both"}
    names = {entry.name for entry in ENTRY_POINTS}
    assert all(set(entries) <= names for entries in EXTRAS.values())
