"""The schema files per format version (the designer's consolidated reply of 2026-11-24, Q7 b and d): one schema of
the rules file per format version, rules.schema.v1.json, and the family files' beside it, named after the file they
describe; the copies under schemas/ carry those names. init --schema, opt-in, writes the copies into .headrace/ with the
editor's comment, the path relative to the file, as the first line of each rules file it writes; plain init writes
none, and no init writes a version key while there is one format. rules check gives an info when a project's copy
differs from the schema of the running Headrace."""
import sys
from pathlib import Path

import pytest
import yaml

from headrace import cli, cli_init
from headrace.config_keys import FAMILIES

ROOT = Path(__file__).resolve().parent.parent
PYTHON = {"pyproject.toml": "[project]\nname = 'shop'\n", "app/main.py": "def run_app():\n    return 1\n"}
CPP_FUNCTIONS = "".join(f"int add_{n}(int a) {{ return a + {i}; }}\n"
                        for i, n in enumerate(("one", "two", "three", "four", "five", "six")))
# A C++ part whose inferred naming differs from the family's defaults, so init writes .headrace/rules.cpp.yaml (as
# tests/test_cli_init_families.py)
CPP = {"native/CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\n",
       "native/lib.cpp": "namespace my_lib {\n" + CPP_FUNCTIONS + "}\n"}
COMMENT = "# yaml-language-server: $schema={}"


@pytest.fixture(autouse=True)
def controlled_path(tmp_path_factory, monkeypatch):
    """init's last lines do not depend on the host (as tests/test_cli_init.py)"""
    monkeypatch.setenv("PATH", str(tmp_path_factory.mktemp("controlled-path")))
    monkeypatch.setattr(cli_init, "_recorded_command", lambda name, windows: None)
    monkeypatch.setattr(cli_init, "_scripts_directory", lambda user: None)


def _write(root: Path, *parts: dict) -> Path:
    for files in parts:
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
    return root


