"""The conformance tests of the fields of a check result, continued (stage S0 of the structure plan, list 2 in
conformance.results): a conditional field is present exactly when its row's "when present" says, at every
structured entry point that returns it; the documents' description of the result (docs/API.md, and the output
schemas the MCP tools declare) names every field and no other.

Each conditional field has an input where its condition holds and one where it does not (CONDITIONS); a key of each
violation or file (violations[].was, files[].block_reason, files[].score_points) is judged entry by entry. The texts
for a person are not asked: no text marks a field as absent. Where today's program does not do what a demand says,
the case is a named exception, a strict xfail with the fact; S0 repairs none of them."""
import re
from pathlib import Path

import pytest

from conformance.entry_calls import tool_schemas
from conformance.result_calls import present, value_at
from conformance.result_projects import build, run_all
from headrace.core_result_layouts import spliced
from headrace.tools.argument_resolver import checking_tools
from conformance.results import (ALWAYS, BOTH, BY_PATH, DIRECTORY, FIELDS, FILE, NOT_RETURNED_BY, PARTIAL_RETURNS,
                                 at_place, entry_points)

ROOT = Path(__file__).resolve().parent.parent

# path -> ((variant, file) where the condition holds, (variant, file) where it does not); None: judged per entry
_BASELINE = (("baseline", "src/grow.py"), ("plain", "src/grow.py"))
CONDITIONS = {
    FILE: {"block_reason": (("plain", "src/case.py"), ("plain", "src/fine.py")),
           "thresholds.sources": (("limits", "src/case.py"), ("plain", "src/case.py")),
           "thresholds.overrides": (("limits", "src/case.py"), ("plain", "src/case.py")),
           "thresholds.override": (("limits", "src/case.py"), ("limits", "src/fine.py")),
           "violations[].baseline": _BASELINE, "violations[].was": _BASELINE,
           **{field.path: _BASELINE for field in FIELDS if field.path.startswith("baseline")},
           "baseline.moved_from": (("baseline", "src/case.py"), ("baseline", "src/grow.py")),
           # step 5b: the analysis mode of a file a check ran for; src/legacy.py is exempt (no check runs)
           "analysis_mode": (("plain", "src/case.py"), ("plain", "src/legacy.py")),
           # the designer's answer 24: a nesting limit in effect (the nesting variant) or none
           "thresholds.max_nesting": (("nesting", "src/case.py"), ("plain", "src/case.py")),
           # the designer's answer 2: the rule of each finding a rule makes; src/legacy.py is exempt (no finding)
           **{f"violations[].{name}": (("plain", "src/case.py"), ("plain", "src/legacy.py"))
              for name in ("rule_id", "rule_source")},
           # the designer's answer 40: the rules name a second opinion (the opinion variant) or none; the reason of
           # an opinion that was not given, which a file that is not asked (src/legacy.py, exempt) has none of
           **{field.path: (("opinion", "src/fine.py"), ("plain", "src/fine.py")) for field in FIELDS
              if field.path.startswith("second_opinion") and field.scope != DIRECTORY},
           "second_opinion.reason": (("opinion", "src/fine.py"), ("opinion", "src/legacy.py")),
           "violations[].source": (("opinion", "src/fine.py"), ("plain", "src/case.py")),
           # design A: a size finding within the range above its limit (the nesting variant's src/grow.py) or none
           "violations[].within_range": (("nesting", "src/grow.py"), ("plain", "src/grow.py"))},
    DIRECTORY: {"thresholds.by_family": ("limits", "plain"), "thresholds.overrides": ("limits", "plain"),
                "violations[].baseline": ("baseline", "plain"), "violations[].was": ("baseline", "plain"),
                "files[].block_reason": ("plain", None),
                **{path: ("multi", "plain") for path in ("languages", "subprojects", "project_findings")},
                "language_marks": ("detected", "plain"), "thresholds.max_nesting": ("nesting", "plain"),
                "files[].score_points": ("plain", None), "files[].analysis_mode": ("plain", None),
                "violations[].rule_id": ("plain", None), "violations[].rule_source": ("plain", None),
                "violations[].source": ("opinion", "plain"),
                "violations[].within_range": ("nesting", "plain"),  # design A
                # the numbers of a directory's files by their second opinion (answer 40)
                **{field.path: ("opinion", "plain") for field in FIELDS
                   if field.path.startswith("second_opinion") and field.scope != FILE},
                # and each entry the field of its file (the lead's answer of 2026-11-30)
                **{field.path: ("opinion", "plain") for field in FIELDS
                   if field.path.startswith("files[].second_opinion")},
                **{field.path: ("baseline", "plain") for field in FIELDS if field.path.startswith("baseline")},
                **{field.path: ("plain", "limits") for field in FIELDS if field.path.startswith("layer_violations")}},
}
def _within_range(message: str) -> bool:
    from headrace.config_keys import DEFAULT_RANGE_PERCENT, range_end
    found = re.search(r"exceeds (\d+) \w+ \((\d+) ", message)
    return bool(found) and int(found.group(2)) <= range_end(int(found.group(1)), DEFAULT_RANGE_PERCENT)


