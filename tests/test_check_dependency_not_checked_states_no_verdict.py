"""AZL-60, the lead's ruling: a not-checked answer states no verdict. check_dependency on a source the checks leave
out (every kind its not-checked mark covers: outside the scope, ignored by .gitignore, under a directory the scan
skips, exempt, ignore_patterns, minified JavaScript, a file no project language reads) answers is_forbidden false
beside the mark, also where the layer rules forbid the pair (source_layer and target_layer stay the facts of the glob
match, option (a) of review L1); the same pair from a checked source stays forbidden. AZL-66, the lead's ruling: a
source exempt from the dependency check alone (a partial exemption) gets the same answer, its mark naming the dependency
check alone (the coordinator's ruling: never more than is true); a source exempt from other checks alone keeps the
verdict."""
import pytest

from headrace.guard import Headrace
from headrace.tools.check_tools import CheckDependencyTool

TARGET = "src/repositories/store.py"
LAYERS = ('layers:\n  - name: views\n    pattern: "src/views/**"\n    forbidden_dependencies: [repositories]\n'
          '  - name: repositories\n    pattern: "src/repositories/**"\n    forbidden_dependencies: []\n')
# An exemption from the dependency check alone (AZL-66)
PARTIAL = "exemptions:\n  - pattern: 'src/views/**'\n    checks: [dependency]\n    reason: legacy\n"
# kind -> (source, the files the kind needs besides the source and the target)
KINDS = {
    "scope": ("src/views/a.py", {".headrace/rules.yaml": LAYERS + "scope: ['src/models/**']\n"}),
    "gitignore": ("src/views/gen/a.py", {".gitignore": "src/views/gen/\n"}),
    "skipped_directory": ("src/views/node_modules/a.py", {}),
    "exempt": ("src/views/a.py", {".headrace/rules.yaml": LAYERS + "exemptions:\n  - pattern: 'src/views/**'\n"
                                                         "    reason: generated\n"}),
    "ignore_patterns": ("src/views/a.py", {".headrace/enforcement.json":
                                           '{"enforcement": {"ignore_patterns": ["src/views/*"]}}'}),
    "partial_dependency": ("src/views/a.py", {".headrace/rules.yaml": LAYERS + PARTIAL}),
    "minified": ("src/views/app.min.js", {}),
    "no_language": ("src/views/notes.txt", {}),
}


def _ask(root, files, source):
    for rel, text in {"pyproject.toml": "[project]\nname = 'app'\n", TARGET: "def load():\n    return 1\n",
                      source: "from src.repositories.store import load\n", **files}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return CheckDependencyTool().execute(Headrace(str(root)), {"source": source, "target": TARGET})


@pytest.mark.parametrize("kind", sorted(KINDS))
def test_a_left_out_source_in_a_forbidden_pair_answers_not_forbidden_beside_its_mark(kind, tmp_path):
    source, files = KINDS[kind]
    payload = _ask(tmp_path / "p", files, source)
    assert (payload["source_layer"], payload["target_layer"]) == ("views", "repositories"), payload
    assert payload["risk_level"] == "not_checked" and payload["recommendation"] == payload["summary"], payload
    assert payload["is_forbidden"] is False, payload


def test_the_same_pair_from_a_checked_source_is_forbidden(tmp_path):
    payload = _ask(tmp_path / "p", {}, "src/views/a.py")
    assert (payload["source_layer"], payload["target_layer"], payload["is_forbidden"]) == ("views", "repositories",
                                                                                          True), payload
    assert "risk_level" not in payload


def test_a_partial_exemption_from_dependency_carries_a_mark_naming_the_dependency_check(tmp_path):
    payload = _ask(tmp_path / "p", *reversed(KINDS["partial_dependency"]))
    # The coordinator's ruling: the narrower wording, in check_file's form, so the mark never says more than is true
    assert payload["skipped_checks"] == ["dependency (file exempt from this check: legacy)"], payload
    assert payload["summary"] == "\u23ed\ufe0f exempt from the dependency check: src/views/a.py (legacy)", payload


def test_a_multi_line_reason_is_one_line_in_the_partial_mark(tmp_path):
    rules = LAYERS + PARTIAL.replace("reason: legacy", "reason: |\n      line one\n        line two")
    payload = _ask(tmp_path / "p", {".headrace/rules.yaml": rules}, "src/views/a.py")
    assert payload["skipped_checks"] == ["dependency (file exempt from this check: line one line two)"], payload
    assert payload["summary"] == "\u23ed\ufe0f exempt from the dependency check: src/views/a.py (line one line two)"
    assert payload["recommendation"] == payload["summary"]


def test_a_full_exemption_keeps_exempt_from_checks(tmp_path):
    payload = _ask(tmp_path / "p", *reversed(KINDS["exempt"]))
    assert payload["skipped_checks"] == ["file exempt: generated"], payload
    assert payload["summary"] == "\u23ed\ufe0f exempt from checks: src/views/a.py (generated)", payload


@pytest.mark.parametrize("checks", ["[size]", "[naming, size]"])
def test_a_partial_exemption_from_other_checks_keeps_the_verdict(checks, tmp_path):
    rules = LAYERS + f"exemptions:\n  - pattern: 'src/views/**'\n    checks: {checks}\n    reason: legacy\n"
    payload = _ask(tmp_path / "p", {".headrace/rules.yaml": rules}, "src/views/a.py")
    assert payload["is_forbidden"] is True and "risk_level" not in payload, payload


def test_a_partial_exemption_from_dependency_states_no_verdict_on_a_forbidden_package(tmp_path):
    rules = LAYERS + "forbidden_packages: [requests]\n" + PARTIAL
    root = tmp_path / "p"
    _ask(root, {".headrace/rules.yaml": rules}, "src/views/a.py")
    payload = CheckDependencyTool().execute(Headrace(str(root)), {"source": "src/views/a.py", "target": "requests"})
    assert payload["is_forbidden"] is False and payload["risk_level"] == "not_checked", payload


def test_the_api_reference_says_is_forbidden_is_false_beside_the_mark():
    from pathlib import Path
    text = Path(__file__).resolve().parents[1].joinpath("docs/API.md").read_text(encoding="utf-8")
    assert ("For a source the checks leave out, or one exempt from the dependency check alone (a partial exemption, "
            "whose mark names that check in the form `check_file` gives, `<check> (file exempt from this check: "
            "<reason>)`, with the summary `\u23ed\ufe0f exempt from the <check> check: <source> (<reason>)`, the check "
            "being `dependency`), the result of `check_dependency` also carries `summary`, `skipped_checks` and "
            "`risk_level` `not_checked` (for a source the checks leave out, as `check_file` gives them), and states no "
            "verdict: `is_forbidden` is false there, the layer names are the glob match's facts.") in text
