"""The conformance tests of the values of a check result over every input (stage S0 of the structure plan, list 2 in
conformance.results; recheck finding R1): every value a structured verdict entry point returns, for every variant of
conformance.result_projects that checks files (plain, limits, baseline, lenient) and every checked file, is the value
the reference (Headrace.check_file of the same file and content) gives, after the entry point's filter of findings
(conformance.results.shown, applied whether or not it is stated: an unstated filter is a fact of its own); the risk a
message, pre_check or post_check states as "risk N/100" is the reference's risk score. The answers of safe_write for a
file it writes (src/grow.py of the plain variant passes with warnings; src/case.py of the lenient variant does not
pass and is written with the enforcement layer off; force=True writes src/case.py of every variant) return the fields
WRITTEN_RETURNS names. The (field, entry point) pairs whose difference is already a named exception of
test_conformance_results.py (VALUE_DIFFERS) are not compared again. A difference found here is a named exception, a
strict xfail with the fact; S0 repairs none of them."""
import re

import pytest

from conformance.result_calls import MISSING, present, value_at
from conformance.result_projects import run_all
from conformance.results import BY_PATH, FIELDS, FILE, REFERENCE, VERDICT, at_place, entry_points, shown
from test_conformance_results import DEPRECATED, VALUE_DIFFERS
from headrace.core_result_facts import ACTION_DIFFERS, ACTION_LEAVES_OUT, WRITE_NOT_MADE, action_differs
from conformance.result_projects import WRITE_KINDS, WRITING

READ_VARIANTS = ("plain", "limits", "baseline", "lenient")  # the variants whose files are checked one by one
_RISK = re.compile(r"risk (\d+)/100")
_STATEMENTS = ("message", "pre_check", "post_check")
# The fields of the result the answer of safe_write returns for a file it writes (a passing file with warnings)
# at its top level, beside check, which holds the whole result (step 3 of the result design)
WRITTEN_RETURNS = {entry: ("risk_score", "score_points", "skipped_checks", "skips")
                   for entry in ("mcp.safe_write", "api.safe_write", "api.safe_write_file", "api.safe_write.force")}
# VALUES_EXCEPTIONS counts the entry points whose values of the result disagree with the reference, each held as a
# strict expected failure; an entry is added only by the lead, with a reason, seen by an independent look (L2).
VALUES_EXCEPTIONS = {}


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    return run_all(tmp_path_factory)


def _filtered(reference: dict, entry: str) -> dict:
    if not isinstance(reference.get("violations"), list):
        return reference
    return {**reference, "violations": shown(entry, reference["violations"], FILE, stated_only=False)}


def _kind(output, rel: str):
    """The kind of a write safe_write does not make (a key of the table's WRITE_NOT_MADE): the kind of its input
    (conformance.result_projects.WRITE_KINDS), else its action; None for any other answer"""
    action = output.get("action") if isinstance(output, dict) else None
    return WRITE_KINDS.get(rel, action) if action in ("rejected", "failed") else None


def _differences(output: dict, reference: dict, entry: str, kind=None, stated=None):
    """The fields output returns with another value than the reference, and the risks its statements give; for the
    answer of a write safe_write does not make (of kind), the differences the table states for its kind
    (headrace.core_result_facts.action_differs) are left out and added to stated"""
    found = []
    by_action = action_differs(kind, entry) if kind else {}
    for field in FIELDS:
        if field.scope == "directory" or field.compare != "value" or (FILE, field.path, entry) in VALUE_DIFFERS \
                or (FILE, field.path, entry) in DEPRECATED:
            continue
        # a write's result is its check (step 3); the differences stated for a write not made are of its own keys
        holder = output if field.path in by_action else at_place(output, FILE, entry, field.path)
        if field.path in by_action:
            if stated is not None and present(value_at(holder, field.path), True) and \
                    value_at(holder, field.path) != value_at(reference, field.path):
                stated.add((kind, entry, field.path))
            continue
        value = value_at(holder, field.path)
        if present(value, True) and value != value_at(reference, field.path):
            found.append(field.path)
    for key in _STATEMENTS if not by_action else ():
        risks = _RISK.findall(output.get(key) or "") if isinstance(output.get(key), str) else []
        found += [f"{key} risk" for risk in risks if int(risk) != reference["risk_score"]]
    return found


