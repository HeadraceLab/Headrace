"""Tests for cli module - parser and command dispatch"""
import pytest
from unittest.mock import patch
from headrace.cli import create_parser, main


class TestCreateParser:
    def test_creates_parser(self):
        parser = create_parser()
        assert parser is not None
        assert parser.prog == "headrace"

    def test_version_flag(self):
        parser = create_parser()
        with pytest.raises(SystemExit) as exc_info:
            parser.parse_args(["--version"])
        assert exc_info.value.code == 0

    def test_check_subcommand(self):
        parser = create_parser()
        args = parser.parse_args(["check", "."])
        assert args.command == "check"
        assert args.path == "."
        assert args.format == "text"
        assert args.severity == "info"

    def test_check_with_options(self):
        parser = create_parser()
        args = parser.parse_args(["check", "src/", "--language", "python", "--format", "json", "--severity", "warning"])
        assert args.path == "src/"
        assert args.language == "python"
        assert args.format == "json"
        assert args.severity == "warning"

    def test_pre_commit_subcommand(self):
        parser = create_parser()
        args = parser.parse_args(["pre-commit"])
        assert args.command == "pre-commit"
        assert args.staged is False

    def test_pre_commit_staged(self):
        parser = create_parser()
        args = parser.parse_args(["pre-commit", "--staged"])
        assert args.staged is True

    def test_report_subcommand(self):
        parser = create_parser()
        args = parser.parse_args(["report"])
        assert args.command == "report"
        assert args.format == "markdown"
        assert args.output is None

    def test_report_with_output(self):
        parser = create_parser()
        args = parser.parse_args(["report", ".", "--format", "html", "--output", "report.html"])
        assert args.format == "html"
        assert args.output == "report.html"

    def test_sync_subcommand(self):
        parser = create_parser()
        args = parser.parse_args(["sync", "status"])
        assert args.command == "sync"
        assert args.action == "status"
        assert args.force is False

    def test_sync_export_force(self):
        parser = create_parser()
        args = parser.parse_args(["sync", "export", "--force"])
        assert args.action == "export"
        assert args.force is True

    def test_benchmark_subcommand(self):
        parser = create_parser()
        args = parser.parse_args(["benchmark"])
        assert args.command == "benchmark"
        assert args.iterations == 5

    def test_benchmark_custom_iterations(self):
        parser = create_parser()
        args = parser.parse_args(["benchmark", "--iterations", "10"])
        assert args.iterations == 10

    def test_visualize_subcommand(self):
        parser = create_parser()
        args = parser.parse_args(["visualize"])
        assert args.command == "visualize"
        assert args.type == "dependencies"
        assert args.source == "scan"

    def test_visualize_cycles(self):
        parser = create_parser()
        args = parser.parse_args(["visualize", "--type", "cycles", "--source", "graph-json"])
        assert args.type == "cycles"
        assert args.source == "graph-json"

    def test_hooks_subcommand(self):
        parser = create_parser()
        args = parser.parse_args(["hooks", "status"])
        assert args.command == "hooks"
        assert args.action == "status"

    def test_no_command_prints_help(self):
        parser = create_parser()
        args = parser.parse_args([])
        assert args.command is None


class TestMain:
    def test_main_no_command(self):
        with patch("sys.argv", ["headrace"]):
            result = main()
        assert result == 0

    def test_main_check_command(self):
        with patch("sys.argv", ["headrace", "check", "."]), \
             patch("headrace.cli.cmd_check", return_value=0) as mock_cmd:
            result = main()
        assert result == 0
        mock_cmd.assert_called_once()

    def test_main_invalid_command(self):
        # Usage errors exit with code 2, following the argparse convention (FA-11)
        with patch("sys.argv", ["headrace", "nonexistent"]):
            result = main()
        assert result == 2
