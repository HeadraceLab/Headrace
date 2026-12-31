"""The baseline runner, scripts/baseline_rerun.py: its parsing, its verdict rules, its preflight checks
and its report, held to fixtures instead of a full suite.

The runner is a script, not a module of the package, so it is loaded by path. Every test writes under tmp_path, and
none needs the network or tree-sitter.
"""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "baseline_rerun.py"


def _load():
    """The runner loaded by path, once per session (the module is stateless between calls)."""
    name = "baseline_rerun_under_test"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


runner = _load()

LOG = """\
tests/test_a.py::test_plain FAILED
__________________________________ test_plain __________________________________
tests/test_a.py:4: in test_plain
    assert 1 == 2
E   assert 1 == 2
_____________________________ test_slow[takes 2 rounds] _____________________________
E   AssertionError: fastest 5 runs took 0.512 s, at most 0.400 s
=========================== short test summary info ===========================
FAILED tests/test_a.py::test_plain - assert 1 == 2
FAILED tests/test_a.py::test_slow[takes 2 rounds] - AssertionError: fastest 5 runs took 0.512 s, at most 0.400 s
FAILED tests/test_b.py::test_param[a b] - assert 3 == 4
ERROR tests/test_c.py::test_setup - RuntimeError: setup boom
ERROR tests/test_d.py - ModuleNotFoundError: No module named missing_module
SKIPPED [2] tests/test_e.py:20: needs a POSIX permission bit
SKIPPED [1] tests/test_f.py:9: needs git
1 failed, 2 passed, 1 skipped in 12.34s
"""


