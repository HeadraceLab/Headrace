"""Naming for PHP files (checkers/naming.py), with PSR-1 and PSR-12 as defaults.

File names are not checked by default (PSR-4 ties a class file's name to its class, but procedural, configuration,
route, migration and template files follow no rule; files: PascalCase turns the rule on); classes (class,
interface, trait, enum) PascalCase; functions camelCase, for methods only (PSR-1 says nothing about free functions,
and helper files use snake_case); constants (class constants, namespace-level const, define) UPPER_SNAKE_CASE;
enum cases PascalCase (PER-CS 2.0, section 9), with a key of their own, enum_cases.
Magic methods (a name starting with __) and test methods (#[Test], a @test docblock, a name starting with test) are
not checked; methods of anonymous classes are. A // phpcs:ignore or @codingStandardsIgnoreLine comment on the item's
line, or on a line of its own directly above it (a trailing comment covers its own line only), a phpcs:disable ... phpcs:enable range, and phpcs:ignoreFile exempt what they cover. The
check reads the file's content only. Messages say "class name '...'", "function name '...'", "constant name '...'"
and "file name '...'", as for the other languages, and "enum case name '...'". The defaults reach the rules (ConfigManager, generate_rules,
headrace init) and the php_standard template.
"""
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.checkers.naming import NamingChecker
from headrace.cli_commands import lint_rules
from headrace.config import ConfigManager
from headrace.rule_ui import RuleUI

PHP_DEFAULTS = {"classes": "PascalCase", "functions": "camelCase", "constants": "UPPER_SNAKE_CASE",
                "enum_cases": "PascalCase"}
COMPOSER = '{"autoload": {"psr-4": {"App\\\\": "src/"}}}'


def _naming(code: str, path: str = "src/Service.php", config=None):
    return [(v.line, v.severity, v.message) for v in NamingChecker(config or {}, "php").check(code, path)]


def _messages(code: str, path: str = "src/Service.php", config=None):
    return [message for _, _, message in _naming(code, path, config)]


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


# ---------- defaults ----------

def test_php_defaults():
    assert NamingChecker.has_rules("php")
    assert NamingChecker.LANGUAGE_DEFAULTS["php"] == dict(PHP_DEFAULTS, files=None)
    assert NamingChecker.default_naming("php") == PHP_DEFAULTS


def test_rules_carry_the_php_defaults(tmp_path):
    assert ConfigManager(tmp_path, language="php").generate_rules()["naming"] == PHP_DEFAULTS


def test_generate_rules_of_a_php_project(tmp_path):
    _write(tmp_path, {"composer.json": COMPOSER, "src/A.php": "<?php\nclass A {}\n"})
    guard = Headrace(str(tmp_path))
    assert guard.language == "php"
    assert guard.generate_rules()["naming"] == PHP_DEFAULTS


