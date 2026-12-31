"""The example projects (G-23): one small project per template of `headrace init --template`, kept true by this test.

examples/<template>/project/ is a project the template fits, with the rules files `headrace init --template <template>`
writes for it committed in its .headrace/; examples/<template>/violations/ holds one deliberately wrong file, at the path
it takes in the project, outside the checked project. For each template of RuleUI.TEMPLATES (a template without an
example fails), on a copy of the project:

- `headrace init --template <template>` without the rules files writes exactly the committed rules files;
- `headrace rules check` reports no error and no warning (so every layer the rules file writes matches a file of the
  project), and every layer the template writes is in the rules file;
- `headrace check .` passes;
- the project has source files and a test file, as the rules read them: at least two source files that are no test
  files and are not empty, and at least one test file;
- with the wrong file copied in, `headrace check .` reports the finding EXPECTED names for it, and fails where the finding
  is an error;
- whether that finding comes from the template is held both ways: the ten language standards write the language's
  built-in default styles into the rules file, so their finding is the same with the rules files removed
  (FROM_DEFAULTS); every other template's finding comes from its own rules and is gone without them. ALLOWED names
  what a template lets through that the defaults do not (relaxed's longer functions).

The repository's own check leaves the example projects out: `scope` in .headrace/rules.yaml covers every directory of the
repository's own code and not examples/<template>/ (each example has rules of its own)."""
import json
import shutil
import sys
from pathlib import Path

import pytest
import yaml

from _size_limits import FUNCTION, limit
from headrace import Headrace, cli
from headrace.rule_ui import RuleUI

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
TEMPLATES = [template.name for template in RuleUI.TEMPLATES]

# template -> the wrong file (its path in the project) and the finding the check reports for it: type, severity, message
EXPECTED = {
    "strict": ("ledger/statement.py", "size", "warning",
               "function 'statement_lines' exceeds 30 lines (34 lines)"),
    "relaxed": ("notes/codes.py", "size", "warning", "function 'category_codes' exceeds 100 lines (112 lines)"),
    "python_standard": ("greeting/farewell.py", "naming", "warning",
                        "function name 'sayGoodbye' does not follow the naming convention"),
    "javascript_standard": ("src/discount.js", "naming", "warning",
                            "function name 'apply_discount' does not follow the naming convention"),
    "jvm_standard": ("src/main/java/com/example/shop/Receipt.java", "naming", "warning",
                     "function name 'print_total' does not follow the naming convention"),
    "go_standard": ("discount.go", "naming", "warning",
                    "function name 'apply_discount' does not follow the naming convention"),
    "rust_standard": ("src/discount.rs", "naming", "warning",
                      "function name 'ApplyDiscount' does not follow the naming convention"),
    "php_standard": ("src/Receipt.php", "naming", "warning",
                     "function name 'print_total' does not follow the naming convention"),
    "csharp_standard": ("Shop/Receipt.cs", "naming", "warning",
                        "function name 'printTotal' does not follow the naming convention"),
    "swift_standard": ("Sources/Shop/Receipt.swift", "naming", "warning",
                       "function name 'print_total' does not follow the naming convention"),
    "cpp_standard": ("include/shop/receipt.h", "naming", "warning",
                     "class name 'receipt_printer' does not follow the naming convention"),
    "r_standard": ("R/ranks.R", "naming", "warning", "function name 'scoreRank' does not follow the naming convention"),
    "r_package": ("R/report.R", "dependency", "error",
                  "dependency from the 'core' layer on the 'build' layer is forbidden (source:data-raw/prices.R)"),
    "r_targets": ("R/clean.R", "side_effect", "error",
                  "write.csv() writes into data/, which this project keeps read-only"),
    "r_pipeline": ("R/refresh.R", "dependency", "error",
                   "dependency from the 'functions' layer on the 'steps' layer is forbidden (source:scripts/01_load.R)"),
    "django": ("shop/managers.py", "dependency", "error",
               "dependency from the 'models' layer on the 'views' layer is forbidden (from shop.views import "
               "product_list)"),
    "fastapi": ("app/models/report.py", "dependency", "error",
                "dependency from the 'models' layer on the 'api' layer is forbidden (from app.api.todos import "
                "read_todos)"),
    "laravel": ("app/Models/Invoice.php", "dependency", "error",
                "dependency from the 'models' layer on the 'http' layer is forbidden "
                "(App\\Http\\Controllers\\BookingController)"),
    "clean_architecture": ("src/domain/invoice.ts", "dependency", "error",
                           "dependency from the 'domain' layer on the 'infrastructure' layer is forbidden "
                           "(../infrastructure/memoryOrderRepository.js)"),
    "go_layout": ("internal/catalog/export.go", "dependency", "error",
                  "dependency from the 'internal' layer on the 'cmd' layer is forbidden "
                  "(example.com/bookshelf/cmd/bookshelf)"),
}

