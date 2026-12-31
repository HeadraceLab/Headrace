"""The conformance tests of the kinds of findings (stage S0 of the structure plan, list 1 in conformance.findings),
generated from its rows; each makes a real finding of the kind in a scratch project (conformance.finding_projects).

For every kind: the list is complete (by the program's source and by running); it has a points rule that score_points
follows; explain_violation knows it through the MCP tool and the API; the baseline knows a finding of it at the next
check, or it is stated as not accepted; an exemption naming it leaves it out and nothing else, or it is stated as not
exemptible. The document tables and the settings are in test_conformance_findings_docs.py. Where today's program
does not do what a demand says, the case is a named exception (EXCEPTIONS), a strict xfail with the fact; S0
repairs none of them."""
import ast
from pathlib import Path

import pytest

from conformance.entry_calls import cli, tool
from conformance.finding_projects import CASES, project_of
from conformance.finding_runs import run_all
from conformance.findings import (BY_NAME, KINDS, NAMES, baseline_known_possible, exemption_name,
                                  expected_points)

SRC = Path(__file__).resolve().parent.parent / "src" / "headrace"

# ---------- The named exceptions: what the demands found ----------

# EXCEPTIONS counts the demands on the findings the program does not meet, each held as a strict expected failure; an
# entry is added only by the lead, with a reason, seen by an independent look (L2).
EXCEPTIONS = {}


def _cases(test: str, names=NAMES):
    return [pytest.param(name, id=name, marks=pytest.mark.xfail(strict=True, reason=EXCEPTIONS[(test, name)]))
            if (test, name) in EXCEPTIONS else pytest.param(name, id=name) for name in names]


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    return run_all(tmp_path_factory.mktemp("findings"))


def _of(result, name):
    return [v for v in result.violations if v.type == name]


# ---------- Completeness: the list holds every kind the program makes ----------

def _violation_types_in_source():
    """The type of every Violation(...) call under src/headrace; a type that is not a literal is listed as such"""
    found = set()
    for path in sorted(SRC.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) == "Violation":
                kinds = [k.value for k in node.keywords if k.arg == "type"] + node.args[:1]
                for kind in kinds:
                    found.add(kind.value if isinstance(kind, ast.Constant) else f"<not a literal in {path.name}>")
    return found


def test_completeness_every_violation_type_in_the_source_is_a_row():
    assert _violation_types_in_source() == set(NAMES)


def test_completeness_every_kind_the_runs_make_is_a_row_and_every_row_is_made(runs):
    made = {v.type for variant in ("plain", "exempt") for result in runs[variant].values() for v in result.violations}
    assert made == set(NAMES)


@pytest.mark.parametrize("name", _cases("case"))
def test_each_case_makes_a_finding_of_its_kind(name, runs):
    assert _of(runs["plain"][name], name)


# ---------- Severity: the default and the severity of each language where it differs ----------

@pytest.mark.parametrize("name", _cases("severity"))
def test_the_case_s_findings_have_the_default_severity(name, runs):
    assert {v.severity for v in _of(runs["plain"][name], name)} == {BY_NAME[name].severity}


@pytest.mark.parametrize("name,family", [(kind.name, family) for kind in KINDS
                                         for family, _, _ in kind.severity_by_family])
def test_the_severity_of_a_language_where_it_differs_is_the_column_s(name, family, runs):
    expected = {severity for f, severity, _ in BY_NAME[name].severity_by_family if f == family}
    found = {v.severity for v in _of(runs["plain"][(name, family)], name)}
    assert found and found == expected


# ---------- Points: score_points follows the row's rule ----------

@pytest.mark.parametrize("name", _cases("points"))
def test_score_points_follows_the_points_rule(name, runs):
    result = runs["plain"][name]
    expected = expected_points(name, [v.severity for v in _of(result, name)], 20)
    assert result.score_points.get(name, 0) == expected
    assert sum(result.score_points.values()) >= result.risk_score


# ---------- explain_violation knows the kind ----------

def _explained(answer: dict) -> bool:
    return bool(answer.get("explanation")) and not answer["explanation"].startswith("unknown violation type")


@pytest.mark.parametrize("name", _cases("explain-mcp"))
def test_explain_violation_knows_it_through_the_mcp_tool(name, runs):
    finding = _of(runs["plain"][name], name)[0]
    root = runs["roots"][("plain", project_of(name))]
    assert _explained(tool(root, "explain_violation", {"violation_type": name, "message": finding.message}))


