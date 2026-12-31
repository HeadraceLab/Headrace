"""Review round 8, E1-2: the benchmark command-line output, Markdown summary and comparison table are
consistent English.

The MCP benchmark tool puts the summary() text into its summary field unchanged, so it reads the same as
the command-line output. These tests check the real output: every line is ASCII, a colon is always
followed by a space, and no full-width punctuation remains.
"""
import re
import sys

import pytest

from headrace import Headrace, cli
from headrace.benchmark import Benchmark, BenchmarkResult, BenchmarkSuite, benchmark_checker
from headrace.tools.visualization_tools import BenchmarkTool

LABELS = ("Iterations", "Average time", "Min time", "Max time", "Std dev", "Ops per second")


def assert_english_lines(text, where):
    for line in text.splitlines():
        assert line.isascii(), f"{where} has a non-ASCII character: {line!r}"
        assert not re.search(r"\S:\S", line), f"{where} has a colon not followed by a space: {line!r}"
    assert re.search(r"[A-Za-z]{2,}", text), f"{where} should be English: {text!r}"


def result(name="t1", avg=0.1, memory=0):
    return BenchmarkResult(name=name, iterations=5, total_time=avg * 5, avg_time=avg, min_time=0.08,
                           max_time=0.12, std_dev=0.01, ops_per_second=1 / avg if avg else 0, memory_peak=memory)


# ---------- summary ----------

def test_summary_exact_text():
    suite = BenchmarkSuite(name="Suite", results=[result("t1", memory=1024 * 1024), result("t2")])
    assert suite.summary().splitlines() == [
        "# Benchmark results: Suite",
        "",
        "## t1",
        "- Iterations: 5",
        "- Average time: 100.00 ms",
        "- Min time: 80.00 ms",
        "- Max time: 120.00 ms",
        "- Std dev: 10.00 ms",
        "- Ops per second: 10",
        "- Peak memory: 1.00 MB",
        "",
        "## t2",
        "- Iterations: 5",
        "- Average time: 100.00 ms",
        "- Min time: 80.00 ms",
        "- Max time: 120.00 ms",
        "- Std dev: 10.00 ms",
        "- Ops per second: 10",
    ]


def test_real_suite_summary_is_english():
    suite = Benchmark(warmup_iterations=0, benchmark_iterations=2).run_suite(
        "Headrace", [{"name": "dummy_test", "func": lambda: sum(range(10))}])
    assert_english_lines(suite.summary(), "benchmark summary")


def test_checker_suite_name_has_no_suffix():
    class Checker:
        def check(self, code):
            return []
    suite = benchmark_checker(Checker(), ["x = 1"], name="Naming check", iterations=1)
    assert suite.name == "Naming check"
    assert suite.summary().splitlines()[0] == "# Benchmark results: Naming check"
    assert_english_lines(suite.summary(), "checker benchmark summary")


# ---------- compare ----------

def test_compare_exact_text():
    old = BenchmarkSuite(name="Old", results=[result("a", 0.1), result("b", 0.0)])
    new = BenchmarkSuite(name="New", results=[result("a", 0.11), result("b", 0.002), result("c")])
    assert Benchmark().compare(old, new).splitlines() == [
        "# Performance comparison: Old (baseline) vs New (comparison)",
        "",
        "| Test | Baseline average (ms) | Comparison average (ms) | Change |",
        "|------|-----------|-----------|------|",
        "| a | 100.00 | 110.00 | +10.0% |",
        "| b | 0.00 | 2.00 | n/a |",
    ]
    assert_english_lines(Benchmark().compare(old, new), "performance comparison")


def test_compare_without_common_tests():
    text = Benchmark().compare(BenchmarkSuite(name="First", results=[result("a")]),
                               BenchmarkSuite(name="Second", results=[result("b")]))
    assert text == "No common tests to compare"


# ---------- Real output of the command line and the MCP tool ----------

@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    return root


def test_cli_benchmark_output(project, monkeypatch, capsys):
    monkeypatch.chdir(project)
    monkeypatch.setattr(sys, "argv", ["headrace", "benchmark", "--iterations", "1"])
    assert cli.main() == 0
    out = capsys.readouterr().out
    lines = out.splitlines()
    assert lines[0] == "Benchmark results: Headrace"
    assert lines[1] == "-" * 50
    for name in ("scan_project", "check_new_code", "suggest_refactoring"):
        assert f"{name}:" in lines, (name, out)
    labels = [line.strip().split(": ")[0] for line in lines if line.startswith("  ")]
    for label in LABELS:
        assert label in labels, (label, out)
    assert "  Iterations: 1" in lines
    assert_english_lines(out, "benchmark command output")


def test_mcp_benchmark_summary_is_english(project):
    payload = BenchmarkTool().execute(Headrace(str(project)), {"iterations": 1})
    assert payload["suite_name"] == "Headrace"
    assert payload["summary"].splitlines()[0] == "# Benchmark results: Headrace"
    assert_english_lines(payload["summary"], "benchmark tool summary")
