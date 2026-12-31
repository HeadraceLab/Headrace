"""The suggested Python test file follows the project's own convention (ruling D5 of 2026-11-12).

Without test_presence.patterns, the suggestion for a Python file without a test names the form, test_<stem>.py or
<stem>_test.py, that most of the project's existing Python test files have; with no such test file or a tie, it names
test_<stem>.py, the first default pattern. The test files counted are those the checker recognises as test files
(named test_<x>.py or <x>_test.py, wherever they lie in the walk of the test file index); a test file that has
neither form (conftest.py, a helper under tests/) has no say. The count comes from the walk that builds the test file
index, once per index, not once per checked file. With test_presence.patterns set, the first pattern stays the
suggestion. Before, the suggestion was the first of the two names in sorted order (scan_tools.py ->
scan_tools_test.py, trend.py -> test_trend.py in the same project).
"""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers import coverage
from headrace.checkers.coverage import TestCoverageChecker

ROOT = Path(__file__).resolve().parents[1]


def _project(root: Path, files) -> Path:
    for rel in ["pyproject.toml", *files]:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("def run():\n    return 1\n", encoding="utf-8")
    return root


def _suggestion(root: Path, rel: str, config=None) -> str:
    checker = TestCoverageChecker(root, language="python", config=config, gitignore=None)
    (violation,) = checker.check(rel)
    return violation.suggestion


def _example(suggestion: str) -> str:
    return suggestion.split("(for example ", 1)[1].split("), or ", 1)[0]


@pytest.mark.parametrize("tests, expected", [
    ([], "test_alpha.py"),                                                   # no test file: the first default
    (["tests/test_one.py", "tests/test_two.py"], "test_alpha.py"),          # sorted order would give alpha_test.py
    (["tests/one_test.py", "tests/two_test.py", "tests/test_three.py"], "alpha_test.py"),
    (["tests/one_test.py", "tests/test_two.py"], "test_alpha.py"),          # a tie: the first default
    (["src/pkg/one_test.py", "src/pkg/two_test.py"], "alpha_test.py"),      # beside the sources, no test directory
    (["tests/conftest.py", "tests/helpers.py", "tests/data_test.py"], "alpha_test.py"),  # no form, no say
])
def test_the_suggestion_follows_the_most_common_form(tmp_path, tests, expected):
    root = _project(tmp_path, ["src/pkg/alpha.py", *tests])
    assert _example(_suggestion(root, "src/pkg/alpha.py")) == expected


@pytest.mark.parametrize("tests, stem, expected", [
    (["tests/test_one.py"], "zeta", "test_zeta.py"),
    (["tests/one_test.py"], "zeta", "zeta_test.py"),                        # sorted order would give test_zeta.py
    ([], "scan_tools", "test_scan_tools.py"),
    ([], "trend", "test_trend.py"),
])
def test_every_stem_gets_the_same_form(tmp_path, tests, stem, expected):
    root = _project(tmp_path, [f"src/pkg/{stem}.py", *tests])
    assert _example(_suggestion(root, f"src/pkg/{stem}.py")) == expected


def test_a_test_file_in_a_skipped_directory_has_no_say(tmp_path):
    root = _project(tmp_path, ["src/pkg/alpha.py", "tests/test_one.py",
                               ".venv/lib/a_test.py", "node_modules/x/b_test.py"])
    assert _example(_suggestion(root, "src/pkg/alpha.py")) == "test_alpha.py"


def test_configured_patterns_keep_the_first_pattern(tmp_path):
    root = _project(tmp_path, ["src/pkg/alpha.py", "tests/one_test.py", "tests/two_test.py"])
    config = {"patterns": ["check_{stem}.py", "{stem}_test.py"]}
    assert _example(_suggestion(root, "src/pkg/alpha.py", config)) == "check_alpha.py"


def test_the_example_without_a_project_is_the_first_default():
    assert TestCoverageChecker.example_test_name("alpha.py") == "test_alpha.py"
    assert TestCoverageChecker.example_test_name("trend.py") == "test_trend.py"


def test_the_count_comes_from_the_one_walk_of_the_index(tmp_path, monkeypatch):
    # Stems whose <stem>_test.py sorts after test_<stem>.py, so main's sorted-order suggestion would differ (review
    # round 1, lens 5, F2)
    root = _project(tmp_path, ["src/pkg/zeta.py", "src/pkg/trend.py", "src/pkg/vault.py",
                               "tests/one_test.py", "tests/two_test.py"])
    walks = []
    real_walk = coverage.os.walk

    def counting_walk(top, *args, **kwargs):
        walks.append(top)
        return real_walk(top, *args, **kwargs)

    monkeypatch.setattr(coverage.os, "walk", counting_walk)
    checker = TestCoverageChecker(root, language="python", gitignore=None)
    examples = [_example(v.suggestion) for rel in ("src/pkg/zeta.py", "src/pkg/trend.py", "src/pkg/vault.py")
                for v in checker.check(rel)]
    assert examples == ["zeta_test.py", "trend_test.py", "vault_test.py"]
    assert len(walks) == 1


def test_the_api_gives_the_same_suggestion(tmp_path):
    root = _project(tmp_path, ["src/pkg/zeta.py", "tests/one_test.py", "tests/two_test.py"])
    result = Headrace(str(root)).check_file("src/pkg/zeta.py")
    (violation,) = [v for v in result.violations if v.type == "test_presence"]
    assert _example(violation.suggestion) == "zeta_test.py"


def test_config_md_gives_the_python_suggestion():
    text = " ".join((ROOT / "CONFIG.md").read_text(encoding="utf-8").split())
    assert ("For a Python file, it names the form, `test_<stem>.py` or `<stem>_test.py`, that most of the project's "
            "Python test files have (`test_<stem>.py` when none leads), for example `server_test.py` for `server.py` "
            "in a project whose tests are named `<stem>_test.py`.") in text