# The templates whose wrong file is flagged by the language's built-in defaults, with or without a rules file: the ten
# language standards, which write those defaults into the rules file (where a project can change them) and, in a project
# of several language families, write the family's rules into its own file
FROM_DEFAULTS = {"python_standard", "javascript_standard", "jvm_standard", "go_standard", "rust_standard",
                 "php_standard", "csharp_standard", "swift_standard", "cpp_standard", "r_standard"}
# template -> a file of the project that the template lets through and the built-in defaults do not, and the finding
# the defaults give it
ALLOWED = {"relaxed": ("notes/categories.py", "size", "warning",  # Python's built-in limit (design A)
                       f"function 'category_numbers' exceeds {limit('python', FUNCTION)} lines (85 lines)")}


def _run(monkeypatch, capsys, root: Path, *argv: str):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    capsys.readouterr()
    code = cli.main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


# What the interpreter and a check leave in a tree are no part of an example: __pycache__ (the suite may run with
# bytecode writing on, and a test imports examples/example_usage.py) and the .headrace/cache of a check run in place
CACHE = "__pycache__"


def _left_behind(directory: str, names) -> set:
    return {name for name in names if name == CACHE or (name == "cache" and Path(directory).name == ".headrace")}


def _files(directory: Path) -> list:
    """The files below directory, as paths relative to it, without what _left_behind names"""
    found = (p.relative_to(directory) for p in directory.rglob("*") if p.is_file())
    return sorted(rel.as_posix() for rel in found if CACHE not in rel.parts and ".headrace/cache/" not in rel.as_posix())


def _copy(name: str, tmp_path: Path) -> Path:
    root = tmp_path / name
    shutil.copytree(EXAMPLES / name / "project", root, ignore=_left_behind)
    return root


def _rules_files(root: Path) -> dict:
    return {path.name: path.read_bytes() for path in sorted((root / ".headrace").iterdir()) if path.is_file()}


def test_every_template_has_one_example_and_every_example_a_template():
    """examples/ci holds the CI job examples (tests/test_examples_ci.py), no template's"""
    examples = sorted(path.name for path in EXAMPLES.iterdir()
                      if path.is_dir() and not path.name.startswith(".") and path.name not in (CACHE, "ci"))
    assert examples == sorted(TEMPLATES)
    assert sorted(EXPECTED) == sorted(TEMPLATES)
    for name in TEMPLATES:
        assert sorted(path.name for path in (EXAMPLES / name).iterdir() if path.name != CACHE) == [
            "project", "violations"], name


@pytest.mark.parametrize("name", TEMPLATES)
def test_init_writes_the_committed_rules_files(name, tmp_path, monkeypatch, capsys):
    committed = _rules_files(EXAMPLES / name / "project")
    assert "rules.yaml" in committed and "enforcement.json" in committed
    root = _copy(name, tmp_path)
    shutil.rmtree(root / ".headrace")
    code, out, err = _run(monkeypatch, capsys, root, "init", "--template", name, ".")
    assert code == 0, err
    assert _rules_files(root) == committed, "write them with: python3 scripts/write_example_rules.py"


@pytest.mark.parametrize("name", TEMPLATES)
def test_the_rules_check_reports_no_error_and_no_warning(name, tmp_path, monkeypatch, capsys):
    root = _copy(name, tmp_path)
    code, out, err = _run(monkeypatch, capsys, root, "rules", "check", "--format", "json")
    assert code == 0, err
    entries = json.loads(out)
    assert [entry for entry in entries if entry["level"] != "info"] == []
    assert {"level": "info", "message": "rules file: .headrace/rules.yaml", "file": None} in entries