def _main(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    capsys.readouterr()
    code = cli.main()
    return code, capsys.readouterr().out


# ---------- the names (b) ----------

def test_the_names_are_those_of_the_files_with_the_format_version():
    from headrace.config_schema import copies, copy_name
    assert copy_name("rules") == "rules.schema.v1.json"
    assert copy_name("family", "go") == "rules.go.schema.v1.json"
    assert [name for name, _, _ in copies()] == (
        ["rules.schema.v1.json"] + [f"rules.{family}.schema.v1.json" for family in FAMILIES]
        + ["enforcement.schema.v1.json"])


def test_the_committed_copies_carry_the_versioned_names():
    names = sorted(path.name for path in (ROOT / "schemas").iterdir())
    assert "rules.schema.v1.json" in names and "rules.cpp.schema.v1.json" in names
    assert not [name for name in names if name.startswith("headrace-rules")]


def test_the_rules_file_schema_holds_version_and_a_family_file_schema_does_not():
    from conformance.schema_subset import errors
    from headrace.config_schema import family_schema, rules_schema
    assert rules_schema()["properties"]["version"]["type"] == "integer"
    assert rules_schema()["properties"]["version"]["default"] == 1
    for value, valid in ((1, True), (2, True), (0, False), ("1", False), (1.5, False), (True, False)):
        assert (errors(rules_schema(), {"version": value}) == []) is valid, value
    assert errors(family_schema("go"), {"version": 1}) != []
    assert errors(rules_schema(), {"languages": {"go": {"version": 1}}}) != []


# ---------- init (d) ----------

def _rules_files(root: Path):
    return sorted((root / ".headrace").glob("rules*.yaml"))


def test_plain_init_writes_no_schema_no_comment_and_no_version(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path, PYTHON, CPP)
    code, out = _main(monkeypatch, capsys, "init", str(root))
    assert code == 0 and "schema" not in out
    assert not list((root / ".headrace").glob("*schema*"))
    assert len(_rules_files(root)) == 2  # the shared file and the family file of cpp
    for path in _rules_files(root):
        text = path.read_text(encoding="utf-8")
        assert "yaml-language-server" not in text
        assert "version" not in (yaml.safe_load(text) or {})


def test_init_schema_writes_the_copies_and_the_first_lines(tmp_path, monkeypatch, capsys):
    from headrace.config_schema import schema_text
    root = _write(tmp_path, PYTHON, CPP)
    code, out = _main(monkeypatch, capsys, "init", str(root), "--schema")
    assert code == 0
    headrace = root / ".headrace"
    assert (headrace / "rules.schema.v1.json").read_text(encoding="utf-8") == schema_text("rules")
    assert (headrace / "rules.cpp.schema.v1.json").read_text(encoding="utf-8") == schema_text("family", "cpp")
    assert sorted(path.name for path in headrace.glob("*schema*")) == ["rules.cpp.schema.v1.json", "rules.schema.v1.json"]
    shared = (headrace / "rules.yaml").read_text(encoding="utf-8")
    family = (headrace / "rules.cpp.yaml").read_text(encoding="utf-8")
    assert shared.splitlines()[0] == COMMENT.format("rules.schema.v1.json")
    assert family.splitlines()[0] == COMMENT.format("rules.cpp.schema.v1.json")
    assert "version" not in yaml.safe_load(shared)
    for name in ("rules.schema.v1.json", "rules.cpp.schema.v1.json"):
        assert f"created .headrace/{name}" in out.splitlines()
    plain = _write(root.parent / "plain", PYTHON, CPP)
    _main(monkeypatch, capsys, "init", str(plain))
    assert shared.split("\n", 1)[1] == (plain / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert family.split("\n", 1)[1] == (plain / ".headrace" / "rules.cpp.yaml").read_text(encoding="utf-8")


def test_init_schema_single_file_writes_the_rules_file_s_copy_only(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path, PYTHON, CPP)
    code, _ = _main(monkeypatch, capsys, "init", str(root), "--schema", "--single-file")
    assert code == 0
    assert sorted(path.name for path in (root / ".headrace").glob("*schema*")) == ["rules.schema.v1.json"]


def test_init_schema_keeps_an_existing_copy_without_force(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path, PYTHON)
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.schema.v1.json").write_text("{}\n", encoding="utf-8")
    code, out = _main(monkeypatch, capsys, "init", str(root), "--schema")
    assert code == 0 and ".headrace/rules.schema.v1.json exists, left unchanged (use --force to overwrite)" in out
    assert (root / ".headrace" / "rules.schema.v1.json").read_text(encoding="utf-8") == "{}\n"


def test_init_project_takes_schema_off_by_default():
    import inspect
    assert inspect.signature(cli_init.init_project).parameters["schema"].default is False


def test_init_schema_beside_a_rules_file_it_leaves_unchanged_writes_no_copy(tmp_path, monkeypatch, capsys):
    """The review's L1: a copy is written only with its rules file, whose first line names it"""
    root = _write(tmp_path, PYTHON, CPP)
    _main(monkeypatch, capsys, "init", str(root))
    before = {path.name: path.read_bytes() for path in (root / ".headrace").iterdir() if path.is_file()}
    code, out = _main(monkeypatch, capsys, "init", str(root), "--schema")
    assert code == 0 and ".headrace/rules.yaml exists, left unchanged (use --force to overwrite)" in out.splitlines()
    assert not list((root / ".headrace").glob("*schema*")) and "schema" not in out
    assert {path.name: path.read_bytes() for path in (root / ".headrace").iterdir() if path.is_file()} == before


def test_init_schema_without_enforcement_writes_the_copy_and_names_it_to_commit(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path, PYTHON)
    code, out = _main(monkeypatch, capsys, "init", str(root), "--schema", "--no-enforcement")
    assert code == 0 and not (root / ".headrace" / "enforcement.json").exists()
    assert (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8").splitlines()[0] == COMMENT.format(
        "rules.schema.v1.json")
    assert (root / ".headrace" / "rules.schema.v1.json").is_file()
    commit = [line for line in out.splitlines() if line.startswith("  - commit ")]
    assert len(commit) == 1 and ".headrace/rules.schema.v1.json" in commit[0] and "enforcement" not in commit[0]
