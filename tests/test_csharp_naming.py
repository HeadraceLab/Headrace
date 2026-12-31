"""Naming for C# files (checkers/naming.py), with the .NET naming guidelines as defaults.

File names are not checked by default; classes (class, struct, record, record struct, enum, delegate) PascalCase, and
an interface name is I followed by PascalCase (a C#-specific rule, reported as "class name", applied while the class
style is PascalCase); functions (methods and local functions) PascalCase, while constructors, destructors and
operators bear no checkable name; constants (const fields) PascalCase, as the guidelines say, not UPPER_SNAKE_CASE.
Exempt: test methods (Fact, Theory, Test, TestCase, TestMethod and the like), every function of a test file by the C#
path rule (a directory named tests, test, Tests or Test, or a path component ending in Tests, Test or Specs; never the
project index), [DllImport], [LibraryImport] and extern methods (the native name), names starting with __, and the
items a suppression covers: #pragma warning disable with no id or a list holding IDE1006, CA1707 or CA1715 up to the
restore, [SuppressMessage] with one of those ids on the item or its container, and [GeneratedCode] on a type. The
check reads the file's content only. Messages say "class name '...'", "function name '...'", "constant name '...'"
and "file name '...'", as for the other languages. The defaults reach the rules (ConfigManager, generate_rules,
headrace init) and the csharp_standard template.
"""
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.checkers.naming import NamingChecker
from headrace.cli_commands import lint_rules
from headrace.config import ConfigManager
from headrace.rule_ui import RuleUI

CSHARP_DEFAULTS = {"classes": "PascalCase", "functions": "PascalCase", "constants": "PascalCase"}
CSPROJ = '<Project Sdk="Microsoft.NET.Sdk" />\n'


def _naming(code: str, path: str = "src/App/Service.cs", config=None):
    return [(v.line, v.severity, v.message) for v in NamingChecker(config or {}, "csharp").check(code, path)]


def _messages(code: str, path: str = "src/App/Service.cs", config=None):
    return [message for _, _, message in _naming(code, path, config)]


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


# ---------- defaults ----------

def test_csharp_defaults():
    assert NamingChecker.has_rules("csharp")
    assert NamingChecker.LANGUAGE_DEFAULTS["csharp"] == dict(CSHARP_DEFAULTS, files=None)
    assert NamingChecker.default_naming("csharp") == CSHARP_DEFAULTS


def test_rules_carry_the_csharp_defaults(tmp_path):
    assert ConfigManager(tmp_path, language="csharp").generate_rules()["naming"] == CSHARP_DEFAULTS


def test_generate_rules_of_a_csharp_project(tmp_path):
    _write(tmp_path, {"App.csproj": CSPROJ, "src/A.cs": "class A {}\n"})
    guard = Headrace(str(tmp_path))
    assert guard.language == "csharp"
    assert guard.generate_rules()["naming"] == CSHARP_DEFAULTS