@pytest.mark.parametrize("name", _cases("explain-api"))
def test_explain_violation_knows_it_through_the_api(name, runs):
    from headrace import Headrace
    from headrace.tools import ExplainViolationTool
    finding = _of(runs["plain"][name], name)[0]
    guard = Headrace(str(runs["roots"][("plain", project_of(name))]))
    assert _explained(ExplainViolationTool().execute_tool(guard, {"violation_type": name, "message": finding.message}))


# ---------- The baseline knows it, or it is stated as not accepted ----------

@pytest.mark.parametrize("name", _cases("baseline"))
def test_the_baseline_knows_it_at_the_next_check_or_it_is_stated_as_not_accepted(name, runs):
    kind = BY_NAME[name]
    assert kind.baseline_accepts == baseline_known_possible(name)  # the list's statement is the code's
    marks = [getattr(v, "baseline", None) for v in _of(runs["baseline"][name], name)]
    assert marks, "the case makes no finding of the kind with a baseline"
    assert marks == (["known"] * len(marks) if kind.baseline_accepts else [m for m in marks if m != "known"])


# ---------- An exemption naming it leaves it out and nothing else, or it is stated as not exemptible ----------

def _shown(violations):
    return sorted((v.type, v.message) for v in violations)


@pytest.mark.parametrize("name", _cases("exemption"))
def test_an_exemption_naming_it_leaves_it_out_and_nothing_else_or_it_is_not_exemptible(name, runs, tmp_path):
    kind = BY_NAME[name]
    assert kind.exemptible == (exemption_name(name) is not None)  # the list's statement is the code's
    if kind.exemptible:
        plain, exempt = runs["plain"][name], runs["exempt"][name]
        assert _of(plain, name) and not _of(exempt, name)
        assert _shown(exempt.violations) == _shown([v for v in plain.violations if v.type != name])
    else:  # stated: rules check names checks: [<name>] an unknown check
        root = tmp_path / "rules"
        (root / ".headrace").mkdir(parents=True)
        (root / ".headrace" / "rules.yaml").write_text(
            f"exemptions:\n  - {{pattern: 'src/**', reason: why, checks: [{name}]}}\n", encoding="utf-8")
        assert f"unknown check '{name}'" in cli(root, "rules", "check")[1]


def test_every_case_but_the_artifact_has_a_finding_of_another_kind(runs):
    """So that the exemption test sees "nothing else": an artifact file holds no code, so nothing else can be found"""
    lonely = sorted(name for name in NAMES if BY_NAME[name].exemptible
                    and not [v for v in runs["plain"][name].violations if v.type != name])
    assert lonely == ["artifact_placement"]


# ---------- The case of a kind that is off by default turns it on (review of S6, finding 4) ----------

def _off(default) -> bool:
    """Whether a switch's default leaves the check off: false, an empty list, nothing, or a mapping not enabled"""
    if isinstance(default, dict):
        return not default.get("enabled", True)
    return default is None or default is False or default == []


def _set_in(rules: dict, path: str):
    node = rules
    for part in path.split("."):
        node = node.get(part) if isinstance(node, dict) else None
    return node


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_case_of_a_kind_off_by_default_turns_its_switch_on(name):
    """A new kind whose switch is off by default makes no finding in its case until PY_RULES or R_RULES of
    tests/conformance/finding_projects.py (the rules of the case's project) turn it on: this test names that place"""
    from conformance.finding_projects import PY_RULES, R_RULES
    from headrace.config_keys import row
    switch = BY_NAME[name].switch
    if switch is None or not _off(row(switch).default):
        return
    rules = PY_RULES if CASES[name][0] == "py" else R_RULES
    value = _set_in(rules, switch)
    turned_on = value.get("enabled", True) if isinstance(value, dict) else bool(value)
    assert turned_on, f"{name}: turn {switch} on in the rules of the case's project ({CASES[name][0]})"


@pytest.mark.parametrize("name", [kind.name for kind in KINDS if kind.write_time])
def test_the_case_of_a_kind_made_at_write_time_is_checked_as_new_code(name):
    """A kind whose row states write_time is made only for code about to be written: its case makes the finding only
    when NEW_CODE of tests/conformance/finding_projects.py gives the new code for it (second read of S6, point 1)"""
    from conformance.finding_projects import NEW_CODE
    assert name in CASES and name in NEW_CODE, \
        f"{name}: give its new code in NEW_CODE of tests/conformance/finding_projects.py"
