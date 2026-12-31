"""Review round 9, R6: test isolation must also clear the three parse isolation environment variables.

tests/conftest.py used to clear only 4 variables: when a developer had set something like
HEADRACE_PARSE_MEMORY_MB=1 locally, the parse isolation tests failed, and with HEADRACE_PARSE_ISOLATION=off set
locally, the whole suite silently ran at the off level and the default level went untested. Now all three
variables are cleared before every test.

When the test matrix runs the whole suite per level, the level is given by the dedicated
HEADRACE_TEST_PARSE_ISOLATION: before every test, HEADRACE_PARSE_ISOLATION is set to this value (subprocesses inherit
it as usual); an invalid value is reported straight away as a usage error.

Here a temporary probe test runs in a subprocess, with tests/conftest.py loaded as a plugin (-p conftest), to see
the actual values of the environment variables when a test starts.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
WATCHED = ("HEADRACE_PARSE_ISOLATION", "HEADRACE_PARSE_MEMORY_MB", "HEADRACE_PARSE_TIMEOUT",
           "HEADRACE_PROJECT", "HEADRACE_CONFIG", "HEADRACE_LANGUAGE", "HEADRACE_AUTO_SENSING")
MATRIX_ENV = "HEADRACE_TEST_PARSE_ISOLATION"
PROBE = """
import json, os, subprocess, sys
WATCHED = %r

def test_probe():
    child = subprocess.run([sys.executable, "-c", "import os; print(os.environ.get('HEADRACE_PARSE_ISOLATION'))"],
                           capture_output=True, text=True)
    seen = {name: os.environ.get(name) for name in WATCHED}
    seen["child"] = child.stdout.strip()
    print("PROBE=" + json.dumps(seen))
""" % (WATCHED,)

DEVELOPER_SETTINGS = {
    "HEADRACE_PARSE_ISOLATION": "off",
    "HEADRACE_PARSE_MEMORY_MB": "1",
    "HEADRACE_PARSE_TIMEOUT": "0.001",
    "HEADRACE_LANGUAGE": "go",
}


def run_probe(tmp_path, **env_overrides):
    work = tmp_path / "probe"
    work.mkdir()
    (work / "test_probe.py").write_text(PROBE, encoding="utf-8")
    (work / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in WATCHED and k != MATRIX_ENV}
    env.update(env_overrides)
    env["PYTHONPATH"] = str(TESTS_DIR) + os.pathsep + env.get("PYTHONPATH", "")
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-s", "-p", "no:cacheprovider", "-p", "conftest",
         "-c", str(work / "pytest.ini"), "--rootdir", str(work), str(work / "test_probe.py")],
        cwd=work, capture_output=True, text=True, env=env, timeout=120)
    seen = None
    for line in done.stdout.splitlines():
        if line.startswith("PROBE="):
            seen = json.loads(line[len("PROBE="):])
    return done, seen


def test_developer_settings_are_cleared(tmp_path):
    done, seen = run_probe(tmp_path, **DEVELOPER_SETTINGS)
    assert done.returncode == 0, done.stdout + done.stderr
    assert seen == {**{name: None for name in WATCHED}, "child": "None"}


def test_ignored_mode_is_reported(tmp_path):
    """A level set locally without the test matrix variable: the end of the run notes that it was ignored, so
    nobody assumes the whole suite ran at the off level"""
    done, _ = run_probe(tmp_path, **DEVELOPER_SETTINGS)
    assert "HEADRACE_PARSE_ISOLATION" in done.stdout and MATRIX_ENV in done.stdout
    assert done.stdout.strip().splitlines()[-1].startswith("1 passed"), "the last line is still pytest's summary"


def test_nothing_extra_is_printed_by_default(tmp_path):
    done, _ = run_probe(tmp_path)
    assert MATRIX_ENV not in done.stdout


def test_matrix_mode_applies_to_every_test(tmp_path):
    for mode in ("off", "suspicious", "all"):
        sub = tmp_path / mode
        sub.mkdir()
        done, seen = run_probe(sub, **DEVELOPER_SETTINGS, **{MATRIX_ENV: mode})
        assert done.returncode == 0, done.stdout + done.stderr
        assert seen["HEADRACE_PARSE_ISOLATION"] == mode
        assert seen["child"] == mode, "subprocesses started by tests inherit the same level"
        assert seen["HEADRACE_PARSE_MEMORY_MB"] is None
        assert seen["HEADRACE_PARSE_TIMEOUT"] is None
        assert f"{MATRIX_ENV}" in done.stdout and mode in done.stdout, "the end of the run states the level used"


def test_invalid_matrix_mode_is_a_usage_error(tmp_path):
    done, seen = run_probe(tmp_path, **{MATRIX_ENV: "sometimes"})
    assert done.returncode != 0 and seen is None
    assert MATRIX_ENV in done.stdout + done.stderr
