"""Round 4, K1: command-line exit codes and errors, sync subcommand semantics, benchmark parameters and tracemalloc.

Exit-code convention: usage error 2, path missing or not a directory 2, output file not writable 2, internal error 2 (prints a single error line),
check did not pass 1, other failures (for example graph.json unreadable, not a Git repository) 1, success 0.

- FA-10: sync export only exports (it does not read the external graph or write the sync marker); when sync auto fails to read the external graph, it says so on a separate ⚠️ line;
- FA-11: the exit-code convention above; a corrupt graph.json and a missing one are reported separately; an unwritable --output gives an error instead of a traceback;
- FA-12: benchmark --iterations accepts only 1..100, and Benchmark.run raises ValueError for iterations < 1;
- FA-13: benchmark does not change the tracemalloc state (when the function under test raises, or when the host has already started tracing).
"""
import os
import sys
import tracemalloc

import pytest

from headrace import Headrace, cli
from headrace.benchmark import Benchmark, BenchmarkSuite


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "src").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src" / "ok.py").write_text("def ok():\n    return 1\n", encoding="utf-8")
    return root


def run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    out = capsys.readouterr()
    return code, out.out, out.err


# ---------- FA-11: usage errors ----------

@pytest.mark.parametrize("argv", [["check", "--format", "bogus"], ["nosuchcommand"], ["benchmark", "--iterations", "abc"],
                                  ["sync", "nope"], ["hooks"]])
def test_usage_errors_exit_2(project, monkeypatch, capsys, argv):
    code, out, err = run(argv, monkeypatch, capsys, project)
    assert code == 2, (out, err)
    assert "usage" in err.lower()


@pytest.mark.parametrize("argv", [["--help"], ["--version"], ["check", "--help"]])
def test_help_and_version_exit_0(project, monkeypatch, capsys, argv):
    code, _, _ = run(argv, monkeypatch, capsys, project)
    assert code == 0


# ---------- FA-11: path does not exist ----------

MISSING_PATH_COMMANDS = [
    ["check", "missing_dir"], ["report", "missing_dir"], ["benchmark", "missing_dir", "--iterations", "1"],
    ["visualize", "missing_dir"], ["visualize", "missing_dir", "--source", "graph-json"],
    ["sync", "status", "--path", "missing_dir"], ["sync", "import", "--path", "missing_dir"],
    ["sync", "export", "--path", "missing_dir"], ["sync", "auto", "--path", "missing_dir"],
    ["hooks", "status", "--path", "missing_dir"],
]


@pytest.mark.parametrize("argv", MISSING_PATH_COMMANDS, ids=lambda a: "_".join(a[:2]))
def test_missing_path_exits_2_without_side_effects(project, monkeypatch, capsys, argv):
    before = sorted(p.relative_to(project).as_posix() for p in project.rglob("*"))
    code, out, err = run(argv, monkeypatch, capsys, project)
    assert code == 2, (out, err)
    assert "missing_dir" in err and "Traceback" not in out + err
    assert not (project / "missing_dir").exists()
    assert sorted(p.relative_to(project).as_posix() for p in project.rglob("*")) == before


@pytest.mark.parametrize("argv", [["benchmark", "pyproject.toml", "--iterations", "1"], ["visualize", "pyproject.toml"],
                                  ["sync", "status", "--path", "pyproject.toml"]], ids=lambda a: a[0])
def test_project_path_that_is_a_file_exits_2(project, monkeypatch, capsys, argv):
    code, out, err = run(argv, monkeypatch, capsys, project)
    assert code == 2, (out, err)
    assert "pyproject.toml" in err


# ---------- FA-11: missing and corrupt graph.json are reported separately ----------

def _external(project, text):
    (project / ".headrace").mkdir(exist_ok=True)
    (project / ".headrace" / "external-graph.json").write_text(text, encoding="utf-8")


def test_sync_import_reports_missing_and_broken_graph_differently(project, monkeypatch, capsys):
    code, out, err = run(["sync", "import", "--path", str(project)], monkeypatch, capsys, project)
    assert code == 1
    assert "does not exist" in out + err
    _external(project, "not json")
    code, out, err = run(["sync", "import", "--path", str(project)], monkeypatch, capsys, project)
    assert code == 1
    assert "not found" not in out + err and "does not exist" not in out + err
    assert "import failed" in out + err
    _external(project, '{"nodes": [{"id": "a"}, {"id": "b"}], "links": [{"source": "a", "target": "b"}]}')
    code, out, err = run(["sync", "import", "--path", str(project)], monkeypatch, capsys, project)
    assert code == 0, out + err
    assert "2" in out and "1" in out


def test_visualize_graph_json_reports_missing_and_broken_graph_differently(project, monkeypatch, capsys):
    code, out, err = run(["visualize", str(project), "--source", "graph-json"], monkeypatch, capsys, project)
    assert code == 1
    missing_message = out + err
    assert "graph.json does not exist" in missing_message
    _external(project, '{"nodes": "x"}')
    code, out, err = run(["visualize", str(project), "--source", "graph-json"], monkeypatch, capsys, project)
    assert code == 1
    assert "not found" not in out + err
    assert "graph.json cannot be parsed" in out + err


