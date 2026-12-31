"""A rules file written with headrace init --template names the template on its first line (end-to-end campaign 1,
P-018): "# Headrace rules file, created by headrace init from the template r_pipeline", the second line keeping the naming
note; without a template the first line stays as it was.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import sys
from pathlib import Path

from headrace import cli
from headrace.cli_init import RULES_YAML_HEADER

import _changelog

FIXTURE_C = {
    "run.R": "source('R/helpers.R')\nsource('scripts/01_clean.R')\n",
    "R/helpers.R": "helper_fn <- function(x) {\n  x\n}\n",
    "scripts/01_clean.R": "clean_data <- function(df) {\n  df\n}\n",
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _init(monkeypatch, capsys, root: Path, *extra):
    monkeypatch.setattr(sys, "argv", ["headrace", "init", *extra, str(root)])
    assert cli.main() == 0
    capsys.readouterr()
    return (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8").splitlines()


def test_a_template_names_itself_on_line_1(tmp_path, monkeypatch, capsys):
    """Fixture C's R3: line 1 names the template, line 2 keeps the naming note. Mutant: line 1 left as the layout
    line"""
    lines = _init(monkeypatch, capsys, _write(tmp_path, FIXTURE_C), "--template", "r_pipeline")
    assert lines[:2] == ["# Headrace rules file, created by headrace init from the template r_pipeline",
                         "# Template: r_pipeline (headrace init --template r_pipeline); naming as inferred from the project"]


def test_every_template_names_itself(tmp_path, monkeypatch, capsys):
    """A template without layers (strict) names itself as well. Mutant: line 1 changed for the R templates only"""
    lines = _init(monkeypatch, capsys, _write(tmp_path, {"pyproject.toml": "", "src/a.py": "A = 1\n"}),
                  "--template", "strict")
    assert lines[0] == "# Headrace rules file, created by headrace init from the template strict"


def test_the_template_header_is_the_layout_header_with_its_first_line_replaced(tmp_path, monkeypatch, capsys):
    """Final check K6: the whole header of a template's rules file is its first line, the naming note, and the rest of
    the layout header; the layout line appears nowhere in it, for the R templates either. Mutant C13:
    `+ RULES_YAML_HEADER.split("\n", 1)[1])` changed to `+ RULES_YAML_HEADER)`"""
    from headrace.cli_init import TEMPLATE_FIRST_LINE
    lines = _init(monkeypatch, capsys, _write(tmp_path / "py", {"pyproject.toml": "", "src/a.py": "A = 1\n"}),
                  "--template", "strict")
    header = (TEMPLATE_FIRST_LINE.format(template="strict") + "\n# Template: strict (headrace init --template strict); "
              "naming as inferred from the project\n" + RULES_YAML_HEADER.split("\n", 1)[1])
    assert "\n".join(lines).startswith(header)
    layout = RULES_YAML_HEADER.split("\n", 1)[0]
    assert layout not in lines
    assert layout not in _init(monkeypatch, capsys, _write(tmp_path / "r", FIXTURE_C), "--template", "r_pipeline")


def test_without_a_template_line_1_stays(tmp_path, monkeypatch, capsys):
    """headrace init without a template writes the header as before (the regression rule). Mutant: the template's
    header written without a template"""
    lines = _init(monkeypatch, capsys, _write(tmp_path / "r", FIXTURE_C))
    assert lines[0] == "# Headrace rules file, created by headrace init from the project's directory layout"
    lines = _init(monkeypatch, capsys, _write(tmp_path / "py", {"pyproject.toml": "", "src/a.py": "A = 1\n"}))
    assert "\n".join(lines).startswith(RULES_YAML_HEADER.rstrip("\n"))


def test_the_documents_describe_both_lines():
    """CONFIG.md section 14, docs/API.md and the CHANGELOG describe line 1 and line 2. Mutant: the first line's
    wording changed in the code alone"""
    from headrace.cli_init import TEMPLATE_FIRST_LINE
    root = Path(__file__).resolve().parents[1]
    config = (root / "CONFIG.md").read_text(encoding="utf-8")
    api = (root / "docs" / "API.md").read_text(encoding="utf-8")
    first = TEMPLATE_FIRST_LINE.format(template="r_package")
    assert first == "# Headrace rules file, created by headrace init from the template r_package"
    assert f"The first line of the rules file's header names the template, `{first}`, and the second keeps the " \
           "naming note, `# Template: r_package (headrace init --template r_package); naming as inferred from the " \
           "project`" in config
    assert "the first line of its header names the template, `# Headrace rules file, created by headrace init from the " \
           "template NAME`, and gains the line `# Template: NAME (headrace init --template NAME); naming as inferred " \
           "from the project`" in api
    unreleased = _changelog.since("internal 0.1.1")
    assert "- A rules file written by `headrace init --template NAME` names the template on its first line" in unreleased
