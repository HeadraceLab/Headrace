"""The outputs for a person of a directory stay true when files with and without the finding of a file that cannot be
loaded stand side by side (stream three-files, milestone 2, the brief's item 2): the finding of a family's rules file
is folded once with the family's files and their number ("every file of the family go: 2"), "every file" is said
only of the rules file and the enforcement file, and a file that does not pass on its own is still named."""
import json
import subprocess

import pytest

from conformance.entry_calls import cli

RULES = "language: [python, go]\nsize:\n  max_file_lines: 400\n"
# A threshold of 10: lib.py (a naming warning and an info, 15 points) does not pass on its own
STRICT = ("enforcement:\n  rules:\n    - name: strict\n      check_type: pre-write\n      threshold: 10\n"
          "      blocking: true\n")
GO = "package main\n\nfunc main() {\n\tprintln(1)\n}\n"
GO_WORDS = "the rules file .headrace/rules.go.yaml cannot be loaded (top level should be a mapping)"
TAG = "(every file of the family go: 2)"
LISTED = "every file of the family go (its rules file cannot be loaded)"


@pytest.fixture
def root(tmp_path):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(RULES + STRICT, encoding="utf-8")
    (tmp_path / ".headrace" / "rules.go.yaml").write_text("- a\n", encoding="utf-8")
    (tmp_path / "go.mod").write_text("module example.com/demo\n\ngo 1.21\n", encoding="utf-8")
    (tmp_path / "main.go").write_text(GO, encoding="utf-8")
    (tmp_path / "util.go").write_text(GO.replace("main()", "util()"), encoding="utf-8")
    (tmp_path / "app_test.py").write_text("def test_main():\n    assert True\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    (tmp_path / "lib.py").write_text("def BadName():\n    return 2\n", encoding="utf-8")
    return tmp_path


def test_check_text_folds_the_family_s_files_and_names_the_others(root):
    code, out = cli(root, "check", ".")
    assert code == 1, out
    assert f"Files that do not pass (3): {LISTED}, lib.py" in out, out
    assert f"❌ [rules_file] {TAG} {GO_WORDS}" in out, out
    assert out.count(GO_WORDS) == 1 and "every file (" not in out and "every file:" not in out, out


def test_check_markdown_folds_alike(root):
    code, out = cli(root, "check", ".", "--format", "markdown")
    assert code == 1 and "every file of the family go (2): its rules file cannot be loaded" in out, out
    assert out.count(GO_WORDS) == 1 and "every file:" not in out, out


def test_report_folds_alike(root):
    code, out = cli(root, "report")
    assert "### Every file of the family go (2): its rules file cannot be loaded" in out, out
    assert f"3 files do not pass: {LISTED}, lib.py" in out, out
    assert out.count(GO_WORDS) == 1, out


def test_report_html_folds_alike(root):
    code, out = cli(root, "report", "--format", "html")
    assert out.count(GO_WORDS) == 1 and "every file of the family go: 2" in out, out


def test_pre_commit_folds_alike(root):
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(root), "add", "main.go", "util.go", "app.py"], check=True, capture_output=True)
    code, out = cli(root, "pre-commit", "--staged")
    assert code == 1 and "❌ every file of the family go (2): its rules file cannot be loaded" in out, out
    assert f"2 files do not pass: {LISTED}" in out and out.count(GO_WORDS) == 1, out


def test_the_json_keeps_one_finding_per_file_result(root):
    code, out = cli(root, "check", ".", "--format", "json")
    found = [v["file"] for v in json.loads(out)["violations"] if v["type"] == "rules_file"]
    assert sorted(found) == ["main.go", "util.go"], found


def test_the_enforcement_file_is_folded_as_every_file(root):
    (root / ".headrace" / "rules.go.yaml").unlink()
    (root / ".headrace" / "enforcement.json").write_text("[1]", encoding="utf-8")
    code, out = cli(root, "check", ".")
    assert "Files that do not pass (5): every file (the enforcement file cannot be loaded)" in out, out
    assert "(every file: 5) the enforcement file .headrace/enforcement.json cannot be loaded" in out, out


def test_two_every_file_findings_are_folded_each_once(root):
    (root / ".headrace" / "rules.go.yaml").unlink()
    (root / ".headrace" / "enforcement.json").write_text("[1]", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text("- a\n", encoding="utf-8")
    code, out = cli(root, "check", ".")
    assert ("Files that do not pass (5): every file (the rules file and the enforcement file cannot be loaded)"
            in out), out
    assert out.count("(every file: 5)") == 2, out
