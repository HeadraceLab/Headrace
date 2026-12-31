"""D9: the command line's output is safe on every stream encoding.

- Every `--format json` output (`check`, `report`, `rules check`, `trend`) is ASCII-only JSON: a character outside
  ASCII is written as a \\u escape, so the bytes are the same whatever the stream's encoding, and parsing them gives
  back the original text (file names, messages, the emoji of the summary).
- Text output never fails on a character the stream cannot encode: stdout and stderr use errors="replace" on every
  platform (outside Windows the stream's own encoding is kept, on Windows UTF-8), so the command prints its report
  and exits by its verdict.
"""
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import cli

SRC = Path(__file__).resolve().parent.parent / "src"
CAFE = "src/café_\u6a21\u5757.py"
PAGE = "src/views/\u9875\u9762.py"
RULES = """layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: [repositories]
  - name: repositories
    pattern: "src/repositories/**"
    forbidden_dependencies: []
  - name: \u89c6\u56fe
    pattern: "src/\u89c6\u56fe/**"
    forbidden_dependencies: []
"""


def _project(root: Path) -> Path:
    """A project with non-ASCII file names and messages: CAFE passes with a naming warning (Bad\u540d\u5b57), PAGE breaks the
    layer rule (views -> repositories), and the rules file names a pattern that matches no file (src/\u89c6\u56fe/**)"""
    root.mkdir()
    (root / "pyproject.toml").write_text('[project]\nname = "x"\n', encoding="utf-8")
    (root / "src" / "views").mkdir(parents=True)
    (root / "src" / "repositories").mkdir(parents=True)
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    (root / CAFE).write_text("def Bad\u540d\u5b57(value):\n    return value\n", encoding="utf-8")
    (root / "src" / "repositories" / "repo.py").write_text("def get_user():\n    return 1\n", encoding="utf-8")
    (root / PAGE).write_text("from src.repositories.repo import get_user\n\n\n"
                             "def render():\n    return get_user()\n", encoding="utf-8")
    return root


def run_cli(cwd: Path, *args: str, encoding: str = None) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC) + os.pathsep + env.get("PYTHONPATH", "")
    env.pop("PYTHONUTF8", None)
    if encoding is None:
        env.pop("PYTHONIOENCODING", None)
    else:
        env["PYTHONIOENCODING"] = encoding
    return subprocess.run([sys.executable, "-m", "headrace.cli", *args], cwd=str(cwd),
                          capture_output=True, timeout=180, env=env)


@pytest.fixture
def project(tmp_path):
    return _project(tmp_path / "proj")


def _json(proc: subprocess.CompletedProcess):
    assert proc.stdout.isascii(), proc.stdout[:400]
    return json.loads(proc.stdout.decode("ascii"))


# -- --format json: ASCII-only, and the same data -------------------------------------------------------------------

def test_check_directory_json_is_ascii_and_keeps_the_text(project):
    proc = run_cli(project, "check", ".", "--format", "json")
    assert proc.returncode == 1, proc.stderr
    data = _json(proc)
    assert data["summary"].startswith("❌")
    files = {v["file"] for v in data["violations"]}
    assert {CAFE, PAGE} <= files
    assert "function name 'Bad\u540d\u5b57' does not follow the naming convention" in [v["message"] for v in data["violations"]]
    assert {entry["file"] for entry in data["files"]} >= {CAFE, PAGE}


def test_check_single_file_json_is_ascii_and_keeps_the_text(project):
    proc = run_cli(project, "check", CAFE, "--format", "json")
    assert proc.returncode == 0, proc.stderr
    data = _json(proc)
    assert data["file"] == CAFE
    assert data["summary"].startswith("✅")
    assert data["violations"][0]["file"] == CAFE


def test_report_json_is_ascii_on_stdout_and_in_the_output_file(project):
    proc = run_cli(project, "report", ".", "--format", "json")
    assert proc.returncode == 0, proc.stderr
    data = _json(proc)
    assert {entry["file"] for entry in data["files"]} >= {CAFE, PAGE}
    out = project / "out" / "report.json"
    written = run_cli(project, "report", ".", "--format", "json", "--output", str(out))
    assert written.returncode == 0, written.stderr
    raw = out.read_bytes()
    assert raw.isascii()
    assert json.loads(raw.decode("ascii")) == data