def _write(path: Path, text: str, newline: str = "\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline=newline)
    return path


# ---------- parsing ----------

def test_failures_keep_the_whole_node_id_including_a_space_and_a_dash():
    found = runner._parse_failures(LOG.splitlines())
    assert [failure.node_id for failure in found] == [
        "tests/test_a.py::test_plain",
        "tests/test_a.py::test_slow[takes 2 rounds]",
        "tests/test_b.py::test_param[a b]",
        "tests/test_c.py::test_setup",
        "tests/test_d.py",
    ]
    assert [failure.outcome for failure in found] == ["FAILED", "FAILED", "FAILED", "ERROR", "ERROR"]
    assert found[0].message == "assert 1 == 2"


def test_counts_and_duration_come_from_the_last_summary_line():
    line, counts, duration = runner._parse_summary(LOG.splitlines())
    assert line == "1 failed, 2 passed, 1 skipped in 12.34s"
    assert counts == {"failed": 1, "passed": 2, "skipped": 1}
    assert duration == 12.34


def test_parameters_are_stripped_for_the_function_level_ids():
    assert runner._without_parameters("tests/test_x.py::test_y[a b]") == "tests/test_x.py::test_y"
    assert runner._without_parameters("tests/test_x.py::TestY::test_z[1]") == "tests/test_x.py::TestY::test_z"
    assert runner._without_parameters("tests/test_x.py::test_y") == "tests/test_x.py::test_y"


def test_skip_reasons_are_aggregated_most_first():
    assert runner._skip_summary(LOG.splitlines()) == [(2, "needs a POSIX permission bit"), (1, "needs git")]


def test_a_crlf_log_parses_like_an_lf_log(tmp_path):
    lf = _write(tmp_path / "lf" / "full.log", LOG)
    crlf = _write(tmp_path / "crlf" / "full.log", LOG, newline="\r\n")
    assert crlf.read_bytes().count(b"\r\n") > 1
    assert ([(f.outcome, f.node_id) for f in runner._parse_failures(runner._lines(crlf))],
            runner._parse_summary(runner._lines(crlf)), runner._skip_summary(runner._lines(crlf))) == \
           ([(f.outcome, f.node_id) for f in runner._parse_failures(runner._lines(lf))],
            runner._parse_summary(runner._lines(lf)), runner._skip_summary(runner._lines(lf)))


def test_an_empty_failure_set_is_valid():
    assert runner._parse_failures([]) == []
    assert runner._parse_failures(["1 passed in 0.01s"]) == []
    line, counts, duration = runner._parse_summary(["1 passed in 0.01s"])
    assert (line, counts, duration) == ("1 passed in 0.01s", {"passed": 1}, 0.01)


def test_a_log_without_a_summary_line_is_an_operational_error(tmp_path, monkeypatch):
    work = tmp_path / "work"
    (work / "logs").mkdir(parents=True)
    broken = _write(work / "logs" / "full.log", "Traceback (most recent call last):\nboom\n")
    with pytest.raises(runner.RunnerError, match="no pytest summary line"):
        runner._build(tmp_path / "repo", work, broken, sys.executable)


# ---------- kinds and the intersection ----------

def test_kinds_separate_assertions_timing_assertions_exceptions_and_collection_errors():
    timed = {"tests/test_a.py::test_slow"}
    failures = runner._parse_failures(LOG.splitlines())
    kinds = [runner._kind(failure, timed) for failure in failures]
    assert kinds == ["assertion", "timing assertion", "assertion", "setup or teardown error", "collection error"]


def test_the_intersection_uses_the_function_level_ids_and_keeps_the_timing_order():
    timed = ["tests/test_a.py::test_plain", "tests/test_a.py::test_slow", "tests/test_b.py::test_param"]
    failed = ["tests/test_b.py::test_param", "tests/test_a.py::test_plain", "tests/test_z.py::test_other"]
    assert runner._intersect(timed, failed) == ["tests/test_a.py::test_plain", "tests/test_b.py::test_param"]
    assert runner._intersect(timed, []) == []


def test_a_timing_looking_failure_outside_the_list_is_reported_not_dropped():
    timed = ["tests/test_a.py::test_plain"]
    failures = runner._parse_failures(LOG.splitlines())
    assert runner._unmatched(failures, timed) == ["tests/test_a.py::test_slow"]


# ---------- verdicts ----------

@pytest.mark.parametrize("statuses, verdict", [
    (["failed", "failed", "failed"], "real failure (standalone)"),
    (["passed", "passed", "passed"], "in-suite only"),
    (["failed", "passed", "passed"], "unstable (load or noise)"),
    (["skipped", "skipped", "skipped"], "skipped"),
    (["stale", "stale"], "collection problem (stale or malformed id)"),
    (["timeout", "timeout"], "undecidable (timeout)"),
    (["failed", "stale"], "environment problem"),
    ([], "not run"),
], ids=["real", "in-suite", "unstable", "skipped", "stale", "timeout", "mixed-with-stale", "no-runs"])
def test_the_verdict_applies_the_three_run_rule(statuses, verdict):
    runs = [runner.Run(1 if status == "failed" else 0, status, "log") for status in statuses]
    assert runner._verdict(runs) == verdict


def test_a_passing_run_makes_a_failure_no_real_failure():
    """Section 5: a test that passes at least once in the runs made is not called a real failure."""
    runs = [runner.Run(1, "failed", "a"), runner.Run(1, "failed", "b"), runner.Run(0, "passed", "c")]
    assert runner._verdict(runs) == "unstable (load or noise)"


def test_a_stale_node_id_is_no_failure():
    assert runner._run_status(4, "no tests ran in 0.01s\n")[0] == "stale"
    assert runner._run_status(5, "ERROR: not found: tests/test_x.py::gone\nno tests ran in 0.01s\n")[0] == "stale"


def test_a_skipped_run_carries_its_reason():
    status, message, _ = runner._run_status(0, "SKIPPED [1] tests/test_x.py:3: needs a POSIX permission bit\n"
                                               "1 skipped in 0.01s\n")
    assert (status, message) == ("skipped", "needs a POSIX permission bit")


def test_a_timing_failure_yields_its_measured_values():
    message = "AssertionError: fastest 5 runs took 0.512 s, at most 0.400 s"
    status, _, measurement = runner._run_status(1, f"FAILED tests/test_a.py::test_slow - {message}\n1 failed in 1.00s\n")
    assert (status, measurement) == ("failed", "0.512 s vs 0.400 s")


# ---------- preflight (Task 2) ----------

def test_preflight_names_a_repository_that_is_not_headrace(tmp_path):
    (tmp_path / "work").mkdir()
    checks = {check.name: check for check in runner._preflight(tmp_path / "empty", tmp_path / "work",
                                                               sys.executable, tmp_path / "work" / "logs" / "full.log",
                                                               will_run=False)}
    assert not checks["repository"].ok and checks["repository"].required
    assert "pyproject.toml" in checks["repository"].message


def test_preflight_refuses_the_external_commands_variable(tmp_path, monkeypatch):
    (tmp_path / "repo" / "tests").mkdir(parents=True)
    (tmp_path / "repo" / "pyproject.toml").write_text("[tool.pytest.ini_options]\n", encoding="utf-8")
    (tmp_path / "repo" / "tests" / "_timed.py").write_text("print()\n", encoding="utf-8")
    monkeypatch.setenv("HEADRACE_EXTERNAL_COMMANDS", "headrace")
    checks = {check.name: check for check in runner._preflight(
        tmp_path / "repo", tmp_path / "work", sys.executable, tmp_path / "work" / "logs" / "full.log",
        will_run=False)}
    assert not checks["external commands"].ok and checks["external commands"].required
    assert "unset it" in checks["external commands"].message


def test_a_work_directory_inside_the_repository_is_refused(tmp_path):
    with pytest.raises(runner.RunnerError, match="overlaps the repository"):
        runner._ensure_outside(tmp_path, tmp_path / "inside")
    runner._ensure_outside(tmp_path, tmp_path.parent / "outside")


def test_a_work_path_that_is_a_file_is_one_line_not_a_traceback(tmp_path):
    afile = _write(tmp_path / "work-file", "x")
    with pytest.raises(runner.RunnerError, match="cannot use --work"):
        runner._ensure_work(afile)


def test_preflight_refuses_an_existing_log_without_force(tmp_path):
    (tmp_path / "work" / "logs").mkdir(parents=True)
    log = _write(tmp_path / "work" / "logs" / "full.log", "1 passed in 0.01s\n")
    checks = {check.name: check for check in runner._preflight(tmp_path, tmp_path / "work", sys.executable, log,
                                                               will_run=False)}
    assert not checks["existing log"].ok
    checks = {check.name: check for check in runner._preflight(tmp_path, tmp_path / "work", sys.executable, log,
                                                               force=True, will_run=False)}
    assert checks["existing log"].ok


def test_preflight_stops_before_pytest_on_a_missing_dependency(tmp_path, monkeypatch):
    """Task 2: a missing pytest is one actionable line and a nonzero status, and no pytest process starts."""
    (tmp_path / "repo" / "tests").mkdir(parents=True)
    (tmp_path / "repo" / "pyproject.toml").write_text("[tool.pytest.ini_options]\n", encoding="utf-8")
    (tmp_path / "repo" / "tests" / "_timed.py").write_text("print()\n", encoding="utf-8")
    started = []
    monkeypatch.setattr(runner, "_run_pytest", lambda *a, **k: started.append(a))
    code = runner.main(["--repo", str(tmp_path / "repo"), "--work", str(tmp_path / "work"),
                        "--python", str(tmp_path / "no-such-python")])
    assert code == 2
    assert started == []


def test_the_runner_writes_only_under_the_work_directory(tmp_path):
    """A fresh work directory holds every artifact; the repository tree is not touched (tests/conftest.py holds
    the same rule for the whole suite)."""
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "pyproject.toml").write_text("[tool.pytest.ini_options]\ntestpaths = [\"tests\"]\n", encoding="utf-8")
    (repo / "tests" / "_timed.py").write_text("print()\n", encoding="utf-8")
    (repo / "tests" / "test_one.py").write_text("def test_one():\n    assert True\n", encoding="utf-8")
    # pytest itself writes __pycache__ into the repository it imports the tests from; the runner must add nothing
    def tree() -> list:
        return sorted(p.relative_to(repo).as_posix() for p in repo.rglob("*")
                      if "__pycache__" not in p.parts and ".pytest_cache" not in p.parts)

    before = tree()
    work = tmp_path / "work"
    log = runner._logs(work) / "full.log"
    code = runner._run_pytest(repo, work, log, sys.executable)
    artifacts = runner._build(repo, work, log, sys.executable)
    context = runner.Context(repo, work, log, sys.executable, [sys.executable, "-m", "pytest"], code, None,
                             artifacts)
    assert code == 0, "the run should complete with pytest exit 0"
    assert tree() == before
    assert runner._write_json(context).is_file() and runner._write_report(context).is_file()