# Per entry: whether an entry of the list should have the key
_PER_ENTRY = {"violations[].was": lambda v: v.get("baseline") == "worsened",
              "files[].block_reason": lambda f: f.get("go_ahead") is False,
              "files[].score_points": lambda f: f.get("risk_score", 0) > 0,
              "files[].analysis_mode": lambda f: f.get("risk_level") != "not_checked",
              # a finding no rule makes carries neither key (ruling S2)
              # (nor does a finding of a second opinion, which carries source, its origin, and no other does)
              **{f"violations[].{name}": lambda v: v.get("type") not in ("parse_error", "file", "path",
                                                                         "second_opinion")
                 for name in ("rule_id", "rule_source")},
              "violations[].source": lambda v: v.get("type") == "second_opinion",
              # design A: a size finding whose count lies within the range above the limit its message names (the
              # variants set no soft threshold and no range: the default)
              "violations[].within_range": lambda v: v.get("type") == "size" and _within_range(v.get("message", "")),
              "files[].second_opinion.reason": lambda f: (f.get("second_opinion") or {}).get("state") == "not_checked"}

# PRESENCE_EXCEPTIONS counts the cells of a conditional field an entry point does not return as the conditions say, each
# held as a strict expected failure; an entry is added only by the lead, with a reason, seen by an independent look
# (L2).
PRESENCE_EXCEPTIONS = {}


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    return run_all(tmp_path_factory)


def _cases(scope: str):
    from test_conformance_results import NOT_PRODUCED  # a field no conformance input holds has no cell
    cases = []
    for path in (path for path in CONDITIONS[scope] if path not in NOT_PRODUCED):
        assert BY_PATH[path].when != ALWAYS and BY_PATH[path].scope in (scope, "both")
        for entry in entry_points(scope, True):
            if (scope, path, entry) in NOT_RETURNED_BY or path not in PARTIAL_RETURNS.get(entry, (path,)):
                continue
            reason = PRESENCE_EXCEPTIONS.get((scope, path, entry))
            marks = [pytest.mark.xfail(strict=True, reason=reason)] if reason else []
            cases.append(pytest.param(path, entry, id=f"{path}-{entry}", marks=marks))
    return cases


def _holds(path: str, output, condition: bool, entry: str = "") -> bool:
    """Whether output has path exactly as the condition says (per entry for the keys of _PER_ENTRY); an attribute of a
    result object of the Python API, which cannot be left out, is absent when it is None"""
    if path in _PER_ENTRY:
        entries = output.get(path.split("[]")[0], [])
        key, inner = path.split(".")[-1], path.split("[].", 1)[1].split(".")[:-1]  # a key of a mapping of the entry

        def holder(item):
            for part in inner:
                item = item.get(part) or {}
            return item
        return all((key in holder(entry)) == (condition and _PER_ENTRY[path](entry)) for entry in entries) and (
            not condition or any(key in holder(entry) for entry in entries))
    value = value_at(output, path)
    return (present(value) and not (entry.startswith("api.") and value is None)) == condition


@pytest.mark.parametrize("path,entry", _cases(FILE))
def test_a_conditional_field_of_one_file_is_present_exactly_when_its_condition_holds(path, entry, runs):
    (holds_variant, holds_file), (not_variant, not_file) = CONDITIONS[FILE][path]
    holds, does_not = runs[holds_variant]["file"][(entry, holds_file)], runs[not_variant]["file"][(entry, not_file)]
    assert _holds(path, at_place(holds, FILE, entry, path), True, entry)
    assert _holds(path, at_place(does_not, FILE, entry, path), False, entry)


