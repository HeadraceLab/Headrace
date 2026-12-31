"""D8.7: the command line's JSON for a single file carries the result's own summary, so a file no check ran for
(gitignored, outside the scope, exempt, no language, generated) reads "⏭️ not checked, ..." (or "⏭️ exempt from
checks: ...") there as in the MCP tools. When --severity leaves out some of the file's violations, the summary is
the one of the violations shown, as before; directory mode is unchanged."""
import json
import os
import sys

import pytest

from headrace import Headrace
from headrace.cli import main

LONG = "def BadFunctionName():\n" + "".join(f"    x{i} = {i}\n" for i in range(80)) + "    return 0\n"  # past Python's range (design A)
RULES = """scope: ["src/**", "web/**", "build/**", "native/**", "include/**", "Makefile"]
exemptions:
  - pattern: "src/gen/**"
    reason: generated code
"""

# (path, the summary of the JSON output)
NOT_CHECKED = [
    ("build/gen.py", "⏭️ not checked, ignored by .gitignore: build/gen.py"),
    ("other/o.py", "⏭️ not checked, outside the scope of the rules file: other/o.py"),
    ("src/gen/g.py", "⏭️ exempt from checks: src/gen/g.py (generated code)"),
    ("native/big.c", "⏭️ not checked, Headrace has no checks for .c files: native/big.c"),
    ("Makefile", "⏭️ not checked, Headrace has no checks for a file without an extension: Makefile"),
    ("include/api.h", "⏭️ not checked, a .h file is checked as C++ only in a C++ project: include/api.h"),
    ("web/app.min.js", "⏭️ not checked, generated file: minified JavaScript: web/app.min.js"),
]


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / ".gitignore").write_text("build/\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    for rel in ("src/app/__init__.py", "src/app/core.py", "src/app/long.py"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        # long.py: a medium risk of its own (W19, ruling D5: its copy in the exempt src/gen/g.py is no partner)
        (root / rel).write_text(LONG + "\n\nclass bad_class:\n    pass\n" if rel.endswith("long.py")
                                else "def run():\n    return 1\n", encoding="utf-8")
    for rel, _ in NOT_CHECKED:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("var a=1;" if rel.endswith(".min.js") else LONG, encoding="utf-8")
    return root


def _check_json(project, monkeypatch, capsys, *args):
    monkeypatch.chdir(project)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", *args, "--format", "json"])
    code = main()
    return code, json.loads(capsys.readouterr().out)


@pytest.mark.parametrize("rel,summary", NOT_CHECKED)
def test_single_file_json_says_nothing_was_checked(project, monkeypatch, capsys, rel, summary):
    code, data = _check_json(project, monkeypatch, capsys, rel)
    assert code == 0
    assert data["summary"] == summary
    assert data["summary"] == Headrace(str(project)).check_file(rel).summary
    assert (data["go_ahead"], data["risk_score"], data["violations"]) == (True, 0, [])


@pytest.mark.parametrize("severity", ["info", "warning", "error"])
def test_the_not_checked_summary_stays_under_any_severity(project, monkeypatch, capsys, severity):
    _, data = _check_json(project, monkeypatch, capsys, "native/big.c", "--severity", severity)
    assert data["summary"] == "⏭️ not checked, Headrace has no checks for .c files: native/big.c"


def test_a_checked_file_keeps_its_summary(project, monkeypatch, capsys):
    code, data = _check_json(project, monkeypatch, capsys, "src/app/long.py")
    own = Headrace(str(project)).check_file("src/app/long.py")
    assert code == (0 if own.go_ahead else 1)
    assert data["summary"] == own.summary
    assert data["summary"].startswith(("⚠️ medium risk", "❌ high risk"))


def test_severity_still_gives_the_summary_of_the_violations_shown(project, monkeypatch, capsys):
    _, everything = _check_json(project, monkeypatch, capsys, "src/app/long.py")
    _, errors = _check_json(project, monkeypatch, capsys, "src/app/long.py", "--severity", "error")
    assert any(v["severity"] != "error" for v in everything["violations"])
    assert errors["violations"] == []
    assert errors["summary"] == "✅ low risk (0/100): 0 errors, 0 warnings, 0 info"


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="named pipes need os.mkfifo")
def test_a_path_that_is_not_a_file_carries_its_own_summary(project, monkeypatch, capsys):
    os.mkfifo(project / "src" / "app" / "pipe.py")
    code, data = _check_json(project, monkeypatch, capsys, "src/app/pipe.py")
    assert code == 1
    assert data["summary"] == "❌ not a file: src/app/pipe.py"


def test_directory_mode_keeps_its_summary(project, monkeypatch, capsys):
    _, data = _check_json(project, monkeypatch, capsys, "src")
    assert data["summary"].startswith("⚠️ medium risk (max ")


def test_readme_states_the_summary_of_a_single_file():
    from pathlib import Path
    readme = (Path(__file__).resolve().parent.parent / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert ("For a single file, the JSON `summary` is the summary of its check result, so the summary of a file no "
            "check ran for (ignored, outside the scope, exempt, or of a type Headrace has no checks for) starts with "
            "\"⏭️\"; when `--severity` leaves out some of its violations, the summary counts the violations shown.") in readme


# Rework RF4 (review round 2 C-4): the CHANGELOG line of D8.7 names the summary of each kind of result; each
# template with the path of NOT_CHECKED (or of the ignore_patterns file) is the summary the command gives
CHANGELOG_SUMMARIES = [
    ("build/gen.py", "⏭️ not checked, ignored by .gitignore: <path>"),
    ("other/o.py", "⏭️ not checked, outside the scope of the rules file: <path>"),
    ("src/gen/g.py", "⏭️ exempt from checks: <path> (<reason>)"),
    ("src/app/gen_x.py", "⏭️ exempted from checks by ignore_patterns: <path>"),
    ("native/big.c", "⏭️ not checked, <reason>: <path>"),
]


def test_the_changelog_line_names_the_summary_of_each_kind(project, monkeypatch, capsys):
    """Mutant: the line of e62d1e7a ("reads "⏭️ not checked, ..." there"), which an exempt file does not read"""
    import re
    from pathlib import Path
    changelog = (Path(__file__).resolve().parent.parent / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    line = next(text for text in changelog.splitlines() if text.startswith("- `check <file> --format json` gives"))
    assert 'reads "⏭️ not checked, ..." there' not in line
    (project / ".headrace" / "enforcement.json").write_text('{"enforcement": {"ignore_patterns": ["gen_*.py"]}}',
                                                          encoding="utf-8")
    (project / "src" / "app" / "gen_x.py").write_text("x = 1\n", encoding="utf-8")
    for rel, template in CHANGELOG_SUMMARIES:
        assert f'`{template}`' in line, template
        pattern = re.escape(template).replace(re.escape("<path>"), re.escape(rel)).replace(re.escape("<reason>"), ".+")
        summary = _check_json(project, monkeypatch, capsys, rel)[1]["summary"]
        assert re.fullmatch(pattern, summary), (template, summary)
