"""`checks` in an entry of `exemptions` (W19, rulings D1 and D2 of 2026-11-20): reading the key and `rules check`.

An entry may carry checks, a non-empty list of the check names of EXEMPTIBLE_CHECKS (the violation types a file's
checks give); without it the entry exempts from every check. checks that is not a non-empty list of known names makes
the entry skipped with a warning naming the entry and the unknown name or the wrong type (an error in rules check, like
an entry without a reason); rules check warns about any other key of an entry.
"""
import logging
from pathlib import Path

import pytest

from headrace.cli_rules import lint_rules
from headrace.config import ConfigManager
from headrace.config_exemptions import EXEMPTIBLE_CHECKS


def _project(root: Path, rules: str) -> Path:
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    for rel in ("src/app.py", "forks/flags.py"):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("def show():\n    return 1\n", encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


def _entry(checks: str) -> str:
    return f"exemptions:\n  - pattern: 'forks/**'\n    reason: fork variants\n    checks: {checks}\n"


def test_the_check_names_are_the_violation_types_a_file_check_gives():
    assert EXEMPTIBLE_CHECKS == ("naming", "dependency", "size", "duplication", "duplicate_content", "test_presence",
                                 "pattern", "unused_import", "script_structure", "implicit_global", "side_effect",
                                 "artifact_placement", "dependency_cycle",
                                 "second_opinion")  # a check a project adds (the designer's answer 40)


def test_an_entry_keeps_its_checks(tmp_path):
    _project(tmp_path, _entry("[duplication, duplicate_content]"))
    assert ConfigManager(tmp_path).get_exemptions() == [
        {"pattern": "forks/**", "reason": "fork variants", "checks": ["duplication", "duplicate_content"]}]


def test_an_entry_without_checks_reads_as_today(tmp_path):
    _project(tmp_path, "exemptions:\n  - pattern: 'forks/**'\n    reason: fork variants\n")
    assert ConfigManager(tmp_path).get_exemptions() == [{"pattern": "forks/**", "reason": "fork variants"}]


def test_a_name_given_twice_is_kept_once(tmp_path):
    _project(tmp_path, _entry("[size, naming, size]"))
    assert ConfigManager(tmp_path).get_exemptions()[0]["checks"] == ["size", "naming"]


@pytest.mark.parametrize("checks, problem", [
    ("duplication", "checks should be a non-empty list of check names, not a string"),
    ("[]", "checks should be a non-empty list of check names, not an empty list"),
    ("null", "checks should be a non-empty list of check names, not null"),
    ("{size: true}", "checks should be a non-empty list of check names, not a mapping"),
    ("[size, 5]", "checks item 2 should be a check name, not a number"),
    ("[size, dupliction]", "unknown check 'dupliction' in checks (known checks: " + ", ".join(EXEMPTIBLE_CHECKS) + ")"),
    ("[parse_error]", "unknown check 'parse_error' in checks (known checks: " + ", ".join(EXEMPTIBLE_CHECKS) + ")"),
], ids=["string", "empty", "null", "mapping", "not-a-name", "unknown", "not-exemptible"])
def test_bad_checks_skip_the_entry_with_a_warning(tmp_path, caplog, checks, problem):
    _project(tmp_path, _entry(checks) + "  - pattern: 'src/**'\n    reason: kept\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert ConfigManager(tmp_path).get_exemptions() == [{"pattern": "src/**", "reason": "kept"}]
    assert any(f"exemption forks/**: {problem}, skipped" in m for m in _warnings(caplog)), _warnings(caplog)


def test_a_skipped_entry_leaves_its_files_checked(tmp_path):
    from headrace import Headrace
    _project(tmp_path, _entry("[dupliction]"))
    (tmp_path / "forks" / "flags.py").write_text("class bad_name:\n    pass\n", encoding="utf-8")
    result = Headrace(str(tmp_path)).check_file("forks/flags.py")
    assert any(v.type == "naming" for v in result.violations)


def test_rules_check_names_bad_checks_as_an_error(tmp_path):
    _project(tmp_path, _entry("[dupliction]"))
    errors = [f["message"] for f in lint_rules(tmp_path) if f["level"] == "error"]
    assert any(m.endswith("exemption forks/**: unknown check 'dupliction' in checks (known checks: "
                          + ", ".join(EXEMPTIBLE_CHECKS) + "), skipped") for m in errors), errors
