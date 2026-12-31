"""init's path proposals, test 1 of the refresh's "Tests to write first" (design-init-proposals-refresh-20261129.md,
section 5; section 4, "A project that does not use it sees nothing"): a project with no marked file that has a
finding gets main's rules file and console, byte for byte, in both environments.

The expected outputs are main's (c7b7cc79), recorded by write_unmarked_outputs() into
tests/conformance/init_unmarked_outputs.json before any change of the stream init-paths; each project of the
generator (proposal_projects) has marks without findings (small test files in a test directory and beside the
sources, a small vendored C++ directory) and an own file with a size finding, and one project has no mark at all.
Mutant it kills: a proposal written for a mark without a finding."""
import json
import sys
from pathlib import Path

import pytest

from headrace import cli
from proposal_projects import FAMILIES, make_project
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)

OUTPUTS = Path(__file__).parent / "conformance" / "init_unmarked_outputs.json"
# The parts of each project: marks without findings, and an own file with a size finding; a vendored directory only in
# C++, where the scan's mark takes the vendored files out of the test-file check (a small vendored file of another
# family has a test-file finding: a mark with a finding)
UNMARKED = ("own_big", "test_dir_small", "test_beside_small")
PROJECTS = {family: UNMARKED + (("vendored_small",) if family == "cpp" else ()) for family in FAMILIES}
PROJECTS["go_no_mark"] = ("own_big",)


def init_outputs(root: Path, monkeypatch, capsys) -> dict:
    """The files init writes into .headrace/ (by name) and its console, for the project at root"""
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root)])
    capsys.readouterr()
    code = cli.main()
    out = capsys.readouterr().out
    files = {path.name: path.read_text(encoding="utf-8") for path in sorted((root / ".headrace").iterdir())
             if path.is_file()}
    lines = [line for line in out.splitlines() if str(root) not in line]
    return {"code": code, "files": files, "console": lines}


def _project(base: Path, name: str) -> Path:
    family = name.split("_no_mark")[0]
    return make_project(base / name, family, PROJECTS[name])


def write_unmarked_outputs(base: Path, monkeypatch, capsys) -> None:
    """Record the outputs of every project of PROJECTS (run once, on main's code)"""
    recorded = {name: init_outputs(_project(base, name), monkeypatch, capsys) for name in sorted(PROJECTS)}
    OUTPUTS.write_text(json.dumps(recorded, indent=1, sort_keys=True) + "\n", encoding="utf-8")


@pytest.mark.parametrize("name", sorted(PROJECTS))
def test_a_project_without_a_marked_file_with_a_finding_gets_mains_file_and_console(name, tmp_path, monkeypatch,
                                                                                     capsys):
    expected = json.loads(OUTPUTS.read_text(encoding="utf-8"))[name]
    assert init_outputs(_project(tmp_path, name), monkeypatch, capsys) == expected
