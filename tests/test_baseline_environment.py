"""Rework B3-6 (review of batch 3, L1-6): a baseline records whether the tree-sitter extra was present when it was
taken, and headrace rules check warns when today's environment differs (results are judged as they are: a finding the
baseline does not hold counts)."""
import json
import sys

import pytest

from headrace import cli, tree_sitter_parser
from headrace.baseline import parse_baseline
from headrace.cli_commands import lint_rules

WITHOUT = "the baseline was taken without the tree-sitter extra; headrace baseline --force takes a new one"
WITH = "the baseline was taken with the tree-sitter extra; headrace baseline --force takes a new one"


def _baseline(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.py").write_text("def badName():\n    return 1\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "baseline"])
    assert cli.main() == 0
    capsys.readouterr()
    return tmp_path / ".headrace" / "baseline.json"


def test_the_baseline_records_whether_tree_sitter_was_present(tmp_path, monkeypatch, capsys):
    data = json.loads(_baseline(tmp_path, monkeypatch, capsys).read_text(encoding="utf-8"))
    assert data["tree_sitter"] is tree_sitter_parser.TREE_SITTER_AVAILABLE


@pytest.mark.parametrize("taken, now, warning", [(False, True, WITHOUT), (True, False, WITH)])
def test_rules_check_warns_when_the_environment_differs(tmp_path, monkeypatch, capsys, taken, now, warning):
    path = _baseline(tmp_path, monkeypatch, capsys)
    data = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(path.read_text(encoding="utf-8").replace(f'"tree_sitter": {json.dumps(data["tree_sitter"])}',
                                                             f'"tree_sitter": {json.dumps(taken)}'), encoding="utf-8")
    monkeypatch.setattr(tree_sitter_parser, "TREE_SITTER_AVAILABLE", now)
    assert ("warning", warning) in [(f["level"], f["message"]) for f in lint_rules(tmp_path)]
    monkeypatch.setattr(tree_sitter_parser, "TREE_SITTER_AVAILABLE", taken)
    assert not any("tree-sitter" in f["message"] for f in lint_rules(tmp_path))


def test_a_tree_sitter_value_that_is_not_a_boolean_is_refused():
    with pytest.raises(ValueError, match="tree_sitter should be true or false"):
        parse_baseline(b'{"headrace_baseline": 2, "tree_sitter": "yes", "findings": []}')
