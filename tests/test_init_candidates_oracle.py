"""The oracle's eight points for the candidates of a template (stream init-candidates; the brief's test 8; the refresh of
the design of init's proposals, section 4) over generated Django and Laravel shapes (proposal_projects.FRAMEWORK_SHAPES),
in the environment the suite runs in (both environments run it). P is what generate_rules(template=...) reports, N the
rules file init --template writes with --no-proposals, W the one it writes with its proposals:

1. rules_problems is empty for N and W, and rules check on W prints nothing but its usual info lines;
2. every entry of the candidates is a candidate of the template, verbatim, and matches a scanned file;
3. the first check under W reports no finding of the entry's checks in a matched file;
4. not_named is 0 and every finding of the candidates' checks in a matched file that no vendored entry takes is gone;
5. the numbers of P (files, findings) equal the difference between the check under N and the first check;
6. every other finding of a matched file, and every finding of an unmatched file, is equal under N and under W (but
   the vendored proposal's files, which its own oracle holds);
7. two runs write the same bytes; P without candidates means the exemptions of W are the vendored entries alone;
8. W validates against the schema and holds no YAML anchor.

Each test names the mutant it kills."""
import re
import json
import shutil

import pytest
import yaml

from _size_block import without_rules_check_fallback  # the fallback sentence of rules check (design D)
from conformance.schema_subset import errors
from headrace import Headrace
from headrace.checkers.path_globs import glob_match
from headrace.config_lint import rules_problems
from headrace.config_schema import rules_schema
from headrace.rule_ui import RuleUI
from proposal_projects import make_framework_project
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)
from test_init_proposals_trial import run
from test_init_candidates_said import FAMILY_INFO
from test_init_proposals_written_file import OFF, USUAL_INFO

# A template writes the places its framework uses, which a project may not have: rules check says such a glob in an
# info line (the lead's ruling of 03:10), which is no problem of the written file
NAMES_NOTHING_INFO = re.compile(r"info: \S+ '.*' names nothing in the project: ")
# The off line of methods per class rules check gives for a language of the seven the project reads (the designer's
# 11f, mcp-15-width; init writes no max_class_methods), pinned per template: laravel's project is PHP
OFF_LINES = {"laravel": [OFF.format("PHP")]}

DESCRIPTIONS = {
    "django": {"all": ("manage", "migration", "migration_big", "own_finding"),
               "vendored": ("manage", "migration", "vendored"),
               "vendored_candidate": ("manage", "vendored", "vendored_migration"),
               "without_findings": ("migration_package", "own_finding")},
    "laravel": {"all": ("seeder", "seeder_big", "provider", "own_finding"),
                "vendored": ("seeder", "provider", "vendored"),
                "vendored_candidate": ("provider", "vendored_provider"), "without_findings": ("own_finding",)},
}
TAKEN = ("test_presence",)
CASES = [(template, name) for template in sorted(DESCRIPTIONS) for name in DESCRIPTIONS[template]]


def _findings(monkeypatch, capsys, root) -> dict:
    """path -> the sorted (type, severity, line, message) of the first check of root"""
    _, out = run(monkeypatch, capsys, "check", str(root), "--format", "json")
    found: dict = {}
    for item in json.loads(out)["violations"]:
        found.setdefault(item["file"], []).append((item["type"], item["severity"], item["line"], item["message"]))
    return {path: sorted(items) for path, items in found.items()}


