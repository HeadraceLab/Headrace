"""Tests for cli_commands module"""
import json
import re
from unittest.mock import MagicMock
from headrace.cli_commands import (
    cmd_check, cmd_report,
    _is_code_file, _print_file_violations,
    _output_result, _generate_markdown_report, _generate_json_report, _generate_html_report,
)


class TestIsCodeFile:
    def test_python(self):
        assert _is_code_file("main.py") is True

    def test_javascript(self):
        assert _is_code_file("app.js") is True
        assert _is_code_file("component.jsx") is True

    def test_typescript(self):
        assert _is_code_file("index.ts") is True
        assert _is_code_file("page.tsx") is True

    def test_non_code(self):
        assert _is_code_file("readme.md") is False
        assert _is_code_file("style.css") is False
        assert _is_code_file("image.png") is False


class TestPrintFileViolations:
    def test_with_errors(self, capsys):
        v1 = MagicMock(severity="error", message="bad name")
        v2 = MagicMock(severity="warning", message="too long")
        result = _print_file_violations("test.py", [v1, v2])
        assert result is True
        output = capsys.readouterr().out
        assert "test.py" in output

    def test_warnings_only(self, capsys):
        v1 = MagicMock(severity="warning", message="style issue")
        result = _print_file_violations("test.py", [v1])
        assert result is False

    def test_empty_violations(self, capsys):
        result = _print_file_violations("test.py", [])
        assert result is False


class TestCmdCheck:
    def test_check_file(self, tmp_path, capsys):
        test_file = tmp_path / "sample.py"
        test_file.write_text("def hello():\n    return 'world'\n", encoding="utf-8")
        args = MagicMock()
        args.path = str(test_file)
        args.config = None
        args.language = None
        args.format = "text"
        args.severity = "info"
        cmd_check(args)
        output = capsys.readouterr().out
        assert re.search(r"Risk score: \d+/100", output), output

    def test_check_project(self, tmp_path, capsys):
        test_file = tmp_path / "sample.py"
        test_file.write_text("def hello():\n    return 'world'\n", encoding="utf-8")
        args = MagicMock()
        args.path = str(tmp_path)
        args.config = None
        args.language = "python"
        args.format = "text"
        args.severity = "info"
        cmd_check(args)
        output = capsys.readouterr().out
        assert re.search(r"Risk score: \d+/100", output), output


class TestOutputResult:
    def test_json_output(self, capsys):
        result = MagicMock()
        result.file = "test.py"
        result.risk_score = 10
        result.go_ahead = True
        result.summary = "OK"
        result.violations = []
        _output_result(result, "json", "info")
        output = capsys.readouterr().out
        data = json.loads(output)
        assert data["file"] == "test.py"
        assert data["risk_score"] == 10

    def test_markdown_output(self, capsys):
        result = MagicMock()
        result.file = "test.py"
        result.risk_score = 5
        result.go_ahead = True
        result.summary = "OK"
        result.violations = []
        _output_result(result, "markdown", "info")
        output = capsys.readouterr().out
        assert "# Check result" in output
        assert "test.py" in output

    def test_text_output(self, capsys):
        result = MagicMock()
        result.file = "test.py"
        result.risk_score = 0
        result.go_ahead = True
        result.summary = "OK"
        result.violations = []
        _output_result(result, "text", "info")
        output = capsys.readouterr().out
        assert "test.py" in output
        assert "✅ pass" in output

    def test_severity_filter(self, capsys):
        result = MagicMock()
        result.file = "test.py"
        result.risk_score = 20
        result.go_ahead = True
        result.summary = "OK"
        v_info = MagicMock(type="test_presence", severity="info", message="info msg", line=None, suggestion=None)
        v_warning = MagicMock(type="size", severity="warning", message="warn msg", line=10, suggestion="fix it")
        result.violations = [v_info, v_warning]
        _output_result(result, "text", "warning")
        output = capsys.readouterr().out
        assert "warn msg" in output
        assert "info msg" not in output


class TestGenerateReport:
    def test_markdown_report(self):
        guard = MagicMock()
        guard.project_path = "."
        guard.language = "python"
        scan_result = {"files": [{"path": "a.py"}], "functions": {"f1": {}}}
        file_results = [{"file": "a.py", "violations": [], "risk_score": 0}]
        violations = []
        suggestions = [{"type": "size", "suggestion": "split file"}]
        dep_report = {"total_files": 1, "total_imports": 5, "total_cycles": 0, "visualization": "", "cycle_visualization": "", "cycles": []}
        report = _generate_markdown_report(guard, scan_result, file_results, violations, suggestions, dep_report)
        assert "# Project Architecture Check Report" in report
        assert "python" in report

    def test_json_report(self):
        scan_result = {"files": [], "functions": {}}
        file_results = []
        violations = []
        suggestions = []
        dep_report = {"total_cycles": 0}
        report = _generate_json_report(scan_result, file_results, violations, suggestions, dep_report)
        data = json.loads(report)
        assert "summary" in data
        assert data["summary"]["total_violations"] == 0

    def test_html_report(self):
        guard = MagicMock()
        guard.project_path = "."
        guard.language = "python"
        scan_result = {"files": [], "functions": {}}
        file_results = []
        violations = []
        suggestions = []
        dep_report = {"total_cycles": 0}
        report = _generate_html_report(guard, scan_result, file_results, violations, suggestions, dep_report)
        assert "<!DOCTYPE html>" in report
        assert "Architecture Check Report" in report


class TestCmdReport:
    def test_report_markdown(self, tmp_path, capsys):
        test_file = tmp_path / "sample.py"
        test_file.write_text("def hello():\n    return 'world'\n", encoding="utf-8")
        args = MagicMock()
        args.path = str(tmp_path)
        args.format = "markdown"
        args.output = None
        cmd_report(args)
        output = capsys.readouterr().out
        assert "# Project Architecture Check Report" in output

    def test_report_json(self, tmp_path, capsys):
        test_file = tmp_path / "sample.py"
        test_file.write_text("def hello():\n    return 'world'\n", encoding="utf-8")
        args = MagicMock()
        args.path = str(tmp_path)
        args.format = "json"
        args.output = None
        cmd_report(args)
        output = capsys.readouterr().out
        data = json.loads(output)
        assert "summary" in data

    def test_report_to_file(self, tmp_path):
        test_file = tmp_path / "sample.py"
        test_file.write_text("def hello():\n    return 'world'\n", encoding="utf-8")
        args = MagicMock()
        args.path = str(tmp_path)
        args.format = "markdown"
        args.output = str(tmp_path / "report.md")
        cmd_report(args)
        assert (tmp_path / "report.md").exists()
