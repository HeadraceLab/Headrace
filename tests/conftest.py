"""Test isolation.

- Each test runs in its own temporary working directory with the environment variables this tool reads cleared (TOOL_ENV_VARS,
  the Git hook's HEADRACE_HOOK_LENIENT and HEADRACE_HOOKS_DIR included), so tests do not affect one another;
- When the test matrix runs the whole suite at a given parse isolation level, HEADRACE_TEST_PARSE_ISOLATION names the level
  (the developer's own HEADRACE_PARSE_ISOLATION is cleared like the other variables);
- The cache signing key is written to the session's temporary directory (HEADRACE_KEY_DIR), not to the real user cache directory;
- The process-wide tree-sitter worker handle is enabled again after each test: its circuit breaker (three failed requests
  in a row disable it until it is retried after HEADRACE_TREE_SITTER_RETRY_SECONDS) must not carry over from a test that makes it fail;
- At the end of the session the repository file tree is compared, and a test that creates any file in the repository fails the run.
- The run refuses to start when HEADRACE_EXTERNAL_COMMANDS is set (the design of the second opinion, D3.7): no host's
  consent to external commands may reach a test, so that the results of the reference repositories stay those of the
  built-in engine; a test that enables sets the variable for itself alone, and the stand-in provider it writes is the
  only program a test starts. The limits' variables are cleared like the others, and what the process holds of second
  opinions (the breaker, the budget, the remembered answers) is forgotten after each test.
- When HEADRACE_NO_TIMED=1 (set by scripts/test-matrix.sh in its lanes), the tests of measured time are deselected:
  tests/_timed.py decides which they are, and the matrix runs the same list alone after its lanes (MX-2). When
  HEADRACE_TIMED_RESULTS=1 (the matrix's runs alone), a line `timed-result<TAB><outcome><TAB><node id><TAB><skip
  reason>` per test is printed before pytest's last line: the matrix reads from it the failures to run again and the
  tests skipped for Linux.
"""
import os
import shutil
import sys
from pathlib import Path

import pytest

from _matrix_jobs import Matrix, _bashes
from _timed import NO_TIMED_ENV, RESULTS_ENV, alone_tests

ROOT = Path(__file__).resolve().parent.parent
SRC_PACKAGE = ROOT / "src" / "headrace"
MODE_ENV = "HEADRACE_PARSE_ISOLATION"
TOOL_ENV_VARS = ("HEADRACE_PROJECT", "HEADRACE_CONFIG", "HEADRACE_LANGUAGE",
                 "HEADRACE_AUTO_SENSING", MODE_ENV, "HEADRACE_PARSE_MEMORY_MB",
                 "HEADRACE_PARSE_TIMEOUT", "HEADRACE_TREE_SITTER_MAX_KB", "HEADRACE_TREE_SITTER_TIMEOUT",
                 "HEADRACE_TREE_SITTER_MEMORY_MB", "HEADRACE_TREE_SITTER_STARTUP_TIMEOUT",
                 "HEADRACE_TREE_SITTER_RETRY_SECONDS", "HEADRACE_TREE_SITTER_WORKERS", "HEADRACE_HOOK_LENIENT",
                 "HEADRACE_HOOKS_DIR", "HEADRACE_PLAIN", "HEADRACE_SECOND_OPINION_TIMEOUT",
                 "HEADRACE_SECOND_OPINION_MEMORY_MB", "HEADRACE_SECOND_OPINION_MAX_KB", "HEADRACE_SECOND_OPINION_BUDGET",
                 "HEADRACE_STRUCTURED_RESULTS", "HEADRACE_GIT_TIMEOUT", "HEADRACE_EXTERNAL_COMMANDS")
