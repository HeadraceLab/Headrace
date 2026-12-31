"""Commas in scope and in exemption patterns follow the rule of layer patterns (section 2 of CONFIG.md).

Only a single string is split on commas: scope written as one string stands for each glob it lists, as a single-string
layers.pattern does. A list item is one glob, as an item of a layer pattern list is: an item of a scope list and the
pattern of an exemption are never split, so a path that holds a literal comma is written as a list item. headrace rules
check warns about a list item that contains a comma (see test_rules_lint_scope_and_keys.py and
test_scope_exemption_comma_lint.py).
"""
import json
import logging
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.config import ConfigManager, exemption_reason, path_in_scope

BAD = "class bad_name:\n    pass\n"
OUTSIDE = "file outside scope"
FILES = ("src/app.py", "legacy/old.py", "other/tool.py", "data,v2/gen.py")


def _project(root: Path, rules: str) -> Path:
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    for rel in FILES:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(BAD, encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


def _cli(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr()


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


# ---------- scope ----------

@pytest.mark.parametrize("text", ['scope: "src/**, legacy/**"\n', 'scope: "src/**,legacy/**"\n',
                                  'scope: " src/**, , legacy/** "\n'],
                         ids=["single-string", "no-space", "empty-parts"])
def test_a_single_scope_string_is_split_on_commas(tmp_path, text):
    _project(tmp_path, text)
    assert ConfigManager(tmp_path).get_scope() == ["src/**", "legacy/**"]


@pytest.mark.parametrize("text, kept", [
    ('scope: ["src/**, legacy/**"]\n', ["src/**, legacy/**"]),
    ('scope: ["src/**,legacy/**", "other/**"]\n', ["src/**,legacy/**", "other/**"]),
    ('scope: ["data,v2/**"]\n', ["data,v2/**"]),
], ids=["comma-and-space", "comma", "literal-comma-path"])
def test_scope_list_items_are_not_split(tmp_path, text, kept):
    _project(tmp_path, text)
    assert ConfigManager(tmp_path).get_scope() == kept


@pytest.mark.parametrize("item", ["' , '", "','", "' ,, '"])
def test_a_scope_item_of_only_commas_and_blanks_refuses_the_rules_file(tmp_path, caplog, item):
    _project(tmp_path, f"scope: ['src/**', {item}]\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert ConfigManager(tmp_path).get_scope() is None
    assert any("rules file cannot be loaded: " in m and "(scope[2] at line 1 is " in m for m in _warnings(caplog))


def test_path_in_scope_splits_only_a_single_string():
    assert path_in_scope("src/**, legacy/**", "legacy/old.py")
    assert path_in_scope("src/**, legacy/**", "src/app.py")
    assert not path_in_scope("src/**, legacy/**", "other/tool.py")
    assert not path_in_scope(["src/**, legacy/**"], "legacy/old.py")
    assert not path_in_scope(["src/**, legacy/**"], "src/app.py")
    assert path_in_scope(["data,v2/**"], "data,v2/gen.py")


def test_both_globs_of_a_single_scope_string_take_effect(tmp_path, monkeypatch, capsys):
    _project(tmp_path, 'scope: "src/**, legacy/**"\n')
    _, out = _cli(["check", ".", "--format", "json"], monkeypatch, capsys, tmp_path)
    data = json.loads(out.out)
    checked = [f["file"] for f in data["files"] if f["risk_level"] != "not_checked"]  # the others: outside the scope
    assert sorted(checked) == ["legacy/old.py", "src/app.py"]
    assert {v["file"] for v in data["violations"] if v["type"] == "naming"} == {"legacy/old.py", "src/app.py"}


def test_a_scope_list_item_with_a_comma_is_one_glob(tmp_path, monkeypatch, capsys):
    _project(tmp_path, 'scope: ["src/**, legacy/**"]\n')
    code, out = _cli(["check", ".", "--format", "json"], monkeypatch, capsys, tmp_path)
    data = json.loads(out.out)  # every file is listed as outside the scope (scope-empty)
    assert data["files_checked"] == 0 and {f["risk_level"] for f in data["files"]} == {"not_checked"}
    assert "warning: every code file under . is outside the scope of the rules file, nothing was checked" in out.err
    assert code == 0


def test_a_literal_comma_in_a_path_is_written_as_a_list_item(tmp_path):
    _project(tmp_path, 'scope: ["data,v2/**"]\n')
    guard = Headrace(str(tmp_path))
    assert any(v.type == "naming" for v in guard.check_file("data,v2/gen.py").violations)
    assert guard.check_file("src/app.py").skipped_checks == [OUTSIDE]


def test_single_file_check_inside_a_single_scope_string_runs(tmp_path):
    _project(tmp_path, 'scope: "src/**, legacy/**"\n')
    guard = Headrace(str(tmp_path))
    result = guard.check_file("legacy/old.py")
    assert any(v.type == "naming" for v in result.violations)
    assert OUTSIDE not in result.skipped_checks
    assert guard.check_file("other/tool.py").skipped_checks == [OUTSIDE]


# ---------- exemptions ----------

EXEMPT = """exemptions:
  - pattern: "legacy/**, other/**"
    reason: kept as is
"""


def test_exemption_reason_does_not_split_the_pattern():
    exemptions = [{"pattern": "legacy/**, other/**", "reason": "kept as is"}]
    assert exemption_reason(exemptions, "other/tool.py") is None
    assert exemption_reason(exemptions, "legacy/old.py") is None
    assert exemption_reason([{"pattern": "data,v2/**", "reason": "generated"}], "data,v2/gen.py") == "generated"


def test_an_exemption_pattern_with_a_comma_is_one_glob(tmp_path):
    _project(tmp_path, EXEMPT)
    guard = Headrace(str(tmp_path))
    for rel in ("legacy/old.py", "other/tool.py"):
        result = guard.check_file(rel)
        assert any(v.type == "naming" for v in result.violations), rel
        assert not any(note.startswith("file exempt") for note in result.skipped_checks), rel


def test_one_exemption_entry_per_glob_exempts_each(tmp_path):
    _project(tmp_path, "exemptions:\n  - pattern: legacy/**\n    reason: kept as is\n"
                       "  - pattern: other/**\n    reason: kept as is\n")
    guard = Headrace(str(tmp_path))
    for rel in ("legacy/old.py", "other/tool.py"):
        assert guard.check_file(rel).skipped_checks == ["file exempt: kept as is"], rel


def test_exemption_pattern_is_kept_as_written(tmp_path):
    _project(tmp_path, EXEMPT)
    assert ConfigManager(tmp_path).get_exemptions() == [{"pattern": "legacy/**, other/**", "reason": "kept as is"}]


# ---------- documentation ----------

ROOT = Path(__file__).resolve().parents[1]


def _config_section(number):
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    return text.split(f"\n## {number}. ", 1)[1].split("\n## ", 1)[0]


def test_config_section_10_says_only_a_single_string_is_split():
    section = _config_section(10)
    assert "a single string can hold several patterns separated by commas" in section
    assert "a list item is one pattern, and commas in it are not split" in section
    assert "write that pattern as a list item" in section
    assert "covers both directories wherever it is written" not in section


def test_config_section_2_says_the_same_about_commas():
    assert ("a single string can contain several patterns separated by commas, and in a list each item is one pattern"
            in _config_section(2))
