"""init --template with an R structure template (r_package, r_targets, r_pipeline) leaves out a layer that matches no
file of the project, as the framework layout templates do since follow-up tail T5: the rules file does not hold it,
no forbidden_dependencies entry names it, the per-layer note says "matches no file of this project and was left
out", and the commands that follow do not warn about a pattern that matches nothing; the missing-directory note
("its rules for them apply once they exist") speaks for the r section's structure globs only; when every layer was
left out, the step and the comment of ruling T1 name the template (RT-2; ruling T3 of 2026-11-15)."""
import sys
from pathlib import Path

import pytest
import yaml
from _size_block import without_fallback  # the fallback init says (design D)

F = "f <- function(x) {\n  x + 1\n}\n"
DESCRIPTION = "Package: p\nVersion: 0.1\nTitle: P\nDescription: P.\nLicense: MIT\n"
LOCK = '{"R": {"Version": "4.3.0"}, "Packages": {}}\n'

# Per template and case: the files, the layers written (in order, with their forbidden entries), the per-layer notes
# ("1 file" or "out"), and the missing-directory note's directories (None for no note)
CASES = {
    ("r_package", "none"): ({"DESCRIPTION": DESCRIPTION, "main.R": F}, [],
                            {"core": "out", "tests": "out", "build": "out", "docs": "out"}, "R/"),
    ("r_package", "some"): ({"DESCRIPTION": DESCRIPTION, "R/f.R": F}, [("core", [])],
                            {"core": "1 file", "tests": "out", "build": "out", "docs": "out"}, None),
    ("r_package", "all"): ({"DESCRIPTION": DESCRIPTION, "R/f.R": F, "tests/testthat/test-f.R": "f(1)\n",
                            "data-raw/make.R": "x <- 1\n", "inst/extra.R": "g <- function() 1\n"},
                           [("core", ["tests", "build", "docs"]), ("tests", []), ("build", []), ("docs", [])],
                           {"core": "1 file", "tests": "1 file", "build": "1 file", "docs": "1 file"}, None),
    ("r_targets", "none"): ({"renv.lock": LOCK, "analysis.R": F}, [], {"functions": "out", "pipeline": "out"}, "R/"),
    ("r_targets", "some"): ({"renv.lock": LOCK, "R/f.R": F}, [("functions", [])],
                            {"functions": "1 file", "pipeline": "out"}, None),
    ("r_targets", "all"): ({"renv.lock": LOCK, "R/f.R": F, "_targets.R": "library(targets)\nlist()\n"},
                           [("functions", ["pipeline"]), ("pipeline", [])],
                           {"functions": "1 file", "pipeline": "1 file"}, None),
    ("r_pipeline", "none"): ({"renv.lock": LOCK, "analysis.R": F}, [],
                             {"functions": "out", "steps": "out", "entry": "out"}, "R/, scripts/"),
    ("r_pipeline", "some"): ({"renv.lock": LOCK, "R/f.R": F, "run.R": "source('R/f.R')\n"},
                             [("functions", ["entry"]), ("entry", [])],
                             {"functions": "1 file", "steps": "out", "entry": "1 file"}, "scripts/"),
    ("r_pipeline", "all"): ({"renv.lock": LOCK, "R/f.R": F, "scripts/01-load.R": "y <- f(1)\n",
                             "run.R": "source('R/f.R')\n"},
                            [("functions", ["steps", "entry"]), ("steps", ["entry"]), ("entry", [])],
                            {"functions": "1 file", "steps": "1 file", "entry": "1 file"}, None),
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _run(monkeypatch, capsys, *argv):
    from headrace import cli
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


@pytest.mark.parametrize("template,case", sorted(CASES))
def test_an_r_template_writes_only_the_layers_that_match(tmp_path, monkeypatch, capsys, template, case):
    files, layers, notes, missing = CASES[(template, case)]
    root = _write(tmp_path / f"{template}-{case}", files)
    code, out, _ = _run(monkeypatch, capsys, "init", "--no-enforcement", "--template", template, str(root))
    assert code == 0
    lines = out.splitlines()
    expected = [f"note: layer '{name}' matches {state}" if state != "out"
                else f"note: layer '{name}' matches no file of this project and was left out"
                for name, state in notes.items()]
    if missing is not None:
        expected.insert(0, f"note: the template {template} names directories this project does not have: {missing}; "
                           "its rules for them apply once they exist")
    assert [line for line in without_fallback(lines) if line.startswith("note:")] == expected
    written = yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    assert [(layer["name"], layer.get("forbidden_dependencies") or []) for layer in written["layers"]] == layers
    assert "r" in written  # the r section is written whatever the layers
    if not layers:
        assert (f"  - none of the layers of the template {template} matches a directory of this project: write layers "
                "by hand in .headrace/rules.yaml for the layer check to run, then run headrace rules check") in lines
    # The commands that follow do not warn about a pattern that matches nothing
    monkeypatch.chdir(root)
    _, out, err = _run(monkeypatch, capsys, "check", ".")
    assert "matches none of the scanned files" not in out + err
    _, out, err = _run(monkeypatch, capsys, "rules", "check", ".")
    assert "matches no scanned file" not in out + err


def test_generate_rules_keeps_the_template_s_layers(tmp_path):
    """Only init leaves layers out, as for the framework templates: generate_rules returns the template's rules"""
    from headrace import Headrace
    files = CASES[("r_package", "some")][0]
    rules = Headrace(str(_write(tmp_path, files))).generate_rules(template="r_package")
    assert [layer["name"] for layer in rules["layers"]] == ["core", "tests", "build", "docs"]
