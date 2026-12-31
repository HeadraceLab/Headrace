"""The designer's answer 31 of 2026-11-27, scan.detect_by_files: what the outputs show (design section 2, "What the
outputs show" and "Rows"; the lead's rulings F6 and F7). The detection itself: test_detect_by_files_q31.py. Each test
names the mutant it kills."""
import json
import re
import sys

import pytest

from headrace import Headrace, cli
from headrace.cli_init_families import family_file_rules  # a family's rules but its size limits (design D)
from headrace.cli_rules import lint_rules
from headrace.mcp_server import server_instructions
from headrace.tools.enforcement_tools import EnforcementStatusTool
from headrace.tools.scan_tools import ScanProjectTool
from test_cli_init_families import _write, _family_files
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)
from test_detected_by_files import ON, OFF, P1, P2, SNAKE

MARKS = {"python": "named", "cpp": "detected", "go": "detected"}
GO = ("tools/gen0.go", "tools/gen1.go", "tools/gen2.go")


def _rules(text):
    return {".headrace/rules.yaml": text}


def _cli(monkeypatch, capsys, root, *args):
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    monkeypatch.chdir(root)
    capsys.readouterr()
    code = cli.main()
    return code, capsys.readouterr().out


def _check_json(monkeypatch, capsys, root):
    code, out = _cli(monkeypatch, capsys, root, "check", ".", "--format", "json", "--no-baseline")
    return json.loads(out)


def _outputs(monkeypatch, capsys, root):
    """Every output of the entry points the key could reach, for one project"""
    guard = Headrace(str(root))
    found = {"check_json": _check_json(monkeypatch, capsys, root),
             "check_text": _cli(monkeypatch, capsys, root, "check", ".", "--no-baseline")[1],
             "rules": lint_rules(root), "families": lint_rules(root, families=True),
             "scan": ScanProjectTool().execute(guard, {}), "full": ScanProjectTool().execute(guard, {"detail": "full"}),
             "status": EnforcementStatusTool().execute_tool(guard, {}), "instructions": _without_path(server_instructions(guard))}
    text = json.dumps(found, default=str)
    for shown in (str(root.resolve()), str(root)):
        text = text.replace(shown, "<ROOT>")
    return json.loads(text)


def _without_path(instructions: str) -> str:
    """The instructions without the project's directory (shortened in the middle when long)"""
    return re.sub(r"^Headrace checks this project \([^)]*\)", "Headrace checks this project (<ROOT>)", instructions)


@pytest.mark.parametrize("project", [P1, P2], ids=["p1", "p2"])
def test_the_key_false_changes_no_output(tmp_path, monkeypatch, capsys, project):
    """Test 1 of the design: with the key false every output equals that of the same rules without the key (the base
    comparison of every entry point is in the stream's report). Mutant: false read as true; a mark with the key off"""
    plain = _outputs(monkeypatch, capsys, _write(tmp_path / "a" / "p", project, _rules(SNAKE)))
    off = _outputs(monkeypatch, capsys, _write(tmp_path / "b" / "p", project, _rules(SNAKE + OFF)))
    assert off == plain
    assert "language_marks" not in json.dumps(plain)


def test_p1_checks_its_go_and_cpp_files(tmp_path, monkeypatch, capsys):
    """Test 2: the Go files and the one .cpp file are checked and leave unread_sources; the .h follows the .h rule.
    Mutant: the scanner reads the base's set"""
    root = _write(tmp_path / "p", P1, _rules(ON))
    result = _check_json(monkeypatch, capsys, root)
    checked = {entry["file"] for entry in result["files"]}
    assert set(GO) | {"src/native/x.cpp", "app/a.py"} <= checked
    assert ".go" not in json.dumps(result.get("unread_sources")) and ".cpp" not in json.dumps(result.get("unread_sources"))
    header = Headrace(str(root)).check_file("src/native/x.h").skipped_checks
    assert any(".h outside every C++ sub-project root" in note for note in header)
    off = _check_json(monkeypatch, capsys, _write(tmp_path / "q", P1))
    assert off["unread_sources"]["by_extension"] == {".go": 3, ".cpp": 1, ".h": 1}