@pytest.mark.parametrize("name", TEMPLATES)
def test_every_layer_of_the_template_is_in_the_rules_file(name):
    """init leaves out a layer of the template that matches no file of the project: none is left out here, so the
    example has a file in each layer the template writes (the presets and the language standards write no layers)"""
    template = next(item for item in RuleUI.TEMPLATES if item.name == name)
    rules = yaml.safe_load((EXAMPLES / name / "project" / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    layers = [layer["name"] for layer in template.config.get("layers", [])]
    assert layers == [] or [layer["name"] for layer in rules["layers"]] == layers


@pytest.mark.parametrize("name", TEMPLATES)
def test_the_example_passes_its_check(name, tmp_path, monkeypatch, capsys):
    root = _copy(name, tmp_path)
    code, out, err = _run(monkeypatch, capsys, root, "check", ".", "--format", "json")
    result = json.loads(out)
    assert code == 0 and result["go_ahead"], [v for v in result["violations"] if v["severity"] != "info"]
    assert [v for v in result["violations"] if v["severity"] != "info"] == []


@pytest.mark.parametrize("name", TEMPLATES)
def test_the_wrong_file_is_rejected_with_the_expected_finding(name, tmp_path, monkeypatch, capsys):
    path, kind, severity, message = EXPECTED[name]
    assert (EXAMPLES / name / "violations" / path).is_file()
    assert _files(EXAMPLES / name / "violations") == [path]
    root = _copy(name, tmp_path)
    assert not (root / path).exists()
    shutil.copytree(EXAMPLES / name / "violations", root, dirs_exist_ok=True, ignore=_left_behind)
    code, out, err = _run(monkeypatch, capsys, root, "check", ".", "--format", "json")
    found = [v for v in json.loads(out)["violations"] if v["file"] == path and v["severity"] != "info"]
    assert {"type": kind, "severity": severity, "message": message} in [
        {key: v[key] for key in ("type", "severity", "message")} for v in found], found
    assert code == (1 if severity == "error" else 0), out


def test_the_repository_check_leaves_the_example_projects_out():
    guard = Headrace(str(ROOT))
    example_files = sorted(p.relative_to(ROOT).as_posix() for name in TEMPLATES
                           for p in (EXAMPLES / name).rglob("*") if p.is_file())
    assert example_files and [rel for rel in example_files if guard.in_scope(rel)] == []
    for rel in ("examples/example_usage.py", "src/headrace/guard.py", "tests/test_examples.py"):
        assert guard.in_scope(rel), rel


def test_the_wheel_ships_no_example_and_the_source_distribution_every_example():
    """The wheel holds the packages found under src/ and nothing else but the type marker headrace/py.typed (G-18, the
    one package data); the source distribution adds what MANIFEST.in names, examples/ among it (without the caches a
    check leaves there), so that this test and tests/test_example_usage.py run in an unpacked source distribution as
    in a checkout. Where examples/ is missing, the tests of this module fail: the examples belong to every source tree
    that holds the tests"""
    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.10
        import tomli as tomllib
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["tool"]["setuptools"]["packages"]["find"] == {"where": ["src"]}
    assert project["tool"]["setuptools"].get("package-data") == {"headrace": ["py.typed"]}
    assert "data-files" not in project["tool"]["setuptools"]
    manifest = (ROOT / "MANIFEST.in").read_text(encoding="utf-8").splitlines()
    assert "graft examples" in manifest and "prune examples/*/project/.headrace/cache" in manifest


def _findings(monkeypatch, capsys, root: Path, path: str) -> list:
    code, out, err = _run(monkeypatch, capsys, root, "check", ".", "--format", "json")
    return [{key: v[key] for key in ("type", "severity", "message")} for v in json.loads(out)["violations"]
            if v["file"] == path]


def test_the_templates_whose_finding_comes_from_the_defaults_are_the_language_standards():
    assert FROM_DEFAULTS == {item.name for item in RuleUI.TEMPLATES if item.category == "language"}


@pytest.mark.parametrize("name", TEMPLATES)
def test_whether_the_finding_depends_on_the_template(name, tmp_path, monkeypatch, capsys):
    path, kind, severity, message = EXPECTED[name]
    root = _copy(name, tmp_path)
    shutil.rmtree(root / ".headrace")
    shutil.copytree(EXAMPLES / name / "violations", root, dirs_exist_ok=True, ignore=_left_behind)
    found = {"type": kind, "severity": severity, "message": message} in _findings(monkeypatch, capsys, root, path)
    assert found == (name in FROM_DEFAULTS)


@pytest.mark.parametrize("name", sorted(ALLOWED))
def test_what_the_template_allows_the_defaults_flag(name, tmp_path, monkeypatch, capsys):
    path, kind, severity, message = ALLOWED[name]
    finding = {"type": kind, "severity": severity, "message": message}
    root = _copy(name, tmp_path)
    assert finding not in _findings(monkeypatch, capsys, root, path)
    shutil.rmtree(root / ".headrace")
    assert finding in _findings(monkeypatch, capsys, root, path)


@pytest.mark.parametrize("name", TEMPLATES)
def test_the_example_has_source_files_and_a_test_file(name, tmp_path):
    """Source and test files as the rules read them: no example sets test_presence.patterns, so the test files are
    those of the built-in rule (is_test_path), and the source files the scan collects"""
    from headrace.checkers.base import is_test_path
    root = _copy(name, tmp_path)
    rules = yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    assert "patterns" not in (rules.get("test_presence") or {})
    paths = [entry["path"] if isinstance(entry, dict) else entry for entry in Headrace(str(root)).scan_project()["files"]]
    tests = [rel for rel in paths if is_test_path(rel)]
    sources = [rel for rel in paths if not is_test_path(rel) and (root / rel).read_text(encoding="utf-8").strip()]
    assert len(sources) >= 2 and len(tests) >= 1, (sources, tests)