# ---------- FA-11: output file not writable ----------

@pytest.mark.parametrize("command", ["visualize", "report"])
@pytest.mark.parametrize("output", ["src", "pyproject.toml/out.md"], ids=["directory", "under_a_file"])
def test_unwritable_output_exits_2(project, monkeypatch, capsys, command, output):
    code, out, err = run([command, ".", "--output", output], monkeypatch, capsys, project)
    assert code == 2, (out, err)
    assert "error" in err and "Traceback" not in out + err
    assert str(project) not in err


def test_visualize_output_still_works(project, monkeypatch, capsys):
    code, out, err = run(["visualize", ".", "--output", "out/deps.mmd"], monkeypatch, capsys, project)
    assert code == 0, err
    assert (project / "out" / "deps.mmd").read_text(encoding="utf-8").strip()


# ---------- FA-11: an internal error prints a single line ----------

def test_internal_error_prints_one_line(project, monkeypatch, capsys):
    def boom(args):
        raise RuntimeError("something broke")

    monkeypatch.setattr(cli, "cmd_check", boom)
    code, out, err = run(["check", "."], monkeypatch, capsys, project)
    assert code == 2
    assert "Traceback" not in out + err
    lines = [line for line in err.splitlines() if line.strip()]
    assert lines == ["error: internal error (RuntimeError): something broke"], lines


# ---------- FA-10: sync export only exports ----------

def test_sync_export_only_exports(project, monkeypatch, capsys):
    _external(project, "not json")
    code, out, err = run(["sync", "export", "--path", str(project)], monkeypatch, capsys, project)
    assert code == 0, out + err
    assert out.startswith("✅")
    assert (project / ".headrace" / "graph.json").is_file()
    assert not os.path.lexists(project / ".headrace" / ".sync_marker")
    assert "external-graph" not in out + err


def test_sync_auto_reports_a_broken_external_graph_as_a_warning(project, monkeypatch, capsys):
    _external(project, "not json")
    code, out, err = run(["sync", "auto", "--path", str(project)], monkeypatch, capsys, project)
    assert code == 0, out + err
    assert not out.startswith("✅")
    lines = out.splitlines()
    assert lines[0].startswith("⚠️")
    assert any(line.strip().startswith("⚠️") and ".headrace/external-graph.json" in line for line in lines[1:]), out
    assert (project / ".headrace" / "graph.json").is_file()


def test_sync_auto_success_is_still_reported_with_a_check_mark(project, monkeypatch, capsys):
    code, out, err = run(["sync", "auto", "--path", str(project)], monkeypatch, capsys, project)
    assert code == 0 and out.startswith("✅"), out + err


# ---------- FA-12: benchmark parameters ----------

@pytest.mark.parametrize("value", ["0", "-3", "101"])
def test_benchmark_rejects_out_of_range_iterations(project, monkeypatch, capsys, value):
    code, out, err = run(["benchmark", ".", "--iterations", value], monkeypatch, capsys, project)
    assert code == 2, (out, err)
    assert "iterations" in err and "Traceback" not in out + err


@pytest.mark.parametrize("value", ["1", "100"])
def test_benchmark_accepts_the_range_limits(project, monkeypatch, capsys, value):
    calls = []

    def fake_benchmark(self, iterations=5):
        calls.append(iterations)
        return BenchmarkSuite(name="x")

    monkeypatch.setattr(Headrace, "benchmark", fake_benchmark)
    code, out, err = run(["benchmark", ".", "--iterations", value], monkeypatch, capsys, project)
    assert code == 0, err
    assert calls == [int(value)]


@pytest.mark.parametrize("iterations", [0, -1])
def test_benchmark_run_rejects_fewer_than_one_iteration(iterations):
    with pytest.raises(ValueError) as info:
        Benchmark(warmup_iterations=0, benchmark_iterations=iterations).run("x", lambda: None)
    assert "iterations" in str(info.value)


# ---------- FA-13: tracemalloc state ----------

def test_benchmark_stops_tracing_after_the_function_raises():
    was = tracemalloc.is_tracing()
    if was:
        tracemalloc.stop()
    try:
        def boom():
            raise RuntimeError("x")

        with pytest.raises(RuntimeError):
            Benchmark(warmup_iterations=0, benchmark_iterations=1).run("x", boom)
        assert not tracemalloc.is_tracing()
    finally:
        if was:
            tracemalloc.start()


def test_benchmark_keeps_tracing_started_by_the_host():
    was = tracemalloc.is_tracing()
    if not was:
        tracemalloc.start()
    try:
        result = Benchmark(warmup_iterations=0, benchmark_iterations=2).run("x", lambda: bytearray(10000))
        assert tracemalloc.is_tracing()
        assert result.iterations == 2
    finally:
        if not was:
            tracemalloc.stop()


def test_benchmark_still_measures_memory():
    was = tracemalloc.is_tracing()
    if was:
        tracemalloc.stop()
    try:
        result = Benchmark(warmup_iterations=0, benchmark_iterations=2).run("x", lambda: bytearray(200000))
        assert result.memory_peak >= 200000
        assert not tracemalloc.is_tracing()
    finally:
        if was:
            tracemalloc.start()