# ---------- report (Task 3) ----------

def _context(tmp_path, liners=None):
    log = _write(tmp_path / "work" / "logs" / "full.log", LOG)
    work = tmp_path / "work"
    artifacts = runner.Artifacts(
        outcomes=runner._parse_failures(runner._lines(log)),
        files={"tests/test_a.py": 2, "tests/test_b.py": 1, "tests/test_c.py": 1, "tests/test_d.py": 1},
        failed_nodes=["tests/test_a.py::test_plain", "tests/test_a.py::test_slow",
                      "tests/test_b.py::test_param", "tests/test_c.py::test_setup", "tests/test_d.py"],
        timed_nodes=["tests/test_a.py::test_slow"],
        timed_failed=["tests/test_a.py::test_slow"],
        timed_unmatched=liners or [],
        summary_line="1 failed, 2 passed, 1 skipped in 12.34s",
        counts={"failed": 1, "passed": 2, "skipped": 1},
        duration=12.34,
    )
    return runner.Context(tmp_path, work, log, sys.executable, [sys.executable, "-m", "pytest"], 1, None, artifacts)


def test_the_report_holds_every_section_of_the_template(tmp_path):
    text = "\n".join(runner._report(_context(tmp_path)))
    for section in runner.REPORT_SECTIONS:
        assert section in text, section
    assert "1 failed, 2 passed, 1 skipped in 12.34s" in text
    assert "tests/test_a.py::test_slow" in text


