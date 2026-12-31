"""The file of each finding of rules check (the designer's answer 11 of 2026-11-27; the lead's rulings of 2026-11-28):
each finding of cli_rules.lint_rules is {level, message, file}, file the project-relative path of the configuration
file the problem is in (None for a finding in no single file); cli_rules.rules_problems gives them at chosen
levels, by default the errors and warnings; `rules check --format json` gains file per finding, its text output is
unchanged. (enforcement_status's rules_problems, which would carry them, waits for the lead: the mcp layer may not
depend on the cli layer.)"""
import json

import pytest

from headrace.cli_rules import lint_rules, rules_check, rules_problems

PY = {"pyproject.toml": "[project]\nname = 'p'\n", "src/a.py": "def f():\n    return 1\n"}
# (the loader's errors of keys that tighten: one that loosens is a refusal of its file, design K1, line A1)
RULES = ("bogus_key: 1\nduplication:\n  enabled: maybe\nsize:\n  junk: 2\nlayers:\n  - name: a\n    pattern: 'nomatch/**'\n"
         "scope: ['src/**']\nexemptions:\n  - pattern: 'zzz/**'\n    reason: x\n  - pattern: 'y/**'\n"
         "baseline:\n  file: missing.json\nnaming:\n  ignore: ['a/b']\n"
         "languages:\n  js:\n    naming:\n      foo: 1\n      ignore: ['c/d']\n")
FAMILY = "x: 1\nduplication:\n  enabled: maybe\nnaming:\n  ignore: ['e/f']\n"
ENFORCEMENT = json.dumps({"enforcement": {"bad": 1, "ignore_patterns": ["q/**"]}, "top": 2})
# Every kind of problem the lint knows that a small project can show: the loader's errors of the shared file, of a
# family file and of enforcement.json; unknown keys of each; matches; family values; the baseline; a .gitignore cap
EVERY_KIND = {".headrace/rules.yaml": RULES, ".headrace/rules.python.yaml": FAMILY,
              ".headrace/enforcement.json": ENFORCEMENT, ".gitignore": "q" * 600 + "\n"}
BROKEN_GATE = {".headrace/enforcement.json": "{not json"}
BAD_BASELINE = {".headrace/baseline.json": "not json"}
STALE_BASELINE_KEY = {".headrace/rules.yaml": "baseline: 5\n"}
PROBE_Q11 = {".headrace/rules.yaml": "bogus_key: 1\nduplication:\n  enabled: maybe\n"}


def _write(root, *parts):
    for files in parts:
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
    return root


def _file_of(findings, words):
    matched = [finding for finding in findings if words in finding["message"]]
    assert len(matched) == 1, (words, findings)
    return matched[0]["file"]


EXPECTED_FILES = {
    "rules file .headrace/rules.yaml: duplication.enabled": ".headrace/rules.yaml",
    "rules file .headrace/rules.python.yaml: duplication.enabled": ".headrace/rules.python.yaml",
    "unknown top-level key 'bogus_key'": ".headrace/rules.yaml",
    "unknown key 'junk' in the size section": ".headrace/rules.yaml",
    "unknown key 'foo' in the languages.js.naming section": ".headrace/rules.yaml",
    "unknown top-level key 'x' in .headrace/rules.python.yaml": ".headrace/rules.python.yaml",
    "unknown top-level key 'top'": ".headrace/enforcement.json",
    "unknown key 'bad' in the enforcement section": ".headrace/enforcement.json",
    "exemptions[].pattern 'zzz/**' names nothing in the project": ".headrace/rules.yaml",
    "enforcement.ignore_patterns 'q/**' names nothing in the project": ".headrace/enforcement.json",
    "layers[].pattern 'nomatch/**' names nothing in the project": ".headrace/rules.yaml",
    "missing.json does not exist": ".headrace/rules.yaml",
    "naming.ignore pattern 'a/b'": ".headrace/rules.yaml",
    "languages.js.naming.ignore pattern 'c/d'": ".headrace/rules.yaml",
    ".headrace/rules.python.yaml: naming.ignore pattern 'e/f'": ".headrace/rules.python.yaml",
    "patterns longer than 512 characters": None,
}


def test_each_finding_of_the_lint_names_the_file_its_problem_is_in(tmp_path):
    findings = lint_rules(_write(tmp_path / "p", PY, EVERY_KIND))
    assert all(list(finding) == ["level", "message", "file"] for finding in findings)
    assert {words: _file_of(findings, words) for words in EXPECTED_FILES} == EXPECTED_FILES


@pytest.mark.parametrize("files, words, expected", [
    (BROKEN_GATE, "enforcement layer configuration", ".headrace/enforcement.json"),
    (BAD_BASELINE, ".headrace/baseline.json cannot be used", ".headrace/baseline.json"),
    (STALE_BASELINE_KEY, "cannot be used", ".headrace/rules.yaml")], ids=["gate", "baseline-file", "baseline-key"])
def test_the_gate_s_fallback_and_the_baseline_name_their_files(tmp_path, files, words, expected):
    findings = lint_rules(_write(tmp_path / "p", PY, files))
    assert _file_of([f for f in findings if f["level"] != "info"], words) == expected


def test_the_levels_are_one_argument(tmp_path):
    root = _write(tmp_path / "p", PY, PROBE_Q11)
    every = lint_rules(root)
    assert rules_problems(root, levels=("error", "warning", "info")) == every
    assert rules_problems(root) == [f for f in every if f["level"] != "info"]
    assert rules_problems(root, levels=("error",)) == [f for f in every if f["level"] == "error"]


def test_rules_check_text_output_is_unchanged_and_json_gains_file(tmp_path, capsys):
    root = _write(tmp_path / "p", PY, PROBE_Q11)
    rules_check(root)
    lines = capsys.readouterr().out.splitlines()
    assert "error: rules file .headrace/rules.yaml: duplication.enabled should be true or false, using the default " \
           "value" in lines
    assert "warning: unknown top-level key 'bogus_key' in .headrace/rules.yaml has no effect" in lines
    rules_check(root, format_type="json")
    printed = json.loads(capsys.readouterr().out)
    assert list(printed[0]) == ["level", "message", "file"] and printed[0]["file"] is None  # the version line
    assert [f["file"] for f in printed if f["level"] != "info"] == [".headrace/rules.yaml"] * 2