def test_init_writes_the_php_defaults(tmp_path, monkeypatch, capsys):
    import yaml
    _write(tmp_path, {"composer.json": COMPOSER, "src/A.php": "<?php\nclass A {}\n"})
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "init"])
    cli.main()
    capsys.readouterr()
    rules = yaml.safe_load((tmp_path / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    assert rules["naming"] == PHP_DEFAULTS


def test_the_php_template_carries_the_default_naming(tmp_path, monkeypatch):
    ui = RuleUI(str(tmp_path))
    templates = {template["name"]: template for template in ui.get_templates("language")}
    assert templates["php_standard"]["description"] == "PHP standard - follows PSR-1 and PSR-12"
    assert ui.get_template_config("php_standard")["naming"] == PHP_DEFAULTS
    changed = dict(NamingChecker.LANGUAGE_DEFAULTS["php"], functions="snake_case")
    monkeypatch.setitem(NamingChecker.LANGUAGE_DEFAULTS, "php", changed)
    assert RuleUI(str(tmp_path)).get_template_config("php_standard")["naming"]["functions"] == "snake_case"


def test_applying_the_php_template_keeps_the_rules_valid(tmp_path):
    _write(tmp_path, {"composer.json": COMPOSER, ".headrace/rules.yaml": "test_presence:\n  enabled: false\n"})
    ui = RuleUI(str(tmp_path))
    assert ui.apply_template("php_standard") is True
    assert ui.load_config()["test_presence"] == {"enabled": False}
    assert [f for f in lint_rules(tmp_path) if f["level"] in ("error", "warning")] == []
    code = "<?php\nnamespace App;\nconst MAX_USERS = 3;\nfinal class UserStore\n{\n    public function findUser() {}\n}\n"
    guard = Headrace(str(tmp_path))
    assert [v.message for v in guard.check_new_code("src/UserStore.php", code).violations if v.type == "naming"] == []


# ---------- violations ----------

PHP = '''<?php
namespace App\\Services;

const max_users = 3;
define('default_name', 'x');
const MAX_USERS = 3;

class user_service
{
    public const step = 1;
    private const LIMIT = 2;

    public function __construct() {}
    public function __toString(): string { return ''; }
    public function DoWork() {}
    public function do_work() {}
    public function doWork() {}
    protected static function _privateHelper() {}

    public function outer()
    {
        function Inner_Helper() {}
    }
}

interface event_listener {}
trait has_name {}
enum suit_kind { case hearts; }

function free_helper() {}
function FreeHelper() {}

$anonymous = new class { public function Bad_Method() {} };
'''


def test_php_violations():
    assert _naming(PHP) == [
        (4, "info", "constant name 'max_users' does not follow the naming convention"),
        (5, "info", "constant name 'default_name' does not follow the naming convention"),
        (8, "warning", "class name 'user_service' does not follow the naming convention"),
        (10, "info", "constant name 'step' does not follow the naming convention"),
        (15, "warning", "function name 'DoWork' does not follow the naming convention"),
        (16, "warning", "function name 'do_work' does not follow the naming convention"),
        (26, "warning", "class name 'event_listener' does not follow the naming convention"),
        (27, "warning", "class name 'has_name' does not follow the naming convention"),
        (28, "warning", "class name 'suit_kind' does not follow the naming convention"),
        (28, "info", "enum case name 'hearts' does not follow the naming convention"),
        (33, "warning", "function name 'Bad_Method' does not follow the naming convention"),
    ]


def test_php_suggestions():
    suggestions = {v.message.split(" '")[0]: v.suggestion for v in NamingChecker({}, "php").check(PHP, "src/a.php")}
    assert suggestions == {"class name": "use PascalCase naming", "function name": "use camelCase naming for methods",
                           "constant name": "use UPPER_SNAKE_CASE naming for constants (class constants, const and define)",
                           "enum case name": "use PascalCase naming for enum cases"}


def test_free_functions_follow_a_configured_rule_never():
    assert _messages("<?php\nfunction BadFree() {}\nfunction bad_free() {}\n", config={"functions": "snake_case"}) == []


@pytest.mark.parametrize("method", ["__construct", "__toString", "__invoke", "__get", "__call", "__serialize"])
def test_magic_methods_are_not_checked(method):
    assert _messages(f"<?php\nclass A {{ public function {method}() {{}} }}\n", config={"functions": "snake_case"}) == []


@pytest.mark.parametrize("code", [
    "<?php\nclass ATest { public function test_it_adds() {} public function testIt_Works() {} }\n",
    "<?php\nclass ATest {\n    #[Test]\n    public function it_adds() {}\n}\n",
    "<?php\nclass ATest {\n    #[\\PHPUnit\\Framework\\Attributes\\Test]\n    public function it_adds() {}\n}\n",
    "<?php\nclass ATest {\n    /**\n     * @test\n     */\n    public function it_adds() {}\n}\n",
])
def test_test_methods_are_not_checked(code):
    assert _messages(code, "tests/ATest.php") == []


def test_a_helper_of_a_test_class_is_checked():
    code = "<?php\nclass ATest {\n    private function make_user() {}\n}\n"
    assert _messages(code, "tests/ATest.php") == ["function name 'make_user' does not follow the naming convention"]


# ---------- suppressions ----------

def test_phpcs_ignore_on_the_line_or_the_line_above():
    code = ("<?php\nclass bad_one {} // phpcs:ignore Squiz.Classes.ValidClassName\n"
            "// phpcs:ignore\nclass bad_two {}\n"
            "class A {\n    // @codingStandardsIgnoreLine\n    public function bad_method() {}\n"
            "    public function other_bad() {} // phpcs:ignore PSR1.Methods.CamelCapsMethodName\n"
            "    const lower = 1; // phpcs:ignore\n}\n"
            "// phpcs:ignore\n\nclass bad_three {}\n")
    assert _messages(code) == ["class name 'bad_three' does not follow the naming convention"]


def test_a_trailing_phpcs_ignore_covers_its_own_line_only():
    code = ("<?php\nclass Good {\n    const OK = 1; // phpcs:ignore Generic.Foo\n    const bad_after = 2;\n"
            "    public function fine() { $a = 1; } // phpcs:ignore\n    public function bad_method() {}\n"
            "    const lower = 3; /* @codingStandardsIgnoreLine */\n    const lower_too = 4;\n"
            "    const also_lower = 5; // phpcs:ignore\n}\n")
    assert _messages(code) == [
        "constant name 'bad_after' does not follow the naming convention",
        "function name 'bad_method' does not follow the naming convention",
        "constant name 'lower_too' does not follow the naming convention"]


def test_a_phpcs_ignore_on_a_line_of_its_own_covers_the_next_line():
    code = ("<?php\nclass Good {\n    // phpcs:ignore\n    const bad_one = 1;\n    /** @codingStandardsIgnoreLine */\n"
            "    public function bad_method() {}\n\t// phpcs:ignore Generic.Foo\n    const bad_two = 2;\n    const bad_three = 3;\n}\n")
    assert _messages(code) == [
        "constant name 'bad_three' does not follow the naming convention"]


def test_phpcs_disable_ranges():
    code = ("<?php\n// phpcs:disable PSR1.Classes.ClassDeclaration\nclass bad_one {}\nconst lower = 1;\n"
            "// phpcs:enable\nclass bad_two {}\n/* phpcs:disable */\nclass bad_three {}\n")
    assert _messages(code) == ["class name 'bad_two' does not follow the naming convention"]


def test_phpcs_ignore_file_exempts_the_file_name_too():
    code = "<?php\n// phpcs:ignoreFile\nclass bad_name {}\n"
    assert _messages(code, "src/bad_name.php", config={"files": "PascalCase"}) == []


def test_a_suppression_in_a_string_suppresses_nothing():
    code = "<?php\n$a = '// phpcs:ignore';\nclass bad_name {}\n"
    assert _messages(code) == ["class name 'bad_name' does not follow the naming convention"]


# ---------- files ----------

def test_file_names_are_not_checked_by_default():
    assert _naming("<?php\n", "src/user_helpers.php") == [] == _naming("", "routes/web-api.php")


@pytest.mark.parametrize("name, failing", [("UserStore.php", False), ("userStore.php", True),
                                           ("user_store.php", True), ("Welcome.blade.php", False)])
def test_a_configured_file_rule(name, failing):
    expected = [f"file name '{name}' does not follow the naming convention"] if failing else []
    assert _messages("<?php\n", "src/" + name, config={"files": "PascalCase"}) == expected


# ---------- content only ----------

def test_comments_strings_and_html_declare_nothing():
    code = ("<p>class bad_html {}</p>\n<?php\n// class bad_comment {}\n$s = 'function Bad_String() {}';\n"
            "$h = <<<EOT\nclass bad_heredoc {}\nEOT;\n?>\n<p>const lower = 1;</p>\n")
    assert _messages(code) == []


def test_the_check_reads_no_disk(tmp_path, monkeypatch):
    import builtins
    opened = []
    original = builtins.open

    def recording(file, *args, **kwargs):
        opened.append(str(file))
        return original(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", recording)
    _messages(PHP)
    assert opened == []


ENUM = "<?php\nenum Suit: string {\n    case Hearts = 'H';\n    case spades = 'S';\n    case club_suit = 'C';\n    const Wild = self::Hearts;\n}\n"


def test_enum_cases_have_a_style_of_their_own():
    """PER-CS 2.0 (section 9): enum cases in PascalCase, read with the enum_cases key and never with constants (whose
    style still applies to the enum's const)"""
    assert _naming(ENUM) == [
        (4, "info", "enum case name 'spades' does not follow the naming convention"),
        (5, "info", "enum case name 'club_suit' does not follow the naming convention"),
        (6, "info", "constant name 'Wild' does not follow the naming convention")]


@pytest.mark.parametrize("config, expected", [
    ({"enum_cases": "UPPER_SNAKE_CASE"}, ["Hearts", "spades", "club_suit"]),
    ({"enum_cases": "snake_case"}, ["Hearts"]),
    ({"enum_cases": "PascalCase|snake_case"}, []),
    ({"enum_cases": None}, []),
    ({"constants": "PascalCase"}, ["spades", "club_suit"]),
    ({"ignore": ["club_*"]}, ["spades"]),
])
def test_the_enum_cases_key_is_configurable(config, expected):
    assert [m.split("'")[1] for m in _messages(ENUM, config=config) if m.startswith("enum case")] == expected


def test_an_upper_snake_enum_case_is_reported_under_the_default():
    """Review round 1, tdd M1: an UPPER_SNAKE case (phpunit's CLASS_LEVEL) satisfies the constants style but not the
    enum_cases default, so it is reported; under enum_cases: UPPER_SNAKE_CASE it is not. Mutant: a case that
    satisfies the constants style is exempt"""
    code = "<?php\nenum Scope: string {\n    case CLASS_LEVEL = 'c';\n}\n"
    assert _messages(code) == ["enum case name 'CLASS_LEVEL' does not follow the naming convention"]
    assert _messages(code, config={"enum_cases": "UPPER_SNAKE_CASE"}) == []


def test_a_phpcs_ignore_exempts_an_enum_case():
    code = "<?php\nenum E {\n    // phpcs:ignore\n    case bad_one;\n    case bad_two;\n}\n"
    assert _messages(code) == ["enum case name 'bad_two' does not follow the naming convention"]


def test_rules_check_lints_the_enum_cases_key(tmp_path):
    _write(tmp_path, {"composer.json": COMPOSER, "src/A.php": "<?php\n",
                      ".headrace/rules.yaml": "naming:\n  enum_cases: PascalCas\n"})
    messages = [f["message"] for f in lint_rules(tmp_path) if f["level"] in ("error", "warning")]
    # the loader's error: an unknown style is a refusal (design K1, line A1), where the default applied (AZL-21)
    assert len(messages) == 1 and messages[0].startswith(
        "rules file cannot be loaded, a mistake in it would loosen the gate: .headrace/rules.yaml (naming.enum_cases at "
        "line 2 is 'PascalCas'"), messages

def test_naming_ignore_applies():
    assert _messages("<?php\nclass legacy_thing {}\n", config={"ignore": ["legacy_*"]}) == []


def test_a_php_project_checks_new_code(tmp_path):
    _write(tmp_path, {"composer.json": COMPOSER})
    guard = Headrace(str(tmp_path))
    result = guard.check_new_code("src/Bad.php", "<?php\nclass bad_name {\n    public function Do_It() {}\n}\n")
    assert [v.message for v in result.violations if v.type == "naming"] == [
        "class name 'bad_name' does not follow the naming convention",
        "function name 'Do_It' does not follow the naming convention"]
    assert not any("naming" in note for note in result.skipped_checks)