def test_the_report_names_the_kinds_and_the_rerun_columns(tmp_path):
    context = _context(tmp_path)
    context.runs_per_test = 3
    context.verdicts = [runner.Verdict("tests/test_a.py::test_slow",
                                       [runner.Run(1, "failed", "a", "0.512 s vs 0.400 s"),
                                        runner.Run(0, "passed", "b"), runner.Run(0, "passed", "c")],
                                       "unstable (load or noise)")]
    text = "\n".join(runner._report(context))
    assert "| run1 | run2 | run3 |" in text
    assert "unstable (load or noise)" in text
    assert "0.512 s vs 0.400 s" in text
    assert "timing assertion" in text and "assertion (1)" not in text
    assert "collection error" in text


def test_the_report_is_byte_identical_over_the_same_artifacts(tmp_path):
    context = _context(tmp_path)
    first = runner._write_report(context).read_bytes()
    second = runner._write_report(context).read_bytes()
    assert first == second
    assert b"\r" not in first


def test_an_empty_failure_set_produces_a_valid_report(tmp_path):
    log = _write(tmp_path / "work" / "logs" / "empty.log", "5 passed in 1.00s\n")
    artifacts = runner.Artifacts([], {}, [], [], [], [], "5 passed in 1.00s", {"passed": 5}, 1.0)
    context = runner.Context(tmp_path, tmp_path / "work", log, sys.executable, [], 0, None, artifacts)
    text = "\n".join(runner._report(context))
    assert "| none | 0 | | |" in text
    assert "## Conclusion" in text


def test_the_json_has_no_timestamp_and_holds_the_counts(tmp_path):
    context = _context(tmp_path)
    path = runner._write_json(context)
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["schema"] == 2
    assert payload["counts"] == {"failed": 1, "passed": 2, "skipped": 1}
    assert "generated_at" not in payload


# ---------- the matrix cross-check (Task 8) ----------

def test_lane_logs_are_parsed_and_a_missing_directory_is_an_error(tmp_path):
    _write(tmp_path / "logs" / "py3.12.log", "FAILED tests/test_a.py::test_plain - assert 1 == 2\n1 failed in 3.00s\n")
    _write(tmp_path / "logs" / "ts3.12.log", "12 passed in 2.00s\n")
    lanes = runner._matrix_lanes(tmp_path / "logs")
    assert sorted(lanes) == ["py3.12", "ts3.12"]
    assert lanes["py3.12"].summary == "1 failed in 3.00s"
    assert [failure.node_id for failure in lanes["py3.12"].failures] == ["tests/test_a.py::test_plain"]
    assert lanes["ts3.12"].failures == []
    with pytest.raises(runner.RunnerError, match="is not a directory"):
        runner._matrix_lanes(tmp_path / "missing")


# ---------- Windows hardening (Task 7) ----------

def test_the_venv_interpreter_follows_the_platform(tmp_path):
    assert runner._venv_python(tmp_path, windows=True) == tmp_path / "Scripts" / "python.exe"
    assert runner._venv_python(tmp_path, windows=False) == tmp_path / "bin" / "python"


def test_a_long_node_id_becomes_a_short_name_without_a_separator():
    node_id = "tests/test_a.py::test_" + "x" * 200 + "[a/b c\\d]"
    name = runner._safe_name(node_id)
    assert len(name) <= 80 and all(character in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-"
                                   for character in name)
    assert runner._safe_name(node_id) == name, "the same node id must give the same name"


def test_a_windows_path_a_git_bash_user_typed_is_converted_or_kept(monkeypatch):
    """Outside Windows the path is returned as given, so the helper is safe to call everywhere."""
    monkeypatch.setattr(runner.os, "name", "posix")
    assert runner._windows_path(Path("/tmp/x")) == Path("/tmp/x")


def test_the_path_warning_is_quiet_below_the_windows_limit(tmp_path):
    assert runner._path_warnings(tmp_path, ["tests/test_a.py::test_slow"]) == []
