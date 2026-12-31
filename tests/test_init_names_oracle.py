"""The oracle's eight points over generated Python, JS/TS and PHP projects with the test-file names proposal beside the
first build's path proposals (stream init-names, test 9 of the brief; design-init-proposals-refresh-20261129.md,
section 4, point 6's clause for the names proposal), in the environment the suite runs in (both environments run it).
Point 5 adds up across the proposals: the path proposals' numbers as the first build's oracle holds them, and the
names proposal's count equals the test-file findings the first check loses outside the exempt files. Each test names
the mutant it kills."""
import shutil

import pytest
import yaml

from headrace import Headrace
from headrace.config_proposal_marks import project_marks
from proposal_projects import BIG, FAMILIES, make_names_project, write
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)
from test_init_proposals_oracle import Run, _findings, _points_1_2_8, _points_3_5
from test_init_proposals_trial import run

SHAPES = {"names alone": ("gain", "gain_2", "finding"),
          "names and path proposals": ("gain", "finding", "vendored_gain"),
          "nothing to propose": ("finding",)}
CASES = [(family, name) for family in ("js", "php", "python") for name in SHAPES]


class NamesRun(Run):
    """Run over a names shape, with a test file over the limits and a vendored file for the path proposals"""

    def __init__(self, base, family, name, monkeypatch, capsys):  # not super().__init__: it writes another project
        roots = []
        for label in ("n", "w", "w2"):
            root = make_names_project(base / label, family, SHAPES[name])
            if name == "names and path proposals":
                layout = FAMILIES[family]
                write(root, layout.paths["test_dir"], layout.write(BIG))
                write(root, layout.paths["vendored"], layout.write(BIG))
            roots.append(root)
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


def _test_findings(items) -> int:
    return sum(1 for item in items if item[0] == "test_presence")


def _others(items) -> list:
    return [item for item in items if item[0] != "test_presence"]


@pytest.fixture
def names_run(request, tmp_path, monkeypatch, capsys):
    family, name = request.param
    return NamesRun(tmp_path, family, name, monkeypatch, capsys)


@pytest.mark.parametrize("names_run", CASES, indirect=True, ids=[f"{family}-{name}" for family, name in CASES])
def test_the_oracle_holds_with_the_names_proposal(names_run):
    """Mutants: the count said not the findings the first check loses (point 5; a vendored file's gain counted, the
    names measured without the path proposals in place, N3); a finding other than a test-file finding changed outside
    the path entries (point 6); the key out of the table's order (L11); a second run that differs (point 7)"""
    it = names_run
    _points_1_2_8(it)
    _points_3_5(it)
    exempt, tests = it.matched("vendored_code"), it.matched("test_files_size")
    lost = sum(_test_findings(it.under_n.get(path, [])) - _test_findings(it.under_w.get(path, []))
               for path in set(it.under_n) | set(it.under_w) if path not in exempt)
    item = it.proposals.get("test_file_names")
    assert ((item["files"], item["findings"]) if item else (0, 0)) == (lost, lost)
    for path in set(it.under_n) | set(it.under_w):
        if path in exempt or path in tests:
            continue
        assert _others(it.under_n.get(path, [])) == _others(it.under_w.get(path, [])), path
        assert _test_findings(it.under_w.get(path, [])) <= _test_findings(it.under_n.get(path, [])), path
    data = yaml.safe_load(it.text(it.w))
    if item is not None and "exemptions" in data:  # the keys in the table's order (L11)
        keys = list(data)  # size only where something writes it (design A: no built-in size is written)
        present = [key for key in ("size", "test_presence", "exemptions") if key in keys]
        assert [keys.index(key) for key in present] == sorted(keys.index(key) for key in present), keys
    assert it.text(it.w) == it.text(it.w2)
    if not it.proposals:
        assert it.text(it.w) == it.text(it.n)


def test_the_shapes_reach_the_names_proposal_and_none(tmp_path, monkeypatch, capsys):
    """The shapes give the names proposal alone, beside both path proposals, and nothing (the named cases)"""
    seen = {}
    for name in SHAPES:
        it = NamesRun(tmp_path / name.replace(" ", "_"), "python", name, monkeypatch, capsys)
        seen[name] = sorted(it.proposals)
    assert seen == {"names alone": ["test_file_names"],
                    "names and path proposals": ["test_file_names", "test_files_size", "vendored_code"],
                    "nothing to propose": []}
