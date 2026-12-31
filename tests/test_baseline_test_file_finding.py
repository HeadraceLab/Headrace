"""The baseline knows a test-file finding by its file and type alone (rework 1, ruling RW6 of 2026-11-20).

A file has at most one test-file finding, and its message changed in this batch (and differs with a pattern list), so
its subject is the constant TEST_FILE_SUBJECT: a baseline recorded by main, whose entry holds main's message, still
knows the finding, and a project with test_presence.severity: error passes as it does on main.
"""
import json
import sys

from headrace import cli
from headrace.baseline import TEST_FILE_SUBJECT

MAIN_MESSAGE = "no corresponding test file found"  # the message of main e11a0d81 / 2276851e


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def _project(root, subject: str):
    """src/a.py with only a test-file finding, at error, and a baseline of format 3 as main writes it"""
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text("test_presence:\n  severity: error\n", encoding="utf-8")
    entry = {"file": "src/a.py", "type": "test_presence", "subject": subject, "severity": "error"}
    thresholds = {"max_file_lines": 500, "max_function_lines": 50, "max_class_methods": 20, "warn_file_lines": None,
                  "warn_function_lines": None}
    (root / ".headrace" / "baseline.json").write_text(json.dumps(
        {"headrace_baseline": 3, "created": "2026-11-20T10:00:00Z", "tree_sitter": True, "thresholds": thresholds,
         "findings": [entry]}), encoding="utf-8")


def test_a_baseline_recorded_by_main_still_knows_the_finding(tmp_path, monkeypatch, capsys):
    _project(tmp_path, MAIN_MESSAGE)
    monkeypatch.chdir(tmp_path)
    code, out = _run(monkeypatch, capsys, "check", ".", "--format", "json")
    data = json.loads(out)
    assert code == 0
    assert {key: data["baseline"][key] for key in ("known", "new", "fixed")} == {"known": 1, "new": 0, "fixed": 0}


def test_update_keeps_the_entry_of_a_baseline_recorded_by_main(tmp_path, monkeypatch, capsys):
    _project(tmp_path, MAIN_MESSAGE)
    monkeypatch.chdir(tmp_path)
    code, out = _run(monkeypatch, capsys, "baseline", "--update")
    assert code == 0 and out.startswith("updated .headrace/baseline.json: removed 0 fixed, lowered 0; 0 new and 0 "
                                         "worsened findings were not added")
    assert _run(monkeypatch, capsys, "check", ".")[0] == 0


def test_a_new_baseline_records_the_constant_subject(tmp_path, monkeypatch, capsys):
    _project(tmp_path, MAIN_MESSAGE)
    monkeypatch.chdir(tmp_path)
    _run(monkeypatch, capsys, "baseline", "--force")
    findings = json.loads((tmp_path / ".headrace" / "baseline.json").read_text(encoding="utf-8"))["findings"]
    assert findings == [{"file": "src/a.py", "type": "test_presence", "subject": TEST_FILE_SUBJECT,
                         "severity": "error"}]
    assert _run(monkeypatch, capsys, "check", ".")[0] == 0