# The host's consent to external commands: never set when a test run starts (pytest_configure), and cleared with the
# others before each test, so that a test that set it without monkeypatch enables nothing for the next
EXTERNAL_COMMANDS_ENV = TOOL_ENV_VARS[-1]
# Variable through which the test matrix names the parse isolation level: before each test, MODE_ENV is set to its value (subprocesses started by tests inherit it as usual)
MATRIX_MODE_ENV = "HEADRACE_TEST_PARSE_ISOLATION"
MATRIX_MODES = ("off", "suspicious", "all")
# Artifacts of the interpreter and build tools do not count as test pollution
IGNORED_PARTS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "build", "dist", "htmlcov"}


def _repo_tree():
    found = set()
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in IGNORED_PARTS and not d.endswith(".egg-info")]
        rel = Path(dirpath).relative_to(ROOT)
        for name in dirnames + filenames:
            if name == ".coverage" or name.startswith(".coverage."):
                continue
            found.add((rel / name).as_posix())
    return found


def _matrix_mode():
    """The level named by the test matrix; None when none is named (the default level is used)"""
    return os.environ.get(MATRIX_MODE_ENV, "").strip().lower() or None


def pytest_configure(config):
    mode = _matrix_mode()
    if mode is not None and mode not in MATRIX_MODES:
        raise pytest.UsageError(f"{MATRIX_MODE_ENV} must be off, suspicious or all: {os.environ[MATRIX_MODE_ENV]!r}")
    config._outer_parse_mode = os.environ.get(MODE_ENV)
    if EXTERNAL_COMMANDS_ENV in os.environ:
        raise pytest.UsageError(f"{EXTERNAL_COMMANDS_ENV} is set: the tests run on a host that has enabled no external "
                                "command; unset it (a test that enables sets it for itself)")


def pytest_collection_modifyitems(config, items):
    """Under HEADRACE_NO_TIMED=1, leave out the tests tests/_timed.py names (parameters fold into their function):
    those that measure, and those its table names in the file (by the file's path in the repository)"""
    if os.environ.get(NO_TIMED_ENV) != "1":
        return
    timed_by_file = {}

    def timed(item):
        path = getattr(item, "path", None)
        name = getattr(item, "originalname", None)
        if path is None or name is None or path.suffix != ".py":
            return False
        if path not in timed_by_file:
            resolved = path.resolve()
            relative = resolved.relative_to(ROOT).as_posix() if ROOT in resolved.parents else ""
            timed_by_file[path] = alone_tests(relative, path.read_text(encoding="utf-8"))
        cls = getattr(item, "cls", None)
        return (f"{cls.__name__}::{name}" if cls is not None else name) in timed_by_file[path]
    left_out = [item for item in items if timed(item)]
    if left_out:
        config.hook.pytest_deselected(items=left_out)
        gone = {id(item) for item in left_out}
        items[:] = [item for item in items if id(item) not in gone]


_RESULTS = {}  # node id: [outcome, skip reason] of this run, kept under HEADRACE_TIMED_RESULTS=1


def pytest_runtest_logreport(report):
    if os.environ.get(RESULTS_ENV) != "1":
        return
    entry = _RESULTS.setdefault(report.nodeid, ["passed", ""])
    if report.skipped and entry[0] == "passed":
        if hasattr(report, "wasxfail"):
            entry[0] = "xfailed"
        else:
            longrepr = report.longrepr
            reason = longrepr[2] if isinstance(longrepr, tuple) and len(longrepr) == 3 else str(longrepr)
            entry[:] = ["skipped", reason[len("Skipped: "):] if reason.startswith("Skipped: ") else reason]
    elif report.failed:
        entry[:] = ["failed" if report.when == "call" else "error", ""]


def _print_results(terminalreporter):
    for node_id, (outcome, reason) in _RESULTS.items():
        terminalreporter.write_line(f"timed-result\t{outcome}\t{node_id}\t{reason}")


