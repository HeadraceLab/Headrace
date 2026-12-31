"""When no source file under the target was checked but a project finding exists (an R project whose scripts are all
exempt, with a misplaced artifact or a missing renv.lock), no summary or verdict reads "all 0 checked files pass" or
"0 of 0 checked files do not pass": the sentence about the files is RV2's "no file under <path> was checked" (with the reason when there is
one), and the
project findings keep their own clause (follow-up tail T2, review round 2 lens A, A-1). Exit codes are unchanged."""
import html as html_module
import json
import sys

import pytest

from headrace.cli import main

EXEMPT = 'exemptions:\n  - pattern: "scripts/**"\n    reason: old\n'
WARNING_RULES = 'r:\n  artifacts: {allowed: ["data/**"]}\n' + EXEMPT
ERROR_RULES = "r:\n  require: {renv_lock: true}\n" + EXEMPT


def _project(tmp_path, rules):
    root = tmp_path / "rp"
    for rel, text in {"DESCRIPTION": "Type: project\n", "scripts/a.R": "x <- 1\n", "scripts/b.R": "y <- 2\n",
                      "misc/d.csv": "a,b\n1,2\n", ".headrace/rules.yaml": rules}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _cli(root, monkeypatch, capsys, *args):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    code = main()
    return code, capsys.readouterr().out


def _report_verdicts(root, monkeypatch, capsys):
    """The report's verdict in Markdown, HTML and JSON, with the exit codes"""
    codes, verdicts = set(), []
    code, out = _cli(root, monkeypatch, capsys, "report", ".", "--format", "markdown")
    codes.add(code)
    verdicts += [line.strip()[len("- **Verdict**: "):] for line in out.splitlines()
                 if line.strip().startswith("- **Verdict**: ")]
    code, out = _cli(root, monkeypatch, capsys, "report", ".", "--format", "html")
    codes.add(code)
    verdicts += [html_module.unescape(line.strip().split("</strong>: ", 1)[1].rsplit("</p>", 1)[0])
                 for line in out.splitlines() if line.strip().startswith("<p><strong>Verdict</strong>: ")]
    code, out = _cli(root, monkeypatch, capsys, "report", ".", "--format", "json")
    codes.add(code)
    verdicts.append(json.loads(out)["summary"]["verdict"])
    return codes, verdicts


@pytest.mark.parametrize("rules,code,summary", [
    (WARNING_RULES, 0, "✅ low risk (max 10/100): no file under . was checked, exempt from checks (old); 2 files not checked (exempt 2); "
                       "1 project finding (misc/d.csv); 0 errors, 1 warning, 0 info"),
    (ERROR_RULES, 1, "❌ high risk (max 30/100): no file under . was checked, exempt from checks (old); 2 files not checked (exempt 2); "
                     "1 project finding (renv.lock (missing)); 1 error, 0 warnings, 0 info"),
], ids=["warning", "error"])
def test_the_check_summary_says_no_file_was_checked(tmp_path, monkeypatch, capsys, rules, code, summary):
    root = _project(tmp_path, rules)
    found, out = _cli(root, monkeypatch, capsys, "check", ".", "--format", "json")
    data = json.loads(out)
    assert found == code and data["summary"] == summary
    assert data["files_checked"] == 0 and data["files_not_checked"]["total"] == 2
    assert "0 checked" not in data["summary"] and "of 0" not in data["summary"]
    for fmt in ("text", "markdown"):
        found, out = _cli(root, monkeypatch, capsys, "check", ".", "--format", fmt)
        assert found == code and "0 checked" not in out and "of 0" not in out, out


@pytest.mark.parametrize("rules,verdict", [
    (WARNING_RULES, "✅ no file under . was checked, exempt from checks (old); 2 files not checked (exempt 2)"),
    (ERROR_RULES, "❌ 1 project finding (renv.lock); 2 files not checked (exempt 2)"),
], ids=["warning", "error"])
def test_the_report_verdict_says_no_file_was_checked(tmp_path, monkeypatch, capsys, rules, verdict):
    codes, verdicts = _report_verdicts(_project(tmp_path, rules), monkeypatch, capsys)
    assert codes == {0} and verdicts == [verdict] * 3


def test_the_sentence_without_any_source_file(tmp_path):
    """A directory with project findings and no source file at all reads the same sentence, not "0 of 0 files"
    or "no files to check" """
    from types import SimpleNamespace

    from headrace.core_directory import combine_results
    from headrace.checkers.base import Violation
    finding = Violation(type="artifact_placement", severity="error", message="m", file="misc/d.csv")
    project = SimpleNamespace(file="misc/d.csv", violations=[finding], go_ahead=False, risk_score=30,
                              skipped_checks=[], risk_level="high")
    guard = SimpleNamespace(thresholds={}, go_ahead_threshold=60)
    check = {"project_files": frozenset({"misc/d.csv"}), "sentence": "1 project finding (misc/d.csv)"}
    result = combine_results(guard, "misc", [project], check)
    assert result.summary.startswith("❌ high risk (max 30/100): no file under misc was checked; 1 project finding")