def test_init_writes_the_csharp_defaults(tmp_path, monkeypatch, capsys):
    import yaml
    _write(tmp_path, {"App.csproj": CSPROJ, "src/A.cs": "class A {}\n"})
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "init"])
    cli.main()
    capsys.readouterr()
    rules = yaml.safe_load((tmp_path / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    assert rules["naming"] == CSHARP_DEFAULTS


def test_the_csharp_template_carries_the_default_naming(tmp_path, monkeypatch):
    ui = RuleUI(str(tmp_path))
    templates = {template["name"]: template for template in ui.get_templates("language")}
    assert templates["csharp_standard"]["description"] == "C# standard - follows the .NET naming guidelines"
    assert ui.get_template_config("csharp_standard")["naming"] == CSHARP_DEFAULTS
    changed = dict(NamingChecker.LANGUAGE_DEFAULTS["csharp"], constants="UPPER_SNAKE_CASE")
    monkeypatch.setitem(NamingChecker.LANGUAGE_DEFAULTS, "csharp", changed)
    assert RuleUI(str(tmp_path)).get_template_config("csharp_standard")["naming"]["constants"] == "UPPER_SNAKE_CASE"


def test_applying_the_csharp_template_keeps_the_rules_valid(tmp_path):
    _write(tmp_path, {"App.csproj": CSPROJ, ".headrace/rules.yaml": "test_presence:\n  enabled: false\n"})
    ui = RuleUI(str(tmp_path))
    assert ui.apply_template("csharp_standard") is True
    assert ui.load_config()["test_presence"] == {"enabled": False}
    assert [f for f in lint_rules(tmp_path) if f["level"] in ("error", "warning")] == []
    code = ("namespace App;\npublic interface IUserStore { }\npublic sealed class UserStore : IUserStore\n{\n"
            "    public const int MaxUsers = 3;\n    public User FindUser(int id) { return null; }\n}\n")
    guard = Headrace(str(tmp_path))
    assert [v.message for v in guard.check_new_code("src/UserStore.cs", code).violations if v.type == "naming"] == []


# ---------- violations ----------

CSHARP = '''namespace App.Services
{
    public class order_service
    {
        public const int maxItems = 10;
        public const int MaxOrders = 5;
        private const int MAX_RETRIES = 3;

        public order_service() { }
        ~order_service() { }
        public static order_service operator +(order_service a, order_service b) => a;

        public void placeOrder() { int local_count() => 1; }
        public void Cancel() { int Helper() => 1; }
        private void __Internal() { }
    }

    public interface OrderRepository { void save(); }
    public interface IOrders { }
    public interface Ilowercase { }
    public struct point { }
    public record order_placed(int Id);
    public enum level { Low }
    public delegate void on_changed(int x);
}
'''


def test_the_csharp_violations():
    assert _naming(CSHARP) == [
        (3, "warning", "class name 'order_service' does not follow the naming convention"),
        (5, "info", "constant name 'maxItems' does not follow the naming convention"),
        (7, "info", "constant name 'MAX_RETRIES' does not follow the naming convention"),
        (13, "warning", "function name 'placeOrder' does not follow the naming convention"),
        (13, "warning", "function name 'local_count' does not follow the naming convention"),
        (18, "warning", "class name 'OrderRepository' does not follow the naming convention"),
        (18, "warning", "function name 'save' does not follow the naming convention"),
        (20, "warning", "class name 'Ilowercase' does not follow the naming convention"),
        (21, "warning", "class name 'point' does not follow the naming convention"),
        (22, "warning", "class name 'order_placed' does not follow the naming convention"),
        (23, "warning", "class name 'level' does not follow the naming convention"),
        (24, "warning", "class name 'on_changed' does not follow the naming convention"),
    ]


def test_the_suggestions():
    by_message = {v.message: v.suggestion for v in NamingChecker({}, "csharp").check(CSHARP, "src/S.cs")}
    assert by_message["class name 'order_service' does not follow the naming convention"] == "use PascalCase naming"
    assert by_message["class name 'OrderRepository' does not follow the naming convention"] == \
        "use I followed by PascalCase naming for interfaces"
    assert by_message["function name 'placeOrder' does not follow the naming convention"] == \
        "use PascalCase naming for methods and local functions"
    assert by_message["constant name 'maxItems' does not follow the naming convention"] == \
        "use PascalCase naming for constants (const fields)"


@pytest.mark.parametrize("name, failing", [("IFoo", False), ("IO", False), ("IHttpClient", False), ("I", True),
                                           ("Foo", True), ("Ifoo", True), ("iFoo", True), ("I_Foo", True)])
def test_an_interface_name_is_i_followed_by_pascal_case(name, failing):
    expected = [f"class name '{name}' does not follow the naming convention"] if failing else []
    assert _messages(f"interface {name} {{ }}\n") == expected


def test_a_configured_class_style_applies_to_interfaces_as_written():
    """The I prefix belongs to the PascalCase guideline: another class style checks interface names as it checks
    the other types"""
    config = {"classes": "snake_case"}
    assert _messages("interface user_store { }\nclass order_store { }\n", config=config) == []
    assert _messages("interface IUserStore { }\n", config=config) == [
        "class name 'IUserStore' does not follow the naming convention"]


def test_a_configured_function_style():
    assert _messages("class A { void doIt() {} void DoIt() {} }\n", config={"functions": "camelCase"}) == [
        "function name 'DoIt' does not follow the naming convention"]


# ---------- exemptions ----------

@pytest.mark.parametrize("attribute", ["Fact", "Theory", "Test", "TestCase(1)", "TestMethod", "DataTestMethod",
                                       "Xunit.FactAttribute", "TestCaseSource(nameof(Cases))"])
def test_test_methods_are_exempt(attribute):
    code = (f"class Checks\n{{\n    [{attribute}]\n    public void adds_two_numbers() {{ }}\n"
            "    public void other_name() { }\n}\n")
    assert _messages(code) == ["function name 'other_name' does not follow the naming convention"]


@pytest.mark.parametrize("path", ["tests/App.Tests/OrderSpecs.cs", "test/Helpers.cs", "src/App.Tests/Steps.cs",
                                  "src/UnitTests/Steps.cs", "src/IntegrationTests/Steps.cs", "src/App.Specs/Steps.cs",
                                  "src/App/OrderTests.cs"])
def test_every_function_of_a_test_file_is_exempt(path):
    code = ("class when_placing_an_order\n{\n    void Establish_context() { void local_helper() {} }\n"
            "    const int max = 1;\n}\n")
    # Types and constants of a test file are still checked
    assert _messages(code, path) == ["class name 'when_placing_an_order' does not follow the naming convention",
                                     "constant name 'max' does not follow the naming convention"]


@pytest.mark.parametrize("path", ["src/App/Steps.cs", "src/Testing/Steps.cs", "src/Latest/Steps.cs", "spec/Steps.cs"])
def test_functions_of_other_files_are_checked(path):
    assert _messages("class Steps { void establish_context() {} }\n", path) == [
        "function name 'establish_context' does not follow the naming convention"]


@pytest.mark.parametrize("head", ['[DllImport("user32.dll")] static extern', '[LibraryImport("lib")] static partial',
                                  "static extern",
                                  '[System.Runtime.InteropServices.DllImportAttribute("k")] static extern',
                                  '[DllImport("k")]'])
def test_native_methods_keep_their_native_name(head):
    code = "class Native\n{\n    " + head + " int get_tick_count();\n    void bad_name() {}\n}\n"
    assert _messages(code) == ["function name 'bad_name' does not follow the naming convention"]


def test_constructors_destructors_operators_and_double_underscore_names_are_exempt():
    code = ("class lower\n{\n    public lower() {}\n    ~lower() {}\n"
            "    public static implicit operator int(lower l) => 0;\n"
            "    void __generated() {}\n    const int __hidden = 1;\n    class __Inner {}\n}\n")
    assert _messages(code) == ["class name 'lower' does not follow the naming convention"]


def test_a_method_whose_name_starts_with_operator_is_name_checked():
    """Follow-up item 3. Mutant: operatorX read as an operator is exempt"""
    code = "class C\n{\n    int operatorX() => 1;\n    T operatorY<T>() => default;\n}\n"
    assert _messages(code) == ["function name 'operatorX' does not follow the naming convention",
                               "function name 'operatorY' does not follow the naming convention"]


def test_a_method_with_a_tuple_return_type_is_checked_by_its_own_name():
    """Mutant: the first ( of the head read as the parameter list leaves tuple_method unchecked and reports a method
    named readonly"""
    code = ("class C\n{\n    public (int, string) tuple_method() => (1, \"\");\n"
            "    public ref readonly (int, int) RefCase() => ref _h;\n}\n")
    assert _naming(code) == [(3, "warning", "function name 'tuple_method' does not follow the naming convention")]


def test_a_verbatim_identifier_is_checked_without_its_at():
    assert _messages("class @class { void @Event() {} void @event() {} }\n") == [
        "class name 'class' does not follow the naming convention",
        "function name 'event' does not follow the naming convention"]


def test_naming_ignore_applies():
    assert _messages(CSHARP, config={"ignore": ["*_*", "level", "Il*", "point", "OrderRepository", "save",
                                                "maxItems", "placeOrder"]}) == []


# ---------- suppressions ----------

@pytest.mark.parametrize("disable", ["#pragma warning disable", "#pragma warning disable IDE1006",
                                     "#pragma warning disable CA1707", "#pragma warning disable CA1715",
                                     "#pragma warning disable CS0168, IDE1006 // naming"])
def test_a_pragma_range_exempts_what_it_covers(disable):
    code = (f"class Outside {{\n{disable}\n    void bad_one() {{}}\n    const int bad_const = 1;\n"
            "#pragma warning restore\n    void bad_two() {}\n}\n")
    assert _messages(code) == ["function name 'bad_two' does not follow the naming convention"]


@pytest.mark.parametrize("disable", ["#pragma warning disable CA1710", "#pragma warning disable CA1709",
                                     "#pragma warning disable CA1711", "#pragma warning disable CS0618"])
def test_other_warning_ids_exempt_nothing(disable):
    code = f"class Outside {{\n{disable}\n    void bad_one() {{}}\n}}\n"
    assert _messages(code) == ["function name 'bad_one' does not follow the naming convention"]


def test_a_pragma_without_a_restore_runs_to_the_end_of_the_file():
    code = "class A { void bad_one() {} }\n#pragma warning disable IDE1006\nclass b { void bad_two() {} }\n"
    assert _messages(code) == ["function name 'bad_one' does not follow the naming convention"]


@pytest.mark.parametrize("attribute", ['[SuppressMessage("Style", "IDE1006:Naming Styles")]',
                                       '[SuppressMessage("Naming", "CA1707:Identifiers should not contain")]',
                                       '[System.Diagnostics.CodeAnalysis.SuppressMessageAttribute("N", "CA1715")]'])
def test_suppress_message_exempts_the_item_and_its_members(attribute):
    code = (f"class Outer\n{{\n    {attribute}\n    void bad_one() {{}}\n    void bad_two() {{}}\n}}\n"
            f"{attribute}\nclass inner_type\n{{\n    void bad_three() {{}}\n    const int bad_four = 1;\n}}\n")
    assert _messages(code) == ["function name 'bad_two' does not follow the naming convention"]


def test_suppress_message_with_another_id_exempts_nothing():
    code = '[SuppressMessage("Naming", "CA1710:Identifiers should have correct suffix")]\nclass bad_name {}\n'
    assert _messages(code) == ["class name 'bad_name' does not follow the naming convention"]


def test_a_generated_code_attribute_exempts_the_type():
    code = '[GeneratedCode("tool", "1.0")]\nclass bad_name { void bad_method() {} }\nclass other_name {}\n'
    assert _messages(code) == ["class name 'other_name' does not follow the naming convention"]


def test_a_suppression_in_a_comment_or_string_suppresses_nothing():
    code = ('// #pragma warning disable IDE1006\nclass A\n{\n    string s = "#pragma warning disable";\n'
            '    /* [SuppressMessage("Style", "IDE1006")] */\n    void bad_name() {}\n}\n')
    assert _messages(code) == ["function name 'bad_name' does not follow the naming convention"]


# ---------- files and content only ----------

def test_file_names_are_not_checked_by_default():
    assert _naming("", "src/user_helpers.cs") == [] == _naming("", "src/web-api.cs")


@pytest.mark.parametrize("name, failing", [("UserStore.cs", False), ("userStore.cs", True), ("user_store.cs", True),
                                           ("Form1.Designer.cs", False)])
def test_a_configured_file_rule(name, failing):
    expected = [f"file name '{name}' does not follow the naming convention"] if failing else []
    assert _messages("", "src/" + name, config={"files": "PascalCase"}) == expected


def test_comments_strings_and_directives_declare_nothing():
    code = ('// class bad_comment {}\n#region class bad_region\nclass A\n{\n    string s = "void Bad_String() {}";\n'
            '    string t = $"{x} class bad_hole {{ }}";\n}\n#endregion\n')
    assert _messages(code) == []


def test_the_check_reads_no_disk(tmp_path, monkeypatch):
    import builtins
    opened = []
    original = builtins.open

    def recording(file, *args, **kwargs):
        opened.append(str(file))
        return original(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", recording)
    NamingChecker({}, "csharp", project_root=tmp_path).check(CSHARP, "src/App/Service.cs")
    assert opened == []


def test_check_file_reports_csharp_naming(tmp_path):
    _write(tmp_path, {"App.csproj": CSPROJ, "src/Service.cs": "class bad_name {}\n"})
    result = Headrace(str(tmp_path)).check_file("src/Service.cs")
    assert [v.message for v in result.violations if v.type == "naming"] == [
        "class name 'bad_name' does not follow the naming convention"]
    assert not any(note.startswith("naming") for note in result.skipped_checks)


def test_a_byte_order_mark_in_content_passed_as_a_string_hides_no_line_one_directive(tmp_path):
    """A-8: a leading U+FEFF is stripped from content passed as a string (check_new_code, check_naming,
    skipped_checks), as check_file and check_bytes decode utf-8-sig, so a #pragma on line 1 still suppresses; mutant:
    the BOM kept makes the # text and reports class name 'bom3' and function name 'm'"""
    _write(tmp_path, {"App.csproj": CSPROJ})
    guard = Headrace(str(tmp_path))
    code = "﻿#pragma warning disable\nnamespace App;\nclass bom3 { void m() { } }\n"
    assert [v.message for v in guard.check_new_code("src/App/Gen/New2.cs", code).violations if v.type == "naming"] == []
    assert guard.check_naming(code, "src/App/Gen/New2.cs") == []
    assert guard.skipped_checks("src/App/Gen/New2.cs", code) == guard.skipped_checks("src/App/Gen/New2.cs", code[1:])


def test_skipped_checks_read_a_line_one_declaration_after_a_byte_order_mark(tmp_path, monkeypatch):
    """R2B-7: the BOM strip of skipped_checks decides when the regex rules must find a function on line 1 to list the
    function-length note (a Java file without tree-sitter); mutant (no strip in skipped_checks): the note is lost"""
    from headrace import tree_sitter_parser
    monkeypatch.setattr(tree_sitter_parser, "function_lengths_unavailable",
                        lambda file_path, content, parser=None: tree_sitter_parser.NOT_INSTALLED)
    guard = Headrace(str(tmp_path), language="java")
    code = "class A { void f() { } }\n"
    notes = guard.skipped_checks("src/A.java", "\ufeff" + code)
    assert notes == guard.skipped_checks("src/A.java", code)
    assert any(note.startswith("function length for Java") for note in notes)
