"""The rules check of the keys of an entry of exemptions (W19, ruling D2 of 2026-11-20): a key an entry does not read
(pattern, reason, checks) has no effect and gets a warning, so a misspelt checks does not go unnoticed."""
from pathlib import Path

from headrace.cli_rules import lint_rules


def _project(root: Path, rules: str) -> Path:
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    for rel in ("src/app.py", "forks/flags.py"):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("def show():\n    return 1\n", encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


def _entry(checks: str) -> str:
    return f"exemptions:\n  - pattern: 'forks/**'\n    reason: fork variants\n    checks: {checks}\n"


def test_rules_check_warns_about_an_unknown_key_of_an_entry(tmp_path):
    rules = ("exemptions:\n  - pattern: 'src/**'\n    reason: kept\n"
             "  - pattern: 'forks/**'\n    reason: fork variants\n    check: [duplication]\n")
    _project(tmp_path, rules)
    # without checks, a misspelt check: would exempt from every check: the loader drops the entry, an error (C04-5);
    # beside checks, an unknown key is rules check's warning
    errors = [f["message"] for f in lint_rules(tmp_path) if f["level"] == "error"]
    assert any("exemption forks/**: 'check' is no key of an entry, and without checks" in e for e in errors), errors
    _project(tmp_path, rules.replace("    check: [duplication]\n", "    checks: [naming]\n    check: [duplication]\n"))
    warnings = [f["message"] for f in lint_rules(tmp_path) if f["level"] == "warning"]
    assert "unknown key 'check' in exemptions item 2 has no effect" in warnings


def test_rules_check_accepts_the_known_keys_of_an_entry(tmp_path):
    _project(tmp_path, _entry("[test_presence]"))
    findings = lint_rules(tmp_path)
    assert not any("unknown key" in f["message"] for f in findings)
    assert not any(f["level"] == "error" for f in findings)
