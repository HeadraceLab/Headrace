"""The precision of the identity harness's announcements of stream mcp-15-width (tests/conformance/announced.json; the
look's M2 of 2026-12-08, as mcp-14-d's entry was narrowed in 3813fd45): mcp.out holds the whole instructions as one
JSON line, so each entry's patterns fix every character of that line but the directory (and the language the clause
names): a line that differs by more than the clause is stray. The entries are read through
conformance.announced.entry_or_skip (merge-to-main empties announced.json, so on main the tests skip)."""
import test_project_binding_visible
from conformance import announced

# The real line of copy Catch2 on main 5550086a, as the harness holds it (the directory shown as the harness's work
# path at main's width of 60; the harness does not normalise a trailing part)
CATCH2_MAIN = (
    '    "instructions": "Headrace checks this project (.../infra/identity/work/work.AbCdEf/ts3.12/Catch2) '
    'against the built-in default rules (no rules file was found).\\nRules files are written by hand (loom'
    'ex rules check validates them).\\nLayers: views (src/views/**) must not depend on repositories; servi'
    'ces (src/services/**) must not depend on views; repositories (src/repositories/**) must not depend o'
    'n views, services; models (src/models/**) has no forbidden dependencies.\\nNone of these built-in def'
    'ault layers matches a file of this project, so no layer rule applies; run headrace init to write layer'
    's for it.\\nSize limits: 500 lines per file, 50 lines per function, 20 methods per class (Python; off'
    ' for C++: set size.max_class_methods).\\nA check passes when it has no error-level violation and its '
    'risk score is below 60. Risk score: 30 points per error, 10 per warning, 5 per info (a duplicate bod'
    'y at info 0, duplicate names at most 20 together), capped at 100; score_points gives the points per '
    'type.\\nDangerous-call patterns (forbidden_patterns.dangerous_calls): off. Unused imports check (unus'
    'ed_imports.enabled): off. New dependency cycles (dependency_cycles.enabled): on, at level error (dep'
    'endency_cycles.severity).\\nWorkflow: check code with pre_flight_check before writing it, write the f'
    'ile with safe_write, and call explain_violation to understand a violation. This summary gives the ru'
    'les as they were read when the session started; enforcement_status says whether the rules file has c'
    'hanged since.",')
CLAUSE = " (Python; off for C++: set size.max_class_methods)."
CATCH2_BRANCH = CATCH2_MAIN.replace(CLAUSE, ".", 1)  # the line without the clause, everything else as on main


def _stray(name: str, before: str, after: str) -> list:
    return announced.stray_lines(before + "\n", after + "\n", [announced.entry_or_skip(name)])


def test_the_clause_entry_allows_the_real_pair():
    assert CLAUSE in CATCH2_MAIN and _stray("mcp15-classes-clause-harness", CATCH2_MAIN, CATCH2_BRANCH) == []


def test_the_clause_entry_allows_no_other_change_of_the_instructions():
    """A new line whose pass rule changes besides the clause, a pair whose old line has no clause (another change),
    and a new line that keeps the clause and changes something else are each stray"""
    name = "mcp15-classes-clause-harness"
    assert _stray(name, CATCH2_MAIN, CATCH2_BRANCH.replace("is below 60.", "is below 90.", 1)) != []
    assert _stray(name, CATCH2_BRANCH, CATCH2_BRANCH.replace("is below 60.", "is below 90.", 1)) != []
    assert _stray(name, CATCH2_MAIN, CATCH2_MAIN.replace("capped at 100", "capped at 90", 1)) != []


# The real rules.out of copy ky as the identity harness holds it (keys sorted, indent 1), main 14100564 and the join
# ce784e93 of gate 28 (lead-14100564, lead-ce784e93): the join adds one info object, its message the off line
KY_RULES_MAIN = """[
 {
  "file": null,
  "level": "info",
  "message": "Headrace 0.1.3 (<SRC>/headrace)"
 },
 {
  "file": null,
  "level": "info",
  "message": "no rules file, the built-in default rules apply (headrace init creates one)"
 },
 {
  "file": null,
  "level": "info",
  "message": "no enforcement configuration, the built-in enforcement rules apply"
 }
]"""
OFF_OBJECT = """ },
 {
  "file": null,
  "level": "info",
  "message": "methods per class: off by default for TypeScript (set size.max_class_methods)"
 }
]"""
KY_RULES_JOIN = KY_RULES_MAIN[:-len(" }\n]")] + OFF_OBJECT


