"""init's path proposals, test 3 of the refresh's "Tests to write first" (design-init-proposals-refresh-20261129.md,
section 5): the oracle's eight points of its section 4 over the generated projects, per family, in the environment the
suite runs in (both environments run it). For a project, P is what generate_rules reports, N the rules file init
writes with --no-proposals, W the one it writes with its proposals:

1. rules_problems on W is empty;
2. every scanned file an entry of P matches carries its mark, and every entry matches a scanned file;
3. the first check under W reports no finding in a file a proposed exemption matches, and no size finding above info
   in a file a proposed overrides entry matches; each size finding there ends `; set by overrides '<pattern>'`;
4. every marked file with a finding under N (vendored: any finding; test file: a size finding above info) is matched
   by an entry or counted in not_named;
5. the numbers of P (files, findings) equal the difference between the check under N and the first check;
6. every file no entry matches has equal findings under N and under W;
7. two runs write the same bytes; P empty means W is N;
8. W validates against the schema, holds no YAML anchor, no size.overrides and no test_coverage.

Generated code has no proposal (the designer's answer 4.3 of reply 10), so the generator writes no generated file and
point 3's clause for an exemption is held for vendored code only; point 6's clause for the names proposal is the
second build's. Each description of the generator's parts is run in every family; a part a family has no place for
is left out by the generator."""
import json
import shutil

import pytest
import yaml

from conformance.schema_subset import errors
from headrace import Headrace
from headrace.checkers.path_globs import glob_match
from headrace.config_lint import rules_problems
from headrace.config_proposal_marks import project_marks
from headrace.config_schema import rules_schema
from proposal_projects import FAMILIES, make_project
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)
from test_init_proposals_trial import run

DESCRIPTIONS = {
    "both": ("own_big", "test_dir_big", "test_beside_big", "vendored_big"),
    "tests_in_a_directory": ("own_big", "test_dir_big"),
    "tests_beside_and_in_a_directory": ("test_beside_big", "test_dir_small"),
    "vendored": ("own_big", "vendored_big", "test_dir_small"),
    "marks_without_findings": ("own_big", "test_dir_small", "test_beside_small"),
}
CASES = [(family, name) for family in sorted(FAMILIES) for name in DESCRIPTIONS]
_RANKS = {"error": 3, "warning": 2, "info": 1}


def _findings(monkeypatch, capsys, root) -> dict:
    """path -> the sorted (type, severity, line, message) of the first check of root"""
    _, out = run(monkeypatch, capsys, "check", str(root), "--format", "json")
    found: dict = {}
    for item in json.loads(out)["violations"]:
        found.setdefault(item["file"], []).append((item["type"], item["severity"], item["line"], item["message"]))
    return {path: sorted(items) for path, items in found.items()}


def _size_above_info(items) -> list:
    return [item for item in items if item[0] == "size" and _RANKS.get(item[1], 0) > 1]


