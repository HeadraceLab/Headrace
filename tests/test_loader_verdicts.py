"""The loader's verdict as a record (work order K11, field F1; ledger rows C04-4 and N-95): rules check reads the
verdicts the loader made where it said each warning (config_not_read.Verdict: the file, the level, the words), never
the text of its log.

Test 2 of the work order, the transition guard, compared the findings the records make with those the captured log
lines make over every rules-check case of the suite; it was removed with the capture's reading (commit 980995b9 holds
it, and its sweep)."""

import json
from pathlib import Path

from headrace.config_lint import lint_rules


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _project(root: Path) -> Path:
    _write(root, "src/app.py", "def main():\n    return 1\n")
    return root


def test_a_key_that_quotes_a_warning_s_words_stays_an_error_in_rules_check(tmp_path):
    """Test 1 (C04-4): an exemption without a reason is an error, also when its pattern quotes the words that marked a
    warning (the newer-version warning, a family file of no family): rules check takes the level from the verdict"""
    from headrace.config_family_files import UNKNOWN_FILE
    root = _project(tmp_path)
    patterns = ["x is newer than the newest format of the rules file this Headrace reads (y",
                f"rules file z {UNKNOWN_FILE} (w"]
    _write(root, ".headrace/rules.yaml", "exemptions:\n"
           + "".join(f"  - pattern: {json.dumps(pattern)}\n" for pattern in patterns))
    missing = [finding for finding in lint_rules(root) if "has no reason" in finding["message"]]
    assert [finding["level"] for finding in missing] == ["error", "error"]


def test_rules_check_finds_each_verdicts_file_without_searching_its_words(tmp_path):
    """Test 3 (N-95): a rules file named "e" (--config) is not the file of a finding about the enforcement file,
    whose words hold an e before its own name"""
    root = _project(tmp_path)
    _write(root, "e", "size:\n  max_file_lines: 400\n")
    _write(root, ".headrace/enforcement.json", json.dumps({"enforcement": {"enabled": "yes"}}))
    found = [finding for finding in lint_rules(root, str(root / "e"))
             if "enabled should be true or false" in finding["message"]]
    assert [finding["file"] for finding in found] == [".headrace/enforcement.json"]


def test_the_producers_of_a_warning_level_verdict_say_it(tmp_path):
    """The level of a verdict is its producer's (work order K11, field F1): an unknown key of the r section, a newer
    format version and a family file of no family are warnings of rules check; a wrong value is an error"""
    root = _project(tmp_path)
    _write(root, ".headrace/rules.yaml", "version: 99\nr:\n  unheard_of: true\nexemptions:\n  - pattern: app.py\n")
    _write(root, ".headrace/rules.cobol.yaml", "size:\n  max_file_lines: 300\n")
    found = [(finding["level"], finding["message"]) for finding in lint_rules(root) if finding["level"] != "info"]

    def level(words):
        return [found_level for found_level, message in found if words in message]
    assert (level("version 99 is newer than"), level("r.unheard_of is not a key"),
            level("rules.cobol.yaml is not named for a language family"), level("exemption app.py has no reason")) \
        == (["warning"], ["warning"], ["warning"], ["error"]), found
