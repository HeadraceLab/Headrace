"""Rule templates (headrace.rule_ui) for Java, Kotlin and Go.

RuleUI's language templates include jvm_standard (Java and Kotlin) and go_standard, whose naming is the
language's default naming (NamingChecker.LANGUAGE_DEFAULTS, read through default_naming, so the template cannot
drift from the defaults that headrace init and generate_rules write). Applying one keeps the rules file valid.
"""
import pytest

from headrace import Headrace
from headrace.checkers.naming import NamingChecker
from headrace.cli_commands import lint_rules
from headrace.rule_ui import RuleUI


@pytest.mark.parametrize("name, languages", [("jvm_standard", ("java", "kotlin")), ("go_standard", ("go",))])
def test_language_templates_carry_the_default_naming(tmp_path, name, languages):
    ui = RuleUI(str(tmp_path))
    assert name in [template["name"] for template in ui.get_templates("language")]
    assert name in [template["name"] for template in ui.get_templates()]
    config = ui.get_template_config(name)
    for language in languages:
        assert config["naming"] == NamingChecker.default_naming(language), language


def test_the_jvm_template_follows_the_language_defaults_when_they_change(tmp_path, monkeypatch):
    changed = dict(NamingChecker.LANGUAGE_DEFAULTS["java"], functions="snake_case")
    monkeypatch.setitem(NamingChecker.LANGUAGE_DEFAULTS, "java", changed)
    assert RuleUI(str(tmp_path)).get_template_config("jvm_standard")["naming"]["functions"] == "snake_case"


@pytest.mark.parametrize("name, marker, rel, code", [
    ("jvm_standard", "settings.gradle.kts", "src/main/kotlin/a/UserService.kt",
     "package a\n\nconst val MAX_USERS = 3\n\nclass UserService {\n    fun findUser() = 1\n}\n"),
    ("jvm_standard", "pom.xml", "src/main/java/a/UserService.java",
     "package a;\n\npublic class UserService {\n    static final int MAX_USERS = 3;\n    void findUser() {}\n}\n"),
    ("go_standard", "go.mod", "store/user_store.go",
     "package store\n\nconst MaxUsers = 3\n\ntype UserStore struct{}\n\nfunc NewUserStore() *UserStore { return nil }\n"),
])
def test_applying_a_language_template_keeps_the_rules_valid(tmp_path, name, marker, rel, code):
    (tmp_path / marker).write_text("module example.com/x\n" if marker == "go.mod" else "", encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("test_presence:\n  enabled: false\n", encoding="utf-8")
    ui = RuleUI(str(tmp_path))
    assert ui.apply_template(name) is True
    assert ui.load_config()["test_presence"] == {"enabled": False}
    assert [f for f in lint_rules(tmp_path) if f["level"] in ("error", "warning")] == []
    guard = Headrace(str(tmp_path))
    assert [v.message for v in guard.check_new_code(rel, code).violations if v.type == "naming"] == []


def test_the_documents_name_the_templates():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    api = (root / "docs" / "API.md").read_text(encoding="utf-8")
    changelog = (root / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "javascript_standard, jvm_standard, go_standard, csharp_standard, swift_standard, r_standard, r_package, etc." in api
    assert ("The rule templates of `headrace.rule_ui` gain `jvm_standard` and `go_standard`, whose naming is the default "
            "naming of Java and Kotlin, and of Go.") in changelog
