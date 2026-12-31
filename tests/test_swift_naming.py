"""Naming for Swift files (checkers/naming.py), with the Swift API Design Guidelines as defaults (D12 as amended).

File names are not checked by default; classes (every type kind but extension: class, struct, enum, actor,
protocol, typealias) PascalCase; functions (kinds func and local, by their base name) camelCase, while init, deinit,
subscript and operator functions bear no checkable name; constants (file-level and static lets, and enum cases)
camelCase, each enum case reported as "constant name '<case>'". Acronym runs are accepted (URLSession, userID,
parseURL). Exempt: @_cdecl and @_silgen_name functions (the native name), @Test functions and XCTest methods, every
function of a test file by the Swift path rule (never the module index: a test-support module in main code is
checked), names starting with __ (leading underscores are stripped before the style check), _Previews types that
inherit PreviewProvider, naming.ignore, and the items a suppression covers: // swiftlint:disable with
identifier_name (functions, constants) or type_name (types) or all, and its :next and :this forms; //
swift-format-ignore without a list or with AlwaysUseLowerCamelCase; // swift-format-ignore-file. Types and constants
of test code are checked. The check reads the file's content only. The defaults reach the rules (ConfigManager,
generate_rules, headrace init) and the swift_standard template.
"""
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.checkers.naming import NamingChecker
from headrace.cli_commands import lint_rules
from headrace.config import ConfigManager
from headrace.rule_ui import RuleUI

SWIFT_DEFAULTS = {"classes": "PascalCase", "functions": "camelCase", "constants": "camelCase"}
CLASS = "use PascalCase naming"
FUNCTION = "use camelCase naming for functions and methods"
CONSTANT = "use camelCase naming for constants (global and static let) and enum cases"


def _naming(code: str, path: str = "Sources/App/Service.swift", config=None):
    return [(v.line, v.severity, v.message, v.suggestion)
            for v in NamingChecker(config or {}, "swift").check(code, path)]


def _messages(code: str, path: str = "Sources/App/Service.swift", config=None):
    return [message for _, _, message, _ in _naming(code, path, config)]


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


# ---------- defaults ----------

def test_swift_defaults():
    assert NamingChecker.has_rules("swift")
    assert NamingChecker.default_naming("swift") == SWIFT_DEFAULTS


def test_rules_carry_the_swift_defaults(tmp_path):
    assert ConfigManager(tmp_path, language="swift").generate_rules()["naming"] == SWIFT_DEFAULTS


