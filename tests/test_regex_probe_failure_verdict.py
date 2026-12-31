"""When the test of custom patterns for backtracking fails as a whole (its separate process cannot answer), the loader
says so as one of its verdicts, so that `headrace rules check` gives it as an error and exits 1, as main did by
capturing the log (finding k1a1-13 of the look at line A1: rules check reads the loader's verdicts only, and the line,
written to the log alone, fell out: silence and exit 0). The patterns stay in use, untested."""

import json

import pytest

from conformance.entry_calls import cli
from headrace.checkers import regex_probe

RULES = 'forbidden_patterns:\n  custom:\n    - id: no-eval\n      regex: "eval\\\\("\n'
WORDS = "the custom pattern probe failed, the patterns are used untested: RuntimeError: no child"


@pytest.fixture
def root(tmp_path, monkeypatch):
    def failing(regexes):
        raise RuntimeError("no child")
    monkeypatch.setattr(regex_probe, "_probe", failing)
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    (tmp_path / "a.py").write_text("def f():\n    return eval('1')\n", encoding="utf-8")
    return tmp_path


def test_rules_check_gives_the_failed_probe_as_an_error(root):
    code, out = cli(root, "rules", "check")
    errors = [line for line in out.splitlines() if line.startswith("error: ") and WORDS in line]
    assert code == 1 and len(errors) == 1, out


def test_the_failed_probe_is_a_verdict_of_the_loader(root):
    from headrace.config import ConfigManager
    from headrace.config_not_read import verdicts
    manager = ConfigManager(str(root))
    assert manager.config["forbidden_patterns"]["custom"], manager.config  # the pattern stays in use
    found = [verdict for verdict in verdicts(manager) if WORDS in verdict.words]
    assert len(found) == 1 and found[0].level == "error", verdicts(manager)


def test_the_pattern_is_used_untested_and_the_check_says_so(root):
    code, out = cli(root, "check", "a.py", "--format", "json")
    answer = json.loads(out)
    assert [v for v in answer["violations"] if v["type"] == "pattern"], answer["violations"]
    assert [note for note in answer["skipped_checks"] if "not tested for backtracking" in note], answer
