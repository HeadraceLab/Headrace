"""Rework B3-5 and B3-8 (review of batch 3, L1-5 and L1-9): pre-commit --staged and the installed hook print why a
baseline cannot be used, as check does; and a baseline.file the rules name that does not exist is said
(skipped_checks and rules check), while the default path without a file stays silent."""
import subprocess
import sys

import pytest

from headrace import cli
from headrace.cli_commands import lint_rules
from headrace.guard import Headrace

VIEW = "from src.repositories.r import get\n"


@pytest.fixture
def git_env(tmp_path, monkeypatch):
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}.items():
        monkeypatch.setenv(key, value)


def _project(root):
    (root / "src" / "views").mkdir(parents=True)
    (root / "src" / "repositories").mkdir(parents=True)
    (root / "src" / "repositories" / "r.py").write_text("def get():\n    return 1\n", encoding="utf-8")
    (root / "src" / "views" / "v.py").write_text(VIEW, encoding="utf-8")
    (root / ".headrace").mkdir()


def test_pre_commit_says_why_the_baseline_cannot_be_used(tmp_path, git_env, monkeypatch, capsys):
    root = tmp_path / "p"
    root.mkdir()
    _project(root)
    (root / ".headrace" / "baseline.json").write_text("{bad", encoding="utf-8")
    monkeypatch.chdir(root)
    subprocess.run(["git", "init", "-q"], check=True)
    subprocess.run(["git", "add", "-A"], check=True)
    monkeypatch.setattr(sys, "argv", ["headrace", "pre-commit", "--staged"])
    code = cli.main()
    out = capsys.readouterr().out
    assert code == 1
    assert "ℹ️ baseline (.headrace/baseline.json cannot be used: not valid JSON; every finding is counted)" in out
    assert out.count("ℹ️ baseline (") == 1


def test_a_named_baseline_file_that_does_not_exist_is_said(tmp_path):
    _project(tmp_path)
    (tmp_path / ".headrace" / "rules.yaml").write_text("baseline:\n  file: debt/nothere.json\n", encoding="utf-8")
    result = Headrace(str(tmp_path)).check_file("src/views/v.py")
    assert result.skipped_checks[-1] == "baseline (debt/nothere.json does not exist; every finding is counted)"
    findings = [(f["level"], f["message"]) for f in lint_rules(tmp_path)]
    assert ("warning", "debt/nothere.json does not exist; every finding is counted (headrace baseline creates it)") \
        in findings


def test_the_default_path_without_a_file_stays_silent(tmp_path):
    _project(tmp_path)
    result = Headrace(str(tmp_path)).check_file("src/views/v.py")
    assert not any(note.startswith("baseline (") for note in result.skipped_checks)
    assert not any("baseline" in f["message"] for f in lint_rules(tmp_path))


def _api_sentences():
    """The bullets of docs/API.md's list "The sentences are:" of skipped_checks, each up to its first `: `"""
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "docs" / "API.md").read_text(encoding="utf-8")
    start = text.index("The sentences are:")
    return [line[2:] for line in text[start:text.index("\n\n", start + len("The sentences are:\n\n"))].splitlines()
            if line.startswith("- ")]


@pytest.mark.parametrize("template", ["UNUSABLE_NOTE", "MISSING_NOTE"])
def test_docs_api_lists_the_baseline_s_notes_among_the_skipped_checks_sentences(template):
    """The list of skipped_checks sentences holds each note of a baseline that is not used, in the program's words with
    the file and the reason as placeholders"""
    from headrace import baseline
    said = getattr(baseline, template).format(shown="<file>", reason="<reason>")
    assert any(item.startswith(f"`{said}`: ") for item in _api_sentences()), said
