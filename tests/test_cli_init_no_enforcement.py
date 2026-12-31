"""headrace init --no-enforcement writes the rules file and leaves .headrace/enforcement.json unwritten; its closing
lines speak only of what was written (ruling V6 of the follow-up round of 2026-11-13)."""
import sys

import pytest

from headrace.cli import create_parser, main


@pytest.fixture(autouse=True)
def controlled_path(tmp_path_factory, monkeypatch):
    """init's output does not depend on the host (decision D14 of 2026-11-12)"""
    from headrace import cli_init
    directory = tmp_path_factory.mktemp("controlled-path")
    monkeypatch.setenv("PATH", str(directory))
    monkeypatch.setattr(cli_init, "_recorded_command", lambda name, windows: None)
    monkeypatch.setattr(cli_init, "_scripts_directory", lambda user: None)


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "src" / "views").mkdir(parents=True)
    (root / "src" / "views" / "page.py").write_text("def show():\n    return 1\n", encoding="utf-8")
    return root


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = main()
    return code, capsys.readouterr().out


def test_the_parser_reads_the_option():
    assert create_parser().parse_args(["init"]).no_enforcement is False
    assert create_parser().parse_args(["init", ".", "--no-enforcement"]).no_enforcement is True


def test_only_the_rules_file_is_written(project, monkeypatch, capsys):
    code, out = _run(monkeypatch, capsys, "init", str(project), "--no-enforcement")
    assert code == 0
    assert (project / ".headrace" / "rules.yaml").is_file()
    assert not (project / ".headrace" / "enforcement.json").exists()
    assert "enforcement" not in out, out
    lines = out.splitlines()
    assert lines[0] == "created .headrace/rules.yaml"
    assert ("  - commit .headrace/rules.yaml to the repository; .headrace/cache comes with its own .gitignore"
            in lines), out


def test_an_existing_enforcement_file_is_left_alone_also_with_force(project, monkeypatch, capsys):
    (project / ".headrace").mkdir()
    (project / ".headrace" / "enforcement.json").write_text("{}\n", encoding="utf-8")
    code, out = _run(monkeypatch, capsys, "init", str(project), "--no-enforcement", "--force")
    assert code == 0
    assert (project / ".headrace" / "enforcement.json").read_text(encoding="utf-8") == "{}\n"
    assert "enforcement" not in out, out


def test_without_the_option_both_files_are_written_as_before(project, monkeypatch, capsys):
    code, out = _run(monkeypatch, capsys, "init", str(project))
    assert code == 0 and (project / ".headrace" / "enforcement.json").is_file()
    assert "created .headrace/enforcement.json" in out.splitlines()
    assert ("  - commit .headrace/rules.yaml and .headrace/enforcement.json to the repository; .headrace/cache comes with "
            "its own .gitignore") in out.splitlines()


def test_the_help_names_the_option(capsys):
    with pytest.raises(SystemExit):
        create_parser().parse_args(["init", "--help"])
    help_text = " ".join(capsys.readouterr().out.split())
    assert "--no-enforcement" in help_text
    assert "write only .headrace/rules.yaml, not .headrace/enforcement.json" in help_text


def test_the_readme_says_so():
    from pathlib import Path
    readme = (Path(__file__).resolve().parents[1] / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert ("`headrace init --no-enforcement` writes `.headrace/rules.yaml` alone and leaves `.headrace/enforcement.json` "
            "unwritten") in readme
    assert "headrace init . --no-enforcement                   # create .headrace/rules.yaml only\n" in readme
