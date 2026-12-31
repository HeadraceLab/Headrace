"""The precision of the identity harness's announcement of stream mcp-14-d (tests/conformance/announced.json, the entry
mcp14d-instructions-harness): it allows the one line of mcp.out it names, the instructions, changed in exactly the
three ways the stream changes it (the line that rules files are written by hand; the path at the fixed width of 60,
a trailing part the harness does not normalise; the clause of the classes off no longer fitting in four copies), and
no other change of that line (the independent look's M3 of 2026-12-07). The entry is read through
conformance.announced.entry_or_skip (merge-to-main empties announced.json, so on main the test skips)."""
import pytest

from conformance import announced

# The real pair of the identity run against lead-eab3c15c: copy ky, ts3.12, the line of mcp.out that differs
KY_MAIN = (
    '    "instructions": "Headrace checks this project (<REPO>) against the built-in default rules (no rule'
    's file was found).\\nLayers: views (src/views/**) must not depend on repositories; services (src/ser'
    'vices/**) must not depend on views; repositories (src/repositories/**) must not depend on views, ser'
    'vices; models (src/models/**) has no forbidden dependencies.\\nNone of these built-in default layers'
    ' matches a file of this project, so no layer rule applies; run headrace init to write layers for it.\\n'
    'Size limits: 500 lines per file, 50 lines per function, 20 methods per class (Python; off for TypeSc'
    'ript: set size.max_class_methods).\\nA check passes when it has no error-level violation and its ris'
    'k score is below 60. Risk score: 30 points per error, 10 per warning, 5 per info (a duplicate body a'
    't info 0, duplicate names at most 20 together), capped at 100; score_points gives the points per typ'
    'e.\\nDangerous-call patterns (forbidden_patterns.dangerous_calls): off. Unused imports check (unused'
    '_imports.enabled): off. New dependency cycles (dependency_cycles.enabled): on, at level error (depen'
    'dency_cycles.severity).\\nWorkflow: check code with pre_flight_check before writing it, write the fi'
    'le with safe_write, and call explain_violation to understand a violation. This summary gives the rul'
    'es as they were read when the session started; enforcement_status says whether the rules file has ch'
    'anged since.",')
KY_BRANCH = (
    '    "instructions": "Headrace checks this project (.../claude-work/infra/identity/work/work.<RUN>/ts3.'
    '12/ky) against the built-in default rules (no rules file was found).\\nRules files are written by ha'
    'nd (headrace rules check validates them).\\nLayers: views (src/views/**) must not depend on repositori'
    'es; services (src/services/**) must not depend on views; repositories (src/repositories/**) must not'
    ' depend on views, services; models (src/models/**) has no forbidden dependencies.\\nNone of these bu'
    'ilt-in default layers matches a file of this project, so no layer rule applies; run headrace init to w'
    'rite layers for it.\\nSize limits: 500 lines per file, 50 lines per function, 20 methods per class.\\n'
    'A check passes when it has no error-level violation and its risk score is below 60. Risk score: 30 p'
    'oints per error, 10 per warning, 5 per info (a duplicate body at info 0, duplicate names at most 20 '
    'together), capped at 100; score_points gives the points per type.\\nDangerous-call patterns (forbidd'
    'en_patterns.dangerous_calls): off. Unused imports check (unused_imports.enabled): off. New dependenc'
    'y cycles (dependency_cycles.enabled): on, at level error (dependency_cycles.severity).\\nWorkflow: c'
    'heck code with pre_flight_check before writing it, write the file with safe_write, and call explain_'
    'violation to understand a violation. This summary gives the rules as they were read when the session'
    ' started; enforcement_status says whether the rules file has changed since.",')
BY_HAND = "\\nRules files are written by hand (headrace rules check validates them)."


def _entry() -> dict:
    helper = getattr(announced, "entry_or_skip", None)
    if helper is None:  # the one road arrives with fix/cmc-entry-test-20261207, merged before this branch at gate 26
        pytest.skip("conformance.announced.entry_or_skip is not on this tree yet")
    return helper("mcp14d-instructions-harness")


def _stray(before: str, after: str) -> list:
    return announced.stray_lines(before + "\n", after + "\n", [_entry()])


def test_the_entry_allows_the_real_pair_of_lines():
    assert _stray(KY_MAIN, KY_BRANCH) == []


def test_the_entry_allows_no_other_change_of_the_instructions():
    """A pair whose two lines are the same text, a pair whose new line lacks the by-hand sentence, a pair whose old
    line already carries it, and a pair whose new line keeps main's path are each stray"""
    assert _stray(KY_BRANCH, KY_BRANCH + " ") != []
    assert _stray(KY_MAIN, KY_BRANCH.replace(BY_HAND, "", 1)) != []
    assert _stray(KY_MAIN.replace("found).", "found)." + BY_HAND, 1), KY_BRANCH) != []
    branch_path = KY_BRANCH[KY_BRANCH.index("(") + 1:KY_BRANCH.index(")")]
    assert _stray(KY_MAIN, KY_BRANCH.replace(branch_path, "<REPO>", 1)) != []
