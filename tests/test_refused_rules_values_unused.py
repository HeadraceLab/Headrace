"""The look k1a1-4 (the lead's ruling of 2026-12-22): the values of a rules file the loader refuses are in use nowhere,
as those of a file that cannot be parsed. (c), which loosens: the enforcement section of a refused .headrace/rules.yaml
(no enforcement file) is not read, so `enabled: false` there does not switch the gate off and its ignore_patterns
exempt nothing."""
import pytest

from conformance.entry_calls import tool
from headrace.config import ConfigManager
from headrace.enforcement import EnforcementLayer

REFUSED = "size:\n  severity: loud\n"  # a wrong value of a key that loosens: the file is refused (design K1, line A1)
SECTION = "enforcement:\n  enabled: false\n  ignore_patterns: ['src/**']\n"
CODE = "def main():\n    return 1\n"


def _project(root, rules):
    (root / ".headrace").mkdir(parents=True)
    (root / "src").mkdir()
    (root / "src" / "app.py").write_text(CODE, encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


@pytest.mark.parametrize("rules", [REFUSED + SECTION, SECTION + REFUSED], ids=["section-after", "section-before"])
def test_the_enforcement_section_of_a_refused_rules_file_is_not_read(tmp_path, rules):
    root = _project(tmp_path / "p", rules)
    settings = ConfigManager(str(root)).enforcement_settings()
    assert (settings["enabled"], settings["ignore_patterns"], settings["rules"]) == (True, [], []), settings
    assert EnforcementLayer(str(root)).enabled is True


def test_enforcement_check_blocks_and_does_not_warn(tmp_path):
    root = _project(tmp_path / "p", REFUSED + SECTION)
    answer = tool(root, "enforcement_check", {"file_path": "src/app.py", "content": CODE})
    assert (answer["passed"], answer["action_taken"]) == (False, "blocked"), answer


def test_the_section_of_a_rules_file_that_loads_is_read(tmp_path):
    root = _project(tmp_path / "p", SECTION)
    settings = ConfigManager(str(root)).enforcement_settings()
    assert (settings["enabled"], settings["ignore_patterns"]) == (False, ["src/**"]), settings



def test_the_source_of_the_enforcement_settings_is_not_the_refused_rules_file(tmp_path):
    """The join of k1a1-4 (c) with k1a2-1: the one read that skips a refused rules file's section names no file as the
    source of the settings it took (the built-in ones), so the layer's config_path and enforcement_status never name
    the refused rules file as the file its rules come from"""
    from headrace import Headrace
    from headrace.enforcement import get_enforcement
    root = _project(tmp_path / "p", REFUSED + SECTION)
    assert ConfigManager(str(root)).enforcement_source() is None
    assert EnforcementLayer(str(root)).config_path is None
    status = get_enforcement(str(root), Headrace(str(root))).get_status()
    assert (status["config_path"], status["enabled"]) == (None, True), status
    answer = tool(root, "enforcement_status", {})
    assert (answer["config_path"], answer["enabled"]) == (None, True), answer