def test_the_rules_check_entry_allows_the_real_pair_of_rules_out():
    """Gate 28's identity phase found `"file": null,` unannounced: the entry allows every line the info object adds
    in the harness's form"""
    assert _stray("mcp15-rules-check-classes-off", KY_RULES_MAIN, KY_RULES_JOIN) == []


def test_the_rules_check_entry_allows_no_other_object_or_form():
    """Another info object (another message), an object of another level or file, and the object's lines in another
    form than the harness's (keys unsorted or indented otherwise) are stray"""
    name = "mcp15-rules-check-classes-off"
    other = KY_RULES_JOIN.replace("methods per class: off by default for TypeScript (set size.max_class_methods)",
                                  "methods per class: off by default for Python (set size.max_class_methods)")
    assert _stray(name, KY_RULES_MAIN, other) != []
    assert _stray(name, KY_RULES_MAIN, KY_RULES_JOIN.replace('  "level": "info",\n  "message": "methods',
                                                             '  "level": "warning",\n  "message": "methods')) != []
    assert _stray(name, KY_RULES_MAIN, KY_RULES_JOIN.replace(' },\n {\n  "file": null,',
                                                             ' },\n {\n  "file": "src/a.ts",')) != []
    assert _stray(name, KY_RULES_MAIN, KY_RULES_JOIN.replace(' },\n {\n  "file": null,',
                                                             ' },\n {\n    "file": null,')) != []


def test_each_entry_reaches_the_outputs_that_change_and_no_other():
    """Gate 28's rerun: an entry must match its changed outputs alone. The copies of no language of the seven (axum,
    a Rust project; chi, a Go project) change in neither output, and are matched by neither entry, in either
    environment; ky (TypeScript) gains rules check's line, and on main its instructions had no room for the clause"""
    clause, rules = (announced.entry_or_skip(name) for name in ("mcp15-classes-clause-harness",
                                                                "mcp15-rules-check-classes-off"))
    for env in ("ts3.12", "py3.12"):
        for copy in ("axum", "chi"):
            assert not announced.matching(f"{env}/{copy}/mcp.out", [clause], announced.HARNESS)
            assert not announced.matching(f"{env}/{copy}/rules.out", [rules], announced.HARNESS)
        assert not announced.matching(f"{env}/ky/mcp.out", [clause], announced.HARNESS)
        assert announced.matching(f"{env}/ky/rules.out", [rules], announced.HARNESS)
        assert announced.matching(f"{env}/Catch2/mcp.out", [clause], announced.HARNESS)


# The real instructions line of copy ky as the harness holds it, its directory as <DIR>: on main f8a23172
# (lead-5464d09d) and on the head of weights-a 2389f62e (lead-2389f62e, the designer's wording A)
A_DIR = "<DIR>"
MAIN_LINE = (
    '    "instructions": "Headrace checks this project (<DIR>) against the built-in default rules (no rules'
    ' file was found).\\nRules files are written by hand (headrace rules check validates them).\\nLayers: vie'
    'ws (src/views/**) must not depend on repositories; services (src/services/**) must not depend on vie'
    'ws; repositories (src/repositories/**) must not depend on views, services; models (src/models/**) ha'
    's no forbidden dependencies.\\nNone of these built-in default layers matches a file of this project, '
    'so no layer rule applies; run headrace init to write layers for it.\\nSize limits: 500 lines per file, '
    '50 lines per function, 20 methods per class.\\nA check passes when it has no error-level violation an'
    'd its risk score is below 60. Risk score: 30 points per error, 10 per warning, 5 per info (a duplica'
    'te body at info 0, duplicate names at most 20 together), capped at 100; score_points gives the point'
    's per type.\\nDangerous-call patterns (forbidden_patterns.dangerous_calls): off. Unused imports check'
    ' (unused_imports.enabled): off. New dependency cycles (dependency_cycles.enabled): on, at level erro'
    'r (dependency_cycles.severity).\\nWorkflow: check code with pre_flight_check before writing it, write'
    ' the file with safe_write, and call explain_violation to understand a violation. This summary gives '
    'the rules as they were read when the session started; enforcement_status says whether the rules file'
    ' has changed since.",')