@pytest.mark.parametrize("path,entry", _cases(DIRECTORY))
def test_a_conditional_field_of_a_directory_is_present_exactly_when_its_condition_holds(path, entry, runs):
    holds_variant, not_variant = CONDITIONS[DIRECTORY][path]
    assert _holds(path, runs[holds_variant]["directory"][entry], True)
    if not_variant is not None:
        assert _holds(path, runs[not_variant]["directory"][entry], False)


def test_every_conditional_field_has_a_condition_or_is_stated_as_not_produced():
    from test_conformance_results import NOT_PRODUCED
    conditional = {field.path for field in FIELDS if field.when != ALWAYS}
    below = {path for path in conditional if path.partition(".")[0] in NOT_PRODUCED}  # the rows below such a field
    assert conditional == set(CONDITIONS[FILE]) | set(CONDITIONS[DIRECTORY]) | set(NOT_PRODUCED) | below


# ---------- The documents name every field and no other ----------

API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
# API_EXCEPTIONS counts the fields of the result docs/API.md does not name, each held as a strict expected failure; an
# entry is added only by the lead, with a reason, seen by an independent look (L2).
API_EXCEPTIONS = {}


@pytest.mark.parametrize("path", [pytest.param(field.path, id=field.path, marks=[pytest.mark.xfail(
    strict=True, reason=API_EXCEPTIONS[field.path])] if field.path in API_EXCEPTIONS else []) for field in FIELDS])
def test_docs_api_md_names_the_field(path):
    name = path.rsplit(".", 1)[-1].removesuffix("[]")
    assert f"`{name}`" in API or f'"{name}"' in API


def _check_dir_keys():
    """The keys of the table of docs/API.md's section "The JSON output of `check <dir>`" """
    section = API.split("### The JSON output of `check <dir>`", 1)[1].split("\n#", 1)[0]
    return [m.group(1) for m in re.finditer(r"^\| `(\w+)` \|", section, re.M)]


# The top-level fields of a directory's result that check <dir> --format json returns (review F2: languages and
# subprojects among them), each a row of the table
CHECK_DIR_FIELDS = [field.path for field in FIELDS if field.scope in (DIRECTORY, "both") and "." not in field.path
                    and "[]" not in field.path and (DIRECTORY, field.path, "cli.check.json") not in NOT_RETURNED_BY]


@pytest.mark.parametrize("path", CHECK_DIR_FIELDS)
def test_docs_api_md_s_check_dir_table_names_the_field(path):
    assert path in _check_dir_keys()


def test_docs_api_md_s_check_dir_table_names_no_key_the_list_lacks():
    assert sorted(set(_check_dir_keys()) - set(CHECK_DIR_FIELDS)) == []


def _dataclass_block(name: str):
    block = re.search(rf"class {name}:\n(.*?)```", API, re.S).group(1)
    return [m.group(1) for m in re.finditer(r"^    (\w+):", block, re.M)]


def test_docs_api_md_names_no_field_the_list_lacks():
    named = set(_dataclass_block("CheckResult")) | {f"violations[].{n}" for n in _dataclass_block("Violation")}
    assert sorted(named - set(BY_PATH)) == []


# The tools that check, by the property (tools.argument_resolver.checking_tools; check_project among them)
CHECKING_TOOLS = checking_tools()


@pytest.fixture(scope="module")
def schemas(tmp_path_factory):
    return tool_schemas(build(tmp_path_factory.mktemp("schemas"), "plain"))


def test_each_checking_tool_declares_an_output_schema_that_names_the_fields_it_returns(schemas):
    """Each tool that checks declares an outputSchema naming the fields it returns (a partial tool what it names;
    step 8 of the design of the tools' result schemas closed the named exception NO_OUTPUT_SCHEMA by deleting it)"""
    import headrace.core_result_facts as facts
    assert not hasattr(facts, "NO_OUTPUT_SCHEMA")
    for name in CHECKING_TOOLS:
        declared = set(schemas[name].get("outputSchema", {}).get("properties", {}))
        assert declared, name
        for scope in (FILE, DIRECTORY):
            for entry in (entry for entry in entry_points(scope)
                          if entry == f"mcp.{name}" or entry.startswith(f"mcp.{name}.")):
                laid_out = {name.partition("@")[0] for name in spliced(entry)}  # what the answer can carry
                expected = {field.path for field in FIELDS if "." not in field.path and field.scope in (scope, BOTH)
                            and field.path in laid_out and (scope, field.path, entry) not in NOT_RETURNED_BY
                            and field.path in PARTIAL_RETURNS.get(entry, (field.path,))}
                assert expected <= declared, (entry, sorted(expected - declared))