@pytest.mark.parametrize("entry", [pytest.param(entry, marks=[pytest.mark.xfail(
    strict=True, reason=VALUES_EXCEPTIONS[entry])] if entry in VALUES_EXCEPTIONS else [])
    for entry in entry_points(FILE, True, VERDICT) if entry != REFERENCE[FILE]])
def test_every_value_an_entry_point_returns_is_the_reference_s_on_every_input(entry, runs):
    differences = []
    for variant in READ_VARIANTS:
        found = runs[variant]["file"]
        for (name, rel), output in found.items():
            if name == entry:
                reference = _filtered(found[(REFERENCE[FILE], rel)], entry)
                differences += [(variant, rel, path) for path in _differences(output, reference, entry,
                                                                              _kind(output, rel))]
    assert differences == []


@pytest.mark.parametrize("entry", list(WRITTEN_RETURNS))
def test_the_answer_for_a_written_file_returns_the_fields_stated(entry, runs):
    answer = runs["plain"]["file"][(entry, "src/grow.py")]
    assert answer.get("action") == "written"
    returned = sorted(path for path in BY_PATH if "." not in path and value_at(answer, path) is not MISSING)
    assert returned == sorted(WRITTEN_RETURNS[entry])
    assert answer["risk_score"] > 0  # a written file with warnings: its score is compared, not a 0


def test_the_written_inputs_are_written(runs):
    """The inputs the value test reads for a written answer: a passing file, and a failing one written anyway"""
    assert runs["lenient"]["file"][("mcp.safe_write", "src/case.py")]["action"] == "written"
    assert runs["plain"]["file"][("api.safe_write.force", "src/case.py")]["action"] == "written"


def _write_answers(runs):
    """(variant, entry, rel, answer, kind) of every answer of safe_write for a write it does not make"""
    for variant in READ_VARIANTS:
        for (name, rel), output in runs[variant]["file"].items():
            if _kind(output, rel):
                yield variant, name, rel, output, _kind(output, rel)


def test_every_entry_point_that_writes_is_given_every_kind_of_write_it_does_not_make(runs):
    """Every kind of the table's WRITE_NOT_MADE (refused, failed, a content that cannot be encoded as UTF-8) reaches
    every entry point that writes, and its answer gives the action the table states for the kind"""
    reached = {(name, kind, output["action"]) for _, name, _, output, kind in _write_answers(runs)}
    writing = [entry for entry in WRITING if entry in WRITTEN_RETURNS]
    assert reached == {(entry, kind, action) for entry in writing for kind, action in WRITE_NOT_MADE.items()}


def test_a_refused_or_failed_write_leaves_out_the_fields_the_table_states(runs):
    present_keys = [(name, rel, key) for _, name, rel, output, kind in _write_answers(runs)
                    for key in ACTION_LEAVES_OUT[kind] if key in output]
    assert present_keys == []


def test_each_stated_difference_of_a_refused_or_failed_write_is_seen(runs):
    """Strict: a difference the table states (ACTION_DIFFERS) that no answer shows any longer fails here"""
    stated = set()
    for variant, name, rel, output, kind in _write_answers(runs):
        _differences(output, _filtered(runs[variant]["file"][(REFERENCE[FILE], rel)], name), name, kind, stated)
    expected = {(action, entry, path) for (action, where), paths in ACTION_DIFFERS.items() for path in paths
                for entry in (WRITTEN_RETURNS if where == "*" else (where,))}
    assert stated == expected