class Run:
    """The shape of a case written three times (N, W and a second W), init --template run in each, both first checks"""

    def __init__(self, base, template, name, monkeypatch, capsys):
        parts = DESCRIPTIONS[template][name]
        self.n, self.w, self.w2 = [make_framework_project(base / label, template, parts) for label in ("n", "w", "w2")]
        self.template, self.name = template, name
        self.answer = Headrace(str(self.w)).generate_rules(template=template)
        shutil.rmtree(self.w / ".headrace", ignore_errors=True)
        for root, flags in ((self.n, ("--no-proposals",)), (self.w, ()), (self.w2, ())):
            assert run(monkeypatch, capsys, "init", "--template", template, str(root), *flags)[0] == 0
        self.problems = [rules_problems(str(root)) for root in (self.n, self.w)]
        code, out = run(monkeypatch, capsys, "rules", "check", str(self.w))
        self.off = [line for line in out.splitlines() if line.startswith(OFF.split("{}")[0])]
        self.lint = code, [line for line in without_rules_check_fallback(out.splitlines()) if not (line.startswith(USUAL_INFO) or NAMES_NOTHING_INFO.match(line)
                                                                     or FAMILY_INFO.match(line) or line in self.off)]
        self.under_n = _findings(monkeypatch, capsys, self.n)
        self.under_w = _findings(monkeypatch, capsys, self.w)
        self.files = sorted(entry["path"] for entry in Headrace(str(self.n)).project_map["files"])
        self.proposals = {item["proposal"]: item for item in self.answer.get("proposals", [])}
        self.candidates = (self.proposals.get("template_candidates") or {}).get("entries", [])

    def text(self, root) -> str:
        return (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")

    def matched(self, entries) -> dict:
        """path -> the checks the first of entries that matches it names"""
        found = {}
        for entry in entries:
            for path in self.files:
                if glob_match(entry["pattern"], path):
                    found.setdefault(path, entry.get("checks"))
        return found

    def vendored(self) -> set:
        return set(self.matched((self.proposals.get("vendored_code") or {}).get("entries", [])))


@pytest.fixture
def case_run(request, tmp_path, monkeypatch, capsys):
    template, name = request.param
    return Run(tmp_path, template, name, monkeypatch, capsys)


def _points_1_2_8(it) -> None:
    # every description but the one without findings reaches the candidates
    assert bool(it.candidates) == (it.name != "without_findings")
    assert it.problems == [[], []]
    assert it.lint == (0, []) and it.off == OFF_LINES.get(it.template, [])
    template = next(item for item in RuleUI.TEMPLATES if item.name == it.template)
    held = [candidate.entry() for candidate in template.candidates]
    for entry in it.candidates:
        assert entry in held, entry
        assert [path for path in it.files if glob_match(entry["pattern"], path)], entry
    text = it.text(it.w)
    assert [event for event in yaml.parse(text) if getattr(event, "anchor", None)] == []
    assert errors(rules_schema(), yaml.safe_load(text)) == []


def _taken(item, checks) -> bool:
    return item[0] in checks


def _points_3_4_5(it) -> None:
    matched, vendored = it.matched(it.candidates), it.vendored()
    for path, checks in matched.items():
        assert not [item for item in it.under_w.get(path, []) if _taken(item, checks)], path
    gone = {path: [item for item in it.under_n.get(path, []) if _taken(item, checks)]
            for path, checks in matched.items() if path not in vendored}
    gone = {path: items for path, items in gone.items() if items}
    item = it.proposals.get("template_candidates")
    assert ((item["files"], item["findings"], item["not_named"]) if item else (0, 0, 0)) == (
        len(gone), sum(len(items) for items in gone.values()), 0)


def _points_6_7(it) -> None:
    matched, vendored = it.matched(it.candidates), it.vendored()
    for path in set(it.under_n) | set(it.under_w):
        if path in vendored:
            continue
        # the one check a candidate may take (the brief's stop: never a finding of another check), not the entry's word
        checks = TAKEN if path in matched else ()
        kept = [item for item in it.under_n.get(path, []) if not _taken(item, checks)]
        assert kept == it.under_w.get(path, []), path
    assert it.text(it.w) == it.text(it.w2)
    if not it.candidates:
        data = yaml.safe_load(it.text(it.w))
        assert data.get("exemptions") == (it.proposals.get("vendored_code") or {}).get("entries")


@pytest.mark.parametrize("case_run", CASES, indirect=True, ids=[f"{template}-{name}" for template, name in CASES])
def test_the_oracle_holds_for_the_candidates(case_run):
    """Mutants: a candidate written through the cover rule (point 2), a count that is not the difference (5), an entry
    that takes a finding of another check (6: the shapes' migration_big and seeder_big carry a size finding)"""
    _points_1_2_8(case_run)
    _points_3_4_5(case_run)
    _points_6_7(case_run)


def test_the_descriptions_reach_each_case():
    """The shapes give the candidates alone, beside vendored code, over a vendored file, and no candidate"""
    assert all(set(names) == {"all", "vendored", "vendored_candidate", "without_findings"}
               for names in DESCRIPTIONS.values())
    # a candidate's file with a finding of another kind, so that point 6 holds something for matched files
    assert "migration_big" in DESCRIPTIONS["django"]["all"] and "seeder_big" in DESCRIPTIONS["laravel"]["all"]
