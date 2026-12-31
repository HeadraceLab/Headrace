"""headrace init: creates .headrace/rules.yaml (the generate_rules result with a commented header) and
.headrace/enforcement.json (the built-in default rules, enabled), leaves existing files alone unless --force is given,
and prints the next steps."""
import json
import os
import stat
import sys
from pathlib import Path

import pytest
import yaml

import _changelog
from headrace.cli import create_parser, main
from headrace.config import ConfigManager, RulesYamlLoader, load_enforcement_config
from headrace.enforcement import EnforcementLayer
from headrace.guard import Headrace

SECTIONS = ("layers", "naming", "size", "duplication", "test_presence")


@pytest.fixture(autouse=True)
def controlled_path(tmp_path_factory, monkeypatch):
    """Decision D14 of 2026-11-12: init's output does not depend on the host. PATH is one empty directory the test
    controls (returned, so a test can put a headrace-mcp there), and neither the RECORD of an installed distribution
    nor a scheme's scripts directory names one"""
    from headrace import cli_init
    directory = tmp_path_factory.mktemp("controlled-path")
    monkeypatch.setenv("PATH", str(directory))
    monkeypatch.setattr(cli_init, "_recorded_command", lambda name, windows: None)
    monkeypatch.setattr(cli_init, "_scripts_directory", lambda user: None)
    return directory


def _run(monkeypatch, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    return main()


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "src" / "views").mkdir(parents=True)
    (root / "src" / "services").mkdir(parents=True)
    (root / "src" / "views" / "page.py").write_text("def show():\n    return 1\n", encoding="utf-8")
    (root / "src" / "services" / "user_service.py").write_text("def load():\n    return 2\n", encoding="utf-8")
    return root


def test_parser_accepts_init_with_path_and_force():
    args = create_parser().parse_args(["init"])
    assert args.command == "init" and args.path == "." and args.force is False
    args = create_parser().parse_args(["init", "some/dir", "--force"])
    assert args.path == "some/dir" and args.force is True


