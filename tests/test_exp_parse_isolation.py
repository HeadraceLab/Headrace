"""Experiment: suspicious source is first trial-parsed in a subprocess with resource limits (HEADRACE_PARSE_ISOLATION).

The CPython parser itself has a few kinds of pathological cost that a large-stack thread cannot stop: very long dotted names (import a.b.b…) take memory quadratic in the number of segments,
before 3.12 a single f-string with very many replacement fields takes quadratic time, and on 3.10 deep nesting overflows the stack. Three levels:
- off: no isolation (the status quo);
- suspicious: when a cheap pre-screen flags source as suspicious (very large, very long dotted names, or before 3.12 very many braces), it is first trial-parsed in a subprocess;
  if the subprocess exceeds its memory or time limit or crashes, the result is a parse_error; only on success is it parsed in this process;
- all: every parse is first trial-parsed in a subprocess.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import parse_isolation as iso
from headrace import utils
from headrace.core import CoreChecker

SRC = str(Path(__file__).resolve().parents[1] / "src")
DOTTED = "import a" + ".b" * 40000 + "\n"          # 80 KB; takes about 1.8 GB of memory without isolation


@pytest.fixture(autouse=True)
def fresh_isolation_state(monkeypatch):
    """Each test starts from a clean state: the cached subprocess self-check and the record of issued warnings must not carry over between tests (otherwise results depend on execution order)"""
    monkeypatch.setattr(iso, "_child_check", None)
    monkeypatch.setattr(iso, "_warned", set())


@pytest.fixture
def mode(monkeypatch):
    def set_mode(value):
        monkeypatch.setenv(iso.MODE_ENV, value)
    return set_mode


# ---------- Options ----------

@pytest.mark.parametrize("value, expected", [("off", "off"), ("suspicious", "suspicious"), ("all", "all"),
                                             (" ALL ", "all"), ("", iso.DEFAULT_MODE)])
def test_mode_values(mode, value, expected):
    mode(value)
    assert iso.current_mode() == expected


def test_unknown_mode_warns_and_uses_default(mode, caplog):
    import logging
    mode("paranoid")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert iso.current_mode() == iso.DEFAULT_MODE
    assert any(iso.MODE_ENV in r.getMessage() for r in caplog.records)


def test_limits_come_from_environment(monkeypatch):
    monkeypatch.setenv(iso.MEMORY_ENV, "300")
    monkeypatch.setenv(iso.TIMEOUT_ENV, "2.5")
    assert iso.isolation_memory_limit_bytes() == 300 * 1024 * 1024 and iso.isolation_timeout_seconds() == 2.5


@pytest.mark.parametrize("value", ["0", "-5", "abc", "nan"])
def test_bad_limits_fall_back_to_defaults(monkeypatch, value):
    monkeypatch.setenv(iso.MEMORY_ENV, value)
    monkeypatch.setenv(iso.TIMEOUT_ENV, value)
    assert iso.isolation_memory_limit_bytes() == iso.DEFAULT_MEMORY_MB * 1024 * 1024
    assert iso.isolation_timeout_seconds() == iso.DEFAULT_TIMEOUT


# ---------- Pre-screen ----------

@pytest.mark.parametrize("source", [
    "import os.path\nfrom a.b.c import d\nx = self.foo.bar.baz()\n",
    'x = f"{a}{b}{c}"\n' * 100,
    "def f():\n    return 1\n" * 1000,
])
def test_ordinary_source_is_not_suspicious(source):
    assert iso.looks_expensive(source) is False


def test_huge_source_is_suspicious():
    assert iso.looks_expensive("x = 1\n" * (iso.ISOLATE_ABOVE_CHARS // 6 + 1)) is True


# Measured (3.12): a 40,000-segment import chain takes about 1.77 GB of memory, and so does the backslash-continuation form; attribute chains in expressions do not take quadratic memory
# (about 18 MB for 40,000 segments, about 90 MB for 200,000; from 3.11 on, deeper chains parsed in this process hit the recursion limit and quickly raise RecursionError, so memory stays bounded)
@pytest.mark.parametrize("source", [
    "import a" + ".b" * 300 + "\n",
    "from a" + ".b" * 300 + " import c\n",
    "import a" + " . b" * 300 + "\n",
    "import a" + ".\\\nb" * 300 + "\n",                      # backslash continuation
    "def f():\n    if x: import a" + ".b" * 300 + "\n",       # indented, after a colon
    "x = 1; from a" + ".b" * 300 + " import c\n",              # after a semicolon
    "from.a" + ".b" * 300 + " import c\n",                      # a dot directly after from
], ids=["import", "from", "spaces", "backslash", "indented-after-colon", "after-semicolon", "from-dot"])
def test_long_dotted_import_is_suspicious(source):
    assert iso.looks_expensive(source) is True


@pytest.mark.parametrize("source", [
    "x = a" + ".b" * 3000 + "\n",                               # attribute chains in expressions do not take quadratic memory (deeper ones hit the recursion limit and fail fast)
    "# " + "word. " * 50000 + "\n",                             # a comment full of periods
    "s = '" + "a." * 3000 + "'\n",                              # a string
    "def f(): yield from a" + ".b" * 3000 + "\n",               # yield from is not an import
], ids=["attribute-chain", "comment", "string", "yield-from"])
def test_non_import_dots_are_not_suspicious(source):
    assert iso.looks_expensive(source) is False


@pytest.mark.skipif(sys.version_info >= (3, 12), reason="from 3.12 on, f-string parsing is no longer quadratic")
def test_many_braces_are_suspicious_before_312():
    assert iso.looks_expensive("x = f'" + "{a}" * (iso.MAX_BRACES_BEFORE_312 + 1) + "'\n") is True


def test_prescreen_is_linear_on_pathological_text():
    import time
    text = ("import a" + ".b" * 255 + "\n") * 1500 + "x = 1\n"   # every import is one segment short, so all of them must be counted
    start = time.perf_counter()
    iso.looks_expensive(text)
    assert time.perf_counter() - start < 0.5
    assert iso._has_long_import(text) is False      # not rejected by the dot-count rule (the 2 MB estimate exceeds the 1 MB budget, so it is rejected by the budget)


def test_prescreen_is_cheap_on_ordinary_code():
    """Ordinary code with tens of thousands of dots is prescreened in linear time and at a small part of the cost of
    parsing it: four times the module in at most 8 times the time (twenty calls a run, the baseline counted as at least
    100 ms), and one prescreen of the larger module in at most half the time of ast.parse of it; both measured through
    tests/_timing.py, the two measurements of a comparison taken in turn. Both modules stay under
    ISOLATE_ABOVE_CHARS (above it the prescreen answers by the length alone), the larger just under it, where the
    prescreen costs the most. Mutants: a scan quadratic in the length, a prescreen that tokenizes the source"""
    import ast
    from _timing import in_turn
    unit = ("import os.path\nfrom a.b.c import d\n\n\nclass A:\n    def f(self):\n"
            "        return self.x.y.z(a.b, c.d) + 1  # comment.\n")
    small, large = unit * 2250, unit * 9000         # about 260 KB and 1,035 KB
    assert len(large) < iso.ISOLATE_ABOVE_CHARS
    assert iso.looks_expensive(small) is False and iso.looks_expensive(large) is False

    def calls(text):
        return lambda: [iso.looks_expensive(text) for _ in range(20)]
    took_small, took_large = in_turn(calls(small), calls(large))
    assert took_large < 8 * max(took_small, 0.1), (took_small, took_large)
    prescreen, parse = in_turn(lambda: iso.looks_expensive(large), lambda: ast.parse(large))
    assert prescreen < parse / 2, (prescreen, parse)


# ---------- Trial parse ----------

def test_off_never_spawns(mode, monkeypatch):
    mode("off")
    monkeypatch.setattr(iso.subprocess, "Popen", lambda *a, **k: pytest.fail("off must not start a subprocess"))
    assert utils.parse_python_ast(DOTTED[:2000] + "\n").body


def test_suspicious_rejects_quadratic_dotted_import(mode, monkeypatch, tmp_path):
    mode("suspicious")
    monkeypatch.setenv(iso.MEMORY_ENV, "300")
    with pytest.raises(MemoryError, match="code too complex"):
        utils.parse_python_ast(DOTTED, "z.py")
    result = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None).check_new_code("pkg/z.py", DOTTED, {"files": []})
    errors = [v for v in result.violations if v.severity == "error"]
    assert [v.type for v in errors] == ["parse_error"] and "code too complex" in errors[0].message


def test_timeout_is_a_parse_error(mode, monkeypatch):
    import time
    mode("all")
    monkeypatch.setenv(iso.TIMEOUT_ENV, "0.3")
    monkeypatch.setattr(iso, "CHILD_SCRIPT", "import time; time.sleep(30)")
    start = time.monotonic()
    with pytest.raises(MemoryError, match="0.3 seconds"):
        utils.parse_python_ast("x = 1\n", "z.py")
    assert time.monotonic() - start < 5           # the subprocess is terminated when time is up, without waiting for it to finish


def test_killed_child_is_a_parse_error(mode, monkeypatch):
    """The subprocess is terminated by a signal (for example killed by the system when out of memory). Simulated with SIGKILL, which does not trigger a macOS crash report"""
    mode("all")
    monkeypatch.setattr(iso, "CHILD_SCRIPT", "import os, signal; os.kill(os.getpid(), signal.SIGKILL)")
    with pytest.raises(MemoryError, match="signal 9"):
        utils.parse_python_ast("x = 1\n", "z.py")


def test_deep_nesting_does_not_crash_the_child(mode):
    """On 3.10 the subprocess also uses a large-stack thread, so deep nesting does not segfault; from 3.11 on the interpreter raises RecursionError"""
    mode("all")
    deep = "x = 1" + " + 1" * 200000 + "\n"
    if sys.version_info >= (3, 11):
        with pytest.raises((MemoryError, RecursionError)):
            utils.parse_python_ast(deep, "z.py")
    else:
        assert utils.parse_python_ast(deep, "z.py").body


def test_syntax_error_keeps_its_own_message(mode):
    mode("all")
    with pytest.raises(SyntaxError) as info:
        utils.parse_python_ast("x = 1\ndef broken(:\n", "z.py")
    assert info.value.lineno == 2


def test_all_mode_gives_the_same_tree(mode):
    import ast
    mode("all")
    source = "import os\n\n\nclass A:\n    def f(self, x=1):\n        return x + 1\n"
    assert ast.dump(utils.parse_python_ast(source, "m.py")) == ast.dump(ast.parse(source, "m.py"))


def test_spawn_failure_falls_back_to_in_process(mode, monkeypatch):
    mode("all")
    def refuse(*args, **kwargs):
        raise OSError("cannot create a process")
    monkeypatch.setattr(iso.subprocess, "Popen", refuse)
    assert utils.parse_python_ast("x = 1\n", "m.py").body


def test_non_utf8_safe_source(mode):
    mode("all")
    # CJK fixture: multi-byte identifiers, strings and comments must survive the trip to the isolated parser and back
    tree = utils.parse_python_ast("名字 = '值'  # 中文\nx = '\\udcff'\n", "m.py")
    assert tree.body[0].targets[0].id == "名字"


# ---------- End to end: the MCP server survives pathological input ----------

def test_mcp_server_survives_quadratic_import(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "pre_flight_check", "arguments": {"file_path": "pkg/z.py", "code": DOTTED}}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
    ]
    env = {k: v for k, v in os.environ.items() if not k.startswith("HEADRACE_")}
    env.update(PYTHONPATH=SRC, HEADRACE_PROJECT=str(root), **{iso.MODE_ENV: "suspicious", iso.MEMORY_ENV: "300"})
    child = subprocess.run([sys.executable, "-c", "from headrace.mcp_server import main; main()"],
                           input="".join(json.dumps(r) + "\n" for r in requests), capture_output=True, text=True,
                           env=env, timeout=300)
    assert child.returncode == 0, child.stderr[-2000:]
    replies = [json.loads(line) for line in child.stdout.splitlines() if line.strip()]
    assert [r.get("id") for r in replies] == [1, 2, 3]
    gate = json.loads(replies[1]["result"]["content"][0]["text"])
    assert gate["go_ahead"] is False and "code too complex" in json.dumps(gate, ensure_ascii=False)


# ---------- Basis for the defaults (measured 2026-10-22: 7 real codebases, 2,466 Python files) ----------
# The slowest single-file parse took 55 ms (numpy test_multiarray.py, 432 KB), the largest file was 561 KB (pandas frame.py),
# and none exceeded 1 MB. The dotted-name and brace rules never fired on real code.

def test_default_timeout_is_short_but_far_above_real_code():
    assert iso.DEFAULT_TIMEOUT == 5.0                 # before 3.12 a 600,000-character f-string is rejected within the time limit instead of being parsed twice at length
    assert iso.DEFAULT_TIMEOUT >= 50 * 0.055          # more than 50 times the margin over the slowest real file


def test_size_trigger_skips_the_largest_real_files():
    assert iso.ISOLATE_ABOVE_CHARS == 1024 * 1024     # trial parses no longer fire on real codebases (at 256 KB, 7 files in numpy and pandas fired)
    assert iso.ISOLATE_ABOVE_CHARS > 561 * 1024


# ---------- Issues found by the independent verification of cbee87f ----------

def test_prescreen_linear_with_many_imports_on_one_line():
    """A1: many semicolon-separated imports on one line; scanning to the end of the line for each is quadratic, so each logical line must be scanned only once"""
    import time
    text = "# " + "." * 300 + "\n" + "import a;" * 60000 + "\n"
    start = time.perf_counter()
    iso.looks_expensive(text)
    assert time.perf_counter() - start < 0.5


def test_long_dotted_import_is_rejected_without_a_subprocess(mode, monkeypatch):
    """A2: a name in an import statement with more than DOTTED_SEGMENTS segments is judged too complex outright: the cost grows quadratically,
    and if the subprocess "succeeds" within its memory limit, parsing again in this process would still take a lot of memory"""
    mode("suspicious")
    monkeypatch.setattr(iso.subprocess, "Popen", lambda *a, **k: pytest.fail("must not start a subprocess"))
    with pytest.raises(MemoryError, match="import statement"):
        utils.parse_python_ast("import a" + ".b" * 300 + "\n", "z.py")


def test_off_mode_stays_identical_to_no_isolation(mode):
    """off is the control group: exactly the same as without this feature, so long imports are parsed as usual"""
    mode("off")
    assert utils.parse_python_ast("from a" + ".b" * 300 + " import c\n", "z.py").body


def test_default_memory_limit_is_below_the_known_threat():
    # A 40,000-segment import chain takes about 1.77 GB; a 4 MB data-table module takes about 165 MB
    assert iso.DEFAULT_MEMORY_MB == 1024


def test_interrupted_trial_kills_the_child(mode, monkeypatch):
    """B1: when the parent process is interrupted while waiting (KeyboardInterrupt and the like), the subprocess must be terminated and reaped"""
    mode("all")
    monkeypatch.setattr(iso, "CHILD_SCRIPT", "import time; time.sleep(30)")
    started = []
    real_popen = iso.subprocess.Popen

    def recording_popen(*args, **kwargs):
        proc = real_popen(*args, **kwargs)
        started.append(proc)
        return proc
    monkeypatch.setattr(iso.subprocess, "Popen", recording_popen)
    monkeypatch.setattr(iso, "_python_child_works", lambda: True)

    def interrupt(pid):
        raise KeyboardInterrupt
    monkeypatch.setattr(iso, "_resident_bytes", interrupt)
    with pytest.raises(KeyboardInterrupt):
        utils.parse_python_ast("x = 1\n", "z.py")
    assert started and started[-1].poll() is not None, "the subprocess is still running"


@pytest.mark.skipif(sys.platform == "win32", reason="uses POSIX echo/false to pose as the interpreter")
@pytest.mark.parametrize("fake", ["/bin/echo", "/usr/bin/false"])
def test_non_python_executable_falls_back_to_in_process(mode, monkeypatch, caplog, fake):
    """B2: when sys.executable is not a Python interpreter (PyInstaller bundles, embedded interpreters), it must neither silently let everything through nor flag everything:
    after the self-check fails, warn once and parse directly"""
    import logging
    if not Path(fake).exists():
        pytest.skip(f"no {fake}")
    mode("all")
    monkeypatch.setattr(iso, "_child_check", None)
    monkeypatch.setattr(iso, "_warned", set())
    monkeypatch.setattr(sys, "executable", fake)
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert utils.parse_python_ast("x = 1\n", "z.py").body
    assert any("parsing directly" in r.getMessage() for r in caplog.records)


def test_transient_spawn_failure_does_not_disable_isolation(mode, monkeypatch):
    """A temporary failure to create a process (for example the process limit is briefly reached) must not disable isolation for the life of the process:
    only the definite conclusion "the subprocess ran but is not Python" is cached"""
    import errno
    mode("all")
    monkeypatch.setattr(iso, "_child_check", None)
    real = iso.subprocess.Popen
    calls = {"n": 0}

    def flaky(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError(errno.EAGAIN, "cannot create a process right now")
        return real(*args, **kwargs)
    monkeypatch.setattr(iso.subprocess, "Popen", flaky)
    assert utils.parse_python_ast("x = 1\n", "z.py").body       # this time it cannot start: parse directly
    monkeypatch.setattr(iso, "CHILD_SCRIPT", "import os, signal; os.kill(os.getpid(), signal.SIGKILL)")
    with pytest.raises(MemoryError, match="signal 9"):
        utils.parse_python_ast("x = 1\n", "z.py")                # later it can start: isolation works as usual