def test_the_marks_in_the_directory_result_and_the_languages_line(tmp_path, monkeypatch, capsys):
    """Test 8: language_marks beside languages and subprojects; the Languages line marks the detected languages.
    Mutant: no mark; a mark for a named language in the line"""
    root = _write(tmp_path / "p", P1, _rules(ON))
    result = _check_json(monkeypatch, capsys, root)
    assert result["language_marks"] == MARKS
    keys = list(result)
    assert keys.index("language_marks") == keys.index("subprojects") + 1
    _, text = _cli(monkeypatch, capsys, root, "check", ".", "--no-baseline")
    assert "Languages: python (primary), cpp (detected), go (detected)" in text.splitlines()


def test_the_marks_in_the_scan_results_and_enforcement_status(tmp_path):
    """Test 8: scan_project (summary and full) and enforcement_status carry language_marks; deviations lists the key.
    Mutant: the mark in one place only"""
    guard = Headrace(str(_write(tmp_path / "p", P1, _rules(ON))))
    summary = ScanProjectTool().execute(guard, {})
    assert summary["language_marks"] == MARKS and "language_marks" not in summary["omitted"]
    assert list(summary).index("language_marks") == list(summary).index("project_languages") + 1
    full = ScanProjectTool().execute(guard, {"detail": "full"})
    assert full["language_marks"] == MARKS
    assert list(full).index("language_marks") == list(full).index("project_languages") + 1
    status = EnforcementStatusTool().execute_tool(guard, {})
    assert status["language_marks"] == MARKS
    assert {"key": "scan.detect_by_files", "value": True, "source": ".headrace/rules.yaml"} in status["deviations"]


def test_one_language_marked_shows_no_line_but_the_mark(tmp_path, monkeypatch, capsys):
    """p2: one project language: no Languages line and no languages key (their condition), the scan results mark it"""
    root = _write(tmp_path / "p", P2, _rules(SNAKE + ON))
    result = _check_json(monkeypatch, capsys, root)
    assert "language_marks" not in result and "languages" not in result
    assert ScanProjectTool().execute(Headrace(str(root)), {})["language_marks"] == {"javascript": "detected"}


def test_the_instructions_do_not_change(tmp_path):
    """F7: the instructions are unchanged by the key. Mutant: the key among the instructions' deviations. (The size
    sentence no longer names the languages whose methods per class is off, the designer's 11f of 2026-12-07, so the
    key making C++ a language of the project changes nothing either)"""
    on = server_instructions(Headrace(str(_write(tmp_path / "a" / "p", P1, _rules(SNAKE + ON)))))
    plain = server_instructions(Headrace(str(_write(tmp_path / "b" / "p", P1, _rules(SNAKE)))))
    # design A, ruling 12: the size sentence names the primary family and points to each language's limits where the
    # project reads a family whose limits differ (M1 after the independent look); the key makes the detected Go files
    # read, so that name and pointer are the one difference
    pointer = " The limits of another language are given by enforcement_status."
    assert pointer in on and pointer not in plain
    assert _without_path(on).replace(pointer, "").replace("Size limits (python): ", "Size limits: ") == _without_path(
        plain)


def test_a_family_file_of_a_detected_family_applies(tmp_path):
    """Test 9: the go family's rules reach the detected Go files; family_notes no longer names go. Mutant: a detected
    family is not a project family"""
    family = {".headrace/rules.go.yaml": "naming:\n  functions: snake_case\n"}
    guard = Headrace(str(_write(tmp_path / "p", P1, _rules(ON), family)))
    names = [v.message for v in guard.check_file("tools/gen0.go").violations if v.type == "naming"]
    assert names == ["function name 'Gen0' does not follow the naming convention"]
    assert "go" not in EnforcementStatusTool().execute_tool(guard, {}).get("family_notes", {})
    off = Headrace(str(_write(tmp_path / "q", P1, family)))
    assert EnforcementStatusTool().execute_tool(off, {})["family_notes"] == {"go": "not read in this project"}