def test_init_writes_the_swift_defaults(tmp_path, monkeypatch, capsys):
    import yaml
    _write(tmp_path, {"Package.swift": "", "Sources/App/A.swift": "struct A {}\n"})
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "init"])
    cli.main()
    capsys.readouterr()
    rules = yaml.safe_load((tmp_path / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    assert rules["naming"] == SWIFT_DEFAULTS


def test_the_swift_template_carries_the_default_naming(tmp_path, monkeypatch):
    ui = RuleUI(str(tmp_path))
    templates = {template["name"]: template for template in ui.get_templates("language")}
    assert templates["swift_standard"]["description"] == "Swift standard - follows the Swift API Design Guidelines"
    assert ui.get_template_config("swift_standard")["naming"] == SWIFT_DEFAULTS
    changed = dict(NamingChecker.LANGUAGE_DEFAULTS["swift"], constants="UPPER_SNAKE_CASE")
    monkeypatch.setitem(NamingChecker.LANGUAGE_DEFAULTS, "swift", changed)
    assert RuleUI(str(tmp_path)).get_template_config("swift_standard")["naming"]["constants"] == "UPPER_SNAKE_CASE"


def test_applying_the_swift_template_keeps_the_rules_valid(tmp_path):
    _write(tmp_path, {"Package.swift": "", ".headrace/rules.yaml": "test_presence:\n  enabled: false\n"})
    ui = RuleUI(str(tmp_path))
    assert ui.apply_template("swift_standard") is True
    assert ui.load_config()["test_presence"] == {"enabled": False}
    assert [f for f in lint_rules(tmp_path) if f["level"] in ("error", "warning")] == []
    code = ("public protocol UserStore {}\npublic final class URLSessionStore: UserStore {\n"
            "    public static let maxUsers = 3\n    public func findUser(byID userID: Int) -> User? { nil }\n}\n")
    guard = Headrace(str(tmp_path))
    assert [v.message for v in guard.check_new_code("Sources/App/UserStore.swift", code).violations
            if v.type == "naming"] == []


# ---------- violations ----------

def test_the_swift_violations():
    code = ("struct bad_type {}\nprotocol lower_protocol {}\ntypealias bad_alias = Int\nenum Mode { case Fast, slow }\n"
            "extension bad_type {}\nfunc Bad_Function() {}\nlet MAX_COUNT = 1\nstruct S {\n  static let Shared = S()\n"
            "  func ok() { func Local_Bad() {} }\n}\n")
    assert _naming(code) == [
        (1, "warning", "class name 'bad_type' does not follow the naming convention", CLASS),
        (2, "warning", "class name 'lower_protocol' does not follow the naming convention", CLASS),
        (3, "warning", "class name 'bad_alias' does not follow the naming convention", CLASS),
        (4, "info", "constant name 'Fast' does not follow the naming convention", CONSTANT),
        (6, "warning", "function name 'Bad_Function' does not follow the naming convention", FUNCTION),
        (7, "info", "constant name 'MAX_COUNT' does not follow the naming convention", CONSTANT),
        (9, "info", "constant name 'Shared' does not follow the naming convention", CONSTANT),
        (10, "warning", "function name 'Local_Bad' does not follow the naming convention", FUNCTION),
    ]


@pytest.mark.parametrize("name", ["URLSession", "HTTPClient", "JSONDecoder2", "_Private", "__Internal"])
def test_acronym_runs_and_underscores_in_type_names(name):
    assert _messages(f"struct {name} {{}}\n") == []


@pytest.mark.parametrize("name", ["userID", "parseURL", "utf8Bytes", "isRepresentableAsASCII", "_private",
                                  "__swift_internal_name"])
def test_acronym_runs_and_underscores_in_function_names(name):
    assert _messages(f"func {name}() {{}}\n") == []


@pytest.mark.parametrize("code", [
    "struct __hidden_type {}\n", "enum __Bad_Enum { case __Bad_Case }\n", "let __Private_K = 1\n",
    "struct S {\n  static let __Shared_X = 1\n}\n", "func __swift_Bad_Name() {}\n",
])
def test_names_starting_with_two_underscores_are_exempt_for_every_kind(code):
    """O-14: types, constants and enum cases too, not only functions (TDD-8)"""
    assert _messages(code) == []


@pytest.mark.parametrize("code", [
    "struct S {\n  func _$willModify() {}\n  static func _$id<T>(for x: T) -> Int { 0 }\n}\n",
    "struct _$Observation_Box {}\nlet _$Registrar_K = 1\nenum E { case _$Bad_Case }\n",
])
def test_names_starting_with_underscore_dollar_are_exempt(code):
    """_$ names are macro-generated (Observation); they are recorded and exempt like __ names (RR-11)"""
    assert _messages(code) == []


def test_a_dollar_after_another_start_is_checked():
    assert _messages("func Bad$Name() {}\n") == ["function name 'Bad$Name' does not follow the naming convention"]


def test_init_deinit_subscript_and_operators_bear_no_checkable_name():
    code = ("struct V {\n  init() {}\n  subscript(i: Int) -> Int { i }\n  static func == (a: V, b: V) -> Bool { true }\n"
            "}\nclass C { deinit {} }\nprefix func √(x: Double) -> Double { x }\n")
    assert _messages(code) == []


def test_backticked_names_are_checked_without_backticks():
    assert _messages("func `default`() {}\nenum E { case `class` }\nfunc `Bad_Name`() {}\n") == [
        "function name 'Bad_Name' does not follow the naming convention"]


@pytest.mark.parametrize("attribute", ['@_cdecl("c_name")', '@_silgen_name("swift_x")'])
def test_native_functions_keep_their_native_name(attribute):
    assert _messages(f"{attribute}\nfunc c_name() {{}}\n") == []


def test_test_functions_and_xctest_methods_are_exempt():
    code = ("import Testing\n@Test func adds_two_numbers() {}\nfinal class ATests: XCTestCase {\n"
            "  func test_whenX_thenY() {}\n  func helper_bad() {}\n}\n")
    assert _messages(code) == ["function name 'helper_bad' does not follow the naming convention"]


@pytest.mark.parametrize("path", ["Tests/AppTests/ServiceTests.swift", "AppTests/Helpers.swift",
                                  "Sources/App/ServiceSpec.swift", "AppUITests/Robot.swift"])
def test_every_function_of_a_test_file_is_exempt_but_its_types_and_constants_are_checked(path):
    code = "func helper_bad() {}\nstruct bad_fixture {}\nlet BAD_CONSTANT = 1\n"
    assert _messages(code, path) == ["class name 'bad_fixture' does not follow the naming convention",
                                     "constant name 'BAD_CONSTANT' does not follow the naming convention"]


@pytest.mark.parametrize("path", ["Sources/ArgumentParserTestHelpers/Helpers.swift", "Sources/VaporTesting/X.swift",
                                  "Sources/NIOTestUtils/Y.swift"])
def test_test_support_modules_in_main_code_are_checked(path):
    """Mutant: a check that exempts functions by the module index or a looser path rule fails here"""
    assert _messages("func helper_bad() {}\n", path) == [
        "function name 'helper_bad' does not follow the naming convention"]


def test_previews_are_exempt():
    code = ("struct ContentView_Previews: PreviewProvider {}\nstruct Other_Previews {}\n")
    assert _messages(code) == ["class name 'Other_Previews' does not follow the naming convention"]


def test_naming_ignore_applies():
    code = "let atomic_counter = 1\nenum E { case ALL_CAPS }\n"
    assert _messages(code, config={"ignore": ["atomic_*", "ALL_*"]}) == []


def test_swiftlint_and_swift_format_suppressions():
    code = ("// swiftlint:disable:next identifier_name\nfunc bad_one() {}\n// swiftlint:disable type_name\n"
            "struct bad_type {}\n// swiftlint:enable type_name\n// swift-format-ignore: AlwaysUseLowerCamelCase\n"
            "struct bad_two { func bad_member() {} }\n// swiftlint:disable:next line_length\nfunc bad_three() {}\n"
            "// swiftlint:disable:next identifier_name,type_name\nfunc bad_four() {}\n")
    assert _messages(code) == ["function name 'bad_three' does not follow the naming convention",
                               "function name 'bad_four' does not follow the naming convention"]


def test_a_suppression_in_a_string_suppresses_nothing():
    code = 'let s = "// swiftlint:disable identifier_name"\nfunc bad_name() {}\n'
    assert _messages(code) == ["function name 'bad_name' does not follow the naming convention"]


def test_a_configured_style():
    assert _messages("func bad_name() {}\n", config={"functions": "snake_case"}) == []


def test_file_names_are_not_checked_by_default():
    assert _messages("", "Sources/App/String+Utils.swift") == []
    assert _messages("", "Sources/App/user_helpers.swift", config={"files": "PascalCase"}) == [
        "file name 'user_helpers.swift' does not follow the naming convention"]


def test_comments_and_strings_declare_nothing():
    code = '// func Bad_Comment() {}\nlet s = "struct bad_string {}"\n/* class bad_block {} */\n'
    assert _messages(code) == []


def test_check_file_reports_swift_naming(tmp_path):
    root = _write(tmp_path, {"Package.swift": "", "Sources/App/A.swift": "func Bad_Name() {}\n"})
    result = Headrace(str(root)).check_file("Sources/App/A.swift")
    assert [v.message for v in result.violations if v.type == "naming"] == [
        "function name 'Bad_Name' does not follow the naming convention"]
    assert not any(note.startswith("naming") for note in result.skipped_checks)