def test_rules_check_json_is_ascii_and_keeps_the_text(project):
    proc = run_cli(project, "rules", "check", "--format", "json")
    data = _json(proc)
    assert any("'src/\u89c6\u56fe/**'" in finding["message"] for finding in data)


def test_trend_json_is_ascii_and_keeps_the_text(project):
    assert run_cli(project, "check", ".").returncode == 1
    proc = run_cli(project, "trend", "--format", "json")
    assert proc.returncode == 0, proc.stderr
    data = _json(proc)
    assert data[-1]["largest_file"] == PAGE


@pytest.mark.parametrize("args", [("check", ".", "--format", "json"), ("check", CAFE, "--format", "json"),
                                  ("report", ".", "--format", "json"), ("rules", "check", "--format", "json")])
@pytest.mark.parametrize("encoding", ["gbk", "ascii", "latin-1"])
def test_json_bytes_do_not_depend_on_the_stream_encoding(project, args, encoding):
    plain = run_cli(project, *args)
    other = run_cli(project, *args, encoding=encoding)
    assert other.returncode == plain.returncode
    assert other.stdout == plain.stdout
    assert plain.stdout.isascii()


# -- text output: never fails on a character the stream cannot encode -----------------------------------------------

@pytest.mark.parametrize("encoding", ["gbk", "ascii"])
@pytest.mark.parametrize("args, code", [
    (("check", "."), 1),
    (("check", CAFE), 0),
    (("check", ".", "--format", "markdown"), 1),
    (("report", "."), 0),
    (("rules", "check"), 0),
    (("trend",), 0),
])
def test_text_output_follows_the_verdict_on_any_encoding(project, encoding, args, code):
    proc = run_cli(project, *args, encoding=encoding)
    stderr = proc.stderr.decode(encoding, "replace")
    assert "internal error" not in stderr, stderr
    assert "Traceback" not in stderr, stderr
    assert proc.returncode == code, stderr
    assert proc.stdout.strip()


@pytest.mark.parametrize("encoding", ["gbk", "ascii"])
def test_check_text_prints_the_verdict_with_the_emoji_replaced(project, encoding):
    proc = run_cli(project, "check", ".", encoding=encoding)
    out = proc.stdout.decode(encoding)
    assert "Verdict: ? does not pass" in out
    assert "src/views/" in out


def test_stderr_replaces_what_its_encoding_cannot_show(project):
    proc = run_cli(project, "check", "\u4e0d\u5b58\u5728.py", encoding="ascii")
    assert proc.returncode == 2
    assert proc.stderr.decode("ascii").strip() == "error: path does not exist: ???.py"


# -- the stream setup itself, in process --------------------------------------------------------------------------

def _stream(encoding: str) -> io.TextIOWrapper:
    return io.TextIOWrapper(io.BytesIO(), encoding=encoding, errors="strict")


@pytest.mark.parametrize("platform, expected", [("linux", "gbk"), ("darwin", "gbk"), ("win32", "utf-8")])
def test_main_sets_replace_on_both_streams(monkeypatch, platform, expected):
    out, err = _stream("gbk"), _stream("gbk")
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", err)
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(sys, "argv", ["headrace"])
    assert cli.main() == 0
    for stream in (out, err):
        assert stream.errors == "replace"
        assert stream.encoding.replace("_", "-").lower() == expected


# -- the documents ---------------------------------------------------------------------------------------------------

def test_readme_states_the_output_encoding():
    readme = (SRC.parent / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert ("With `--format json`, `check`, `report`, `rules check`, `trend` and `graph validate` write ASCII-only JSON: every other "
            "character is written as a `\\uXXXX` escape, so the output has the same bytes on every stream encoding "
            "and parses back to the same text.") in readme
    assert ("Text output is written in the encoding of standard output (UTF-8 on Windows), and a character that "
            "encoding cannot show, such as the emoji of a verdict, is printed as a question mark.") in readme
