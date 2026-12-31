"""scripts/write_example_rules.py: the rules files of the example projects under examples/ are written from the
program, as the schema copies under schemas/ are by the command tests/test_config_schema.py prints. The script runs
`headrace init --template <template>` on a copy of each example project without its .headrace (as tests/test_examples.py
does) and writes what init wrote into the project's .headrace: a file that differs is written, a file init no longer
writes is removed, and the cache a check leaves there is left alone. The committed files are what the script writes."""
import importlib.util
import shutil
from pathlib import Path

import pytest

from headrace.rule_ui import RuleUI

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("write_example_rules", ROOT / "scripts" / "write_example_rules.py")
write_example_rules = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(write_example_rules)
EXAMPLES = ROOT / "examples"


def _committed(project: Path) -> dict:
    return {path.name: path.read_bytes() for path in sorted((project / ".headrace").iterdir()) if path.is_file()}


def test_the_templates_are_the_example_projects_and_the_templates_of_init():
    assert write_example_rules.EXAMPLES == EXAMPLES
    assert write_example_rules.templates(EXAMPLES) == sorted(template.name for template in RuleUI.TEMPLATES)


def test_the_committed_rules_files_are_what_the_script_writes(tmp_path):
    """One test over every example, as the schema copies are held: the stale examples, with the command that writes
    them again"""
    stale = [name for name in write_example_rules.templates(EXAMPLES)
             if write_example_rules.init_output(EXAMPLES / name / "project", name, tmp_path)
             != _committed(EXAMPLES / name / "project")]
    assert stale == [], f"write them with: {write_example_rules.COMMAND}"


def test_the_command_is_run_from_the_repository_root():
    assert write_example_rules.COMMAND == "python3 scripts/write_example_rules.py"


def test_the_script_writes_what_differs_removes_what_init_no_longer_writes_and_keeps_the_cache(tmp_path, capsys):
    examples = tmp_path / "examples"
    shutil.copytree(EXAMPLES / "strict", examples / "strict", ignore=shutil.ignore_patterns("__pycache__", "cache"))
    project = examples / "strict" / "project"
    expected = _committed(EXAMPLES / "strict" / "project")
    (project / ".headrace" / "rules.yaml").write_text("stale: true\n", encoding="utf-8")
    (project / ".headrace" / "rules.go.yaml").write_text("{}\n", encoding="utf-8")
    (project / ".headrace" / "cache").mkdir()
    (project / ".headrace" / "cache" / "kept").write_text("kept\n", encoding="utf-8")
    capsys.readouterr()
    assert write_example_rules.main(["--examples", str(examples)]) == 0
    assert capsys.readouterr().out.splitlines() == ["wrote examples/strict/project/.headrace/rules.yaml",
                                                    "removed examples/strict/project/.headrace/rules.go.yaml"]
    assert _committed(project) == expected
    assert (project / ".headrace" / "cache" / "kept").read_text(encoding="utf-8") == "kept\n"
    # run again, it finds nothing to write and says nothing
    assert write_example_rules.main(["--examples", str(examples)]) == 0
    assert capsys.readouterr().out == ""


def test_the_project_outside_its_rules_files_is_left_as_it_was(tmp_path):
    examples = tmp_path / "examples"
    shutil.copytree(EXAMPLES / "go_layout", examples / "go_layout", ignore=shutil.ignore_patterns("__pycache__", "cache"))
    before = sorted(path.relative_to(examples).as_posix() for path in examples.rglob("*") if path.is_file())
    (examples / "go_layout" / "project" / ".headrace" / "enforcement.json").unlink()
    assert write_example_rules.main(["--examples", str(examples)]) == 0
    assert sorted(path.relative_to(examples).as_posix() for path in examples.rglob("*") if path.is_file()) == before


def test_an_init_that_fails_stops_the_script_with_init_s_message_and_writes_nothing(tmp_path):
    examples = tmp_path / "examples"
    (examples / "no_such_template" / "project").mkdir(parents=True)
    (examples / "no_such_template" / "project" / "a.py").write_text("x = 1\n", encoding="utf-8")
    with pytest.raises(SystemExit) as stopped:
        write_example_rules.main(["--examples", str(examples)])
    assert "headrace init --template no_such_template" in str(stopped.value.code)
    assert sorted(path.relative_to(examples).as_posix() for path in examples.rglob("*") if path.is_file()) == [
        "no_such_template/project/a.py"]


def test_the_examples_directory_may_be_given_as_a_relative_path(tmp_path, monkeypatch, capsys):
    """--examples . from inside the directory of the examples: the lines name the files from its parent"""
    examples = tmp_path / "examples"
    shutil.copytree(EXAMPLES / "strict", examples / "strict", ignore=shutil.ignore_patterns("__pycache__", "cache"))
    (examples / "strict" / "project" / ".headrace" / "rules.yaml").write_text("stale: true\n", encoding="utf-8")
    monkeypatch.chdir(examples)
    capsys.readouterr()
    assert write_example_rules.main(["--examples", "."]) == 0
    assert capsys.readouterr().out.splitlines() == ["wrote examples/strict/project/.headrace/rules.yaml"]