class Run:
    """The project of a case written three times (N, W and a second W), init run in each, both first checks"""

    def __init__(self, base, family, name, monkeypatch, capsys):
        roots = [make_project(base / label, family, DESCRIPTIONS[name]) for label in ("n", "w", "w2")]
        self.n, self.w, self.w2 = roots
        self.answer = Headrace(str(self.w)).generate_rules()
        shutil.rmtree(self.w / ".headrace", ignore_errors=True)
        assert run(monkeypatch, capsys, "init", str(self.n), "--no-proposals")[0] == 0
        assert run(monkeypatch, capsys, "init", str(self.w))[0] == 0
        assert run(monkeypatch, capsys, "init", str(self.w2))[0] == 0
        self.under_n = _findings(monkeypatch, capsys, self.n)
        self.under_w = _findings(monkeypatch, capsys, self.w)
        shutil.rmtree(self.n / ".headrace" / "cache", ignore_errors=True)
        self.marks = project_marks(Headrace(str(self.n)))
        self.proposals = {item["proposal"]: item for item in self.answer.get("proposals", [])}

    def text(self, root) -> str:
        return (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")

    def matched(self, proposal) -> list:
        """The scanned files the entries of proposal match (the first matching pattern of each), in order"""
        item = self.proposals.get(proposal)
        found = {}
        for entry in (item or {}).get("entries", []):
            for path in self.marks.files:
                if glob_match(entry["pattern"], path):
                    found.setdefault(path, entry["pattern"])
        return found


@pytest.fixture
def case_run(request, tmp_path, monkeypatch, capsys):
    family, name = request.param
    return Run(tmp_path, family, name, monkeypatch, capsys)


def _points_1_2_8(it) -> None:
    assert rules_problems(str(it.w)) == []
    for proposal, mark in (("test_files_size", it.marks.test), ("vendored_code", it.marks.vendored)):
        for entry in (it.proposals.get(proposal) or {}).get("entries", []):
            found = [path for path in it.marks.files if glob_match(entry["pattern"], path)]
            assert found and set(found) <= mark, (proposal, entry, found)
    text = it.text(it.w)
    assert [event for event in yaml.parse(text) if getattr(event, "anchor", None)] == []
    data = yaml.safe_load(text)
    assert "test_coverage" not in data and "overrides" not in (data.get("size") or {})
    assert errors(rules_schema(), data) == []


def _points_3_5(it) -> None:
    exempt, tests = it.matched("vendored_code"), it.matched("test_files_size")
    for path in exempt:
        assert path not in it.under_w, (path, it.under_w.get(path))
    for path, pattern in tests.items():
        if path in exempt:
            continue
        assert _size_above_info(it.under_w.get(path, [])) == [], path
        for item in it.under_w.get(path, []):
            assert item[0] != "size" or item[3].endswith(f"; set by overrides '{pattern}'"), item
    for proposal, files, count in (
            ("vendored_code", exempt, lambda path: len(it.under_n.get(path, []))),
            ("test_files_size", [path for path in tests if path not in exempt],
             lambda path: len(_size_above_info(it.under_n.get(path, []))))):
        item = it.proposals.get(proposal)
        with_findings = [path for path in files if count(path)]
        expected = (len(with_findings), sum(count(path) for path in with_findings))
        assert ((item["files"], item["findings"]) if item else (0, 0)) == expected, proposal


def _points_4_6_7(it) -> None:
    exempt, tests = it.matched("vendored_code"), it.matched("test_files_size")
    vendored_left = [path for path in sorted(it.marks.vendored) if it.under_n.get(path) and path not in exempt]
    tests_left = [path for path in sorted(it.marks.test - set(exempt))
                  if _size_above_info(it.under_n.get(path, [])) and path not in tests]
    for proposal, left in (("vendored_code", vendored_left), ("test_files_size", tests_left)):
        assert len(left) == (it.proposals.get(proposal) or {}).get("not_named", 0), (proposal, left)
    for path in set(it.under_n) | set(it.under_w):
        if path not in exempt and path not in tests:
            assert it.under_n.get(path) == it.under_w.get(path), path
    assert it.text(it.w) == it.text(it.w2)
    if not it.proposals:
        assert it.text(it.w) == it.text(it.n)


@pytest.mark.parametrize("case_run", CASES, indirect=True, ids=[f"{family}-{name}" for family, name in CASES])
def test_the_oracle_holds_on_the_generated_projects(case_run):
    """Mutants: a proposal without its mark (point 2), an entry that leaves its files' findings (3), a counted number
    that is not the difference (5), a run that differs from the next (7)"""
    _points_1_2_8(case_run)
    _points_3_5(case_run)
    _points_4_6_7(case_run)


def test_the_descriptions_reach_every_proposal_and_none():
    """The generator's descriptions give, in some family, each proposal alone, both, and none (the named cases of
    section 4: each proposal alone and all; marks without findings)"""
    assert {"both", "tests_in_a_directory", "vendored", "marks_without_findings"} <= set(DESCRIPTIONS)
