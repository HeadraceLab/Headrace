"""Names taken from the project in the text and Markdown output of the commands (CTRL, 2026-11-17): a control
character of a file or directory name, or of a key or a value of the rules file, is shown as a visible escape
(headrace.visible), so that no escape sequence reaches the terminal and a finding or a line stays on the lines Headrace
gives it; a name without such a character is printed as it is. The JSON output keeps the names as they are (JSON
escapes them)."""
import json
import os
import subprocess
import sys

import pytest

import _changelog
from headrace import cli, tree_sitter_parser, ts_worker

ESC = "\x1b"
BAD = "bad\x1b[31mred\nFAKE: line.py"
SHOWN = "bad\\x1b[31mred\\nFAKE: line.py"


@pytest.fixture(autouse=True)
def no_worker(monkeypatch):
    """No test here starts the tree-sitter worker process (so the file runs on any host): tree-sitter is taken as
    absent, and a start of the process fails the test (a parallel scan still takes the worker handle)"""
    def refuse(*args, **kwargs):
        raise AssertionError("the tree-sitter worker process was asked for")

    monkeypatch.setattr(tree_sitter_parser, "TREE_SITTER_AVAILABLE", False)
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", None)  # one an earlier test made with the grammars
    monkeypatch.setattr(ts_worker.TreeSitterWorker, "_ensure_started", refuse)


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A Python project with a file whose name holds an escape sequence and a line break that starts a line "FAKE:" """
    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / BAD).write_text("import os\n\n\ndef BadName():\n    pass\n", encoding="utf-8")
    (tmp_path / "app" / "ok.py").write_text("value = 1\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _clean(text: str) -> None:
    """No escape character and no line that a name started"""
    assert ESC not in text
    assert not [line for line in text.splitlines() if line.lstrip("|- ").startswith("FAKE")], text


def _rules(root, text: str) -> None:
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")


def test_check_text_shows_the_name_escaped_in_each_finding_and_in_the_skipped_line(project, monkeypatch, capsys):
    _, out, _ = _run(monkeypatch, capsys, "check", ".")
    _clean(out)
    assert f"(app/{SHOWN}) file name '{SHOWN}' does not follow the naming convention" in out
    assert f"(app/{SHOWN}:4) function name 'BadName'" in out
    assert f"(for example test_{SHOWN})" in out
    assert f"Skipped: layer dependencies: 2 files match no layer (app/{SHOWN}, app/ok.py)" in out


def test_check_markdown_keeps_one_table_row_per_finding(project, monkeypatch, capsys):
    _, out, _ = _run(monkeypatch, capsys, "check", ".", "--format", "markdown")
    _clean(out)
    rows = [line for line in out.splitlines() if line.startswith("| ") and "naming" in line]
    assert len(rows) == 3, out
    assert f"| app/{SHOWN}:4 |" in out
    assert f"- layer dependencies: 2 files match no layer (app/{SHOWN}, app/ok.py)" in out


def test_check_json_keeps_the_name_as_it_is(project, monkeypatch, capsys):
    _, out, _ = _run(monkeypatch, capsys, "check", ".", "--format", "json")
    assert ESC not in out
    assert f"app/{BAD}" in {v["file"] for v in json.loads(out)["violations"]}


@pytest.mark.parametrize("name", ["a\\b.py", "\u6570\u636e.py", "caf\xe9.py"])
def test_check_prints_a_name_without_a_control_character_as_it_is(tmp_path, monkeypatch, capsys, name):
    if name == "a\\b.py" and os.sep == "\\":
        pytest.skip("a backslash separates the path on Windows")
    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (tmp_path / name).write_text("def BadName():\n    pass\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    _, out, _ = _run(monkeypatch, capsys, "check", ".")
    assert f"({name}:1) function name 'BadName'" in out
    _, out, _ = _run(monkeypatch, capsys, "check", ".", "--format", "markdown")
    assert f"| {name}:1 |" in out


def test_check_thresholds_line_shows_a_size_override_escaped(project, monkeypatch, capsys):
    (project / "app" / "esc\x1bname.py").write_text("value = 1\n", encoding="utf-8")
    _rules(project, 'size:\n  overrides:\n    - pattern: "app/esc\\e*.py"\n      max_file_lines: 400\n')
    _, out, _ = _run(monkeypatch, capsys, "check", "app/esc\x1bname.py")
    _clean(out)
    assert "\nCheck result: app/esc\\x1bname.py\n" in out
    assert "size.overrides 'app/esc\\x1b*.py')" in out


def test_pre_commit_shows_the_staged_name_escaped(project, monkeypatch, capsys):
    empty = project / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1"}.items():
        monkeypatch.setenv(key, value)
    (project / "app" / BAD).write_text("def broken(:\n", encoding="utf-8")  # a parse error: an error
    # An error whose message is a value of the rules file
    _rules(project, 'forbidden_patterns:\n  custom:\n    - {id: x, regex: "value", message: "no\\e[31m\\nFAKE: value", '
                    'severity: error}\n')
    subprocess.run(["git", "init", "-q"], check=True)
    subprocess.run(["git", "add", "app"], check=True)
    code, out, _ = _run(monkeypatch, capsys, "pre-commit", "--staged")
    assert code == 1
    _clean(out)
    assert f"\n\u274c app/{SHOWN}: 1 error" in out
    assert f"   \u26d4 app/{SHOWN} does not pass (" in out
    assert "\n   - forbidden pattern 'x': no\\x1b[31m\\nFAKE: value [rule: forbidden_patterns.custom[x] " \
           "(.headrace/rules.yaml)]\n" in out
    assert f"\n\u274c check did not pass: 2 files do not pass (app/{SHOWN}, app/ok.py); fix them and try again" in out


def test_report_markdown_shows_the_name_escaped(project, monkeypatch, capsys):
    _, out, _ = _run(monkeypatch, capsys, "report", ".", "--format", "markdown")
    _clean(out)
    assert f"### app/{SHOWN} (risk score" in out
    assert f"file name '{SHOWN}' does not follow the naming convention" in out


def test_rules_check_keeps_one_line_per_finding_and_shows_the_escape_character(project, monkeypatch, capsys):
    _rules(project, 'r: {"bad\\nFAKE: forged\\e[31mkey": 1}\n'
                    'layers:\n  - name: "a\\nFAKE3: x"\n    pattern: "app/**"\n    forbidden_dependencies: []\n')
    _, out, _ = _run(monkeypatch, capsys, "rules", "check")
    _clean(out)
    assert all(line.split(":", 1)[0] in ("error", "warning", "info") for line in out.splitlines()), out
    assert "r.bad\\nFAKE: forged\\x1b[31mkey is not a key of the r section, ignored" in out


GO_DIR = "g\x1b[31mo\nFAKE"
GO_SHOWN = "g\\x1b[31mo\\nFAKE"


def _go_subproject(root) -> None:
    (root / GO_DIR).mkdir()
    (root / GO_DIR / "go.mod").write_text("module example.com/g\n\ngo 1.21\n", encoding="utf-8")
    (root / GO_DIR / "g.go").write_text("package g\n\nfunc F() {}\n", encoding="utf-8")


@pytest.mark.parametrize("form", ["text", "markdown"])
def test_check_languages_line_shows_a_sub_project_root_escaped(project, monkeypatch, capsys, form):
    _go_subproject(project)
    _, out, err = _run(monkeypatch, capsys, "check", ".", "--format", form)
    _clean(out)
    assert f"python (primary), go; sub-projects: go {GO_SHOWN}\n" in out, err


def test_report_markdown_sub_projects_table_keeps_one_row_per_sub_project(project, monkeypatch, capsys):
    _go_subproject(project)
    _, out, _ = _run(monkeypatch, capsys, "report", ".", "--format", "markdown")
    _clean(out)
    assert f"| go | {GO_SHOWN} | {GO_SHOWN}/go.mod |" in out


R_RULES = ("r:\n  entry_points: [run.R]\n  artifacts: {allowed: ['data/**']}\ntest_presence:\n  enabled: false\n")
ARTIFACT = "res\x1b[31m\nFAKE.rds"
ARTIFACT_SHOWN = "res\\x1b[31m\\nFAKE.rds"


@pytest.mark.parametrize("form", ["text", "markdown"])
def test_check_project_findings_show_an_artifact_name_escaped(tmp_path, monkeypatch, capsys, form):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(R_RULES, encoding="utf-8")
    (tmp_path / "run.R").write_text("x <- 1\n", encoding="utf-8")
    (tmp_path / ARTIFACT).write_text("rds\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    _, out, _ = _run(monkeypatch, capsys, "check", ".", "--format", form)
    _clean(out)
    assert ARTIFACT_SHOWN in out


def _broken(project) -> None:
    """The file with the hostile name does not parse: it does not pass"""
    (project / "app" / BAD).write_text("def broken(:\n", encoding="utf-8")


def test_check_text_lists_a_file_that_does_not_pass_escaped(project, monkeypatch, capsys):
    _broken(project)
    _, out, _ = _run(monkeypatch, capsys, "check", ".")
    _clean(out)
    assert f"\nFiles that do not pass (1): app/{SHOWN}\n" in out


def test_check_markdown_lists_a_file_that_does_not_pass_escaped(project, monkeypatch, capsys):
    _broken(project)
    _, out, _ = _run(monkeypatch, capsys, "check", ".", "--format", "markdown")
    _clean(out)
    assert f"\n- app/{SHOWN} (" in out


@pytest.mark.parametrize("form, verdict", [("text", "Verdict: "), ("markdown", "**Verdict**: ")])
def test_check_verdict_of_a_file_not_checked_shows_its_name_escaped(project, monkeypatch, capsys, form, verdict):
    _rules(project, "scope: ['lib/**']\n")
    _, out, _ = _run(monkeypatch, capsys, "check", f"app/{BAD}", "--format", form)
    _clean(out)
    assert f"{verdict}\u23ed\ufe0f not checked, outside the scope of the rules file: app/{SHOWN}\n" in out


def test_report_markdown_verdict_and_project_path_show_names_escaped(tmp_path, monkeypatch, capsys):
    root = tmp_path / "p\x1b[31mq"
    root.mkdir()
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (root / "app").mkdir()
    (root / "app" / BAD).write_text("def broken(:\n", encoding="utf-8")
    monkeypatch.chdir(root)
    _, out, _ = _run(monkeypatch, capsys, "report", ".", "--format", "markdown")
    _clean(out)
    assert "- **Project path**: " in out and "p\\x1b[31mq" in out
    assert f"- **Verdict**: \u274c 1 file does not pass: app/{SHOWN}" in out


def test_report_markdown_refactoring_suggestion_names_a_cycle_escaped(tmp_path, monkeypatch, capsys):
    (tmp_path / "package.json").write_text('{"name": "p"}', encoding="utf-8")
    (tmp_path / "a\x1bq.js").write_text('import b from "./b.js";\nexport default 1;\n', encoding="utf-8")
    (tmp_path / "b.js").write_text('import a from "./a\x1bq.js";\nexport default 2;\n', encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    _, out, _ = _run(monkeypatch, capsys, "report", ".", "--format", "markdown")
    _clean(out)
    assert "file-level circular dependency detected: a\\x1bq.js -> b.js -> a\\x1bq.js" in out


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs a user that permissions apply to")
@pytest.mark.parametrize("command", ["check", "report"])
def test_an_unreadable_directory_is_named_escaped(project, monkeypatch, capsys, command):
    locked = project / "app" / "lock\x1b[31m\nFAKE"
    locked.mkdir()
    locked.chmod(0)
    try:
        _, out, err = _run(monkeypatch, capsys, command, ".", "--format", "markdown")
    finally:
        locked.chmod(0o755)
    _clean(out)
    # The log line of the scan ("[headrace] WARNING: 1 directory cannot be read ...") is not this command's own line
    warning = [line for line in err.splitlines() if line.startswith("warning: cannot read directory")]
    assert warning == ["warning: cannot read directory app/lock\\x1b[31m\\nFAKE (Permission denied), the files in "
                       "it were not checked"], err
    if command == "report":
        assert "\n- app/lock\\x1b[31m\\nFAKE\n" in out


ENFORCEMENT = ('{"enforcement": {"rules": [{"name": "pre_write_check", "description": "d", "check_type": "pre-write", '
               '"threshold": 5, "blocking": true}]}}')


def test_pre_commit_names_an_artifact_a_left_out_file_and_the_baseline_escaped(tmp_path, monkeypatch, capsys):
    """The r section's artifact rule on a staged path (cli_r_findings), a staged file under a directory the scan
    skips, and the note on a baseline file named by the rules file that cannot be used"""
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1"}.items():
        monkeypatch.setenv(key, value)
    root = tmp_path / "repo"
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text(R_RULES + 'baseline:\n  file: ".headrace/b\\e.json"\n',
                                                 encoding="utf-8")
    (root / ".headrace" / "enforcement.json").write_text(ENFORCEMENT, encoding="utf-8")
    (root / ".headrace" / "b\x1b.json").write_text("garbage", encoding="utf-8")
    (root / "run.R").write_text("x <- 1\n", encoding="utf-8")
    (root / ARTIFACT).write_text("rds\n", encoding="utf-8")
    (root / "node_modules").mkdir()
    (root / "node_modules" / "n\x1bm.R").write_text("x <- 1\n", encoding="utf-8")
    monkeypatch.chdir(root)
    subprocess.run(["git", "init", "-q"], check=True)
    subprocess.run(["git", "add", "-f", "."], check=True)
    code, out, _ = _run(monkeypatch, capsys, "pre-commit", "--staged")
    assert code == 1
    _clean(out)
    assert f"\n   \u26d4 {ARTIFACT_SHOWN} does not pass (" in out
    assert "\n\u23ed\ufe0f not checked, under a directory the scan skips (node_modules): node_modules/n\\x1bm.R\n" in out
    assert "\n\u2139\ufe0f baseline (.headrace/b\\x1b.json cannot be used: " in out


def test_pre_commit_counts_the_known_findings_of_a_file_named_escaped(project, monkeypatch, capsys):
    empty = project / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1"}.items():
        monkeypatch.setenv(key, value)
    assert _run(monkeypatch, capsys, "baseline")[0] == 0
    subprocess.run(["git", "init", "-q"], check=True)
    subprocess.run(["git", "add", "app"], check=True)
    _, out, _ = _run(monkeypatch, capsys, "pre-commit", "--staged")
    _clean(out)
    assert f"\n\u2139\ufe0f  app/{SHOWN}: 1 known warning from the baseline\n" in out
    assert f"\n   \u2139\ufe0f app/{SHOWN}: 3 known findings from the baseline not counted\n" in out


BASELINE_RULES = 'baseline:\n  file: ".headrace/b\\e[31m\\nFAKE.json"\n'
BASELINE_SHOWN = ".headrace/b\\x1b[31m\\nFAKE.json"


def test_baseline_names_its_file_and_the_files_left_out_escaped(project, monkeypatch, capsys):
    _rules(project, BASELINE_RULES)
    code, out, err = _run(monkeypatch, capsys, "baseline", "--update")
    assert code == 1
    _clean(err)
    assert err == f"error: no baseline to update: {BASELINE_SHOWN} (headrace baseline creates one)\n"
    (project / "app" / "broken\x1b.py").write_text("def broken(:\n", encoding="utf-8")
    code, out, _ = _run(monkeypatch, capsys, "baseline")
    assert code == 0
    _clean(out)
    assert "\nSkipped: all checks that need the code's syntax (not made for 1 file with a parse_error: app/broken\\x1b.py)\n" in out
    assert f"\ncreated {BASELINE_SHOWN}: " in out
    assert "\nleft out 1 parse error (app/broken\\x1b.py): " in out
    _, out, _ = _run(monkeypatch, capsys, "baseline")
    assert out == f"{BASELINE_SHOWN} already exists, left unchanged (use --update or --force)\n"


def test_trend_shows_the_largest_file_escaped(project, monkeypatch, capsys):
    (project / "app" / BAD).write_text("x = 1\n" * 30, encoding="utf-8")
    _run(monkeypatch, capsys, "check", ".")
    _, out, _ = _run(monkeypatch, capsys, "trend")
    _clean(out)
    rows = out.splitlines()
    assert rows[1].endswith(f"  30 app/{SHOWN}"), out
    assert len(rows) == 4, out


def test_baseline_names_a_file_it_cannot_use_or_write_escaped(project, monkeypatch, capsys):
    _rules(project, BASELINE_RULES)
    target = project / ".headrace" / "b\x1b[31m\nFAKE.json"
    target.write_text("junk", encoding="utf-8")
    code, _, err = _run(monkeypatch, capsys, "baseline", "--update")
    assert code == 1
    # a named file that holds no baseline is not replaced by --force, and --update says so (K9-C, the look's k9c-1, k9c-2)
    assert err == (f"error: {BASELINE_SHOWN} cannot be used: not valid JSON; headrace baseline --force does not replace "
                   "it: remove it, or name another file\n")
    target.unlink()
    target.mkdir()
    code, _, err = _run(monkeypatch, capsys, "baseline", "--force")
    assert code == 1
    assert err.startswith(f"error: cannot write {BASELINE_SHOWN} ("), err
    _clean(err)


def test_the_documents_say_what_the_output_shows():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    readme = (root / "docs/GUIDE.md").read_text(encoding="utf-8")
    section = readme.split("## Security and reliability", 1)[1].split("\n## ", 1)[0]
    assert ("6. **Names shown as escapes**: the text, Markdown and HTML output of every command and every log line on "
            "standard error show a control character or a bidirectional control in a name taken from the "
            "project") in section
    fixed = _changelog.subsection("internal 0.1.2", "Fixed")
    assert "- Control characters in names from the project: the text, Markdown and HTML output of `check`" in fixed
    assert "the log lines on standard error" in fixed


def test_report_html_shows_names_escaped(project, monkeypatch, capsys):
    _go_subproject(project)
    _, out, _ = _run(monkeypatch, capsys, "report", ".", "--format", "html")
    assert ESC not in out
    assert f"<td>app/{SHOWN}</td>" in out
    assert f"<td>{GO_SHOWN}</td>" in out


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs a user that permissions apply to")
def test_report_html_names_an_unreadable_directory_escaped(project, monkeypatch, capsys):
    locked = project / "app" / "lock\x1b[31m\nFAKE"
    locked.mkdir()
    locked.chmod(0)
    try:
        _, out, _ = _run(monkeypatch, capsys, "report", ".", "--format", "html")
    finally:
        locked.chmod(0o755)
    assert ESC not in out
    assert "<li>app/lock\\x1b[31m\\nFAKE</li>" in out


def test_report_html_of_ordinary_names_is_as_before(tmp_path, monkeypatch, capsys):
    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (tmp_path / "a\\b<c>.py").write_text("def BadName():\n    pass\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    _, out, _ = _run(monkeypatch, capsys, "report", ".", "--format", "html")
    assert "<td>a\\b&lt;c&gt;.py</td>" in out


def test_an_internal_error_line_shows_its_reason_escaped(project, monkeypatch, capsys):
    def broken(args):
        raise ValueError("bad\x1b[31m\nFAKE: reason")

    monkeypatch.setattr(cli, "cmd_check", broken)
    code, _, err = _run(monkeypatch, capsys, "check", ".")
    assert code == 2
    assert err == "error: internal error (ValueError): bad\\x1b[31m\\nFAKE: reason\n"