def test_init_creates_rules_yaml_from_generate_rules(project, monkeypatch, capsys):
    expected = Headrace(str(project)).generate_rules()
    # notes is for the caller, not a key of the rules file (decision D4 of 2026-11-12)
    assert expected.pop("notes") == []
    assert _run(monkeypatch, "init", str(project)) == 0
    text = (project / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert yaml.load(text, Loader=RulesYamlLoader) == expected
    assert [layer["name"] for layer in expected["layers"]] == ["presentation", "services"]


def test_rules_yaml_header_explains_each_section_and_points_to_the_docs(project, monkeypatch, capsys):
    _run(monkeypatch, "init", str(project))
    text = (project / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    header = []
    for line in text.splitlines():
        if not line.startswith("#"):
            break
        header.append(line)
    assert header, "rules.yaml starts with a comment header"
    joined = "\n".join(header)
    for section in SECTIONS:
        assert f"#   {section}" in joined, section
    assert "CONFIG.md" in joined
    assert "headrace rules check" in joined


def test_generated_rules_yaml_loads_without_falling_back(project, monkeypatch, capsys):
    _run(monkeypatch, "init", str(project))
    manager = ConfigManager(project)
    manager.config
    assert manager.loaded_from is not None
    assert manager.defaulted_sections == set()
    assert manager.layers_from_file


def test_init_creates_enforcement_json_with_the_default_rules_enabled(project, monkeypatch, capsys):
    assert _run(monkeypatch, "init", str(project)) == 0
    path = project / ".headrace" / "enforcement.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["enforcement"]["enabled"] is True
    rules = data["enforcement"]["rules"]
    assert [r["name"] for r in rules] == [r.name for r in EnforcementLayer.DEFAULT_RULES]
    for written, default in zip(rules, EnforcementLayer.DEFAULT_RULES):
        assert written["check_type"] == default.check_type
        assert written["threshold"] == default.threshold
        assert written["blocking"] is default.blocking
        assert written["description"] == default.description
    settings = load_enforcement_config(path)
    assert len(settings["rules"]) == 3 and settings["enabled"] is True
    assert Headrace(str(project)).go_ahead_threshold == 60


def test_init_reports_created_files_and_next_steps(project, monkeypatch, capsys):
    assert _run(monkeypatch, "init", str(project)) == 0
    out = capsys.readouterr().out
    assert "created .headrace/rules.yaml" in out
    assert "created .headrace/enforcement.json" in out
    assert "next steps" in out
    assert "commit .headrace/rules.yaml and .headrace/enforcement.json" in out
    assert ".headrace/cache" in out and ".gitignore" in out
    assert "headrace rules check" in out


def test_init_leaves_existing_files_unchanged(project, monkeypatch, capsys):
    guard_dir = project / ".headrace"
    guard_dir.mkdir()
    (guard_dir / "rules.yaml").write_text("size:\n  max_file_lines: 123\n", encoding="utf-8")
    (guard_dir / "enforcement.json").write_text('{"enforcement": {"enabled": false}}\n', encoding="utf-8")
    assert _run(monkeypatch, "init", str(project)) == 0
    out = capsys.readouterr().out
    assert ".headrace/rules.yaml exists, left unchanged" in out
    assert ".headrace/enforcement.json exists, left unchanged" in out
    assert "--force" in out
    assert (guard_dir / "rules.yaml").read_text(encoding="utf-8") == "size:\n  max_file_lines: 123\n"
    assert (guard_dir / "enforcement.json").read_text(encoding="utf-8") == '{"enforcement": {"enabled": false}}\n'


def test_init_creates_only_the_missing_file(project, monkeypatch, capsys):
    guard_dir = project / ".headrace"
    guard_dir.mkdir()
    (guard_dir / "rules.yaml").write_text("size:\n  max_file_lines: 123\n", encoding="utf-8")
    assert _run(monkeypatch, "init", str(project)) == 0
    out = capsys.readouterr().out
    assert ".headrace/rules.yaml exists, left unchanged" in out
    assert "created .headrace/enforcement.json" in out
    assert (guard_dir / "enforcement.json").is_file()


def test_init_force_overwrites_existing_files(project, monkeypatch, capsys):
    guard_dir = project / ".headrace"
    guard_dir.mkdir()
    (guard_dir / "rules.yaml").write_text("layers: []\n", encoding="utf-8")
    (guard_dir / "enforcement.json").write_text('{"enforcement": {"enabled": false}}\n', encoding="utf-8")
    assert _run(monkeypatch, "init", str(project), "--force") == 0
    out = capsys.readouterr().out
    assert "overwrote .headrace/rules.yaml" in out
    assert "overwrote .headrace/enforcement.json" in out
    rules = yaml.load((guard_dir / "rules.yaml").read_text(encoding="utf-8"), Loader=RulesYamlLoader)
    assert [layer["name"] for layer in rules["layers"]] == ["presentation", "services"]
    assert json.loads((guard_dir / "enforcement.json").read_text(encoding="utf-8"))["enforcement"]["enabled"] is True


def test_init_on_missing_path_is_a_usage_error(tmp_path, monkeypatch, capsys):
    assert _run(monkeypatch, "init", str(tmp_path / "missing")) == 2
    assert "error: path does not exist" in capsys.readouterr().err


def test_init_reports_a_write_failure_and_exits_1(project, monkeypatch, capsys):
    (project / ".headrace").write_text("not a directory", encoding="utf-8")
    assert _run(monkeypatch, "init", str(project)) == 1
    err = capsys.readouterr().err
    assert "error: cannot write .headrace/rules.yaml" in err


def test_init_messages_follow_the_message_style(project, monkeypatch, capsys):
    _run(monkeypatch, "init", str(project))
    for line in capsys.readouterr().out.splitlines():
        text = line.strip().lstrip("- ")
        if not text:
            continue
        assert text[0].islower() or text[0] == ".", line
        assert not text.endswith("."), line
        assert text.isascii(), line


def test_init_output_with_the_mcp_configuration_block(project, monkeypatch, capsys, controlled_path):
    """A headrace-mcp on the controlled PATH: the prose lines follow the message style, and the block from the line "{"
    to its closing "}" parses as JSON with that command and the project's absolute path"""
    if os.name == "nt":
        pytest.skip("the stand-in is a POSIX shell script")
    command = controlled_path / "headrace-mcp"
    command.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    command.chmod(command.stat().st_mode | stat.S_IXUSR)
    assert _run(monkeypatch, "init", str(project)) == 0
    lines = capsys.readouterr().out.splitlines()
    start, end = lines.index("{"), lines.index("}")
    assert end == len(lines) - 1
    for line in lines[:start]:
        text = line.strip().lstrip("- ")
        assert text and (text[0].islower() or text[0] == "."), line
        assert not text.endswith(".") and text.isascii(), line
    configuration = json.loads("\n".join(lines[start:end + 1]))
    assert configuration == {"mcpServers": {"headrace": {"command": str(command),
                                                       "env": {"HEADRACE_PROJECT": os.path.abspath(project)}}}}


# ---------- documentation ----------

ROOT = Path(__file__).resolve().parents[1]


def _section(doc: str, heading: str) -> str:
    text = (ROOT / doc).read_text(encoding="utf-8")
    return text.split(heading + "\n", 1)[1].split("\n## ", 1)[0]


def test_readme_command_line_lists_init():
    section = _section("docs/GUIDE.md", "## Command line")
    assert "| `init [path]` |" in section
    assert "--force" in section
    assert "\nheadrace init " in section


def test_readme_rules_file_section_points_to_init():
    assert "`headrace init`" in _section("docs/GUIDE.md", "## Rules file")


def test_readme_rule_inference_feature_mentions_init():
    row = next(line for line in _section("docs/GUIDE.md", "## Features").splitlines() if line.startswith("| Rule inference |"))
    assert "`headrace init`" in row


def test_config_section_1_mentions_init():
    assert "`headrace init`" in _section("CONFIG.md", "## 1. Rules file loading and fallback")
    assert "`headrace init`" in (ROOT / "CONFIG.md").read_text(encoding="utf-8").split("## 1.", 1)[0]


def test_changelog_adds_init():
    added = _changelog.subsection("internal 0.1.1", "Added")
    assert "`headrace init`" in added
