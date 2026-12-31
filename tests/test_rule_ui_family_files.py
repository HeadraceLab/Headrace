"""Step D3 of rules per language (design 0.3.3, section 6, row "The rules API, team rules"; traceability T-62): the
rules API reads and writes a named file of the set, the shared file (as before) or a family's file
.headrace/rules.<family>.yaml; team rules are stored as before and take no part in a check."""
import pytest
import yaml


from headrace import Headrace
from headrace.checkers.naming import NamingChecker
from headrace.rule_ui import RuleUI
from headrace.team import TeamCollaboration


def _project(tmp_path):
    root = tmp_path / "p"
    (root / "svc").mkdir(parents=True)
    (root / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (root / "svc" / "go.mod").write_text("module x\n", encoding="utf-8")
    (root / "svc" / "main.go").write_text("package main\n\nfunc main() {}\n", encoding="utf-8")
    return root


def test_the_shared_file_is_read_and_written_as_before(tmp_path):
    root = _project(tmp_path)
    ui = RuleUI(str(root))
    assert ui.config_file == root / ".headrace" / "rules.yaml"
    # without a rules file: the naming in effect (the primary's defaults), and no size: each family's built-in limits
    # apply (design A)
    assert ui.load_config() == {"naming": NamingChecker.default_naming("python")}
    assert ui.update_config({"size": {"max_file_lines": 300}})
    assert yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))["size"]["max_file_lines"] == 300
    assert not (root / ".headrace" / "rules.go.yaml").exists()


def test_a_family_s_file_is_read_and_written_by_its_name(tmp_path):
    root = _project(tmp_path)
    ui = RuleUI(str(root), family="go")
    assert ui.config_file == root / ".headrace" / "rules.go.yaml"
    assert ui.load_config() == {}  # no family file: no rules of the family
    assert ui.update_config({"size": {"max_function_lines": 80}})
    assert yaml.safe_load((root / ".headrace" / "rules.go.yaml").read_text(encoding="utf-8")) == {
        "size": {"max_function_lines": 80}}
    assert not (root / ".headrace" / "rules.yaml").exists()
    assert ui.load_config() == {"size": {"max_function_lines": 80}}
    # the file written is the family's rules for the check
    assert Headrace(str(root), baseline=False).rules_for("svc/main.go").rules["size"]["max_function_lines"] == 80
    assert RuleUI(str(root), family="go").export_config(str(tmp_path / "go.json"))


@pytest.mark.parametrize("name", ["javascript", "kotlin", "old", "rules", ""])
def test_a_name_that_is_no_family_is_refused(tmp_path, name):
    with pytest.raises(ValueError, match="family"):
        RuleUI(str(_project(tmp_path)), family=name)


def test_a_family_s_file_takes_its_own_standard_template_and_no_other(tmp_path):
    root = _project(tmp_path)
    ui = RuleUI(str(root), family="go")
    assert ui.apply_template("python_standard") is False
    assert ui.apply_template("django") is False
    assert not (root / ".headrace" / "rules.go.yaml").exists()
    assert ui.apply_template("go_standard") is True
    assert ui.load_config() == {"naming": NamingChecker.default_naming("go")}


def test_team_rules_are_stored_as_before_and_take_no_part_in_a_check(tmp_path):
    root = _project(tmp_path)
    before = Headrace(str(root), baseline=False).check_file("app.py")
    team = TeamCollaboration(str(root))
    assert team.create_rule("camel", "camelCase functions", {"naming": {"functions": "camelCase"}}, "a")
    assert (root / ".headrace" / "team_rules.json").exists() and team.get_rule("camel")["content"] == {
        "naming": {"functions": "camelCase"}}
    assert not (root / ".headrace" / "rules.yaml").exists() and not list((root / ".headrace").glob("rules.*.yaml"))
    assert Headrace(str(root), baseline=False).check_file("app.py").violations == before.violations


def test_the_api_reference_says_what_reset_config_does_on_a_family_file(tmp_path):
    """Review of D3, finding 12: reset_config applies the preset strict, which a family file does not take, so it is
    refused and nothing changes; docs/API.md says so"""
    from pathlib import Path
    root = _project(tmp_path)
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.go.yaml").write_text("size: {max_function_lines: 80}\n", encoding="utf-8")
    assert RuleUI(str(root), family="go").reset_config() is False
    assert (root / ".headrace" / "rules.go.yaml").read_text(encoding="utf-8") == "size: {max_function_lines: 80}\n"
    api = " ".join((Path(__file__).resolve().parents[1] / "docs" / "API.md").read_text(encoding="utf-8").split())
    assert ("on a family file `reset_config()`, which applies the preset `strict`, is refused as well: it returns "
            "`False` and changes nothing") in api