def test_generate_rules_and_init_keeping_the_file_write_for_a_detected_family(tmp_path, monkeypatch, capsys):
    """Test 10: a detected family has files and is a project family; init --force reads no rules file and sees the
    key off. Mutant: init and generate_rules detect without the key"""
    root = _write(tmp_path / "p", P1, _rules(ON))
    assert list(family_file_rules(Headrace(str(root)).generate_rules(template="go_standard")["languages"])) == ["go"]
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement", "--force", "--template",
                                      "go_standard"])
    assert cli.main() == 2
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement", "--template", "go_standard"])
    # as for a language confirmed below the root: accepted, and beside the kept file the family file is written (the
    # lead's ruling R1 of 2026-11-29, which withdrew the answer that a family with files gets nothing there)
    assert cli.main() == 0 and _family_files(root) == ["rules.go.yaml"]
    off = _write(tmp_path / "q", P1, _rules(SNAKE))
    with pytest.raises(ValueError):
        Headrace(str(off)).generate_rules(template="go_standard")
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(off), "--no-enforcement", "--template", "go_standard"])
    assert cli.main() == 2


def test_the_row_the_schema_and_the_result_field(tmp_path):
    """Test 12. Mutant: the row missing; the schema without the key (any value accepted) or a string accepted"""
    from headrace.config_keys import children, row
    from headrace.config_schema import rules_schema
    from headrace.core_result_fields import BY_PATH
    key = row("scan.detect_by_files")
    assert (key.kind, key.default) == ("bool", False)
    assert children("scan") == ("gitignore", "js_workspaces", "js_aliases", "detect_by_files")
    from conformance.schema_subset import errors
    schema = rules_schema()
    assert errors(schema, {"scan": {"detect_by_files": True}}) == []
    assert errors(schema, {"scan": {"detect_by_files": "yes"}}) != []
    assert BY_PATH["language_marks"].type == "map of str"


def test_the_marks_in_the_dependency_report_and_the_report_s_languages_line(tmp_path, monkeypatch, capsys):
    """get_dependency_report and the Markdown report. Mutant: the mark left out of either"""
    root = _write(tmp_path / "p", P1, _rules(ON))
    assert Headrace(str(root)).get_dependency_report(diagrams=())["language_marks"] == MARKS
    _, text = _cli(monkeypatch, capsys, root, "report", ".", "--format", "markdown")
    assert "- **Languages**: python (primary), cpp (detected), go (detected)" in text.splitlines()
    off = _write(tmp_path / "q", P1, {"svc/go.mod": "module m\n"})
    assert "language_marks" not in Headrace(str(off)).get_dependency_report(diagrams=())


def test_init_reads_the_kept_file_s_scope_for_the_evidence(tmp_path, monkeypatch, capsys):
    """Review M1: a Go file outside the kept file's scope is no evidence for init either, so init, generate_rules
    and the MCP tool give one answer. Mutant: init detects without the kept scope"""
    rules = ON + "scope:\n  - 'app/**'\n"
    root = _write(tmp_path / "p", {"pyproject.toml": "", "app/a.py": "def run():\n    return 1\n",
                                   "tools/x.go": "package main\n"}, _rules(rules))
    with pytest.raises(ValueError):
        Headrace(str(root)).generate_rules(template="go_standard")
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement", "--template", "go_standard"])
    assert cli.main() == 2


def test_a_detected_family_has_the_sub_projects_of_a_named_one(tmp_path):
    """Review L2 (CONFIG.md section 13): the sub-projects of a family the key detects are found as for the same family
    named in language. Mutant: a detected family's sub-projects worked out apart"""
    files = {"pyproject.toml": "", "app/a.py": "x = 1\n", "lib/x.rs": "pub fn f() {}\n", "tools/g.go": "package main\n"}
    detected = Headrace(str(_write(tmp_path / "d", files, _rules(ON)))).scan_project()["subprojects"]
    named = Headrace(str(_write(tmp_path / "n", files)), language="python,go,rust").scan_project()["subprojects"]
    assert detected == named