A_LINE = (
    '    "instructions": "Headrace checks this project (<DIR>) against the built-in default rules (no rules'
    ' file was found).\\nRules files are written by hand (headrace rules check validates them).\\nLayers: vie'
    'ws (src/views/**) must not depend on repositories; services (src/services/**) must not depend on vie'
    'ws; repositories (src/repositories/**) must not depend on views, services; models (src/models/**) ha'
    's no forbidden dependencies.\\nNone of these built-in default layers matches a file of this project, '
    'so no layer rule applies; run headrace init to write layers for it.\\nSize limits: 500 lines per file, '
    '50 lines per function, 20 methods per class.\\nA check passes when it has no error-level violation an'
    'd its risk score is below 60. Risk score: error 30, warning 10, info 5 (a duplicate body at info 0, '
    'duplicate names at most 20 together), cap 100; score_points: points per type.\\nDangerous-call patter'
    'ns (forbidden_patterns.dangerous_calls): off. Unused imports check (unused_imports.enabled): off. Ne'
    'w dependency cycles (dependency_cycles.enabled): on, at level error (dependency_cycles.severity).\\nW'
    'orkflow: check code with pre_flight_check before writing it, write the file with safe_write, and cal'
    'l explain_violation to understand a violation. This summary gives the rules as they were read when t'
    'he session started; enforcement_status says whether the rules file has changed since.",')


# The directory of the harness as shown at 60 characters and at 40 for copy ky (the width; the designer's 2b and 4,
# on his wording A of the weights' sentence: 40)
AT_60 = ".../claude-work/infra/identity/work/work.<RUN>/ts3.12/ky"
AT_40 = ".../work/work.<RUN>/ts3.12/ky"
# The 42 reference copies: at 40 the path of every one of them is shown shorter than at 60 (the shortest at 60,
# swift-composable-architecture's, is 54 characters)
COPIES = test_project_binding_visible.REFERENCE_COPIES


def test_the_width_entry_allows_the_path_shown_shorter_and_nothing_else():
    """The real form of the width's change on A (the path at 60 shown at 40, the rest of the line A's) passes; with the
    path at 60 kept, or with another sentence changed beside the path, the pair is stray; a path over 60 is not the
    width's"""
    name = "mcp15-path-width"
    at_40 = A_LINE.replace(A_DIR, AT_40, 1)
    at_60 = MAIN_LINE.replace(A_DIR, AT_60, 1)
    assert _stray(name, at_60, at_40) == []
    assert _stray(name, at_60, at_40.replace("is below 60.", "is below 90.", 1)) != []
    assert _stray(name, at_60, at_60) == []
    assert _stray(name, at_60, at_60.replace(AT_60, AT_60[:-2] + "kz", 1)) != []
    assert _stray(name, at_40.replace(AT_40, AT_60 + "x" * 4, 1), at_40) != []


def test_the_width_entry_reaches_the_copies_whose_path_is_cut_and_no_other():
    """The width's entry names the copies whose instructions line changes, each by name, never every copy: the 42
    copies (each path is cut shorter at 40), in either environment; a copy the harness does not hold, and another
    output of a copy, are matched by no entry"""
    width = announced.entry_or_skip("mcp15-path-width")
    assert "*/*/mcp.out" not in width["harness_outputs"] and len(width["harness_outputs"]) == len(COPIES)
    for env in ("ts3.12", "py3.12"):
        for copy in COPIES:
            assert announced.matching(f"{env}/{copy}/mcp.out", [width], announced.HARNESS), copy
        assert not announced.matching(f"{env}/a-copy-not-held/mcp.out", [width], announced.HARNESS)
        assert not announced.matching(f"{env}/ky/rules.out", [width], announced.HARNESS)