def pytest_terminal_summary(terminalreporter):
    """Report the parse isolation level used for this run; if MODE_ENV is set locally but the test matrix variable is not, say it was ignored"""
    _print_results(terminalreporter)
    mode = _matrix_mode()
    outer = getattr(terminalreporter.config, "_outer_parse_mode", None)
    if mode is not None:
        terminalreporter.write_line(f"Parse isolation level: {mode} ({MATRIX_MODE_ENV})")
    elif outer is not None:
        terminalreporter.write_line(f"Ignored the local {MODE_ENV}={outer!r}; tests ran at the default level. "
                                    f"To run the whole suite at a given level, set {MATRIX_MODE_ENV}", yellow=True)


def pytest_sessionstart(session):
    session.config._repo_tree_before = _repo_tree()


def pytest_sessionfinish(session, exitstatus):
    before = getattr(session.config, "_repo_tree_before", None)
    if before is None:
        return
    created = sorted(_repo_tree() - before)
    if created:
        reporter = session.config.pluginmanager.get_plugin("terminalreporter")
        message = "Tests created files in the repository (tests must write only to temporary directories):\n  " + "\n  ".join(created)
        if reporter:
            reporter.write_line(message, red=True)
        else:
            print(message)
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


@pytest.fixture(autouse=True, scope="session")
def _cache_key_dir(tmp_path_factory):
    """Write the cache signing key to the session's temporary directory, not to the real user cache directory (subprocesses inherit it through the environment)"""
    saved = os.environ.get("HEADRACE_KEY_DIR")
    os.environ["HEADRACE_KEY_DIR"] = str(tmp_path_factory.mktemp("cache-key"))
    yield
    if saved is None:
        os.environ.pop("HEADRACE_KEY_DIR", None)
    else:
        os.environ["HEADRACE_KEY_DIR"] = saved


@pytest.fixture(autouse=True)
def _isolated(tmp_path_factory, monkeypatch):
    for var in TOOL_ENV_VARS:
        monkeypatch.delenv(var, raising=False)
    mode = _matrix_mode()
    if mode is not None:
        monkeypatch.setenv(MODE_ENV, mode)
    monkeypatch.chdir(tmp_path_factory.mktemp("cwd"))
    # The strict mode of line K4: a model's exception that no text causes is raised by the load, not refused
    # (repository_files.UNPARSED_RAISES; the lead's ruling of 2026-12-19 on work order K4)
    try:
        from headrace import repository_files
    except ImportError:  # the probe runs, where the package is not importable
        repository_files = None
    if repository_files is not None:
        monkeypatch.setattr(repository_files, "UNPARSED_RAISES", True)
    yield
    ts_worker = sys.modules.get("headrace.ts_worker")  # loaded only by tests that use it; not importable in the probe runs
    if ts_worker is not None and ts_worker._global_worker is not None:
        ts_worker._global_worker.reset_failures()
    opinion_host = sys.modules.get("headrace.core_second_opinion_host")  # loaded only where an opinion is named
    if opinion_host is not None:
        opinion_host.reset()


@pytest.fixture
def sample_project(tmp_path):
    """A real code sample: a temporary copy of this package's source."""
    dest = tmp_path / "sample"
    shutil.copytree(SRC_PACKAGE, dest / "headrace", ignore=shutil.ignore_patterns("__pycache__"))
    return dest


@pytest.fixture
def fake_language(monkeypatch):
    """The language "zig" for .zig files, through monkeypatched extension tables (languages.EXTENSION_MAP and
    tree_sitter_parser.LANGUAGE_MAP): its files are scanned and checked in a project of that language, and no check
    covers it, so every check lists its "(not checked for zig)" note"""
    from _fake_language import FAKE_LANGUAGE, know_it  # here: a toy project of the tests copies this file alone
    know_it(monkeypatch)
    return FAKE_LANGUAGE


@pytest.fixture(params=_bashes())
def matrix(request, tmp_path):
    """The toy matrix of tests/_matrix_jobs.py (scripts/test-matrix.sh with stand-ins on PATH): once per bash found,
    none where there is no bash; what it started is ended after the test. A test module that defines a fixture of
    this name uses its own."""
    started = Matrix(tmp_path, request.param)
    try:
        yield started
    finally:
        started.end_all()
