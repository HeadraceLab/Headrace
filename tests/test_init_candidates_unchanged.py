"""What the candidates of a template leave unchanged (stream init-candidates; the brief's tests 3 and 4, extending test 1
of the first build, tests/test_init_proposals_unmarked.py): on the Django and Laravel shapes, whose files the candidates
of django and laravel would cover, plain init, init with a template without candidates (fastapi, clean_architecture,
go_layout, strict, python_standard; on the Laravel shape strict and clean_architecture), and init --template django or
laravel with --no-proposals write main's files and print main's console, byte for byte, in both environments.

The expected outputs are main's (2281bc47), recorded by write_unchanged_outputs() into
tests/conformance/init_candidates_unchanged_outputs.json with the code of main. Mutant it kills: the candidates of
django or laravel read for another template, for no template, or with --no-proposals."""
import json
from pathlib import Path

import pytest

from proposal_projects import make_framework_project
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)
from test_init_proposals_trial import run

OUTPUTS = Path(__file__).parent / "conformance" / "init_candidates_unchanged_outputs.json"
SHAPES = {"django": ("manage", "migration", "own_finding", "vendored"), "laravel": ("seeder", "provider", "own_finding")}
RUNS = {
    "django": [(), ("--template", "fastapi"), ("--template", "clean_architecture"), ("--template", "go_layout"),
               ("--template", "strict"), ("--template", "python_standard"),
               ("--template", "django", "--no-proposals")],
    "laravel": [(), ("--template", "strict"), ("--template", "clean_architecture"),
                ("--template", "laravel", "--no-proposals")],
}
CASES = [(shape, flags) for shape in sorted(RUNS) for flags in RUNS[shape]]


def _name(shape, flags) -> str:
    return " ".join((shape,) + flags) if flags else f"{shape} plain"


def init_outputs(root: Path, flags, monkeypatch, capsys) -> dict:
    """The files init writes into .headrace/ (by name) and its console, for the project at root"""
    code, out = run(monkeypatch, capsys, "init", *flags, str(root))
    files = {path.name: path.read_text(encoding="utf-8") for path in sorted((root / ".headrace").iterdir())
             if path.is_file()}
    return {"code": code, "files": files, "console": [line for line in out.splitlines() if str(root) not in line]}


def write_unchanged_outputs(base: Path, monkeypatch, capsys) -> None:
    """Record the outputs of every case (run once, on main's code)"""
    recorded = {}
    for index, (shape, flags) in enumerate(CASES):
        root = make_framework_project(base / str(index), shape, SHAPES[shape])
        recorded[_name(shape, flags)] = init_outputs(root, flags, monkeypatch, capsys)
    OUTPUTS.write_text(json.dumps(recorded, indent=1, sort_keys=True) + "\n", encoding="utf-8")


@pytest.mark.parametrize("shape, flags", CASES, ids=[_name(shape, flags) for shape, flags in CASES])
def test_without_candidates_init_writes_and_prints_what_main_does(shape, flags, tmp_path, monkeypatch, capsys):
    expected = json.loads(OUTPUTS.read_text(encoding="utf-8"))[_name(shape, flags)]
    root = make_framework_project(tmp_path / "p", shape, SHAPES[shape])
    assert init_outputs(root, flags, monkeypatch, capsys) == expected
