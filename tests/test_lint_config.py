"""The linter and the type checker of the repository (G-18): ruff is required, mypy is reported, and the package
ships its type information.

pyproject.toml configures ruff with the rule set docs/TESTING.md names ("Lint and type check"), with no file exempted
from a rule as a whole (each ignore is a noqa on its line, so a test defined twice is a finding in every file), and mypy at the strictness the code passes today, its count of errors
recorded in that section with the command that gives it; src/headrace/py.typed is named in the package data, so the
wheel carries it (tests/test_packaging.py builds the wheel and looks); scripts/test-matrix.sh --lint runs both tools
at the versions the section names (tests/test_matrix_lint.py), and docs/CONTRIBUTING.md's workflow names both."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover - 3.10 uses tomli
    tomllib = pytest.importorskip("tomli")

ROOT = Path(__file__).resolve().parent.parent
RULES = ["E4", "E7", "E9", "F"]
LINE_LENGTH = 120


def _pyproject() -> dict:
    with open(ROOT / "pyproject.toml", "rb") as f:
        return tomllib.load(f)


def _section() -> str:
    text = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
    start = text.index("## Lint and type check")
    end = text.find("\n## ", start + 1)
    return text[start:end if end != -1 else len(text)]


def test_ruff_has_the_rule_set_the_document_names():
    ruff = _pyproject()["tool"]["ruff"]
    assert ruff["target-version"] == "py310"
    assert ruff["line-length"] == LINE_LENGTH
    assert ruff["lint"]["select"] == RULES
    section = _section()
    for rule in RULES:
        assert f"`{rule}`" in section, f"docs/TESTING.md does not name the rule family {rule}"
    assert f"{LINE_LENGTH} characters" in section
    assert "`ruff check src tests scripts`" in section


def test_no_file_is_exempted_from_a_rule_as_a_whole():
    lint = _pyproject()["tool"]["ruff"]["lint"]
    assert "per-file-ignores" not in lint and "ignore" not in lint and "extend-per-file-ignores" not in lint
    assert "`# noqa: F811  (the fixture)`" in _section()


def _ruff():
    """The ruff command of this environment: its module, or a ruff on PATH (the scratch or lint environment); None
    when neither is there"""
    found = subprocess.run([sys.executable, "-m", "ruff", "--version"], capture_output=True, text=True)
    if found.returncode == 0:
        return [sys.executable, "-m", "ruff"]
    on_path = shutil.which("ruff")
    return [on_path] if on_path else None


SHADOWED = """from _fixtures import project  # noqa: F401  (the fixture)


def test_one(project):  # noqa: F811  (the fixture)
    assert project


def test_one():
    assert True
"""


def test_a_test_defined_twice_is_a_finding_under_the_configuration(tmp_path):
    """A test file that imports a fixture by name still has F811 for a test defined twice (the second definition
    hides the first, which then never runs). With ruff in the environment, it runs on a sample under the repository's
    configuration; without it, the configuration is read: F811 is selected through F and nothing ignores it"""
    ruff = _ruff()
    lint = _pyproject()["tool"]["ruff"]["lint"]
    assert "F" in lint["select"] and not any("F811" in rules for rules in lint.get("per-file-ignores", {}).values())
    if ruff is None:
        return
    sample = tmp_path / "test_sample.py"
    sample.write_text(SHADOWED, encoding="utf-8")
    done = subprocess.run([*ruff, "check", "--no-cache", "--config", str(ROOT / "pyproject.toml"),
                           "--output-format", "concise", str(sample)], capture_output=True, text=True)
    assert done.returncode == 1, done.stdout + done.stderr
    findings = [line for line in done.stdout.splitlines() if ": F" in line or ": E" in line]
    assert len(findings) == 1 and "F811" in findings[0] and "test_one" in findings[0], done.stdout


def test_mypy_runs_at_python_3_10_on_the_package_and_its_count_is_recorded():
    mypy = _pyproject()["tool"]["mypy"]
    assert mypy["python_version"] == "3.10"
    assert mypy["files"] == ["src/headrace"]
    overrides = {m: o for o in mypy["overrides"] for m in o["module"]}
    assert overrides["tree_sitter"]["ignore_missing_imports"] is True
    assert overrides["tree_sitter_*"]["ignore_missing_imports"] is True
    section = _section()
    assert "`mypy src/headrace`" in section
    assert re.search(r"Found \d+ errors in \d+ files \(checked \d+ source files\)", section)


def test_the_matrix_installs_the_versions_the_document_names():
    script = (ROOT / "scripts" / "test-matrix.sh").read_text(encoding="utf-8")
    pins = re.search(r"^LINT_DEPS=\(([^)]*)\)", script, re.M).group(1)
    for pin in re.findall(r'"([^"]+)"', pins):
        assert f"`{pin}`" in _section(), f"docs/TESTING.md does not name {pin}"


def test_the_package_ships_py_typed():
    assert (ROOT / "src" / "headrace" / "py.typed").is_file()
    data = _pyproject()["tool"]["setuptools"]["package-data"]
    assert "py.typed" in data["headrace"]


def test_the_workflow_names_the_linter_and_the_type_checker():
    workflow = (ROOT / "docs" / "CONTRIBUTING.md").read_text(encoding="utf-8")
    workflow = workflow[workflow.index("## Workflow"):workflow.index("### The repository checks itself")]
    assert "ruff check src tests scripts" in workflow
    assert "mypy src/headrace" in workflow


IMPORT_FOR_ITS_EFFECT = ("a module imported inside a `try` for what importing it does, so that the `except` below "
                         "gives its one line when the module is missing (`import yaml  # noqa: F401  (imported for "
                         "the line below when PyYAML is missing)` in `src/headrace/config.py`)")


def test_the_document_names_the_mark_of_an_import_made_for_its_effect():
    """The one `# noqa` of the package that is neither a re-export nor a fixture (the look at lint-zero, 2026-12-05)"""
    assert " ".join(IMPORT_FOR_ITS_EFFECT.split()) in " ".join(_section().split())
    config = (ROOT / "src" / "headrace" / "config.py").read_text(encoding="utf-8")
    assert "try:\n    import yaml  # noqa: F401  (imported for the line below when PyYAML is missing)\nexcept " in config
